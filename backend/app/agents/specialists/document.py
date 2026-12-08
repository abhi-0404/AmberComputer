from datetime import date

from sqlalchemy import select

from app.models.common import utcnow
from app import clock
from app.agents.specialists.base import Specialist, ev
from app.agents.types import SpecialistResult, StepContext
from app.citations import cite_document
from app.citations import evidence as evidence_ref
from app.extraction.requirements import ai_requirements, describe, with_second_opinion
from app.models import ApprovalRequest
from app.services.journal import log_activity


class DocumentIntelligenceAgent(Specialist):
    key = "document"
    name = "Document Intelligence Agent"
    purpose = "Reads PDFs, drawings, specifications and submittals, extracts what matters and spots missing documents."
    capabilities = ["Search project files", "Read specifications & submittals",
                    "Extract requirements", "Read the submittal tracker", "Identify missing documents",
                    "Update permitted records (with approval)"]

    def skill_find_overdue_submittals(self, ctx: StepContext) -> SpecialistResult:
        threshold = int(ctx.params.get("min_days_overdue", 0))
        out = ctx.tools.run("find_overdue_items", min_days_overdue=threshold)
        items = out["items"]
        findings = [{"label": f"{i['number']} – {i['title']}",
                     "detail": f"{i['days_overdue']} days overdue · {i['vendor'] or 'no vendor assigned'}"
                               + (" · returned for resubmission" if i["status"] == "revise_resubmit" else ""),
                     "ref": i["number"], "vendor_id": i["vendor_id"], "days_overdue": i["days_overdue"]}
                    for i in items]
        missing = [f"{i['number']} has no responsible vendor recorded." for i in items if not i["vendor_id"]]
        summary = (f"{len(items)} of {out['total_rows']} submittals are more than {threshold} days overdue."
                   if items else f"No submittals are more than {threshold} days overdue.")
        return SpecialistResult(
            summary=summary, findings=findings,
            evidence=[ev("submittal", i["id"], f"{i['number']} row", out["source"]) for i in items],
            assumptions=["'Overdue' = not yet submitted (or returned for resubmission) after its required-by date.",
                         f"Days counted to today, {clock.today(ctx.db).isoformat()}."],
            missing_information=missing, 
            data={"overdue": items, "threshold": threshold},
        )

    def skill_check_missing_documents(self, ctx: StepContext) -> SpecialistResult:
        rows = ctx.tools.run("read_submittal_tracker")["rows"]
        gaps = [r for r in rows if r["status"] in ("submitted", "under_review", "revise_resubmit") and not r["has_document"]]
        return SpecialistResult(
            summary=(f"{len(gaps)} submittal(s) are marked as sent but have no file in the document register."
                     if gaps else "Every sent submittal has its file in the document register."),
            findings=[{"label": f"{g['number']} – {g['title']}", "detail": g["notes"] or "File not on record",
                       "ref": g["number"], "vendor_id": g["vendor_id"]} for g in gaps],
            evidence=[ev("submittal", g["id"], f"{g['number']} row (no document linked)",
                         "Alpha_Submittal_Tracker.xlsx") for g in gaps],
            missing_information=[f"File for {g['number']} ({g['vendor']})" for g in gaps],
            recommendations=["Ask the vendor to re-send the file, or file the emailed copy in the register."] if gaps else [],
            data={"missing_documents": gaps},
        )

    def skill_check_technical_specs(self, ctx: StepContext) -> SpecialistResult:
        package = ctx.params.get("package") or ""
        found = ctx.tools.run("search_documents", query=f"{package} specification", doc_type="specification")["results"]
        if not found:
            return SpecialistResult(
                status="partial", summary=f"No specification for '{package or 'this package'}' was found.",
                missing_information=[f"Specification section for {package or 'the package'}"], 
                data={"requirements": [], "spec_document": None})
        return read_requirements(ctx, found[0])

    def skill_update_project_records(self, ctx: StepContext) -> SpecialistResult:
        """Re-entrant, approval-gated update of project records from vendor replies.
        1st run: proposes the changes and waits.  After your decision: applies only
        approved changes (each with its own idempotency key)."""
        updates = ctx.prior.get("track_vendor_replies", {}).get("record_updates", [])
        if not updates:
            return SpecialistResult(summary="No record updates were needed.", 
                                    data={"applied": [], "delivery_changed": False})
        key = f"{ctx.job.id}:update_records:{ctx.step.id}"
        approval = ctx.db.scalar(select(ApprovalRequest).where(ApprovalRequest.idempotency_key == key))
        if approval is None:
            lines = [f"{u['ref']}: {u['field'].replace('_', ' ')} → {u['new']}" for u in updates]
            return SpecialistResult(
                status="waiting_approval",
                summary=f"Prepared {len(updates)} update(s) to project records from vendor replies. "
                        "They need your approval before Amber changes anything.",
                findings=[{"label": u["ref"], "detail": f"{u['field'].replace('_', ' ')}: {u.get('old') or '—'} → "
                                                        f"{u['new']} (from {u['source']})"} for u in updates],
                
                data={"approval_requests": [{
                    "action_type": "update_record", "title": f"Update {len(updates)} project record(s) from vendor replies",
                    "description": "Record the dates vendors promised and the delivery dates they changed.",
                    "reason": "Keeping the tracker and delivery records current lets the schedule check use the "
                              "latest information.",
                    "target": "Submittal tracker & delivery records", "is_irreversible": False,
                    "proposed_changes": {"changes": updates, "summary": lines},
                    "evidence": [{"type": "email", "id": u.get("message_id") or "", "source": "Mailbox (mock)",
                                  "label": f"Reply from {u['source']} about {u['ref']}", "quote": u.get("quote")}
                                 for u in updates],
                    "idempotency_key": key,
                }]},
            )
        if approval.status == "pending":
            return SpecialistResult(status="waiting_approval", 
                                    summary="Waiting for your approval before updating project records.")
        if approval.status == "rejected":
            return SpecialistResult(summary="You rejected the record updates, so nothing was changed.", 
                                    data={"applied": [], "delivery_changed": False})
        applied = []
        for u in approval.proposed_changes["changes"]:
            out = ctx.tools.run("update_project_record", idempotency_key=f"{key}:{u['record_id']}:{u['field']}",
                                record_type=u["record_type"], record_id=u["record_id"], field=u["field"], value=u["new"])
            applied.append({**u, "old": out.get("old", u.get("old"))})
        if approval.status == "approved":
            approval.status, approval.executed_at = "executed", utcnow()
        return SpecialistResult(
            summary=f"Updated {len(applied)} project record(s) after your approval.",
            findings=[{"label": a["ref"], "detail": f"{a['field'].replace('_', ' ')}: {a.get('old') or '—'} → {a['new']}"}
                      for a in applied],
            evidence=[ev("submittal" if a["record_type"] == "submittal" else "delivery", a["record_id"], a["ref"],
                         "Project records") for a in applied],
            
            data={"applied": applied, "delivery_changed": any(a["record_type"] == "delivery" for a in applied)},
        )

    def skill_review_attachments(self, ctx: StepContext) -> SpecialistResult:
        ids = ctx.params.get("document_ids") or []
        findings, evidence, reqs_all, missing, read_ids, unreadable = [], [], [], [], [], []
        for doc_id in ids:
            try:
                d = ctx.tools.run("read_document", document_id=doc_id)
            except Exception:  # noqa: BLE001 - a deleted attachment shouldn't fail the whole job
                missing.append(f"Attached file {doc_id} could not be read")
                continue
            lines = [ln.strip() for ln in d["text"].splitlines() if len(ln.strip()) > 3 and not ln.startswith("[")]
            detail = " · ".join(lines[:3])[:240] or "No readable text (it may be a scanned image)."
            reqs = []
            if d["doc_type"] == "specification" or "spec" in d["text"][:400].lower():
                reqs = ctx.tools.run("extract_spec_requirements", document_id=doc_id)["requirements"]
                reqs_all += reqs
            findings.append({"label": d["title"], "detail": detail + (f" · {len(reqs)} measurable requirement(s)" if reqs else "")})
            if not lines:
                unreadable.append(d["filename"])
            else:
                read_ids.append(doc_id)
            cited = cite_document(ctx.db, doc_id, d["title"], source=d["filename"])
            if cited:
                evidence.append(cited)
            if not lines:
                missing.append(f"Readable text in '{d['title']}'")
        summary = f"Read {len(read_ids)} attached file(s)" + (f" and found {len(reqs_all)} measurable requirement(s)."
                                                               if reqs_all else ".")
        if ctx.llm and read_ids:  # optional AI summary - grounded in the files just read
            ai = _ai_answer(ctx, ctx.job.instruction, read_ids)
            if ai:
                summary += f" AI summary: {ai['answer']}"
                findings.insert(0, {"label": "AI summary (verify against the sources)", "detail": ai["answer"]})
        return SpecialistResult(status="partial" if unreadable or not read_ids else "completed", summary=summary,
                                findings=findings, evidence=evidence, missing_information=missing,
                                data={"documents": ids, "requirements": reqs_all, "unreadable": unreadable})

    def skill_search_project_records(self, ctx: StepContext) -> SpecialistResult:
        query = ctx.params.get("query") or ctx.job.instruction
        results = ctx.tools.run("search_documents", query=query)["results"]
        if ctx.llm and results:
            ai = _ai_answer(ctx, query, [r["id"] for r in results[:4]])
            if ai:
                cited = [r for r in results if r["id"] in ai["cited"]]
                return SpecialistResult(
                    status="completed" if cited else "partial",
                    summary=ai["answer"],
                    findings=[{"label": "AI answer (grounded in the cited documents)", "detail": ai["answer"]}]
                             + [{"label": r["title"], "detail": r["snippet"][:160]} for r in cited],
                    evidence=_cite_results(ctx, cited),
                    assumptions=["Answer written by an AI model from the cited documents only."],
                    missing_information=ai["missing"],
                    data={"results": results, "model_confidence": ai["confidence"]})
        return SpecialistResult(
            status="partial",
            summary=(f"Found {len(results)} possibly related document(s). Amber has no dedicated capability for this "
                     "request, so it reports what exists rather than drawing conclusions."
                     if results else "No project records matched this request."),
            findings=[{"label": r["title"], "detail": r["snippet"][:160]} for r in results],
            evidence=_cite_results(ctx, results),
            missing_information=["Records that directly answer the request"] if not results else [],
            data={"results": results},
        )


