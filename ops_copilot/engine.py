"""Bounded agent workflow with evidence-gated hypotheses and human decisions."""

from collections.abc import Callable

from ops_copilot import provider
from ops_copilot.models import Decision, Event, Hypothesis, Mode, Proposal, Report, ToolName
from ops_copilot.scenarios import BY_ID
from ops_copilot.tools import RUNBOOKS, inspect

RULES = {
    "bad_deploy": ("CONFIG_MISSING", "recent_deploy"),
    "db_pool": ("DB_POOL_EXHAUSTED", "pool_saturated"),
    "upstream": ("UPSTREAM_TIMEOUT", "timeout"),
    "capacity": ("CPU_OVERLOAD", "cpu_high"),
    "auth": ("SERVICE_TOKEN_EXPIRED", "auth_rejected"),
    "queue": ("QUEUE_BACKLOG", "backlog"),
}


def hypotheses_from(evidence):
    signals = {signal: e.id for e in evidence for signal in e.signals}
    return tuple(
        Hypothesis(
            id=key,
            title=RUNBOOKS[key][0],
            rationale="Corroborating observations: " + ", ".join(required) + ".",
            evidence_ids=tuple(dict.fromkeys(signals[s] for s in required)),
        )
        for key, required in RULES.items()
        if all(s in signals for s in required)
    )


def investigate(
    scenario_id: str,
    mode: Mode = Mode.LOCAL,
    consent: bool = False,
    planner: Callable = provider.choose_tools,
) -> Report:
    if scenario_id not in BY_ID:
        raise ValueError("Unknown synthetic incident.")
    if mode == Mode.AI and not consent:
        raise ValueError("Consent is required before sending the synthetic symptom to Groq.")
    case = BY_ID[scenario_id]
    events = [Event(stage="Intake", detail=f"Selected fictional incident: {case.title}.")]
    actual, attempts, fallback, model = Mode.LOCAL, 0, None, None
    plan = tuple(ToolName)
    if mode == Mode.AI:
        # The production provider admits its own request only after quota/config checks.
        if planner is provider.choose_tools and not provider.configured():
            fallback = "AI provider is not configured; local investigation used."
        else:
            attempts = 1
            try:
                proposed = planner(case)
                if (
                    not proposed
                    or len(proposed) > len(ToolName)
                    or any(not isinstance(x, ToolName) for x in proposed)
                    or len(set(proposed)) != len(proposed)
                ):
                    raise provider.ProviderUnavailable("Invalid or duplicate tool plan.", attempted=True)
                # Always complete mandatory checks and collect complementary indicators before decisions.
                plan = tuple(dict.fromkeys((*proposed, ToolName.METRICS, ToolName.LOGS)))
                actual, model = Mode.AI, provider.MODEL
                events.append(
                    Event(
                        stage="AI tool plan",
                        detail="Planner selected: " + ", ".join(t.value for t in proposed),
                    )
                )
            except provider.ProviderUnavailable as exc:
                fallback = str(exc)
                attempts = int(exc.attempted)
        if fallback:
            events.append(Event(stage="Fallback", detail=fallback))
    if actual == Mode.LOCAL:
        events.append(Event(stage="Local plan", detail="Run the five read-only diagnostic tools."))
    evidence = []
    for tool in plan:
        evidence.append(inspect(case, tool))
        events.append(Event(stage="Tool result", detail=f"{tool.value} → {evidence[-1].id}"))
    # Missing tools are read before conclusions: model selection changes order, not evidence safety.
    for tool in ToolName:
        if tool not in plan:
            evidence.append(inspect(case, tool))
            events.append(Event(stage="Required verification", detail=f"{tool.value} → {evidence[-1].id}"))
    return assemble_report(
        case.id, case.title, case.service, mode, actual, model, attempts, fallback, evidence, events
    )


def assemble_report(
    case_id,
    title,
    service,
    mode,
    actual,
    model,
    attempts,
    fallback,
    evidence,
    events,
    *,
    custom=False,
    context_note=None,
) -> Report:
    """Shared deterministic diagnosis/review contract for both workspaces."""
    found = hypotheses_from(evidence)
    signals = {s for e in evidence for s in e.signals}
    severity = (
        "Critical"
        if "critical" in signals
        else "High"
        if "elevated" in signals
        else "Unknown"
        if custom and "metrics_available" not in signals
        else "Low"
    )
    if len(found) == 1:
        idea = found[0]
        _, action, check = RUNBOOKS[idea.id]
        result = "Candidate identified"
        refs = tuple(dict.fromkeys((*idea.evidence_ids, "E5")))
    else:
        result = "Multiple candidates" if found else "Insufficient evidence"
        action = "Simulate escalation to the on-call reviewer and collect additional diagnostic evidence; do not make a recovery change."
        check = "Resolve conflicting or missing evidence before choosing a mitigation."
        refs = tuple(e.id for e in evidence)
    events.append(Event(stage="Synthesis", detail=f"{result}; severity {severity}."))
    events.append(
        Event(stage="Approval gate", detail="Await human review of simulation-only recommendation.")
    )
    return Report(
        scenario_id=case_id,
        title=title,
        service=service,
        context_note=context_note,
        requested_mode=mode,
        actual_mode=actual,
        model=model,
        provider_attempts=attempts,
        fallback_reason=fallback,
        severity=severity,
        status=result,
        evidence=tuple(evidence),
        hypotheses=found,
        proposal=Proposal(
            action=action,
            verification=check,
            safety_note="Dry-run only. No shell commands, credentials, real connections or infrastructure writes.",
            evidence_ids=refs,
        ),
        events=tuple(events),
        disclaimer=(
            "User-provided observations, not independently verified. Known patterns only; hypotheses are not proven root causes. Review suggestions; no actions are executed."
            if custom
            else "Synthetic training data. Hypotheses are evidence-backed indicators, not proven production root causes."
        ),
        source="custom" if custom else "practice",
    )


def decide(report: Report, prior: Decision | None, approve: bool) -> Decision:
    if prior is not None:
        raise ValueError(
            "This proposal has already been reviewed. Start a new investigation to review again."
        )
    if not approve:
        return Decision(outcome="Rejected", message="The recommendation was rejected. No action taken.")
    if report.status != "Candidate identified":
        return Decision(
            outcome="Escalation recorded",
            message="Reviewer approved further investigation only. No recovery action was run.",
        )
    return Decision(
        outcome="Dry-run approved",
        message="Reviewer approved the simulated recommendation. No real system was modified.",
    )
