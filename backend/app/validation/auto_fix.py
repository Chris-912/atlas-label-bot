"""Apply Atlas rulebook constraints automatically to any label."""

from __future__ import annotations

import re

from app.rules.loader import get_rules_loader
from app.validation.deterministic import DeterministicValidator
from app.validation.label_normalizer import normalize_label, _ING_TO_IMPERATIVE
from app.validation.rulebook_transforms import apply_rulebook_transforms

_STATIONARY = ("table", "wall", "window", "shelf", "floor", "counter")
_LOW_PRIORITY_VERBS = ("place", "put down", "set down", "release")
_MAX_ITERATIONS = 16


def _max_words() -> int:
    rules = get_rules_loader().atlas_rules.get("label_constraints", {})
    return rules.get("max_words") or rules.get("style", {}).get("max_words", 20)


def _max_actions() -> int:
    return get_rules_loader().atlas_rules.get("label_constraints", {}).get("max_atomic_actions", 3)


def split_clauses(label: str) -> list[str]:
    return [c.strip() for c in re.split(r",|\band\b", label, flags=re.IGNORECASE) if c.strip()]


def word_count(label: str) -> int:
    return len(label.split())


def clean_label(label: str) -> str:
    """Return the final Atlas-compliant label (best effort)."""
    text, _ = enforce_atlas_label(label)
    return text


def enforce_atlas_label(label: str) -> tuple[str, list[str]]:
    """
    Normalize and auto-fix until deterministic validation passes (best effort).
    """
    changes: list[str] = []
    text, rule_changes = apply_rulebook_transforms(label)
    changes.extend(rule_changes)
    text = _trim_to_limits(normalize_label(text), changes)
    if not text:
        return text, changes

    validator = DeterministicValidator()
    for _ in range(_MAX_ITERATIONS):
        det = validator.validate(text)
        if det.passed:
            return text, changes

        updated = _apply_error_fixes(text, det.errors)
        updated = _trim_to_limits(normalize_label(updated), changes)
        updated, more = apply_rulebook_transforms(updated)
        changes.extend(more)
        updated = _trim_to_limits(normalize_label(updated), changes)

        if updated != text:
            text = updated
            continue

        text = _force_pass(text, changes)
        if validator.validate(text).passed:
            return text, changes
        break

    return text, changes


def _trim_to_limits(text: str, changes: list[str]) -> str:
    if not text:
        return text
    clauses = split_clauses(text)
    max_actions = _max_actions()
    max_words = _max_words()

    while len(clauses) > max_actions:
        idx = _pick_clause_to_drop(clauses)
        dropped = clauses.pop(idx)
        changes.append(f"Dropped excess action (max {max_actions}): '{dropped}'.")

    text = _join_clauses(clauses)
    while word_count(text) > max_words and clauses:
        idx = _pick_clause_to_drop(clauses)
        dropped = clauses.pop(idx)
        changes.append(f"Trimmed to {max_words} words — removed '{dropped}'.")
        text = _join_clauses(clauses)

    return normalize_label(text)


def _force_pass(text: str, changes: list[str]) -> str:
    """Last resort: drop clauses until validation passes."""
    clauses = split_clauses(normalize_label(text))
    validator = DeterministicValidator()
    while clauses:
        candidate = normalize_label(_join_clauses(clauses))
        if validator.validate(candidate).passed:
            if candidate != text:
                changes.append("Auto-trimmed label to satisfy Atlas rules.")
            return candidate
        idx = _pick_clause_to_drop(clauses)
        clauses.pop(idx)
    return normalize_label(text)


def _drop_score(clause: str) -> tuple[int, int]:
    lower = clause.lower()
    score = 0
    if any(re.search(rf"\b{re.escape(obj)}\b", lower) for obj in _STATIONARY):
        score += 50
    if any(re.search(rf"\b{re.escape(v)}\b", lower) for v in _LOW_PRIORITY_VERBS):
        score += 30
    if re.search(r"\bhold\b", lower) and any(obj in lower for obj in _STATIONARY):
        score += 80
    return (score, 0)


