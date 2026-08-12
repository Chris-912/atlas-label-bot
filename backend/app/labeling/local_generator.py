"""Local Atlas label generation from structured observations — no API call."""

from app.schemas import LabelResult, ObservationsResult
from app.validation.auto_fix import enforce_atlas_label
from app.validation.atlas_standards import filter_observations
from app.validation.label_normalizer import normalize_label, scaffold_label_from_observations


class LocalLabelGenerator:
    PROMPT_VERSION = "local_generator_v2-atlas-standards"

    def generate(self, observations: ObservationsResult) -> LabelResult:
        filtered = filter_observations(observations)
        label, _ = enforce_atlas_label(scaffold_label_from_observations(filtered))
        label = normalize_label(label) if label else ""
        reasoning = "Generated locally from structured observations using Atlas rules."
        if not observations.actions:
            reasoning = "No visible actions observed — empty label."
        elif any(a.hand == "unknown" for a in observations.actions):
            reasoning += " Some hands unknown — review recommended."
        return LabelResult(label=label, reasoning=reasoning)
