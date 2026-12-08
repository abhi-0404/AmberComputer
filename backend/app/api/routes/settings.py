"""Settings screen API. Reports key PRESENCE only - API keys never leave the server."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai import ProviderError, get_provider, key_status
from app.config import DATA_DIR, get_settings
from app.database import get_db
from app.models import ActivityLog, Job, ProjectDocument, User
from app.services.journal import log_activity
from app.services.settings import DEFAULT_MODELS, DEFAULTS, PROVIDERS, SettingsError, get_section, update_section
from app.tools import TOOLS

router = APIRouter(prefix="/settings", tags=["settings"])
USER_ID = "usr_demo"


def _all(db: Session) -> dict:
    user = db.get(User, USER_ID)
    provider, note = get_provider(db)
    keys = key_status()
    db_file = DATA_DIR / "amber.db"
    return {
        "profile": {"name": user.name, "email": user.email, "role": user.role} if user else None,
        **{section: get_section(db, section) for section in DEFAULTS},
        "ai_status": {
            "providers": [{"id": p, "label": {"demo": "Demo (rules, no AI)", "gemini": "Google Gemini",
                                              "openai": "OpenAI", "anthropic": "Anthropic Claude"}[p],
                           "key_configured": p == "demo" or keys.get(p, False), "default_model": DEFAULT_MODELS[p]}
                          for p in PROVIDERS],
            "active": provider.label, "using_ai": not provider.is_deterministic, "note": note,
        },
        "integrations": [{"name": t.name, "description": t.description, "category": t.category,
                          "external": t.is_external, "simulated": t.is_simulated} for t in TOOLS.values()],
        "data": {
            "demo_mode": get_settings().demo_mode,
            "database": "SQLite (local file)",
            "database_size_kb": round(db_file.stat().st_size / 1024) if db_file.exists() else 0,
            "documents": db.scalar(select(func.count()).select_from(ProjectDocument)) or 0,
            "jobs": db.scalar(select(func.count()).select_from(Job)) or 0,
            "audit_entries": db.scalar(select(func.count()).select_from(ActivityLog)) or 0,
            "secrets": "API keys live only in backend/.env on the server and are never shown or stored in the database.",
        },
    }


@router.get("")
def get_all(db: Session = Depends(get_db)) -> dict:
    data = _all(db)
    db.commit()
    return data


class Profile(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    role: str = Field(min_length=2, max_length=60)


@router.put("/profile")
def update_profile(body: Profile, db: Session = Depends(get_db)) -> dict:
    user = db.get(User, USER_ID)
    if not user:
        raise HTTPException(404, "User not found")
    user.name, user.email, user.role = body.name, body.email, body.role
    log_activity(db, job_id=None, action="Profile updated", category="system")
    db.commit()
    return _all(db)


@router.put("/{section}")
def update(section: Literal["ai", "execution", "notifications", "projects", "simulation"], values: dict,
           db: Session = Depends(get_db)) -> dict:
    try:
        update_section(db, section, values)
    except SettingsError as e:
        raise HTTPException(422, str(e)) from e
    log_activity(db, job_id=None, action=f"Settings changed: {section}", category="system",
                 input_summary=", ".join(f"{k}={v}" for k, v in values.items())[:240])
    db.commit()
    return _all(db)


@router.post("/ai/test")
def test_ai(db: Session = Depends(get_db)) -> dict:
    """Make one tiny call to the selected provider. Reports success or the (key-free) error."""
    provider, note = get_provider(db)
    if provider.is_deterministic:
        return {"ok": False, "message": note or "Demo mode is selected - no AI model is called."}
    try:
        data = provider.complete_json("You are a connectivity check.", 'Reply with {"ok": true}.')
    except ProviderError as e:
        return {"ok": False, "message": str(e)}
    return {"ok": bool(data.get("ok")), "message": f"Connected to {provider.label}."}


class ResetConfirm(BaseModel):
    confirm: Literal["RESET"]


@router.post("/reset-demo")
def reset_demo(body: ResetConfirm, db: Session = Depends(get_db)) -> dict:
    """Wipe and reload demo data. Demo mode only, and refused while a job is actively running."""
    if not get_settings().demo_mode:
        raise HTTPException(403, "Resetting is only available in demo mode")
    running = db.scalar(select(func.count()).select_from(Job).where(Job.status.in_(("planning", "in_progress")))) or 0
    if running:
        raise HTTPException(409, f"{running} job(s) are running right now. Pause them or wait, then try again.")
    db.close()
    from app.reset_demo import main as do_reset
    do_reset()
    return {"ok": True, "message": "Demo data reset. Project Alpha is loaded and there are no jobs."}
