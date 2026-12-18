"""Public training workspace. Streamlit only; the FastAPI API stays local/private."""

import json
import os
import pandas as pd
import streamlit as st

from ops_copilot.engine import decide, investigate
from ops_copilot.models import Mode
from ops_copilot.provider import configured
from ops_copilot.reporting import readable
from ops_copilot.scenarios import SCENARIOS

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
[data-testid="stMetric"] {background: #ffffff08; border: 1px solid #8ba3af45; padding: 1rem; border-radius: 10px}
[data-testid="stVerticalBlockBorderWrapper"] {border-radius: 12px}
[data-testid="stButton"] button, [data-testid="stDownloadButton"] button {border-radius: 8px}
[data-testid="stText"] {white-space: pre-wrap; overflow-wrap: anywhere}
@media(max-width:640px){.block-container{padding:1rem}.stMetric{padding:.4rem}}
</style>
""",
    unsafe_allow_html=True,
)

with st.sidebar:
    st.markdown("## Ops Copilot")
    st.caption("Enterprise incident investigation lab")
    view = st.radio("Workspace", ["Incident investigation", "Runbook library", "About & evaluation"])
    st.divider()
    st.markdown("**Environment**")
    st.caption("Synthetic services · Read-only tools · No production access")
    st.markdown("**Investigation engine**")
    st.caption(
        "Local evidence rules always available. "
        + ("Optional AI tool routing enabled." if configured() else "AI tool routing not configured.")
    )
    if st.button("Reset workspace", width="stretch"):
        for key in ("report", "decision"):
            st.session_state.pop(key, None)
        st.session_state["incident"] = SCENARIOS[0].title
        st.session_state["mode"] = "Local investigation"
        st.session_state["consent"] = False
        st.rerun()

if view == "Incident investigation":
    st.title("Incident investigation")
    st.write(
        "Diagnose a simulated service failure, inspect the observations, and review a safe recovery recommendation."
    )
    choices = {x.title: x for x in SCENARIOS}
    left, right = st.columns([3, 2], vertical_alignment="bottom")
    selected = left.selectbox("Choose a synthetic incident", list(choices), key="incident")
    mode_labels = (
        ["Local investigation", "AI-directed tool routing"] if configured() else ["Local investigation"]
    )
    mode_label = right.selectbox("Investigation mode", mode_labels, key="mode")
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
            except ValueError as exc:
                st.error(str(exc))

    report = st.session_state.get("report")
    if report and report.scenario_id != case.id:
        st.info("The selected incident changed. Start an investigation to see the new incident's results.")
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
        col1, col2, col3 = st.columns(3)
        col1.metric("Severity", report.severity)
        col2.metric("Evidence items", len(report.evidence))
        col3.metric("Candidate causes", len(report.hypotheses))
        st.caption(
            "AI-directed routing" if report.actual_mode == Mode.AI else "Local deterministic investigation"
        )
        if report.fallback_reason:
            st.warning(report.fallback_reason)
        details, trace, review_tab = st.tabs(
            ["Diagnosis & evidence", "Investigation trace", "Recovery review"]
        )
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
            st.caption("Actual tool execution order, not hidden model reasoning.")
            for event in report.events:
                with st.container(border=True):
                    st.markdown(f"**{event.stage}**")
                    st.write(event.detail)
            st.caption(
                f"Provider request attempts: {report.provider_attempts} · Model: {report.model or 'none'}"
            )
        with review_tab:
            st.subheader("Proposed recovery action")
            with st.container(border=True):
                st.write(report.proposal.action)
                st.markdown("**Verification plan**")
                st.write(report.proposal.verification)
                st.caption("References: " + ", ".join(report.proposal.evidence_ids))
                st.info(report.proposal.safety_note)
                decision = st.session_state.get("decision")
                ca, cb = st.columns(2)
                if ca.button(
                    "Approve simulation", type="primary", width="stretch", disabled=decision is not None
                ):
                    st.session_state.decision = decide(report, decision, True)
                    st.rerun()
                if cb.button("Reject recommendation", width="stretch", disabled=decision is not None):
                    st.session_state.decision = decide(report, decision, False)
                    st.rerun()
                if decision:
                    if decision.outcome == "Rejected":
                        st.warning(decision.message)
                    else:
                        st.success(decision.message)
                else:
                    st.caption("Pending human review")
            decision = st.session_state.get("decision")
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
    else:
        with st.expander("How the lab works", expanded=True):
            st.write(
                "1. Choose an incident and investigate. 2. Inspect the actual tool evidence and likely causes. 3. Approve or reject the simulation and export the incident report."
            )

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
        "This portfolio project demonstrates bounded diagnostic tool orchestration, evidence-based decisions and human review. It is a training simulator, not a production monitoring integration."
    )
    st.markdown(
        "**Local mode:** deterministic rules inspect synthetic metrics, logs, dependencies, releases and runbooks. **AI mode:** optionally uses Groq to select tool order, followed by complete read-only validation. No model-generated remediation commands are accepted."
    )
    st.markdown(
        "**Safety:** no real credentials or production data, no external infrastructure writes and no arbitrary uploads. The optional AI input is limited to the selected fictional incident symptom with explicit consent. Provider rate limits and free hosting can throttle; local mode remains usable."
    )
    st.caption(
        "Synthetic scenarios and authored regression expectations do not measure real-world diagnosis accuracy. Live model qualification is separate from local tests."
    )
