from datetime import date

from sqlalchemy import select

from app.agents.specialists.base import Specialist, ev
from app.agents.types import SpecialistResult, StepContext
from app.models import ApprovalRequest
from app.models.common import utcnow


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
                         f"Days counted to today, {date.today().isoformat()}."],
            missing_information=missing, confidence=0.95,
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
            confidence=0.9, data={"missing_documents": gaps},
        )

    def skill_check_technical_specs(self, ctx: StepContext) -> SpecialistResult:
        package = ctx.params.get("package") or ""
        found = ctx.tools.run("search_documents", query=f"{package} specification", doc_type="specification")["results"]
        if not found:
            return SpecialistResult(
                status="partial", summary=f"No specification for '{package or 'this package'}' was found.",
                missing_information=[f"Specification section for {package or 'the package'}"], confidence=0.4,
                data={"requirements": [], "spec_document": None})
        doc = found[0]
        out = ctx.tools.run("extract_spec_requirements", document_id=doc["id"])
        reqs = out["requirements"]
        return SpecialistResult(
            summary=f"Found '{doc['title']}' and extracted {len(reqs)} measurable requirements.",
            findings=[{"label": r["label"], "detail": f"{r['value']}  (\"{r['quote']}\")"} for r in reqs],
            evidence=[ev("document", doc["id"], doc["title"], doc["filename"])],
            assumptions=["Requirements were read from the specification text; drawings were not checked."],
            confidence=0.9 if len(reqs) >= 5 else 0.65,
            data={"requirements": reqs, "spec_document": doc},
        )

    def skill_update_project_records(self, ctx: StepContext) -> SpecialistResult:
        """Re-entrant, approval-gated update of project records from vendor replies.
        1st run: proposes the changes and waits.  After your decision: applies only
        approved changes (each with its own idempotency key)."""
        updates = ctx.prior.get("track_vendor_replies", {}).get("record_updates", [])
        if not updates:
            return SpecialistResult(summary="No record updates were needed.", confidence=1.0,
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
                confidence=0.95,
                data={"approval_requests": [{
                    "action_type": "update_record", "title": f"Update {len(updates)} project record(s) from vendor replies",
                    "description": "Record the dates vendors promised and the delivery dates they changed.",
                    "reason": "Keeping the tracker and delivery records current lets the schedule check use the "
                              "latest information.",
                    "target": "Submittal tracker & delivery records", "is_irreversible": False,
                    "proposed_changes": {"changes": updates, "summary": lines},
                    "evidence": [{"type": "email", "id": "", "label": f"Reply from {u['source']}", "source": "Mailbox (mock)"}
                                 for u in {u["source"]: u for u in updates}.values()],
                    "idempotency_key": key,
                }]},
            )
        if approval.status == "pending":
            return SpecialistResult(status="waiting_approval", confidence=1.0,
                                    summary="Waiting for your approval before updating project records.")
        if approval.status == "rejected":
            return SpecialistResult(summary="You rejected the record updates, so nothing was changed.", confidence=1.0,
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
            confidence=1.0,
            data={"applied": applied, "delivery_changed": any(a["record_type"] == "delivery" for a in applied)},
        )

    def skill_review_attachments(self, ctx: StepContext) -> SpecialistResult:
        ids = ctx.params.get("document_ids") or []
        findings, evidence, reqs_all, missing = [], [], [], []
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
            evidence.append(ev("document", doc_id, d["title"], d["filename"]))
            if not lines:
                missing.append(f"Readable text in '{d['title']}'")
        summary = f"Read {len(evidence)} attached file(s)" + (f" and found {len(reqs_all)} measurable requirement(s)."
                                                               if reqs_all else ".")
        if ctx.llm and evidence:  # optional AI summary - grounded in the files just read
            ai = _ai_answer(ctx, ctx.job.instruction, [e["id"] for e in evidence])
            if ai:
                summary += f" AI summary: {ai['answer']}"
                findings.insert(0, {"label": "AI summary (verify against the sources)", "detail": ai["answer"]})
        return SpecialistResult(status="completed" if evidence else "partial", summary=summary, findings=findings,
                                evidence=evidence, missing_information=missing, confidence=0.85 if evidence else 0.3,
                                data={"documents": ids, "requirements": reqs_all})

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
                    evidence=[ev("document", r["id"], r["title"], r["filename"]) for r in cited],
                    assumptions=["Answer written by an AI model from the cited documents only."],
                    missing_information=ai["missing"], confidence=ai["confidence"], data={"results": results})
        return SpecialistResult(
            status="partial",
            summary=(f"Found {len(results)} possibly related document(s). Amber has no dedicated capability for this "
                     "request, so it reports what exists rather than drawing conclusions."
                     if results else "No project records matched this request."),
            findings=[{"label": r["title"], "detail": r["snippet"][:160]} for r in results],
            evidence=[ev("document", r["id"], r["title"], r["filename"]) for r in results],
            missing_information=["Records that directly answer the request"] if not results else [],
            confidence=0.5, data={"results": results},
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
