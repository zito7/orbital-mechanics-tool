"""Position du Soleil comparée à des valeurs d'éphémérides connues, et géométrie de l'ombre."""

from datetime import UTC, datetime

import numpy as np
import pytest

from orbit_tool import MONTREAL, Satellite, find_passes, sample_tle
from orbit_tool.constants import R_EARTH
from orbit_tool.frames import julian_date
from orbit_tool.sun import AU_KM, is_sunlit, sun_elevation, sun_position


def declination_and_ra(t: datetime) -> tuple[float, float, float]:
    r = sun_position(julian_date(t))[0]
    d = np.linalg.norm(r)
    return (np.degrees(np.arcsin(r[2] / d)), np.degrees(np.arctan2(r[1], r[0])) % 360, d / AU_KM)


def test_equinox_and_solstice_2024():
    """Équinoxe : 20 mars 2024 03:06 UTC ; solstice : 20 juin 2024 20:51 UTC."""
    dec, ra, _ = declination_and_ra(datetime(2024, 3, 20, 3, 6, tzinfo=UTC))
    assert dec == pytest.approx(0.0, abs=0.02)
    assert min(ra, 360 - ra) < 0.05
    dec, ra, _ = declination_and_ra(datetime(2024, 6, 20, 20, 51, tzinfo=UTC))
    assert dec == pytest.approx(23.44, abs=0.02)
    assert ra == pytest.approx(90.0, abs=0.05)


def test_earth_sun_distance_perihelion_aphelion():
    """Périhélie début janvier (~0,983 UA), aphélie début juillet (~1,017 UA)."""
    assert declination_and_ra(datetime(2024, 1, 3, tzinfo=UTC))[2] == pytest.approx(0.9833,
                                                                                    abs=5e-4)
    assert declination_and_ra(datetime(2024, 7, 5, tzinfo=UTC))[2] == pytest.approx(1.0167,
                                                                                   abs=5e-4)


def test_cylindrical_shadow():
    sun = np.array([[AU_KM, 0.0, 0.0]] * 4)
    sats = np.array([
        [R_EARTH + 400, 0, 0],  # entre la Terre et le Soleil : éclairé
        [-(R_EARTH + 400), 0, 0],  # derrière la Terre : ombre
        [-(R_EARTH + 400), R_EARTH + 100, 0],  # derrière mais hors du cylindre : éclairé
        [0, R_EARTH + 400, 0],  # au terminateur : éclairé
    ])
    assert is_sunlit(sats, sun).tolist() == [True, False, True, True]


def test_sun_is_up_at_noon_and_down_at_midnight_in_montreal():
    noon = julian_date(datetime(2024, 6, 21, 17, 0, tzinfo=UTC))  # ~13 h à Montréal
    midnight = julian_date(datetime(2024, 6, 22, 4, 30, tzinfo=UTC))
    assert sun_elevation(MONTREAL, noon)[0] > 60  # 90 - 45,5 + 23,4 ~ 68°
    assert sun_elevation(MONTREAL, midnight)[0] < -15


def test_visible_passes_are_flagged_consistently():
    passes = find_passes(Satellite(sample_tle()), MONTREAL,
                         datetime(2018, 5, 15, 12, tzinfo=UTC), hours=48)
    visible = [p for p in passes if p.visible]
    assert visible and len(visible) < len(passes)
    for p in visible:
        assert p.rise <= p.visible_from <= p.visible_until <= p.set
        # pendant la portion visible, il fait nuit à Montréal
        assert sun_elevation(MONTREAL, julian_date(p.visible_from))[0] < -6
