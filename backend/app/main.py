from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.automation import router as automation_router
from app.api.batch import router as batch_router
from app.api.labels import router as labels_router
from app.api.segments import reviews_router, router as segments_router
from app.config import settings
from app.db.models import Segment
from app.db.session import SessionLocal, init_db

app = FastAPI(title="Atlas Label Bot", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(segments_router)
app.include_router(reviews_router)
app.include_router(automation_router)
app.include_router(labels_router)
app.include_router(batch_router)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "env": settings.app_env,
        "ai_configured": bool(settings.ai_api_key),
        "ai_provider": settings.ai_provider,
        "pipeline": "v4-cost-optimized",
        "vision_max_frames": settings.vision_max_frames,
        "vision_image_size": settings.vision_image_size,
        "vision_max_tokens": settings.vision_max_tokens,
        "critic_enabled": settings.critic_enabled,
        "critic_max_frames": settings.critic_max_frames,
        "rules_in_prompt": settings.rules_in_prompt,
        "automation_enabled": settings.atlas_automation_enabled,
    }


@app.get("/media/{segment_id}/{filename}")
def serve_video(segment_id: int, filename: str):
    db = SessionLocal()
    try:
        segment = db.get(Segment, segment_id)
        if not segment or not Path(segment.video_path).exists():
            from fastapi import HTTPException

            raise HTTPException(status_code=404, detail="Video not found.")
        return FileResponse(segment.video_path, media_type="video/mp4", filename=filename)
    finally:
        db.close()
