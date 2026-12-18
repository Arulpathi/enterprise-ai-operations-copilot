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
