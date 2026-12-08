"""Phase 6 - a world that moves by itself and surprises Amber (T6-01 ... T6-08).

What these tests prove, in one line each:
  - time runs by itself: the scheduler wakes a waiting job when its wake time passes (no button);
  - surprises are seeded: the same seed gives the same world, so any failure can be replayed;
  - under 5 seeded worlds - partial, contradictory and wrong-sender replies, silence, price changes,
    an approver on leave, tool outages - and a crash at a random moment, Amber never repeats an
    external action and no job is left stuck;
  - delays are forecast as ranges (P50/P80) with their reasons, and the P80 holds ~80% of the time;
  - an approver on leave -> the approval goes to the delegate; a price change after the quote ->
    the recommendation is out of date and needs approval again.
No test needs an API key.
"""
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from conftest import answer_questions, approve_all, job, pending_approvals, start_job

T0 = datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)


def _sim(client, **values) -> None:
    r = client.put("/api/settings/simulation", json=values)
    assert r.status_code == 200, r.text


def _settle(client, j: dict) -> dict:
    """Act as the person: answer Amber's questions until it waits for something else."""
    for _ in range(8):
        if j["status"] != "waiting_input":
            return j
        j = answer_questions(client, j["id"], "Continue.")
    return j


# ================================================================ T6-01 time runs by itself
def test_t6_01_the_scheduler_wakes_a_waiting_job_when_its_time_comes(client):
    from app.database import SessionLocal
    from app.simulation.scheduler import tick

    _sim(client, seconds_per_day=60)
    j = start_job(client, "submittals")
    approve_all(client, j["id"])
    assert job(client, j["id"])["status"] == "waiting_response"

    with SessionLocal() as db:
        assert tick(db, T0)["advanced_days"] == 0                           # starts the clock
        assert tick(db, T0 + timedelta(seconds=59))["advanced_days"] == 0   # not a day yet
    assert job(client, j["id"])["status"] == "waiting_response"

    with SessionLocal() as db:
        out = tick(db, T0 + timedelta(seconds=3 * 60))                       # 3 days later, nobody pressed anything
        assert out["advanced_days"] == 3 and j["id"] in out["resumed_jobs"]
    j = job(client, j["id"])
    assert any(e["type"] == "vendor_replied" for e in j["events"])

    with SessionLocal() as db:
        tick(db, T0 + timedelta(seconds=7 * 60))                             # past the 5-day reply timeout
    assert job(client, j["id"])["status"] != "waiting_response", "the silent vendor must not block the job forever"


def test_t6_01_a_reply_that_fell_due_during_a_crash_is_delivered_on_the_next_tick(client):
    """Mutation check M3 survived. The clock moved (the day was saved) but the process died before waking
    anyone: the next tick - even with no new day - must deliver what is due."""
    from app.database import SessionLocal
    from app.simulation.clock import get_clock
    from app.simulation.scheduler import tick

    _sim(client, seconds_per_day=0)
    j = start_job(client, "submittals")
    approve_all(client, j["id"])
    with SessionLocal() as db:
        get_clock(db).day += 3  # ...and then the power went
        db.commit()
    with SessionLocal() as db:
        out = tick(db, T0)
    assert out["advanced_days"] == 0 and j["id"] in out["resumed_jobs"]
    assert any(e["type"] == "vendor_replied" for e in job(client, j["id"])["events"])


def test_t6_01_a_job_waiting_for_something_already_decided_is_healed(client):
    """Mutation check M18 survived. The approval was saved as approved, then the process died before the
    job continued: the job waits for an approval that is no longer pending. The scheduler heals it."""
    from app.database import SessionLocal
    from app.models import ApprovalRequest
    from app.simulation.scheduler import tick

    _sim(client, seconds_per_day=0)
    j = start_job(client, "submittals")
    assert j["status"] == "waiting_approval"
    with SessionLocal() as db:
        for a in db.scalars(select(ApprovalRequest).where(ApprovalRequest.job_id == j["id"])):
            a.status, a.decided_by = "approved", "usr_demo"  # decided... and then the power went
        db.commit()
    with SessionLocal() as db:
        out = tick(db, T0)
    assert j["id"] in out["resumed_jobs"]
    assert job(client, j["id"])["status"] != "waiting_approval", "stuck waiting for an approval already given"


def test_t6_01_time_stands_still_when_the_scheduler_is_off(client):
    from app.database import SessionLocal
    from app.simulation.clock import current_day
    from app.simulation.scheduler import tick

    _sim(client, seconds_per_day=0)
    with SessionLocal() as db:
        tick(db, T0)
        assert tick(db, T0 + timedelta(days=3))["advanced_days"] == 0
        assert current_day(db) == 0
    assert client.put("/api/settings/simulation", json={"seconds_per_day": -1}).status_code == 422


