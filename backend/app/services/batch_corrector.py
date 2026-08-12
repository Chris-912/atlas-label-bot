"""Batch video segment correction pipeline."""

from __future__ import annotations

from pathlib import Path

from app.ai.segment_corrector import SegmentCorrector
from app.config import settings
from app.schemas import BatchCorrectResponse, SegmentCorrectionResult
from app.validation.atlas_segments import (
    format_corrected_output,
    parse_atlas_segments,
)


class BatchCorrector:
    def __init__(self) -> None:
        self.segment_corrector = SegmentCorrector()

    async def correct(
        self,
        *,
        video_path: str | Path,
        text: str,
        output_format: str = "auto",
    ) -> BatchCorrectResponse:
        segments = parse_atlas_segments(text)
        if not segments:
            raise ValueError(
                "No segments found. Paste Atlas segment list with timestamps and labels."
            )
        if len(segments) > settings.batch_max_segments:
            raise ValueError(
                f"Too many segments ({len(segments)}). Maximum is {settings.batch_max_segments}."
            )

        resolved_format = (
            "final_verified" if output_format == "auto" else output_format
        )

        results: list[SegmentCorrectionResult] = []
        vision_calls = 0

        for segment in segments:
            result = await self.segment_corrector.correct_segment(
                video_path=video_path,
                segment=segment,
            )
            results.append(result)
            if result.source == "vision":
                vision_calls += 1

        labels = [r.corrected_label for r in results]
        confidences = [r.confidence for r in results]
        corrected_text = format_corrected_output(
            segments,
            labels,
            output_format=resolved_format,
            confidences=confidences,
            preserve_metadata=True,
        )

        return BatchCorrectResponse(
            original_text=text,
            corrected_text=corrected_text,
            segments=results,
            vision_api_calls=vision_calls,
            output_format=resolved_format,
        )
