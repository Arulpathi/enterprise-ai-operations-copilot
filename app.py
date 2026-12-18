"""Public incident workspace. Streamlit only; the FastAPI API stays local/private."""

import json
import os
import pandas as pd
import streamlit as st

from ops_copilot.engine import decide, investigate
from ops_copilot.models import Mode
from ops_copilot import provider
from ops_copilot.provider import configured
from ops_copilot.reporting import readable
from ops_copilot.scenarios import SCENARIOS
from ops_copilot.custom_ui import clear_custom_workspace, render_custom_workspace

st.set_page_config(page_title="Ops Copilot | Incident Lab", page_icon="◈", layout="wide")
# Streamlit Community Cloud provides root-level secrets. Load them explicitly.
try:
    for name in ("OPS_AI_ENABLED", "GROQ_API_KEY"):
        if name in st.secrets and name not in os.environ:
            os.environ[name] = str(st.secrets[name])
except FileNotFoundError:
    pass
st.markdown(
    """
<style>
.block-container {max-width: 1230px; padding-top: 2rem; padding-bottom: 3.5rem}
h1 {letter-spacing: -.04em}
[data-testid="stSidebarContent"] {padding-top: .75rem}
[data-testid="stTabs"] [role="tablist"] {overflow-x: auto}
[data-testid="stExpander"] {border-radius: 10px}
[data-testid="stMetric"] {background: #ffffff08; border: 1px solid #8ba3af45; padding: 1rem; border-radius: 10px}
[data-testid="stVerticalBlockBorderWrapper"] {border-radius: 12px}
[data-testid="stButton"] button, [data-testid="stDownloadButton"] button {border-radius: 8px}
[data-testid="stText"] {white-space: pre-wrap; overflow-wrap: anywhere}
@media(max-width:640px) {
  .block-container {padding: 2.5rem 1rem 2rem}
  [data-testid="stHorizontalBlock"] {flex-wrap: wrap; gap: .75rem}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {flex: 1 1 100% !important; min-width: 0 !important; width: 100% !important}
  [data-testid="stMetric"] {padding: .7rem}
  [data-testid="stRadio"] [role="radiogroup"] {flex-wrap: wrap}
  [data-testid="stFileUploader"] {min-width: 0; max-width: 100%}
  [data-testid="stText"] {max-width: 100%; overflow-wrap: anywhere}
  h1 {font-size: 1.85rem}
}
</style>
""",
    unsafe_allow_html=True,
)


def render_report(report, decision_key="decision"):
    col1, col2, col3 = st.columns(3)
    col1.metric("Severity", report.severity)
    col2.metric("Evidence items", len(report.evidence))
    col3.metric("Candidate causes", len(report.hypotheses))
    if report.actual_mode == Mode.AI:
        st.success(f"AI-directed routing · {report.model} · {report.provider_attempts} provider request")
    else:
        st.caption(
            f"Local deterministic investigation · {report.provider_attempts} provider request attempts"
        )
    if report.fallback_reason:
        st.warning(report.fallback_reason)
    details, trace, review_tab = st.tabs(["Diagnosis & evidence", "Investigation trace", "Recovery review"])
    with details:
        st.subheader(report.status)
        if not report.hypotheses:
            st.info(
                "No corroborated hypothesis. Additional evidence is needed before a recovery recommendation."
            )
        elif len(report.hypotheses) > 1:
            st.warning("Multiple candidates are supported. Do not treat any single cause as proven.")
        for h in report.hypotheses:
            with st.container(border=True):
                st.markdown(f"**{h.title}**")
                st.write(h.rationale)
                st.caption("Evidence: " + ", ".join(h.evidence_ids))
        st.subheader("Supporting observations")
        for e in report.evidence:
            with st.expander(f"{e.id} — {e.tool.value.replace('_', ' ').title()}"):
                st.write(e.summary)
                for item in e.details:
                    st.text(item)
    with trace:
        st.caption("Observed analysis and evidence order, not hidden model reasoning.")
        for event in report.events:
            with st.container(border=True):
                st.markdown(f"**{event.stage}**")
                st.write(event.detail)
        st.caption(
            f"Provider request attempts: {report.provider_attempts} · Model: {report.model or 'none'} · Requested: {report.requested_mode.value}"
        )
    with review_tab:
        st.subheader("Proposed recovery review")
        with st.container(border=True):
            st.write(report.proposal.action)
            st.markdown("**Verification plan**")
            st.write(report.proposal.verification)
            st.caption("References: " + ", ".join(report.proposal.evidence_ids))
            st.info(report.proposal.safety_note)
            decision = st.session_state.get(decision_key)
            ca, cb = st.columns(2)
            if ca.button(
                "Approve simulation", type="primary", width="stretch", disabled=decision is not None
            ):
                st.session_state[decision_key] = decide(report, decision, True)
                st.rerun()
            if cb.button("Reject recommendation", width="stretch", disabled=decision is not None):
                st.session_state[decision_key] = decide(report, decision, False)
                st.rerun()
            if decision:
                if decision.outcome == "Rejected":
                    st.warning(decision.message)
                else:
                    st.success(decision.message)
            else:
                st.caption("Pending human review")
        decision = st.session_state.get(decision_key)
        data = {
            "report": report.model_dump(mode="json"),
            "decision": decision.model_dump(mode="json") if decision else None,
        }
        ca, cb = st.columns(2)
        ca.download_button(
            "Download incident JSON",
            json.dumps(data, indent=2),
            "incident-report.json",
            "application/json",
            width="stretch",
        )
        cb.download_button(
            "Download readable report",
            readable(report, decision),
            "incident-report.txt",
            "text/plain",
            width="stretch",
        )
    st.caption(report.disclaimer)


