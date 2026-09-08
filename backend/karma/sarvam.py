from __future__ import annotations

import base64
from dataclasses import dataclass
from typing import Any

import httpx

SARVAM_BASE = "https://api.sarvam.ai"

# Saaras STT — all documented Indic + English codes
STT_LANGUAGES: list[tuple[str, str]] = [
    ("unknown", "Auto-detect"),
    ("hi-IN", "Hindi (Gen-Z / Hinglish)"),
    ("bn-IN", "Bengali"),
    ("ta-IN", "Tamil"),
    ("te-IN", "Telugu"),
    ("mr-IN", "Marathi"),
    ("gu-IN", "Gujarati"),
    ("kn-IN", "Kannada"),
    ("ml-IN", "Malayalam"),
    ("pa-IN", "Punjabi"),
    ("od-IN", "Odia"),
    ("en-IN", "English (India)"),
    ("as-IN", "Assamese"),
    ("ur-IN", "Urdu"),
    ("ne-IN", "Nepali"),
    ("kok-IN", "Konkani"),
    ("ks-IN", "Kashmiri"),
    ("sd-IN", "Sindhi"),
    ("sa-IN", "Sanskrit"),
    ("sat-IN", "Santali"),
    ("mni-IN", "Manipuri"),
    ("brx-IN", "Bodo"),
    ("mai-IN", "Maithili"),
    ("doi-IN", "Dogri"),
]

# Bulbul v3 TTS — subset of STT languages
TTS_LANGUAGES = {
    "bn-IN",
    "en-IN",
    "gu-IN",
    "hi-IN",
    "kn-IN",
    "ml-IN",
    "mr-IN",
    "od-IN",
    "pa-IN",
    "ta-IN",
    "te-IN",
}

# Closest TTS voice when STT language has no Bulbul support
TTS_FALLBACK: dict[str, str] = {
    "unknown": "hi-IN",
    "as-IN": "bn-IN",
    "ur-IN": "hi-IN",
    "ne-IN": "hi-IN",
    "kok-IN": "mr-IN",
    "ks-IN": "hi-IN",
    "sd-IN": "hi-IN",
    "sa-IN": "hi-IN",
    "sat-IN": "hi-IN",
    "mni-IN": "en-IN",
    "brx-IN": "en-IN",
    "mai-IN": "hi-IN",
    "doi-IN": "hi-IN",
}

OPENINGS: dict[str, str] = {
    "hi-IN": "Hey, main Karmaa. Doctor se milne se pehle bas thodi si baat — diagnosis ya lecture kuch nahi. Jab ready ho, chill se bata do kya chal raha hai lately.",
    "bn-IN": "নমস্কার, আমি কর্ম। পরামর্শের আগে একটু কথা বলব — রোগ নির্ণয় নয়। প্রস্তুত হলে নিজের ভাষায় বলুন কী চলছে।",
    "ta-IN": "வணக்கம், நான் கர்மா. ஆலோசனைக்கு முன் சிறிய உரையாடல் — நோய் கண்டறிதல் அல்ல. தயாரானதும் உங்கள் மொழியில் என்ன நடக்கிறது என்று சொல்லுங்கள்.",
    "te-IN": "నమస్కారం, నేను కర్మ. సంప్రదింపుకు ముందు చిన్న మాట — రోగ నిర్ధారణ కాదు. సిద్ధమైనప్పుడు మీ భాషలో ఏమి జరుగుతోందో చెప్పండి.",
    "mr-IN": "नमस्कार, मी कर्म आहे. सल्लामसलतीपूर्वी छोटी गप्प — निदान नाही. तयार असाल तेव्हा तुमच्या भाषेत काय चाललंय ते सांगा.",
    "gu-IN": "નમસ્તે, હું કર્મ છું. સલાહ પહેલાં ટૂંકી વાત — નિદાન નહીં. તૈયાર હો ત્યારે તમારી ભાષામાં શું ચાલે છે તે કહો.",
    "kn-IN": "ನಮಸ್ಕಾರ, ನಾನು ಕರ್ಮ. ಸಲಹೆಗೂ ಮೊದಲು ಸಣ್ಣ ಮಾತು — ರೋಗನಿರ್ಣಯವಲ್ಲ. ಸಿದ್ಧರಾದಾಗ ನಿಮ್ಮ ಭಾಷೆಯಲ್ಲಿ ಏನಾಗುತ್ತಿದೆ ಎಂದು ಹೇಳಿ.",
    "ml-IN": "നമസ്കാരം, ഞാൻ കർമ്മ. കൂടിയാലോചനയ്ക്ക് മുൻപ് ചെറിയ സംഭാഷണം — രോഗനിർണയമല്ല. തയ്യാറായാൽ നിങ്ങളുടെ ഭാഷയിൽ എന്താണ് നടക്കുന്നതെന്ന് പറയൂ.",
    "pa-IN": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ, ਮੈਂ ਕਰਮ ਹਾਂ। ਸਲਾਹ ਤੋਂ ਪਹਿਲਾਂ ਛੋਟੀ ਗੱਲ — ਬਿਮਾਰੀ ਦਾ ਫੈਸਲਾ ਨਹੀਂ। ਤਿਆਰ ਹੋਵੋ ਤਾਂ ਆਪਣੀ ਭਾਸ਼ਾ ਵਿੱਚ ਦੱਸੋ ਕੀ ਚੱਲ ਰਿਹਾ ਹੈ।",
    "od-IN": "ନମସ୍କାର, ମୁଁ କର୍ମ। ପରାମର୍ଶ ପୂର୍ବରୁ ଛୋଟ କଥା — ରୋଗ ନିର୍ଣ୍ଣୟ ନୁହେଁ। ପ୍ରସ୍ତୁତ ହେଲେ ନିଜ ଭାଷାରେ କ’ଣ ଚାଲିଛି କୁହନ୍ତୁ।",
    "en-IN": "Hi, I'm Karma. Thanks for calling in before your consultation. I'm here to listen — not to diagnose. Whenever you're ready, tell me in your own words what's been going on.",
    "as-IN": "নমস্কাৰ, মই কর্ম। পৰামৰ্শৰ আগতে অলপ কথা — ৰোগ নিৰ্ণয় নহয়। সাজু হ’লে নিজৰ ভাষাত কি চলি আছে কওক।",
    "ur-IN": "السلام علیکم، میں کرما ہوں۔ مشورے سے پہلے مختصر بات — تشخیص نہیں۔ تیار ہوں تو اپنی زبان میں بتائیں کیا ہو رہا ہے۔",
    "ne-IN": "नमस्ते, म कर्म हुँ। परामर्श अघि छोटो कुरा — निदान होइन। तयार हुँदा आफ्नो भाषामा के भइरहेको छ भन्नुहोस्।",
    "mai-IN": "प्रणाम, हम कर्म छी। सलाह स पहिने छोट बात — निदान नहि। तैयार रहू त अपन भाषा मे कहू की चल रहल अछि।",
    "doi-IN": "नमस्ते, मैं कर्म आं। सलाह थमां पैह्लें छोटी गल्ल — निदान नेईं। त्यार होओ त अपणी भाषा च दस्सो की होआ करदा ऐ।",
}


