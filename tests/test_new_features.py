"""Tests des ajouts : consignes en mots, calendrier, rapprochements, Lambert, chute de l'ISS."""

from datetime import UTC, datetime

import numpy as np
import pytest

from orbit_tool import MONTREAL, Satellite, find_passes, from_state, sample_tle
from orbit_tool.constants import MU_EARTH
from orbit_tool.frames import julian_date, to_datetime
from orbit_tool.tle import TLE, checksum

TLE0 = sample_tle()
START = datetime(2018, 5, 15, 12, tzinfo=UTC)


# --- Consignes en langage simple -----------------------------------------------------

def test_compass_directions():
    from orbit_tool.describe import compass

    assert [compass(a) for a in (0, 44, 46, 90, 180, 270, 337, 359)] == [
        "le nord", "le nord-est", "le nord-est", "l'est", "le sud", "l'ouest",
        "le nord-ouest", "le nord"]
    assert compass(135, "en") == "southeast"


def test_plain_language_mentions_directions_and_visibility():
    from orbit_tool.describe import plain_language

    passes = find_passes(Satellite(TLE0), MONTREAL, START, hours=48)
    visible = next(p for p in passes if p.visible)
    text = plain_language(visible, 200.0, "21 h 10")
    assert "21 h 10" in text and "clignote" in text and "le sud" in text
    hidden = next(p for p in passes if not p.visible)
    assert "pas visible" in plain_language(hidden, 0.0, "3 h")
    assert "blink" in plain_language(visible, 200.0, "9:10 pm", "en")


# --- Calendrier ----------------------------------------------------------------------

def test_ics_export_is_valid_icalendar():
    from orbit_tool.ics import passes_to_ics

    passes = find_passes(Satellite(TLE0), MONTREAL, START, hours=48)[:3]
    ics = passes_to_ics(passes, "ISS", ["Regarde vers le nord-ouest, haut dans le ciel"] * 3,
                        "Montréal", now=START)
    assert ics.startswith("BEGIN:VCALENDAR\r\n") and ics.endswith("END:VCALENDAR\r\n")
    assert ics.count("BEGIN:VEVENT") == 3 and ics.count("TRIGGER:-PT5M") == 3
    assert f"DTSTART:{passes[0].rise.strftime('%Y%m%dT%H%M%SZ')}" in ics
    assert all(len(line.encode()) <= 75 for line in ics.split("\r\n"))  # RFC 5545
    assert "\\," in ics  # les virgules sont échappées


# --- Rapprochements ------------------------------------------------------------------

def shifted_tle(tle: TLE, mean_anomaly_shift_deg: float) -> TLE:
    """Le même satellite, décalé le long de son orbite (nouvelle somme de contrôle)."""
    m = (float(tle.line2[43:51]) + mean_anomaly_shift_deg) % 360
    l2 = tle.line2[:43] + f"{m:8.4f}" + tle.line2[51:68]
    return TLE("ISS-bis", tle.line1, l2 + str(checksum(l2 + "0")))


def test_closest_approach_matches_brute_force():
    from orbit_tool.conjunction import closest_approaches, separation

    a, b = Satellite(TLE0), Satellite(shifted_tle(TLE0, 0.5))  # ~60 km derrière
    best = closest_approaches(a, b, START, days=1.0)[0]
    jd = julian_date(START) + np.arange(0, 86_400, 1.0) / 86_400  # toutes les secondes
    brute = separation(a, b, jd)
    assert best.distance_km == pytest.approx(brute.min(), abs=0.01)
    assert 30 < best.distance_km < 80


def test_identical_satellites_never_separate():
    from orbit_tool.conjunction import closest_approaches

    best = closest_approaches(Satellite(TLE0), Satellite(TLE0), START, days=0.2)[0]
    assert best.distance_km < 1e-6 and best.relative_speed_km_s < 1e-6


# --- Lambert et Mars -----------------------------------------------------------------

def test_lambert_matches_curtis_example_5_2():
    """Curtis, Orbital Mechanics for Engineering Students, exemple 5.2."""
    from orbit_tool.lambert import lambert

    v1, v2 = lambert(np.array([5000, 10000, 2100.0]), np.array([-14600, 2500, 7000.0]),
                     3600, MU_EARTH)
    assert v1 == pytest.approx([-5.9925, 1.9254, 3.2456], abs=1e-4)
    assert v2 == pytest.approx([-3.3125, -4.1966, -0.38529], abs=1e-4)


