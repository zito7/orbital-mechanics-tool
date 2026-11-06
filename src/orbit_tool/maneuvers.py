"""Manœuvres impulsionnelles entre orbites circulaires coplanaires ou inclinées."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .constants import MU_EARTH
from .elements import vis_viva


@dataclass(frozen=True)
class Transfer:
    name: str
    burns: tuple[float, ...]  # Δv de chaque impulsion [km/s]
    time_of_flight: float  # s
    semi_major_axes: tuple[float, ...]  # demi-grands axes des orbites de transfert [km]

    @property
    def total_dv(self) -> float:
        return sum(self.burns)


def circular_speed(r: float, mu: float = MU_EARTH) -> float:
    return math.sqrt(mu / r)


def hohmann(r1: float, r2: float, mu: float = MU_EARTH) -> Transfer:
    """Transfert de Hohmann entre deux orbites circulaires coplanaires de rayons r1 et r2.

    Ellipse de transfert : a_t = (r1 + r2) / 2, tangente aux deux orbites.
    """
    a_t = (r1 + r2) / 2
    dv1 = abs(vis_viva(r1, a_t, mu) - circular_speed(r1, mu))
    dv2 = abs(circular_speed(r2, mu) - vis_viva(r2, a_t, mu))
    tof = math.pi * math.sqrt(a_t**3 / mu)
    return Transfer("Hohmann", (dv1, dv2), tof, (a_t,))


def bielliptic(r1: float, r2: float, rb: float, mu: float = MU_EARTH) -> Transfer:
    """Transfert bi-elliptique : montée jusqu'à rb, puis descente vers r2 (rb >= max(r1, r2))."""
    if rb < max(r1, r2):
        raise ValueError("le rayon intermédiaire rb doit être >= max(r1, r2)")
    a1, a2 = (r1 + rb) / 2, (r2 + rb) / 2
    dv1 = abs(vis_viva(r1, a1, mu) - circular_speed(r1, mu))
    dv2 = abs(vis_viva(rb, a2, mu) - vis_viva(rb, a1, mu))
    dv3 = abs(vis_viva(r2, a2, mu) - circular_speed(r2, mu))
    tof = math.pi * (math.sqrt(a1**3 / mu) + math.sqrt(a2**3 / mu))
    return Transfer("bi-elliptique", (dv1, dv2, dv3), tof, (a1, a2))


def plane_change(v: float, delta_i: float) -> float:
    """Changement de plan pur à vitesse constante : Δv = 2 v sin(Δi/2)."""
    return 2 * v * math.sin(abs(delta_i) / 2)


def combined_burn(v1: float, v2: float, delta_i: float) -> float:
    """Impulsion qui change la vitesse de v1 à v2 et le plan de Δi (loi des cosinus)."""
    return math.sqrt(v1**2 + v2**2 - 2 * v1 * v2 * math.cos(delta_i))


def hohmann_with_plane_change(r1: float, r2: float, delta_i: float,
                              mu: float = MU_EARTH) -> Transfer:
    """Hohmann avec tout le changement de plan à l'apogée, là où la vitesse est la plus faible.

    Cas typique : orbite de parking inclinée à la latitude du pas de tir -> orbite géostationnaire.
    """
    a_t = (r1 + r2) / 2
    dv1 = abs(vis_viva(r1, a_t, mu) - circular_speed(r1, mu))
    dv2 = combined_burn(vis_viva(r2, a_t, mu), circular_speed(r2, mu), delta_i)
    tof = math.pi * math.sqrt(a_t**3 / mu)
    return Transfer("Hohmann + changement de plan", (dv1, dv2), tof, (a_t,))
