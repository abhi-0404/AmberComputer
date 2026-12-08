"""Phase 4 - the conductor, specialist contracts and disagreement handling (T4-01 ... T4-10).

What these tests prove, in one line each:
  - every specialist declares what it takes in and gives back (a versioned CONTRACT), and Amber checks both;
  - two specialists run as a SEPARATE service; Amber reaches them only over HTTP through the contract;
  - one specialist is deliberately imperfect; when it is wrong, another method disagrees, a tie-break
    re-reads the source, the conflict is recorded, and a person is asked - never passed on silently;
  - a goal ("ordered by <date> within budget X") is followed end to end, up to a PO draft that needs approval;
  - the verifier re-derives answers with its OWN method, so it catches a wrong rule that the old one missed.
No test needs an API key.
"""
import ast
import io
import os
import socket
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from sqlalchemy import select

from conftest import INSTRUCTIONS, answer_questions, approve_all, job, pending_approvals, start_job

BACKEND = Path(__file__).resolve().parent.parent


def start_goal(client, text: str | None = None) -> dict:
    """Run the goal job. Its 480 V request clashes with the 415 V spec, so (Phase 5) Amber stops to ask;
    tests that are about something else answer "the spec is right" and go on."""
    j = start_job(client, text or goal())
    if j["status"] == "waiting_input":
        j = answer_questions(client, j["id"], "The specification is right: 415 V. Continue.")
    return j


def goal(budget: str = "USD 400,000", voltage: str = "480 V", days: int = 30) -> str:
    """The brief's own example goal, with dates relative to today so the demo data stays valid."""
    return (f"Get the {voltage} switchgear package ordered by {(date.today() + timedelta(days=days)).isoformat()} "
            f"within budget {budget}")


def _upload(client, name: str, text: str, **form) -> dict:
    from app.services.pdf_writer import text_pdf

    r = client.post("/api/projects/prj_alpha/documents", files={"file": (name, io.BytesIO(text_pdf([(text, 10.5)])))},
                    data=form)
    assert r.status_code == 201, r.text
    return r.json()


KESTREL = ("Kestrel Power quotation KP-5150. Main LV switchgear 415 V, 50 Hz, busbar 4000 A, 65 kA/1 s, Form 4b, "
           "IP54, IEC 61439-2 type tested. Metering class 0.5S on all incomers. Price USD 455,000. "
           "Lead time 8 weeks from order. Warranty 24 months.")


def _step(j: dict, skill: str) -> dict:
    hits = [s for s in j["steps"] if s["skill"] == skill]
    assert hits, f"no '{skill}' step in {[s['skill'] for s in j['steps']]}"
    return hits[-1]


