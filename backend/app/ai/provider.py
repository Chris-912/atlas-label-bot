import base64
import json
import re
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

import httpx

from app.config import settings
from app.rules.prompt_context import (
    build_label_generation_rules,
    build_observation_guidance,
    build_rules_prompt,
)


def load_prompt(name: str) -> str:
    path = settings.prompts_dir / f"{name}_system.txt"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def load_system_prompt(name: str) -> str:
    """Base prompt file + Atlas rulebook when rules_in_prompt is enabled."""
    base = load_prompt(name)
    if not settings.rules_in_prompt:
        return base
    parts = [base, "---", "ATLAS RULEBOOK (mandatory):", build_rules_prompt()]
    if name == "observer":
        parts.extend(["", build_observation_guidance()])
    if name == "generator":
        parts.extend(["", build_label_generation_rules()])
    if name == "final_verifier":
        parts.append(
            "\nApply EVERY rule above when producing the final label. "
            "The rulebook overrides any conflicting instruction."
        )
    return "\n".join(parts)


def extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if not text:
        raise RuntimeError("AI returned an empty response.")

    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
        text = text.strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        salvaged = _salvage_json_object(text)
        if salvaged is not None:
            return salvaged
        raise RuntimeError(
            f"Failed to parse AI JSON response: {_json_error_preview(text)}"
        ) from None


def _json_error_preview(text: str) -> str:
    try:
        json.loads(text)
    except json.JSONDecodeError as exc:
        return str(exc)
    return "invalid JSON"


def _salvage_json_object(text: str) -> dict[str, Any] | None:
    """Best-effort recovery for truncated or noisy model JSON."""
    start = text.find("{")
    if start < 0:
        return None

    snippet = text[start:]

    # Prefer a balanced object slice when the model adds trailing prose.
    depth = 0
    in_string = False
    escape = False
    end_index = -1
    for i, ch in enumerate(snippet):
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                end_index = i + 1
                break

    candidates: list[str] = []
    if end_index > 0:
        candidates.append(snippet[:end_index])
    candidates.append(snippet)

    closers = ("", '"', '"}', '"]}', '"}]}', '"}}', '"}]}}')
    for base in candidates:
        trimmed = base.rstrip().rstrip(",")
        for suffix in closers:
            for extra in ("", "}", "]}", "}]}"):
                attempt = trimmed + suffix + extra
                try:
                    parsed = json.loads(attempt)
                except json.JSONDecodeError:
                    continue
                if isinstance(parsed, dict):
                    return parsed
    return None


class VisionProvider(ABC):
    @abstractmethod
    async def analyze_video(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        video_path: str | None = None,
        frame_paths: list[str] | None = None,
        frame_captions: list[str] | None = None,
        json_mode: bool = False,
        temperature: float = 0.2,
    ) -> str:
        ...

    @abstractmethod
    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        video_path: str | None = None,
        frame_paths: list[str] | None = None,
        frame_captions: list[str] | None = None,
        temperature: float = 0.2,
    ) -> dict[str, Any]:
        ...


class OpenAIVisionProvider(VisionProvider):
    MAX_FRAMES = 5

    def __init__(self) -> None:
        self.api_key = settings.ai_api_key
        self.model = settings.effective_ai_model
        self.base_url = settings.effective_ai_base_url.rstrip("/")

    def _request_headers(self) -> dict[str, str]:
        if "generativelanguage.googleapis.com" in self.base_url:
            return {"Authorization": f"Bearer {self.api_key}"}
        headers = {"Authorization": f"Bearer {self.api_key}"}
        if "openrouter.ai" in self.base_url:
            headers["HTTP-Referer"] = "http://localhost:5173"
            headers["X-Title"] = "Atlas Label Bot"
        return headers

    async def analyze_video(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        video_path: str | None = None,
        frame_paths: list[str] | None = None,
        frame_captions: list[str] | None = None,
        json_mode: bool = False,
        temperature: float = 0.2,
        max_tokens: int | None = None,
        max_frames: int | None = None,
    ) -> str:
        limit_frames = max_frames if max_frames is not None else settings.vision_max_frames
        token_limit = max_tokens if max_tokens is not None else settings.vision_max_tokens

        content: list[dict[str, Any]] = [{"type": "text", "text": user_prompt}]

        if frame_paths:
            for fp in frame_paths[:limit_frames]:
                b64 = base64.b64encode(Path(fp).read_bytes()).decode("utf-8")
                content.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
                    }
                )
        elif video_path:
            content[0]["text"] += (
                f"\n\nNote: Video file at {video_path}. "
                "Frame extraction was unavailable; infer conservatively from filename/context "
                "or return empty actions if no visual input is attached."
            )

        payload: dict[str, Any] = {
            "model": self.model if (frame_paths or video_path) else settings.effective_ai_text_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": content},
            ],
            "temperature": temperature,
            "max_tokens": token_limit,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        async with httpx.AsyncClient(timeout=180.0) as client:
            resp = await client.post(
                f"{self.base_url}/chat/completions",
                headers=self._request_headers(),
                json=payload,
            )
            if resp.is_error:
                detail = resp.text
                try:
                    detail = resp.json().get("error", {}).get("message", detail)
                except Exception:
                    pass
                raise RuntimeError(f"AI provider error ({resp.status_code}): {detail}")
            return resp.json()["choices"][0]["message"].get("content") or ""

    async def complete_json_with_fallback(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        video_path: str | None = None,
        frame_paths: list[str] | None = None,
        temperature: float = 0.1,
        max_tokens: int | None = None,
        max_frames: int | None = None,
    ) -> dict[str, Any]:
        """Retry with smaller payload on 402 / token-limit errors."""
        frames = list(frame_paths or [])
        tokens = max_tokens or settings.vision_max_tokens
        limits = [
            (len(frames[: max_frames or settings.vision_max_frames]), tokens),
            (min(3, len(frames)), min(384, tokens)),
            (min(2, len(frames)), 256),
            (min(1, len(frames)), 192),
        ]
        seen: set[tuple[int, int]] = set()
        last_error: Exception | None = None

        for frame_count, token_cap in limits:
            if not frames and frame_count > 0:
                continue
            key = (frame_count, token_cap)
            if key in seen:
                continue
            seen.add(key)
            try:
                return await self.complete_json(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    video_path=video_path,
                    frame_paths=frames[:frame_count] if frames else None,
                    temperature=temperature,
                    max_tokens=token_cap,
                    max_frames=frame_count if frames else None,
                )
            except RuntimeError as exc:
                last_error = exc
                msg = str(exc).lower()
                retryable = any(
                    s in msg
                    for s in (
                        "402",
                        "payment",
                        "credit",
                        "afford",
                        "token",
                        "limit exceeded",
                        "context",
                    )
                )
                if not retryable:
                    raise
        if last_error:
            raise last_error
        raise RuntimeError("Vision request failed after retries.")

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        video_path: str | None = None,
        frame_paths: list[str] | None = None,
        frame_captions: list[str] | None = None,
        temperature: float = 0.2,
        max_tokens: int | None = None,
        max_frames: int | None = None,
    ) -> dict[str, Any]:
        raw = await self.analyze_video(
            system_prompt=system_prompt,
            user_prompt=user_prompt + "\nJSON only.",
            video_path=video_path,
            frame_paths=frame_paths,
            frame_captions=frame_captions,
            json_mode=True,
            temperature=temperature,
            max_tokens=max_tokens,
            max_frames=max_frames,
        )
        return extract_json(raw)


