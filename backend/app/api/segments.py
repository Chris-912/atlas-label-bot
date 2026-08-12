import json

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import Review, Segment
from app.db.session import get_db
from app.schemas import (
    ReviewCreate,
    ReviewResponse,
    SegmentCreateResponse,
    SegmentDetailResponse,
)
from app.services.pipeline import LabelingPipeline, save_uploaded_video

router = APIRouter(prefix="/api/segments", tags=["segments"])


def _segment_to_detail(segment: Segment, db: Session) -> SegmentDetailResponse:
    from app.schemas import ObservationsResult, ValidationSummary
    from app.validation.deterministic import DeterministicValidator
    from app.validation.pipeline import build_validation_summary

    observations = None
    validation = None

    if segment.analyses:
        latest = segment.analyses[-1]
        if latest.observations_json:
            observations = ObservationsResult.model_validate_json(latest.observations_json)

    if segment.validations:
        latest_val = segment.validations[-1]
        det_errors = json.loads(latest_val.deterministic_errors or "[]")
        from app.schemas import CriticResult, DeterministicValidationResult, Violation

        det = DeterministicValidationResult(
            passed=len(det_errors) == 0,
            errors=[Violation.model_validate(e) for e in det_errors],
        )
        critic = None
        if latest_val.critic_response:
            raw = json.loads(latest_val.critic_response)
            if isinstance(raw, dict) and "critic" in raw:
                critic = CriticResult.model_validate(raw["critic"])
            else:
                critic = CriticResult.model_validate(raw)
        validation = build_validation_summary(det, critic)
    elif segment.ai_label:
        det = DeterministicValidator().validate(segment.ai_label)
        validation = build_validation_summary(det, None)

    return SegmentDetailResponse(
        id=segment.id,
        segment_identifier=segment.segment_identifier,
        video_path=segment.video_path,
        original_filename=segment.original_filename,
        original_atlas_label=segment.original_atlas_label,
        ai_label=segment.ai_label,
        final_label=segment.final_label,
        confidence=segment.confidence,
        status=segment.status,
        observations=observations,
        validation=validation,
        created_at=segment.created_at,
        updated_at=segment.updated_at,
    )


@router.post("", response_model=SegmentCreateResponse)
async def upload_segment(
    file: UploadFile = File(...),
    segment_identifier: str | None = None,
    original_atlas_label: str | None = None,
    db: Session = Depends(get_db),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required.")

    video_path = save_uploaded_video(file, file.filename)
    segment = Segment(
        video_path=video_path,
        original_filename=file.filename,
        segment_identifier=segment_identifier,
        original_atlas_label=original_atlas_label,
    )
    db.add(segment)
    db.commit()
    db.refresh(segment)

    return SegmentCreateResponse(
        id=segment.id,
        video_path=segment.video_path,
        original_filename=segment.original_filename,
        status=segment.status,
        created_at=segment.created_at,
    )


@router.get("/{segment_id}", response_model=SegmentDetailResponse)
def get_segment(segment_id: int, db: Session = Depends(get_db)):
    segment = db.get(Segment, segment_id)
    if not segment:
        raise HTTPException(status_code=404, detail="Segment not found.")
    return _segment_to_detail(segment, db)


@router.post("/{segment_id}/analyze")
async def analyze_segment(segment_id: int, db: Session = Depends(get_db)):
    segment = db.get(Segment, segment_id)
    if not segment:
        raise HTTPException(status_code=404, detail="Segment not found.")

    pipeline = LabelingPipeline(db)
    try:
        result = await pipeline.run_full_pipeline(segment_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return result


@router.post("/{segment_id}/generate")
async def generate_label(segment_id: int, db: Session = Depends(get_db)):
    return await analyze_segment(segment_id, db)


@router.post("/{segment_id}/validate")
async def validate_segment(segment_id: int, db: Session = Depends(get_db)):
    segment = db.get(Segment, segment_id)
    if not segment:
        raise HTTPException(status_code=404, detail="Segment not found.")
    if not segment.ai_label:
        raise HTTPException(status_code=400, detail="Run analysis first.")

    from app.schemas import ObservationsResult
    from app.validation.deterministic import DeterministicValidator
    from app.validation.local_critic import LocalCritic
    from app.validation.pipeline import build_validation_summary

    observations = ObservationsResult()
    if segment.analyses and segment.analyses[-1].observations_json:
        observations = ObservationsResult.model_validate_json(segment.analyses[-1].observations_json)

    label = segment.final_label or segment.ai_label
    det = DeterministicValidator().validate(label, [a.hand for a in observations.actions])
    critic = LocalCritic().critique(observations, label)
    return build_validation_summary(det, critic)


@router.post("/{segment_id}/correct")
async def correct_segment(segment_id: int, db: Session = Depends(get_db)):
    return await analyze_segment(segment_id, db)


@router.get("/{segment_id}/video")
def get_segment_video_url(segment_id: int, db: Session = Depends(get_db)):
    segment = db.get(Segment, segment_id)
    if not segment:
        raise HTTPException(status_code=404, detail="Segment not found.")
    return {"url": f"/media/{segment.id}/{segment.original_filename or 'segment.mp4'}"}


reviews_router = APIRouter(prefix="/api/reviews", tags=["reviews"])


@reviews_router.post("", response_model=ReviewResponse)
def save_review(payload: ReviewCreate, db: Session = Depends(get_db)):
    segment = db.get(Segment, payload.segment_id)
    if not segment:
        raise HTTPException(status_code=404, detail="Segment not found.")

    review = Review(
        segment_id=payload.segment_id,
        ai_label=segment.final_label or segment.ai_label,
        human_label=payload.human_label,
        review_result=payload.review_result,
        reviewer_note=payload.reviewer_note,
    )
    segment.final_label = payload.human_label
    segment.status = "reviewed"
    db.add(review)
    db.commit()
    db.refresh(review)

    return ReviewResponse(
        id=review.id,
        segment_id=review.segment_id,
        ai_label=review.ai_label,
        human_label=review.human_label,
        review_result=review.review_result,
        reviewer_note=review.reviewer_note,
        created_at=review.created_at,
    )
