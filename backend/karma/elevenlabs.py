from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

ELEVEN_BASE = "https://api.elevenlabs.io"

# Sarah — calm conversational default. Override with ELEVENLABS_VOICE_ID.
DEFAULT_VOICE_ID = "EXAVITQu4vr4xnSDxMaL"


def _iso_lang(code: str | None) -> str | None:
    c = (code or "").strip()
    if not c or c == "unknown":
        return None
    return c.split("-", 1)[0].lower()


@dataclass
class ElevenLabsClient:
    api_key: str
    http: httpx.AsyncClient
    voice_id: str = DEFAULT_VOICE_ID
    tts_model: str = "eleven_flash_v2_5"
    stt_model: str = "scribe_v1"

    def _headers(self) -> dict[str, str]:
        return {"xi-api-key": self.api_key}

    async def synthesize(self, text: str) -> tuple[bytes, str]:
        if not self.api_key:
            raise RuntimeError("ELEVENLABS_API_KEY not configured")
        line = (text or "").strip()
        if not line:
            raise ValueError("empty text")
        if len(line) > 2400:
            line = line[:2400]
        voice = (self.voice_id or DEFAULT_VOICE_ID).strip() or DEFAULT_VOICE_ID
        r = await self.http.post(
            f"{ELEVEN_BASE}/v1/text-to-speech/{voice}",
            params={"output_format": "mp3_44100_128"},
            headers={**self._headers(), "Content-Type": "application/json", "Accept": "audio/mpeg"},
            json={
                "text": line,
                "model_id": self.tts_model or "eleven_flash_v2_5",
                "voice_settings": {
                    "stability": 0.45,
                    "similarity_boost": 0.75,
                    "style": 0.15,
                    "speed": 0.96,
                },
            },
            timeout=90.0,
        )
        if r.status_code >= 400:
            raise RuntimeError(f"ElevenLabs TTS {r.status_code}: {r.text[:400]}")
        return r.content, "audio/mpeg"

    async def transcribe(
        self,
        audio: bytes,
        *,
        filename: str = "audio.webm",
        content_type: str = "audio/webm",
        language_code: str = "unknown",
    ) -> dict[str, Any]:
        if not self.api_key:
            raise RuntimeError("ELEVENLABS_API_KEY not configured")
        files = {"file": (filename, audio, content_type)}
        data: dict[str, str] = {
            "model_id": self.stt_model or "scribe_v1",
            "tag_audio_events": "false",
        }
        iso = _iso_lang(language_code)
        if iso:
            data["language_code"] = iso
        r = await self.http.post(
            f"{ELEVEN_BASE}/v1/speech-to-text",
            headers=self._headers(),
            files=files,
            data=data,
            timeout=90.0,
        )
        if r.status_code >= 400:
            raise RuntimeError(f"ElevenLabs STT {r.status_code}: {r.text[:400]}")
        payload = r.json()
        detected = (payload.get("language_code") or iso or "en").split("-", 1)[0]
        if detected in ("en", "eng"):
            lang = "en-IN"
        else:
            lang = f"{detected}-IN" if len(detected) == 2 else "en-IN"
        return {
            "transcript": (payload.get("text") or "").strip(),
            "language_code": lang,
            "request_id": payload.get("request_id") or payload.get("transcription_id"),
        }