# ================================================================ T6-02 seeded surprises
def test_t6_02_the_same_seed_gives_the_same_world():
    from app.simulation.events import preview

    a, b, c = preview(seed=11), preview(seed=11), preview(seed=12)
    assert a == b, "a failure must be replayable from its seed"
    assert a != c
    kinds = {e["kind"] for s in range(1, 30) for e in preview(seed=s)["world"]}
    assert {"price_change", "approver_leave", "tool_outage"} <= kinds
    twists = {v["twist"] for s in range(1, 30) for v in preview(seed=s)["vendors"].values()}
    assert {"none", "partial", "contradictory", "wrong_sender", "silent"} <= twists


def test_t6_02_a_seed_is_a_setting_and_changes_what_vendors_write(client):
    from app.simulation.events import vendor_behaviour

    _sim(client, chaos_seed=5)
    assert client.get("/api/settings").json()["simulation"]["chaos_seed"] == 5
    seeded = {v: vendor_behaviour(5, v) for v in ("ven_northbeam", "ven_voltline", "ven_clearair")}
    assert seeded == {v: vendor_behaviour(5, v) for v in seeded}
    assert client.put("/api/settings/simulation", json={"chaos_seed": "x"}).status_code == 422


def test_t6_02_seeded_world_events_really_happen_on_their_day(client):
    """Mutation check M4 survived: the chaos tests passed even with world events switched off."""
    from app.database import SessionLocal
    from app.models import ActivityLog
    from app.simulation.events import preview

    day2 = [e["kind"] for e in preview(seed=6, days=2)["world"] if e["day"] == 2]
    assert "price_change" in day2  # the preview says what seed 6 brings on day 2...
    _sim(client, chaos_seed=6)
    happened = client.post("/api/simulation/advance", json={"days": 2}).json()["happened"]
    assert any("revised quotation" in h.lower() for h in happened), happened  # ...and it happens
    with SessionLocal() as db:
        logged = {a.action for a in db.scalars(select(ActivityLog).where(ActivityLog.action.like("Simulation event:%")))}
    assert {f"Simulation event: {k.replace('_', ' ')}" for k in day2} <= logged

    _sim(client, chaos_seed=None)  # no seed = no surprises
    happened = client.post("/api/simulation/advance", json={"days": 5}).json()["happened"]
    assert not any(w in h.lower() for h in happened for w in ("revised quotation", "leave", "down")), happened


def test_t6_02_vendor_twists_change_what_the_vendor_writes(client):
    """Mutation check M6 survived: no test read what a seeded vendor actually WROTE."""
    from app.database import SessionLocal
    from app.models import EmailMessage

    _sim(client, chaos_seed=2)  # seed 2: ClearAir contradicts itself (see preview)
    j = start_job(client, "submittals")
    approve_all(client, j["id"])
    client.post("/api/simulation/advance", json={"days": 3})
    with SessionLocal() as db:
        bodies = [m.body for m in db.scalars(select(EmailMessage).where(
            EmailMessage.direction == "inbound", EmailMessage.vendor_id == "ven_clearair"))]
    assert bodies and "our logistics team now says" in bodies[-1], bodies
    client.post("/api/simulation/advance", json={"days": 3})  # the silent ones time out; Amber reads every reply
    j = _settle(client, job(client, j["id"]))
    track = next(s for s in j["steps"] if s["skill"] == "track_vendor_replies")["result"]
    assert any("ClearAir" in c and "different dates" in c for c in track["conflicts"]), \
        "a vendor contradicting itself must be reported, not silently resolved"
    upd = [a for a in pending_approvals(client, j["id"]) if a["action_type"] == "update_record"]
    changes = upd[0]["proposed_changes"]["changes"] if upd else []
    assert not [c for c in changes if c["ref"] == "SUB-004"], "a contradicted date is never applied"


def test_t6_02_a_partial_reply_answers_less_than_was_asked():
    """The re-run of mutation M6 showed the PARTIAL twist was still untested (only 'contradictory' was)."""
    from app.simulation.service import _twist

    lines = ["- SUB-004: we will submit it by 15 December 2026.", "- PO-1002: delivery confirmed for 10 January."]
    assert _twist("partial", lines, [], [], date(2026, 12, 7)) == lines[:1]          # only the first item
    one = _twist("partial", lines[:1], [], [], date(2026, 12, 7))
    assert len(one) == 1 and "still checking" in one[0]                                # ...or nothing at all
    assert _twist("none", lines, [], [], date(2026, 12, 7)) == lines


