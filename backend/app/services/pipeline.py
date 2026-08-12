import json
import shutil
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from app.ai.observer import VideoObserver
from app.ai.vision_recheck import VisionRecheck
from app.config import settings
from app.db.models import Analysis, Segment, SegmentStatus, Validation
from app.labeling.local_generator import LocalLabelGenerator
from app.rules.loader import get_rules_loader
from app.schemas import PipelineResult
from app.validation.deterministic import DeterministicValidator
from app.validation.atlas_standards import filter_observations
from app.validation.label_normalizer import normalize_label
from app.validation.local_corrector import LocalCorrector
from app.validation.local_critic import LocalCritic
from app.validation.label_pipeline import finalize_label
from app.video.processor import VideoProcessor


class LabelingPipeline:
    """
    Cost-optimized pipeline:
      1 vision call → local label + local rules → optional 2nd vision ONLY on low confidence
    """

    def __init__(self, db: Session) -> None:
        self.db = db
        self.observer = VideoObserver()
        self.generator = LocalLabelGenerator()
        self.local_critic = LocalCritic()
        self.local_corrector = LocalCorrector()
        self.vision_recheck = VisionRecheck()
        self.validator = DeterministicValidator()
        self.video_processor = VideoProcessor()
        self.rules = get_rules_loader()

    async def run_full_pipeline(self, segment_id: int) -> PipelineResult:
        segment = self.db.get(Segment, segment_id)
        if not segment:
            raise ValueError(f"Segment {segment_id} not found")

        vision_calls = 0
        frames = self.video_processor.extract_segment_frames(
            segment.video_path,
            max_frames=settings.vision_max_frames,
        )

        # ── ONE vision request ────────────────────────────────────────
        candidate = (segment.original_atlas_label or segment.ai_label or "").strip()
        observations, raw_obs = await self.observer.observe(
            segment.video_path,
            frames=frames,
            candidate_label=candidate or None,
        )
        vision_calls = 1 if settings.ai_api_key else 0
        self._save_analysis(
            segment,
            observations_json=observations.model_dump_json(),
            raw_response=raw_obs,
            prompt_version=VideoObserver.PROMPT_VERSION,
        )
        segment.status = SegmentStatus.ANALYZED.value

        observations = filter_observations(observations)

        # ── Local label + local Atlas rules (no API) ──────────────────
        draft_label = normalize_label(self.generator.generate(observations).label)
        segment.ai_label = draft_label
        segment.status = SegmentStatus.LABELED.value

        final_label, validation = finalize_label(
            observations,
            draft_label,
            validator=self.validator,
            critic=self.local_critic,
            corrector=self.local_corrector,
        )

        # ── Second vision ONLY on low confidence ──────────────────────
        low_confidence = (
            validation.confidence < settings.confidence_threshold_medium
            or validation.recommendation in ("stop", "review")
            or not validation.overall_passed
        )
        if (
            low_confidence
            and settings.critic_enabled
            and settings.critic_max_frames > 0
            and settings.ai_api_key
        ):
            refined_obs, vision_critic = await self.vision_recheck.recheck(
                video_path=segment.video_path,
                frames=frames,
                observations=observations,
                label=final_label,
            )
            vision_calls += 1
            observations = filter_observations(refined_obs)
            final_label = normalize_label(self.generator.generate(observations).label)
            final_label, validation = finalize_label(
                observations,
                final_label,
                validator=self.validator,
                critic=self.local_critic,
                corrector=self.local_corrector,
            )
            validation.critic = vision_critic

        self._save_validation(segment, validation.deterministic, validation.critic, vision_calls)

        segment.final_label = final_label
        segment.confidence = validation.confidence
        segment.status = SegmentStatus.VALIDATED.value
        self.db.commit()
        self.db.refresh(segment)

        return PipelineResult(
            segment_id=segment.id,
            observations=observations,
            draft_label=draft_label,
            final_label=final_label,
            validation=validation,
            confidence=validation.confidence,
            recommendation=validation.recommendation,
            pipeline_version="v4-cost-optimized",
            vision_api_calls=vision_calls,
            ai_correction_calls=0,
        )

    def _save_analysis(
        self,
        segment: Segment,
        *,
        observations_json: str,
        raw_response: str,
        prompt_version: str,
    ) -> None:
        analysis = Analysis(
            segment_id=segment.id,
            model=settings.effective_ai_model,
            prompt_version=prompt_version,
            observations_json=observations_json,
            raw_response=raw_response,
        )
        self.db.add(analysis)

    def _save_validation(self, segment: Segment, det, critic, vision_calls: int) -> None:
        record = Validation(
            segment_id=segment.id,
            rule_version=self.rules.version,
            deterministic_errors=json.dumps([e.model_dump() for e in det.errors]),
            critic_result=critic.result if critic else None,
            critic_response=json.dumps(
                {
                    "source": "local_critic",
                    "vision_api_calls": vision_calls,
                    "critic": critic.model_dump() if critic else None,
                }
            ),
        )
        self.db.add(record)


def save_uploaded_video(upload_file, filename: str) -> str:
    storage = Path(settings.video_storage_path)
    if not storage.is_absolute():
        storage = settings.project_root / settings.video_storage_path
    storage.mkdir(parents=True, exist_ok=True)
    ext = Path(filename).suffix or ".mp4"
    dest = storage / f"{uuid.uuid4().hex}{ext}"
    with dest.open("wb") as out:
        shutil.copyfileobj(upload_file.file, out)
    return str(dest)
