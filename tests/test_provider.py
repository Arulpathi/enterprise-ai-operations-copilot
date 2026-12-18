import pytest

from ops_copilot.models import ToolName
from ops_copilot.provider import Budget, ProviderUnavailable, parse_calls


def call(name, arguments="{}"):
    return {
        "choices": [
            {
                "message": {
                    "tool_calls": [{"type": "function", "function": {"name": name, "arguments": arguments}}]
                }
            }
        ]
    }


def test_valid_call():
    assert parse_calls(call("inspect_logs")) == (ToolName.LOGS,)


@pytest.mark.parametrize(
    "payload",
    [
        call("shell"),
        call("inspect_logs", '{"command":"anything"}'),
        call("inspect_logs", "oops"),
        {},
        {"choices": []},
    ],
)
def test_invalid_calls(payload):
    with pytest.raises(ProviderUnavailable):
        parse_calls(payload)


def test_budget():
    now = [0.0]
    budget = Budget(clock=lambda: now[0])
    budget.reserve()
    budget.reserve()
    with pytest.raises(ProviderUnavailable):
        budget.reserve()
    for i in range(1, 15):
        now[0] = i * 61.0
        budget.reserve()
        budget.reserve()
    now[0] += 61
    with pytest.raises(ProviderUnavailable):
        budget.reserve()
    now[0] = 86401
    budget.reserve()


def test_adapter_http_and_rate_limit(monkeypatch):
    import httpx
    from ops_copilot import provider
    from ops_copilot.scenarios import SCENARIOS
    import json

    monkeypatch.setenv("OPS_AI_ENABLED", "true")
    monkeypatch.setenv("GROQ_API_KEY", "test-only-key")
    monkeypatch.setattr(provider, "BUDGET", Budget())
    real_client = httpx.Client
    requests = []

    def respond(request):
        requests.append(request)
        body = json.loads(request.content)
        assert str(request.url) == provider.ENDPOINT
        assert request.headers["Authorization"] == "Bearer test-only-key"
        assert len(body["tools"]) == 5 and body["tool_choice"] == "required"
        assert SCENARIOS[0].symptom in body["messages"][1]["content"]
        assert "test-only-key" not in request.content.decode()
        if len(requests) == 1:
            return httpx.Response(200, json=call("inspect_logs"))
        return httpx.Response(429)

    monkeypatch.setattr(
        provider.httpx,
        "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(respond), **kwargs),
    )
    assert provider.choose_tools(SCENARIOS[0]) == (ToolName.LOGS,)
    with pytest.raises(ProviderUnavailable) as exc:
        provider.choose_tools(SCENARIOS[0])
    assert exc.value.attempted
    with pytest.raises(ProviderUnavailable) as exc:
        provider.choose_tools(SCENARIOS[0])
    assert not exc.value.attempted and len(requests) == 2


def test_provider_cooldown_expires_without_consuming_budget():
    from ops_copilot.provider import retry_delay

    now = [10.0]
    budget = Budget(clock=lambda: now[0])
    budget.reserve()
    budget.cooldown(retry_delay("120"))
    assert budget.status() == {"minute_remaining": 1, "day_remaining": 29, "cooldown_seconds": 120}
    with pytest.raises(ProviderUnavailable) as exc:
        budget.reserve()
    assert not exc.value.attempted
    now[0] += 120
    budget.reserve()
    assert budget.status() == {"minute_remaining": 1, "day_remaining": 28, "cooldown_seconds": 0}


@pytest.mark.parametrize(
    "header,expected", [(None, 60), ("bad", 60), ("inf", 60), ("-1", 60), ("7200", 7200), ("1000000", 86400)]
)
def test_retry_after_bounds(header, expected):
    from ops_copilot.provider import retry_delay

    assert retry_delay(header) == expected


def test_concurrent_admission_never_exceeds_minute_budget():
    from concurrent.futures import ThreadPoolExecutor

    budget = Budget(clock=lambda: 1.0)

    def attempt(_):
        try:
            budget.reserve()
            return True
        except ProviderUnavailable:
            return False

    with ThreadPoolExecutor(max_workers=12) as executor:
        assert sum(executor.map(attempt, range(40))) == 2


@pytest.mark.parametrize(
    "status,body",
    [(401, b"SECRET-DIAGNOSTIC"), (503, b"SECRET-DIAGNOSTIC"), (200, b"x" * 65537), (200, b"bad-json")],
)
def test_provider_errors_safe_and_bounded(monkeypatch, status, body):
    import httpx
    from ops_copilot import provider
    from ops_copilot.scenarios import SCENARIOS

    monkeypatch.setenv("OPS_AI_ENABLED", "true")
    monkeypatch.setenv("GROQ_API_KEY", "test-only-key")
    monkeypatch.setattr(provider, "BUDGET", Budget())
    real_client = httpx.Client
    monkeypatch.setattr(
        provider.httpx,
        "Client",
        lambda **kwargs: real_client(
            transport=httpx.MockTransport(lambda _: httpx.Response(status, content=body)), **kwargs
        ),
    )
    with pytest.raises(ProviderUnavailable) as exc:
        provider.choose_tools(SCENARIOS[0])
    assert exc.value.attempted
    assert "SECRET-DIAGNOSTIC" not in str(exc.value) and "test-only-key" not in str(exc.value)
    if status == 401:
        assert provider.BUDGET.status()["cooldown_seconds"] > 0
