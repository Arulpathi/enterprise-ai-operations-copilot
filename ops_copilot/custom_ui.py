"""Streamlit custom incident workspace; inputs stay in the current session."""

import pandas as pd
import streamlit as st
from pydantic import ValidationError

from ops_copilot import provider
from ops_copilot.custom import (
    MAX_BYTES,
    MetricPoint,
    SAMPLE_CSV,
    SAMPLE_JSON,
    SAMPLE_LOGS,
    build_incident,
    investigate_custom,
    parse_metrics,
)
from ops_copilot.models import Mode

DEPENDENCIES = {
    "Unknown / not checked": "unknown",
    "Healthy": "healthy",
    "Database pool saturated": "pool_saturated",
    "Upstream request timed out": "timeout",
    "Service authentication rejected": "auth_rejected",
    "Queue backlog observed": "backlog",
}
DEPLOYMENTS = {
    "Unknown / not checked": "unknown",
    "Recent release observed": "recent",
    "No recent release observed": "none",
}


def clear_custom_workspace():
    for key in list(st.session_state):
        if key.startswith("custom_"):
            del st.session_state[key]
    # Rotate upload widget identity so the browser cannot reattach an old file.
    st.session_state["upload_generation"] = st.session_state.get("upload_generation", 0) + 1


def reset_custom_inputs():
    clear_custom_workspace()
    # Explicitly replace the frontend widget values on an in-place reset.
    # Deleting server state alone can leave an existing text widget populated.
    st.session_state.update(
        custom_title="",
        custom_service="",
        custom_description="",
        custom_logs="",
        custom_log_source="Paste log text",
        custom_metric_source="No metrics",
        custom_error=None,
        custom_latency=None,
        custom_cpu=None,
        custom_deployment="Unknown / not checked",
        custom_dependency="Unknown / not checked",
        custom_mode="Local investigation",
        custom_safe=False,
        custom_consent=False,
    )


def invalidate_custom():
    for key in ("custom_report", "custom_decision", "custom_report_metrics"):
        st.session_state.pop(key, None)
    st.session_state["custom_consent"] = False
    st.session_state["custom_safe"] = False


def load_sample():
    reset_custom_inputs()
    st.session_state.update(
        custom_title="Checkout API timing out (fictional sample)",
        custom_service="checkout-api",
        custom_description="Fictional practice data: checkout requests are timing out.",
        custom_log_source="Paste log text",
        custom_logs=SAMPLE_LOGS,
        custom_metric_source="Manual snapshot",
        custom_error=18.1,
        custom_latency=3200.0,
        custom_cpu=53.0,
        custom_deployment="No recent release observed",
        custom_dependency="Database pool saturated",
        custom_mode="Local investigation",
    )


def file_bytes(upload, purpose, suffixes):
    if upload is None:
        raise ValueError(f"Select a {purpose.lower()} file or change input source.")
    if not upload.name.lower().endswith(suffixes):
        raise ValueError(f"Unsupported {purpose.lower()} file extension.")
    if upload.size > MAX_BYTES:
        raise ValueError(f"{purpose} exceeds the 64 KiB limit.")
    return upload.getvalue()


