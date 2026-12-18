"""One bounded Groq tool-planning request; fail closed to deterministic mode."""

from collections import deque
import json
import math
import os
import threading
import time

import httpx

from ops_copilot.models import ToolName
from ops_copilot.scenarios import Scenario
from ops_copilot.tools import DESCRIPTIONS

MODEL = "openai/gpt-oss-20b"
# A strict outbound allowlist: custom input text and numeric telemetry never enter a prompt.
CUSTOM_SIGNALS = frozenset(
    {
        "CONFIG_MISSING",
        "DB_POOL_EXHAUSTED",
        "UPSTREAM_TIMEOUT",
        "CPU_OVERLOAD",
        "SERVICE_TOKEN_EXPIRED",
        "QUEUE_BACKLOG",
        "recent_deploy",
        "pool_saturated",
        "timeout",
        "cpu_high",
        "auth_rejected",
        "backlog",
        "critical",
        "elevated",
        "metrics_available",
        "logs_available",
        "deployment_available",
        "dependency_available",
    }
)
ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
PER_MINUTE = 2
PER_DAY = 30
MAX_RESPONSE_BYTES = 65536
MAX_COMPLETION_TOKENS = 1024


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
        self._blocked_until = 0.0

    def _prune(self, now):
        while self._requests and now - self._requests[0] >= 86400:
            self._requests.popleft()

    def status(self):
        with self._lock:
            now = self._clock()
            self._prune(now)
            return {
                "minute_remaining": max(0, PER_MINUTE - sum(now - t < 60 for t in self._requests)),
                "day_remaining": max(0, PER_DAY - len(self._requests)),
                "cooldown_seconds": max(0, math.ceil(self._blocked_until - now)),
            }

    def cooldown(self, seconds: float):
        with self._lock:
            self._blocked_until = max(self._blocked_until, self._clock() + seconds)

    def reserve(self):
        with self._lock:
            now = self._clock()
            self._prune(now)
            if now < self._blocked_until:
                raise ProviderUnavailable("AI provider cooldown active; local investigation used.")
            if len(self._requests) >= PER_DAY or sum(now - t < 60 for t in self._requests) >= PER_MINUTE:
                raise ProviderUnavailable("Shared AI budget reached; local investigation remains available.")
            self._requests.append(now)


def retry_delay(value: str | None) -> float:
    """Use a conservative cooldown; reject malformed or non-finite values."""
    try:
        number = float(value or "")
    except ValueError:
        return 60.0
    return min(86400.0, max(60.0, number)) if math.isfinite(number) else 60.0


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
    return _request_plan(
        f"Synthetic incident: {case.service}. Symptom: {case.symptom} Choose diagnostic tools."
    )


def choose_custom_tools(signals: frozenset[str]) -> tuple[ToolName, ...]:
    if not signals <= CUSTOM_SIGNALS:
        raise ProviderUnavailable("Unrecognized diagnostic signal; local investigation used.")
    summary = ", ".join(sorted(signals)) or "none"
    return _request_plan(
        f"Custom incident; fixed diagnostic signal categories: {summary}. Choose diagnostic tools."
    )


def _request_plan(prompt: str) -> tuple[ToolName, ...]:
    if not configured():
        raise ProviderUnavailable("AI provider is not enabled on this deployment.")
    BUDGET.reserve()
    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "system",
                "content": "You are a read-only incident triage planner. Inputs are synthetic scenarios or fixed diagnostic signal categories from user-provided evidence. Select one to five relevant tools using function calls with empty JSON arguments. Do not propose production commands or answer in prose.",
            },
            {
                "role": "user",
                "content": prompt,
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
        "max_completion_tokens": MAX_COMPLETION_TOKENS,
        "reasoning_effort": "low",
        "temperature": 0.1,
    }
    try:
        with httpx.Client(timeout=httpx.Timeout(12.0, connect=5.0), follow_redirects=False) as client:
            with client.stream(
                "POST",
                ENDPOINT,
                json=payload,
                headers={"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"},
            ) as resp:
                if resp.status_code == 429:
                    BUDGET.cooldown(retry_delay(resp.headers.get("Retry-After")))
                    raise ProviderUnavailable(
                        "AI provider rate limit reached; local investigation used.", attempted=True
                    )
                if resp.status_code in (401, 403):
                    BUDGET.cooldown(300)
                    raise ProviderUnavailable(
                        "AI provider authorization unavailable; local investigation used.", attempted=True
                    )
                if resp.status_code != 200:
                    raise ProviderUnavailable(
                        "AI provider unavailable; local investigation used.", attempted=True
                    )
                content = bytearray()
                started = time.monotonic()
                for chunk in resp.iter_bytes():
                    if len(content) + len(chunk) > MAX_RESPONSE_BYTES or time.monotonic() - started > 15.0:
                        raise ProviderUnavailable(
                            "AI planner response exceeded the allowed budget.", attempted=True
                        )
                    content.extend(chunk)
                return parse_calls(json.loads(content))
    except (httpx.HTTPError, ValueError) as exc:
        raise ProviderUnavailable(
            "AI provider unavailable or returned an invalid response.", attempted=True
        ) from exc