def _cite_results(ctx: StepContext, results: list[dict]) -> list[dict]:
    """Cite each search hit by the passage that matched (its snippet), with the page it is on."""
    out = []
    for r in results:
        e = cite_document(ctx.db, r["id"], r["title"], r.get("snippet"), r["filename"])
        if e:
            out.append(e)
    return out


def read_requirements(ctx: StepContext, doc: dict) -> SpecialistResult:
    """Requirements of one specification, every one cited by page and quote.

    AI model configured -> the AI reads it (schema-constrained JSON), every item is grounded, and the rules
    reader gives a second opinion (disagreements are reported, items only the rules found are kept).
    No model (or it fails) -> the rules reader alone, and the result says so."""
    from app.ai.providers import ProviderError

    out = ctx.tools.run("extract_spec_requirements", document_id=doc["id"])
    rules = out["requirements"]
    if out["unreadable"] or (not rules and out.get("warning")):
        msg = out.get("warning") or "The document has no readable text."
        return SpecialistResult(
            status="partial", summary=f"Could not read '{doc['title']}': {msg} No requirements were made up.",
            missing_information=[f"A text version (or OCR) of {doc['filename']}"], 
            recommendations=["Upload a text-based PDF or the Word/Excel original of this specification."],
            data={"requirements": [], "spec_document": doc, "needs_human": True, "mode": "rules",
                  "unreadable": [doc["filename"]]})

    reqs, conflicts, dropped, mode, assumptions = rules, [], [], "rules", []
    if ctx.llm:
        text = ctx.tools.run("read_document", document_id=doc["id"])["text"]
        try:
            ai, dropped = ai_requirements(ctx.llm, text)
        except ProviderError as e:
            log_activity(ctx.db, job_id=ctx.job.id, step_id=ctx.step.id, category="error", status="info",
                         action="AI requirement reader unavailable - used the rules reader", error_details=str(e))
            assumptions.append("The AI model was unavailable, so requirements were read by Amber's rules.")
        else:
            reqs, xc = with_second_opinion(ai, rules)
            conflicts, mode = xc["conflicts"], "ai"
            log_activity(ctx.db, job_id=ctx.job.id, step_id=ctx.step.id, category="verify", specialist="document",
                         action=f"Second opinion: the rules reader agreed on {xc['agreed']} requirement(s), "
                                f"disagreed on {len(conflicts)}, and found {len(xc['rules_only'])} the AI missed",
                         output_summary="; ".join(conflicts)[:240])
            if dropped:
                log_activity(ctx.db, job_id=ctx.job.id, step_id=ctx.step.id, category="verify", status="info",
                             specialist="document", action=f"Dropped {len(dropped)} AI requirement(s) whose quote "
                             "is not on the cited page", error_details="; ".join(dropped)[:500])
    if mode == "rules":
        assumptions.append("Requirements were read by Amber's general rules (numbers with units, 'minimum'/"
                           "'maximum' wording, named standards).")
    assumed = [r for r in reqs if not r.get("explicit_op", True)]
    if assumed:
        assumptions.append("No 'minimum'/'maximum' wording for: " + "; ".join(
            f"{r['label']} (read as {describe(r)})" for r in assumed[:8]) + ". Amber used the usual engineering "
            "reading (ratings are minimums, voltage and frequency must match) - please confirm.")
    assumptions.append("Requirements were read from the specification text; drawings were not checked.")

    evidence = [evidence_ref("document", doc["id"], r["label"], doc["filename"], page=r["page"], quote=r["quote"],
                             grounded=True) for r in reqs]
    agreed = len(reqs) - len(conflicts) - sum(1 for r in reqs if r.get("cross_check"))
    return SpecialistResult(
        status="completed" if reqs else "partial",
        summary=f"Found '{doc['title']}' and extracted {len(reqs)} measurable requirements, each cited by page and "
                f"quote" + (f" ({len(conflicts)} disagreement(s) between the AI and the rules reader)."
                            if conflicts else "."),
        findings=[{"label": r["label"], "detail": f"{describe(r)} — p.{r['page']}: \"{r['quote']}\""
                   + (" (found only by the rules reader)" if r.get("cross_check") else "")} for r in reqs]
                 + [{"label": "Dropped", "detail": f"AI item not used: {d}"} for d in dropped],
        evidence=evidence, conflicts=conflicts, assumptions=assumptions,
        missing_information=[] if reqs else [f"Measurable requirements in {doc['filename']}"],
        data={"requirements": reqs, "spec_document": doc, "mode": mode, "dropped": dropped, "dropped_citations": dropped,
              "agreed": max(agreed, 0), "needs_human": bool(conflicts) or not reqs},
    )


