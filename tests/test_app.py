"""Run the dashboard without a browser and check that it shows the data."""

from streamlit.testing.v1 import AppTest

from triage.db import ROOT


def test_dashboard(loaded, monkeypatch):
    # app.py calls get_client(). Give it the client of the test database.
    monkeypatch.setattr("triage.db.get_client", lambda: loaded)
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    assert not app.exception
    assert app.metric[0].label == "Tickets"
    assert app.metric[0].value == "500"
