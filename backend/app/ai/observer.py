import json
from pathlib import Path

from app.ai.billing_fallback import (
    candidate_label_to_observations,
    is_billing_error,
    is_vision_response_error,
)
from app.ai.provider import get_vision_provider, load_system_prompt
from app.config import settings
from app.schemas import ObservationsResult
from app.validation.atlas_segments import AtlasSegmentEntry
from app.validation.label_normalizer import _ING_TO_IMPERATIVE
from app.video.frames import FrameSample
from app.video.processor import VideoProcessor


class VideoObserver:
    """Vision call — structured action inventory, no final label."""

    PROMPT_VERSION = "observer_v7-precision-inventory"

    def __init__(self) -> None:
        self.provider = get_vision_provider()
        self.video_processor = VideoProcessor()

    async def observe(
        self,
        video_path: str | Path,
        frames: list[FrameSample] | None = None,
        *,
        candidate_label: str | None = None,
        segment: AtlasSegmentEntry | None = None,
    ) -> tuple[ObservationsResult, str]:
        path = Path(video_path)
        max_frames = settings.vision_max_frames
        if frames is None:
            frames = self.video_processor.extract_segment_frames(path, max_frames=max_frames)

        frames = frames[:max_frames]
        user_prompt = self._build_user_prompt(frames, candidate_label=candidate_label, segment=segment)

        try:
            data = await self._vision_call(path, frames, user_prompt)
            observations = ObservationsResult.model_validate(data)
        except RuntimeError as exc:
            if not is_billing_error(exc) and not is_vision_response_error(exc):
                raise
            if candidate_label and candidate_label.strip():
                observations = candidate_label_to_observations(candidate_label)
            else:
                observations = ObservationsResult(
                    summary="Vision response unusable — no candidate label for fallback.",
                    confidence=0.2,
                )
        except Exception as exc:
            if not is_vision_response_error(exc):
                raise
            if candidate_label and candidate_label.strip():
                observations = candidate_label_to_observations(candidate_label)
            else:
                observations = ObservationsResult(
                    summary="Vision response unusable — no candidate label for fallback.",
                    confidence=0.2,
                )

        observations = self._sort_and_number(observations)
        observations = self._normalize_action_verbs(observations)
        return observations, json.dumps(observations.model_dump())

    @staticmethod
    def _build_user_prompt(
        frames: list[FrameSample],
        *,
        candidate_label: str | None = None,
        segment: AtlasSegmentEntry | None = None,
    ) -> str:
        lines = [
            "Analyze the ENTIRE segment from start to end. Action inventory ONLY — no final Atlas label.",
            "Use all attached frames in chronological order. Apply all 7 review passes before responding.",
            f"Attached frames: {len(frames)} stills spanning the full segment window.",
        ]
        if segment is not None:
            lines.append(
                f"Segment #{segment.number} time window: {segment.start} → {segment.end} "
                f"{segment.display_duration()} — analyze ONLY this window."
            )
        if candidate_label and candidate_label.strip():
            lines.append(
                f"Supplied label (prediction only — verify independently, do not copy): "
                f"{candidate_label.strip()}"
            )
        if frames and frames[0].time_sec is not None:
            times = [f.time_sec for f in frames if f.time_sec is not None]
            if times:
                lines.append(f"Frame times (seconds): {', '.join(f'{t:.1f}' for t in times)}")
        lines.append(
            'Return JSON: {"actions":[{"order":1,"verb":"...","object":"...",'
            '"hand":"left|right|both|unknown","descriptor":null,'
            '"other_hand_action":null,"timing":"...","completion":"complete|partial|started|unknown",'
            '"relation":"before|after|simultaneous|solo","evidence":"..."}],'
            '"summary":"...","confidence":0.0}'
        )
        return "\n".join(lines)

    async def _vision_call(
        self, path: Path, frames: list[FrameSample], user_prompt: str
    ) -> dict:
        return await self.provider.complete_json_with_fallback(
            system_prompt=load_system_prompt("observer"),
            user_prompt=user_prompt,
            video_path=str(path),
            frame_paths=[f.path for f in frames],
            temperature=0.1,
            max_tokens=settings.vision_max_tokens,
            max_frames=len(frames),
        )

    @staticmethod
    def _normalize_action_verbs(observations: ObservationsResult) -> ObservationsResult:
        for action in observations.actions:
            verb = action.verb.strip().lower()
            first = verb.split()[0]
            if first in _ING_TO_IMPERATIVE:
                action.verb = verb.replace(first, _ING_TO_IMPERATIVE[first], 1)
            else:
                action.verb = verb
            action.object = action.object.strip().lower()
        return observations

    @staticmethod
    def _sort_and_number(observations: ObservationsResult) -> ObservationsResult:
        actions = list(observations.actions)
        actions.sort(key=lambda a: a.order if a.order is not None else 999)
        for i, action in enumerate(actions, start=1):
            if action.order is None:
                action.order = i
        observations.actions = actions
        return observations
