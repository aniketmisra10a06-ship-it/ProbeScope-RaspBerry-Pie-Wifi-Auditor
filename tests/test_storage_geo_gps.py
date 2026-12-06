import csv
import time

import pytest

from probescope.geo import rssi_to_distance_m, zone_for_rssi
from probescope.gps import StaticLocation, parse_tpv
from probescope.models import Probe
from probescope.monitor import MonitorError, parse_channels, validate_iface
from probescope.storage import csv_safe, export_csv, parse_duration


def _p(ts, ssid="x"):
    return Probe(ts, "dev", True, ssid, -60, 6, "s1", 1.0, 2.0)


def test_parse_duration():
    assert parse_duration("90m") == 5400 and parse_duration("7d") == 604800
    with pytest.raises(ValueError):
        parse_duration("soon")


def test_purge_and_summary(store):
    now = time.time()
    store.insert_many([_p(now - 10 * 86400), _p(now)])
    assert store.purge_older_than(5) == 1
    assert len(store.query()) == 1
    assert store.purge_all() == 1


def test_csv_injection_guard(store, tmp_path):
    store.insert_many([_p(1.0, '=HYPERLINK("http://x")')])
    out = tmp_path / "o.csv"
    export_csv(store, out)
    ssid = list(csv.DictReader(open(out)))[0]["ssid"]
    assert ssid.startswith("'")
    assert csv_safe("+1") == "'+1" and csv_safe("ok") == "ok"


def test_zones_monotonic():
    assert zone_for_rssi(-45) == "near" and zone_for_rssi(-65) == "mid" and zone_for_rssi(-80) == "far"
    assert rssi_to_distance_m(-40) == pytest.approx(1.0)
    assert rssi_to_distance_m(-80) > rssi_to_distance_m(-60)


def test_parse_tpv():
    assert parse_tpv('{"class":"TPV","mode":3,"lat":12.5,"lon":77.5}') == (12.5, 77.5)
    assert parse_tpv('{"class":"TPV","mode":1}') is None
    assert parse_tpv("garbage") is None


def test_static_location_validates():
    assert StaticLocation(1, 2).get() == (1, 2)
    with pytest.raises(ValueError):
        StaticLocation(200, 0)


def test_iface_and_channels():
    assert validate_iface("wlan1") == "wlan1"
    for bad in ("wlan0; rm -rf /", "", "a" * 20):
        with pytest.raises(MonitorError):
            validate_iface(bad)
    assert parse_channels("1,6,11") == [1, 6, 11]
    with pytest.raises(ValueError):
        parse_channels("999")