def reset_workspace():
    clear_custom_workspace()
    for key in ("report", "decision"):
        st.session_state.pop(key, None)
    st.session_state["incident"] = SCENARIOS[0].title
    st.session_state["mode"] = "Local investigation"
    st.session_state["consent"] = False
    st.session_state["workspace"] = "Incident investigation"


def clear_consent():
    st.session_state["consent"] = False


def workspace_changed():
    if st.session_state.get("workspace") != "Custom incident":
        clear_custom_workspace()


with st.sidebar:
    st.markdown("## Ops Copilot")
    st.caption("Enterprise incident investigation")
    view = st.radio(
        "Workspace",
        ["Incident investigation", "Custom incident", "Runbook library", "About & evaluation"],
        key="workspace",
        on_change=workspace_changed,
    )
    st.divider()
    st.markdown("**Environment**")
    st.caption("Practice lab + custom data · Read-only analysis · No production access")
    st.markdown("**Investigation engine**")
    st.caption(
        "Local evidence rules always available. "
        + ("Optional AI tool routing enabled." if configured() else "AI tool routing not configured.")
    )
    if configured():
        budget = provider.BUDGET.status()
        st.caption(
            f"Shared AI budget: {budget['day_remaining']}/{provider.PER_DAY} requests remaining in the rolling day."
        )
        if budget["cooldown_seconds"]:
            st.caption(
                f"Provider cooldown: approximately {budget['cooldown_seconds']} seconds at last refresh."
            )
        st.caption("Local investigations do not consume AI requests.")
    st.button("Reset workspace", width="stretch", on_click=reset_workspace)

