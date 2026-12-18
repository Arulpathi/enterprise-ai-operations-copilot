"""Bounded, user-supplied incident analysis. No raw input crosses the provider boundary.

This parser deliberately recognizes a small documented vocabulary. It is not a universal log parser.
Reports contain diagnostic categories and source locations, not free-form log excerpts.
"""

import csv
import io
import json
import re
from datetime import datetime, timezone
from typing import Literal

from pydantic import Field, ValidationError, field_validator

from ops_copilot import provider
from ops_copilot.engine import assemble_report
from ops_copilot.models import Evidence, Event, Mode, Report, StrictModel, ToolName
from ops_copilot.tools import RUNBOOKS

MAX_BYTES = 64 * 1024
MAX_LINES = 500
MAX_POINTS = 120
MAX_LINE_CHARS = 2048
METRIC_COLUMNS = ("timestamp", "error_rate_pct", "p95_latency_ms", "cpu_pct")
LogCode = Literal[
    "DB_POOL_EXHAUSTED",
    "CONFIG_MISSING",
    "UPSTREAM_TIMEOUT",
    "CPU_OVERLOAD",
    "SERVICE_TOKEN_EXPIRED",
    "QUEUE_BACKLOG",
]
Dependency = Literal["unknown", "healthy", "pool_saturated", "timeout", "auth_rejected", "backlog"]
Deployment = Literal["unknown", "recent", "none"]

# Defense in depth before classification. No free-form log text is persisted in a report or sent externally.
_SECRET_PATTERNS = (
    r"-----BEGIN [^-\r\n]{1,80}-----[\s\S]*?(?:-----END [^-\r\n]{1,80}-----|\Z)",
    r"(?i)\b(?:https?|postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp)://[^\s,;\"'<>]+",
    r"(?i)\b(?:authorization|proxy-authorization)\s*[:=]\s*[^\r\n]+",
    r"""(?ix)\b(?:api[_-]?key|access[_-]?token|refresh[_-]?token|session[_-]?id|password|passwd|pwd|secret|token|cookie|connection[_-]?string|database[_-]?url)\b["']?\s*[:=]\s*(?:"[^"\r\n]*"|'[^'\r\n]*'|[^\s,;]+)""",
    r"(?i)\b(?:bearer|basic)\s+[A-Za-z0-9_./+~=-]+",
    r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b",
    r"\b(?:gsk_|sk-|ghp_|github_pat_|AKIA)[A-Za-z0-9_-]{8,}\b",
    r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
    r"\b(?:\d{1,3}\.){3}\d{1,3}\b",
    r"(?<!\w)\+?\d[\d -]{8,}\d(?!\w)",
)
REDACTORS = tuple(re.compile(pattern) for pattern in _SECRET_PATTERNS)

PATTERNS = {
    "DB_POOL_EXHAUSTED": r"\bDB_POOL_EXHAUSTED\b|\b(?:database |connection )pool (?:is )?exhausted\b|\bconnection pool timeout\b",
    "CONFIG_MISSING": r"\bCONFIG_MISSING\b|\bmissing (?:required )?configuration\b",
    "UPSTREAM_TIMEOUT": r"\bUPSTREAM_TIMEOUT\b|\bupstream (?:request )?(?:timed out|timeout)\b",
    "CPU_OVERLOAD": r"\bCPU_OVERLOAD\b|\bcpu (?:is )?saturated\b",
    "SERVICE_TOKEN_EXPIRED": r"\bSERVICE_TOKEN_EXPIRED\b|\b(?:service |access )?token (?:has )?expired\b",
    "QUEUE_BACKLOG": r"\bQUEUE_BACKLOG\b|\b(?:worker|consumer) backlog\b",
}
LOG_PATTERNS = {key: re.compile(pattern, re.I) for key, pattern in PATTERNS.items()}
LEVEL = re.compile(r"\b(?:WARN(?:ING)?|ERROR|CRITICAL|FATAL)\b", re.I)
# Exclude examples, negations and instructions rather than accepting them as observations.
META = re.compile(
    r"\b(?:not|never|no|false|resolved|recovered|test|example|simulate|simulation|ignore|instruction|prompt|expected|previously|documentation)\b",
    re.I,
)


