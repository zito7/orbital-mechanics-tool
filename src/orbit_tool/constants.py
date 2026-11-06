"""Constantes terrestres (WGS-84 et valeurs usuelles en astrodynamique). Unités : km, s."""

MU_EARTH = 398_600.4418  # km³/s², paramètre gravitationnel
R_EARTH = 6_378.137  # km, rayon équatorial WGS-84
F_EARTH = 1 / 298.257223563  # aplatissement WGS-84
E2_EARTH = F_EARTH * (2 - F_EARTH)  # excentricité au carré de l'ellipsoïde
OMEGA_EARTH = 7.2921159e-5  # rad/s, rotation sidérale
R_GEO = 42_164.0  # km, rayon de l'orbite géostationnaire
