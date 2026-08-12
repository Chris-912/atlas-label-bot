"""Optional second vision call — only on low confidence, uses fewer frames."""

import json
from pathlib import Path

from app.ai.provider import get_vision_provider, load_system_prompt
from app.config import settings
from app.schemas import CriticResult, ObservationsResult
from app.validation.label_normalizer import _ING_TO_IMPERATIVE
from app.video.frames import FrameSample


class VisionRecheck:
    """Second vision request when local confidence is low — not run on every analyze."""

    PROMPT_VERSION = "vision_recheck_v1"

    async def recheck(
        self,
        *,
        video_path: str | Path,
        frames: list[FrameSample],
        observations: ObservationsResult,
        label: str,
    ) -> tuple[ObservationsResult, CriticResult]:
        max_frames = settings.critic_max_frames
        if max_frames <= 0:
            raise ValueError("Vision recheck disabled (CRITIC_MAX_FRAMES=0).")

        use_frames = frames[:max_frames]
        provider = get_vision_provider()

        user_prompt = (
            "Re-check this segment. Prior observations and label may be wrong.\n"
            f"PRIOR OBSERVATIONS: {observations.model_dump_json()}\n"
            f"PRIOR LABEL: {label}\n"
            "Return JSON: "
            '{"actions":[...],"summary":"...","confidence":0.0,'
            '"recheck_result":"PASS|FAIL|UNCERTAIN","issues":["..."]}'
        )

        data = await provider.complete_json(
            system_prompt=load_system_prompt("observer"),
            user_prompt=user_prompt,
            video_path=str(video_path),
            frame_paths=[f.path for f in use_frames],
            temperature=0.1,
            max_tokens=settings.vision_max_tokens,
            max_frames=max_frames,
        )

        refined = ObservationsResult.model_validate(
            {k: data[k] for k in ("actions", "summary", "confidence") if k in data}
        )
        for action in refined.actions:
            verb = action.verb.strip().lower()
            first = verb.split()[0]
            if first in _ING_TO_IMPERATIVE:
                action.verb = verb.replace(first, _ING_TO_IMPERATIVE[first], 1)
            action.object = action.object.strip().lower()

        recheck_result = str(data.get("recheck_result", "UNCERTAIN")).upper()
        if recheck_result not in ("PASS", "FAIL", "UNCERTAIN"):
            recheck_result = "UNCERTAIN"

        critic = CriticResult(
            result=recheck_result,  # type: ignore[arg-type]
            violations=[],
            confidence=float(data.get("confidence", 0.7)),
            summary="Vision recheck: " + "; ".join(data.get("issues", [])[:3]) or recheck_result,
        )
        return refined, critic