class MockVisionProvider(VisionProvider):
    """Deterministic provider for local development without an API key."""

    _MOCK_OBSERVATIONS = {
        "actions": [
            {
                "verb": "pick up",
                "object": "red cup",
                "hand": "right",
                "descriptor": None,
                "evidence": "Mock observation — configure AI_API_KEY for real analysis.",
                "order": 1,
            }
        ],
        "summary": "Mock analysis for development.",
        "confidence": 0.9,
    }

    def _mock_payload(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        system = system_prompt.lower()

        if "corrector" in system:
            return {
                "label": "pick up red cup with right hand",
                "changes": ["Removed article 'the'."],
                "confidence": 0.88,
            }

        if "critic" in system:
            return {
                "result": "PASS",
                "violations": [],
                "confidence": 0.9,
                "summary": "Mock critic pass — configure AI_API_KEY for real validation.",
            }

        if "label generator" in system:
            return {
                "label": "pick up red cup with right hand",
                "reasoning": "Mock label from observations — configure AI_API_KEY for real generation.",
            }

        return dict(self._MOCK_OBSERVATIONS)

    async def analyze_video(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        video_path: str | None = None,
        frame_paths: list[str] | None = None,
        frame_captions: list[str] | None = None,
        json_mode: bool = False,
        temperature: float = 0.2,
        max_tokens: int | None = None,
        max_frames: int | None = None,
    ) -> str:
        return json.dumps(self._mock_payload(system_prompt, user_prompt))

    async def complete_json_with_fallback(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        video_path: str | None = None,
        frame_paths: list[str] | None = None,
        frame_captions: list[str] | None = None,
        temperature: float = 0.2,
        max_tokens: int | None = None,
        max_frames: int | None = None,
    ) -> dict[str, Any]:
        return await self.complete_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            video_path=video_path,
            frame_paths=frame_paths,
            frame_captions=frame_captions,
            temperature=temperature,
            max_tokens=max_tokens,
            max_frames=max_frames,
        )

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        video_path: str | None = None,
        frame_paths: list[str] | None = None,
        frame_captions: list[str] | None = None,
        temperature: float = 0.2,
        max_tokens: int | None = None,
        max_frames: int | None = None,
    ) -> dict[str, Any]:
        return self._mock_payload(system_prompt, user_prompt)


def get_vision_provider() -> VisionProvider:
    if not settings.ai_api_key:
        return MockVisionProvider()
    return OpenAIVisionProvider()


def resolve_provider_defaults(api_key: str, provider: str) -> dict[str, str]:
    """Defaults when provider is set explicitly or inferred from key prefix."""
    provider = provider.lower().strip()
    if provider == "groq" or api_key.startswith("gsk_"):
        return {
            "ai_provider": "groq",
            "ai_base_url": "https://api.groq.com/openai/v1",
            "ai_model": "qwen/qwen3.6-27b",
        }
    if provider == "openrouter" or api_key.startswith("sk-or-"):
        return {
            "ai_provider": "openrouter",
            "ai_base_url": "https://openrouter.ai/api/v1",
            "ai_model": "openai/gpt-4o-mini",
        }
    if provider in ("google", "gemini") or api_key.startswith(("AQ.", "AIza")):
        return {
            "ai_provider": "google",
            "ai_base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
            "ai_model": "gemini-flash-latest",
        }
    return {
        "ai_provider": provider or "openai",
        "ai_base_url": "https://api.openai.com/v1",
        "ai_model": "gpt-4o-mini",
    }
