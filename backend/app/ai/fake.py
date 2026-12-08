"""FakeLLM - a scripted stand-in for a real AI model.

Why it exists: tests of the AI path must be free, offline and give the same
result every run. A real model gives none of those. So a test writes a
*script* - the exact replies the "model" will give, in order - and checks
what Amber does with them.

Script items:
* dict          -> returned as JSON text (and parsed by the real `parse_json`)
* str           -> returned as raw text (for tools: the model's final answer)
* ToolCall      -> the model asks to call a tool (used by the Phase 2 agent loop)
* a function    -> (tool turns only) called with the conversation so far; it returns a
                   ToolCall or str. This is a "model" that decides from the REAL tool
                   results it was shown - so a test proves the answer came from the data.
* an exception  -> raised, to simulate a failing provider (e.g. ProviderError)

Every call is recorded in `.calls`, so a test can also check what Amber *asked*.
If the script runs out, `FakeScriptExhausted` is raised. It is deliberately NOT a
ProviderError: Amber catches ProviderError and falls back to its rules, which
would hide a broken test script behind a passing test.
"""
import json
from dataclasses import dataclass
from typing import Any

from app.ai.providers import LLMProvider, ToolCall  # ToolCall is shared with the real adapters

__all__ = ["Call", "FakeLLM", "FakeScriptExhausted", "ToolCall"]


@dataclass(frozen=True)
class Call:
    """One request Amber made to the model."""
    kind: str  # "json" or "tools"
    system: str
    prompt: str
    tools: tuple[str, ...] = ()


class FakeScriptExhausted(AssertionError):
    """The code under test asked the model more often than the test expected."""


class FakeLLM(LLMProvider):
    name = "fake"
    is_deterministic = False  # behaves like a real model, so Amber takes its AI path

    def __init__(self, script: list[Any] | tuple = (), model: str = "test") -> None:
        super().__init__(model)
        self.script = list(script)
        self.calls: list[Call] = []

    def _next(self, call: Call) -> Any:
        self.calls.append(call)
        if not self.script:
            raise FakeScriptExhausted(
                f"FakeLLM received {len(self.calls)} calls but the script had {len(self.calls) - 1}. "
                f"Unscripted prompt starts: {call.prompt[:120]!r}")
        item = self.script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    def _complete(self, system: str, prompt: str) -> str:
        item = self._next(Call("json", system, prompt))
        if isinstance(item, dict):
            return json.dumps(item)
        if isinstance(item, str):
            return item
        raise TypeError(f"FakeLLM: complete_json got a {type(item).__name__} from the script; "
                        "use a dict or str here")

    def complete_with_tools(self, system: str, messages: list[dict], tools: list[dict]) -> "ToolCall | str":
        """Tool-calling turn: returns a ToolCall, or a str when the model is done."""
        prompt = str(messages[-1].get("content", "")) if messages else ""
        item = self._next(Call("tools", system, prompt, tuple(t.get("name", "") for t in tools)))
        if callable(item) and not isinstance(item, ToolCall):
            item = item(messages)
        if not isinstance(item, (ToolCall, str)):
            raise TypeError(f"FakeLLM: complete_with_tools got a {type(item).__name__}; use ToolCall or str")
        return item
