"""Local semantic validation — compares label to observations without a vision API call."""

from __future__ import annotations

import re

from app.rules.loader import get_rules_loader
from app.schemas import ActionObservation, CriticResult, ObservationsResult, Violation
from app.validation.atlas_standards import (
    check_descriptor_adverbs,
    check_hold_and_exchange,
    check_intent_phrases,
)


class LocalCritic:
    """Validate label against observations and local rules — no vision model."""

    def critique(
        self,
        observations: ObservationsResult,
        label: str,
    ) -> CriticResult:
        violations: list[Violation] = []
        label_lower = label.strip().lower()

        if not observations.actions and label_lower:
            violations.append(
                Violation(
                    type="HALLUCINATION_ERROR",
                    message="Label present but no actions were observed.",
                )
            )

        if observations.actions and not label_lower:
            violations.append(
                Violation(
                    type="COVERAGE_ERROR",
                    message="Observations exist but label is empty.",
                )
            )

        clauses = [c.strip() for c in re.split(r"[;,]", label_lower) if c.strip()]

        for action in observations.actions:
            violations.extend(self._check_action_coverage(action, label_lower, clauses))

        violations.extend(self._check_hallucinated_clauses(observations, clauses))
        violations.extend(self._check_unknown_hands(observations, label_lower))
        violations.extend(self._check_completion(observations, label_lower))
        violations.extend(check_hold_and_exchange(label_lower))
        violations.extend(check_descriptor_adverbs(label_lower))
        violations.extend(check_intent_phrases(label_lower))

        confidence = self._compute_confidence(observations, violations)
        result = self._to_result(violations, confidence)

        return CriticResult(
            result=result,
            violations=violations,
            confidence=confidence,
            summary=self._summary(result, violations),
        )

    def _check_action_coverage(
        self,
        action: ActionObservation,
        label_lower: str,
        clauses: list[str],
    ) -> list[Violation]:
        violations: list[Violation] = []
        verb = action.verb.strip().lower()
        obj = action.object.strip().lower()
        verb_root = verb.split()[0]

        if not verb or not obj:
            return violations

        verb_found = verb in label_lower or verb_root in label_lower
        obj_found = obj in label_lower or any(word in label_lower for word in obj.split() if len(word) > 3)

        if not (verb_found and obj_found):
            violations.append(
                Violation(
                    type="COVERAGE_ERROR",
                    message=f"Observed action missing from label: {verb} {obj}.",
                )
            )
            return violations

        if action.hand in ("left", "right", "both"):
            hand_phrase = {
                "left": "left hand",
                "right": "right hand",
                "both": "both hands",
            }[action.hand]
            if hand_phrase not in label_lower:
                matching = [c for c in clauses if verb_root in c and obj.split()[0] in c]
                if matching and hand_phrase not in matching[0]:
                    violations.append(
                        Violation(
                            type="VISION_ERROR",
                            message=f"Hand mismatch: expected '{hand_phrase}' for {verb} {obj}.",
                        )
                    )

        return violations

    def _check_hallucinated_clauses(
        self,
        observations: ObservationsResult,
        clauses: list[str],
    ) -> list[Violation]:
        if not clauses or not observations.actions:
            return []

        violations: list[Violation] = []
        vague = set(get_rules_loader().forbidden_terms.get("vague_verbs", []))

        for clause in clauses:
            matched = False
            for action in observations.actions:
                verb_root = action.verb.split()[0].lower()
                obj_token = action.object.split()[0].lower()
                if verb_root in clause and (obj_token in clause or action.object.lower() in clause):
                    matched = True
                    break
            if not matched:
                violations.append(
                    Violation(
                        type="HALLUCINATION_ERROR",
                        message=f"Label clause not supported by observations: '{clause}'.",
                    )
                )
            for v in vague:
                if re.search(rf"\b{re.escape(v.strip())}\b", clause):
                    violations.append(
                        Violation(
                            type="RULE_ERROR",
                            message=f"Vague verb '{v.strip()}' in label clause.",
                        )
                    )
        return violations

    def _check_unknown_hands(
        self,
        observations: ObservationsResult,
        label_lower: str,
    ) -> list[Violation]:
        unknown_count = sum(1 for a in observations.actions if a.hand == "unknown")
        if unknown_count == 0:
            return []
        if unknown_count == len(observations.actions):
            return [
                Violation(
                    type="VISION_ERROR",
                    message="All observed hands are unknown — human review required.",
                )
            ]
        return []

    def _check_completion(
        self,
        observations: ObservationsResult,
        label_lower: str,
    ) -> list[Violation]:
        violations: list[Violation] = []
        for action in observations.actions:
            if action.completion in ("started", "partial") and action.verb.split()[0].lower() in (
                "reach",
                "touch",
                "move",
            ):
                verb = action.verb.lower()
                obj = action.object.lower()
                if verb in label_lower and obj.split()[0] in label_lower:
                    violations.append(
                        Violation(
                            type="VISION_ERROR",
                            message=f"Action '{verb} {obj}' may be incomplete ({action.completion}) — verify before labeling.",
                        )
                    )
            if action.completion == "unknown" and not label_lower:
                violations.append(
                    Violation(
                        type="VISION_ERROR",
                        message="Observed action completion unknown — human review required.",
                    )
                )
        return violations

    @staticmethod
    def _compute_confidence(observations: ObservationsResult, violations: list[Violation]) -> float:
        base = observations.confidence if observations.confidence is not None else 0.88
        penalty = 0.08 * len(violations)
        unknown_penalty = 0.05 * sum(1 for a in observations.actions if a.hand == "unknown")
        return max(0.0, min(1.0, base - penalty - unknown_penalty))

    @staticmethod
    def _to_result(violations: list[Violation], confidence: float) -> str:
        if not violations:
            return "PASS"
        types = {v.type for v in violations}
        if "HALLUCINATION_ERROR" in types:
            return "FAIL"
        if any(v.type == "VISION_ERROR" for v in violations):
            return "UNCERTAIN"
        if confidence < 0.6:
            return "FAIL"
        if confidence < 0.75:
            return "UNCERTAIN"
        return "FAIL"

    @staticmethod
    def _summary(result: str, violations: list[Violation]) -> str:
        if result == "PASS":
            return "Local validation passed — label matches observations and rules."
        if not violations:
            return "Local validation inconclusive."
        return f"Local validation {result}: {len(violations)} issue(s) found."
