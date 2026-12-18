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
