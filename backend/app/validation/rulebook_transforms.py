"""Rulebook-driven label transforms — mirrors manual instructions and rejected examples."""

from __future__ import annotations

import re

from app.rules.loader import get_rules_loader
from app.validation.label_normalizer import normalize_label

_REACH_CLAUSE = re.compile(r"\b(reach|reaching)\b", re.IGNORECASE)
_WALK_IDLE = re.compile(r"\b(walk|walking|idle|look|looking)\b", re.IGNORECASE)
_PASSIVE_SCENE = re.compile(
    r"\b(is|was|were|are)\s+(picked|placed|held|moved|transferred)\b", re.IGNORECASE
)
_INTENT_PICK_TOOL = re.compile(
    r"pick up (?P<tool>scissors|knife|brush|cloth|sponge|screwdriver|peeler|flat iron|rolling pin|grinder|scooper|wrench|hammer|pliers|metal scraper)"
    r"(?:\s+to\s+(?P<verb>cut|wipe|peel|scrub|iron|tighten|loosen|press|fold|open|close))?"
    r"(?:\s+(?P<obj>[\w\s]+?))?"
    r"(?:\s+with (?P<hand>left|right|both) hand)?",
    re.IGNORECASE,
)
_BARE_DIGITS = re.compile(r"\b(pick up|hold|place)\s+(\d+)\s+", re.IGNORECASE)


def apply_rulebook_transforms(label: str) -> tuple[str, list[str]]:
    """Apply Atlas manual instructions before constraint enforcement."""
    changes: list[str] = []
    if not label.strip():
        return "", changes

    rules = get_rules_loader()
    forbidden_verbs = set(
        v.lower().strip()
        for v in rules.compact_rules.get("forbidden_verbs", [])
        + rules.forbidden_terms.get("vague_verbs", [])
        + rules.allowed_verbs.get("forbidden_in_labels", [])
    )
    stationary = rules.hold_rules.get("hold_labeling", {}).get("do_not_hold_label_stationary", [])

    clauses = _split_clauses(label)
    kept: list[str] = []

    for clause in clauses:
        original = clause
        clause = _fix_passive_scene(clause, changes)
        clause = _fix_intent_pick_tool(clause, changes)
        clause = _strip_bare_digits(clause, changes)

        lower = clause.lower()
        if _REACH_CLAUSE.search(lower):
            changes.append(f"Removed reach action (Atlas manual): '{original}'.")
            continue
        if _WALK_IDLE.search(lower) and not _has_hand_object_interaction(lower):
            changes.append(f"Removed non-interaction action: '{original}'.")
            continue
        if any(re.search(rf"\bhold\b.*\b{re.escape(obj)}\b", lower) for obj in stationary):
            changes.append(f"Removed hold on stationary object: '{original}'.")
            continue

        first_verb = lower.split()[0] if lower.split() else ""
        if first_verb in forbidden_verbs:
            mapped = _map_forbidden_verb(clause, first_verb)
            if mapped:
                changes.append(f"Replaced forbidden verb '{first_verb}'.")
                clause = mapped
            else:
                changes.append(f"Dropped clause with forbidden verb '{first_verb}'.")
                continue

        if clause.strip():
            kept.append(clause.strip())

    text = ", ".join(kept) if kept else normalize_label(label)
    text = normalize_label(text)
    return text, changes


def _split_clauses(label: str) -> list[str]:
    return [c.strip() for c in re.split(r",|\band\b", label, flags=re.IGNORECASE) if c.strip()]


def _has_hand_object_interaction(lower: str) -> bool:
    return bool(re.search(r"\bwith (left|right|both) hand\b", lower)) or bool(
        re.search(r"\b(pick up|place|hold|cut|wipe|fold|iron|peel|pass|unwrap|press|rotate)\b", lower)
    )


def _fix_passive_scene(clause: str, changes: list[str]) -> str:
    if not _PASSIVE_SCENE.search(clause):
        return clause
    lower = clause.lower()
    hand = "right"
    if "left hand" in lower:
        hand = "left"
    elif "both hands" in lower:
        hand = "both"
    obj = re.sub(r"\b(a|an|the|is|was|were|are|picked|placed|held|moved|with)\b", " ", lower)
    obj = re.sub(r"\s+", " ", obj).strip(" ,")
    obj = re.sub(r"\b(left|right|both)\s+hand\b", "", obj).strip(" ,")
    if "picked" in lower or "pick" in lower:
        fixed = f"pick up {obj} with {hand} hand" if hand != "both" else f"pick up {obj} with both hands"
    elif "placed" in lower or "place" in lower:
        fixed = f"place {obj} with {hand} hand" if hand != "both" else f"place {obj} with both hands"
    elif "held" in lower or "hold" in lower:
        fixed = f"hold {obj} with {hand} hand" if hand != "both" else f"hold {obj} with both hands"
    else:
        return clause
    changes.append("Converted passive scene description to imperative.")
    return fixed


def _fix_intent_pick_tool(clause: str, changes: list[str]) -> str:
    m = _INTENT_PICK_TOOL.search(clause)
    if not m:
        if re.search(r"\bto (cut|close|tighten|open|peel|fold)\b", clause, re.IGNORECASE):
            cleaned = re.sub(r"\bto (cut|close|tighten|open|peel|fold)\b", "", clause)
            changes.append("Removed intent phrasing (Atlas manual).")
            return re.sub(r"\s+", " ", cleaned).strip(" ,")
        return clause

    tool = m.group("tool").lower()
    verb = (m.group("verb") or "cut").lower()
    obj = (m.group("obj") or "object").strip()
    hand = m.group("hand") or "right"
    obj = re.sub(r"\b(a|an|the)\b", "", obj).strip()
    fixed = f"{verb} {obj} with {tool} in {hand} hand"
    changes.append("Rewrote intent pick-up to tool-in-hand action (Atlas manual).")
    return fixed


def _strip_bare_digits(clause: str, changes: list[str]) -> str:
    def repl(match: re.Match) -> str:
        changes.append("Removed bare digit — use plural noun (Atlas manual).")
        return f"{match.group(1)} "

    return _BARE_DIGITS.sub(repl, clause)


def _map_forbidden_verb(clause: str, verb: str) -> str | None:
    mapping = {
        "transfer": "pass",
        "move": "place",
        "adjust": "reposition",
        "manipulate": None,
        "inspect": None,
        "check": None,
        "examine": None,
        "reach": None,
    }
    replacement = mapping.get(verb)
    if replacement is None:
        return None
    return re.sub(rf"^\s*{verb}\b", replacement, clause, flags=re.IGNORECASE)
