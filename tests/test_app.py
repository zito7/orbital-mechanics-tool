"""Tests de fumée de l'interface Streamlit (sans navigateur, sans réseau)."""

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).parents[1] / "streamlit_app.py")


@pytest.fixture
def offline(monkeypatch):
    """Simule une panne réseau : l'application doit basculer sur le TLE embarqué."""
    import orbit_tool

    def fail(*_args, **_kwargs):
        raise OSError("réseau indisponible")

    monkeypatch.setattr(orbit_tool, "fetch_tle_any", fail)


def test_app_runs_offline_with_sample_tle(offline):
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert "TLE historique" in at.warning[0].value
    assert at.metric[0].label == "Latitude"
    assert len(at.dataframe) >= 2  # passages + transferts


def test_app_other_satellite_and_launch_site(offline):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.selectbox(key="site").select("Kourou").run()
    at.slider(key="min_el").set_value(30).run()
    assert not at.exception
