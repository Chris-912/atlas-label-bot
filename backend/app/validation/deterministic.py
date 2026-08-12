import re

from app.rules.loader import RulesLoader, get_rules_loader
from app.schemas import DeterministicValidationResult, Violation
from app.validation.atlas_standards import (
    check_descriptor_adverbs,
    check_hold_and_exchange,
    check_intent_phrases,
    check_missing_separators,
)


class DeterministicValidator:
    def __init__(self, rules_loader: RulesLoader | None = None) -> None:
        self.rules = rules_loader or get_rules_loader()

    def validate(self, label: str, observations_hands: list[str] | None = None) -> DeterministicValidationResult:
        errors: list[Violation] = []
        label_stripped = label.strip()

        if not label_stripped:
            errors.append(Violation(type="RULE_ERROR", message="Label is empty."))
            return DeterministicValidationResult(passed=False, errors=errors)

        constraints = self.rules.atlas_rules.get("label_constraints", {})
        min_len = constraints.get("min_length", 3)
        max_len = constraints.get("max_length", 500)

        if len(label_stripped) < min_len:
            errors.append(Violation(type="RULE_ERROR", message=f"Label shorter than minimum ({min_len})."))
        if len(label_stripped) > max_len:
            errors.append(Violation(type="RULE_ERROR", message=f"Label exceeds maximum length ({max_len})."))

        label_lower = label_stripped.lower()
        forbidden = self.rules.forbidden_terms

        for term in forbidden.get("terms", []):
            if term.lower() in label_lower:
                errors.append(
                    Violation(type="RULE_ERROR", message=f"Forbidden term detected: '{term}'.")
                )
        for phrase in forbidden.get("phrases", []):
            if phrase.lower() in label_lower:
                errors.append(
                    Violation(type="RULE_ERROR", message=f"Forbidden phrase detected: '{phrase}'.")
                )

        for verb in forbidden.get("vague_verbs", []):
            if re.search(rf"\b{re.escape(verb.strip().lower())}\b", label_lower):
                errors.append(
                    Violation(
                        type="RULE_ERROR",
                        message=f"Vague verb '{verb.strip()}' — use a specific visible action.",
                    )
                )

        padded = f" {label_lower} "
        for pronoun in forbidden.get("pronouns", self.rules.object_naming.get("pronouns_forbidden", [])):
            token = pronoun.strip().lower()
            if re.search(rf"\b{re.escape(token)}\b", label_lower):
                errors.append(
                    Violation(
                        type="RULE_ERROR",
                        message=f"Pronoun '{token}' — name the object explicitly.",
                    )
                )

        if self.rules.atlas_rules.get("style", {}).get("no_articles", True):
            for article in ["a", "an", "the"]:
                if re.search(rf"\b{article}\b", label_lower):
                    errors.append(
                        Violation(
                            type="RULE_ERROR",
                            message=f"Article '{article}' — Atlas style omits articles (e.g. 'iron white shirt').",
                        )
                    )

        if self.rules.atlas_rules.get("style", {}).get("no_ing_forms", True):
            for clause in self._split_clauses(label_stripped):
                first_word = clause.strip().split()[0].lower() if clause.strip() else ""
                if re.match(r"^[a-z]+ing$", first_word):
                    errors.append(
                        Violation(
                            type="GRAMMAR_ERROR",
                            message=f"-ing form '{first_word}' — use imperative (e.g. 'iron shirt' not 'ironing shirt').",
                        )
                    )

        generic = self.rules.object_naming.get("generic_terms_to_avoid", [])
        for term in generic:
            if re.search(rf"\b{re.escape(term.lower())}\b", label_lower):
                errors.append(
                    Violation(type="RULE_ERROR", message=f"Generic object term used: '{term}'.")
                )

        style = self.rules.atlas_rules.get("style", {})
        if style.get("voice") == "imperative":
            vague_starts = ("the person", "user ", "someone ", "they ")
            if any(label_lower.startswith(s) for s in vague_starts):
                errors.append(
                    Violation(
                        type="GRAMMAR_ERROR",
                        message="Use imperative action style, not third-person scene description.",
                    )
                )

        if self.rules.hand_rules.get("require_hand_when") and observations_hands:
            known_hands = [h for h in observations_hands if h in ("left", "right", "both")]
            if known_hands and known_hands != ["unknown"]:
                hand_patterns = []
                for patterns in self.rules.hand_rules.get("label_patterns", {}).values():
                    hand_patterns.extend(patterns)
                if not any(p.lower() in label_lower for p in hand_patterns):
                    errors.append(
                        Violation(
                            type="RULE_ERROR",
                            message="Hand specification required but no hand phrase found in label.",
                        )
                    )

        errors.extend(self._check_length_and_structure(label_stripped, label_lower))
        errors.extend(self._check_imperative_and_verbs(label_lower))
        errors.extend(check_hold_and_exchange(label_lower))
        errors.extend(check_descriptor_adverbs(label_lower))
        errors.extend(check_intent_phrases(label_lower))
        errors.extend(check_missing_separators(label_stripped, label_lower))
        errors.extend(self._check_forbidden_exchange_verbs(label_lower))

        return DeterministicValidationResult(passed=len(errors) == 0, errors=errors)

    def _check_forbidden_exchange_verbs(self, label_lower: str) -> list[Violation]:
        errors: list[Violation] = []
        for verb in self.rules.atlas_rules.get("style", {}).get("forbidden_exchange_verbs", []):
            if re.search(rf"\b{re.escape(verb.lower())}\b", label_lower):
                errors.append(
                    Violation(
                        type="RULE_ERROR",
                        message=f"Forbidden exchange verb '{verb}' — use pass or hand over.",
                    )
                )
        return errors

    def _check_length_and_structure(self, label_stripped: str, label_lower: str) -> list[Violation]:
        errors: list[Violation] = []
        constraints = self.rules.atlas_rules.get("label_constraints", {})
        max_words = constraints.get("max_words") or self.rules.atlas_rules.get("style", {}).get("max_words", 20)
        max_actions = constraints.get("max_atomic_actions", 3)

        words = label_stripped.split()
        if len(words) > max_words:
            errors.append(
                Violation(
                    type="RULE_ERROR",
                    message=f"Label has {len(words)} words — stay under {max_words} words.",
                )
            )

        clauses = self._split_action_clauses(label_stripped)
        if len(clauses) > max_actions:
            errors.append(
                Violation(
                    type="RULE_ERROR",
                    message=f"Label has {len(clauses)} actions — max {max_actions} atomic actions per segment.",
                )
            )

        separator_count = label_lower.count(",") + len(re.findall(r"\band\b", label_lower))
        if separator_count > 2:
            errors.append(
                Violation(
                    type="RULE_ERROR",
                    message="Too many action separators — use at most two commas or 'and' (max 3 actions).",
                )
            )

        if "no action" in label_lower and len(clauses) > 1:
            errors.append(
                Violation(
                    type="RULE_ERROR",
                    message="'No action' cannot be combined with other actions in the same label.",
                )
            )

        if re.search(r"\b(pick up|hold|place)\s+\d+\b", label_lower):
            errors.append(
                Violation(
                    type="RULE_ERROR",
                    message="Avoid bare digits — use plural noun or word number (e.g. 'three knives').",
                )
            )

        return errors

    def _check_imperative_and_verbs(self, label_lower: str) -> list[Violation]:
        errors: list[Violation] = []
        if re.search(r"\bpick\b(?!\s+up\b)", label_lower):
            errors.append(
                Violation(type="RULE_ERROR", message="Use 'pick up' — not standalone 'pick'.")
            )
        if re.search(r"\b(take|grasp)\b", label_lower):
            errors.append(
                Violation(type="RULE_ERROR", message="Use 'pick up' instead of 'take' or 'grasp'.")
            )
        return errors

    @staticmethod
    def _split_action_clauses(label: str) -> list[str]:
        parts = re.split(r",|\band\b", label, flags=re.IGNORECASE)
        return [p.strip() for p in parts if p.strip()]

    @staticmethod
    def _split_clauses(label: str) -> list[str]:
        return [c.strip() for c in re.split(r"[;,]", label) if c.strip()]