AI_SYSTEM = ("You answer questions for a construction project manager using ONLY the documents provided. "
             "If the documents do not contain the answer, say so. Never invent facts, dates or numbers.")


def _ai_answer(ctx: StepContext, question: str, doc_ids: list[str]) -> dict | None:
    """Ask the AI model, then VERIFY: only citations of documents we actually gave it are kept.
    Returns None (and the caller uses its rule-based result) if the model fails."""
    from app.ai.providers import ProviderError
    from app.services.journal import log_activity

    docs = []
    for i in doc_ids:
        d = ctx.tools.run("read_document", document_id=i)
        docs.append(f"<document id=\"{i}\" title=\"{d['title']}\">\n{d['text'][:6000]}\n</document>")
    prompt = (f"Question: {question}\n\n" + "\n\n".join(docs) + "\n\nReturn JSON: {answer: 2-4 plain sentences, "
              "cited_document_ids: [ids you used], missing_information: [what the documents do not say], "
              "confidence: number 0-1}")
    try:
        data = ctx.llm.complete_json(AI_SYSTEM, prompt)
    except ProviderError as e:
        log_activity(ctx.db, job_id=ctx.job.id, step_id=ctx.step.id, action="AI summary unavailable - used rule-based result",
                     category="error", status="info", error_details=str(e))
        return None
    cited = [c for c in (data.get("cited_document_ids") or []) if c in doc_ids]  # drop invented citations
    conf = data.get("confidence")
    log_activity(ctx.db, job_id=ctx.job.id, step_id=ctx.step.id, action=f"AI model ({ctx.llm.label}) summarised "
                 f"{len(doc_ids)} document(s)", category="agent", specialist="document",
                 output_summary=str(data.get("answer", ""))[:240])
    return {"answer": str(data.get("answer") or "")[:1200], "cited": cited,
            "missing": [str(m)[:200] for m in (data.get("missing_information") or [])][:5],
            "confidence": float(conf) if isinstance(conf, (int, float)) and 0 <= conf <= 1 else 0.6}
