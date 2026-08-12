"""Final Atlas segment verification — video + rulebook → label + confidence."""

from __future__ import annotations

from pathlib import Path

from app.ai.billing_fallback import candidate_label_to_observations, is_billing_error, is_vision_response_error
from app.ai.provider import get_vision_provider, load_system_prompt
from app.config import settings
from app.labeling.local_generator import LocalLabelGenerator
from app.validation.atlas_segments import AtlasSegmentEntry
from app.validation.atlas_standards import filter_observations
from app.validation.auto_fix import enforce_atlas_label
from app.video.frames import FrameSample


class FinalSegmentVerifier:
    PROMPT_VERSION = "final_verifier_v1"

    def __init__(self) -> None:
        self.provider = get_vision_provider()
        self.generator = LocalLabelGenerator()

    async def verify(
        self,
        *,
        video_path: str | Path,
        segment: AtlasSegmentEntry,
        frames: list[FrameSample],
    ) -> tuple[str, float, str]:
        """
        Returns (final_label, confidence 0-1, source).
        source is 'vision' or 'local'.
        """
        candidate = segment.candidate_label.strip()
        if not settings.ai_api_key or not frames:
            label, conf = self._local_fallback(candidate)
            return label, conf, "local"

        user_prompt = self._build_user_prompt(segment, candidate)
        try:
            data = await self.provider.complete_json_with_fallback(
                system_prompt=load_system_prompt("final_verifier"),
                user_prompt=user_prompt,
                video_path=str(video_path),
                frame_paths=[f.path for f in frames],
                temperature=0.1,
                max_tokens=settings.vision_max_tokens,
                max_frames=len(frames),
            )
            raw_label = str(data.get("label") or "").strip()
            confidence = _parse_confidence(data.get("confidence"))
            if not raw_label:
                raise RuntimeError("Final verifier returned empty label.")
            label, _ = enforce_atlas_label(raw_label)
            if not label and candidate:
                label, conf = self._local_fallback(candidate)
                return label, calibrate_confidence(
                    min(confidence, conf),
                    validation_passed=bool(label),
                    source="local",
                    label_changed=label != candidate,
                ), "local"
            return label, confidence, "vision"
        except Exception as exc:
            if is_billing_error(exc) or is_vision_response_error(exc):
                label, conf = self._local_fallback(candidate)
                return label, conf, "local"
            raise

    def _local_fallback(self, candidate: str) -> tuple[str, float]:
        if candidate.strip():
            observations = filter_observations(candidate_label_to_observations(candidate))
            label, _ = enforce_atlas_label(self.generator.generate(observations).label)
            return label or enforce_atlas_label(candidate)[0], 0.48
        return "", 0.25

    @staticmethod
    def _build_user_prompt(segment: AtlasSegmentEntry, candidate: str) -> str:
        lines = [
            f"Segment #{segment.number}",
            f"Time window: {segment.start} → {segment.end} {segment.display_duration()}",
            "Analyze ONLY this segment window. Do not include actions from other segments.",
            f"Attached frames: stills spanning {segment.start} to {segment.end}.",
        ]
        if candidate:
            lines.append(
                f"Existing label hypothesis (NOT ground truth — verify independently): {candidate}"
            )
        if segment.confidence:
            lines.append(
                f"Old confidence (ignore — compute new confidence for your final label): {segment.confidence}"
            )
        lines.append("Return JSON: {\"label\":\"...\",\"confidence\":0.0}")
        return "\n".join(lines)


def _parse_confidence(value: object) -> float:
    if value is None:
        return 0.5
    if isinstance(value, (int, float)):
        num = float(value)
        return max(0.0, min(1.0, num if num <= 1.0 else num / 100.0))
    text = str(value).strip().rstrip("%")
    try:
        num = float(text)
        return max(0.0, min(1.0, num / 100.0 if num > 1.0 else num))
    except ValueError:
        return 0.5
