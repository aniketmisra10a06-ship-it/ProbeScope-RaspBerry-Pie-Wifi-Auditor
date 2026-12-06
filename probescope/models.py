from __future__ import annotations

from dataclasses import dataclass

WILDCARD = "<wildcard>"  # broadcast probe request: the device asks "any network here?" without naming one


@dataclass(frozen=True)
class RawProbe:
    """What the radio heard, before any privacy processing. Never persisted."""

    ts: float  # unix time (UTC)
    src_mac: str  # transmitter address (may be a randomised, locally-administered MAC)
    ssid: str  # "" for wildcard probes
    rssi: int | None  # dBm at the sensor's antenna
    channel: int | None


@dataclass(frozen=True)
class Probe:
    """A privacy-processed observation – the only thing that is stored."""

    ts: float
    device: str  # salted HMAC of the MAC, rotates daily (not linkable across days)
    randomized: bool  # True if the MAC had the locally-administered bit set
    ssid: str | None  # WILDCARD, the SSID, an SSID hash, or None depending on --ssid-mode
    rssi: int | None
    channel: int | None
    sensor: str
    lat: float | None = None
    lon: float | None = None
