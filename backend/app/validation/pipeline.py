from app.config import settings
from app.schemas import CriticResult, DeterministicValidationResult, ValidationSummary, Violation


def build_validation_summary(
    deterministic: DeterministicValidationResult,
    critic: CriticResult | None,
) -> ValidationSummary:
    det_passed = deterministic.passed
    critic_passed = critic.result == "PASS" if critic else False
    critic_uncertain = critic.result == "UNCERTAIN" if critic else True

    confidence = critic.confidence if critic else 0.0
    if not det_passed:
        confidence = min(confidence, settings.confidence_threshold_medium - 0.01)

    overall_passed = det_passed and critic_passed

    if overall_passed and confidence >= settings.confidence_threshold_high:
        recommendation = "ready"
    elif critic_uncertain or confidence < settings.confidence_threshold_medium:
        recommendation = "stop"
    else:
        recommendation = "review"

    return ValidationSummary(
        deterministic=deterministic,
        critic=critic,
        overall_passed=overall_passed,
        confidence=confidence,
        recommendation=recommendation,
    )
