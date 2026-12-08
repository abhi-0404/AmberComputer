"""User-adjustable settings (stored in the app_settings table).

Every section has defaults; saved values are merged over them and VALIDATED
here on the server. Secrets (API keys) are not settings - they come from .env,
and the API only ever reports whether a key is present.
"""
from copy import deepcopy

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AppSetting

PROVIDERS = ("demo", "gemini", "openai", "anthropic")
DEFAULT_MODELS = {"demo": "rules", "gemini": "gemini-flash-latest", "openai": "gpt-4.1-mini",
                  "anthropic": "claude-sonnet-5-5"}

DEFAULTS: dict[str, dict] = {
    "ai": {"provider": None, "model": "", "use_for_planning": True, "use_for_summaries": True},
    "execution": {"step_delay_seconds": None, "max_step_attempts": None, "reply_timeout_days": 5,
                  "confidence_threshold": 0.6},
    "notifications": {"approvals": True, "completed": True, "vendor_replies": True, "failures": True},
    "projects": {"default_project_id": None, "default_overdue_days": 0},
    # Phase 6 (demo mode): how fast simulated time runs by itself (0 = only the "days pass" button),
    # and an optional seed for surprises (None = the scripted vendors; same seed = same world)
    "simulation": {"seconds_per_day": 300, "chaos_seed": None},
}


class SettingsError(ValueError):
    pass


def _raw(db: Session, section: str) -> dict:
    row = db.get(AppSetting, section)
    return {**deepcopy(DEFAULTS[section]), **(row.value if row else {})}


def get_section(db: Session, section: str) -> dict:
    """Saved values with defaults filled in, plus env-based fallbacks."""
    env = get_settings()
    v = _raw(db, section)
    if section == "ai":
        v["provider"] = v["provider"] or env.llm_provider or "demo"
        v["model"] = v["model"] or env.llm_model or DEFAULT_MODELS.get(v["provider"], "")
    if section == "execution":
        v["step_delay_seconds"] = env.step_delay_seconds if v["step_delay_seconds"] is None else v["step_delay_seconds"]
        v["max_step_attempts"] = env.max_step_attempts if v["max_step_attempts"] is None else v["max_step_attempts"]
    return v


def update_section(db: Session, section: str, values: dict) -> dict:
    if section not in DEFAULTS:
        raise SettingsError(f"Unknown settings section '{section}'")
    unknown = set(values) - set(DEFAULTS[section])
    if unknown:
        raise SettingsError(f"Unknown setting(s): {', '.join(sorted(unknown))}")
    v = {**_raw(db, section), **values}
    _validate(section, v)
    row = db.get(AppSetting, section) or AppSetting(key=section)
    row.value = v
    db.add(row)
    db.flush()
    return get_section(db, section)


def _validate(section: str, v: dict) -> None:
    def num(key: str, lo: float, hi: float) -> None:
        if v[key] is not None and not (isinstance(v[key], (int, float)) and lo <= v[key] <= hi):
            raise SettingsError(f"{key.replace('_', ' ').capitalize()} must be between {lo} and {hi}")

    if section == "ai":
        if v["provider"] is not None and v["provider"] not in PROVIDERS:
            raise SettingsError(f"Provider must be one of: {', '.join(PROVIDERS)}")
        if not isinstance(v["model"], str) or len(v["model"]) > 80:
            raise SettingsError("Model name is too long")
    elif section == "execution":
        num("step_delay_seconds", 0, 10)
        num("max_step_attempts", 1, 5)
        num("reply_timeout_days", 1, 30)
        num("confidence_threshold", 0, 1)
    elif section == "projects":
        num("default_overdue_days", 0, 90)
    elif section == "simulation":
        num("seconds_per_day", 0, 86400)
        seed = v["chaos_seed"]
        if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 1_000_000):
            raise SettingsError("Chaos seed must be a whole number from 0 to 1,000,000, or empty")
    for k, d in DEFAULTS[section].items():
        if isinstance(d, bool) and not isinstance(v[k], bool):
            raise SettingsError(f"{k} must be true or false")


def notifications_enabled(db: Session, kind: str) -> bool:
    key = {"approval": "approvals", "completed": "completed", "info": "vendor_replies", "alert": "failures"}.get(kind)
    return bool(get_section(db, "notifications").get(key, True)) if key else True
