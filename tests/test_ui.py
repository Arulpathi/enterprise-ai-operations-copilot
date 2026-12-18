from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_public_workflow():
    ui = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=30).run()
    assert not ui.exception
    next(b for b in ui.button if b.label == "Investigate incident").click().run()
    assert not ui.exception
    assert ui.session_state.report.hypotheses[0].id == "db_pool"
    next(b for b in ui.button if b.label == "Approve simulation").click().run()
    assert not ui.exception
    assert ui.session_state.decision.outcome == "Dry-run approved"
    assert len(ui.get("download_button")) == 2
    next(b for b in ui.button if b.label == "Reset workspace").click().run()
    assert not ui.exception and "report" not in ui.session_state
    ui.sidebar.radio[0].set_value("Runbook library").run()
    assert not ui.exception
    ui.sidebar.radio[0].set_value("About & evaluation").run()
    assert not ui.exception


def test_ai_mode_requires_consent_and_clears_stale_report(monkeypatch):
    from ops_copilot import engine, provider
    from ops_copilot.models import Mode, ToolName

    monkeypatch.setenv("OPS_AI_ENABLED", "true")
    monkeypatch.setenv("GROQ_API_KEY", "test-only-key")
    monkeypatch.setattr(provider, "BUDGET", provider.Budget())
    original = engine.investigate

    def mock_planner(_):
        provider.BUDGET.reserve()
        return (ToolName.DEPENDENCIES,)

    monkeypatch.setattr(
        engine,
        "investigate",
        lambda scenario, mode, consent: original(scenario, mode, consent, planner=mock_planner),
    )
    ui = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=30).run()
    ui.selectbox(key="mode").set_value("AI-directed tool routing").run()
    assert next(b for b in ui.button if b.label == "Investigate incident").disabled
    ui.checkbox(key="consent").check().run()
    next(b for b in ui.button if b.label == "Investigate incident").click().run()
    assert not ui.exception and ui.session_state.report.actual_mode == Mode.AI
    assert ui.session_state.report.evidence[0].tool == ToolName.DEPENDENCIES
    assert any("29/30 requests remaining" in c.value for c in ui.sidebar.caption)
    assert provider.BUDGET.status()["day_remaining"] == 29
    ui.selectbox(key="incident").set_value("Release configuration regression").run()
    assert not ui.checkbox(key="consent").value
    assert next(b for b in ui.button if b.label == "Investigate incident").disabled
    assert not any(b.label == "Approve simulation" for b in ui.button)
    ui.sidebar.radio[0].set_value("Runbook library").run()
    next(b for b in ui.button if b.label == "Reset workspace").click().run()
    assert ui.sidebar.radio[0].value == "Incident investigation"
    assert ui.selectbox(key="mode").value == "Local investigation"
    assert "report" not in ui.session_state


def test_custom_workspace_sample_review_edit_and_clear(monkeypatch):
    monkeypatch.setenv("OPS_AI_ENABLED", "false")
    ui = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=30).run()
    ui.sidebar.radio[0].set_value("Custom incident").run()
    assert not ui.exception
    next(b for b in ui.button if b.label == "Load example incident").click().run()
    assert not ui.exception
    assert ui.text_input(key="custom_title").value.startswith("Checkout")

    def submit():
        return next(b for b in ui.button if b.label == "Investigate custom incident")

    assert submit().disabled
    ui.checkbox(key="custom_safe").check().run()
    submit().click().run()
    assert not ui.exception
    assert ui.session_state.custom_report.hypotheses[0].id == "db_pool"
    assert ui.session_state.custom_report.provider_attempts == 0
    next(b for b in ui.button if b.label == "Approve simulation").click().run()
    assert ui.session_state.custom_decision.outcome == "Dry-run approved"
    assert any(b.label == "Approve simulation" and b.disabled for b in ui.button)
    ui.text_input(key="custom_title").set_value("Changed incident").run()
    assert not ui.exception
    assert "custom_report" not in ui.session_state and "custom_decision" not in ui.session_state
    assert submit().disabled
    next(b for b in ui.button if b.label == "Clear custom workspace").click().run()
    assert not ui.exception and ui.text_input(key="custom_title").value == ""
    assert ui.text_area(key="custom_logs").value == ""
    assert not ui.checkbox(key="custom_safe").value
    ui.sidebar.radio[0].set_value("Incident investigation").run()
    assert not ui.exception