def _pick_clause_to_drop(clauses: list[str]) -> int:
    if not clauses:
        return 0
    scored = [(i, _drop_score(c)) for i, c in enumerate(clauses)]
    scored.sort(key=lambda item: (item[1], item[0]), reverse=True)
    return scored[0][0]


def _join_clauses(clauses: list[str]) -> str:
    return ", ".join(clauses)


def _apply_error_fixes(label: str, errors) -> str:
    clauses = [c.strip() for c in split_clauses(label)]
    text = label

    for error in errors:
        msg = error.message.lower()
        if "article" in msg:
            clauses = [_strip_articles(c) for c in clauses]
        if "pronoun" in msg:
            clauses = [re.sub(r"\b(it|this|that|them|they)\b", "", c) for c in clauses]
            clauses = [re.sub(r"\s+", " ", c).strip(" ,") for c in clauses]
        if "pick up" in msg and "standalone" in msg:
            clauses = [re.sub(r"\bpick\b(?!\s+up\b)", "pick up", c) for c in clauses]
        if "take" in msg or "grasp" in msg:
            clauses = [re.sub(r"\b(take|grasp)\b", "pick up", c) for c in clauses]
        if "-ing form" in msg:
            clauses = [_fix_ing_clause(c) for c in clauses]
        if "stationary" in msg:
            clauses = [c for c in clauses if not _is_stationary_hold(c)]
        if "forbidden term" in msg or "vague verb" in msg or "forbidden exchange" in msg:
            clauses = [_fix_forbidden_verbs(c) for c in clauses]
            clauses = [c for c in clauses if c.strip()]
        if "intent phrasing" in msg or "to cut" in msg or "to close" in msg:
            clauses = [re.sub(r"\bto (cut|close|tighten|open|peel|fold)\b", "", c) for c in clauses]
        if "hand exchange" in msg:
            clauses = [re.sub(r"\b(give|put)\b", "pass", c) for c in clauses]
        if "separator" in msg or "separate atomic" in msg:
            text = normalize_label(_join_clauses(clauses) if clauses else text)
        if "max 3" in msg or "3 actions" in msg:
            while len(clauses) > _max_actions():
                clauses.pop(_pick_clause_to_drop(clauses))
        if "20 words" in msg or "words —" in msg:
            while word_count(_join_clauses(clauses)) > _max_words() and clauses:
                clauses.pop(_pick_clause_to_drop(clauses))
        if "generic object" in msg:
            clauses = [re.sub(r"\b(tool|object|item|thing|stuff|device)\b", "object", c) for c in clauses]
        if "descriptor" in msg and "vague" in msg:
            for adv in ("quickly", "slowly", "carefully", "gently", "roughly"):
                clauses = [re.sub(rf"\b{adv}\b", "", c) for c in clauses]

    clauses = [c for c in clauses if c.strip()]
    if clauses:
        return _join_clauses(clauses)
    return normalize_label(text)


def _strip_articles(clause: str) -> str:
    clause = re.sub(r"\b(a|an|the)\b", "", clause)
    return re.sub(r"\s+", " ", clause).strip(" ,")


def _fix_ing_clause(clause: str) -> str:
    words = clause.split()
    if words and words[0] in _ING_TO_IMPERATIVE:
        words[0] = _ING_TO_IMPERATIVE[words[0]]
    return " ".join(words)


def _fix_forbidden_verbs(clause: str) -> str:
    text = clause
    for verb, repl in (
        ("transfer", "pass"),
        ("adjust", "reposition"),
        ("move", "place"),
        ("manipulate", ""),
        ("inspect", ""),
        ("check", ""),
        ("examine", ""),
        ("reach", ""),
    ):
        if repl:
            text = re.sub(rf"\b{verb}\b", repl, text)
        else:
            text = re.sub(rf"\b{verb}\b", "", text)
    return re.sub(r"\s+", " ", text).strip(" ,")


def _is_stationary_hold(clause: str) -> bool:
    lower = clause.lower()
    return bool(re.search(r"\bhold\b", lower) and any(obj in lower for obj in _STATIONARY))
