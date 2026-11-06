"""Validation croisée avec skyfield, une bibliothèque de référence indépendante."""

from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from orbit_tool import MONTREAL, Satellite, find_passes, sample_tle
from orbit_tool.frames import julian_date

skyfield = pytest.importorskip("skyfield.api")

TLE = sample_tle()
START = datetime(2018, 5, 15, 12, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def ts():
    return skyfield.load.timescale(builtin=True)


@pytest.fixture(scope="module")
def sky_sat(ts):
    return skyfield.EarthSatellite(TLE.line1, TLE.line2, TLE.name, ts)


def test_subpoint_matches_skyfield(ts, sky_sat):
    times = [START + timedelta(minutes=m) for m in range(0, 24 * 60, 37)]
    lat, lon, alt = Satellite(TLE).subpoint(np.array([julian_date(t) for t in times]))
    sky = skyfield.wgs84.subpoint_of(sky_sat.at(ts.from_datetimes(times)))
    sky_alt = skyfield.wgs84.height_of(sky_sat.at(ts.from_datetimes(times))).km
    dlon = (lon - sky.longitude.degrees + 180) % 360 - 180
    assert np.max(np.abs(lat - sky.latitude.degrees)) < 0.02
    assert np.max(np.abs(dlon)) < 0.02
    assert np.max(np.abs(alt - sky_alt)) < 0.1


def test_iss_altitude_is_plausible():
    _, _, _, alt = Satellite(TLE).ground_track(START, 180)
    assert 390 < alt.min() < alt.max() < 430


def test_passes_over_montreal_match_skyfield(ts, sky_sat):
    ours = find_passes(Satellite(TLE), MONTREAL, START, hours=48, min_elevation=10)
    observer = skyfield.wgs84.latlon(MONTREAL.lat_deg, MONTREAL.lon_deg,
                                     elevation_m=MONTREAL.alt_km * 1000)
    t, events = sky_sat.find_events(observer, ts.from_datetime(START),
                                    ts.from_datetime(START + timedelta(hours=48)),
                                    altitude_degrees=10)
    times = t.utc_datetime()
    by_kind = {k: [(times[j], t[j]) for j in range(len(events)) if events[j] == k]
               for k in (0, 1, 2)}
    assert len(ours) >= 3

    def nearest(kind, when):
        return min(by_kind[kind], key=lambda e: abs((e[0] - when).total_seconds()))

    for p in ours:
        rise, (cul_time, cul_t), set_ = (nearest(0, p.rise)[0], nearest(1, p.culmination),
                                         nearest(2, p.set)[0])
        assert abs((rise - p.rise).total_seconds()) < 5
        assert abs((set_ - p.set).total_seconds()) < 5
        # au sommet, l'élévation varie très peu : on compare l'élévation plutôt que l'instant
        sky_max = (sky_sat - observer).at(cul_t).altaz()[0].degrees
        assert p.max_elevation == pytest.approx(sky_max, abs=0.05)
        assert abs((cul_time - p.culmination).total_seconds()) < 30
        assert 0 < p.duration_s < 15 * 60
