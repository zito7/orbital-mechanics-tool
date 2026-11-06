"""Temps et changements de repère : TEME -> terrestre (ECEF) -> géodésique / topocentrique.

Simplifications : UT1 ~ UTC (écart < 0,9 s) et mouvement du pôle négligé. L'erreur
qui en résulte sur la position au sol est de l'ordre de quelques centaines de mètres.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np

from .constants import E2_EARTH, R_EARTH

JD_UNIX_EPOCH = 2_440_587.5
JD_J2000 = 2_451_545.0


def julian_date(t: datetime) -> float:
    """Date julienne d'un datetime (UTC si aucun fuseau n'est donné)."""
    if t.tzinfo is None:
        t = t.replace(tzinfo=UTC)
    return t.timestamp() / 86_400.0 + JD_UNIX_EPOCH


def to_datetime(jd: float) -> datetime:
    return datetime.fromtimestamp((jd - JD_UNIX_EPOCH) * 86_400.0, tz=UTC)


def gmst(jd: np.ndarray | float) -> np.ndarray:
    """Temps sidéral moyen de Greenwich [rad], modèle IAU-82 (utilisé avec SGP4/TEME)."""
    T = (np.asarray(jd, float) - JD_J2000) / 36_525.0
    seconds = (67_310.54841 + (876_600.0 * 3_600 + 8_640_184.812866) * T
               + 0.093104 * T**2 - 6.2e-6 * T**3)
    return np.radians((seconds % 86_400.0) / 240.0)


def teme_to_ecef(r_teme: np.ndarray, jd: np.ndarray | float) -> np.ndarray:
    """Rotation de -GMST autour de l'axe z. r_teme : (N, 3) ou (3,)."""
    r = np.atleast_2d(r_teme)
    th = np.broadcast_to(gmst(jd), (r.shape[0],))
    c, s = np.cos(th), np.sin(th)
    out = np.column_stack([c * r[:, 0] + s * r[:, 1], -s * r[:, 0] + c * r[:, 1], r[:, 2]])
    return out if np.ndim(r_teme) == 2 else out[0]


def ecef_to_geodetic(r_ecef: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """ECEF [km] -> latitude, longitude [°] et altitude [km] sur l'ellipsoïde WGS-84."""
    r = np.atleast_2d(r_ecef)
    x, y, z = r[:, 0], r[:, 1], r[:, 2]
    lon = np.arctan2(y, x)
    p = np.hypot(x, y)
    lat = np.arctan2(z, p * (1 - E2_EARTH))
    for _ in range(6):  # itération à point fixe, converge en quelques pas
        N = R_EARTH / np.sqrt(1 - E2_EARTH * np.sin(lat) ** 2)
        lat = np.arctan2(z + E2_EARTH * N * np.sin(lat), p)
    N = R_EARTH / np.sqrt(1 - E2_EARTH * np.sin(lat) ** 2)
    alt = p / np.cos(lat) - N
    return np.degrees(lat), np.degrees(lon), alt


@dataclass(frozen=True)
class Observer:
    name: str
    lat_deg: float
    lon_deg: float
    alt_km: float = 0.0

    @property
    def ecef(self) -> np.ndarray:
        lat, lon = math.radians(self.lat_deg), math.radians(self.lon_deg)
        N = R_EARTH / math.sqrt(1 - E2_EARTH * math.sin(lat) ** 2)
        return np.array([
            (N + self.alt_km) * math.cos(lat) * math.cos(lon),
            (N + self.alt_km) * math.cos(lat) * math.sin(lon),
            (N * (1 - E2_EARTH) + self.alt_km) * math.sin(lat),
        ])

    def look_angles(self, r_ecef: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Azimut [°, depuis le nord vers l'est], élévation [°] et distance [km] vers r_ecef."""
        lat, lon = math.radians(self.lat_deg), math.radians(self.lon_deg)
        east = np.array([-math.sin(lon), math.cos(lon), 0.0])
        north = np.array([-math.sin(lat) * math.cos(lon), -math.sin(lat) * math.sin(lon),
                          math.cos(lat)])
        up = np.array([math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon),
                       math.sin(lat)])
        rho = np.atleast_2d(r_ecef) - self.ecef
        dist = np.linalg.norm(rho, axis=1)
        el = np.degrees(np.arcsin(rho @ up / dist))
        az = np.degrees(np.arctan2(rho @ east, rho @ north)) % 360.0
        return az, el, dist


MONTREAL = Observer("Montréal", 45.5017, -73.5673, 0.03)
