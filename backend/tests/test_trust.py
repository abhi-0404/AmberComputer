"""Phase 5 - the trust layer: honest confidence, asking a person, one clock (T5-01 ... T5-07).

What these tests prove, in one line each:
  - confidence is COMPUTED from facts about the result (evidence, gaps, disagreements, checks, data age),
    every score explains itself, and no specialist types in its own number any more;
  - below a threshold (Settings) Amber stops and asks a clear question; the answer lets the job continue
    from exactly where it paused, without redoing work;
  - there is ONE clock: "3 days pass" makes every open submittal exactly 3 days more overdue;
  - confidence is calibrated: answers Amber is sure about are right more often (Brier score reported).
No test needs an API key.
"""
import ast
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from conftest import INSTRUCTIONS, job, start_job

BACKEND = Path(__file__).resolve().parent.parent


def _result(**kw):
    from app.agents.types import SpecialistResult

    base = {"status": "completed", "summary": "Found it.", "findings": [{"label": "A", "detail": "B"}],
            "evidence": [{"type": "submittal", "id": "s1", "label": "SUB-001", "source": "Tracker"}]}
    return SpecialistResult(**{**base, **kw})


def _step(j: dict, skill: str) -> dict:
    hits = [s for s in j["steps"] if s["skill"] == skill]
    assert hits, f"no '{skill}' step in {[s['skill'] for s in j['steps']]}"
    return hits[-1]


def _set(client, **execution) -> None:
    r = client.put("/api/settings/execution", json=execution)
    assert r.status_code == 200, r.text


def _questions(client, job_id: str) -> list[dict]:
    return [q for q in client.get("/api/clarifications?status=pending").json() if q["job_id"] == job_id]


