from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ai_provider: str = "openai"
    ai_api_key: str = ""
    ai_model: str = "gpt-4o"
    ai_base_url: str = "https://api.openai.com/v1"
    ai_text_model: str = ""

    database_url: str = "sqlite:///./data/atlas_label_bot.db"
    app_env: str = "development"
    log_level: str = "INFO"
    video_storage_path: str = "./data/videos"

    atlas_automation_enabled: bool = False
    atlas_auto_submit: bool = False

    confidence_threshold_high: float = 0.85
    confidence_threshold_medium: float = 0.60

    # Vision pipeline cost controls
    vision_max_frames: int = 4
    vision_image_size: int = 320
    vision_max_tokens: int = 1024
    batch_max_segments: int = 50
    batch_frames_per_segment: int = 2
    critic_enabled: bool = False
    critic_max_frames: int = 0
    rules_in_prompt: bool = True
    ai_correction_enabled: bool = False

    @property
    def project_root(self) -> Path:
        return _PROJECT_ROOT

    @property
    def rules_dir(self) -> Path:
        return self.project_root / "rules"

    @property
    def effective_ai_base_url(self) -> str:
        if self.ai_base_url and self.ai_base_url != "https://api.openai.com/v1":
            return self.ai_base_url
        from app.ai.provider import resolve_provider_defaults

        return resolve_provider_defaults(self.ai_api_key, self.ai_provider)["ai_base_url"]

    @property
    def effective_ai_model(self) -> str:
        from app.ai.provider import resolve_provider_defaults

        defaults = resolve_provider_defaults(self.ai_api_key, self.ai_provider)
        if self.ai_model in ("gpt-4o", "gpt-4o-mini") and defaults["ai_provider"] not in ("openai", "openrouter"):
            return defaults["ai_model"]
        if self.ai_model.startswith("openai/") and defaults["ai_provider"] == "google":
            return defaults["ai_model"]
        return self.ai_model or defaults["ai_model"]

    @property
    def effective_ai_text_model(self) -> str:
        if self.ai_text_model:
            return self.ai_text_model
        if self.ai_provider == "groq" or self.ai_api_key.startswith("gsk_"):
            return "llama-3.3-70b-versatile"
        return self.effective_ai_model

    @property
    def prompts_dir(self) -> Path:
        return self.project_root / "prompts"


settings = Settings()
