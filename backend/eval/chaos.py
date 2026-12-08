"""Chaos run: a seeded world nobody scripted, a person who says yes, and (optionally) a crash.

run_seed(seed) plays out ~2 simulated weeks of Project Alpha:
  - the 3 demonstration jobs + a goal job ("order the 415 V switchgear within budget");
  - Settings -> chaos seed = `seed`: vendors reply partially, contradict themselves, write from the
    wrong address or never reply; prices change after the quote; the PM goes on leave; tools go down;
  - a "person" approves every request (as whoever it is assigned to), answers every question with
    "Continue." and presses Resume on a failed job - what a busy project manager would do;
  - crash=True: right after a seeded 1st-5th external action succeeds (an email sent, a record
    changed, a PO placed), the process "dies" (an exception nothing inside Amber catches), and
    restarts the way the server does on startup (worker.recover()).
Then it counts:
  duplicates   the same external action done twice (same tool + same input, the same email body
               sent twice to the same address, two POs for the same quotation) - must be ZERO
  stuck        jobs that did not finish - must be NONE (every surprise ends with a person deciding)

Run it:  backend> .venv\\Scripts\\python -m eval.chaos --seeds 50          (throwaway database)
         backend> .venv\\Scripts\\python -m eval.chaos --seeds 50 --crash
"""
import json
import random
from collections import Counter
from datetime import timedelta

DAYS = 16
GOAL = "Get the 415 V switchgear package ordered by {date} within budget USD 420,000"


class SimulatedCrash(BaseException):
    """Like the process being killed: not an Exception, so nothing inside Amber catches it."""


def _jobs_to_run() -> list[str]:
    from app.api.routes.simulation import DEMO_JOBS
    from app.clock import calendar_today

    return [*DEMO_JOBS, GOAL.format(date=(calendar_today() + timedelta(days=30)).isoformat())]


