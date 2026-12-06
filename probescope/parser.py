"""Turn a Scapy packet into a RawProbe (or None if it is not a usable probe request)."""

from __future__ import annotations

from scapy.layers.dot11 import Dot11, Dot11Elt, Dot11ProbeReq, RadioTap

from .models import RawProbe
from .privacy import sanitize_ssid

BROADCAST = "ff:ff:ff:ff:ff:ff"


def freq_to_channel(freq_mhz: int | None) -> int | None:
    """2412 MHz → 1 … 2484 → 14, 5180 → 36, 5955+ (6 GHz) → channel number."""
    if not freq_mhz:
        return None
    if freq_mhz == 2484:
        return 14
    if 2412 <= freq_mhz <= 2472:
        return (freq_mhz - 2407) // 5
    if 5000 <= freq_mhz < 5925:
        return (freq_mhz - 5000) // 5
    if 5925 <= freq_mhz <= 7125:
        return (freq_mhz - 5950) // 5
    return None


def _ssid_from_elements(pkt) -> str:
    elt = pkt.getlayer(Dot11Elt)
    for _ in range(64):  # bound the walk – frames are attacker-controlled
        if elt is None:
            break
        if elt.ID == 0:
            return sanitize_ssid(bytes(elt.info or b""))
        elt = elt.payload.getlayer(Dot11Elt)
    return ""


def parse_packet(pkt) -> RawProbe | None:
    if not pkt.haslayer(Dot11ProbeReq) or not pkt.haslayer(Dot11):
        return None
    dot11 = pkt[Dot11]
    src = (dot11.addr2 or "").lower()
    if not src or src == BROADCAST:
        return None

    rssi = channel = None
    if pkt.haslayer(RadioTap):
        rt = pkt[RadioTap]
        raw_rssi = getattr(rt, "dBm_AntSignal", None)
        if isinstance(raw_rssi, int) and -127 <= raw_rssi <= 0:
            rssi = raw_rssi
        channel = freq_to_channel(getattr(rt, "ChannelFrequency", None))

    return RawProbe(ts=float(pkt.time), src_mac=src, ssid=_ssid_from_elements(pkt), rssi=rssi, channel=channel)
