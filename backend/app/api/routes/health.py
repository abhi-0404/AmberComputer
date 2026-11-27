from fastapi import APIRouter

from app.config import get_settings

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict:
    s = get_settings()
    return {
        "status": "ok",
        "app": s.app_name,
        "demo_mode": s.demo_mode,
        "llm_provider": s.llm_provider,  # never return the API key itself
    }
