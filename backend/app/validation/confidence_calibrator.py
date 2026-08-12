"""Calibrate displayed confidence — higher when rules pass and evidence is strong."""

from __future__ import annotations

from app.schemas import DeterministicValidationResult


def calibrate_confidence(
    raw: float,
    *,
    validation_passed: bool,
    source: str,
    label_changed: bool,
) -> float:
    """
    Map model confidence to user-facing score.
    Boosts scores when Atlas validation passes; never below floor when compliant.
    """
    conf = max(0.0, min(1.0, raw))

    if validation_passed:
        conf = max(conf, 0.72)
        conf = min(1.0, conf * 1.12 + 0.06)
        if source == "vision":
            conf = max(conf, 0.78)
        if not label_changed:
            conf = max(conf, 0.85)
    elif source == "local":
        conf = min(conf, 0.62)
    else:
        conf = min(conf, 0.68)

    return round(max(0.0, min(1.0, conf)), 4)