def test_lambert_solution_actually_reaches_the_target():
    """On propage la solution par Kepler : elle doit arriver sur r2 au bout de dt."""
    from orbit_tool.elements import propagate, to_state
    from orbit_tool.lambert import lambert

    r1, r2, dt = np.array([7000.0, 0, 0]), np.array([-2000.0, 9000, 1500]), 5400.0
    v1, _ = lambert(r1, r2, dt, MU_EARTH)
    r_end, _ = to_state(propagate(from_state(r1, v1), dt))
    assert np.linalg.norm(r_end - r2) < 1e-3


def test_earth_orbit_from_jpl_elements():
    from orbit_tool.lambert import AU_KM, JD_J2000, planet_state

    r, v = planet_state("Terre", JD_J2000)  # 1er janvier 2000 : proche du périhélie
    assert np.linalg.norm(r) / AU_KM == pytest.approx(0.9833, abs=5e-4)
    assert np.linalg.norm(v) == pytest.approx(30.29, abs=0.02)


def test_2020_mars_window_matches_real_launches():
    """Hope (19 juillet 2020), Tianwen-1 (23 juillet) et Perseverance (30 juillet) sont partis
    dans la même fenêtre : le minimum d'énergie doit tomber en juillet 2020."""
    from orbit_tool.lambert import porkchop

    dep = julian_date(datetime(2020, 5, 1, tzinfo=UTC)) + np.arange(0, 120, 3.0)
    c3, _ = porkchop(dep, np.arange(120, 420, 10.0))
    i, j = np.unravel_index(np.nanargmin(c3), c3.shape)
    best = to_datetime(dep[j])
    assert best.year == 2020 and best.month == 7
    assert 10 < c3[i, j] < 20  # km²/s², ordre de grandeur des missions de 2020


# --- Chute de l'ISS ------------------------------------------------------------------

def test_decay_from_tle_agrees_with_sgp4():
    """Deux mesures indépendantes : la dérivée du mouvement moyen écrite dans le TLE, et la
    baisse du demi-grand axe moyen propagé par SGP4 (qui utilise B*, un autre paramètre)."""
    from orbit_tool.decay import measured_decay_km_per_day

    sat, jd0 = Satellite(TLE0), julian_date(TLE0.epoch)
    period = TLE0.period_minutes / 1440
    days = np.arange(0, 20, 1.0)
    means = []
    for d in days:
        r, v = sat.teme(jd0 + d + np.linspace(0, period, 120, endpoint=False))
        means.append(np.mean([from_state(a, b).a for a, b in zip(r, v, strict=True)]))
    sgp4_rate = np.polyfit(days, means, 1)[0]
    tle_rate = measured_decay_km_per_day(TLE0)
    assert tle_rate < 0 and sgp4_rate < 0
    assert tle_rate == pytest.approx(sgp4_rate, rel=0.3)


def test_projection_starts_at_measured_rate_and_accelerates():
    from orbit_tool.decay import REENTRY_ALTITUDE_KM, measured_decay_km_per_day, project_altitude

    t, h = project_altitude(TLE0, days=20 * 365)
    first_day = h[1] - h[0]
    assert first_day == pytest.approx(measured_decay_km_per_day(TLE0), rel=0.05)
    assert h[-1] <= REENTRY_ALTITUDE_KM  # finit par rentrer
    assert np.all(np.diff(np.diff(h)) <= 1e-9)  # la chute s'accélère


def test_density_is_continuous_and_decreasing():
    from orbit_tool.decay import density

    h = np.arange(150, 900, 0.5)
    rho = np.array([density(x) for x in h])
    assert np.all(np.diff(rho) < 0)
    assert np.max(np.abs(np.diff(np.log(rho)))) < 0.1  # pas de saut entre les tranches
    assert density(400) == pytest.approx(3.725e-12)


def test_plain_language_has_no_doubled_words():
    """Régression : « jusqu'à à mi-hauteur », « en direction de le nord »."""
    from orbit_tool.describe import plain_language

    for p in find_passes(Satellite(TLE0), MONTREAL, START, hours=72):
        for lang in ("fr", "en"):
            text = plain_language(p, 0.0, "mer. 16 mai à 02:05", lang)
            assert "à à" not in text and "de le" not in text and "  " not in text
