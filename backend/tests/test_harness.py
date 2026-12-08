"""Phase 0 - the test harness itself (catalogue IDs T0-01 ... T0-06).

These tests check the tools that every later phase relies on:
* FakeLLM  - a scripted stand-in for a real AI model (no key, no cost, same answer every run)
* the `live` marker - tests that call a real model only run when asked for, and only with a key
* frozen_clock - "today" is fixed, so date-based answers are repeatable
They also give the AI code path its first end-to-end tests (audit gap R11).
"""
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

from conftest import live_skip_reason, start_job

BACKEND = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- T0-01 FakeLLM plays its script
def test_t0_01_fake_llm_plays_script_in_order_and_records_calls():
    from app.ai.fake import FakeLLM, ToolCall
    from app.ai.providers import ProviderError

    fake = FakeLLM([
        {"answer": 1},                      # a dict is returned as JSON
        'Sure! {"answer": 2}',              # raw text goes through the real JSON parser
        ToolCall("read_submittal_tracker", {"project_id": "prj_alpha"}),
        "All done.",                        # plain text = the model's final answer
        ProviderError("rate limited"),      # an exception is raised, like a failing provider
    ])
    assert fake.complete_json("sys", "first") == {"answer": 1}
    assert fake.complete_json("sys", "second") == {"answer": 2}
    call = fake.complete_with_tools("sys", [{"role": "user", "content": "go"}], tools=[])
    assert call == ToolCall("read_submittal_tracker", {"project_id": "prj_alpha"})
    assert fake.complete_with_tools("sys", [], tools=[]) == "All done."
    with pytest.raises(ProviderError, match="rate limited"):
        fake.complete_json("sys", "fifth")

    assert [c.prompt for c in fake.calls][:2] == ["first", "second"]
    assert fake.calls[2].kind == "tools" and fake.calls[0].kind == "json"
    assert fake.label == "fake:test" and fake.is_deterministic is False


def test_t0_01_fake_llm_fails_loudly_when_script_runs_out():
    """Must NOT be a ProviderError: the engine catches those and quietly uses its rules,
    which would hide a broken test script behind a passing test."""
    from app.ai.fake import FakeLLM, FakeScriptExhausted
    from app.ai.providers import ProviderError

    fake = FakeLLM([{"ok": True}])
    fake.complete_json("sys", "one")
    with pytest.raises(FakeScriptExhausted, match="2 calls but the script had 1") as e:
        fake.complete_json("sys", "two - not scripted")
    assert not isinstance(e.value, ProviderError)


# ---------------------------------------------------------------- T0-05 / T0-06 AI path through the engine
def test_t0_05_ai_planner_runs_end_to_end_with_fake_llm(client, fake_llm):
    fake = fake_llm([{
        "title": "Chase overdue submittals",
        "understanding": "You want overdue submittals and follow-ups.",
        "skills": [{"key": "find_overdue_submittals", "reason": "Needed to find what is late."}],
        "parameters": {"min_days_overdue": 7, "package": None},
        "missing_information": [],
    }])
    j = start_job(client, "submittals")

    assert j["plan"]["planner"] == "ai:fake:test"
    assert j["steps"][0]["skill"] == "find_overdue_submittals"
    assert not any(e["type"] == "ai_fallback" for e in j["events"])
    assert len(fake.calls) == 1, "only the planner should have asked the model"
    assert "seven days overdue" in fake.calls[0].prompt  # the real instruction reached the model


def test_t0_06_ai_failure_falls_back_to_rules_and_says_why(client, fake_llm):
    from app.ai.providers import ProviderError

    fake_llm([ProviderError("HTTP 503: overloaded")])
    j = start_job(client, "submittals")

    assert j["plan"]["planner"] == "demo-rules"
    fallback = [e for e in j["events"] if e["type"] == "ai_fallback"]
    assert fallback and "overloaded" in fallback[0]["message"]


# ---------------------------------------------------------------- T0-02 live tests: opt-in and key-gated
def test_t0_02_live_skip_reason_needs_a_key():
    assert "backend/.env" in live_skip_reason({})
    assert "backend/.env" in live_skip_reason({"openai": ""})
    assert live_skip_reason({"anthropic": "sk-test"}) is None


def test_t0_02_live_tests_are_left_out_by_default():
    """Runs pytest as a separate process (like run-tests.cmd) and only *collects* tests,
    so nothing is executed and no model is called."""
    out = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "tests/test_harness.py"],
                         cwd=BACKEND, capture_output=True, text=True, timeout=120)
    assert "1 deselected" in out.stdout, out.stdout[-800:]
    assert "test_live_model_answers_json" not in out.stdout


@pytest.mark.live
def test_live_model_answers_json(live_provider):
    """Costs a fraction of a cent. Run with:  .\\run-tests.cmd -m live"""
    data = live_provider.complete_json("You are a test.", 'Reply with {"ok": true} and nothing else.')
    assert data.get("ok") is True


# ---------------------------------------------------------------- T0-03 frozen clock
def test_t0_03_frozen_clock_fixes_today_for_the_app(frozen_clock):
    import app.tools.spreadsheets as sheets

    assert date.today() == frozen_clock.start
    assert sheets.date.today() == frozen_clock.start  # app modules see the same frozen day
    frozen_clock.tick(days=3)
    assert sheets.date.today() == frozen_clock.start + timedelta(days=3)


def test_t0_03_overdue_days_follow_the_clock(frozen_clock, client):
    """A real app calculation (submittal tracker) changes by exactly the days that passed."""
    from app.database import SessionLocal
    from app.tools.spreadsheets import read_submittal_tracker

    def overdue() -> dict[str, int]:
        with SessionLocal() as db:
            rows = read_submittal_tracker(db, "prj_alpha")["rows"]
        return {r["number"]: r["days_overdue"] for r in rows}

    before = overdue()
    frozen_clock.tick(days=10)
    after = overdue()
    late = [n for n, d in before.items() if d > 0]
    assert late, "demo data should contain overdue submittals"
    assert all(after[n] == before[n] + 10 for n in late)
