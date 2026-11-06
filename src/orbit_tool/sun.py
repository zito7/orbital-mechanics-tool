"""Position du Soleil et éclairage des satellites.

Algorithme basse précision de l'Astronomical Almanac (repris par Vallado,
*Fundamentals of Astrodynamics and Applications*, algorithme 29) : environ 0,01°
de 1950 à 2050, largement suffisant pour décider si un satellite est visible.
"""

from __future__ import annotations

import numpy as np

from .constants import R_EARTH
from .frames import JD_J2000, Observer, teme_to_ecef

AU_KM = 149_597_870.7


def sun_position(jd: np.ndarray | float) -> np.ndarray:
    """Vecteur Terre -> Soleil [km] dans un repère équatorial inertiel (~ TEME), forme (N, 3)."""
    T = (np.atleast_1d(np.asarray(jd, float)) - JD_J2000) / 36_525.0
    mean_lon = np.radians(280.460 + 36_000.771 * T)
    M = np.radians(357.5291092 + 35_999.05034 * T)  # anomalie moyenne
    ecl_lon = mean_lon + np.radians(1.914666471 * np.sin(M) + 0.019994643 * np.sin(2 * M))
    dist = AU_KM * (1.000140612 - 0.016708617 * np.cos(M) - 0.000139589 * np.cos(2 * M))
    obliquity = np.radians(23.439291 - 0.0130042 * T)
    return dist[:, None] * np.column_stack([
        np.cos(ecl_lon),
        np.cos(obliquity) * np.sin(ecl_lon),
        np.sin(obliquity) * np.sin(ecl_lon),
    ])


def is_sunlit(r_sat: np.ndarray, r_sun: np.ndarray) -> np.ndarray:
    """Modèle d'ombre cylindrique : le satellite est à l'ombre s'il est derrière la Terre
    (côté opposé au Soleil) et à moins d'un rayon terrestre de l'axe Terre-Soleil."""
    r_sat, r_sun = np.atleast_2d(r_sat), np.atleast_2d(r_sun)
    s_hat = r_sun / np.linalg.norm(r_sun, axis=1, keepdims=True)
    along = np.sum(r_sat * s_hat, axis=1)
    perp = np.linalg.norm(r_sat - along[:, None] * s_hat, axis=1)
    return (along > 0) | (perp > R_EARTH)


def sun_elevation(observer: Observer, jd: np.ndarray | float) -> np.ndarray:
    """Élévation du Soleil [°] vue par l'observateur."""
    return observer.look_angles(teme_to_ecef(sun_position(jd), np.atleast_1d(jd)))[1]
