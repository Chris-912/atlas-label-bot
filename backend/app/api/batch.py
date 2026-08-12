from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.db.models import Segment
from app.db.session import SessionLocal
from app.schemas import BatchCorrectResponse
from app.services.batch_corrector import BatchCorrector
from app.services.pipeline import save_uploaded_video

router = APIRouter(prefix="/api/batch", tags=["batch"])


@router.post("/correct", response_model=BatchCorrectResponse)
async def batch_correct_segments(
    text: str = Form(...),
    output_format: str = Form("auto"),
    segment_id: int | None = Form(None),
    file: UploadFile | None = File(None),
) -> BatchCorrectResponse:
    if not text.strip():
        raise HTTPException(status_code=400, detail="Segment list text is required.")

    video_path: str | None = None

    if file and file.filename:
        video_path = save_uploaded_video(file, file.filename)
    elif segment_id is not None:
        db = SessionLocal()
        try:
            segment = db.get(Segment, segment_id)
            if not segment or not segment.video_path:
                raise HTTPException(status_code=404, detail="Segment video not found.")
            video_path = segment.video_path
        finally:
            db.close()
    else:
        raise HTTPException(
            status_code=400,
            detail="Upload a video file or provide segment_id from a prior upload.",
        )

    if output_format not in ("auto", "compact", "atlas_ui", "final_verified"):
        raise HTTPException(
            status_code=400,
            detail="output_format must be 'auto', 'compact', 'atlas_ui', or 'final_verified'.",
        )

    corrector = BatchCorrector()
    try:
        return await corrector.correct(
            video_path=video_path,
            text=text,
            output_format=output_format,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
