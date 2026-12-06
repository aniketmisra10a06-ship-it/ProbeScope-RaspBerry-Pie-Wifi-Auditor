"""Aggregations shared by the charts, the map and the HTML report. Pure functions over DB rows."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from .geo import zone_for_rssi
from .models import WILDCARD


@dataclass
class Session:
    device: str
    sensor: str
    randomized: bool
    first: float
    last: float
    best_rssi: int | None
    frames: int

    @property
    def dwell_min(self) -> float:
        return (self.last - self.first) / 60.0


def sessions(rows: Iterable) -> list[Session]:
    """One session per (sensor, device pseudonym). Pseudonyms rotate daily so sessions never span days."""
    acc: dict[tuple[str, str], Session] = {}
    for r in rows:
        key = (r["sensor"], r["device"])
        s = acc.get(key)
        rssi = r["rssi"]
        if s is None:
            acc[key] = Session(r["device"], r["sensor"], bool(r["randomized"]), r["ts"], r["ts"], rssi, 1)
        else:
            s.first, s.last = min(s.first, r["ts"]), max(s.last, r["ts"])
            s.frames += 1
            if rssi is not None and (s.best_rssi is None or rssi > s.best_rssi):
                s.best_rssi = rssi
    return list(acc.values())


def unique_devices_per_hour(rows: Iterable, by_sensor: bool = False) -> dict:
    buckets: dict = defaultdict(set)
    for r in rows:
        hour = int(r["ts"] // 3600) * 3600
        buckets[(r["sensor"], hour) if by_sensor else hour].add(r["device"])
    return {k: len(v) for k, v in sorted(buckets.items())}


def hour_of_day_profile(rows: Sequence, utc_offset_h: float = 0.0) -> list[float]:
    """Average unique devices per hour-of-day across the days in the data set."""
    per_hour_day: dict[tuple[int, int], set] = defaultdict(set)
    days = set()
    for r in rows:
        t = r["ts"] + utc_offset_h * 3600
        day, hod = int(t // 86400), int(t % 86400 // 3600)
        per_hour_day[(day, hod)].add(r["device"])
        days.add(day)
    n_days = max(len(days), 1)
    return [sum(len(v) for (d, h), v in per_hour_day.items() if h == hod) / n_days for hod in range(24)]


def day_hour_matrix(rows: Sequence, utc_offset_h: float = 0.0):
    """(sorted day indices, 24-column list of unique-device counts per day)."""
    cells: dict[tuple[int, int], set] = defaultdict(set)
    for r in rows:
        t = r["ts"] + utc_offset_h * 3600
        cells[(int(t // 86400), int(t % 86400 // 3600))].add(r["device"])
    days = sorted({d for d, _ in cells})
    return days, [[len(cells.get((d, h), ())) for h in range(24)] for d in days]


def top_ssids(rows: Iterable, n: int = 12) -> list[tuple[str, int]]:
    """Networks ranked by how many distinct devices asked for them (wildcards excluded)."""
    devs: dict[str, set] = defaultdict(set)
    for r in rows:
        ssid = r["ssid"]
        if ssid and ssid != WILDCARD:
            devs[ssid].add(r["device"])
    return sorted(((s, len(d)) for s, d in devs.items()), key=lambda x: (-x[1], x[0]))[:n]


def channel_counts(rows: Iterable) -> Counter:
    return Counter(r["channel"] for r in rows if r["channel"] is not None)


def rssi_values(rows: Iterable) -> list[int]:
    return [r["rssi"] for r in rows if r["rssi"] is not None]


def mac_split(rows: Iterable) -> tuple[int, int]:
    """(randomised devices, static devices) – unique device pseudonyms."""
    seen: dict[str, bool] = {}
    for r in rows:
        seen[(r["sensor"], r["device"]).__str__()] = bool(r["randomized"])
    rnd = sum(seen.values())
    return rnd, len(seen) - rnd


def wildcard_share(rows: Iterable) -> float:
    total = wild = 0
    for r in rows:
        if r["ssid"] is None:
            continue
        total += 1
        wild += r["ssid"] == WILDCARD
    return wild / total if total else 0.0


def zone_counts(sess: Iterable[Session]) -> Counter:
    """Devices per coarse distance zone, using each device's strongest signal."""
    return Counter(zone_for_rssi(s.best_rssi) for s in sess)


def summary(rows: Sequence) -> dict:
    sess = sessions(rows)
    rnd, static = mac_split(rows)
    multi = [s for s in sess if s.frames >= 2]
    return {
        "frames": len(rows),
        "devices": len(sess),
        "sensors": len({r["sensor"] for r in rows}),
        "randomized_devices": rnd,
        "static_devices": static,
        "wildcard_share": wildcard_share(rows),
        "median_dwell_min": _median([s.dwell_min for s in multi]),
        "median_rssi": _median(rssi_values(rows)),
        "first": min((r["ts"] for r in rows), default=None),
        "last": max((r["ts"] for r in rows), default=None),
    }


def _median(values: list) -> float | None:
    if not values:
        return None
    v = sorted(values)
    mid = len(v) // 2
    return float(v[mid]) if len(v) % 2 else (v[mid - 1] + v[mid]) / 2
