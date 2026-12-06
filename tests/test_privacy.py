from probescope.models import WILDCARD
from probescope.privacy import Anonymizer, is_randomized, sanitize_ssid

DAY = 1_800_000_000.0


def test_device_id_stable_within_day_and_rotates(anon):
    mac = "aa:bb:cc:dd:ee:ff"
    assert anon.device_id(mac, DAY) == anon.device_id(mac.upper(), DAY + 3600)
    assert anon.device_id(mac, DAY) != anon.device_id(mac, DAY + 86400 * 2)


def test_device_id_depends_on_secret_and_hides_mac():
    a = Anonymizer(b"a" * 32).device_id("aa:bb:cc:dd:ee:ff", DAY)
    b = Anonymizer(b"b" * 32).device_id("aa:bb:cc:dd:ee:ff", DAY)
    assert a != b and "aabbcc" not in a and len(a) == 12


def test_randomized_bit():
    assert is_randomized("da:a1:19:00:00:01")
    assert not is_randomized("00:1a:2b:3c:4d:5e")


def test_ssid_modes():
    assert Anonymizer(b"k" * 32, "full").ssid("Home") == "Home"
    assert Anonymizer(b"k" * 32, "none").ssid("Home") is None
    h = Anonymizer(b"k" * 32, "hash").ssid("Home")
    assert h.startswith("ssid#") and "Home" not in h
    assert Anonymizer(b"k" * 32, "full").ssid("") == WILDCARD


def test_sanitize_ssid_strips_controls_and_limits_length():
    assert sanitize_ssid("a\x00b‮c") == "abc"
    assert len(sanitize_ssid("x" * 100).encode()) <= 32
