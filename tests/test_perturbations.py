import math

import numpy as np
import pytest

from orbit_tool import Satellite, from_state, sample_tle
from orbit_tool.constants import R_EARTH
from orbit_tool.elements import OrbitalElements
from orbit_tool.frames import julian_date
from orbit_tool.perturbations import (
    CRITICAL_INCLINATION_DEG,
    SUN_SYNC_RATE,
    argp_rate,
    per_day_deg,
    propagate_j2,
    raan_rate,
    sun_synchronous_inclination,
)


def test_iss_nodal_drift_matches_sgp4():
    """Validation indépendante : SGP4 modélise J2 à sa façon. On mesure la dérive du nœud
    de l'ISS sur 10 jours de propagation SGP4 et on la compare à la formule J2."""
    tle = sample_tle()
    sat = Satellite(tle)
    jd = julian_date(tle.epoch) + np.arange(0, 10.01, 0.25)
    r, v = sat.teme(jd)
    raan = np.unwrap([from_state(ri, vi).raan for ri, vi in zip(r, v, strict=True)])
    measured = np.degrees(np.polyfit(jd - jd[0], raan, 1)[0])  # °/jour
    predicted = per_day_deg(raan_rate(tle.semi_major_axis_km, tle.eccentricity,
                                      math.radians(tle.inclination_deg)))
    assert -5.2 < predicted < -4.8  # ~5° par jour vers l'ouest pour l'ISS
    assert measured == pytest.approx(predicted, rel=0.01)


@pytest.mark.parametrize(("alt", "inc"), [(705.0, 98.2), (786.0, 98.57)])
def test_sun_synchronous_inclination_of_real_missions(alt, inc):
    """Landsat 8 (705 km, 98,2°) et Sentinel-2 (786 km, 98,57°) sont héliosynchrones."""
    assert math.degrees(sun_synchronous_inclination(R_EARTH + alt)) == pytest.approx(inc,
                                                                                    abs=0.05)


def test_sun_synchronous_orbit_precesses_once_per_year():
    a = R_EARTH + 800
    assert raan_rate(a, 0, sun_synchronous_inclination(a)) == pytest.approx(SUN_SYNC_RATE)


def test_critical_inclination_freezes_perigee():
    """Inclinaison critique (orbites Molniya) : le périgée ne tourne plus."""
    assert CRITICAL_INCLINATION_DEG == pytest.approx(63.435, abs=1e-3)
    assert argp_rate(26_600, 0.74, math.radians(CRITICAL_INCLINATION_DEG)) == pytest.approx(
        0, abs=1e-15)


def test_polar_and_equatorial_limits():
    a = R_EARTH + 500
    assert raan_rate(a, 0, math.pi / 2) == pytest.approx(0, abs=1e-15)  # polaire : pas de dérive
    assert raan_rate(a, 0, 0) < 0 < raan_rate(a, 0, math.radians(120))  # rétrograde : vers l'est


def test_too_high_for_sun_synchronous():
    with pytest.raises(ValueError):
        sun_synchronous_inclination(R_EARTH + 10_000)


def test_propagate_j2_moves_node():
    el = OrbitalElements(R_EARTH + 400, 0.001, math.radians(51.6), 1.0, 0.5, 0.0)
    day = propagate_j2(el, 86_400.0)
    assert math.degrees(day.raan - el.raan) == pytest.approx(
        per_day_deg(raan_rate(el.a, el.e, el.i)), abs=1e-9)
    assert day.a == el.a and day.i == el.i
