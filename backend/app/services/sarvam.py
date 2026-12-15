"""
Sarvam AI client (Indian LLM) used to write the recommendation brief for
road authorities in English and Hindi.

Docs: https://docs.sarvam.ai/api-reference/chat/chat-completions-v1
Auth: `api-subscription-key` header. Model: sarvam-105b.
"""
import re

import httpx

from ..config import SARVAM_API_KEY, SARVAM_MODEL, SARVAM_URL


class SarvamError(RuntimeError):
    pass


def enabled() -> bool:
    return bool(SARVAM_API_KEY)


def _clean(text: str) -> str:
    # Remove any reasoning block a model might include, and stray markdown fences.
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S | re.I)
    text = text.replace("```markdown", "").replace("```", "")
    return text.strip()


def chat(messages: list[dict], max_tokens: int = 900, temperature: float = 0.4, timeout: float = 90.0) -> str:
    if not SARVAM_API_KEY:
        raise SarvamError("SARVAM_API_KEY is not set in backend/.env")
    headers = {"api-subscription-key": SARVAM_API_KEY, "Content-Type": "application/json"}
    body = {
        "model": SARVAM_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "reasoning_effort": None,     # null = reasoning off (cheaper, faster, no truncation)
    }
    try:
        r = httpx.post(SARVAM_URL, headers=headers, json=body, timeout=timeout)
        if r.status_code in (400, 422):
            # Older/newer API versions may not accept a null reasoning_effort: retry without it.
            body.pop("reasoning_effort", None)
            body["max_tokens"] = max_tokens + 1500
            r = httpx.post(SARVAM_URL, headers=headers, json=body, timeout=timeout)
        if r.status_code == 401 or r.status_code == 403:
            raise SarvamError("Sarvam rejected the API key (check SARVAM_API_KEY).")
        r.raise_for_status()
        data = r.json()
        content = data["choices"][0]["message"].get("content") or ""
        content = _clean(content)
        if not content:
            raise SarvamError("Sarvam returned an empty answer.")
        return content
    except SarvamError:
        raise
    except httpx.HTTPStatusError as e:
        raise SarvamError(f"Sarvam API error {e.response.status_code}: {e.response.text[:200]}") from e
    except Exception as e:
        raise SarvamError(f"Could not reach Sarvam: {e}") from e
