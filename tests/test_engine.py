import pytest

from ops_copilot.engine import decide, investigate
from ops_copilot.models import Mode, ToolName
from ops_copilot.provider import ProviderUnavailable
from ops_copilot.scenarios import SCENARIOS

EXPECTED = {
    "db-pool": {"db_pool"},
    "bad-deploy": {"bad_deploy"},
    "upstream": {"upstream"},
    "capacity": {"capacity"},
    "auth-expiry": {"auth"},
    "queue-backlog": {"queue"},
    "multiple-signals": {"bad_deploy", "db_pool"},
    "unknown": set(),
}


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda x: x.id)
def test_scenario(scenario):
    report = investigate(scenario.id)
    assert {h.id for h in report.hypotheses} == EXPECTED[scenario.id]
    assert len(report.evidence) == 5
    refs = {e.id for e in report.evidence}
    assert all(set(h.evidence_ids) <= refs for h in report.hypotheses)
    assert set(report.proposal.evidence_ids) <= refs
    assert report.provider_attempts == 0
    assert report.actual_mode == Mode.LOCAL
    assert decide(report, None, True).simulation_only
    assert decide(report, None, True).outcome == (
        "Dry-run approved" if len(report.hypotheses) == 1 else "Escalation recorded"
    )


def test_ai_tools_genuine_order_and_full_verification():
    result = investigate("db-pool", Mode.AI, True, planner=lambda _: (ToolName.DEPENDENCIES,))
    assert result.actual_mode == Mode.AI
    assert result.provider_attempts == 1
    assert result.evidence[0].tool == ToolName.DEPENDENCIES
    assert len(result.evidence) == 5
    assert result.hypotheses[0].id == "db_pool"


def test_no_consent_and_fallback():
    def blocked(_):
        raise ProviderUnavailable("Quota", attempted=False)

    with pytest.raises(ValueError):
        investigate("db-pool", Mode.AI, False, planner=blocked)
    report = investigate("db-pool", Mode.AI, True, planner=blocked)
    assert report.actual_mode == Mode.LOCAL and report.provider_attempts == 0
    assert report.fallback_reason == "Quota" and report.hypotheses[0].id == "db_pool"


def test_bad_tool_plan_and_duplicate_review():
    result = investigate("upstream", Mode.AI, True, planner=lambda _: ("shell",))
    assert result.actual_mode == Mode.LOCAL and len(result.evidence) == 5
    decision = decide(result, None, False)
    assert decision.outcome == "Rejected"
    with pytest.raises(ValueError):
        decide(result, decision, True)
    with pytest.raises(ValueError):
        investigate("not-real")