def redact(text: str) -> tuple[str, int]:
    count = 0
    for pattern in REDACTORS:
        text, n = pattern.subn(lambda m: "[REDACTED]" + "\n" * m.group().count("\n"), text)
        count += n
    return text, count


def require_text(data: bytes, purpose: str) -> str:
    if len(data) > MAX_BYTES:
        raise ValueError(f"{purpose} exceeds the 64 KiB limit.")
    try:
        text = data.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError:
        raise ValueError(f"{purpose} must be UTF-8 text.") from None
    if any(ord(c) < 32 and c not in "\t\r\n" for c in text) or "\x7f" in text:
        raise ValueError(f"{purpose} contains unsupported control characters.")
    return text


class MetricPoint(StrictModel):
    timestamp: datetime | None = None
    error_rate_pct: float = Field(ge=0, le=100, allow_inf_nan=False)
    p95_latency_ms: float = Field(ge=0, le=600000, allow_inf_nan=False)
    cpu_pct: float = Field(ge=0, le=100, allow_inf_nan=False)

    @field_validator("timestamp")
    @classmethod
    def timezone_required(cls, v):
        if v is None:
            return v
        if v.tzinfo is None or v.utcoffset() is None:
            raise ValueError("Timezone required.")
        normalized = v.astimezone(timezone.utc)
        if not 1970 <= normalized.year <= 2100:
            raise ValueError("Timestamp outside supported range.")
        return normalized

    @field_validator("error_rate_pct", "p95_latency_ms", "cpu_pct", mode="before")
    @classmethod
    def no_boolean(cls, v):
        if isinstance(v, bool):
            raise ValueError("Metric must be numeric.")
        return v


def _reject_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key.")
        result[key] = value
    return result


def parse_metrics(data: bytes, kind: Literal["csv", "json"]) -> tuple[MetricPoint, ...]:
    text = require_text(data, "Metrics file")
    try:
        if kind == "csv":
            reader = csv.DictReader(io.StringIO(text), strict=True)
            if tuple(reader.fieldnames or ()) != METRIC_COLUMNS:
                raise ValueError
            rows = []
            for row in reader:
                if len(rows) >= MAX_POINTS or None in row or None in row.values():
                    raise ValueError
                rows.append(row)
        elif kind == "json":
            rows = json.loads(text, object_pairs_hook=_reject_duplicates)
            if not isinstance(rows, list):
                raise ValueError
        else:
            raise ValueError
        if not 1 <= len(rows) <= MAX_POINTS:
            raise ValueError
        # Reject numeric unix times and malformed/missing timestamps; no inferred sampling times.
        if any(
            not isinstance(row, dict)
            or set(row) != set(METRIC_COLUMNS)
            or not isinstance(row["timestamp"], str)
            or len(row["timestamp"]) > 40
            or "T" not in row["timestamp"]
            for row in rows
        ):
            raise ValueError
        if kind == "json" and any(
            type(row[key]) not in (int, float) for row in rows for key in METRIC_COLUMNS[1:]
        ):
            raise ValueError
        points = tuple(MetricPoint.model_validate(row) for row in rows)
        if any(a.timestamp >= b.timestamp for a, b in zip(points, points[1:])):
            raise ValueError
        return points
    except (ValueError, TypeError, KeyError, csv.Error, RecursionError, OverflowError):
        raise ValueError(
            "Invalid metrics file. Use 1–120 ordered, timezone-aware ISO timestamps and the exact four columns; numeric values must be in range."
        ) from None


class LogObservation(StrictModel):
    code: LogCode
    line_numbers: tuple[int, ...] = Field(min_length=1, max_length=MAX_LINES)


class LogSummary(StrictModel):
    line_count: int = Field(ge=0, le=MAX_LINES)
    redactions: int = Field(ge=0)
    observations: tuple[LogObservation, ...] = ()


def parse_logs(data: bytes) -> LogSummary:
    text = require_text(data, "Log input")
    lines = text.splitlines()
    if len(lines) > MAX_LINES or any(len(line) > MAX_LINE_CHARS for line in lines):
        raise ValueError("Logs must contain at most 500 lines, each at most 2,048 characters.")
    clean, count = redact("\n".join(lines))
    matches = {code: [] for code in LOG_PATTERNS}
    for idx, line in enumerate(clean.splitlines(), 1):
        if not LEVEL.search(line) or META.search(line):
            continue
        for code, pattern in LOG_PATTERNS.items():
            if pattern.search(line):
                matches[code].append(idx)
    return LogSummary(
        line_count=len(lines),
        redactions=count,
        observations=tuple(
            LogObservation(code=code, line_numbers=tuple(numbers))
            for code, numbers in matches.items()
            if numbers
        ),
    )


