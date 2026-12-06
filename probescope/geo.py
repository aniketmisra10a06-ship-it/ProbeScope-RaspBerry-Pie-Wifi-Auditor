"""Signal-strength helpers.

RSSI → distance with the log-distance path-loss model is **very rough** (walls, bodies, antenna orientation and
each phone's transmit power all matter – expect ±50 % or worse).  ProbeScope therefore only uses it to sort
observations into coarse *zones* (near / mid / far) and never to locate an individual device.
"""

from __future__ import annotations

REF_RSSI_1M = -40.0  # typical phone @ 1 m
PATH_LOSS_EXP = 2.7  # indoor / mixed environment (2.0 = free space)

ZONES = (  # (name, upper bound in metres, colour)
    ("near", 5.0, "#00e5a8"),
    ("mid", 15.0, "#ffb000"),
    ("far", 40.0, "#ff4d6d"),
)


def rssi_to_distance_m(rssi: float, ref: float = REF_RSSI_1M, n: float = PATH_LOSS_EXP) -> float:
    return 10 ** ((ref - rssi) / (10 * n))


def zone_for_rssi(rssi: float | None) -> str:
    if rssi is None:
        return "far"
    d = rssi_to_distance_m(rssi)
    for name, upper, _ in ZONES:
        if d <= upper:
            return name
    return "far"
