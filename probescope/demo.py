"""Synthetic demo data – 100 % fictional devices, networks and places.

It feeds the *real* pipeline (anonymiser → SQLite), so charts, maps and tests exercise the same code paths as a live
capture.  Nothing here is derived from real people.
"""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass
from pathlib import Path

from .capture import Pipeline
from .models import RawProbe
from .privacy import Anonymizer
from .storage import Store

DEMO_SECRET = b"probescope-demo-secret-0123456789"  # demo only; real sensors generate their own key

# (sensor id, label, lat, lon, devices/day, median dwell minutes, hourly profile peaks)
SITES = [
    ("demo-cafe", "Demo Café", 12.97160, 77.59460, 260, 25, ((8.5, 1.6, 1.0), (13.0, 1.4, 0.9), (17.5, 1.8, 0.7))),
    ("demo-station", "Demo Station", 12.97790, 77.60030, 520, 6, ((8.0, 1.2, 1.2), (18.5, 1.6, 1.3))),
    ("demo-library", "Demo Library", 12.96620, 77.58980, 140, 90, ((11.0, 2.0, 1.0), (15.0, 2.0, 0.9))),
]

SSID_POOL = [
    "HomeNet_2G",
    "HomeNet_5G",
    "NETGEAR42",
    "Linksys_5G",
    "TP-Link_A1B2",
    "FamilyWiFi",
    "CityFreeWiFi",
    "Library_Public",
    "Hotel_Guest",
    "MetroWiFi",
    "Office-Corp",
    "Cafe_Guest",
    "AirportFree",
    "Campus-Secure",
    "FiberHome_7731",
    "Dlink-Home",
    "GuestNetwork",
    "StudentNet",
    "Workshop_IoT",
    "Pixel_Hotspot",
]

CHANNEL_WEIGHTS = [(1, 0.34), (6, 0.33), (11, 0.33)]
WALK_ROUTE = [(12.9690, 77.5920), (12.9716, 77.5946), (12.9750, 77.5975), (12.9779, 77.6003), (12.9800, 77.6030)]


def _profile(hour: float, peaks) -> float:
    return 0.04 + sum(h * math.exp(-((hour - c) ** 2) / (2 * w * w)) for c, w, h in peaks)


def _mac(rng: random.Random, randomized: bool) -> str:
    b = [rng.randrange(256) for _ in range(6)]
    b[0] = (b[0] | 0x02) & 0xFE if randomized else b[0] & 0xFC  # locally administered bit, unicast
    return ":".join(f"{x:02x}" for x in b)


def _rssi(rng: random.Random, dist_m: float) -> int:
    return int(max(-95, min(-30, -40 - 27 * math.log10(max(dist_m, 1.0)) + rng.gauss(0, 3.5))))


@dataclass
class _Loc:
    lat: float | None = None
    lon: float | None = None

    def get(self):
        return self.lat, self.lon

    def stop(self):
        pass


def _burst(rng, ts, mac, randomized, pnl, dist, out_events):
    """One scan burst: a few frames on channels 1/6/11, each either wildcard or a directed probe."""
    p_wild = 0.88 if randomized else 0.4
    for ch in rng.sample([c for c, _ in CHANNEL_WEIGHTS], k=rng.choice((1, 2, 3))):
        names = [""] if (not pnl or rng.random() < p_wild) else rng.sample(pnl, k=min(len(pnl), rng.choice((1, 2, 3))))
        for name in names:
            out_events.append(
                RawProbe(ts + rng.random() * 0.4, mac, name, _rssi(rng, dist * rng.uniform(0.85, 1.2)), ch)
            )


