"""Normalize AI labels toward Atlas style before/alongside validation."""

from __future__ import annotations

import re

from app.schemas import ObservationsResult
from app.validation.atlas_standards import build_action_clause, cap_action_clauses

_LABEL_SEPARATOR = ", "

_ING_TO_IMPERATIVE = {
    "ironing": "iron",
    "holding": "hold",
    "folding": "fold",
    "picking": "pick",
    "placing": "place",
    "moving": "move",
    "opening": "open",
    "closing": "close",
    "pushing": "push",
    "pulling": "pull",
    "turning": "turn",
    "pressing": "press",
    "tapping": "tap",
    "grabbing": "grab",
    "lifting": "lift",
    "lowering": "lower",
    "sliding": "slide",
    "wiping": "wipe",
    "pouring": "pour",
    "stirring": "stir",
    "cutting": "cut",
    "unfolding": "unfold",
    "adjusting": "reposition",
    "passing": "pass",
}


def normalize_label(label: str) -> str:
    text = label.strip().lower()
    if not text:
        return text

    clauses = [_normalize_clause(c.strip()) for c in re.split(r"[;,]", text) if c.strip()]
    clauses = cap_action_clauses(_dedupe_preserve_order(clauses))
    joined = _LABEL_SEPARATOR.join(clauses)
    return _insert_missing_separators(joined)


def _normalize_clause(clause: str) -> str:
    clause = re.sub(r"\s+", " ", clause).strip()
    clause = re.sub(r"\b(a|an|the)\s+", "", clause)

    words = clause.split()
    if words and words[0] in _ING_TO_IMPERATIVE:
        words[0] = _ING_TO_IMPERATIVE[words[0]]

    clause = " ".join(words)
    clause = re.sub(r"\b(it|this|that|them)\b", "", clause)
    clause = re.sub(r"\s+", " ", clause).strip(" ,")
    clause = re.sub(r"\btransfer\b", "pass", clause)
    clause = re.sub(r"\bhandover\b", "hand over", clause)
    clause = re.sub(r"\b(give|put)\b([^,]*\bto (left|right) hand\b)", r"pass\2", clause)
    clause = re.sub(r"\bto (cut|close|tighten|open|peel|fold)\b", "", clause)
    clause = re.sub(r"\b(take|grasp)\b", "pick up", clause)
    clause = re.sub(r"\busing (left|right|both) hand\b", r"with \1 hand", clause)
    clause = re.sub(r"\bwith both hand\b", "with both hands", clause)
    clause = re.sub(r"\s+", " ", clause).strip(" ,")
    return clause


def _dedupe_preserve_order(clauses: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for clause in clauses:
        if clause and clause not in seen:
            seen.add(clause)
            out.append(clause)
    return out


def scaffold_label_from_observations(observations: ObservationsResult) -> str:
    """Build an Atlas-shaped draft from structured observations."""
    ordered = sorted(
        observations.actions,
        key=lambda a: getattr(a, "order", 0) if hasattr(a, "order") else 0,
    )
    clauses: list[str] = []
    for action in ordered:
        clause = build_action_clause(action)
        if clause:
            clauses.append(clause)
    return _LABEL_SEPARATOR.join(cap_action_clauses(_dedupe_preserve_order(clauses)))


def _insert_missing_separators(label: str) -> str:
    """Insert commas between consecutive action verbs when none are present."""
    if "," in label or re.search(r"\band\b", label):
        return label
    pattern = r"\b(pick up|place|hold|pass|hand over|cut|wipe|fold|iron|open|close|push|pull)\b"
    if len(re.findall(pattern, label)) < 2:
        return label
    return re.sub(
        r"(?<=\b(?:hand|table|packet|shirt|cup|cloth|scissors|knife|blister|packet))\s+(?=(?:pick up|place|hold|pass|hand over|cut|wipe|fold|iron|open|close|push|pull)\b)",
        ", ",
        label,
        count=1,
    )
