"""Read-only tools for controlled fixtures; never access external infrastructure."""

from ops_copilot.models import Evidence, ToolName
from ops_copilot.scenarios import Scenario

RUNBOOKS = {
    "bad_deploy": (
        "Recent release configuration mismatch",
        "Review release configuration diff and simulate rollback to last known healthy version.",
        "Compare the synthetic error-rate and latency with the pre-release baseline.",
    ),
    "db_pool": (
        "Database connection pool saturation",
        "Review pool occupancy and slow queries; simulate traffic protection before any pool change.",
        "Check the synthetic connection utilization and timeout rate against the baseline.",
    ),
    "upstream": (
        "Upstream dependency timeout",
        "Review downstream status and simulate circuit-breaker activation or traffic protection.",
        "Check synthetic dependency latency and service error rate.",
    ),
    "capacity": (
        "CPU and admission saturation",
        "Review traffic and capacity; simulate bounded load shedding or approved capacity adjustment.",
        "Check synthetic CPU utilization, p95 latency and error rate.",
    ),
    "auth": (
        "Service credential expiration",
        "Simulate the approved credential-renewal workflow; never display or request credentials.",
        "Confirm synthetic authentication success and review access errors.",
    ),
    "queue": (
        "Queue consumer backlog",
        "Review consumer health; simulate bounded worker recovery after checking idempotency.",
        "Check synthetic queue depth and oldest item age.",
    ),
}
DESCRIPTIONS = {
    ToolName.METRICS: "Read synthetic latency, CPU and error rate time-series. Required for severity.",
    ToolName.LOGS: "Read synthetic diagnostic codes and recent application log lines.",
    ToolName.DEPLOYMENTS: "Check whether a service release preceded the incident.",
    ToolName.DEPENDENCIES: "Check synthetic upstream, authentication, database pool and queue health.",
    ToolName.RUNBOOK: "Retrieve the catalog of approved simulation-only investigation and recovery guidance.",
}


def inspect(case: Scenario, tool: ToolName) -> Evidence:
    if tool == ToolName.METRICS:
        e, latency, c = case.errors[-1], case.latency[-1], case.cpu[-1]
        return Evidence(
            id="E1",
            tool=tool,
            summary=f"Latest error rate {e:.1f}%, p95 {latency} ms, CPU {c}%.",
            details=(
                f"Baseline: error {case.errors[0]}%, p95 {case.latency[0]} ms, CPU {case.cpu[0]}%.",
                f"Latest: error {e}%, p95 {latency} ms, CPU {c}%.",
            ),
            signals=tuple(
                x
                for x, yes in (
                    ("cpu_high", c >= 85),
                    ("critical", e >= 10 or latency >= 2500),
                    ("elevated", e >= 2 or latency >= 1000),
                )
                if yes
            ),
        )
    if tool == ToolName.LOGS:
        known = (
            "DB_POOL_EXHAUSTED",
            "CONFIG_MISSING",
            "UPSTREAM_TIMEOUT",
            "CPU_OVERLOAD",
            "SERVICE_TOKEN_EXPIRED",
            "QUEUE_BACKLOG",
        )
        matches = tuple(code for code in known if any(code in line for line in case.logs))
        return Evidence(
            id="E2",
            tool=tool,
            summary="Diagnostic codes: " + (", ".join(matches) or "none recognized"),
            details=case.logs,
            signals=matches,
        )
    if tool == ToolName.DEPLOYMENTS:
        return Evidence(
            id="E3",
            tool=tool,
            summary=case.deployment,
            details=(case.deployment,),
            signals=("recent_deploy",) if case.deployment_recent else (),
        )
    if tool == ToolName.DEPENDENCIES:
        detail = f"{case.dependency}: {case.dependency_status}; pool utilization {case.pool_utilization}%; queue depth {case.queue_depth}."
        return Evidence(
            id="E4",
            tool=tool,
            summary=f"{case.dependency}: {case.dependency_status}",
            details=(detail,),
            signals=(case.dependency_status,),
        )
    if tool == ToolName.RUNBOOK:
        return Evidence(
            id="E5",
            tool=tool,
            summary="Simulation-only investigation and mitigation catalog.",
            details=tuple(f"{name}: {action}" for name, action, _ in RUNBOOKS.values()),
        )
    raise ValueError("Unknown tool")
