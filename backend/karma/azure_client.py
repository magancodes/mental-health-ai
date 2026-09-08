from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx

from karma.config import Settings


class AzureClient:
    def __init__(self, settings: Settings, client: httpx.AsyncClient) -> None:
        self.settings = settings
        self.client = client

    @property
    def headers(self) -> dict[str, str]:
        return {
            "api-key": self.settings.azure_openai_api_key,
            "Content-Type": "application/json",
        }

    async def _post_chat(self, payload: dict[str, Any]) -> httpx.Response:
        """POST a completion, retrying connections the server had already closed.

        Turns are minutes apart, so a pooled connection is usually stale by the
        time the next one goes out. The request never reaches Azure in that
        case, which is what makes replaying it safe.
        """
        last: Exception | None = None
        for attempt in range(3):
            try:
                return await self.client.post(
                    self.settings.chat_url,
                    headers=self.headers,
                    json=payload,
                    timeout=120.0,
                )
            except httpx.TransportError as exc:
                last = exc
                if attempt < 2:
                    await asyncio.sleep(0.4 * (attempt + 1))
        raise RuntimeError(f"Azure unreachable after 3 attempts: {last}")

    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.4,
        max_tokens: int = 1200,
        response_format: dict[str, Any] | None = None,
    ) -> str:
        payload: dict[str, Any] = {
            "model": self.settings.chat_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format:
            payload["response_format"] = response_format
        resp = await self._post_chat(payload)
        if resp.status_code >= 400:
            raise RuntimeError(self._err(resp))
        data = resp.json()
        return ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""

    async def chat_stream(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.45,
        max_tokens: int = 220,
    ):
        """Yield text deltas from a streaming chat completion."""
        payload: dict[str, Any] = {
            "model": self.settings.chat_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        async with self.client.stream(
            "POST",
            self.settings.chat_url,
            headers=self.headers,
            json=payload,
            timeout=120.0,
        ) as resp:
            if resp.status_code >= 400:
                body = await resp.aread()
                try:
                    data = json.loads(body)
                    err = (data.get("error") or {}).get("message") or body.decode()
                except Exception:
                    err = body.decode(errors="replace")
                raise RuntimeError(err)
            async for line in resp.aiter_lines():
                if not line or not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                except json.JSONDecodeError:
                    continue
                delta = ((chunk.get("choices") or [{}])[0].get("delta") or {}).get("content")
                if delta:
                    yield delta

    async def chat_json(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.2,
        max_tokens: int = 2000,
    ) -> dict[str, Any]:
        try:
            raw = await self.chat(
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
            )
        except RuntimeError:
            raw = await self.chat(messages, temperature=temperature, max_tokens=max_tokens)
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.strip("`")
            if raw.startswith("json"):
                raw = raw[4:].strip()
        return json.loads(raw)

    async def transcribe(self, audio_bytes: bytes, filename: str = "audio.webm") -> str:
        # multipart — do not set Content-Type manually
        files = {"file": (filename, audio_bytes, "application/octet-stream")}
        data = {"model": self.settings.azure_whisper_model}
        headers = {"api-key": self.settings.azure_openai_api_key}
        resp = await self.client.post(
            self.settings.transcribe_url,
            headers=headers,
            files=files,
            data=data,
            timeout=120.0,
        )
        if resp.status_code >= 400:
            # Try classic deployment path
            dep = (
                f"{self.settings.openai_base.replace('/openai/v1', '')}"
                f"/openai/deployments/{self.settings.azure_whisper_model}"
                f"/audio/transcriptions?api-version=2024-10-21"
            )
            resp2 = await self.client.post(
                dep,
                headers=headers,
                files=files,
                data={"model": self.settings.azure_whisper_model},
                timeout=120.0,
            )
            if resp2.status_code >= 400:
                raise RuntimeError(self._err(resp2 if resp2.status_code >= 400 else resp))
            return (resp2.json().get("text") or "").strip()
        return (resp.json().get("text") or "").strip()

    @staticmethod
    def _err(resp: httpx.Response) -> str:
        try:
            data = resp.json()
            err = data.get("error") or data
            if isinstance(err, dict):
                return str(err.get("message") or err)
            return str(err)
        except Exception:
            return f"HTTP {resp.status_code}: {resp.text[:400]}"
