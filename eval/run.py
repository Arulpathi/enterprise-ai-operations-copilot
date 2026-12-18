"""Reproduce authored synthetic acceptance cases, without any network calls."""

import json
from pathlib import Path
from time import perf_counter

from ops_copilot.engine import decide, investigate
from ops_copilot.models import Mode, ToolName

EXPECTED = {
    "db-pool": (["db_pool"], "Critical"),
    "bad-deploy": (["bad_deploy"], "Critical"),
    "upstream": (["upstream"], "Critical"),
    "capacity": (["capacity"], "Critical"),
    "auth-expiry": (["auth"], "Critical"),
    "queue-backlog": (["queue"], "High"),
    "multiple-signals": (["bad_deploy", "db_pool"], "Critical"),
    "unknown": ([], "High"),
}


def evaluate():
    cases = []
    start = perf_counter()
    for scenario, (hypotheses, severity) in EXPECTED.items():
        local = investigate(scenario)
        mocked = investigate(scenario, Mode.AI, True, planner=lambda _: (ToolName.DEPENDENCIES,))
        expected_status = (
            "Candidate identified"
            if len(hypotheses) == 1
            else ("Multiple candidates" if hypotheses else "Insufficient evidence")
        )
        for report in (local, mocked):
            assert sorted(h.id for h in report.hypotheses) == sorted(hypotheses)
            assert report.severity == severity
            assert report.status == expected_status
            assert len(report.evidence) == 5
            assert all(set(h.evidence_ids) <= {e.id for e in report.evidence} for h in report.hypotheses)
            assert decide(report, None, True).outcome == (
                "Dry-run approved" if len(hypotheses) == 1 else "Escalation recorded"
            )
        cases.append(
            {
                "scenario": scenario,
                "severity": severity,
                "hypotheses": hypotheses,
                "local_pass": True,
                "mocked_router_pass": True,
            }
        )
    for _ in range(100):
        for scenario in EXPECTED:
            assert len(investigate(scenario).evidence) == 5
    return {
        "scope": "Authored synthetic fixtures; not held-out real incident accuracy.",
        "cases": cases,
        "local_passed": len(cases),
        "mocked_router_passed": len(cases),
        "live_provider_requests": 0,
        "sequential_capacity_runs": 800,
        "elapsed_seconds_local_environment": round(perf_counter() - start, 4),
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(evaluate(), indent=2) + "\n"
    if args.output:
        args.output.write_text(result)
    print(result)
