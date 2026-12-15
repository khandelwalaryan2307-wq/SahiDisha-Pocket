"""
Spoken summary using Sarvam AI text-to-speech (Bulbul).

Docs: https://docs.sarvam.ai/api-reference-docs/api-guides-tutorials/text-to-speech/rest-api
POST https://api.sarvam.ai/text-to-speech  ->  {"audios": ["<base64 wav>", ...]}
"""
import base64
import os

import httpx

from ..config import SARVAM_API_KEY
from .sarvam import SarvamError

TTS_URL = os.getenv("SARVAM_TTS_URL", "https://api.sarvam.ai/text-to-speech")
TTS_MODEL = os.getenv("SARVAM_TTS_MODEL", "bulbul:v3")
TTS_SPEAKER = os.getenv("SARVAM_TTS_SPEAKER", "shubh")


def synthesize(text: str, lang: str, out_path: str, timeout: float = 60.0) -> str:
    """Write a WAV file. lang: 'en' or 'hi'."""
    if not SARVAM_API_KEY:
        raise SarvamError("SARVAM_API_KEY is not set in backend/.env")
    headers = {"api-subscription-key": SARVAM_API_KEY, "Content-Type": "application/json"}
    body = {
        "text": text[:2400],
        "target_language_code": "hi-IN" if lang == "hi" else "en-IN",
        "model": TTS_MODEL,
        "speaker": TTS_SPEAKER,
    }
    attempts = [body, {k: v for k, v in body.items() if k != "speaker"},
                {**{k: v for k, v in body.items() if k not in ("speaker", "model")}}]
    last = None
    for b in attempts:   # fall back to the model's default voice / default model if needed
        try:
            r = httpx.post(TTS_URL, headers=headers, json=b, timeout=timeout)
        except Exception as e:
            raise SarvamError(f"Could not reach Sarvam: {e}") from e
        if r.status_code in (401, 403):
            raise SarvamError("Sarvam rejected the API key (check SARVAM_API_KEY).")
        if r.status_code in (400, 422):
            last = r.text[:200]
            continue
        if r.status_code >= 400:
            raise SarvamError(f"Sarvam TTS error {r.status_code}: {r.text[:200]}")
        audios = r.json().get("audios") or []
        if not audios:
            raise SarvamError("Sarvam returned no audio.")
        data = b"".join(base64.b64decode(a) for a in audios[:1])   # one chunk: the text is short
        with open(out_path, "wb") as fh:
            fh.write(data)
        return out_path
    raise SarvamError(f"Sarvam TTS rejected the request: {last}")
