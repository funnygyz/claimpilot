import time

from fastapi import APIRouter

from app.config import get_settings

router = APIRouter(tags=["ops"])


@router.get("/health")
def health() -> dict:
    s = get_settings()
    return {
        "status": "ok",
        "service": s.service_name,
        "env": s.app_env,
        "ts": int(time.time()),
    }


@router.get("/version")
def version() -> dict:
    return {"version": "0.1.0", "stage": "scaffold"}
