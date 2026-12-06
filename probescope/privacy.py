"""Privacy layer – applied to every frame *before* anything touches the disk.

Design goals
------------
* **No raw MAC addresses are ever stored.**  A MAC is replaced with a truncated HMAC-SHA256 keyed with a
  per-day salt that is itself derived from a secret key kept on the sensor (``0600``).
    - Within one day the same phone gets the same pseudonym → we can count *unique devices* and *dwell time*.
    - Across days the pseudonym changes → no long-term tracking of individuals.
    - Because the key is secret, the 2^48 MAC space cannot be brute-forced back from the stored values
      (a plain SHA-256 of a MAC *can* be reversed in minutes).
* **SSID handling is configurable** (``full`` | ``hash`` | ``none``) because the list of networks a phone probes for
  can reveal where its owner lives or works.
* The locally-administered bit is kept as a boolean so the share of MAC-randomising devices can be charted.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import stat
import time
from datetime import datetime, timezone
from pathlib import Path

from .models import WILDCARD

SSID_MODES = ("full", "hash", "none")
_MAC_RE = re.compile(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5}$")
_CTRL = re.compile("[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]")


def load_or_create_secret(path: Path) -> bytes:
    """Read the sensor's secret key, creating a fresh random one (0600) on first use."""
    path = Path(path)
    if path.exists():
        data = path.read_bytes()
        if len(data) >= 32:
            return data
    path.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_bytes(32)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, stat.S_IRUSR | stat.S_IWUSR)
    with os.fdopen(fd, "wb") as fh:
        fh.write(key)
    return key


def day_key(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")


class Anonymizer:
    def __init__(self, secret: bytes, ssid_mode: str = "full"):
        if ssid_mode not in SSID_MODES:
            raise ValueError(f"ssid_mode must be one of {SSID_MODES}")
        self._secret = secret
        self.ssid_mode = ssid_mode
        self._salt_cache: dict[str, bytes] = {}

    def _salt(self, day: str) -> bytes:
        salt = self._salt_cache.get(day)
        if salt is None:
            salt = hmac.new(self._secret, f"day:{day}".encode(), hashlib.sha256).digest()
            if len(self._salt_cache) > 4:  # only a couple of days are ever live
                self._salt_cache.clear()
            self._salt_cache[day] = salt
        return salt

    def device_id(self, mac: str, ts: float | None = None) -> str:
        mac = normalize_mac(mac)
        salt = self._salt(day_key(ts if ts is not None else time.time()))
        return hmac.new(salt, mac.encode(), hashlib.sha256).hexdigest()[:12]

    def ssid(self, ssid: str) -> str | None:
        ssid = sanitize_ssid(ssid)
        if not ssid:
            return WILDCARD
        if self.ssid_mode == "none":
            return None
        if self.ssid_mode == "hash":
            h = hmac.new(self._secret, b"ssid:" + ssid.encode(), hashlib.sha256).hexdigest()[:10]
            return f"ssid#{h}"
        return ssid


def normalize_mac(mac: str) -> str:
    m = mac.strip().lower().replace("-", ":")
    if not _MAC_RE.match(m):
        raise ValueError("invalid MAC address")
    return m


def is_randomized(mac: str) -> bool:
    """Locally-administered bit (bit 1 of the first octet) – set by phones that randomise their MAC."""
    return bool(int(normalize_mac(mac).split(":")[0], 16) & 0x02)


def sanitize_ssid(raw: str | bytes, max_len: int = 32) -> str:
    """SSIDs are attacker-controlled text: strip control/bidi characters and cap the length."""
    if isinstance(raw, bytes):
        raw = raw[:max_len].decode("utf-8", "replace")
    raw = _CTRL.sub("", raw).strip()
    return raw[:max_len]
