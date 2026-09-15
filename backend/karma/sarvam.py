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
    "unknown": "en-IN",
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
    "en-IN": "Hi, I'm Karmaa. Tell me — what's been bothering you?",
    "hi-IN": "Hi, main Karmaa. Batao, tumhe kya pareshan kar raha hai?",
    "bn-IN": "হাই, আমি কর্মা। বলো, কী তোমাকে খারাপ করছে?",
    "ta-IN": "ஹாய், நான் கர்மா. சொல்லு, உன்னை என்ன தொந்தரவு பண்றது?",
    "te-IN": "హాయ్, నేను కర్మా. చెప్పు, నిన్ను ఏమి ఇబ్బంది పెడుతోంది?",
    "mr-IN": "हाय, मी कर्मा. सांग ना, तुला काय त्रास देतंय?",
    "gu-IN": "હાય, હું કર્મા. કહે, તને શું પરેશાન કરે છે?",
    "kn-IN": "ಹಾಯ್, ನಾನು ಕರ್ಮಾ. ಹೇಳು, ನಿನ್ನನ್ನು ಏನು ಕಾಡ್ತಾ ಇದೆ?",
    "ml-IN": "ഹായ്, ഞാൻ കർമ്മ. പറയ്, നിന്നെ എന്താണ് അലട്ടുന്നത്?",
    "pa-IN": "ਹਾਏ, ਮੈਂ ਕਰਮਾ। ਦੱਸ, ਤੈਨੂੰ ਕੀ ਪਰੇਸ਼ਾਨ ਕਰ ਰਿਹਾ ਏ?",
    "od-IN": "ହାଏ, ମୁଁ କର୍ମା। କୁହ, ତୁମକୁ କଣ ପରେଶାନ କରୁଛି?",
    "as-IN": "হাই, মই কর্মা। কোৱা, কিহে তোমাক পৰেশান কৰিছে?",
    "ur-IN": "ہائے، میں کرما ہوں۔ بتاؤ، تمہیں کیا پریشان کر رہا ہے؟",
    "ne-IN": "हाइ, म कर्मा। भन त, तिमीलाई केले सताइरहेको छ?",
    "mai-IN": "हाय, हम कर्मा। कहू, तोरा के परेशान क रहल अछि?",
    "doi-IN": "हाय, मैं कर्मा। दस्स, तुगी की परेशान करदा ऐ?",
    "kok-IN": "हाय, हांव कर्मा. सांग, तुका कितें त्रास दिता?",
    "ks-IN": "ہائے، بٕہ چھُس کرما۔ ون، کِہ چُھے پریشان کران؟",
    "sd-IN": "هاءِ، مان ڪرما آهيان. ٻڌاءِ، توکي ڇا پريشان ڪري رهيو آهي؟",
    "sa-IN": "नमः, अहं कर्मा। वद, किं त्वां बाधते?",
    "sat-IN": "Hi, iń Karmaa. Lại, cet em dohokeda?",
    "mni-IN": "ꯍꯥꯏ, ꯑꯩ Karmaa ꯅꯤ। ꯍꯥꯏꯔꯛꯎ, ꯀꯔꯤꯅꯥ ꯅꯪꯕꯨ ꯋꯥꯈꯜ ꯁꯥꯍꯟꯂꯤ?",
    "brx-IN": "हाय, आं कर्मा। बुं, माबा नोंखौ गोसो खालामदों?",
}


def tts_language_for(code: str | None) -> str:
    c = (code or "en-IN").strip() or "en-IN"
    if c in TTS_LANGUAGES:
        return c
    return TTS_FALLBACK.get(c, "en-IN")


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
        language_code: str = "en-IN",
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
    code = (language_code or "en-IN").strip() or "en-IN"
    if code == "unknown":
        return OPENINGS["en-IN"]
    return OPENINGS.get(code) or OPENINGS.get(tts_language_for(code), OPENINGS["en-IN"])


RETURN_FRAMES: dict[str, str] = {
    "en-IN": "Hi, I'm Karmaa. Last time it was {hook} — what's bothering you now?",
    "hi-IN": "Hi, main Karmaa. Last time {hook} tha. Ab batao, tumhe kya pareshan kar raha hai?",
    "bn-IN": "হাই, আমি কর্মা। গতবার {hook} ছিল। এখন বলো, কী তোমাকে খারাপ করছে?",
    "ta-IN": "ஹாய், நான் கர்மா. கடந்த முறை {hook}. இப்போ சொல்லு, உன்னை என்ன தொந்தரவு பண்றது?",
    "te-IN": "హాయ్, నేను కర్మా. గతసారి {hook}. ఇప్పుడు చెప్పు, నిన్ను ఏమి ఇబ్బంది పెడుతోంది?",
    "mr-IN": "हाय, मी कर्मा. गेल्या वेळी {hook}. आता सांग, तुला काय त्रास देतंय?",
    "gu-IN": "હાય, હું કર્મા. છેલ્લે {hook}. હવે કહે, તને શું પરેશાન કરે છે?",
    "kn-IN": "ಹಾಯ್, ನಾನು ಕರ್ಮಾ. ಕಳೆದ ಬಾರಿ {hook}. ಈಗ ಹೇಳು, ಏನು ಕಾಡ್ತಾ ಇದೆ?",
    "ml-IN": "ഹായ്, ഞാൻ കർമ്മ. കഴിഞ്ഞ തവണ {hook}. ഇപ്പോൾ പറയ്, എന്താണ് അലട്ടുന്നത്?",
    "pa-IN": "ਹਾਏ, ਮੈਂ ਕਰਮਾ। ਪਿਛਲੀ ਵਾਰ {hook}। ਹੁਣ ਦੱਸ, ਕੀ ਪਰੇਸ਼ਾਨ ਕਰ ਰਿਹਾ ਏ?",
    "od-IN": "ହାଏ, ମୁଁ କର୍ମା। ଗତଥର {hook}। ଏବେ କୁହ, କଣ ପରେଶାନ କରୁଛି?",
    "as-IN": "হাই, মই কর্মা। যোৱাবাৰ {hook}। এতিয়া কোৱা, কিহে পৰেশান কৰিছে?",
    "ur-IN": "ہائے، میں کرما ہوں۔ پچھلی بار {hook} تھا۔ اب بتاؤ، کیا پریشان کر رہا ہے؟",
    "ne-IN": "हाइ, म कर्मा। पछिल्लो पटक {hook}। अब भन, केले सताइरहेको छ?",
    "mai-IN": "हाय, हम कर्मा। पिछला बेर {hook}। आब कहू, के परेशान क रहल अछि?",
    "doi-IN": "हाय, मैं कर्मा। पिछली बार {hook}। हुन दस्स, की परेशान करदा ऐ?",
}


def return_opening_for(language_code: str | None, hook: str) -> str:
    code = (language_code or "en-IN").strip() or "en-IN"
    if code == "unknown":
        code = "en-IN"
    frame = RETURN_FRAMES.get(code) or RETURN_FRAMES.get("en-IN")
    return frame.format(hook=(hook or "").strip()[:70] or "what you shared")
