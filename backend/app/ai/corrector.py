import json

from app.ai.provider import get_vision_provider, load_prompt
from app.schemas import CorrectorResult, CriticResult, ObservationsResult
from app.validation.label_normalizer import normalize_label, scaffold_label_from_observations


class LabelCorrector:
    """Optional text-only AI correction — no vision, no full rules dump."""

    PROMPT_VERSION = "corrector_v3-text-only"

    def __init__(self) -> None:
        self.provider = get_vision_provider()

    async def correct(
        self,
        *,
        observations: ObservationsResult,
        draft_label: str,
        critic: CriticResult,
        deterministic_errors: list[dict],
    ) -> CorrectorResult:
        scaffold = scaffold_label_from_observations(observations)
        issues = [v.message for v in critic.violations] + [
            e.get("message", "") for e in deterministic_errors
        ]

        user_prompt = (
            "Fix this Atlas label using ONLY the observations below.\n"
            "Rules: imperative verbs, no articles/pronouns, name objects, specify hands when known.\n\n"
            f"OBSERVATIONS:\n{observations.model_dump_json(indent=2)}\n\n"
            f"DRAFT:\n{draft_label}\n\n"
            f"SCAFFOLD:\n{scaffold}\n\n"
            f"ISSUES:\n{json.dumps(issues, indent=2)}\n\n"
            'Return JSON: {"label":"...","changes":["..."],"confidence":0.0}'
        )

        data = await self.provider.complete_json(
            system_prompt=load_prompt("corrector"),
            user_prompt=user_prompt,
            temperature=0.1,
        )
        result = CorrectorResult.model_validate(data)
        result.label = normalize_label(result.label)
        if not result.label and scaffold:
            result.label = normalize_label(scaffold)
            result.changes = list(result.changes) + ["Fell back to observation scaffold."]
        return result