if view == "Incident investigation":
    st.title("Incident investigation")
    st.caption("TRAINING LAB · 8 fictional incidents · No real infrastructure access")
    st.write(
        "Diagnose a simulated service failure, inspect the observations, and review a safe recovery recommendation."
    )
    with st.expander("New here? Start with this three-step guide", expanded="report" not in st.session_state):
        st.markdown(
            "**1. Investigate** a scenario using local rules or AI-directed routing. **2. Examine** the supporting metrics, logs and evidence. **3. Review** the proposed simulation and export your incident report."
        )
        st.caption(
            "Try checkout database saturation first, then the dual-signal and unexplained-error scenarios to see how the lab handles uncertainty."
        )
    choices = {x.title: x for x in SCENARIOS}
    left, right = st.columns([3, 2], vertical_alignment="bottom")
    selected = left.selectbox(
        "Choose a synthetic incident", list(choices), key="incident", on_change=clear_consent
    )
    mode_labels = (
        ["Local investigation", "AI-directed tool routing"] if configured() else ["Local investigation"]
    )
    if st.session_state.get("mode") not in mode_labels:
        st.session_state["mode"] = mode_labels[0]
    mode_label = right.selectbox("Investigation mode", mode_labels, key="mode", on_change=clear_consent)
    if mode_label.startswith("AI"):
        st.caption(
            "Groq selects diagnostic tools; all evidence checks and recovery safeguards remain deterministic. One request maximum; local fallback is automatic."
        )
    else:
        st.caption("Local mode runs every diagnostic check without an external AI request.")
    case = choices[selected]
    consent = False
    if mode_label == "AI-directed tool routing":
        consent = st.checkbox(
            "Allow sending this fictional service name and symptom to Groq for one tool-selection request.",
            key="consent",
        )
    with st.container(border=True):
        st.caption(f"INCIDENT • {case.service}")
        st.subheader(case.title)
        st.write(case.symptom)
        st.caption("Select an investigation mode above. The lab never runs production commands.")
        if st.button(
            "Investigate incident",
            type="primary",
            width="stretch",
            disabled=mode_label.startswith("AI") and not consent,
        ):
            try:
                with st.spinner("Collecting diagnostic evidence…"):
                    st.session_state.report = investigate(
                        case.id, Mode.AI if mode_label.startswith("AI") else Mode.LOCAL, consent
                    )
                    st.session_state.decision = None
                # Refresh the sidebar budget immediately after the completed request.
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

    report = st.session_state.get("report")
    requested = Mode.AI if mode_label.startswith("AI") else Mode.LOCAL
    if report and (report.scenario_id != case.id or report.requested_mode != requested):
        st.info(
            "The selected incident or mode changed. Start a new investigation to see the corresponding results."
        )
    elif report:
        st.divider()
        st.subheader("Incident overview")
        a, b, c = st.columns(3)
        a.metric(
            "Error rate",
            f"{case.errors[-1]:.1f}%",
            f"{case.errors[-1] - case.errors[0]:+.1f} pp",
            delta_color="inverse",
        )
        b.metric(
            "p95 latency",
            f"{case.latency[-1]:,} ms",
            f"{case.latency[-1] - case.latency[0]:+,} ms",
            delta_color="inverse",
        )
        c.metric("CPU utilization", f"{case.cpu[-1]}%")
        a, b = st.columns([3, 2])
        idx = ["14:00", "14:02", "14:04", "14:06", "14:08", "14:10"]
        with a:
            st.caption("Synthetic error rate (%) over time")
            st.line_chart(
                pd.DataFrame({"Error rate (%)": case.errors}, index=idx), height=220, color="#a34039"
            )
        with b:
            st.caption("Synthetic response latency (ms) over time")
            st.line_chart(
                pd.DataFrame({"p95 latency (ms)": case.latency}, index=idx), height=220, color="#166e79"
            )
        render_report(report)
    else:
        st.info("No investigation yet. Select a scenario and click Investigate incident to begin.")

elif view == "Custom incident":
    render_custom_workspace(render_report)

elif view == "Runbook library":
    from ops_copilot.tools import RUNBOOKS

    st.title("Runbook library")
    st.write("Simulation guidance for common enterprise incident patterns.")
    for title, action, verification in RUNBOOKS.values():
        with st.expander(title):
            st.write(action)
            st.caption("Verify: " + verification)
    st.caption("Educational runbooks, not commands to run against real systems.")

else:
    st.title("About & evaluation")
    st.write(
        "This application demonstrates bounded diagnostic tool orchestration, evidence-based decisions and human review. It supports a practice lab and local analysis of uploaded or manually supplied technical observations; it is not a live monitoring integration."
    )
    st.markdown(
        "**Local mode:** deterministic rules inspect metrics, known log patterns, dependencies, releases and runbooks. **AI mode:** optionally uses Groq to prioritize diagnostic evidence; all checks remain mandatory. No model-generated remediation commands are accepted."
    )
    st.markdown(
        "**Safety:** use sanitized non-confidential logs and numeric metrics only. Custom AI sends fixed diagnostic categories, never raw text, metric values or filenames. Reports omit raw log text. No live infrastructure access or writes. Provider rate limits and free hosting can throttle; local mode remains usable."
    )
    st.subheader("Evaluation methodology")
    st.write(
        "Eight authored scenarios test normal diagnoses, competing hypotheses and abstention, in both local and mocked AI-routing modes. The local benchmark also performs 800 sequential investigations."
    )
    st.markdown(
        "[Reproduce the synthetic evaluation](https://github.com/Arulpathi/enterprise-ai-operations-copilot/blob/main/eval/results.json) · [Project source and limitations](https://github.com/Arulpathi/enterprise-ai-operations-copilot)"
    )
    st.caption(
        "Synthetic scenarios and authored regression expectations do not measure real-world diagnosis accuracy. Live model qualification is separate from local tests."
    )
