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
    azure_openai_api_key: str
    azure_project_endpoint: str | None = None
    azure_chat_model: str = "gpt-4.1-mini"
    azure_whisper_model: str = "whisper"
    # Back-compat aliases from furnace .env
    azure_openai_model: str | None = None

    karma_host: str = "127.0.0.1"
    karma_port: int = 8790

    # Sarvam AI — STT (Saaras) + TTS (Bulbul) for Indian languages
    sarvam_api_key: str = ""
    sarvam_stt_model: str = "saaras:v3"
    sarvam_tts_model: str = "bulbul:v3"
    sarvam_tts_speaker: str = "priya"

    @property
    def openai_base(self) -> str:
        return normalize_openai_base(self.azure_openai_endpoint)

    @property
    def chat_url(self) -> str:
        return f"{self.openai_base}/chat/completions"

    @property
    def transcribe_url(self) -> str:
        return f"{self.openai_base}/audio/transcriptions"

    @property
    def chat_model(self) -> str:
        return self.azure_chat_model or self.azure_openai_model or "gpt-4.1-mini"


@lru_cache
def get_settings() -> Settings:
    return Settings()
