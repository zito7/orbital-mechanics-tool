"""Lecture des TLE (Two-Line Elements) et téléchargement depuis CelesTrak."""

from __future__ import annotations

import math
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from importlib import resources

CELESTRAK_URL = "https://celestrak.org/NORAD/elements/gp.php?CATNR={catnr}&FORMAT=TLE"
SAMPLE_ISS_TLE = "iss_2018-05-15.tle"  # TLE réel de l'ISS (15 mai 2018), pour tests hors ligne

SATELLITES = {  # numéros de catalogue NORAD
    "ISS (ZARYA)": 25544,
    "Hubble": 20580,
    "Tiangong (CSS Tianhe)": 48274,
}


class TLEError(ValueError):
    pass


def checksum(line: str) -> int:
    """Somme de contrôle modulo 10 : chiffres + 1 par signe « - » sur les 68 premiers caractères."""
    return sum(int(c) if c.isdigit() else (c == "-") for c in line[:68]) % 10


@dataclass(frozen=True)
class TLE:
    name: str
    line1: str
    line2: str

    def __post_init__(self) -> None:
        for n, line in ((1, self.line1), (2, self.line2)):
            if len(line) < 69 or line[0] != str(n):
                raise TLEError(f"ligne {n} mal formée : {line!r}")
            if checksum(line) != int(line[68]):
                raise TLEError(f"somme de contrôle invalide à la ligne {n}")
        if self.line1[2:7] != self.line2[2:7]:
            raise TLEError("les deux lignes ne décrivent pas le même satellite")

    @property
    def catalog_number(self) -> int:
        return int(self.line1[2:7])

    @property
    def epoch(self) -> datetime:
        yy, day = int(self.line1[18:20]), float(self.line1[20:32])
        year = 2000 + yy if yy < 57 else 1900 + yy
        return datetime(year, 1, 1, tzinfo=UTC) + timedelta(days=day - 1)

    @property
    def inclination_deg(self) -> float:
        return float(self.line2[8:16])

    @property
    def eccentricity(self) -> float:
        return float("0." + self.line2[26:33])

    @property
    def mean_motion(self) -> float:
        """Mouvement moyen [tours/jour]."""
        return float(self.line2[52:63])

    @property
    def period_minutes(self) -> float:
        return 1440.0 / self.mean_motion

    @property
    def semi_major_axis_km(self) -> float:
        from .constants import MU_EARTH

        n = self.mean_motion * 2 * math.pi / 86_400  # rad/s
        return (MU_EARTH / n**2) ** (1 / 3)


def parse_tle(text: str) -> list[TLE]:
    """Lit un texte au format CelesTrak (3 lignes par satellite, ou 2 sans nom)."""
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    out, i = [], 0
    while i < len(lines):
        if lines[i].startswith("1 ") and i + 1 < len(lines) and lines[i + 1].startswith("2 "):
            name, l1, l2 = f"NORAD {lines[i][2:7].strip()}", lines[i], lines[i + 1]
            i += 2
        elif i + 2 < len(lines):
            name, l1, l2 = lines[i].strip(), lines[i + 1], lines[i + 2]
            i += 3
        else:
            raise TLEError("texte TLE incomplet")
        out.append(TLE(name, l1, l2))
    return out


def sample_tle() -> TLE:
    """TLE de l'ISS embarqué dans le paquet (utile hors ligne et dans les tests)."""
    text = resources.files("orbit_tool.data").joinpath(SAMPLE_ISS_TLE).read_text()
    return parse_tle(text)[0]


def fetch_tle(catnr: int, timeout: float = 10.0) -> TLE:
    """Télécharge le TLE le plus récent d'un satellite depuis CelesTrak."""
    req = urllib.request.Request(CELESTRAK_URL.format(catnr=int(catnr)),
                                 headers={"User-Agent": "orbital-mechanics-tool"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        text = resp.read().decode("ascii", errors="replace")
    tles = parse_tle(text)
    if not tles:
        raise TLEError(f"aucun TLE reçu pour le satellite {catnr}")
    return tles[0]