def tts_language_for(code: str | None) -> str:
    c = (code or "hi-IN").strip() or "hi-IN"
    if c in TTS_LANGUAGES:
        return c
    return TTS_FALLBACK.get(c, "hi-IN")


def language_catalog() -> list[dict[str, Any]]:
    out = []
    for code, name in STT_LANGUAGES:
        out.append(
            {
                "code": code,
                "name": name,
                "stt": True,
                "tts": code in TTS_LANGUAGES,
                "tts_code": tts_language_for(code),
            }
        )
    return out


@dataclass
class SarvamClient:
    api_key: str
    http: httpx.AsyncClient
    stt_model: str = "saaras:v3"
    tts_model: str = "bulbul:v3"
    speaker: str = "priya"

    def _headers(self) -> dict[str, str]:
        return {"api-subscription-key": self.api_key}

    async def transcribe(
        self,
        audio: bytes,
        *,
        filename: str = "audio.webm",
        content_type: str = "audio/webm",
        language_code: str = "unknown",
        mode: str = "transcribe",
    ) -> dict[str, Any]:
        if not self.api_key:
            raise RuntimeError("SARVAM_API_KEY not configured")
        files = {"file": (filename, audio, content_type)}
        data: dict[str, str] = {
            "model": self.stt_model,
            "mode": mode,
        }
        if language_code and language_code != "unknown":
            data["language_code"] = language_code
        else:
            data["language_code"] = "unknown"

        r = await self.http.post(
            f"{SARVAM_BASE}/speech-to-text",
            headers=self._headers(),
            files=files,
            data=data,
            timeout=90.0,
        )
        if r.status_code >= 400:
            raise RuntimeError(f"Sarvam STT {r.status_code}: {r.text[:400]}")
        return r.json()

    async def synthesize(
        self,
        text: str,
        *,
        language_code: str = "hi-IN",
        speaker: str | None = None,
    ) -> bytes:
        if not self.api_key:
            raise RuntimeError("SARVAM_API_KEY not configured")
        line = (text or "").strip()
        if not line:
            raise ValueError("empty text")
        # bulbul:v3 max ~2500 chars; Karma turns are short — hard-cap safely
        if len(line) > 2400:
            line = line[:2400]

        body = {
            "text": line,
            "language_code": tts_language_for(language_code),
            "speaker": (speaker or self.speaker).lower(),
            "model": self.tts_model,
            "pace": 1.0,
            "speech_sample_rate": 24000,
            "output_audio_codec": "wav",
        }
        r = await self.http.post(
            f"{SARVAM_BASE}/text-to-speech",
            headers={**self._headers(), "Content-Type": "application/json"},
            json=body,
            timeout=90.0,
        )
        if r.status_code >= 400:
            raise RuntimeError(f"Sarvam TTS {r.status_code}: {r.text[:400]}")
        data = r.json()
        audios = data.get("audios") or []
        if not audios:
            raise RuntimeError("Sarvam TTS returned no audio")
        return base64.b64decode(audios[0])


def opening_for(language_code: str | None) -> str:
    code = (language_code or "hi-IN").strip() or "hi-IN"
    if code == "unknown":
        return OPENINGS["hi-IN"]
    return OPENINGS.get(code) or OPENINGS.get(tts_language_for(code), OPENINGS["en-IN"])
