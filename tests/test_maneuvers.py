import math

import pytest

from orbit_tool import bielliptic, hohmann, hohmann_with_plane_change
from orbit_tool.constants import R_EARTH, R_GEO
from orbit_tool.maneuvers import circular_speed, combined_burn, plane_change

R_LEO = R_EARTH + 300.0


def test_hohmann_leo_to_geo_classic_values():
    """Valeur de manuel : ~3,9 km/s et ~5,3 h de LEO (300 km) à GEO."""
    t = hohmann(R_LEO, R_GEO)
    assert t.total_dv == pytest.approx(3.89, abs=0.01)
    assert t.time_of_flight / 3600 == pytest.approx(5.27, abs=0.02)


def test_hohmann_is_symmetric():
    up, down = hohmann(R_LEO, R_GEO), hohmann(R_GEO, R_LEO)
    assert up.total_dv == pytest.approx(down.total_dv)
    assert up.burns == pytest.approx(down.burns[::-1])


def test_hohmann_to_same_orbit_costs_nothing():
    assert hohmann(R_LEO, R_LEO).total_dv == pytest.approx(0.0, abs=1e-12)


def test_bielliptic_beats_hohmann_only_for_large_ratios():
    """Résultat classique : Hohmann est optimal sous un rapport de rayons de 11,94,
    et le bi-elliptique l'emporte pour tout rb au-delà de 15,58."""
    r1 = R_LEO
    assert hohmann(r1, 11.0 * r1).total_dv < bielliptic(r1, 11.0 * r1, 1_000 * r1).total_dv
    r2 = 16.0 * r1
    for k in (1.01, 2.0, 10.0):
        assert bielliptic(r1, r2, k * r2).total_dv < hohmann(r1, r2).total_dv


def test_bielliptic_rejects_low_intermediate_radius():
    with pytest.raises(ValueError):
        bielliptic(R_LEO, R_GEO, R_LEO)


def test_plane_change_formulas():
    v = 7.5
    assert plane_change(v, math.radians(60)) == pytest.approx(v)  # 2 v sin 30° = v
    assert combined_burn(v, v, math.radians(60)) == pytest.approx(v)
    assert combined_burn(3.0, 4.0, math.pi / 2) == pytest.approx(5.0)


def test_launch_latitude_penalty_for_geo():
    """Plus le pas de tir est loin de l'équateur, plus l'insertion en GEO coûte cher."""
    costs = [hohmann_with_plane_change(R_LEO, R_GEO, math.radians(lat)).total_dv
             for lat in (0.0, 5.2, 28.5, 45.5)]  # équateur, Kourou, Canaveral, Montréal
    assert costs == sorted(costs)
    assert costs[0] == pytest.approx(hohmann(R_LEO, R_GEO).total_dv)
    # faire le changement de plan à l'apogée coûte bien moins qu'en orbite basse
    leo_first = plane_change(circular_speed(R_LEO), math.radians(28.5)) + costs[0]
    assert costs[2] < leo_first
