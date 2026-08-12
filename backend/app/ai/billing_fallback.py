"""Fallback when vision API billing fails (402) — keep pipeline running locally."""

from __future__ import annotations

import json
import re

from pydantic import ValidationError

from app.schemas import ActionObservation, ObservationsResult


def is_billing_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(
        token in msg
        for token in (
            "402",
            "payment required",
            "payment",
            "insufficient credit",
            "insufficient quota",
            "credit",
            "afford",
            "billing",
            "balance",
        )
    )


def is_vision_response_error(exc: Exception) -> bool:
    """True when vision returned unusable JSON or schema."""
    if isinstance(exc, (json.JSONDecodeError, ValidationError)):
        return True
    msg = str(exc).lower()
    return any(
        token in msg
        for token in (
            "failed to parse ai json",
            "unterminated string",
            "expecting value",
            "invalid json",
            "validation error",
        )
    )


def candidate_label_to_observations(label: str) -> ObservationsResult:
    """Build a conservative action inventory from an existing candidate label."""
    clauses = [c.strip() for c in re.split(r"[,;]", label.strip()) if c.strip()]
    actions: list[ActionObservation] = []

    for i, clause in enumerate(clauses, start=1):
        parsed = _parse_clause(clause)
        if parsed:
            actions.append(
                ActionObservation(
                    verb=parsed["verb"],
                    object=parsed["object"],
                    hand=parsed["hand"],
                    evidence="Derived from candidate label — vision API unavailable; review recommended.",
                    order=i,
                )
            )

    confidence = 0.5 if actions else 0.25
    summary = (
        "Local fallback from candidate label (vision billing limit reached)."
        if actions
        else "No actions parsed from candidate label."
    )
    return ObservationsResult(actions=actions, summary=summary, confidence=confidence)


def _parse_clause(clause: str) -> dict[str, str] | None:
    text = clause.strip().lower()
    if not text:
        return None

    hand = "unknown"
    hand_rules = (
        (r"\bwith both hands\b", "both"),
        (r"\bwith left hand\b", "left"),
        (r"\bwith right hand\b", "right"),
        (r"\bwith scissors in right hand\b", "right"),
        (r"\bwith scissors in left hand\b", "left"),
        (r"\bin right hand\b", "right"),
        (r"\bin left hand\b", "left"),
    )
    for pattern, value in hand_rules:
        if re.search(pattern, text):
            hand = value
            text = re.sub(pattern, "", text).strip(" ,")
            break

    text = re.sub(r"\bwith scissors\b", "scissors", text)
    words = text.split()
    if not words:
        return None

    verb = words[0]
    obj = " ".join(words[1:]).strip(" ,")
    if not obj:
        obj = "object"

    return {"verb": verb, "object": obj, "hand": hand}
