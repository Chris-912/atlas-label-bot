"""Per-segment video correction: precision observe → local Atlas label."""

from __future__ import annotations

from pathlib import Path

from app.ai.billing_fallback import is_billing_error
from app.ai.observer import VideoObserver
from app.config import settings
from app.labeling.local_generator import LocalLabelGenerator
from app.schemas import SegmentCorrectionResult, ValidationSummary
from app.validation.auto_fix import enforce_atlas_label
from app.validation.confidence_calibrator import calibrate_confidence
from app.validation.atlas_segments import AtlasSegmentEntry
from app.validation.atlas_standards import check_segment_duration_warning, filter_observations
from app.validation.deterministic import DeterministicValidator
from app.validation.label_pipeline import finalize_label
from app.validation.local_corrector import LocalCorrector
from app.validation.local_critic import LocalCritic
from app.validation.pipeline import build_validation_summary
from app.video.frames import FrameSample
from app.video.processor import VideoProcessor


class SegmentCorrector:
    PROMPT_VERSION = VideoObserver.PROMPT_VERSION

    def __init__(self) -> None:
        self.observer = VideoObserver()
        self.generator = LocalLabelGenerator()
        self.local_critic = LocalCritic()
        self.local_corrector = LocalCorrector()
        self.validator = DeterministicValidator()
        self.video_processor = VideoProcessor()

    async def correct_segment(
        self,
        *,
        video_path: str | Path,
        segment: AtlasSegmentEntry,
        frames: list[FrameSample] | None = None,
    ) -> SegmentCorrectionResult:
        candidate = segment.candidate_label.strip()

        if frames is None:
            frames = self.video_processor.extract_frames_for_range(
                video_path,
                segment.start_sec,
                segment.end_sec,
                max_frames=settings.batch_frames_per_segment,
            )

        if not settings.ai_api_key or not frames:
            return self._local_result(segment, candidate)

        try:
            observations, _ = await self.observer.observe(
                video_path,
                frames=frames,
                candidate_label=candidate or None,
                segment=segment,
            )
            source = "vision"
        except RuntimeError as exc:
            if not is_billing_error(exc):
                raise
            return self._local_result(segment, candidate)

        observations = filter_observations(observations)
        draft = self.generator.generate(observations).label
        corrected, validation = finalize_label(
            observations,
            draft,
            validator=self.validator,
            critic=self.local_critic,
            corrector=self.local_corrector,
        )
        corrected, _ = enforce_atlas_label(corrected or candidate)
        det = self.validator.validate(corrected)
        validation = build_validation_summary(det, validation.critic)
        validation = self._append_segment_warnings(segment, validation)

        raw_conf = observations.confidence if observations.confidence is not None else 0.75
        confidence = calibrate_confidence(
            raw_conf,
            validation_passed=det.passed,
            source=source,
            label_changed=corrected != candidate,
        )

        return SegmentCorrectionResult(
            number=segment.number,
            start=segment.start,
            end=segment.end,
            duration=segment.duration,
            candidate_label=candidate,
            corrected_label=corrected,
            confidence=max(0.0, min(1.0, confidence)),
            changed=corrected != candidate,
            source=source,
            validation=validation,
        )

    def _local_result(self, segment: AtlasSegmentEntry, candidate: str) -> SegmentCorrectionResult:
        corrected, _ = enforce_atlas_label(candidate)
        det = self.validator.validate(corrected)
        validation = build_validation_summary(det, None)
        validation = self._append_segment_warnings(segment, validation)
        confidence = calibrate_confidence(
            0.55,
            validation_passed=det.passed,
            source="local",
            label_changed=corrected != candidate,
        )
        return SegmentCorrectionResult(
            number=segment.number,
            start=segment.start,
            end=segment.end,
            duration=segment.duration,
            candidate_label=candidate,
            corrected_label=corrected,
            confidence=confidence,
            changed=corrected != candidate,
            source="local",
            validation=validation,
        )

    @staticmethod
    def _append_segment_warnings(
        segment: AtlasSegmentEntry,
        validation: ValidationSummary,
    ) -> ValidationSummary:
        warning = check_segment_duration_warning(segment.duration_sec)
        if not warning:
            return validation
        det = validation.deterministic
        errors = list(det.errors) + [warning]
        return validation.model_copy(
            update={
                "deterministic": det.model_copy(update={"passed": False, "errors": errors}),
                "overall_passed": False,
                "recommendation": "review",
            }
        )