def test_custom_ai_consent_is_cleared_and_no_raw_query_sent(monkeypatch):
    from ops_copilot import provider
    from ops_copilot.models import ToolName

    monkeypatch.setenv("OPS_AI_ENABLED", "true")
    monkeypatch.setenv("GROQ_API_KEY", "test-only")
    monkeypatch.setattr(provider, "BUDGET", provider.Budget())
    calls = []

    def plan(signals):
        calls.append(signals)
        provider.BUDGET.reserve()
        return (ToolName.LOGS,)

    monkeypatch.setattr(provider, "choose_custom_tools", plan)
    ui = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=30).run()
    ui.sidebar.radio[0].set_value("Custom incident").run()
    next(b for b in ui.button if b.label == "Load example incident").click().run()
    ui.selectbox(key="custom_mode").set_value("AI-directed tool routing").run()
    ui.checkbox(key="custom_safe").check().run()
    assert next(b for b in ui.button if b.label == "Investigate custom incident").disabled
    ui.checkbox(key="custom_consent").check().run()
    next(b for b in ui.button if b.label == "Investigate custom incident").click().run()
    assert not ui.exception and len(calls) == 1
    assert calls[0] <= provider.CUSTOM_SIGNALS
    assert ui.session_state.custom_report.actual_mode.value == "llm_directed"
    assert any("29/30 requests remaining" in c.value for c in ui.sidebar.caption)
    ui.text_area(key="custom_logs").set_value("ERROR other").run()
    assert "custom_report" not in ui.session_state
    assert not ui.checkbox(key="custom_consent").value and not ui.checkbox(key="custom_safe").value
    ui.sidebar.radio[0].set_value("Runbook library").run()
    assert "custom_logs" not in ui.session_state


def test_custom_file_upload_and_report_metrics(monkeypatch):
    from ops_copilot.custom import SAMPLE_LOGS, SAMPLE_CSV, SAMPLE_JSON

    monkeypatch.setenv("OPS_AI_ENABLED", "false")
    ui = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=30).run()
    ui.sidebar.radio[0].set_value("Custom incident").run()
    next(b for b in ui.button if b.label == "Load example incident").click().run()
    ui.radio(key="custom_log_source").set_value("Upload log file").run()
    ui.get("file_uploader")[0].upload("sample.log", SAMPLE_LOGS.encode(), "text/plain").run()
    ui.radio(key="custom_metric_source").set_value("Upload CSV / JSON").run()
    ui.get("file_uploader")[1].upload("metrics.csv", SAMPLE_CSV.encode(), "text/csv").run()
    assert not ui.exception
    ui.checkbox(key="custom_safe").check().run()
    next(b for b in ui.button if b.label == "Investigate custom incident").click().run()
    assert not ui.exception, ui.exception
    assert not ui.error, ui.error
    assert ui.session_state.custom_report.hypotheses[0].id == "db_pool"
    assert len(ui.session_state.custom_report_metrics) == 3
    # Changing a file invalidates the report. Replace CSV with JSON and re-investigate.
    ui.get("file_uploader")[1].set_value(("metrics.json", SAMPLE_JSON.encode(), "application/json")).run()
    assert "custom_report" not in ui.session_state
    ui.checkbox(key="custom_safe").check().run()
    next(b for b in ui.button if b.label == "Investigate custom incident").click().run()
    assert not ui.exception and not ui.error and len(ui.session_state.custom_report_metrics) == 3
    old_keys = [u.key for u in ui.get("file_uploader")]
    next(b for b in ui.button if b.label == "Clear custom workspace").click().run()
    assert all(key not in ui.session_state for key in old_keys)
    ui.radio(key="custom_log_source").set_value("Upload log file").run()
    assert ui.get("file_uploader")[0].key not in old_keys
    assert not ui.get("file_uploader")[0].value
