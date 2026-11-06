from datetime import UTC, datetime

import pytest

from orbit_tool import parse_tle, sample_tle
from orbit_tool.tle import TLEError, checksum

L1 = "1 25544U 98067A   18135.61844383  .00002728  00000-0  48567-4 0  9998"
L2 = "2 25544  51.6402 181.0633 0004018  88.8954  22.2246 15.54059185113452"


def test_checksums():
    assert checksum(L1) == 8
    assert checksum(L2) == 2


def test_sample_tle_fields():
    tle = sample_tle()
    assert tle.name == "ISS (ZARYA)"
    assert tle.catalog_number == 25544
    assert tle.inclination_deg == pytest.approx(51.6402)
    assert tle.eccentricity == pytest.approx(0.0004018)
    assert tle.period_minutes == pytest.approx(92.66, abs=0.01)
    assert 6_700 < tle.semi_major_axis_km < 6_800
    assert abs(tle.epoch - datetime(2018, 5, 15, 14, 50, 33, tzinfo=UTC)).total_seconds() < 1


def test_corrupted_line_is_rejected():
    bad = L2[:20] + "9" + L2[21:]
    with pytest.raises(TLEError, match="contrôle"):
        parse_tle(f"ISS\n{L1}\n{bad}")


def test_two_line_format_without_name():
    tles = parse_tle(f"{L1}\n{L2}\n")
    assert tles[0].name == "NORAD 25544"


# --- Téléchargement (réseau simulé) -------------------------------------------

def test_parse_json_response():
    import json

    from orbit_tool.tle import parse_response

    tle = parse_response(json.dumps({"name": "ISS (ZARYA)", "line1": L1, "line2": L2}))
    assert tle.catalog_number == 25544 and tle.name == "ISS (ZARYA)"


def test_fetch_falls_back_to_next_source(monkeypatch):
    import json

    from orbit_tool import tle as mod

    calls = []

    def fake_download(url, timeout):
        calls.append(url)
        if "celestrak" in url:
            raise TimeoutError("timed out")
        return json.dumps({"name": "ISS (ZARYA)", "line1": L1, "line2": L2})

    monkeypatch.setattr(mod, "_download", fake_download)
    tle, source = mod.fetch_tle_any(25544)
    assert tle.catalog_number == 25544
    assert "ivanstanojevic" in source
    assert len(calls) == 2


def test_fetch_reports_every_failure(monkeypatch):
    from orbit_tool import tle as mod

    def boom(url, timeout):
        raise TimeoutError("timed out")

    monkeypatch.setattr(mod, "_download", boom)
    with pytest.raises(TLEError) as err:
        mod.fetch_tle_any(20580)  # Hubble : wheretheiss.at ne couvre que l'ISS
    assert "CelesTrak" in str(err.value) and "wheretheiss" not in str(err.value)


def test_fetch_rejects_wrong_satellite(monkeypatch):
    from orbit_tool import tle as mod

    monkeypatch.setattr(mod, "_download", lambda url, timeout: f"ISS\n{L1}\n{L2}")
    with pytest.raises(TLEError, match="pas 20580"):
        mod.fetch_tle(20580)
