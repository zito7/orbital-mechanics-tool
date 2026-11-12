"""Problème de Lambert et fenêtres de lancement Terre -> Mars.

Problème de Lambert : connaissant deux positions r1, r2 et la durée du trajet Δt, trouver
l'orbite qui les relie. Méthode des variables universelles avec les fonctions de Stumpff,
telle que présentée par Curtis (*Orbital Mechanics for Engineering Students*, algo. 5.2),
résolue ici par la méthode de Brent plutôt que par Newton, pour plus de robustesse.

Positions des planètes : éléments képlériens moyens et leurs dérives séculaires publiés par
le JPL (Standish, « Approximate Positions of the Planets », table 1, valable 1800-2050).
Précision de l'ordre de quelques centièmes de degré, largement suffisante pour un
diagramme de fenêtres de lancement.
"""

from __future__ import annotations

import math

import numpy as np
from scipy.optimize import brentq

from .elements import OrbitalElements, mean_to_true, to_state

MU_SUN = 1.32712440018e11  # km³/s²
AU_KM = 149_597_870.7
JD_J2000 = 2_451_545.0

# a [UA], e, i [°], L [°], ϖ [°], Ω [°] à J2000, puis leurs dérives par siècle julien
PLANETS = {
    "Terre": ((1.00000261, 0.01671123, -0.00001531, 100.46457166, 102.93768193, 0.0),
              (0.00000562, -0.00004392, -0.01294668, 35999.37244981, 0.32327364, 0.0)),
    "Mars": ((1.52371034, 0.09339410, 1.84969142, -4.55343205, -23.94362959, 49.55953891),
             (0.00001847, 0.00007882, -0.00813131, 19140.30268499, 0.44441088,
              -0.29257343)),
}


def planet_state(name: str, jd: float) -> tuple[np.ndarray, np.ndarray]:
    """Position [km] et vitesse [km/s] héliocentriques, repère de l'écliptique J2000."""
    base, rate = PLANETS[name]
    T = (jd - JD_J2000) / 36_525.0
    a, e, i, L, varpi, node = (b + r * T for b, r in zip(base, rate, strict=True))
    argp = math.radians(varpi - node)
    M = math.radians((L - varpi) % 360)
    el = OrbitalElements(a * AU_KM, e, math.radians(i), math.radians(node) % (2 * math.pi),
                         argp % (2 * math.pi), mean_to_true(M, e) % (2 * math.pi))
    return to_state(el, MU_SUN)


def _stumpff_c(z: float) -> float:
    if z > 1e-8:
        return (1 - math.cos(math.sqrt(z))) / z
    if z < -1e-8:
        return (math.cosh(math.sqrt(-z)) - 1) / -z
    return 0.5 - z / 24


def _stumpff_s(z: float) -> float:
    if z > 1e-8:
        sz = math.sqrt(z)
        return (sz - math.sin(sz)) / sz**3
    if z < -1e-8:
        sz = math.sqrt(-z)
        return (math.sinh(sz) - sz) / sz**3
    return 1 / 6 - z / 120


def lambert(r1: np.ndarray, r2: np.ndarray, dt: float, mu: float,
            prograde: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """Vitesses au départ et à l'arrivée pour aller de r1 à r2 en dt secondes (moins d'un tour)."""
    r1, r2 = np.asarray(r1, float), np.asarray(r2, float)
    n1, n2 = np.linalg.norm(r1), np.linalg.norm(r2)
    cross_z = np.cross(r1, r2)[2]
    theta = math.acos(np.clip(np.dot(r1, r2) / (n1 * n2), -1, 1))
    if (prograde and cross_z < 0) or (not prograde and cross_z >= 0):
        theta = 2 * math.pi - theta
    A = math.sin(theta) * math.sqrt(n1 * n2 / (1 - math.cos(theta)))

    def y(z: float) -> float:
        return n1 + n2 + A * (z * _stumpff_s(z) - 1) / math.sqrt(_stumpff_c(z))

    def F(z: float) -> float:
        yz = y(z)
        if yz < 0:
            return -dt  # région interdite : traite comme « trop court »
        return (yz / _stumpff_c(z)) ** 1.5 * _stumpff_s(z) + A * math.sqrt(yz) - math.sqrt(mu) * dt

    # bornes : z < (2π)² pour rester à moins d'un tour ; on remonte la borne basse jusqu'à y > 0
    hi = (2 * math.pi) ** 2 - 1e-6
    lo = -4 * math.pi**2
    while y(lo) < 0 or F(lo) > 0:
        lo = (lo + hi) / 2 if y(lo) < 0 else lo * 2
        if lo < -1e6:
            raise ValueError("pas de solution de Lambert pour ces données")
    z = brentq(F, lo, hi, xtol=1e-12, maxiter=200)
    yz = y(z)
    f = 1 - yz / n1
    g = A * math.sqrt(yz / mu)
    gdot = 1 - yz / n2
    v1 = (r2 - f * r1) / g
    v2 = (gdot * r2 - r1) / g
    return v1, v2


def porkchop(departure_jd: np.ndarray, flight_days: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Grilles de C3 au départ [km²/s²] et de vitesse d'arrivée v∞ [km/s] pour Terre -> Mars.

    C3 = |v_départ - v_Terre|² : l'énergie que le lanceur doit fournir.
    v∞ = |v_arrivée - v_Mars| : la vitesse à laquelle on arrive sur Mars.
    """
    c3 = np.full((len(flight_days), len(departure_jd)), np.nan)
    vinf = np.full_like(c3, np.nan)
    for j, jd0 in enumerate(departure_jd):
        re, ve = planet_state("Terre", jd0)
        for i, tof in enumerate(flight_days):
            rm, vm = planet_state("Mars", jd0 + tof)
            try:
                v1, v2 = lambert(re, rm, tof * 86_400, MU_SUN)
            except (ValueError, RuntimeError):
                continue
            c3[i, j] = float(np.sum((v1 - ve) ** 2))
            vinf[i, j] = float(np.linalg.norm(v2 - vm))
    return c3, vinf
