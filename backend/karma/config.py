from __future__ import annotations

from functools import lru_cache
from urllib.parse import urlparse

from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_openai_base(endpoint: str) -> str:
    raw = (endpoint or "").strip().rstrip("/")
    if not raw:
        return raw
    if raw.endswith("/chat/completions"):
        raw = raw[: -len("/chat/completions")]
    if "/openai/v1" in raw:
        return raw.split("/openai/v1")[0] + "/openai/v1"
    parsed = urlparse(raw)
    if parsed.netloc.endswith((".services.ai.azure.com", ".openai.azure.com")):
        return f"{parsed.scheme}://{parsed.netloc}/openai/v1"
    return raw


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    azure_openai_endpoint: str = "https://brun.services.ai.azure.com/openai/v1"
    azure_openai_api_key: str = ""
    azure_project_endpoint: str | None = None
    azure_chat_model: str = "gpt-4.1-mini"
    azure_whisper_model: str = "whisper"
    # Back-compat aliases from furnace .env
    azure_openai_model: str | None = None

    # OpenRouter — interview, extraction, formulation, ask-the-record
    openrouter_api_key: str = ""
    openrouter_chat_model: str = "thinkingmachines/inkling-small:free"
    openrouter_site_url: str = "https://mental-health-ai-henna.vercel.app"
    openrouter_app_title: str = "Karma AI"

    karma_host: str = "127.0.0.1"
    karma_port: int = 8790

    # ElevenLabs — spoken voice when set
    elevenlabs_api_key: str = ""
    elevenlabs_voice_id: str = "EXAVITQu4vr4xnSDxMaL"
    elevenlabs_tts_model: str = "eleven_flash_v2_5"
    elevenlabs_stt_model: str = "scribe_v1"

    # Sarvam AI — fallback Indic speech if ElevenLabs is unset
    sarvam_api_key: str = ""
    sarvam_stt_model: str = "saaras:v3"
    sarvam_tts_model: str = "bulbul:v3"
    sarvam_tts_speaker: str = "priya"

    supabase_url: str = ""
    supabase_anon_key: str = ""
    database_url: str = ""
    # Optional pooler (DATABASE_POOLER_URL). Tried only if the direct host fails.
    # Do not invent a region — set this in .env when Supabase gives you one.
    database_pooler_url: str = ""

    # Demo username login is off unless both are set. Passwords must come from
    # the environment (JSON map), never from source or the browser bundle.
    karma_demo_login: bool = False
    karma_demo_passwords: str = ""

    @property
    def demo_login_enabled(self) -> bool:
        return bool(self.karma_demo_login)

    @property
    def demo_passwords_json(self) -> str:
        return self.karma_demo_passwords

    @property
    def voice_provider(self) -> str:
        # Mood MVP is text-only; STT/TTS providers are not used.
        return "disabled"

    @property
    def uses_openrouter(self) -> bool:
        return bool(self.openrouter_api_key)

    @property
    def openai_base(self) -> str:
        if self.uses_openrouter:
            return "https://openrouter.ai/api/v1"
        return normalize_openai_base(self.azure_openai_endpoint)

    @property
    def chat_url(self) -> str:
        return f"{self.openai_base}/chat/completions"

    @property
    def transcribe_url(self) -> str:
        return f"{self.openai_base}/audio/transcriptions"

    @property
    def chat_model(self) -> str:
        if self.uses_openrouter:
            return self.openrouter_chat_model
        return self.azure_chat_model or self.azure_openai_model or "gpt-4.1-mini"


@lru_cache
def get_settings() -> Settings:
    return Settings()
