"""Small LLM client for Gemini, Groq (OpenAI-compatible) and Ollama, with a JSON helper."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

import time

import requests

try:
    # Use the operating system's certificate store (Windows/macOS). Antivirus or company HTTPS
    # inspection adds its own root certificate there; without this, requests rejects it as
    # "self-signed certificate in certificate chain". Verification stays ON.
    import truststore

    truststore.inject_into_ssl()
except ImportError:  # pragma: no cover
    pass

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

DEFAULT_MODELS = {
    "gemini": "gemini-2.0-flash",
    "groq": "llama-3.3-70b-versatile",
    "ollama": "qwen2.5:7b",
}


RETRIES = 2  # network errors and rate limits are retried with a short pause


class LLMError(RuntimeError):
    """Raised when the provider fails or returns unusable output."""


@dataclass
class LLMClient:
    provider: str = "none"
    api_key: str = ""
    model: str = ""
    base_url: str = ""
    timeout: int = 60
    calls: int = 0  # number of real API calls, used in the evaluation

    @classmethod
    def from_env(cls) -> "LLMClient":
        """Build a client from LLM_PROVIDER / LLM_API_KEY / LLM_MODEL / OLLAMA_URL."""
        provider = os.getenv("LLM_PROVIDER", "none").strip().lower()
        key = os.getenv("LLM_API_KEY", "").strip().strip('"').strip("'")
        if provider in ("gemini", "groq") and not valid_key(key):
            provider = "none"  # missing key or a placeholder such as "your_key_here"
        return cls(
            provider=provider,
            api_key=key,
            model=os.getenv("LLM_MODEL", DEFAULT_MODELS.get(provider, "")),
            base_url=os.getenv("OLLAMA_URL", "http://localhost:11434"),
        )

    @property
    def available(self) -> bool:
        return self.provider in ("gemini", "groq", "ollama")

    def complete(self, prompt: str, system: str = "") -> str:
        """Return the raw text answer for one prompt."""
        if not self.available:
            raise LLMError("No LLM provider configured")
        self.calls += 1
        last: Exception | None = None
        for attempt in range(RETRIES + 1):
            try:
                if self.provider == "gemini":
                    return self._gemini(prompt, system)
                if self.provider == "groq":
                    return self._groq(prompt, system)
                return self._ollama(prompt, system)
            except LLMError as exc:  # HTTP error from the provider
                last = exc
                if "HTTP 429" not in str(exc) and "HTTP 5" not in str(exc):
                    break  # wrong model, bad key...: retrying will not help
            except (requests.RequestException, KeyError, IndexError, ValueError) as exc:
                last = LLMError(f"{type(exc).__name__}: {exc}")
            if attempt < RETRIES:
                time.sleep(2 * (attempt + 1))
        raise last

    def complete_json(self, prompt: str, system: str = ""):
        """Call the model and parse the first JSON object/array in its answer."""
        self._json_mode = True
        try:
            return extract_json(self.complete(prompt, system))
        finally:
            self._json_mode = False

    # --- providers -------------------------------------------------------
    def _gemini(self, prompt: str, system: str) -> str:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0},
        }
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        r = requests.post(url, params={"key": self.api_key}, json=body, timeout=self.timeout)
        _raise_for_status(r)
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]

    def _groq(self, prompt: str, system: str) -> str:
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        body = {"model": self.model, "messages": msgs, "temperature": 0}
        if getattr(self, "_json_mode", False):
            body["response_format"] = {"type": "json_object"}
        r = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json=body,
            timeout=self.timeout,
        )
        _raise_for_status(r)
        return r.json()["choices"][0]["message"]["content"] or ""

    def _ollama(self, prompt: str, system: str) -> str:
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        r = requests.post(
            f"{self.base_url}/api/chat",
            json={"model": self.model, "messages": msgs, "stream": False, "options": {"temperature": 0}},
            timeout=self.timeout,
        )
        r.raise_for_status()
        return r.json()["message"]["content"]


def _raise_for_status(r) -> None:
    """Like raise_for_status, but keeps the provider's error message (model not found, rate limit...)."""
    if r.status_code >= 400:
        raise LLMError(f"HTTP {r.status_code}: {r.text[:300]}")


def valid_key(key: str) -> bool:
    """A real API key is ASCII without spaces (placeholders in Russian or with spaces are rejected)."""
    return bool(key) and key.isascii() and " " not in key and len(key) >= 20


def extract_json(text: str):
    """Parse JSON from a model answer, tolerating ```json fences and extra prose."""
    text = re.sub(r"```(?:json)?", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    for open_c, close_c in (("{", "}"), ("[", "]")):
        start, end = text.find(open_c), text.rfind(close_c)
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                continue
    raise LLMError(f"Model did not return JSON: {text[:200]}")
