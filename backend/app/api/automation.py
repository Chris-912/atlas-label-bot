from fastapi import APIRouter, HTTPException

from app.config import settings

router = APIRouter(prefix="/api/automation", tags=["automation"])


@router.post("/preview")
def automation_preview(payload: dict):
    if not settings.atlas_automation_enabled:
        return {
            "enabled": False,
            "message": "Automation is disabled. Set ATLAS_AUTOMATION_ENABLED=true when permitted.",
            "would_type": payload.get("label"),
        }
    return {"enabled": True, "action": "preview", "label": payload.get("label")}


@router.post("/type")
def automation_type(payload: dict):
    if not settings.atlas_automation_enabled:
        raise HTTPException(
            status_code=403,
            detail="Atlas automation is disabled. Enable only after evaluation and permissions are confirmed.",
        )
    label = payload.get("label")
    if not label:
        raise HTTPException(status_code=400, detail="Label is required.")
    return {
        "status": "simulated",
        "message": "Browser adapter not connected. Use mock page in Phase 5.",
        "label": label,
    }