def render_custom_workspace(render_report):
    st.title("Custom incident")
    st.caption("READ-ONLY ANALYSIS · YOUR SANITIZED OBSERVATIONS")
    st.write("Investigate a technical incident using your own logs, metrics and observed dependencies.")
    st.warning(
        "Use only non-confidential, authorized, sanitized data. Never upload employer/customer data, credentials, personal information or private URLs. Inputs are processed by this public hosting server; do not treat it as secure storage."
    )
    left, right = st.columns(2)
    left.button("Load example incident", key="custom_sample", on_click=load_sample, width="stretch")
    right.button("Clear custom workspace", key="custom_clear", on_click=reset_custom_inputs, width="stretch")
    with st.expander("How to use and sample files"):
        st.markdown(
            "1. Enter an incident label and supply logs, metrics, or observed system status. "
            "2. Select Local or AI-directed investigation and confirm consent. "
            "3. Inspect candidate causes, source line numbers and review the suggested simulation."
        )
        st.caption(
            "Log analysis recognizes six documented warning/error patterns. Unknown or missing evidence remains unknown; the app cannot prove a root cause. Upload UTF-8 text only (64 KiB per input, 500 log lines, 120 metric points)."
        )
        st.text("timestamp,error_rate_pct,p95_latency_ms,cpu_pct")
        st.caption(
            "CSV or JSON array: strictly increasing ISO-8601 timestamps with a timezone (1970–2100), error/CPU 0–100%, p95 latency 0–600,000 ms."
        )
        a, b, c = st.columns(3)
        a.download_button("Example .log", SAMPLE_LOGS, "sample.log", "text/plain", width="stretch")
        b.download_button("Example CSV", SAMPLE_CSV, "metrics.csv", "text/csv", width="stretch")
        c.download_button("Example JSON", SAMPLE_JSON, "metrics.json", "application/json", width="stretch")
    with st.container(border=True):
        st.subheader("Incident details")
        a, b = st.columns([3, 2])
        title = a.text_input(
            "Incident title",
            max_chars=100,
            key="custom_title",
            on_change=invalidate_custom,
            placeholder="e.g. Checkout API timing out",
        )
        service = b.text_input(
            "Service label (optional)",
            max_chars=80,
            key="custom_service",
            on_change=invalidate_custom,
            placeholder="e.g. checkout-api",
        )
        description = st.text_area(
            "Incident description (optional)",
            key="custom_description",
            max_chars=500,
            height=100,
            on_change=invalidate_custom,
            placeholder="Describe the observed issue, without confidential information.",
        )
        st.subheader("Application logs")
        source = st.radio(
            "Log source",
            ["Paste log text", "Upload log file"],
            horizontal=True,
            key="custom_log_source",
            on_change=invalidate_custom,
        )
        log_upload = None
        log_text = ""
        if source == "Paste log text":
            log_text = st.text_area(
                "Sanitized log text (optional)",
                height=160,
                max_chars=MAX_BYTES,
                key="custom_logs",
                on_change=invalidate_custom,
                placeholder="14:08 ERROR DB_POOL_EXHAUSTED",
            )
        else:
            log_upload = st.file_uploader(
                "Sanitized log file (.log or .txt)",
                type=["log", "txt"],
                key=f"custom_log_file_{st.session_state.get('upload_generation', 0)}",
                on_change=invalidate_custom,
            )
        st.caption(
            "Raw log text is never sent to Groq or included in reports. Recognized categories and source line numbers are retained."
        )
        st.subheader("Service metrics")
        metric_source = st.radio(
            "Metrics source",
            ["No metrics", "Manual snapshot", "Upload CSV / JSON"],
            horizontal=True,
            key="custom_metric_source",
            on_change=invalidate_custom,
        )
        error = latency = cpu = None
        metric_upload = None
        if metric_source == "Manual snapshot":
            a, b, c = st.columns(3)
            error = a.number_input(
                "Error rate (%)",
                min_value=0.0,
                max_value=100.0,
                value=None,
                step=0.1,
                key="custom_error",
                on_change=invalidate_custom,
            )
            latency = b.number_input(
                "p95 latency (ms)",
                min_value=0.0,
                max_value=600000.0,
                value=None,
                step=10.0,
                key="custom_latency",
                on_change=invalidate_custom,
            )
            cpu = c.number_input(
                "CPU utilization (%)",
                min_value=0.0,
                max_value=100.0,
                value=None,
                step=0.1,
                key="custom_cpu",
                on_change=invalidate_custom,
            )
        elif metric_source == "Upload CSV / JSON":
            metric_upload = st.file_uploader(
                "Metrics file (.csv or .json)",
                type=["csv", "json"],
                key=f"custom_metric_file_{st.session_state.get('upload_generation', 0)}",
                on_change=invalidate_custom,
            )
        st.subheader("Independent observations")
        a, b = st.columns(2)
        deployment = a.selectbox(
            "Deployment history", list(DEPLOYMENTS), key="custom_deployment", on_change=invalidate_custom
        )
        dependency = b.selectbox(
            "Dependency status", list(DEPENDENCIES), key="custom_dependency", on_change=invalidate_custom
        )
        st.caption(
            "Choose 'Unknown' unless you have actually checked. Log messages alone are not independent corroboration."
        )
    modes = (
        ["Local investigation", "AI-directed tool routing"]
        if provider.configured()
        else ["Local investigation"]
    )
    if st.session_state.get("custom_mode") not in modes:
        st.session_state["custom_mode"] = modes[0]
    mode = st.selectbox("Investigation mode", modes, key="custom_mode", on_change=invalidate_custom)
    st.caption(
        "Local mode uses no API calls. AI mode sends only fixed diagnostic signal names, not your incident title, service label, logs, filenames or metrics. It prioritizes evidence; the local rules still determine candidate causes."
    )
    safe = st.checkbox(
        "I confirm that I am authorized to use these inputs and that they contain no confidential or personal data.",
        key="custom_safe",
    )
    consent = False
    if mode.startswith("AI"):
        consent = st.checkbox(
            "Allow one Groq request containing only fixed diagnostic signal categories.", key="custom_consent"
        )
    if st.button(
        "Investigate custom incident",
        type="primary",
        width="stretch",
        disabled=not safe or (mode.startswith("AI") and not consent),
    ):
        # Replace any prior result, including on a validation error.
        for key in ("custom_report", "custom_decision", "custom_report_metrics"):
            st.session_state.pop(key, None)
        try:
            logs = (
                log_text.encode("utf-8")
                if source == "Paste log text"
                else file_bytes(log_upload, "Log", (".txt", ".log"))
            )
            points = ()
            if metric_source == "Manual snapshot":
                if any(v is None for v in (error, latency, cpu)):
                    raise ValueError("Enter all three snapshot values, or choose No metrics.")
                points = (MetricPoint(error_rate_pct=error, p95_latency_ms=latency, cpu_pct=cpu),)
            elif metric_source == "Upload CSV / JSON":
                data = file_bytes(metric_upload, "Metrics", (".csv", ".json"))
                points = parse_metrics(data, "csv" if metric_upload.name.lower().endswith(".csv") else "json")
            case = build_incident(
                title=title,
                service=service,
                description=description,
                logs=logs,
                metrics=points,
                deployment=DEPLOYMENTS[deployment],
                dependency=DEPENDENCIES[dependency],
            )
            with st.spinner("Analyzing supplied evidence…"):
                report = investigate_custom(case, Mode.AI if mode.startswith("AI") else Mode.LOCAL, consent)
            st.session_state["custom_report"] = report
            st.session_state["custom_report_metrics"] = points
            st.session_state["custom_decision"] = None
            st.rerun()
        except UnicodeEncodeError:
            st.error("Log input must be valid UTF-8.")
        except ValidationError:
            st.error("Check the metrics and incident fields.")
        except ValueError as exc:
            st.error(str(exc))
    report = st.session_state.get("custom_report")
    if report:
        st.divider()
        st.subheader("Custom incident overview")
        st.text(f"{report.title} · {report.service}")
        if report.context_note:
            st.caption("Reporter context (not independent evidence)")
            st.text(report.context_note)
        points = st.session_state.get("custom_report_metrics", ())
        if points:
            p = points[-1]
            a, b, c = st.columns(3)
            a.metric("Error rate", f"{p.error_rate_pct:g}%")
            b.metric("p95 latency", f"{p.p95_latency_ms:g} ms")
            c.metric("CPU utilization", f"{p.cpu_pct:g}%")
            if len(points) > 1:
                a, b = st.columns(2)
                index = pd.DatetimeIndex([point.timestamp for point in points])
                a.caption("User-supplied error rate (%)")
                a.line_chart(
                    pd.DataFrame({"Error rate (%)": [point.error_rate_pct for point in points]}, index=index),
                    height=220,
                    color="#a34039",
                )
                b.caption("User-supplied p95 latency (ms)")
                b.line_chart(
                    pd.DataFrame(
                        {"p95 latency (ms)": [point.p95_latency_ms for point in points]}, index=index
                    ),
                    height=220,
                    color="#166e79",
                )
        else:
            st.info(
                "No metrics were supplied. Severity remains unknown rather than assuming healthy conditions."
            )
        st.caption(
            "Severity uses the latest supplied error rate and p95 latency, not a business-impact or SLA assessment."
        )
        render_report(report, "custom_decision")
    else:
        st.info("Enter observations or load the example to begin. No real infrastructure is accessed.")
