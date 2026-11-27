# Amber Computer — Acceptance Report

**Result: all 16 criteria met.** Criteria 1–15 are proven by automated tests (`backend/tests/test_acceptance.py`), which run against a throwaway database with no network and no AI keys. Criterion 16 was checked in the browser.

Run the tests yourself from the project folder:
```powershell
.\run-tests.cmd
```
Last run: **33 passed** (15 acceptance + 18 unit tests).

| # | Criterion | How it is proven | Test |
|---|---|---|---|
| 1 | A user can create a new job using plain English | Instruction accepted and stored word-for-word; a too-vague one ("hi") is refused | `test_01_user_can_create_job_in_plain_english` |
| 2 | Amber can generate a dynamic execution plan | The 3 demo jobs produce 3 different plans; needed dependencies are added automatically (comparing quotes pulls in the spec check) | `test_02_plans_are_generated_dynamically` |
| 3 | Amber can select appropriate specialist agents | Spec → Document agent, quotes → Procurement, schedule → Schedule agent; every call records *why* | `test_03_amber_selects_appropriate_specialists` |
| 4 | Specialists return structured results | Every output has status, findings, evidence, assumptions, missing info, confidence (0–1) and recommendations; conflicting evidence is flagged | `test_04_specialists_return_structured_results` |
| 5 | Amber can use document and spreadsheet tools | Spec requirements extracted from a real PDF (8 of 8); submittal tracker read; all 5 upload formats parsed | `test_05_…`, `test_every_supported_format_is_parsed` |
| 6 | The user can inspect all important actions | Activity log has plan, agent, tool and verify entries with inputs, outputs and traceable action IDs | `test_06_user_can_inspect_all_important_actions` |
| 7 | Irreversible actions require approval | Nothing is sent before approval; approving without explicit confirmation → `409` | `test_07_irreversible_actions_require_approval` |
| 8 | Approved actions execute through the backend | Only approved emails are sent (rejected one isn't), with idempotency keys; decisions can't be changed | `test_08_approved_actions_execute_through_the_backend` |
| 9 | Job progress updates dynamically | Progress increases; live updates stream over Server-Sent Events | `test_09_job_progress_updates_and_is_streamed` |
| 10 | Job Journey explains the work chronologically | Timeline starts with "understood", one entry per step, plain past-tense wording, times in order | `test_10_job_journey_explains_work_chronologically` |
| 11 | A delayed external response can update an ongoing job | Simulated days pass → vendors reply → one never replies (timeout) → Amber adds record-update and schedule re-check steps → completes | `test_11_delayed_external_response_updates_the_job` |
| 12 | Failed tools can be retried safely | The 2nd email send fails on purpose → retried → the 1st email is **not** re-sent | `test_12_failed_tools_are_retried_safely_without_repeating_sends` |
| 13 | Restarting does not erase unfinished jobs | Simulated crash mid-step → startup recovery finishes the job; finished steps aren't redone | `test_13_restart_recovers_unfinished_job_without_repeating_work` |
| 14 | Completed actions are not repeated after recovery | Crash during the "send" step → recovery → mailbox still has exactly one email per vendor | `test_14_completed_sends_are_not_repeated_after_recovery` |
| 15 | A final report can be generated with supporting evidence | Report has instruction, results, conflicts, recommendations, missing info and an evidence list naming the source files; demo data is labelled | `test_15_final_report_has_supporting_evidence` |
| 16 | The application works on mobile and desktop | All 11 screens checked at 1366 px and 375 px: no sideways overflow, no crashes, phone menu opens and closes | Browser sweep (Phase 5) |

## Are the tests trustworthy? (mutation check)
A test that can never fail proves nothing. The duplicate-email protection in `ToolRunner` was **deliberately disabled**, and the suite was re-run:
- `test_12` and `test_14` both **failed**, with the right messages.
- The protection was restored, and all 33 tests passed again.

This check also found a weak test: `test_14` first counted database rows instead of emails actually sent. It was rewritten to count emails in the mailbox.

## Safety checks covered by unit tests
- Bad files (corrupt, fake, empty, `.exe`, password-protected) are refused with clear messages that contain no server paths.
- `../../` filenames can't escape the upload folder.
- The AI planner can't run invented skills; invented citations are dropped; malformed AI answers fall back to the rules.
- With no API key, Amber plans with rules **and records why**.
- Settings are validated on the server; API keys can't be stored through the API and are never returned.
- The demo reset requires the exact word `RESET`.

## Known limitations (honest list)
- Email, vendor replies and the passing of days are **simulated** (clearly labelled). There's no real mail server.
- The PDF reader extracts text but doesn't do OCR on scanned images (Amber warns when a PDF has no text).
- Without an AI key, planning uses keyword rules. Unfamiliar requests get a document search, not a guess.
- One background worker runs jobs one after another, which is fine for a demo but not for heavy use.
- No login or user accounts; a single demo user is assumed.
