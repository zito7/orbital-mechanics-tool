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


def test_app_visible_only_filter(offline):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.toggle(key="only_visible").set_value(True).run()
    assert not at.exception


def test_app_j2_tab(offline):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.number_input(key="j2_alt").set_value(7_000.0).run()  # > 5 975 km : pas héliosynchrone
    assert not at.exception
    assert any(m.value == "impossible" for m in at.metric)


def test_satellite_choice_is_in_the_main_page(offline):
    """Retour d'utilisatrice : sur téléphone, la barre latérale est repliée et le choix du
    satellite y était introuvable. Il doit être dans la page principale."""
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert len(at.sidebar.selectbox) == 0
    at.selectbox(key="satellite").select("Hubble").run()
    assert not at.exception


def test_language_switch_keeps_selections(offline):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.selectbox(key="city").select("__custom__").run()
    at.number_input(key="lat").set_value(48.85).run()
    at.button_group(key="lang").set_value("EN").run()
    assert not at.exception
    assert at.title[0].value == "Orbital mechanics toolkit"
    assert at.selectbox(key="city_en").value == "__custom__"
    assert at.selectbox(key="city_en").format_func("__custom__") == "Other coordinates"
    at.button_group(key="lang").set_value("FR").run()
    assert at.selectbox(key="city").value == "__custom__"


def test_new_tabs_render(offline):
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception
    labels = [m.label for m in at.metric]
    assert "Énergie de départ (C3)" in labels and "Perte d'altitude" in labels
    assert any("calendrier" in b.label for b in at.get("download_button"))
    at.button_group(key="mars_window").set_value("2020 (Perseverance)").run()
    assert not at.exception
    best = next(m for m in at.metric if m.label == "Meilleur départ")
    assert "juil." in best.value and "2020" in best.value
