"""LLM provider abstraction.

Every provider exposes `complete_json(system, prompt) -> dict`, so the rest of
Amber never cares which company's model answers. Each adapter talks to the
provider's public HTTPS API with httpx.

Security:
* API keys are read ONLY from server-side environment variables (backend/.env).
* Keys are never logged, stored in the database or sent to the browser.

Reliability: if no key is configured, or a call fails, callers fall back to the
deterministic demo logic - and record that they did.
"""
import json
import time
import logging
import re
from abc import ABC, abstractmethod

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings

log = logging.getLogger("amber.ai")
TIMEOUT = httpx.Timeout(45.0, connect=10.0)
RETRIES, RETRY_WAIT = 2, 2.0  # retry "busy" answers twice, waiting 2 s then 4 s


class ProviderError(RuntimeError):
    """The model call failed - message is safe to show (never contains the key)."""


class LLMProvider(ABC):
    name: str = "base"
    is_deterministic: bool = False

    def __init__(self, model: str = "") -> None:
        self.model = model

    @property
    def label(self) -> str:
        return f"{self.name}:{self.model}" if self.model else self.name

    @abstractmethod
    def _complete(self, system: str, prompt: str) -> str:
        """Return the model's raw text answer."""

    def complete_json(self, system: str, prompt: str) -> dict:
        text = self._complete(system + "\nRespond with a single JSON object only. No markdown.", prompt)
        return parse_json(text)

    def _post(self, url: str, headers: dict, body: dict) -> dict:
        # 429 = "slow down", 503 = "busy right now": both are usually temporary,
        # so wait a moment and try again before giving up (then Amber uses its rules).
        for attempt in range(1, RETRIES + 2):
            try:
                r = httpx.post(url, headers=headers, json=body, timeout=TIMEOUT)
            except httpx.HTTPError as e:
                raise ProviderError(f"{self.name}: network error ({type(e).__name__})") from e
            if r.status_code not in (429, 503) or attempt > RETRIES:
                break
            log.info("%s busy (HTTP %s) - retrying in %ss", self.name, r.status_code, RETRY_WAIT * attempt)
            time.sleep(RETRY_WAIT * attempt)
        if r.status_code >= 400:
            # Show the provider's message, never our request headers
            try:
                msg = r.json().get("error", {})
                msg = msg.get("message") if isinstance(msg, dict) else str(msg)
            except ValueError:
                msg = r.text[:200]
            raise ProviderError(f"{self.name} returned HTTP {r.status_code}: {msg}")
        return r.json()


def parse_json(text: str) -> dict:
    """Models sometimes wrap JSON in ```fences``` or add a sentence - be forgiving, then strict."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", cleaned, re.S)
        if not m:
            raise ProviderError("The model did not return JSON") from None
        try:
            data = json.loads(m.group(0))
        except json.JSONDecodeError as e:
            raise ProviderError("The model returned malformed JSON") from e
    if not isinstance(data, dict):
        raise ProviderError("The model returned JSON that is not an object")
    return data


class DemoProvider(LLMProvider):
    """No model call. Signals callers to use their rule-based logic."""

    name = "demo"
    is_deterministic = True

    def _complete(self, system: str, prompt: str) -> str:
        raise ProviderError("Demo mode does not call a language model")


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self, model: str, key: str) -> None:
        super().__init__(model)
        self._key = key

    def _complete(self, system: str, prompt: str) -> str:
        data = self._post("https://api.anthropic.com/v1/messages",
                          {"x-api-key": self._key, "anthropic-version": "2023-06-01"},
                          {"model": self.model, "max_tokens": 2000, "system": system,
                           "messages": [{"role": "user", "content": prompt}]})
        return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")


class OpenAIProvider(LLMProvider):
    name = "openai"

    def __init__(self, model: str, key: str) -> None:
        super().__init__(model)
        self._key = key

    def _complete(self, system: str, prompt: str) -> str:
        data = self._post("https://api.openai.com/v1/chat/completions",
                          {"Authorization": f"Bearer {self._key}"},
                          {"model": self.model, "response_format": {"type": "json_object"},
                           "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
        return data["choices"][0]["message"]["content"]


class GeminiProvider(LLMProvider):
    name = "gemini"

    def __init__(self, model: str, key: str) -> None:
        super().__init__(model)
        self._key = key

    def _complete(self, system: str, prompt: str) -> str:
        data = self._post(f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
                          {"x-goog-api-key": self._key},
                          {"systemInstruction": {"parts": [{"text": system}]},
                           "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                           "generationConfig": {"responseMimeType": "application/json"}})
        try:
            return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
        except (KeyError, IndexError) as e:
            raise ProviderError("gemini returned no answer (the request may have been blocked)") from e


ADAPTERS = {"anthropic": AnthropicProvider, "openai": OpenAIProvider, "gemini": GeminiProvider}


def key_status() -> dict[str, bool]:
    """Which providers have a key configured - booleans only, never the key."""
    s = get_settings()
    return {"gemini": bool(s.gemini_api_key), "openai": bool(s.openai_api_key), "anthropic": bool(s.anthropic_api_key)}


def get_provider(db: Session | None = None) -> tuple[LLMProvider, str | None]:
    """Returns (provider, note). `note` explains why demo logic is used, if it is."""
    from app.services.settings import get_section  # avoid import cycle

    env = get_settings()
    if db is not None:
        ai = get_section(db, "ai")
        name, model = ai["provider"], ai["model"]
    else:
        name, model = env.llm_provider, env.llm_model
    if name in (None, "", "demo"):
        return DemoProvider("rules"), None
    key = {"gemini": env.gemini_api_key, "openai": env.openai_api_key, "anthropic": env.anthropic_api_key}.get(name, "")
    if not key:
        return DemoProvider("rules"), f"{name} is selected but no API key is set in backend/.env - using demo logic."
    return ADAPTERS[name](model, key), None
