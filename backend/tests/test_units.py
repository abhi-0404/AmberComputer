"""Smaller "unit" tests: documents, planner, AI safety, settings, search, projects."""
import io

import pytest

from conftest import start_job


# ---------------------------------------------------------------- documents
def _upload(client, name: str, data: bytes):
    return client.post("/api/projects/prj_alpha/documents", files={"file": (name, io.BytesIO(data))})


def _pdf_bytes(text: str) -> bytes:
    import pymupdf
    d = pymupdf.open()
    d.new_page().insert_text((50, 80), text)
    out = d.tobytes()
    d.close()
    return out


def test_every_supported_format_is_parsed(client):
    import docx
    import openpyxl

    w = docx.Document(); w.add_paragraph("RFI about pipe routing"); buf = io.BytesIO(); w.save(buf)
    wb = openpyxl.Workbook(); wb.active.append(["Pour", "MPa"]); wb.active.append(["P-15", 36.2]); xbuf = io.BytesIO(); wb.save(xbuf)
    cases = {"a.pdf": _pdf_bytes("Chiller warranty 36 months"), "b.docx": buf.getvalue(), "c.xlsx": xbuf.getvalue(),
             "d.csv": b"Trade,Workers\nElectrical,34\n", "e.txt": "Crane down 3 hours".encode("cp1252")}
    expect = {"a.pdf": "warranty 36", "b.docx": "pipe routing", "c.xlsx": "P-15 | 36.2", "d.csv": "Electrical | 34",
              "e.txt": "Crane down"}
    for name, data in cases.items():
        r = _upload(client, name, data)
        assert r.status_code == 201, (name, r.text)
        assert expect[name] in r.json()["text"], name


@pytest.mark.parametrize("name,data,message", [
    ("bad.pdf", b"%PDF-1.4 not really", "damaged"),
    ("bad.docx", b"plain text", "damaged"),
    ("empty.txt", b"", "empty"),
    ("tool.exe", b"MZ", "not supported"),
])
def test_bad_files_are_refused_clearly(client, name, data, message):
    r = _upload(client, name, data)
    assert r.status_code == 422
    assert message in r.json()["detail"]
    assert "\\" not in r.json()["detail"] and ":/" not in r.json()["detail"], "no server paths in messages"


def test_password_protected_pdf(client):
    import pymupdf
    d = pymupdf.open(); d.new_page().insert_text((50, 80), "secret")
    data = d.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw"); d.close()
    assert "password" in _upload(client, "locked.pdf", data).json()["detail"]


def test_path_traversal_names_are_neutralised(client):
    from app.services.documents import safe_name
    assert safe_name("../../etc/passwd") == "passwd"
    assert safe_name("..\\..\\win.ini") == "win.ini" or "/" not in safe_name("..\\..\\win.ini")
    r = _upload(client, "../../evil.txt", b"hello")
    assert r.json()["filename"] == "evil.txt"


def test_search_preview_and_delete(client):
    doc = _upload(client, "note.txt", b"fire damper FD-12 missing access panel").json()
    hits = client.get("/api/search?q=damper").json()
    assert doc["id"] in [d["id"] for d in hits["documents"]]
    assert client.get("/api/search?q=voltline").json()["vendors"][0]["name"] == "Voltline Electrical Systems"
    assert client.get(f"/api/documents/{doc['id']}/file").content == b"fire damper FD-12 missing access panel"
    assert client.delete("/api/documents/doc_spec_262300").status_code == 409  # demo docs are protected
    assert client.delete(f"/api/documents/{doc['id']}").status_code == 200
    assert client.get(f"/api/documents/{doc['id']}").status_code == 404


def test_job_attachment_is_read(client):
    doc = client.post("/api/projects/prj_alpha/documents", data={"purpose": "job_attachment"},
                      files={"file": ("spec.pdf", io.BytesIO(_pdf_bytes("SECTION 23 64 00 Warranty: 36 months minimum.")))}).json()
    j = start_job(client, "Read the attached file and summarise it.", attachment_ids=[doc["id"]])
    assert j["steps"][0]["skill"] == "review_attachments"
    assert j["steps"][0]["status"] == "completed"
    r = client.post("/api/jobs", json={"project_id": "prj_alpha", "instruction": "Read the attached file please",
                                       "attachment_ids": ["doc_does_not_exist"]})
    assert r.status_code == 422


