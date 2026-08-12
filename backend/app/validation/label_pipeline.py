"""Shared validate → correct → validate loop for Atlas labels."""

from __future__ import annotations

from app.schemas import CriticResult, ObservationsResult, ValidationSummary
from app.validation.auto_fix import enforce_atlas_label
from app.validation.deterministic import DeterministicValidator
from app.validation.label_normalizer import normalize_label
from app.validation.local_corrector import LocalCorrector
from app.validation.local_critic import LocalCritic
from app.validation.pipeline import build_validation_summary


def finalize_label(
    observations: ObservationsResult,
    draft_label: str,
    *,
    validator: DeterministicValidator | None = None,
    critic: LocalCritic | None = None,
    corrector: LocalCorrector | None = None,
) -> tuple[str, ValidationSummary]:
    validator = validator or DeterministicValidator()
    critic = critic or LocalCritic()
    corrector = corrector or LocalCorrector()

    obs_hands = [a.hand for a in observations.actions]
    final_label = normalize_label(draft_label)
    det = validator.validate(final_label, obs_hands)
    critic_result = critic.critique(observations, final_label)

    if not det.passed or critic_result.result != "PASS":
        corrected = corrector.correct(
            observations=observations,
            draft_label=final_label,
            deterministic=det,
            critic=critic_result,
        )
        final_label = normalize_label(corrected.label)
        det = validator.validate(final_label, obs_hands)
        critic_result = critic.critique(observations, final_label)

    final_label, _ = enforce_atlas_label(final_label)
    det = validator.validate(final_label, obs_hands)
    critic_result = critic.critique(observations, final_label)

    return final_label, build_validation_summary(det, critic_result)
