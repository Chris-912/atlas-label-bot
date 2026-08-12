import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import settings


class RulesLoader:
    """Load versioned Atlas rules from structured JSON files."""

    def __init__(self, rules_dir: Path | None = None) -> None:
        self.rules_dir = rules_dir or settings.rules_dir

    def _load_json(self, filename: str) -> dict[str, Any]:
        path = self.rules_dir / filename
        if not path.exists():
            return {}
        with path.open(encoding="utf-8") as f:
            return json.load(f)

    @property
    def atlas_rules(self) -> dict[str, Any]:
        return self._load_json("atlas_rules.json")

    @property
    def forbidden_terms(self) -> dict[str, Any]:
        return self._load_json("forbidden_terms.json")

    @property
    def allowed_verbs(self) -> dict[str, Any]:
        return self._load_json("allowed_verbs.json")

    @property
    def hand_rules(self) -> dict[str, Any]:
        return self._load_json("hand_rules.json")

    @property
    def descriptor_rules(self) -> dict[str, Any]:
        return self._load_json("descriptor_rules.json")

    @property
    def object_naming(self) -> dict[str, Any]:
        return self._load_json("object_naming.json")

    @property
    def hold_rules(self) -> dict[str, Any]:
        return self._load_json("hold_rules.json")

    @property
    def examples(self) -> dict[str, Any]:
        return self._load_json("examples.json")

    @property
    def compact_rules(self) -> dict[str, Any]:
        return self._load_json("compact_rules.json")

    @property
    def version(self) -> str:
        return str(self.atlas_rules.get("version", "unknown"))

    def as_context(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "atlas_rules": self.atlas_rules,
            "forbidden_terms": self.forbidden_terms,
            "allowed_verbs": self.allowed_verbs,
            "hand_rules": self.hand_rules,
            "descriptor_rules": self.descriptor_rules,
            "object_naming": self.object_naming,
            "hold_rules": self.hold_rules,
            "examples": self.examples,
        }


@lru_cache
def get_rules_loader() -> RulesLoader:
    return RulesLoader()
