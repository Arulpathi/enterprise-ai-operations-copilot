"""One bounded Groq tool-planning request; fail closed to deterministic mode."""

from collections import deque
import json
import os
import threading
import time

import httpx

from ops_copilot.models import ToolName
from ops_copilot.scenarios import Scenario
from ops_copilot.tools import DESCRIPTIONS

MODEL = "openai/gpt-oss-20b"
ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"


class ProviderUnavailable(RuntimeError):
    def __init__(self, message: str, attempted: bool = False):
        super().__init__(message)
        self.attempted = attempted


class Budget:
    """Conservative process-local admission control; provider free account is the hard quota."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._requests = deque()
        self._lock = threading.Lock()

    def reserve(self):
        with self._lock:
            now = self._clock()
            while self._requests and now - self._requests[0] >= 86400:
                self._requests.popleft()
            if len(self._requests) >= 30 or sum(now - t < 60 for t in self._requests) >= 2:
                raise ProviderUnavailable("Shared AI budget reached; local investigation remains available.")
            self._requests.append(now)


BUDGET = Budget()


def configured() -> bool:
    return os.getenv("OPS_AI_ENABLED", "").lower() == "true" and bool(os.getenv("GROQ_API_KEY", "").strip())


def parse_calls(data: dict) -> tuple[ToolName, ...]:
    try:
        calls = data["choices"][0]["message"]["tool_calls"]
        if not isinstance(calls, list) or not 1 <= len(calls) <= len(ToolName):
            raise ValueError
        names = []
        for call in calls:
            if call["type"] != "function":
                raise ValueError
            f = call["function"]
            name = ToolName(f["name"])
            if json.loads(f["arguments"]) != {} or name in names:
                raise ValueError
            names.append(name)
        return tuple(names)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
        raise ProviderUnavailable("AI did not return a valid allowlisted tool plan.", attempted=True) from exc


def choose_tools(case: Scenario) -> tuple[ToolName, ...]:
    if not configured():
        raise ProviderUnavailable("AI provider is not enabled on this deployment.")
    BUDGET.reserve()
    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "system",
                "content": "You are a read-only incident triage planner in a fictional training simulator. Select one to five relevant tools using function calls with empty JSON arguments. Do not propose production commands or answer in prose.",
            },
            {
                "role": "user",
                "content": f"Synthetic incident: {case.service}. Symptom: {case.symptom} Choose diagnostic tools.",
            },
        ],
        "tools": [
            {
                "type": "function",
                "function": {
                    "name": name.value,
                    "description": description,
                    "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
                },
            }
            for name, description in DESCRIPTIONS.items()
        ],
        "tool_choice": "required",
        "max_completion_tokens": 550,
        "temperature": 0.1,
    }
    try:
        with httpx.Client(timeout=httpx.Timeout(12.0, connect=5.0), follow_redirects=False) as client:
            resp = client.post(
                ENDPOINT, json=payload, headers={"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"}
            )
            if resp.status_code != 200:
                raise ProviderUnavailable(
                    "AI provider unavailable or rate limited; local checks used.", attempted=True
                )
            if len(resp.content) > 65536:
                raise ProviderUnavailable("AI planner response exceeded the allowed size.", attempted=True)
            return parse_calls(resp.json())
    except (httpx.HTTPError, ValueError) as exc:
        raise ProviderUnavailable(
            "AI provider unavailable or returned an invalid response.", attempted=True
        ) from exc
