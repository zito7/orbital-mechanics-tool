"""Éléments orbitaux classiques, conversions avec les vecteurs d'état, propagation képlérienne.

Convention : angles en radians, distances en km, vitesses en km/s.
Orbites elliptiques uniquement (0 <= e < 1).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .constants import MU_EARTH

_EPS = 1e-11


@dataclass(frozen=True)
class OrbitalElements:
    a: float  # demi-grand axe [km]
    e: float  # excentricité
    i: float  # inclinaison [rad]
    raan: float  # longitude du nœud ascendant Ω [rad]
    argp: float  # argument du périgée ω [rad]
    nu: float  # anomalie vraie ν [rad]

    def __post_init__(self) -> None:
        if self.a <= 0 or not 0 <= self.e < 1:
            raise ValueError("seules les orbites elliptiques (a > 0, 0 <= e < 1) sont gérées")

    @property
    def period(self) -> float:
        return orbital_period(self.a)

    @property
    def perigee_radius(self) -> float:
        return self.a * (1 - self.e)

    @property
    def apogee_radius(self) -> float:
        return self.a * (1 + self.e)


def orbital_period(a: float, mu: float = MU_EARTH) -> float:
    """Troisième loi de Kepler : T = 2π √(a³/μ)."""
    return 2 * math.pi * math.sqrt(a**3 / mu)


def vis_viva(r: float, a: float, mu: float = MU_EARTH) -> float:
    """Vitesse sur une orbite de demi-grand axe a, à la distance r : v² = μ (2/r - 1/a)."""
    return math.sqrt(mu * (2 / r - 1 / a))


def from_state(r: np.ndarray, v: np.ndarray, mu: float = MU_EARTH) -> OrbitalElements:
    """Vecteurs position/vitesse (repère inertiel) -> éléments orbitaux."""
    r, v = np.asarray(r, float), np.asarray(v, float)
    rn, vn = np.linalg.norm(r), np.linalg.norm(v)
    h = np.cross(r, v)
    hn = np.linalg.norm(h)
    n = np.cross([0.0, 0.0, 1.0], h)  # ligne des nœuds
    nn = np.linalg.norm(n)
    e_vec = ((vn**2 - mu / rn) * r - np.dot(r, v) * v) / mu
    e = float(np.linalg.norm(e_vec))
    a = 1 / (2 / rn - vn**2 / mu)
    i = math.acos(np.clip(h[2] / hn, -1, 1))

    equatorial, circular = nn < _EPS * hn, e < 1e-10
    raan = 0.0 if equatorial else math.atan2(n[1], n[0]) % (2 * math.pi)

    if circular:
        # argument du périgée indéfini : ω = 0, ν mesuré depuis le nœud (ou l'axe x)
        argp = 0.0
        ref = np.array([1.0, 0.0, 0.0]) if equatorial else n / nn
        cos_u = np.dot(ref, r) / rn
        sin_u = np.dot(np.cross(ref, r), h) / (rn * hn)
        nu = math.atan2(sin_u, cos_u) % (2 * math.pi)
    else:
        if equatorial:
            argp = math.atan2(e_vec[1], e_vec[0]) % (2 * math.pi)
            if h[2] < 0:
                argp = (2 * math.pi - argp) % (2 * math.pi)
        else:
            argp = math.acos(np.clip(np.dot(n, e_vec) / (nn * e), -1, 1))
            if e_vec[2] < 0:
                argp = 2 * math.pi - argp
        nu = math.acos(np.clip(np.dot(e_vec, r) / (e * rn), -1, 1))
        if np.dot(r, v) < 0:
            nu = 2 * math.pi - nu
    return OrbitalElements(float(a), e, i, raan, argp, nu)


def _rotation_perifocal_to_inertial(i: float, raan: float, argp: float) -> np.ndarray:
    cO, sO, ci, si, cw, sw = (math.cos(raan), math.sin(raan), math.cos(i), math.sin(i),
                              math.cos(argp), math.sin(argp))
    return np.array([
        [cO * cw - sO * sw * ci, -cO * sw - sO * cw * ci, sO * si],
        [sO * cw + cO * sw * ci, -sO * sw + cO * cw * ci, -cO * si],
        [sw * si, cw * si, ci],
    ])


def to_state(el: OrbitalElements, mu: float = MU_EARTH) -> tuple[np.ndarray, np.ndarray]:
    """Éléments orbitaux -> vecteurs position/vitesse (repère inertiel)."""
    p = el.a * (1 - el.e**2)
    r_pf = p / (1 + el.e * math.cos(el.nu)) * np.array([math.cos(el.nu), math.sin(el.nu), 0.0])
    v_pf = math.sqrt(mu / p) * np.array([-math.sin(el.nu), el.e + math.cos(el.nu), 0.0])
    rot = _rotation_perifocal_to_inertial(el.i, el.raan, el.argp)
    return rot @ r_pf, rot @ v_pf


def solve_kepler(M: float, e: float, tol: float = 1e-13) -> float:
    """Résout M = E - e sin E par la méthode de Newton ; retourne l'anomalie excentrique E."""
    M = M % (2 * math.pi)
    E = M if e < 0.8 else math.pi
    for _ in range(50):
        dE = (E - e * math.sin(E) - M) / (1 - e * math.cos(E))
        E -= dE
        if abs(dE) < tol:
            return E
    raise RuntimeError("l'équation de Kepler n'a pas convergé")


def true_to_mean(nu: float, e: float) -> float:
    E = 2 * math.atan2(math.sqrt(1 - e) * math.sin(nu / 2), math.sqrt(1 + e) * math.cos(nu / 2))
    return (E - e * math.sin(E)) % (2 * math.pi)


def mean_to_true(M: float, e: float) -> float:
    E = solve_kepler(M, e)
    return 2 * math.atan2(math.sqrt(1 + e) * math.sin(E / 2), math.sqrt(1 - e) * math.cos(E / 2))


def propagate(el: OrbitalElements, dt: float, mu: float = MU_EARTH) -> OrbitalElements:
    """Propagation à deux corps : seule l'anomalie change, M(t) = M₀ + n*Δt."""
    n = math.sqrt(mu / el.a**3)
    M = true_to_mean(el.nu, el.e) + n * dt
    nu = mean_to_true(M, el.e) % (2 * math.pi)
    return OrbitalElements(el.a, el.e, el.i, el.raan, el.argp, nu)
