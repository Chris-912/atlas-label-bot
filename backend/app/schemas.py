from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ActionObservation(BaseModel):
    verb: str
    object: str
    hand: Literal["left", "right", "both", "unknown"] = "unknown"
    descriptor: str | None = None
    evidence: str | None = None
    order: int | None = None
    other_hand_action: str | None = None
    timing: str | None = None
    completion: Literal["complete", "partial", "started", "unknown"] | None = None
    relation: Literal["before", "after", "simultaneous", "solo"] | None = None


class ObservationsResult(BaseModel):
    actions: list[ActionObservation] = Field(default_factory=list)
    summary: str | None = None
    confidence: float | None = None


class LabelResult(BaseModel):
    label: str
    reasoning: str | None = None


class Violation(BaseModel):
    type: str
    message: str


class CriticResult(BaseModel):
    result: Literal["PASS", "FAIL", "UNCERTAIN"]
    violations: list[Violation] = Field(default_factory=list)
    confidence: float = 0.0
    summary: str = ""


class CorrectorResult(BaseModel):
    label: str
    changes: list[str] = Field(default_factory=list)
    confidence: float = 0.0


class DeterministicValidationResult(BaseModel):
    passed: bool
    errors: list[Violation] = Field(default_factory=list)


class ValidationSummary(BaseModel):
    deterministic: DeterministicValidationResult
    critic: CriticResult | None = None
    overall_passed: bool
    confidence: float
    recommendation: Literal["ready", "review", "stop"]


class SegmentCreateResponse(BaseModel):
    id: int
    video_path: str
    original_filename: str | None
    status: str
    created_at: datetime


class SegmentDetailResponse(BaseModel):
    id: int
    segment_identifier: str | None
    video_path: str
    original_filename: str | None
    original_atlas_label: str | None
    ai_label: str | None
    final_label: str | None
    confidence: float | None
    status: str
    observations: ObservationsResult | None = None
    validation: ValidationSummary | None = None
    created_at: datetime
    updated_at: datetime


class ReviewCreate(BaseModel):
    segment_id: int
    human_label: str
    review_result: Literal["accepted", "corrected", "rejected"] = "corrected"
    reviewer_note: str | None = None


class ReviewResponse(BaseModel):
    id: int
    segment_id: int
    ai_label: str | None
    human_label: str | None
    review_result: str | None
    reviewer_note: str | None
    created_at: datetime


class PipelineResult(BaseModel):
    segment_id: int
    observations: ObservationsResult
    draft_label: str
    final_label: str
    validation: ValidationSummary
    confidence: float
    recommendation: str
    pipeline_version: str = "v4-cost-optimized"
    vision_api_calls: int = 1
    ai_correction_calls: int = 0


class PasteCorrectRequest(BaseModel):
    text: str


class LabelBlockResult(BaseModel):
    index: int
    timestamp_line: str | None = None
    original_label: str
    corrected_label: str
    changed: bool
    changes: list[str] = Field(default_factory=list)
    validation: DeterministicValidationResult


class PasteCorrectResponse(BaseModel):
    original_text: str
    corrected_text: str
    blocks: list[LabelBlockResult]
    validation: ValidationSummary


class SegmentCorrectionResult(BaseModel):
    number: int
    start: str
    end: str
    duration: str
    candidate_label: str
    corrected_label: str
    confidence: float
    changed: bool
    source: Literal["vision", "local"]
    validation: ValidationSummary


class BatchCorrectResponse(BaseModel):
    original_text: str
    corrected_text: str
    segments: list[SegmentCorrectionResult]
    vision_api_calls: int
    output_format: str = "compact"