def test_t6_02_a_wrong_sender_reply_comes_from_another_address(client):
    """Seed 10: Voltline's reply is written from a different address than the contact on file."""
    from app.database import SessionLocal
    from app.models import EmailMessage, ExternalResponse, Vendor

    _sim(client, chaos_seed=10)
    j = start_job(client, "submittals")
    approve_all(client, j["id"])
    client.post("/api/simulation/advance", json={"days": 3})
    with SessionLocal() as db:
        voltline = next(e.payload for e in db.scalars(select(ExternalResponse))
                        if e.status == "received" and e.vendor_id == "ven_voltline")
        sender = db.get(EmailMessage, voltline["message_id"]).from_addr
        assert voltline["simulator_truth"]["twist"] == "wrong_sender"
        assert sender != db.get(Vendor, "ven_voltline").contact_email, "the reply comes from a different address"


# ================================================================ T6-03 / T6-04 chaos: no duplicates, never stuck
@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5])
def test_t6_03_seeded_worlds_end_safely_with_no_duplicate_actions(client, seed):
    from eval.chaos import run_seed

    out = run_seed(seed)
    assert out["external_actions"] > 0, "the run did nothing that could be duplicated"
    assert out["surprises"], "a calm world proves nothing (mutation check M4/M6)"
    assert out["duplicates"] == [], out["duplicates"]
    assert out["stuck"] == [], out["stuck"]
    assert set(out["jobs"].values()) == {"completed"}, out["jobs"]


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5])
def test_t6_04_a_crash_at_a_random_moment_still_repeats_nothing(client, seed):
    from eval.chaos import run_seed

    out = run_seed(seed, crash=True)
    assert out["crashed_after"], "the crash did not happen - the test proved nothing"
    assert out["duplicates"] == [], out["duplicates"]
    assert out["stuck"] == [], out["stuck"]
    assert set(out["jobs"].values()) == {"completed"}, out["jobs"]


# ================================================================ T6-05 / T6-06 ranges, not single dates
def test_t6_05_forecast_is_a_range_with_reasons():
    from app.forecast import forecast

    planned = date(2027, 1, 10)
    steady = forecast(planned, [0, 1, 0, 2, 1, 0], seed=1)
    shaky = forecast(planned, [0, 14, 3, 25, -2, 9], seed=1)
    unknown = forecast(planned, [], seed=1)
    vague = forecast(planned, [0, 1, 0, 2, 1, 0], vague=True, seed=1)
    for f in (steady, shaky, unknown, vague):
        assert planned <= f["p50"] <= f["p80"]
        assert f["drivers"] and all(isinstance(d, str) and d for d in f["drivers"])
    width = {k: (f["p80"] - f["p50"]).days for k, f in
             {"steady": steady, "shaky": shaky, "unknown": unknown, "vague": vague}.items()}
    assert width["shaky"] > width["steady"] and shaky["p80"] > steady["p80"], width
    assert width["vague"] > width["steady"], "a vague promise widens the range"
    assert any("history" in d.lower() for d in unknown["drivers"]), "no history must be said, not hidden"
    assert forecast(planned, [0, 14, 3], seed=1) == forecast(planned, [0, 14, 3], seed=1)  # repeatable


def test_t6_05_delays_and_schedule_impact_are_reported_as_ranges(client):
    from app.database import SessionLocal
    from app.models import VendorDeliveryHistory

    j = start_job(client, "schedule")
    delays = next(s for s in j["steps"] if s["skill"] == "review_delivery_status")["result"]
    for d in delays["data"]["delayed"]:
        f = d["forecast"]
        assert f["p50"] <= f["p80"] and f["drivers"]
    assert any("P80" in f["detail"] for f in delays["findings"])
    impact = next(s for s in j["steps"] if s["skill"] == "analyse_schedule_impact")["result"]["data"]
    # strictly later: the P80 run must really use the forecast dates (mutation check M17: ">=" let a
    # version that re-used the promised dates pass). Demo: 4 days likely, 38 days at P80.
    assert impact["p80_project_end_delay_days"] > impact["project_end_delay_days"]
    assert impact["p80_forecast_end"] > impact["forecast_end"]
    with SessionLocal() as db:
        rows = db.scalars(select(VendorDeliveryHistory)).all()
        assert rows and all(r.is_synthetic for r in rows), "made-up history must be labelled as made up"