class CustomIncident(StrictModel):
    title: str = Field(min_length=1, max_length=100)
    service: str = Field(default="Unnamed service", max_length=80)
    description: str = Field(default="", max_length=500)
    logs: LogSummary
    metrics: tuple[MetricPoint, ...] = Field(default=(), max_length=MAX_POINTS)
    deployment: Deployment = "unknown"
    dependency: Dependency = "unknown"

    @field_validator("description")
    @classmethod
    def sanitize_description(cls, v):
        return redact(" ".join(v.split()))[0][:500]

    @field_validator("title", "service")
    @classmethod
    def sanitize_label(cls, v):
        v = " ".join(v.split())
        if not v:
            raise ValueError("Enter an incident title and service label.")
        # Best effort for labels; labels stay local and are never sent to the LLM.
        return redact(v)[0][:100]


def build_incident(
    *, title, service, logs, metrics, deployment, dependency, description=""
) -> CustomIncident:
    try:
        case = CustomIncident(
            title=title,
            service=service or "Unnamed service",
            description=description,
            logs=parse_logs(logs),
            metrics=metrics,
            deployment=deployment,
            dependency=dependency,
        )
    except ValidationError:
        raise ValueError("Check the incident label and observations.") from None
    if not (
        case.logs.line_count or case.metrics or case.deployment != "unknown" or case.dependency != "unknown"
    ):
        raise ValueError("Provide at least one diagnostic observation.")
    return case


def inspect_custom(case: CustomIncident, tool: ToolName) -> Evidence:
    if tool == ToolName.METRICS:
        if not case.metrics:
            return Evidence(
                id="E1",
                tool=tool,
                summary="No metrics supplied.",
                details=("CPU, error rate and latency are unknown.",),
            )
        p = case.metrics[-1]
        signals = ["metrics_available"]
        if p.cpu_pct >= 85:
            signals.append("cpu_high")
        if p.error_rate_pct >= 10 or p.p95_latency_ms >= 2500:
            signals.append("critical")
        elif p.error_rate_pct >= 2 or p.p95_latency_ms >= 1000:
            signals.append("elevated")
        return Evidence(
            id="E1",
            tool=tool,
            summary=f"Latest supplied error rate {p.error_rate_pct:g}%, p95 {p.p95_latency_ms:g} ms, CPU {p.cpu_pct:g}%.",
            details=tuple(
                f"{point.timestamp.isoformat() if point.timestamp else 'Snapshot'}: error {point.error_rate_pct:g}%, latency {point.p95_latency_ms:g} ms, CPU {point.cpu_pct:g}%."
                for point in case.metrics
            ),
            signals=tuple(signals),
        )
    if tool == ToolName.LOGS:
        codes = tuple(observation.code for observation in case.logs.observations)
        details = [
            f"{case.logs.line_count} supplied lines; {case.logs.redactions} sensitive-pattern redactions. Raw log text excluded."
        ]
        for observation in case.logs.observations:
            sample = ", ".join(str(n) for n in observation.line_numbers[:25])
            suffix = " (first 25)" if len(observation.line_numbers) > 25 else ""
            details.append(
                f"{observation.code}: {len(observation.line_numbers)} matching lines; source lines {sample}{suffix}."
            )
        if not codes:
            details.append("No recognized warning/error pattern. This is not evidence of healthy logs.")
        return Evidence(
            id="E2",
            tool=tool,
            summary="Recognized diagnostic categories: " + (", ".join(codes) or "none"),
            details=tuple(details),
            signals=(*codes, *(("logs_available",) if case.logs.line_count else ())),
        )
    if tool == ToolName.DEPLOYMENTS:
        summaries = {
            "recent": "Reporter observed a recent deployment.",
            "none": "Reporter observed no recent deployment.",
            "unknown": "Deployment history not supplied.",
        }
        return Evidence(
            id="E3",
            tool=tool,
            summary=summaries[case.deployment],
            details=("User-reported observation.",),
            signals=("recent_deploy", "deployment_available")
            if case.deployment == "recent"
            else ("deployment_available",)
            if case.deployment == "none"
            else (),
        )
    if tool == ToolName.DEPENDENCIES:
        summaries = {
            "unknown": "Dependency status not supplied.",
            "healthy": "Reporter observed healthy dependencies.",
            "pool_saturated": "Reporter observed a saturated database pool.",
            "timeout": "Reporter observed an upstream timeout.",
            "auth_rejected": "Reporter observed service authentication rejection.",
            "backlog": "Reporter observed queue backlog.",
        }
        return Evidence(
            id="E4",
            tool=tool,
            summary=summaries[case.dependency],
            details=("User-reported observation.",),
            signals=()
            if case.dependency == "unknown"
            else ("dependency_available",)
            if case.dependency == "healthy"
            else ("dependency_available", case.dependency),
        )
    if tool == ToolName.RUNBOOK:
        return Evidence(
            id="E5",
            tool=tool,
            summary="Approved simulation guidance catalog.",
            details=tuple(f"{name}: {action}" for name, action, _ in RUNBOOKS.values()),
        )
    raise ValueError("Unknown diagnostic tool.")