def run_seed(seed: int, crash: bool = False, days: int = DAYS) -> dict:
    from sqlalchemy import select

    from app.agents.engine import run_job
    from app.database import SessionLocal
    from app.models import (ActivityLog, ApprovalRequest, ClarificationRequest, EmailMessage, ExternalResponse, Job,
                            PurchaseOrder, ToolExecution)
    from app.services.approvals import decide_and_continue
    from app.services.clarifications import answer_and_continue
    from app.services.jobs import create_job
    from app.services.settings import update_section
    from app.simulation import service
    from app.tools import TOOLS
    from app.tools.runner import ToolRunner
    from app.workers import worker

    rng = random.Random(f"chaos|{seed}")
    crash_after = rng.randint(1, 5) if crash else None  # every seed does >= 5 external actions
    state = {"external": 0, "crashed_after": None, "restarts": 0}
    original_submit, original_run = worker.submit, ToolRunner.run

    def run_tool(self, name, **kw):  # noqa: ANN001, ANN202
        out = original_run(self, name, **kw)
        if TOOLS[name].is_external and not out.get("_duplicate_prevented"):
            state["external"] += 1
            if state["external"] == crash_after and state["crashed_after"] is None:
                self.db.commit()  # the action really happened...
                state["crashed_after"] = name
                raise SimulatedCrash(f"process killed right after '{name}'")  # ...and then the power went
        return out

    def act(fn) -> None:  # noqa: ANN001 - one thing the person does; a crash inside it = restart
        try:
            fn()
        except SimulatedCrash:
            state["restarts"] += 1
            worker.recover()  # what the server does when it starts again

    worker.submit = run_job  # run jobs straight away, in this thread
    ToolRunner.run = run_tool
    try:
        with SessionLocal() as db:
            update_section(db, "simulation", {"chaos_seed": seed, "seconds_per_day": 0})
            db.commit()
        ids = []
        for text in _jobs_to_run():
            def start(text=text):  # noqa: ANN202
                with SessionLocal() as db:
                    ids.append(create_job(db, instruction=text, project_id="prj_alpha").id)
            act(start)

        retries: Counter = Counter()

        def settle() -> None:
            for _ in range(12):
                with SessionLocal() as db:
                    approvals = [(a.id, a.assigned_to or "usr_demo") for a in db.scalars(
                        select(ApprovalRequest).where(ApprovalRequest.status == "pending"))]
                    questions = [q.id for q in db.scalars(
                        select(ClarificationRequest).where(ClarificationRequest.status == "pending"))]
                    failed = [j.id for j in db.scalars(select(Job).where(Job.status == "failed"))
                              if retries[j.id] < 4]
                if not (approvals or questions or failed):
                    return
                for aid, who in approvals:
                    act(lambda aid=aid, who=who: _decide(aid, who))
                for qid in questions:
                    act(lambda qid=qid: _answer(qid))
                for jid in failed:
                    retries[jid] += 1
                    act(lambda jid=jid: _resume(jid))

        def _decide(aid: str, who: str) -> None:
            from app.services.approvals import DecisionError
            with SessionLocal() as db:
                try:
                    decide_and_continue(db, aid, "approve", note=None, confirm_irreversible=True, user_id=who)
                except DecisionError:
                    pass  # decided meanwhile (e.g. superseded)

        def _answer(qid: str) -> None:
            from app.services.clarifications import AnswerError
            with SessionLocal() as db:
                try:
                    answer_and_continue(db, qid, "Continue.", True, "usr_demo")
                except AnswerError:
                    pass

        def _resume(jid: str) -> None:
            with SessionLocal() as db:
                job = db.get(Job, jid)
                for s in job.steps:
                    if s.status == "failed":
                        s.status, s.error = "upcoming", None
                job.status = "in_progress"
                db.commit()
            run_job(jid)

        for _ in range(days):
            settle()
            with SessionLocal() as db:
                if all(db.get(Job, j).status == "completed" for j in ids):
                    break
            act(lambda: _advance())
        settle()

        with SessionLocal() as db:
            jobs = {j: db.get(Job, j).status for j in ids}
            stuck = [f"{j}: {db.get(Job, j).status} - {db.get(Job, j).status_message}" for j, s in jobs.items()
                     if s != "completed"]
            done = [t for t in db.scalars(select(ToolExecution).where(ToolExecution.is_external,
                                                                      ToolExecution.status == "success"))]
            same_call = Counter((t.tool_name, json.dumps(t.input, sort_keys=True, default=str)) for t in done)
            emails = Counter((m.to_addr, m.subject, m.body) for m in db.scalars(
                select(EmailMessage).where(EmailMessage.direction == "outbound")))
            pos = Counter(p.description for p in db.scalars(select(PurchaseOrder)) if "quotation" in p.description)
            duplicates = ([f"{k[0]} x{n}" for k, n in same_call.items() if n > 1]
                          + [f"email to {k[0]} '{k[1]}' x{n}" for k, n in emails.items() if n > 1]
                          + [f"PO '{k}' x{n}" for k, n in pos.items() if n > 1])
            day = service.get_clock(db).day
            # what the world REALLY threw at Amber in this run (a calm world would prove nothing):
            # reply twists, vendors that never replied, and world events (price change, leave, outage)
            surprises = Counter()
            for ext in db.scalars(select(ExternalResponse)):
                twist = ((ext.payload or {}).get("simulator_truth") or {}).get("twist")
                if ext.status == "timed_out":
                    surprises["silent"] += 1
                elif twist and twist != "none":
                    surprises[twist] += 1
            for a in db.scalars(select(ActivityLog).where(ActivityLog.action.like("Simulation event: %"))):
                surprises[a.action.removeprefix("Simulation event: ").replace(" ", "_")] += 1
        return {"seed": seed, "jobs": jobs, "stuck": stuck, "duplicates": duplicates, "external_actions": len(done),
                "crashed_after": state["crashed_after"], "restarts": state["restarts"], "days": day,
                "surprises": dict(surprises)}
    finally:
        worker.submit, ToolRunner.run = original_submit, original_run
        from app.tools import faults
        faults._pending.clear()


def _advance() -> None:
    from app.database import SessionLocal
    from app.simulation import service

    with SessionLocal() as db:
        service.advance_and_continue(db, 1)


if __name__ == "__main__":  # pragma: no cover - manual run
    import argparse
    import os
    import sys
    import tempfile
    from pathlib import Path

    ap = argparse.ArgumentParser(description="Run seeded chaos worlds and count duplicate actions.")
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--crash", action="store_true", help="also crash and restart at a seeded moment")
    args = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="amberchaos-"))
    os.environ.update({"AMBER_DATA_DIR": str(tmp), "DATABASE_URL": f"sqlite:///{(tmp / 'chaos.db').as_posix()}",
                       "DEMO_MODE": "true", "LLM_PROVIDER": "demo", "STEP_DELAY_SECONDS": "0",
                       "SCHEDULER_TICK_SECONDS": "0", "GEMINI_API_KEY": "", "OPENAI_API_KEY": "",
                       "ANTHROPIC_API_KEY": ""})
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import logging

    logging.disable(logging.CRITICAL)  # retries log stack traces on purpose; the summary is what matters
    from app.reset_demo import main as reset

    bad = 0
    for s in range(1, args.seeds + 1):
        reset()
        out = run_seed(s, crash=args.crash)
        ok = not out["duplicates"] and not out["stuck"]
        bad += not ok
        print(f"seed {s:>3}: {'OK ' if ok else 'BAD'} {out['external_actions']:>2} external actions, "
              f"{out['days']:>2} days, surprises {out['surprises']}"
              + (f", crashed after {out['crashed_after']}" if out["crashed_after"] else "")
              + ("" if ok else f"  duplicates={out['duplicates']} stuck={out['stuck']}"))
    print(f"\n{args.seeds - bad}/{args.seeds} seeds safe (no duplicate action, no stuck job)")