def generate_events(days: int = 7, seed: int = 7, now: float | None = None, scale: float = 1.0):
    """Yield (sensor_id, lat, lon, RawProbe) tuples in rough time order for all demo sites + one GPS walk."""
    rng = random.Random(seed)
    now = now or time.time()
    day0 = (int(now) // 86400) * 86400 - (days - 1) * 86400
    events: list[tuple[str, float, float, RawProbe]] = []

    for sensor, _label, lat, lon, per_day, dwell_med, peaks in SITES:
        for d in range(days):
            weekend = ((day0 // 86400 + d + 4) % 7) in (5, 6)
            n_dev = int(per_day * scale * (0.7 if weekend else 1.0) * rng.uniform(0.9, 1.1))
            weights = [_profile(h + 0.5, peaks) for h in range(24)]
            for _ in range(n_dev):
                hour = rng.choices(range(24), weights)[0]
                arrive = day0 + d * 86400 + hour * 3600 + rng.uniform(0, 3600)
                if arrive > now:
                    continue
                dwell = min(rng.lognormvariate(math.log(dwell_med * 60), 0.7), 5 * 3600)
                randomized = rng.random() < 0.78
                mac = _mac(rng, randomized)
                pnl = rng.sample(SSID_POOL, k=rng.choice((0, 1, 2, 3, 4, 5)))
                dist = min(rng.lognormvariate(math.log(9), 0.6), 45)
                t = arrive
                evs: list[RawProbe] = []
                while t < min(arrive + dwell, now):
                    _burst(rng, t, mac, randomized, pnl, dist, evs)
                    t += rng.uniform(30, 120)
                events.extend((sensor, lat, lon, e) for e in evs)

    # A 60-minute GPS "walk survey" on the last day: a moving sensor along WALK_ROUTE (denser near the station).
    walk_start = min(now, day0 + (days - 1) * 86400 + 10 * 3600) - 3600
    walk_pool = []
    for _ in range(90):
        r = rng.random() < 0.8
        walk_pool.append((_mac(rng, r), r, rng.sample(SSID_POOL, 2)))
    for step in range(0, 3600, 6):
        frac = step / 3600
        seg = min(int(frac * (len(WALK_ROUTE) - 1)), len(WALK_ROUTE) - 2)
        f = frac * (len(WALK_ROUTE) - 1) - seg
        (la0, lo0), (la1, lo1) = WALK_ROUTE[seg], WALK_ROUTE[seg + 1]
        lat, lon = la0 + (la1 - la0) * f, lo0 + (lo1 - lo0) * f
        density = 0.5 + 2.5 * math.exp(-((frac - 0.75) ** 2) / 0.03)
        for _ in range(max(0, int(rng.gauss(density, 0.8)))):
            mac, randomized, pnl = rng.choice(walk_pool)  # bystanders recur along the route
            evs: list[RawProbe] = []
            _burst(rng, walk_start + step + rng.random() * 6, mac, randomized, pnl, rng.uniform(3, 25), evs)
            events.extend(("demo-walk", lat, lon, e) for e in evs)

    events.sort(key=lambda x: x[3].ts)
    return events


def populate_store(
    store: Store, days: int = 7, seed: int = 7, scale: float = 1.0, now: float | None = None
) -> dict[str, int]:
    """Run synthetic events through the real anonymiser + pipeline into `store`."""
    anon = Anonymizer(DEMO_SECRET, ssid_mode="full")
    locs: dict[str, _Loc] = {}
    pipes: dict[str, Pipeline] = {}
    counts: dict[str, int] = {}
    for sensor, lat, lon, raw in generate_events(days, seed, now, scale):
        if sensor not in pipes:
            locs[sensor] = _Loc()
            pipes[sensor] = Pipeline(store, anon, sensor=sensor, location=locs[sensor], min_interval=2.0)
        locs[sensor].lat, locs[sensor].lon = round(lat, 5), round(lon, 5)
        pipes[sensor].process(raw)
        counts[sensor] = counts.get(sensor, 0) + 1
    for p in pipes.values():
        p.flush()
    return counts


# ---------------------------------------------------------------------------- pcap writer
def to_scapy_packet(raw: RawProbe):
    from scapy.layers.dot11 import Dot11, Dot11Elt, Dot11ProbeReq, RadioTap

    freq = {1: 2412, 6: 2437, 11: 2462}.get(raw.channel or 6, 2437)
    pkt = (
        RadioTap(
            present="Flags+Channel+dBm_AntSignal",
            Flags=0,
            ChannelFrequency=freq,
            ChannelFlags=0x00A0,
            dBm_AntSignal=raw.rssi if raw.rssi is not None else -70,
        )
        / Dot11(type=0, subtype=4, addr1="ff:ff:ff:ff:ff:ff", addr2=raw.src_mac, addr3="ff:ff:ff:ff:ff:ff")
        / Dot11ProbeReq()
        / Dot11Elt(ID=0, info=raw.ssid.encode("utf-8"))
        / Dot11Elt(ID=1, info=b"\x82\x84\x8b\x96\x0c\x12\x18\x24")
    )
    pkt.time = raw.ts
    return pkt


def write_sample_pcap(path: str | Path, n_frames: int = 1500, seed: int = 11) -> int:
    """A small, fully synthetic capture so people can try `probescope capture --pcap` without hardware."""
    from scapy.utils import wrpcap

    evs = [e for _s, _la, _lo, e in generate_events(days=1, seed=seed, scale=0.35)][:n_frames]
    wrpcap(str(path), [to_scapy_packet(e) for e in evs])
    return len(evs)