def _scanned_pdf(client) -> str:
    """A PDF with no text layer (a scan): Amber cannot read it."""
    import io

    from pypdf import PdfWriter

    w = PdfWriter()
    w.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    w.write(buf)
    r = client.post("/api/projects/prj_alpha/documents", files={"file": ("Scanned_Spec.pdf", buf.getvalue())},
                    data={"doc_type": "specification", "title": "Scanned specification"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ================================================================ T5-01 confidence means something
def test_t5_01_full_evidence_beats_a_gap_beats_a_disagreement():
    from app.agents.confidence import assess

    full = assess(_result())
    gap = assess(_result(missing_information=["The vendor's phone number"]))
    clash = assess(_result(conflicts=["The estimator says 1 March, the analyst says 1 April."]))
    assert full["score"] > gap["score"] > clash["score"]
    assert full["score"] < 1, "Amber never claims certainty"
    for a in (gap, clash):
        assert a["reasons"] and all({"signal", "effect", "detail"} <= set(r) for r in a["reasons"])
    assert any("missing" in r["detail"] for r in gap["reasons"])
    assert any("disagree" in r["detail"].lower() for r in clash["reasons"])


def test_t5_01_each_signal_moves_the_score_the_right_way():
    from app.agents.confidence import assess

    base = assess(_result())["score"]
    worse = {
        "findings without sources": _result(evidence=[]),
        "only partly done": _result(status="partial"),
        "invented citations dropped": _result(data={"dropped_citations": ["doc_x"]}),
        "no record used": _result(data={"tool_calls": 0}),
        "unknown checks": _result(data={"comparison": [{"checks": [{"result": "unknown"}, {"result": "pass"}]}]}),
        "a person must decide": _result(data={"needs_human": True}),
    }
    for name, r in worse.items():
        assert assess(r)["score"] < base, name
    assert assess(_result(), verification={"status": "warning", "checks": [
        {"check": "x", "passed": False, "severity": "warning", "detail": "d"}]})["score"] < base
    assert assess(_result(), inputs_age_days=6)["score"] < base           # old information
    assert assess(_result(), inputs_age_days=1)["score"] == base          # fresh enough
    sure, unsure = (assess(_result(data={"model_confidence": c}))["score"] for c in (0.95, 0.3))
    assert unsure < sure <= base, "the model's own estimate counts, but only a little"


def test_t5_01_real_jobs_give_varied_explained_confidence(client):
    """A04 updated: confidence is no longer the same for every result."""
    seen = set()
    for key in ("submittals", "switchgear", "schedule"):
        j = start_job(client, key)
        for s in j["steps"]:
            r = s["result"]
            if "confidence" in r and r.get("status") not in ("waiting_approval", "waiting_response"):
                assert 0 < r["confidence"] < 1
                assert isinstance(r["confidence_reasons"], list)
                seen.add(r["confidence"])
    assert len(seen) >= 4, f"confidence barely varies: {sorted(seen)}"


# ================================================================ T5-02 no hard-coded confidence
def test_t5_02_no_specialist_types_in_its_own_confidence():
    files = [*(BACKEND / "app/agents/specialists").glob("*.py"), BACKEND / "app/agents/conductor.py",
             BACKEND / "app/agents/loop.py", BACKEND / "app/agents/reporter.py"]
    offenders = []
    for path in files:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and any(k.arg == "confidence" for k in node.keywords):
                fn = getattr(node.func, "id", getattr(node.func, "attr", ""))
                if fn == "SpecialistResult":
                    offenders.append(f"{path.name}:{node.lineno}")
            if isinstance(node, (ast.Assign, ast.AugAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                if any(getattr(t, "id", "") == "confidence" or getattr(t, "attr", "") == "confidence"
                       for t in targets):
                    offenders.append(f"{path.name}:{node.lineno}")
    assert not offenders, f"confidence must be computed by app/agents/confidence.py: {offenders}"


# ================================================================ T5-03 / T5-04 asks instead of guessing
def test_t5_03_an_unreadable_file_makes_amber_stop_and_ask(client):
    doc = _scanned_pdf(client)
    j = start_job(client, "Check the attached specification and list its requirements", attachment_ids=[doc])
    s = _step(j, "review_attachments")
    assert s["status"] == "waiting_input" and j["status"] == "waiting_input"
    assert s["result"]["confidence"] < 0.6
    [q] = _questions(client, j["id"])
    assert "Scanned_Spec.pdf" in q["question"] and q["reasons"] and q["confidence"] < 0.6
    assert q["step_id"] == s["id"]
    # nothing after the question has run yet
    assert all(x["status"] == "upcoming" for x in j["steps"] if x["order"] > s["order"])


def test_t5_03_the_threshold_is_a_setting(client):
    _set(client, confidence_threshold=0)
    j = start_job(client, "switchgear")
    assert j["status"] == "completed" and not _questions(client, j["id"])
    _set(client, confidence_threshold=0.99)
    j = start_job(client, "switchgear")
    assert j["status"] == "waiting_input"
    first = next(s for s in j["steps"] if s["status"] != "completed")
    assert first["status"] == "waiting_input" and len(_questions(client, j["id"])) == 1
    assert client.put("/api/settings/execution", json={"confidence_threshold": 1.5}).status_code == 422


def test_t5_04_the_answer_lets_the_job_continue_from_where_it_paused(client):
    doc = _scanned_pdf(client)
    j = start_job(client, "Check the attached specification and list its requirements", attachment_ids=[doc])
    s = _step(j, "review_attachments")
    runs_before = [a for a in j["agent_executions"] if a["step_id"] == s["id"]]
    [q] = _questions(client, j["id"])

    r = client.post(f"/api/clarifications/{q['id']}/answer",
                    json={"answer": "It is a scan - continue without it, I will send a text version.", "proceed": True})
    assert r.status_code == 200, r.text
    j = job(client, j["id"])
    assert j["status"] == "completed", j["status_message"]
    s = _step(j, "review_attachments")
    assert s["status"] == "completed"
    assert [a for a in j["agent_executions"] if a["step_id"] == s["id"]] == runs_before, "the work was not redone"
    assert any("I will send a text version" in a for a in s["result"]["assumptions"])
    assert any(r["signal"] == "person" for r in s["result"]["confidence_reasons"])
    assert "I will send a text version" in j["final_report"]
    # an answered question cannot be answered again
    again = client.post(f"/api/clarifications/{q['id']}/answer", json={"answer": "x", "proceed": True})
    assert again.status_code == 409


def test_t5_04_running_again_while_the_question_is_open_changes_nothing(client):
    """A restart (or the worker picking the job up again) must keep waiting for the PERSON - never carry on
    without an answer. (Found by mutation M10.)"""
    from app.agents.engine import run_job

    doc = _scanned_pdf(client)
    j = start_job(client, "Check the attached specification and list its requirements", attachment_ids=[doc])
    run_job(j["id"])
    run_job(j["id"])
    j = job(client, j["id"])
    assert j["status"] == "waiting_input"
    assert _step(j, "review_attachments")["status"] == "waiting_input"
    assert len(_questions(client, j["id"])) == 1


def test_t5_03_a_step_that_waits_for_approval_goes_to_the_approval_not_a_question(client):
    """Approval already puts a person in charge, so it is not turned into a question too. (Mutation M21.)"""
    _set(client, confidence_threshold=0.99)  # every finished step asks
    j = start_job(client, "submittals")
    for _ in range(12):
        if j["status"] != "waiting_input":
            break
        j = answer_questions_all(client, j["id"])
    assert j["status"] == "waiting_approval", j["status"]
    asked_steps = {q["step_id"] for q in client.get(f"/api/clarifications?status=all&job_id={j['id']}").json()}
    waiting = [s for s in j["steps"] if s["status"] == "waiting_approval"]
    assert waiting and not asked_steps & {s["id"] for s in waiting}


def answer_questions_all(client, job_id: str) -> dict:
    for q in _questions(client, job_id):
        client.post(f"/api/clarifications/{q['id']}/answer", json={"answer": "Go on.", "proceed": True})
    return job(client, job_id)


def test_t5_04_answering_stop_pauses_the_job_safely(client):
    doc = _scanned_pdf(client)
    j = start_job(client, "Check the attached specification and list its requirements", attachment_ids=[doc])
    [q] = _questions(client, j["id"])
    client.post(f"/api/clarifications/{q['id']}/answer", json={"answer": "Stop - wrong file.", "proceed": False})
    j = job(client, j["id"])
    assert j["status"] == "paused" and "wrong file" in j["status_message"]


async def test_t5_04_questions_reach_an_mcp_client_too(client):
    from mcp.shared.memory import create_connected_server_and_client_session

    from app.mcp_server import server

    doc = _scanned_pdf(client)
    j = start_job(client, "Check the attached specification and list its requirements", attachment_ids=[doc])
    async with create_connected_server_and_client_session(server) as mcp:
        st = (await mcp.call_tool("get_job_status", {"job_id": j["id"]})).structuredContent
        assert st["needs_human"] is True
        qs = (await mcp.call_tool("list_questions", {"job_id": j["id"]})).structuredContent
        [q] = qs["result"]["questions"]
        out = (await mcp.call_tool("answer_question", {"question_id": q["id"], "answer": "Continue without it.",
                                                       "proceed": True})).structuredContent
        assert out["ok"] and out["result"]["job_resumed"] is True


# ================================================================ T5-05 / T5-06 one clock
def _overdue(client) -> dict[str, int]:
    rows = client.get("/api/projects/prj_alpha/records").json()["submittals"]
    return {s["number"]: s["days_overdue"] for s in rows if s["status"] in ("not_submitted", "revise_resubmit")}


def test_t5_05_three_days_pass_means_three_more_days_overdue(client):
    before = _overdue(client)
    r = client.post("/api/simulation/advance", json={"days": 3})
    assert r.status_code == 200, r.text
    after = _overdue(client)
    assert before.keys() == after.keys()
    late = {n: d for n, d in before.items() if d > 0}
    assert late, "the demo should have overdue submittals"
    for number, days in late.items():
        assert after[number] == days + 3, f"{number}: {days} -> {after[number]} (two clocks?)"
    # ...and Amber's own job sees the same day
    j = start_job(client, "Find all submittals that are more than seven days overdue")
    found = {f["ref"]: f["days_overdue"] for f in _step(j, "find_overdue_submittals")["result"]["findings"]}
    for number, days in found.items():
        assert days == after[number]


def test_t5_05_one_clock_for_overdue_alerts_and_the_analyst(client):
    from app.clock import today
    from app.database import SessionLocal
    from app.tools.query import get_today

    client.post("/api/simulation/advance", json={"days": 4})
    with SessionLocal() as db:
        t = today(db)
        from app.clock import calendar_today

        assert t == calendar_today() + timedelta(days=4)
        assert get_today(db, "prj_alpha")["today"] == t.isoformat()


def test_t5_06_no_business_date_comes_from_the_real_calendar_outside_the_clock():
    allowed = {BACKEND / "app/clock.py", BACKEND / "app/models/common.py"}  # the clock; audit timestamps
    offenders = []
    for path in (BACKEND / "app").rglob("*.py"):
        if path in allowed:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                owner = getattr(node.func.value, "id", getattr(node.func.value, "attr", ""))
                if (owner, node.func.attr) in {("date", "today"), ("datetime", "now"), ("datetime", "today"),
                                               ("datetime", "utcnow")}:
                    offenders.append(f"{path.relative_to(BACKEND)}:{node.lineno}")
    assert not offenders, f"use app.clock.today(db) (business dates) or utcnow() (timestamps): {offenders}"


# ================================================================ T5-07 calibration
def test_t5_07_sure_answers_are_right_more_often():
    from eval.calibration import run

    out = run(n=120, seed=7)
    print(out["table"])
    acc = {b["level"]: b["accuracy"] for b in out["buckets"] if b["n"]}
    assert acc["high"] > acc["low"], acc
    assert out["brier"] < 0.25, "no better than always saying 50%"
    assert out["brier"] < out["brier_if_always_sure"], "the confidence must carry information"