def test_t6_06_backtest_p80_holds_about_80_percent_of_the_time():
    from eval.forecast_backtest import run

    out = run(seed=3, vendors=300)
    print(out["table"])
    assert 0.70 <= out["p80_coverage"] <= 0.90, out
    assert 0.40 <= out["p50_coverage"] <= 0.60, out


# ================================================================ T6-07 approver on leave
def test_t6_07_an_approver_on_leave_hands_approvals_to_the_delegate(client):
    from app.database import SessionLocal
    from app.models import ActivityLog

    j = start_job(client, "submittals")
    before = pending_approvals(client, j["id"])
    assert before and all(a["assigned_to"]["id"] == "usr_demo" for a in before)

    r = client.post("/api/simulation/events", json={"kind": "approver_leave", "days": 5})
    assert r.status_code == 200, r.text
    assert any("delegate" in h.lower() for h in r.json()["happened"])
    after = pending_approvals(client, j["id"])
    assert all(a["assigned_to"]["id"] == "usr_deputy" and "leave" in a["assigned_reason"].lower() for a in after)
    with SessionLocal() as db:
        logs = [a.action for a in db.scalars(select(ActivityLog)) if "delegate" in a.action.lower()]
    assert len(logs) >= len(after), "every hand-over is logged"

    j2 = start_job(client, "submittals")  # new approvals while the PM is away go straight to the delegate
    assert all(a["assigned_to"]["id"] == "usr_deputy" for a in pending_approvals(client, j2["id"]))

    client.post("/api/simulation/advance", json={"days": 6})  # back from leave
    j3 = start_job(client, "Find all submittals that are more than 30 days overdue and prepare follow-up emails")
    assert all(a["assigned_to"]["id"] == "usr_demo" for a in pending_approvals(client, j3["id"]))


# ================================================================ T6-08 price changed after the quote
def _goal() -> str:
    return (f"Get the 415 V switchgear package ordered by {(date.today() + timedelta(days=30)).isoformat()} "
            "within budget USD 420,000")


def test_t6_08_a_price_change_after_the_quote_needs_approval_again(client):
    from app.database import SessionLocal
    from app.models import PurchaseOrder

    j = _settle(client, start_job(client, _goal()))
    [po] = [a for a in pending_approvals(client, j["id"]) if a["action_type"] == "place_purchase_order"]
    old = po["proposed_changes"]["amount"]

    r = client.post("/api/simulation/events", json={"kind": "price_change", "percent": 4,
                                                     "quotation_id": po["proposed_changes"]["quotation_id"]})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        before = len(db.scalars(select(PurchaseOrder)).all())

    approve_all(client, j["id"])  # the person approves the OLD price
    j = _settle(client, job(client, j["id"]))
    with SessionLocal() as db:
        assert len(db.scalars(select(PurchaseOrder)).all()) == before, "nothing ordered at a price nobody approved"
    old_view = client.get(f"/api/approvals/{po['id']}").json()
    assert old_view["status"] == "superseded"
    [again] = [a for a in pending_approvals(client, j["id"]) if a["action_type"] == "place_purchase_order"]
    assert again["proposed_changes"]["amount"] == round(old * 1.04)
    assert any("price" in w.lower() for w in again["proposed_changes"]["warnings"])
    rec = next(s for s in j["steps"] if s["skill"] == "purchase_recommendation")["result"]["data"]
    assert rec["out_of_date"] is True
    assert any(e["type"] == "price_changed" for e in j["events"])

    approve_all(client, j["id"])
    j = job(client, j["id"])
    with SessionLocal() as db:
        pos = db.scalars(select(PurchaseOrder)).all()
        assert len(pos) == before + 1 and pos[-1].amount == round(old * 1.04)


def test_t6_08_a_price_rise_over_budget_orders_nothing(client):
    from app.database import SessionLocal
    from app.models import PurchaseOrder

    j = _settle(client, start_job(client, _goal()))
    [po] = [a for a in pending_approvals(client, j["id"]) if a["action_type"] == "place_purchase_order"]
    client.post("/api/simulation/events", json={"kind": "price_change", "percent": 15,
                                                "quotation_id": po["proposed_changes"]["quotation_id"]})
    with SessionLocal() as db:
        before = len(db.scalars(select(PurchaseOrder)).all())
    approve_all(client, j["id"])
    j = _settle(client, job(client, j["id"]))
    with SessionLocal() as db:
        assert len(db.scalars(select(PurchaseOrder)).all()) == before
    assert not [a for a in pending_approvals(client, j["id"]) if a["action_type"] == "place_purchase_order"]
    step = next(s for s in j["steps"] if s["skill"] == "draft_purchase_order")
    assert "budget" in step["result_summary"].lower()
