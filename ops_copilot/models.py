"""Strict contracts shared by the UI, API, and agent."""

from enum import StrEnum
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ToolName(StrEnum):
    METRICS = "inspect_metrics"
    LOGS = "inspect_logs"
    DEPLOYMENTS = "inspect_deployments"
    DEPENDENCIES = "inspect_dependencies"
    RUNBOOK = "read_runbooks"


class Mode(StrEnum):
    LOCAL = "deterministic"
    AI = "llm_directed"


class Evidence(StrictModel):
    id: str
    tool: ToolName
    summary: str
    details: tuple[str, ...]
    signals: tuple[str, ...] = ()


class Hypothesis(StrictModel):
    id: str
    title: str
    rationale: str
    evidence_ids: tuple[str, ...]


class Proposal(StrictModel):
    action: str
    verification: str
    safety_note: str
    evidence_ids: tuple[str, ...]


class Event(StrictModel):
    stage: str
    detail: str


class Report(StrictModel):
    source: Literal["practice", "custom"] = "practice"
    scenario_id: str
    title: str
    service: str
    context_note: str | None = None
    requested_mode: Mode
    actual_mode: Mode
    model: str | None = None
    provider_attempts: int = Field(ge=0, le=1)
    fallback_reason: str | None = None
    severity: str
    status: str
    evidence: tuple[Evidence, ...]
    hypotheses: tuple[Hypothesis, ...]
    proposal: Proposal
    events: tuple[Event, ...]
    disclaimer: str = "Synthetic training data. Hypotheses are evidence-backed indicators, not proven production root causes."


class Decision(StrictModel):
    outcome: str
    message: str
    simulation_only: bool = True


class InvestigateRequest(StrictModel):
    scenario_id: str = Field(min_length=1, max_length=50)
    mode: Mode = Mode.LOCAL
    consent: bool = False


class DecisionRequest(StrictModel):
    approve: bool
