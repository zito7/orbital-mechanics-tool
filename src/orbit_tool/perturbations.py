"""Perturbation J2 : effets séculaires de l'aplatissement de la Terre.

L'excès de masse à l'équateur fait tourner le plan de l'orbite autour de l'axe
polaire (précession du nœud ascendant) et tourner l'ellipse dans son plan
(rotation du périgée). Taux moyens au premier ordre en J2, avec p = a(1 − e²) :

    dΩ/dt = −(3/2) n J2 (R/p)² cos i
    dω/dt = (3/4) n J2 (R/p)² (5 cos² i − 1)
    dM/dt = n [1 + (3/4) J2 (R/p)² √(1 − e²) (3 cos² i − 1)]
"""

from __future__ import annotations

import math

from .constants import MU_EARTH, R_EARTH
from .elements import OrbitalElements, mean_to_true, true_to_mean

J2 = 1.08262668e-3
TROPICAL_YEAR_S = 365.2421897 * 86_400.0
SUN_SYNC_RATE = 2 * math.pi / TROPICAL_YEAR_S  # rad/s, un tour par an vers l'est
CRITICAL_INCLINATION_DEG = math.degrees(math.acos(math.sqrt(1 / 5)))  # 63,43°


def _factor(a: float, e: float, mu: float = MU_EARTH) -> tuple[float, float]:
    n = math.sqrt(mu / a**3)
    p = a * (1 - e**2)
    return n, J2 * (R_EARTH / p) ** 2


def raan_rate(a: float, e: float, i: float) -> float:
    """Précession du nœud ascendant [rad/s]. Négative (vers l'ouest) pour i < 90°."""
    n, k = _factor(a, e)
    return -1.5 * n * k * math.cos(i)


def argp_rate(a: float, e: float, i: float) -> float:
    """Rotation de l'argument du périgée [rad/s]. Nulle à l'inclinaison critique 63,43°."""
    n, k = _factor(a, e)
    return 0.75 * n * k * (5 * math.cos(i) ** 2 - 1)


def mean_anomaly_rate(a: float, e: float, i: float) -> float:
    n, k = _factor(a, e)
    return n * (1 + 0.75 * k * math.sqrt(1 - e**2) * (3 * math.cos(i) ** 2 - 1))


def sun_synchronous_inclination(a: float, e: float = 0.0) -> float:
    """Inclinaison [rad] pour laquelle le nœud tourne d'un tour par an, comme le Soleil.

    Le plan de l'orbite garde alors la même orientation par rapport au Soleil :
    le satellite repasse au-dessus d'un lieu à la même heure solaire locale.
    """
    n, k = _factor(a, e)
    cos_i = -SUN_SYNC_RATE / (1.5 * n * k)
    if cos_i < -1:
        raise ValueError("orbite trop haute : J2 est trop faible pour être héliosynchrone")
    return math.acos(cos_i)


def propagate_j2(el: OrbitalElements, dt: float) -> OrbitalElements:
    """Propagation à deux corps + dérives séculaires J2 de Ω, ω et M."""
    M = true_to_mean(el.nu, el.e) + mean_anomaly_rate(el.a, el.e, el.i) * dt
    return OrbitalElements(
        el.a, el.e, el.i,
        (el.raan + raan_rate(el.a, el.e, el.i) * dt) % (2 * math.pi),
        (el.argp + argp_rate(el.a, el.e, el.i) * dt) % (2 * math.pi),
        mean_to_true(M, el.e) % (2 * math.pi),
    )


def per_day_deg(rate_rad_s: float) -> float:
    return math.degrees(rate_rad_s) * 86_400.0
