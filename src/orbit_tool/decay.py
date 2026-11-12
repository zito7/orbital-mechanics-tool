"""Pourquoi l'ISS descend : la traînée de la haute atmosphère.

À 400 km, l'air est un milliard de fois moins dense qu'au sol, mais l'ISS y file à
7,7 km/s : ce frottement minuscule la fait descendre de quelques dizaines de mètres
par jour, et il faut rallumer régulièrement des moteurs pour la remonter.

Deux sources :

* la mesure : chaque TLE contient la dérivée du mouvement moyen (ligne 1, colonnes 34 à
  43, divisée par 2). Comme a ∝ n^(-2/3), la perte d'altitude est da/dt = -(2/3) a ṅ / n ;
* le modèle : orbite circulaire freinée par une atmosphère exponentielle par tranches
  (table 8-4 de Vallado), da/dt = -√(μ a) ρ(h) / β, où β = m / (C_D A).

La densité réelle varie d'un facteur 5 à 10 avec l'activité du Soleil. Le modèle est
donc calibré sur la mesure du TLE (β est ajusté pour reproduire la chute observée
aujourd'hui), puis prolongé dans le temps. C'est une estimation, pas une prévision.
"""

from __future__ import annotations

import math

import numpy as np

from .constants import MU_EARTH, R_EARTH
from .tle import TLE

# altitude de base [km], densité de base [kg/m³], échelle de hauteur [km] (Vallado, table 8-4)
EXPONENTIAL_ATMOSPHERE = (
    (150, 2.070e-9, 22.523), (180, 5.464e-10, 29.740), (200, 2.789e-10, 37.105),
    (250, 7.248e-11, 45.546), (300, 2.418e-11, 53.628), (350, 9.518e-12, 53.298),
    (400, 3.725e-12, 58.515), (450, 1.585e-12, 60.828), (500, 6.967e-13, 63.822),
    (600, 1.454e-13, 71.835), (700, 3.614e-14, 88.667), (800, 1.170e-14, 124.64),
)
REENTRY_ALTITUDE_KM = 180.0  # en dessous, la chute devient très rapide


def density(h_km: float) -> float:
    """Densité de l'air [kg/m³] à l'altitude h (modèle exponentiel par tranches)."""
    base = EXPONENTIAL_ATMOSPHERE[0]
    for row in EXPONENTIAL_ATMOSPHERE:
        if h_km >= row[0]:
            base = row
    h0, rho0, H = base
    return rho0 * math.exp(-(h_km - h0) / H)


def mean_motion_derivative(tle: TLE) -> float:
    """ṅ en tours/jour² (le TLE stocke ṅ/2)."""
    return 2.0 * float(tle.line1[33:43])


def measured_decay_km_per_day(tle: TLE) -> float:
    """Variation du demi-grand axe tirée du TLE [km/jour] (négative quand l'orbite baisse)."""
    a = tle.semi_major_axis_km
    return -(2.0 / 3.0) * a * mean_motion_derivative(tle) / tle.mean_motion


def decay_rate_km_per_day(a_km: float, beta: float) -> float:
    """da/dt [km/jour] pour une orbite circulaire, β = m/(C_D A) en kg/m²."""
    rho = density(a_km - R_EARTH)
    a_m = a_km * 1e3
    return -math.sqrt(MU_EARTH * 1e9 * a_m) * rho / beta * 86_400 / 1e3


def calibrated_beta(tle: TLE) -> float:
    """β qui reproduit la chute mesurée aujourd'hui. Infini si l'orbite ne baisse pas."""
    measured = measured_decay_km_per_day(tle)
    if measured >= 0:
        return math.inf
    return decay_rate_km_per_day(tle.semi_major_axis_km, 1.0) / measured


def project_altitude(tle: TLE, days: float = 3 * 365, step_days: float = 1.0
                     ) -> tuple[np.ndarray, np.ndarray]:
    """Altitude [km] jour après jour si personne ne remonte l'orbite. S'arrête à la rentrée."""
    beta = calibrated_beta(tle)
    a = tle.semi_major_axis_km
    t, alt = [0.0], [a - R_EARTH]
    if math.isinf(beta):
        return np.array([0.0, days]), np.array([alt[0], alt[0]])
    while t[-1] < days and alt[-1] > REENTRY_ALTITUDE_KM:
        # Runge-Kutta 2 : la chute accélère à mesure que l'air devient plus dense
        k1 = decay_rate_km_per_day(a, beta)
        k2 = decay_rate_km_per_day(a + 0.5 * step_days * k1, beta)
        a += step_days * k2
        t.append(t[-1] + step_days)
        alt.append(a - R_EARTH)
    return np.array(t), np.array(alt)
