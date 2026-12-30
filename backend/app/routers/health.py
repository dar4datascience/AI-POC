import importlib.metadata

from fastapi import APIRouter

from app.config import get_settings

router = APIRouter(tags=["health"])


def _version(distribution: str) -> str:
    try:
        return importlib.metadata.version(distribution)
    except importlib.metadata.PackageNotFoundError:
        return "not-installed"


@router.get("/health")
def health_check() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "api_key_configured": settings.has_api_key(),
        "default_model": settings.default_model,
        "sdk_versions": {
            "crewai": _version("crewai"),
            "langgraph": _version("langgraph"),
            "google_adk": _version("google-adk"),
            "openai": _version("openai"),
            "litellm": _version("litellm"),
        },
    }
