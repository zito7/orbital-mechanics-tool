"""Outil de mécanique orbitale : éléments orbitaux, manœuvres, suivi de satellites."""

from .elements import OrbitalElements, from_state, orbital_period, propagate, to_state
from .frames import MONTREAL, Observer
from .maneuvers import Transfer, bielliptic, hohmann, hohmann_with_plane_change
from .tle import TLE, fetch_tle, fetch_tle_any, parse_tle, sample_tle
from .tracking import Pass, Satellite, find_passes

__all__ = [
    "MONTREAL",
    "TLE",
    "Observer",
    "OrbitalElements",
    "Pass",
    "Satellite",
    "Transfer",
    "bielliptic",
    "fetch_tle",
    "fetch_tle_any",
    "find_passes",
    "from_state",
    "hohmann",
    "hohmann_with_plane_change",
    "orbital_period",
    "parse_tle",
    "propagate",
    "sample_tle",
    "to_state",
]
__version__ = "0.1.0"
