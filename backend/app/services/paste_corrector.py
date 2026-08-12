"""Correct pasted Atlas segment text (timestamps + labels) using local rules."""

from __future__ import annotations

from app.schemas import (
    DeterministicValidationResult,
    LabelBlockResult,
    PasteCorrectResponse,
    ValidationSummary,
)
from app.validation.atlas_segments import (
    format_corrected_output,
    parse_atlas_segments,
)
from app.validation.auto_fix import enforce_atlas_label
from app.validation.deterministic import DeterministicValidator
from app.validation.pipeline import build_validation_summary
from app.validation.segment_text import format_segment_text, parse_segment_text


class PasteCorrector:
    def correct(self, text: str) -> PasteCorrectResponse:
        validator = DeterministicValidator()
        atlas_segments = parse_atlas_segments(text)

        if atlas_segments:
            return self._correct_atlas_segments(text, atlas_segments, validator)

        blocks = parse_segment_text(text)
        block_results: list[LabelBlockResult] = []
        corrected_labels: list[str] = []

        for block in blocks:
            original = block.original_label
            corrected, fix_changes = enforce_atlas_label(original) if original else ("", [])
            det = validator.validate(corrected)
            block_results.append(
                LabelBlockResult(
                    index=block.index,
                    timestamp_line=block.timestamp_line,
                    original_label=original,
                    corrected_label=corrected,
                    changed=corrected != original,
                    changes=fix_changes or (["No changes needed."] if original else []),
                    validation=det,
                )
            )
            corrected_labels.append(corrected)

        corrected_text = format_segment_text(blocks, corrected_labels)
        combined_label = ", ".join(label for label in corrected_labels if label)
        overall_det = (
            validator.validate(combined_label)
            if combined_label
            else DeterministicValidationResult(passed=True, errors=[])
        )
        validation = build_validation_summary(overall_det, None)

        return PasteCorrectResponse(
            original_text=text,
            corrected_text=corrected_text,
            blocks=block_results,
            validation=validation,
        )

    def _correct_atlas_segments(self, text, atlas_segments, validator) -> PasteCorrectResponse:
        block_results: list[LabelBlockResult] = []
        corrected_labels: list[str] = []

        for i, segment in enumerate(atlas_segments):
            original = segment.candidate_label
            corrected, fix_changes = enforce_atlas_label(original) if original else ("", [])
            det = validator.validate(corrected)
            block_results.append(
                LabelBlockResult(
                    index=i,
                    timestamp_line=f"{segment.start} → {segment.end}",
                    original_label=original,
                    corrected_label=corrected,
                    changed=corrected != original,
                    changes=fix_changes or ["No changes needed."],
                    validation=det,
                )
            )
            corrected_labels.append(corrected)

        corrected_text = format_corrected_output(atlas_segments, corrected_labels)
        combined = ", ".join(corrected_labels)
        overall_det = validator.validate(combined) if combined else DeterministicValidationResult(
            passed=True, errors=[]
        )
        validation = build_validation_summary(overall_det, None)

        return PasteCorrectResponse(
            original_text=text,
            corrected_text=corrected_text,
            blocks=block_results,
            validation=validation,
        )
