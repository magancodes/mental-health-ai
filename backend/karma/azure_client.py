from __future__ import annotations

import asyncio
import json
import re
from typing import Any

import httpx

from karma.config import Settings

_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)


class AzureClient:
    """Chat client. Routes to OpenRouter when OPENROUTER_API_KEY is set, else Azure."""

    def __init__(self, settings: Settings, client: httpx.AsyncClient) -> None:
        self.settings = settings
        self.client = client

    @property
    def headers(self) -> dict[str, str]:
        if self.settings.uses_openrouter:
            return {
                "Authorization": f"Bearer {self.settings.openrouter_api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": self.settings.openrouter_site_url,
                "X-Title": self.settings.openrouter_app_title,
            }
        return {
            "api-key": self.settings.azure_openai_api_key,
            "Content-Type": "application/json",
        }

    def _chat_payload(
        self,
        messages: list[dict[str, Any]],
        *,
        temperature: float,
        max_tokens: int,
        stream: bool = False,
        response_format: dict[str, Any] | None = None,
        reasoning: bool | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.settings.chat_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if stream:
            payload["stream"] = True
        # JSON mode must apply on OpenRouter too — previously it was Azure-only
        # (elif), so Inkling returned free text / empty and every normalize
        # fell through to UNCERTAIN.
        if response_format:
            payload["response_format"] = response_format
        if self.settings.uses_openrouter:
            want_reason = True if reasoning is None else bool(reasoning)
            if want_reason:
                # Thinking tokens share the completion budget. Cap them so the
                # spoken reply / JSON object still has room (Inkling otherwise
                # burns max_tokens on reasoning and returns empty content).
                think = 256 if stream or max_tokens <= 400 else min(1024, max(256, max_tokens // 2))
                payload["max_tokens"] = max_tokens + think
                payload["reasoning"] = {"enabled": True, "max_tokens": think, "exclude": True}
            else:
                # effort=none is the OpenRouter-documented hard off switch.
                payload["reasoning"] = {"enabled": False, "effort": "none"}
        return payload

    async def _post_chat(self, payload: dict[str, Any]) -> httpx.Response:
        """POST a completion, retrying connections the server had already closed."""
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
        raise RuntimeError(f"Chat provider unreachable after 3 attempts: {last}")

    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.4,
        max_tokens: int = 1200,
        response_format: dict[str, Any] | None = None,
        reasoning: bool | None = None,
        _empty_retries: int = 0,
    ) -> str:
        payload = self._chat_payload(
            messages,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format=response_format,
            reasoning=reasoning,
        )
        resp = await self._post_chat(payload)
        if resp.status_code >= 400:
            raise RuntimeError(self._err(resp))
        data = resp.json()
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        text = _message_text(msg)
        if text:
            return text
        finish = choice.get("finish_reason")
        usage = data.get("usage") or {}
        # Inkling often spends the whole budget on reasoning and leaves content
        # empty. Cap retries so we never loop on finish_reason=length.
        if self.settings.uses_openrouter and _empty_retries < 2:
            next_reason = False
            next_tokens = max(max_tokens, 800) if reasoning is not False else max(max_tokens * 2, 800)
            if reasoning is not False or finish == "length":
                return await self.chat(
                    messages,
                    temperature=temperature,
                    max_tokens=next_tokens,
                    response_format=response_format,
                    reasoning=next_reason,
                    _empty_retries=_empty_retries + 1,
                )
        print(
            f"chat empty content keys={list(msg.keys())} finish={finish} "
            f"usage={usage}"
        )
        return ""

    async def chat_stream(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.45,
        max_tokens: int = 220,
    ):
        """Yield text deltas. Reasoning tokens are dropped so the patient never hears them."""
        payload = self._chat_payload(
            messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
        )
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
                delta = ((chunk.get("choices") or [{}])[0].get("delta") or {})
                content = delta.get("content")
                if content:
                    yield content

    async def chat_json(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.2,
        max_tokens: int = 2000,
        json_schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        # Structured JSON must not enable OpenRouter "reasoning" — Inkling/free
        # models spend the whole max_tokens budget thinking and return empty
        # content, which made every normalize land on UNCERTAIN.
        response_format = _json_response_format(json_schema)
        try:
            raw = await self.chat(
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format=response_format,
                reasoning=False,
            )
        except RuntimeError as exc:
            # Some providers reject json_schema; fall back to loose json_object.
            if json_schema is not None and "response_format" in str(exc).lower():
                raw = await self.chat(
                    messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    response_format={"type": "json_object"},
                    reasoning=False,
                )
            else:
                raw = await self.chat(
                    messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    reasoning=False,
                )
        if not (raw or "").strip():
            raise RuntimeError("Model returned empty JSON content")
        try:
            return _parse_json(raw)
        except RuntimeError:
            nudged = list(messages) + [
                {
                    "role": "user",
                    "content": "Return the JSON object only. No markdown, no commentary.",
                }
            ]
            raw = await self.chat(
                nudged,
                temperature=0.1,
                max_tokens=max(max_tokens, 400),
                response_format={"type": "json_object"},
                reasoning=False,
            )
            return _parse_json(raw)

    async def transcribe(self, audio_bytes: bytes, filename: str = "audio.webm") -> str:
        if self.settings.uses_openrouter:
            raise RuntimeError("Transcription stays on Sarvam / Azure Whisper, not OpenRouter")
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


def _json_response_format(json_schema: dict[str, Any] | None) -> dict[str, Any]:
    """
    Prefer OpenAI-style json_schema (enum-constrained) when provided; else json_object.
    """
    if not json_schema:
        return {"type": "json_object"}
    name = str(json_schema.get("name") or "response")
    schema = json_schema.get("schema") or json_schema
    return {
        "type": "json_schema",
        "json_schema": {
            "name": name,
            "strict": True,
            "schema": schema,
        },
    }


def _message_text(msg: dict[str, Any]) -> str:
    """Pull visible text from OpenRouter/Azure message shapes."""
    content = msg.get("content")
    if isinstance(content, str) and content.strip():
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, str) and part.strip():
                parts.append(part.strip())
            elif isinstance(part, dict):
                bit = part.get("text") or part.get("content") or ""
                if isinstance(bit, str) and bit.strip():
                    parts.append(bit.strip())
        if parts:
            return "\n".join(parts)
    for key in ("reasoning", "reasoning_content"):
        alt = msg.get(key)
        if isinstance(alt, str) and alt.strip():
            return alt.strip()
    details = msg.get("reasoning_details")
    if isinstance(details, list):
        chunks: list[str] = []
        for item in details:
            if not isinstance(item, dict):
                continue
            bit = item.get("text") or item.get("summary") or item.get("content") or ""
            if isinstance(bit, str) and bit.strip():
                chunks.append(bit.strip())
        if chunks:
            return "\n".join(chunks)
    return ""


def _parse_json(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:].strip()
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    # Inkling often appends trailing text after a valid object ("Extra data").
    decoder = json.JSONDecoder()
    for i, ch in enumerate(text):
        if ch != "{":
            continue
        try:
            data, _end = decoder.raw_decode(text[i:])
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            return data
    match = _JSON_BLOCK.search(text)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass
    raise RuntimeError("Model did not return JSON")