# ---------------------------------------------------------------- planner + AI safety
def test_unfamiliar_request_is_not_guessed(client):
    j = start_job(client, "Summarise the concrete pour quality records for last month.")
    assert j["steps"][0]["skill"] == "search_project_records"
    assert any("could not match" in m for m in j["plan"]["missing_information"])


class FakeLLM:
    from app.ai.providers import LLMProvider  # noqa: F401 (for readers: this mimics that interface)
    is_deterministic = False
    label = "fake:test"

    def __init__(self, reply: dict | Exception):
        self.reply = reply

    def complete_json(self, system, prompt):
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def test_ai_planner_rejects_invented_skills():
    from app.agents.planner import plan_with_llm
    p = plan_with_llm(FakeLLM({"skills": [{"key": "compare_quotations"}, {"key": "launch_rockets"}],
                               "parameters": {"package": "Switchgear"}}), "Pick a switchgear supplier", "Alpha")
    keys = [s.skill.key for s in p.steps]
    assert "launch_rockets" not in keys and "check_technical_specs" in keys  # dependency added
    assert any("launch_rockets" in m for m in p.missing_information)
    assert p.planner == "ai:fake:test"


def test_ai_planner_with_nothing_usable_raises():
    from app.agents.planner import plan_with_llm
    from app.ai.providers import ProviderError
    with pytest.raises(ProviderError):
        plan_with_llm(FakeLLM({"skills": []}), "Do something useful please", "Alpha")


def test_parse_json_is_forgiving_then_strict():
    from app.ai.providers import ProviderError, parse_json
    assert parse_json('```json\n{"ok": true}\n```') == {"ok": True}
    assert parse_json('Sure! {"ok": 1} hope that helps') == {"ok": 1}
    for bad in ("no json here", "[1, 2]"):
        with pytest.raises(ProviderError):
            parse_json(bad)


def test_missing_key_falls_back_to_rules_and_says_so(client):
    client.put("/api/settings/ai", json={"provider": "openai"})
    j = start_job(client, "switchgear")
    assert j["plan"]["planner"] == "demo-rules"
    assert any(e["type"] == "ai_fallback" for e in j["events"])


# ---------------------------------------------------------------- settings + projects
def test_settings_are_validated_and_never_expose_keys(client):
    assert client.put("/api/settings/execution", json={"step_delay_seconds": 99}).status_code == 422
    assert client.put("/api/settings/ai", json={"api_key": "sk-123"}).status_code == 422
    assert client.put("/api/settings/profile", json={"name": "A B", "email": "nope", "role": "PM"}).status_code == 422
    body = client.get("/api/settings").text
    assert "sk-" not in body and "api_key" not in body
    assert client.post("/api/settings/reset-demo", json={"confirm": "yes"}).status_code == 422


def test_create_and_update_project(client):
    r = client.post("/api/projects", json={"name": "Harbour Tower", "code": "hvt", "status": "planning",
                                           "start_date": "2027-01-01", "target_completion_date": "2026-01-01"})
    assert r.status_code == 422  # finish before start
    r = client.post("/api/projects", json={"name": "Harbour Tower", "code": "hvt"})
    assert r.status_code == 201 and r.json()["code"] == "HVT"
    assert client.post("/api/projects", json={"name": "Dup", "code": "HVT"}).status_code == 409
    pid = r.json()["id"]
    assert client.patch(f"/api/projects/{pid}", json={"status": "active"}).json()["status"] == "active"


def test_pause_and_resume(client):
    j = start_job(client, "submittals")  # waiting for approval
    assert client.post(f"/api/jobs/{j['id']}/pause").json()["status"] == "paused"
    assert client.post(f"/api/jobs/{j['id']}/resume").json()["status"] in ("in_progress", "waiting_approval")
    done = start_job(client, "schedule")
    assert client.post(f"/api/jobs/{done['id']}/pause").status_code == 409  # completed jobs can't be paused


def test_demo_jobs_button_runs_three_real_jobs(client):
    ids = client.post("/api/simulation/demo-jobs").json()["job_ids"]
    jobs = [client.get(f"/api/jobs/{i}").json() for i in ids]
    plans = {tuple(s["skill"] for s in j["steps"]) for j in jobs}
    assert len(ids) == 3 and len(plans) == 3, "one agent, three different plans"
    assert all(j["agent_executions"] for j in jobs), "really executed, not pre-recorded"
