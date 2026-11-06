"""Suivi de satellites : propagation SGP4, trace au sol et prédiction des passages."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import numpy as np
from scipy.optimize import brentq, minimize_scalar
from sgp4.api import WGS72, Satrec

from .frames import Observer, ecef_to_geodetic, julian_date, teme_to_ecef, to_datetime
from .tle import TLE


class Satellite:
    """Satellite décrit par un TLE et propagé avec SGP4 (modèle associé aux TLE)."""

    def __init__(self, tle: TLE):
        self.tle = tle
        self.name = tle.name
        self._sat = Satrec.twoline2rv(tle.line1, tle.line2, WGS72)

    def teme(self, jd: np.ndarray | float) -> tuple[np.ndarray, np.ndarray]:
        """Position [km] et vitesse [km/s] dans le repère TEME, formes (N, 3)."""
        jd = np.atleast_1d(np.asarray(jd, float))
        whole = np.floor(jd)
        err, r, v = self._sat.sgp4_array(whole, jd - whole)
        if np.any(err):
            raise RuntimeError(f"erreur SGP4 (code {int(err.max())}) pour {self.name}")
        return r, v

    def ecef(self, jd: np.ndarray | float) -> np.ndarray:
        return teme_to_ecef(self.teme(jd)[0], np.atleast_1d(jd))

    def subpoint(self, jd: np.ndarray | float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Latitude [°], longitude [°] et altitude [km] du point sous le satellite."""
        return ecef_to_geodetic(self.ecef(jd))

    def ground_track(self, start: datetime, minutes: float, step_s: float = 30.0):
        jd0 = julian_date(start)
        jd = jd0 + np.arange(0.0, minutes * 60 + step_s, step_s) / 86_400.0
        lat, lon, alt = self.subpoint(jd)
        return jd, lat, lon, alt

    def elevation(self, observer: Observer, jd: np.ndarray | float) -> np.ndarray:
        return observer.look_angles(self.ecef(jd))[1]


@dataclass(frozen=True)
class Pass:
    rise: datetime
    culmination: datetime
    set: datetime
    max_elevation: float  # °
    rise_azimuth: float  # °
    set_azimuth: float  # °
    visible: bool = False  # satellite éclairé pendant que l'observateur est dans la nuit
    visible_from: datetime | None = None  # début de la portion visible
    visible_until: datetime | None = None

    @property
    def duration_s(self) -> float:
        return (self.set - self.rise).total_seconds()


DARKNESS_SUN_ELEVATION = -6.0  # ° : fin du crépuscule civil, le ciel est assez sombre


def visibility(sat: Satellite, observer: Observer, jd_rise: float, jd_set: float,
               samples: int = 60) -> tuple[bool, datetime | None, datetime | None]:
    """Portion du passage où le satellite est éclairé et l'observateur dans la nuit."""
    from .sun import is_sunlit, sun_elevation, sun_position

    jd = np.linspace(jd_rise, jd_set, samples)
    ok = (is_sunlit(sat.teme(jd)[0], sun_position(jd))
          & (sun_elevation(observer, jd) < DARKNESS_SUN_ELEVATION))
    if not ok.any():
        return False, None, None
    idx = np.flatnonzero(ok)
    return True, to_datetime(jd[idx[0]]), to_datetime(jd[idx[-1]])


def find_passes(sat: Satellite, observer: Observer, start: datetime, hours: float = 24.0,
                min_elevation: float = 10.0, step_s: float = 20.0) -> list[Pass]:
    """Passages au-dessus de ``min_elevation`` entre ``start`` et ``start + hours``.

    Échantillonnage tous les ``step_s`` secondes, puis instants de lever et de coucher
    affinés par bissection (Brent) et culmination par minimisation. Les passages déjà
    commencés au début de la fenêtre, ou pas terminés à la fin, sont ignorés.
    """
    jd0 = julian_date(start)
    jd = jd0 + np.arange(0.0, hours * 3600 + step_s, step_s) / 86_400.0
    above = sat.elevation(observer, jd) - min_elevation

    def f(t: float) -> float:
        return float(sat.elevation(observer, t)[0] - min_elevation)

    tol = 0.1 / 86_400.0  # 0,1 s
    rises = [brentq(f, jd[k], jd[k + 1], xtol=tol)
             for k in np.flatnonzero((above[:-1] < 0) & (above[1:] >= 0))]
    sets = [brentq(f, jd[k], jd[k + 1], xtol=tol)
            for k in np.flatnonzero((above[:-1] >= 0) & (above[1:] < 0))]

    passes = []
    for jr in rises:
        js = next((s for s in sets if s > jr), None)
        if js is None:
            break
        # recherche en secondes depuis le lever : en date julienne (~2,46e6), la tolérance
        # relative de l'optimiseur (√ε*|x| ~ 0,04 jour) dépasserait la durée du passage
        res = minimize_scalar(lambda s, j0=jr: -sat.elevation(observer, j0 + s / 86_400.0)[0],
                              bounds=(0.0, (js - jr) * 86_400.0), method="bounded",
                              options={"xatol": 0.1})
        jc = jr + float(res.x) / 86_400.0
        az, _, _ = observer.look_angles(sat.ecef(np.array([jr, js])))
        passes.append(Pass(to_datetime(jr), to_datetime(jc), to_datetime(js),
                           float(-res.fun), float(az[0]), float(az[1]),
                           *visibility(sat, observer, jr, js)))
    return passes