def _set_doc_text(doc_id: str, text: str) -> None:
    from app.database import SessionLocal
    from app.models import ProjectDocument

    with SessionLocal() as db:
        db.get(ProjectDocument, doc_id).content_text = text
        db.commit()


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def specialist_service():
    """Start the specialist service as a REAL separate process: `start(delay=0)` -> base URL."""
    procs = []

    def start(delay: float = 0) -> str:
        port = _free_port()
        env = {**os.environ, "AMBER_SPECIALIST_DELAY": str(delay)}
        p = subprocess.Popen([sys.executable, "-m", "app.remote.server", "--port", str(port)], cwd=BACKEND, env=env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs.append(p)
        url = f"http://127.0.0.1:{port}"
        for _ in range(100):
            try:
                if httpx.get(f"{url}/health", timeout=0.5).status_code == 200:
                    return url
            except httpx.HTTPError:
                time.sleep(0.15)
        raise RuntimeError("the specialist service did not start")

    yield start
    from app.remote import client as remote

    remote.configure()  # back to the in-process transport
    for p in procs:
        p.terminate()
        p.wait(timeout=10)


# ================================================================ T4-01 contracts are real
def test_t4_01_every_skill_has_a_contract_that_matches_the_skill_library():
    from app.agents.contracts import CONTRACTS
    from app.agents.skills import SKILLS

    assert set(CONTRACTS) == set(SKILLS), "every skill needs exactly one contract"
    for key, c in CONTRACTS.items():
        assert c.skill == key and c.specialist == SKILLS[key].specialist
        assert c.version and c.input_model.model_json_schema()["type"] == "object"
        assert c.data_model.model_json_schema()["type"] == "object"


def test_t4_01_bad_input_is_refused_by_the_contract():
    from app.agents.contracts import CONTRACTS, ContractError

    with pytest.raises(ContractError, match="min_days_overdue"):
        CONTRACTS["find_overdue_submittals"].check_input({"min_days_overdue": -3})
    with pytest.raises(ContractError, match="not_a_parameter"):
        CONTRACTS["compare_quotations"].check_input({"package": "switchgear", "not_a_parameter": 1})
    CONTRACTS["find_overdue_submittals"].check_input({"min_days_overdue": 7})  # a good one passes


@pytest.mark.parametrize("which", ["submittals", "switchgear", "schedule", "goal"])
def test_t4_01_real_inputs_and_outputs_match_their_contracts(client, which):
    from app.agents.contracts import CONTRACTS
    from app.database import SessionLocal
    from app.models import JobStep

    j = start_job(client, goal() if which == "goal" else which)
    with SessionLocal() as db:
        steps = db.scalars(select(JobStep).where(JobStep.job_id == j["id"])).all()
        ran = [s for s in steps if s.result_data]
        assert ran, "the job ran no steps"
        for s in ran:
            CONTRACTS[s.skill].check_input(s.params or {})
            CONTRACTS[s.skill].check_output(s.result_data)


def test_t4_01_an_output_that_breaks_the_contract_fails_the_step(client, monkeypatch):
    from app.agents.specialists.procurement import ProcurementAgent
    from app.agents.types import SpecialistResult

    monkeypatch.setattr(ProcurementAgent, "skill_review_delivery_status",
                        lambda self, ctx: SpecialistResult(summary="ok", data={"deliveries": []}))  # no "delayed"
    j = start_job(client, "Check equipment deliveries")
    s = _step(j, "review_delivery_status")
    assert s["status"] == "failed"
    assert "contract" in s["error"].lower() and "delayed" in s["error"]


# ================================================================ T4-02 a separately running specialist
def test_t4_02_conductor_calls_a_separate_service_only_through_the_contract(client, specialist_service):
    from app.remote import client as remote

    url = specialist_service()
    remote.configure(url=url)
    j = start_job(client, goal())
    s = _step(j, "check_lead_times")
    assert s["status"] == "completed"
    calls = httpx.get(f"{url}/stats").json()["calls"]
    assert calls.get("leadtime_quick", 0) >= 2 and calls.get("leadtime_history", 0) >= 2, calls
    remote_execs = [a for a in j["agent_executions"] if a["specialist"] in ("leadtime_quick", "leadtime_history")]
    assert remote_execs and all(a["input_data"]["transport"] == "http" for a in remote_execs)
    assert all(a["input_data"]["contract"] == "lead_time_estimate@1.0" for a in remote_execs)


def test_t4_02_service_publishes_its_contracts(specialist_service):
    url = specialist_service()
    contracts = httpx.get(f"{url}/contracts").json()["contracts"]
    names = {c["name"] for c in contracts}
    assert {"leadtime_quick", "leadtime_history"} <= names
    for c in contracts:
        assert c["version"] and c["input_schema"]["type"] == "object" and c["output_schema"]["type"] == "object"


def test_t4_02_amber_code_never_imports_the_specialists_directly():
    """'Only through the contract': the conductor may use the client and the contract models, never the
    specialist implementation or the server module (that would be a hidden in-process shortcut)."""
    banned = {"app.remote.specialists", "app.remote.server"}
    offenders = []
    for path in (BACKEND / "app").rglob("*.py"):
        if "remote" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            mods = ([a.name for a in node.names] if isinstance(node, ast.Import) else
                    [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
            offenders += [f"{path.name}: {m}" for m in mods if m in banned]
    assert not offenders, offenders


# ================================================================ T4-03 / T4-04 a wrong specialist is caught
def test_t4_03_the_imperfect_estimator_is_wrong_and_the_conductor_catches_it(client):
    j = start_goal(client)
    s = _step(j, "check_lead_times")
    data = s["result"]["data"]
    volt = next(b for b in data["bids"] if b["reference"] == "VQ-2291")
    # The quick estimator counted 12 weeks from the ORDER date; the bid says "after approval of drawings".
    assert volt["estimates"]["leadtime_quick"]["verdict"] == "meets"
    assert volt["estimates"]["leadtime_history"]["verdict"] == "misses"
    assert volt["verdict"] == "disputed" and volt["conflict_id"]
    assert data["needs_human"] is True
    assert any("Voltline" in c and "after approval" in c for c in s["result"]["conflicts"])

    from app.database import SessionLocal
    from app.models import SpecialistConflict

    with SessionLocal() as db:
        c = db.get(SpecialistConflict, volt["conflict_id"])
        assert c.resolution == "escalated"
        assert c.tie_break["sides_with"] == "leadtime_history"
        assert "after approval" in c.tie_break["quote"]
        assert {cl["specialist"] for cl in c.claims} == {"leadtime_quick", "leadtime_history"}
    # ...and the person sees it where they decide: on the purchase-order approval
    po = next(a for a in pending_approvals(client, j["id"]) if a["action_type"] == "place_purchase_order")
    assert "after approval" in po["description"]


def test_t4_04_when_the_specialists_agree_nobody_is_bothered(client):
    _set_doc_text("doc_quote_voltline", "Quotation VQ-2291. Main LV switchgear 415 V, 50 Hz, busbar 4000 A, "
                  "65 kA/1 s, Form 4b, IP54, IEC 61439-2 type tested. Metering class 0.5S on all incomers. "
                  "Price USD 398,500. Lead time 12 weeks from order. Warranty 24 months.")
    j = start_job(client, goal(voltage="415 V"))
    s = _step(j, "check_lead_times")
    assert s["result"]["data"]["needs_human"] is False
    assert all(b["verdict"] in ("meets", "misses") for b in s["result"]["data"]["bids"])
    assert not s["result"]["conflicts"]
    from app.database import SessionLocal
    from app.models import SpecialistConflict

    with SessionLocal() as db:
        assert not db.scalars(select(SpecialistConflict).where(SpecialistConflict.job_id == j["id"])).all()


def test_t4_03_04_what_counts_as_agreement():
    """Agree = same verdict AND overlapping ranges. (Mutants M4/M5: each half alone is not enough.)"""
    from app.agents.conductor import agrees
    from app.remote.contracts import LeadTimeOut

    def est(first: int, likely: int, last: int) -> LeadTimeOut:
        d = date(2027, 1, 1)
        return LeadTimeOut(earliest=d + timedelta(first), likely=d + timedelta(likely), latest=d + timedelta(last),
                           method="m")

    need = date(2027, 1, 1) + timedelta(50)
    assert agrees({"a": est(40, 45, 52), "b": est(42, 47, 55)}, need)          # both meet, ranges overlap
    assert not agrees({"a": est(40, 48, 52), "b": est(45, 52, 58)}, need)      # overlap, but meets vs misses
    assert not agrees({"a": est(10, 12, 15), "b": est(30, 35, 40)}, need)      # both meet, but far apart
    assert agrees({"a": est(40, 45, 52), "b": est(42, 47, 55)}, None)          # no need-by date: ranges decide
    assert not agrees({"a": est(10, 12, 15), "b": est(30, 35, 40)}, None)


def test_t4_01_a_job_whose_plan_breaks_an_input_contract_is_refused(client, monkeypatch):
    """The ENGINE checks inputs on every hand-off, not just the contract object (mutant M2)."""
    from app.agents import planner

    monkeypatch.setattr(planner, "_days_threshold", lambda text: -3)  # a planning bug
    j = start_job(client, "Find submittals more than 7 days overdue")
    s = _step(j, "find_overdue_submittals")
    assert s["status"] == "failed"
    assert "input breaks" in s["error"].lower() and "min_days_overdue" in s["error"]


def test_t4_03_estimators_differ_only_where_the_bid_has_a_condition():
    from app.remote.contracts import LeadTimeIn
    from app.remote.specialists import history_estimate, quick_estimate

    today = date(2027, 1, 4)
    plain = LeadTimeIn(vendor="A", reference="R1", order_date=today, lead_time_weeks=10,
                       lead_time_quote="Lead time 10 weeks", vendor_slip_days=[], approval_days=21)
    cond = plain.model_copy(update={"lead_time_quote": "Lead time 10 weeks after approval of drawings"})
    assert quick_estimate(plain).likely == history_estimate(plain).likely == today + timedelta(weeks=10)
    assert quick_estimate(cond).likely == today + timedelta(weeks=10)  # the flaw: ignores the condition
    assert history_estimate(cond).likely == today + timedelta(weeks=10, days=21)
    # the supplier's track record counts: average past delay added, the worst one widens the range
    late = plain.model_copy(update={"vendor_slip_days": [10, 20, -3]})
    est = history_estimate(late)
    assert est.likely == today + timedelta(weeks=10, days=10)  # mean(10, 20, 0): early deliveries count as 0
    assert est.latest == est.likely + timedelta(days=10)       # worst (20) - typical (10)
    assert quick_estimate(late).likely == today + timedelta(weeks=10)  # the quick one ignores history


# ================================================================ T4-05 down or slow
def test_t4_05_specialist_down_retries_then_asks_a_person_and_the_job_does_not_hang(client):
    from app.remote import client as remote

    remote.configure(url=f"http://127.0.0.1:{_free_port()}", attempts=3, timeout=1)  # nothing listens there
    try:
        t0 = time.monotonic()
        j = start_job(client, goal())
        assert time.monotonic() - t0 < 30, "the job hung"
        j = answer_questions(client, j["id"], "The specification is right: 415 V. Continue.")
    finally:
        remote.configure()
    s = _step(j, "check_lead_times")
    assert s["status"] == "completed"
    assert s["result"]["data"]["needs_human"] is True
    assert any("unavailable" in m for m in s["result"]["missing_information"])
    tries = [a for a in j["agent_executions"] if a["specialist"] == "leadtime_quick"]
    assert tries and tries[0]["input_data"]["attempts"] == 3 and tries[0]["status"] == "failed"
    assert j["status"] == "waiting_approval"  # it went on to the PO draft, with the gap flagged


def test_t4_05_slow_specialist_times_out(client, specialist_service):
    from app.remote import client as remote

    remote.configure(url=specialist_service(delay=3), attempts=2, timeout=0.5)
    j = start_job(client, goal())
    s = _step(j, "check_lead_times")
    assert s["result"]["data"]["needs_human"] is True
    assert any("unavailable" in m for m in s["result"]["missing_information"])


# ================================================================ T4-06 version mismatch
def test_t4_06_contract_version_mismatch_is_refused_clearly_on_both_transports(specialist_service):
    from app.remote import client as remote
    from app.remote.contracts import LeadTimeIn

    inp = LeadTimeIn(vendor="A", reference="R1", order_date=date(2027, 1, 4), lead_time_weeks=10)
    for url in (None, specialist_service()):
        remote.configure(url=url)
        with pytest.raises(remote.ContractMismatch, match=r"1\.0.*2\.0|2\.0.*1\.0"):
            remote.call("leadtime_quick", inp, version="2.0")
    remote.configure()


def test_t4_06_conductor_does_not_retry_a_mismatch_and_asks_a_person(client, monkeypatch):
    from app.agents import conductor

    monkeypatch.setitem(conductor.EXPECTED_VERSIONS, "leadtime_quick", "2.0")
    j = start_job(client, goal())
    s = _step(j, "check_lead_times")
    assert s["result"]["data"]["needs_human"] is True
    assert any("version" in m for m in s["result"]["missing_information"])
    tries = [a for a in j["agent_executions"] if a["specialist"] == "leadtime_quick"]
    assert tries and all(a["input_data"]["attempts"] == 1 for a in tries)


# ================================================================ T4-07 the goal flow
def test_t4_07_goal_flow_budget_date_and_an_approval_gated_po(client):
    _upload(client, "Kestrel_Quote_KP-5150.pdf", KESTREL, doc_type="quotation", title="Kestrel quotation KP-5150")
    j = start_job(client, goal())
    # Phase 5: the goal says 480 V, the specification 415 V - Amber is not sure enough to recommend, so it asks
    assert j["status"] == "waiting_input"
    [q] = [q for q in client.get("/api/clarifications?status=pending").json() if q["job_id"] == j["id"]]
    assert "480 V" in q["question"] and q["step_id"] == _step(j, "purchase_recommendation")["id"]
    assert not [a for a in pending_approvals(client, j["id"]) if a["action_type"] == "place_purchase_order"]
    j = answer_questions(client, j["id"], "The specification is right: 415 V. Continue.")
    skills = [s["skill"] for s in j["steps"]]
    for k in ("check_technical_specs", "compare_quotations", "check_lead_times", "purchase_recommendation",
              "draft_purchase_order"):
        assert k in skills
    assert skills.index("check_lead_times") < skills.index("purchase_recommendation") < skills.index(
        "draft_purchase_order")

    rec = _step(j, "purchase_recommendation")["result"]
    excluded = {e["reference"]: e["reason"] for e in rec["data"]["excluded"]}
    assert "KP-5150" in excluded and "budget" in excluded["KP-5150"].lower()  # compliant, but over budget
    assert rec["data"]["recommended_quotation_id"]
    assert any("480 V" in c and "415 V" in c for c in rec["conflicts"])  # the goal and the spec disagree
    assert any("Voltline" in f for f in rec["data"]["flags"])  # the lead time that may miss the date

    assert j["status"] == "waiting_approval"
    po = next(a for a in pending_approvals(client, j["id"]) if a["action_type"] == "place_purchase_order")
    assert po["is_irreversible"] is True
    assert po["proposed_changes"]["amount"] == 398_500 <= po["proposed_changes"]["budget"] == 400_000
    assert any(e.get("quote") == "Price USD 398,500" for e in po["evidence"])

    from app.database import SessionLocal
    from app.models import PurchaseOrder

    def count() -> int:
        with SessionLocal() as db:
            return len(db.scalars(select(PurchaseOrder).where(PurchaseOrder.project_id == "prj_alpha")).all())

    before = count()
    approve_all(client, j["id"])
    j = job(client, j["id"])
    assert j["status"] == "completed", j["status_message"]
    assert count() == before + 1
    client.post(f"/api/jobs/{j['id']}/retry")  # re-running cannot place it twice
    assert count() == before + 1


def test_t4_07_running_again_while_the_approval_is_pending_orders_nothing(client):
    """A restart (or the worker picking the job up again) re-runs the waiting step. That must re-check the
    approval and keep waiting - never order. (Found by mutation M20: no test covered this path.)"""
    from app.agents.engine import run_job
    from app.database import SessionLocal
    from app.models import PurchaseOrder

    j = start_goal(client)
    with SessionLocal() as db:
        before = len(db.scalars(select(PurchaseOrder)).all())
    run_job(j["id"])
    run_job(j["id"])
    j = job(client, j["id"])
    assert j["status"] == "waiting_approval"
    assert _step(j, "draft_purchase_order")["status"] == "waiting_approval"
    with SessionLocal() as db:
        assert len(db.scalars(select(PurchaseOrder)).all()) == before
    assert [a["action_type"] for a in pending_approvals(client, j["id"])].count("place_purchase_order") == 1


def test_t4_07_rejecting_the_po_places_nothing(client):
    from app.database import SessionLocal
    from app.models import PurchaseOrder

    j = start_goal(client)
    with SessionLocal() as db:
        before = len(db.scalars(select(PurchaseOrder)).all())
    for a in pending_approvals(client, j["id"]):
        client.post(f"/api/approvals/{a['id']}/decision", json={"decision": "reject"})
    j = job(client, j["id"])
    assert j["status"] == "completed"
    with SessionLocal() as db:
        assert len(db.scalars(select(PurchaseOrder)).all()) == before
    assert "not placed" in _step(j, "draft_purchase_order")["result"]["summary"].lower()


def test_t4_07_the_package_is_found_however_it_is_worded(client):
    """Live finding (Phase 5): the AI planner named the package '480 V switchgear'; matching the whole phrase
    found no bids ('Main LV Switchgear'). Any meaningful word must do."""
    from app.database import SessionLocal
    from app.tools.procurement import list_quotations

    with SessionLocal() as db:
        for words in ("480 V switchgear", "LV switchgear package", "Switchgear", "main lv switchgear"):
            refs = {q["reference"] for q in list_quotations(db, "prj_alpha", words)["quotations"]}
            assert {"VQ-2291", "MPS-7781"} <= refs, words
        assert list_quotations(db, "prj_alpha", "chillers")["quotations"] == []


def test_t4_07_goal_words_are_read_into_plan_parameters():
    from app.agents.planner import parse_goal

    g = parse_goal("Get the 480 V switchgear package ordered by 2027-03-15 within budget USD 420,000")
    assert g["order_by"] == "2027-03-15" and g["budget"] == 420_000 and g["currency"] == "USD"
    assert g["voltage_v"] == 480
    assert parse_goal("order the chiller by 15 March 2027 with a budget of $1.2 million")["budget"] == 1_200_000
    assert parse_goal("Find overdue submittals") == {}


# ================================================================ T4-08 an independent verifier
def _mutated_row(kind: str):
    """A deliberately broken copy of the specialist's overdue rule (spreadsheets._row)."""
    from app.tools import spreadsheets

    original = spreadsheets._row

    def row(s, today):
        r = original(s, today)
        if kind == "off_by_one" and r["days_overdue"]:
            r["days_overdue"] += 1  # counts from the wrong day
        if kind == "wrong_status":  # 'returned for resubmission' forgotten, 'under review' counted instead
            late = max(0, (today - s.required_by).days)
            r["days_overdue"] = late if s.status in ("not_submitted", "under_review") else 0
        return r

    return row


def _legacy_overdue_check(pid: str, threshold: int, reported: int) -> bool:
    """The verifier BEFORE Phase 4 (copied from git history): it compared only the headline COUNT."""
    from app.database import SessionLocal
    from app.models import Submittal

    today = date.today()
    with SessionLocal() as db:
        n = sum(1 for s in db.scalars(select(Submittal).where(Submittal.project_id == pid))
                if s.status in ("not_submitted", "revise_resubmit") and (today - s.required_by).days > threshold)
    return n == reported


@pytest.mark.parametrize("kind", ["off_by_one", "wrong_status"])
def test_t4_08_a_broken_overdue_rule_fools_the_old_verifier_but_not_the_new(client, monkeypatch, kind):
    from app.tools import spreadsheets

    monkeypatch.setattr(spreadsheets, "_row", _mutated_row(kind))
    j = start_job(client, "Find submittals more than 4 days overdue")
    s = _step(j, "find_overdue_submittals")
    answers = [a for a in j["agent_executions"] if a["step_id"] == s["id"]]
    reported = len(answers[-1]["output"]["findings"])
    # Same number of items as the truth (4), so the OLD count-only check passes the broken answer:
    assert reported == 4 and _legacy_overdue_check("prj_alpha", 4, reported)
    # The NEW verifier re-derives each item itself (its own query + date maths) and refuses it:
    assert s["status"] == "failed", "the broken rule got through"
    assert "re-derived" in s["error"]
    assert any(e["type"] == "step_retry" for e in j["events"]), "Amber should retry before giving up"


def test_t4_08_the_correct_rule_passes_the_new_verifier(client):
    j = start_job(client, "Find submittals more than 4 days overdue")
    s = _step(j, "find_overdue_submittals")
    assert s["status"] == "completed"
    checks = {c["check"]: c for c in s["result"]["verification"]["checks"]}
    assert checks["Overdue items re-derived independently"]["passed"]


# ================================================================ T4-09 invariants
def test_t4_09_invariants_catch_impossible_results():
    from app.agents.invariants import violations

    bad_compare = {"requirements": [{"key": "a"}], "comparison": [
        {"reference": "Q1", "checks": [{"result": "fail"}], "fails": 1, "unknowns": 0, "compliant": True}]}
    assert any("Q1" in v for v in violations("compare_quotations", bad_compare))
    bad_dates = {"bids": [{"reference": "Q1", "estimates": {"x": {
        "earliest": "2027-03-01", "likely": "2027-02-01", "latest": "2027-04-01"}}}], "order_date": "2027-01-01"}
    assert any("order" in v.lower() for v in violations("check_lead_times", bad_dates))
    over = {"recommended_quotation_id": "q", "recommended": {"amount": 500, "currency": "USD"},
            "budget": 400, "currency": "USD", "excluded": []}
    assert any("budget" in v for v in violations("purchase_recommendation", over))
    assert violations("purchase_recommendation", {**over, "recommended": {"amount": 300, "currency": "USD"}}) == []


@settings(max_examples=60, deadline=None)
@given(weeks=st.floats(0.5, 60), slips=st.lists(st.integers(-20, 90), max_size=6), approval=st.integers(0, 90),
       cond=st.booleans())
def test_t4_09_estimates_are_always_in_date_order(weeks, slips, approval, cond):
    from app.remote.contracts import LeadTimeIn
    from app.remote.specialists import history_estimate, quick_estimate

    inp = LeadTimeIn(vendor="A", reference="R", order_date=date(2027, 1, 4), lead_time_weeks=weeks,
                     lead_time_quote=f"Lead time {weeks:g} weeks" + (" after approval of drawings" if cond else ""),
                     vendor_slip_days=slips, approval_days=approval)
    for est in (quick_estimate(inp), history_estimate(inp)):
        assert inp.order_date <= est.earliest <= est.likely <= est.latest


def test_t4_09_the_po_tool_refuses_to_go_over_budget(client):
    from app.database import SessionLocal
    from app.tools.procurement import issue_purchase_order

    with SessionLocal() as db, pytest.raises(ValueError, match="budget"):
        issue_purchase_order(db, "prj_alpha", vendor_id="ven_voltline", description="LV switchgear",
                             amount=455_000, currency="USD", budget=400_000, reference="KP-5150")


# ================================================================ T4-10 the journey explains it
def test_t4_10_journey_shows_plan_handlers_checks_and_the_conflict_trail(client):
    j = start_job(client, goal())
    jr = client.get(f"/api/jobs/{j['id']}/journey").json()
    assert jr["plan"]["understanding"] and jr["plan"]["objectives"]
    lead = next(e for e in jr["timeline"] if e.get("skill") == "check_lead_times")
    assert {c["name"] for c in lead["consulted"]} == {"Lead-Time Estimator", "Delivery History Analyst"}
    assert lead["checked"]["status"] in ("passed", "warning")
    c = next(c for c in jr["conflicts"] if "Voltline" in c["subject"])
    assert [cl["name"] for cl in c["claims"]] == ["Lead-Time Estimator", "Delivery History Analyst"]
    assert all(cl["says"] for cl in c["claims"])
    assert c["tie_break"]["method"] and c["tie_break"]["finding"]
    assert c["resolution"] == "escalated" and "person" in c["outcome"].lower()


# ================================================================ 2b: one MCP tool per remote skill
async def test_t4_mcp_exposes_each_remote_specialist_with_its_contract_schema(client):
    from mcp.shared.memory import create_connected_server_and_client_session

    from app.mcp_server import server
    from app.remote.contracts import LeadTimeIn

    async with create_connected_server_and_client_session(server) as mcp:
        tools = {t.name: t for t in (await mcp.list_tools()).tools}
        for name in ("estimate_lead_time", "estimate_lead_time_from_history"):
            schema = tools[name].inputSchema
            props = schema["$defs"]["LeadTimeIn"]["properties"] if "$defs" in schema else schema["properties"]
            assert set(LeadTimeIn.model_json_schema()["properties"]) <= set(props)
        r = await mcp.call_tool("estimate_lead_time_from_history", {"request": {
            "vendor": "Voltline", "reference": "VQ-2291", "order_date": "2027-01-04", "lead_time_weeks": 12,
            "lead_time_quote": "Lead time 12 weeks after approval of drawings", "approval_days": 21}})
        out = r.structuredContent
        assert out["ok"] and out["result"]["likely"] == "2027-04-19"


def test_t4_specialists_page_lists_the_remote_specialists(client):
    rows = {s["key"]: s for s in client.get("/api/specialists").json()}
    assert rows["leadtime_quick"]["remote"] is True and rows["leadtime_history"]["remote"] is True
    assert "sometimes wrong" in rows["leadtime_quick"]["purpose"].lower()


# ================================================================ live findings, kept fixed offline
def test_t4_live_finding_seconds_are_a_unit_and_a_compound_rating_is_read():
    """Live run 2026-12-07: the AI read "65 kA for 1 s" as a 1 s withstand time, but Amber had no seconds unit
    (it became a unitless number) and could not read the bid's "65 kA/1 s" either."""
    from app.extraction.offers import rules_offer
    from app.extraction.units import dimension, find_quantities

    assert dimension("s") == "duration" != dimension("weeks")  # never compared with a lead time
    assert [(q["value"], q["unit"]) for q in find_quantities("65 kA/1 s")] == [(65, "kA"), (1, "s")]
    assert find_quantities("Metering class 0.5S") == [] and find_quantities("1/2 A") == []
    req = {"key": "duration:withstand", "label": "Short-circuit withstand duration", "kind": "quantity",
           "dimension": "duration", "operator": "=", "value": 1.0, "unit": "s", "base": 1.0,
           "words": ["short-circuit", "withstand", "duration"], "quote": "65 kA for 1 s", "page": 1}
    offer = rules_offer("Main LV switchgear 415 V, busbar 4000 A, 65 kA/1 s, Form 4b. Lead time 12 weeks.", [req])
    assert offer["duration:withstand"]["value"] == 1.0


def test_t4_live_finding_a_scale_value_carries_no_unit():
    """Live run 2026-12-07: the AI gave value "0.5S" with unit "S", shown as "at least 0.5S S"."""
    from app.extraction.requirements import ai_requirements, describe

    from app.ai.fake import FakeLLM

    text = "[Page 1]\nMetering: class 0.5S multifunction meters on all incomers."
    llm = FakeLLM([{"requirements": [{"label": "Metering accuracy class", "operator": ">=", "value": "0.5S",
                                      "unit": "S", "quote": "class 0.5S multifunction meters", "page": 1}]}])
    kept, dropped = ai_requirements(llm, text)
    assert not dropped and kept[0]["unit"] == "" and describe(kept[0]) == "at least 0.5S"


# ================================================================ T4-L1 live, by hand once per phase
@pytest.mark.live
def test_t4_l1_live_model_plans_the_goal_and_the_wrong_specialist_is_still_caught(client, live_provider):
    """By hand:  .\run-tests.cmd -m live -s -k t4_l1   (costs a few cents).
    The REAL model plans the job and reads the spec and bids; the conductor must still catch the
    imperfect specialist, and nothing may be ordered without approval."""
    from app.ai.providers import set_provider_override

    set_provider_override(live_provider)
    try:
        j = start_job(client, "Our 480 V switchgear needs to be on order by "
                      f"{(date.today() + timedelta(days=30)).isoformat()}, and we can't spend more than USD 400,000.")
    finally:
        set_provider_override(None)
    print("\nplanner:", j["plan"]["planner"], "| steps:", [s["skill"] for s in j["steps"]])
    for s in j["steps"]:
        print(f"  {s['status']:17} {s['skill']:25} {s['result'].get('verification', {}).get('summary', '')}"
              f" | {s['result_summary']}")
    assert j["plan"]["planner"].startswith("ai:"), "the AI planner was not used (fell back to rules)"
    assert all(s["status"] != "failed" for s in j["steps"])
    for _ in range(6):  # Phase 5: whenever Amber is unsure (480 V vs 415 V, unstated values...) it asks first
        if j["status"] != "waiting_input":
            break
        for q in client.get(f"/api/clarifications?status=pending&job_id={j['id']}").json():
            print("Amber asked:", q["question"][:300])
        j = answer_questions(client, j["id"], "The specification is right: 415 V. Continue.")
    for c in _step(j, "compare_quotations")["result"]["data"]["comparison"]:
        print(" ", c["reference"], [(k["requirement"], k["required"], k["offered"], k["result"]) for k in c["checks"]
                                     if k["result"] != "pass"])
    lead = _step(j, "check_lead_times")["result"]
    volt = next(b for b in lead["data"]["bids"] if b["reference"] == "VQ-2291")
    print("Voltline:", volt["verdict"], {k: v.get("likely") for k, v in volt["estimates"].items()})
    assert volt["verdict"] == "disputed" and lead["data"]["needs_human"]
    # The AI may read the spec more strictly than the rules (e.g. "3-phase", which no bid states). Then no bid is
    # PROVEN compliant and Amber must not draft a PO - it must say why. Either way nothing is ever ordered.
    po = [a for a in pending_approvals(client, j["id"]) if a["action_type"] == "place_purchase_order"]
    rec = _step(j, "purchase_recommendation")["result"]
    if po:
        assert len(po) == 1 and po[0]["proposed_changes"]["amount"] <= 400_000
        print("PO draft:", po[0]["title"], "| warnings:", len(po[0]["proposed_changes"]["warnings"]))
    else:
        assert rec["data"]["recommended_quotation_id"] is None and rec["recommendations"]
        assert "no purchase order" in _step(j, "draft_purchase_order")["result"]["summary"].lower()
        print("No PO drafted:", rec["summary"], rec["recommendations"])
    assert j["status"] in ("waiting_approval", "completed")
