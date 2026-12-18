"""Fictional, immutable incident data. No customer, employer or production systems."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    service: str
    symptom: str
    errors: tuple[float, ...]
    latency: tuple[int, ...]
    cpu: tuple[int, ...]
    logs: tuple[str, ...]
    deployment: str
    deployment_recent: bool
    dependency: str
    dependency_status: str
    pool_utilization: int = 0
    queue_depth: int = 0


SCENARIOS = (
    Scenario(
        "db-pool",
        "Checkout database saturation",
        "checkout-api",
        "Checkout requests time out after a gradual rise in failures.",
        (0.3, 0.8, 2.1, 5.0, 12.4, 18.1),
        (180, 240, 440, 850, 1800, 3200),
        (38, 41, 49, 50, 52, 53),
        (
            "14:06 WARN database wait exceeded",
            "14:08 ERROR DB_POOL_EXHAUSTED",
            "14:10 ERROR request timed out",
        ),
        "v2.8.1 deployed 18 hours earlier; no recent change.",
        False,
        "orders-db",
        "pool_saturated",
        98,
    ),
    Scenario(
        "bad-deploy",
        "Release configuration regression",
        "catalog-api",
        "Immediately after a new release, catalog responses start failing.",
        (0.1, 0.2, 0.3, 24.0, 26.0, 28.0),
        (120, 125, 121, 420, 460, 480),
        (21, 21, 24, 30, 34, 35),
        (
            "14:05 INFO version v3.4.0 started",
            "14:06 ERROR CONFIG_MISSING",
            "14:09 ERROR request initialization failed",
        ),
        "v3.4.0 released at 14:05; previous version healthy in synthetic fixture.",
        True,
        "catalog-db",
        "healthy",
    ),
    Scenario(
        "upstream",
        "External dependency timeout",
        "payments-api",
        "Payment authorization latency rises while application CPU stays stable.",
        (0.3, 0.5, 2.8, 5.4, 8.0, 12.3),
        (220, 340, 900, 1700, 2700, 3400),
        (39, 40, 41, 40, 42, 42),
        (
            "14:04 WARN remote response slow",
            "14:07 ERROR UPSTREAM_TIMEOUT",
            "14:10 WARN retry budget exhausted",
        ),
        "No deployment in the last 24 hours.",
        False,
        "synthetic-payment-gateway",
        "timeout",
    ),
    Scenario(
        "capacity",
        "Traffic-driven resource overload",
        "search-api",
        "A simulated traffic surge saturates service capacity.",
        (0.2, 0.4, 1.2, 3.2, 8.7, 13.2),
        (140, 180, 400, 800, 1500, 2400),
        (29, 40, 62, 82, 93, 97),
        (
            "14:03 INFO request volume increased",
            "14:08 WARN CPU_OVERLOAD",
            "14:10 ERROR admission queue full",
        ),
        "No deployment in the last 24 hours.",
        False,
        "search-index",
        "healthy",
    ),
    Scenario(
        "auth-expiry",
        "Service authentication expiry",
        "identity-client",
        "Service-to-service authentication failures start appearing.",
        (0.2, 0.3, 1.0, 9.4, 14.5, 18.5),
        (170, 175, 190, 220, 240, 260),
        (20, 20, 21, 22, 23, 24),
        (
            "14:05 WARN connection renewal attempted",
            "14:06 ERROR SERVICE_TOKEN_EXPIRED",
            "14:10 ERROR synthetic authorization rejected",
        ),
        "No deployment in the last 24 hours.",
        False,
        "identity-service",
        "auth_rejected",
    ),
    Scenario(
        "queue-backlog",
        "Background worker backlog",
        "notification-worker",
        "Notifications are delayed and the processing queue grows.",
        (0.1, 0.2, 0.3, 0.9, 1.3, 2.0),
        (200, 350, 610, 850, 1600, 1850),
        (43, 44, 45, 46, 46, 47),
        ("14:03 INFO queue depth rising", "14:08 WARN QUEUE_BACKLOG", "14:10 WARN consumer delay"),
        "No deployment in the last 24 hours.",
        False,
        "message-broker",
        "backlog",
        queue_depth=4500,
    ),
    Scenario(
        "multiple-signals",
        "Release regression and database saturation",
        "orders-api",
        "A simulated release coincides with both configuration and database alerts.",
        (0.2, 0.3, 4.0, 8.0, 20.0, 30.0),
        (200, 225, 550, 900, 2600, 3200),
        (50, 53, 56, 60, 62, 63),
        ("14:05 ERROR CONFIG_MISSING", "14:08 ERROR DB_POOL_EXHAUSTED", "14:10 WARN request timeout"),
        "v1.7.0 released at 14:04.",
        True,
        "orders-db",
        "pool_saturated",
        96,
    ),
    Scenario(
        "unknown",
        "Unexplained intermittent errors",
        "profile-api",
        "Some requests fail intermittently; telemetry lacks a clear diagnostic signal.",
        (0.2, 0.4, 2.0, 1.2, 3.1, 3.3),
        (110, 150, 300, 190, 430, 460),
        (30, 32, 33, 31, 35, 35),
        ("14:03 WARN request failed", "14:09 WARN request failed without a diagnostic code"),
        "No deployment in the last 24 hours.",
        False,
        "profile-db",
        "healthy",
    ),
)
BY_ID = {case.id: case for case in SCENARIOS}
