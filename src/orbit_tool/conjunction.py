"""Rapprochements entre deux satellites (analyse de conjonction).

On propage les deux objets avec SGP4 sur une fenêtre de temps, on cherche les minimums
de distance sur une grille, puis on affine chaque minimum par une recherche bornée.
C'est la première étape de ce que font les opérateurs pour éviter les collisions ;
ils ajoutent ensuite l'incertitude sur les positions pour estimer une probabilité.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import numpy as np
from scipy.optimize import minimize_scalar

from .frames import julian_date, to_datetime
from .tracking import Satellite


@dataclass(frozen=True)
class Approach:
    time: datetime  # instant du plus proche rapprochement (TCA)
    distance_km: float
    relative_speed_km_s: float


def separation(a: Satellite, b: Satellite, jd: np.ndarray) -> np.ndarray:
    ra, _ = a.teme(jd)
    rb, _ = b.teme(jd)
    return np.linalg.norm(ra - rb, axis=1)


def closest_approaches(a: Satellite, b: Satellite, start: datetime, days: float = 3.0,
                       step_s: float = 30.0, top: int = 5) -> list[Approach]:
    """Les ``top`` plus proches rapprochements, triés par distance croissante."""
    jd0 = julian_date(start)
    jd = jd0 + np.arange(0.0, days * 86_400 + step_s, step_s) / 86_400
    d = separation(a, b, jd)
    # minimums locaux de la grille
    idx = np.flatnonzero((d[1:-1] <= d[:-2]) & (d[1:-1] <= d[2:])) + 1
    idx = idx[np.argsort(d[idx])][: max(top * 3, top)]
    found = []
    for k in idx:
        lo = jd[k - 1]
        # recherche en secondes autour du minimum (évite la tolérance relative en jours)
        res = minimize_scalar(lambda s, j0=lo: separation(a, b, np.array([j0 + s / 86_400]))[0],
                              bounds=(0.0, 2 * step_s), method="bounded",
                              options={"xatol": 0.01})
        t = lo + float(res.x) / 86_400
        ra, va = a.teme(t)
        rb, vb = b.teme(t)
        found.append(Approach(to_datetime(t), float(np.linalg.norm(ra - rb)),
                              float(np.linalg.norm(va - vb))))
    found.sort(key=lambda x: x.distance_km)
    unique: list[Approach] = []
    for f in found:  # deux minimums de grille peuvent converger vers le même instant
        if all(abs((f.time - u.time).total_seconds()) > 60 for u in unique):
            unique.append(f)
    return unique[:top]
