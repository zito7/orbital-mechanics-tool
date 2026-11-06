import math

import numpy as np
import pytest
from scipy.integrate import solve_ivp

from orbit_tool import OrbitalElements, from_state, orbital_period, propagate, to_state
from orbit_tool.constants import MU_EARTH
from orbit_tool.elements import mean_to_true, solve_kepler, true_to_mean

CASES = [
    OrbitalElements(7_000.0, 0.01, math.radians(51.6), 1.0, 0.5, 2.0),
    OrbitalElements(26_600.0, 0.74, math.radians(63.4), 4.0, math.radians(270), 0.3),  # Molniya
    OrbitalElements(42_164.0, 0.2, math.radians(10.0), 0.2, 3.0, 5.5),
]


@pytest.mark.parametrize("el", CASES)
def test_state_round_trip(el):
    back = from_state(*to_state(el))
    for name in ("a", "e", "i", "raan", "argp", "nu"):
        assert getattr(back, name) == pytest.approx(getattr(el, name), rel=1e-9, abs=1e-9)


def test_circular_equatorial_orbit_is_handled():
    r, v = np.array([7_000.0, 0, 0]), np.array([0, math.sqrt(MU_EARTH / 7_000.0), 0])
    el = from_state(r, v)
    assert el.e == pytest.approx(0, abs=1e-12)
    assert el.i == pytest.approx(0, abs=1e-12)
    assert np.allclose(to_state(el)[0], r)


def test_iss_like_period_is_about_92_minutes():
    assert orbital_period(6_778.0) / 60 == pytest.approx(92.6, abs=0.1)


@pytest.mark.parametrize("e", [0.0, 0.1, 0.5, 0.9, 0.99])
def test_kepler_equation(e):
    for M in np.linspace(0, 2 * math.pi, 37):
        E = solve_kepler(M, e)
        assert E - e * math.sin(E) == pytest.approx(M % (2 * math.pi), abs=1e-12)
        assert true_to_mean(mean_to_true(M, e), e) == pytest.approx(M % (2 * math.pi), abs=1e-9)


@pytest.mark.parametrize("el", CASES)
def test_kepler_propagation_matches_numerical_integration(el):
    """Propagation analytique (Kepler) vs intégration numérique de r̈ = -μ r / r³."""
    r0, v0 = to_state(el)
    dt = 0.37 * el.period

    def two_body(_t, y):
        r = y[:3]
        return np.concatenate([y[3:], -MU_EARTH * r / np.linalg.norm(r) ** 3])

    sol = solve_ivp(two_body, (0, dt), np.concatenate([r0, v0]), rtol=1e-12, atol=1e-9)
    r_kepler, v_kepler = to_state(propagate(el, dt))
    assert np.linalg.norm(sol.y[:3, -1] - r_kepler) < 1e-3  # < 1 m
    assert np.linalg.norm(sol.y[3:, -1] - v_kepler) < 1e-6


def test_full_period_returns_to_start():
    el = CASES[1]
    assert propagate(el, el.period).nu == pytest.approx(el.nu, abs=1e-9)


def test_hyperbolic_orbit_rejected():
    with pytest.raises(ValueError):
        OrbitalElements(7_000.0, 1.2, 0, 0, 0, 0)
