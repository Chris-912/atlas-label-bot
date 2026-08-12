"""Atlas labeling standards — shared filtering, phrasing, and validation helpers."""

from __future__ import annotations

import re

from app.rules.loader import get_rules_loader
from app.schemas import ActionObservation, ObservationsResult, Violation

_TOOL_WORDS = (
    "scissors",
    "screwdriver",
    "brush",
    "sponge",
    "cloth",
    "flat iron",
    "rolling pin",
    "scooper",
    "grinder",
    "knife",
    "peeler",
    "wrench",
    "hammer",
    "pliers",
    "scooper",
    "metal scraper",
)

_EXCHANGE_VERBS = ("pass", "hand over", "switch", "set")
_SKIP_INVENTORY_VERBS = (
    "walk",
    "look",
    "inspect",
    "check",
    "examine",
    "reach",
    "idle",
    "navigate",
)


def filter_observations(observations: ObservationsResult) -> ObservationsResult:
    """Drop actions that Atlas standards say should not appear in labels."""
    atlas = get_rules_loader().atlas_rules
    skip_verbs = set(_SKIP_INVENTORY_VERBS)
    for item in atlas.get("do_not_label", []):
        for word in ("walk", "reach", "idle", "look", "inspect", "check", "examine", "navigate"):
            if word in item.lower():
                skip_verbs.add(word)

    kept: list[ActionObservation] = []
    for action in observations.actions:
        verb = action.verb.strip().lower()
        first = verb.split()[0]
        if first in skip_verbs or verb in skip_verbs:
            continue
        if action.completion in ("started", "partial") and first in ("reach", "touch", "move"):
            continue
        kept.append(action)

    order = 1
    for action in kept:
        action.order = order
        order += 1

    return ObservationsResult(
        actions=kept,
        summary=observations.summary,
        confidence=observations.confidence,
    )


def is_tool_name(text: str) -> bool:
    lower = text.lower()
    return any(tool in lower for tool in _TOOL_WORDS)


def infer_other_hand(hand: str) -> str | None:
    if hand == "left":
        return "right"
    if hand == "right":
        return "left"
    return None


def build_action_clause(action: ActionObservation) -> str:
    """Build one Atlas-style imperative clause from an observation."""
    verb = action.verb.strip().lower()
    obj = re.sub(r"^(a|an|the)\s+", "", action.object.strip().lower())
    if not verb or not obj:
        return ""

    descriptor = (action.descriptor or "").strip().lower()
    if descriptor and descriptor not in obj:
        obj = f"{descriptor} {obj}"

    hand = action.hand
    tool = next((t for t in _TOOL_WORDS if t in obj or t in verb), None)

    if verb in _EXCHANGE_VERBS and hand in ("left", "right"):
        other = infer_other_hand(hand)
        if other:
            return f"{verb} {obj} in {hand} hand to {other} hand"
        return f"{verb} {obj} with {hand} hand"

    if tool and hand in ("left", "right"):
        target = re.sub(re.escape(tool), "", obj).strip(" ,")
        if not target or target == obj:
            target = obj
        if verb in ("cut", "wipe", "scrub", "iron", "tighten", "loosen", "peel", "press", "twist", "squeeze"):
            return f"{verb} {target} with {tool} in {hand} hand"
        return f"{verb} {target} with {tool} in {hand} hand"

    if hand == "left":
        return f"{verb} {obj} with left hand"
    if hand == "right":
        return f"{verb} {obj} with right hand"
    if hand == "both":
        return f"{verb} {obj} with both hands"
    return f"{verb} {obj}"


def cap_action_clauses(clauses: list[str], max_actions: int = 3) -> list[str]:
    rules = get_rules_loader().atlas_rules.get("label_constraints", {})
    limit = rules.get("max_atomic_actions", max_actions)
    return clauses[:limit]


def check_hold_and_exchange(label_lower: str) -> list[Violation]:
    errors: list[Violation] = []
    hold_rules = get_rules_loader().hold_rules.get("hold_labeling", {})
    stationary = hold_rules.get("do_not_hold_label_stationary", [])

    for obj in stationary:
        if re.search(rf"\bhold\b.*\b{re.escape(obj)}\b", label_lower):
            errors.append(
                Violation(
                    type="RULE_ERROR",
                    message=f"Do not label holding stationary object '{obj}' — use tool-only phrasing if wiping.",
                )
            )

    if re.search(r"\b(give|put)\b[^,]*\bto (left|right) hand\b", label_lower):
        errors.append(
            Violation(
                type="RULE_ERROR",
                message="Hand exchange: use 'pass' or 'hand over' — not 'give' or 'put'.",
            )
        )

    rejected = get_rules_loader().hold_rules.get("hand_exchange", {}).get("rejected_patterns", [])
    for pattern in rejected:
        if pattern.lower() in label_lower:
            errors.append(
                Violation(
                    type="RULE_ERROR",
                    message=f"Hand exchange pattern '{pattern}' is not allowed.",
                )
            )

    return errors


def check_descriptor_adverbs(label_lower: str) -> list[Violation]:
    errors: list[Violation] = []
    adverbs = get_rules_loader().descriptor_rules.get("forbidden_vague_descriptors", [])
    for adv in adverbs:
        if re.search(rf"\b{re.escape(adv.lower())}\b", label_lower):
            errors.append(
                Violation(
                    type="RULE_ERROR",
                    message=f"Remove vague descriptor '{adv}'.",
                )
            )
    return errors


def check_missing_separators(label: str, label_lower: str) -> list[Violation]:
    if "," in label or re.search(r"\band\b", label_lower):
        return []
    if len(re.findall(r"\b(pick up|place|hold|pass|cut|wipe|fold|iron)\b", label_lower)) >= 2:
        return [
            Violation(
                type="GRAMMAR_ERROR",
                message="Separate atomic actions with a comma or 'and'.",
            )
        ]
    return []


def check_intent_phrases(label_lower: str) -> list[Violation]:
    errors: list[Violation] = []
    if re.search(r"\bto (cut|close|tighten|open|peel|fold)\b", label_lower):
        errors.append(
            Violation(
                type="RULE_ERROR",
                message="Remove intent phrasing — label the visible action only (not 'to cut/to close').",
            )
        )
    return errors


def check_segment_duration_warning(duration_sec: float) -> Violation | None:
    policy = get_rules_loader().atlas_rules.get("segment_policy", {})
    max_dur = policy.get("max_duration_seconds", 10)
    if duration_sec > max_dur:
        return Violation(
            type="RULE_ERROR",
            message=f"Segment span {duration_sec:.1f}s exceeds {max_dur}s — consider splitting per Atlas boundaries.",
        )
    return None
