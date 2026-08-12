"""Apply local fixes before optionally calling the AI corrector."""

from app.schemas import CorrectorResult, CriticResult, DeterministicValidationResult, ObservationsResult
from app.validation.auto_fix import enforce_atlas_label
from app.validation.deterministic import DeterministicValidator
from app.validation.label_normalizer import normalize_label, scaffold_label_from_observations


class LocalCorrector:
    def correct(
        self,
        *,
        observations: ObservationsResult,
        draft_label: str,
        deterministic: DeterministicValidationResult,
        critic: CriticResult,
    ) -> CorrectorResult:
        changes: list[str] = []
        label = normalize_label(draft_label)

        if not label or critic.result == "FAIL" or not deterministic.passed:
            scaffold = normalize_label(scaffold_label_from_observations(observations))
            if scaffold and scaffold != label:
                label = scaffold
                changes.append("Rebuilt label from observations scaffold.")

        if not label:
            return CorrectorResult(label="", changes=changes, confidence=0.0)

        fixed = normalize_label(label)
        if fixed != label:
            changes.append("Applied normalization (articles, -ing forms, hand phrasing).")
            label = fixed

        label, auto_changes = enforce_atlas_label(label)
        changes.extend(auto_changes)

        det = DeterministicValidator().validate(label, [a.hand for a in observations.actions])
        confidence = 0.82 if det.passed and critic.result != "FAIL" else 0.55
        if critic.result == "UNCERTAIN":
            confidence = min(confidence, 0.65)

        return CorrectorResult(label=label, changes=changes or ["No local changes needed."], confidence=confidence)