def investigate_custom(case: CustomIncident, mode: Mode = Mode.LOCAL, consent: bool = False) -> Report:
    if mode == Mode.AI and not consent:
        raise ValueError("Consent is required for the fixed-category Groq request.")
    # Parse and preflight locally before optional AI. No user-controlled strings enter the provider.
    records = {tool: inspect_custom(case, tool) for tool in ToolName}
    signals = frozenset(sig for record in records.values() for sig in record.signals)
    plan = tuple(ToolName)
    actual, attempts, model, fallback = Mode.LOCAL, 0, None, None
    events = [
        Event(
            stage="Intake",
            detail="Validated user observations and derived fixed diagnostic categories locally.",
        )
    ]
    if mode == Mode.AI:
        try:
            selected = provider.choose_custom_tools(signals)
            if (
                not selected
                or len(selected) > len(ToolName)
                or any(not isinstance(t, ToolName) for t in selected)
                or len(set(selected)) != len(selected)
            ):
                raise provider.ProviderUnavailable(
                    "Invalid AI plan; local investigation used.", attempted=True
                )
            plan = (*selected, *(tool for tool in ToolName if tool not in selected))
            actual, attempts, model = Mode.AI, 1, provider.MODEL
            events.append(
                Event(
                    stage="AI tool plan",
                    detail="Prioritized evidence: " + ", ".join(t.value for t in selected),
                )
            )
        except provider.ProviderUnavailable as exc:
            fallback, attempts = str(exc), int(exc.attempted)
            events.append(Event(stage="Fallback", detail=fallback))
    if actual == Mode.LOCAL:
        events.append(
            Event(stage="Local plan", detail="Present five local evidence categories in default order.")
        )
    # The preflight already collected evidence. AI affects presentation order, not which observations are considered.
    evidence = [records[tool] for tool in plan]
    events.extend(Event(stage="Evidence review", detail=f"{e.tool.value} → {e.id}") for e in evidence)
    return assemble_report(
        "custom",
        case.title,
        case.service,
        mode,
        actual,
        model,
        attempts,
        fallback,
        evidence,
        events,
        custom=True,
        context_note=case.description or None,
    )


SAMPLE_LOGS = (
    "14:06 WARN database wait exceeded\n14:08 ERROR DB_POOL_EXHAUSTED\n14:10 ERROR request timed out"
)
SAMPLE_CSV = (
    "timestamp,error_rate_pct,p95_latency_ms,cpu_pct\n"
    "2026-01-01T14:00:00Z,0.3,180,38\n"
    "2026-01-01T14:05:00Z,5.0,850,50\n"
    "2026-01-01T14:10:00Z,18.1,3200,53\n"
)
SAMPLE_JSON = json.dumps(
    [
        dict(zip(METRIC_COLUMNS, ("2026-01-01T14:00:00Z", 0.3, 180, 38))),
        dict(zip(METRIC_COLUMNS, ("2026-01-01T14:05:00Z", 5.0, 850, 50))),
        dict(zip(METRIC_COLUMNS, ("2026-01-01T14:10:00Z", 18.1, 3200, 53))),
    ],
    indent=2,
)
