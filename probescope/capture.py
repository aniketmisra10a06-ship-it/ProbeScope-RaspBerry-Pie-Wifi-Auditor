"""The capture pipeline: packet → RawProbe → (anonymise) → Probe → SQLite."""

from __future__ import annotations

import signal
import threading
import time
from collections.abc import Callable
from pathlib import Path

from .gps import StaticLocation
from .models import Probe, RawProbe
from .parser import parse_packet
from .privacy import Anonymizer, is_randomized
from .storage import Store


class Pipeline:
    """Thread-safe: `process_packet` is called from the sniffer thread, `flush` from the main loop."""

    def __init__(
        self,
        store: Store,
        anonymizer: Anonymizer,
        sensor: str = "sensor-1",
        location=None,
        min_interval: float = 2.0,
        min_rssi: int | None = None,
        batch_size: int = 200,
    ):
        self.store = store
        self.anon = anonymizer
        self.sensor = sensor
        self.location = location or StaticLocation()
        self.min_interval = min_interval
        self.min_rssi = min_rssi
        self.batch_size = batch_size
        self._buf: list[Probe] = []
        self._last: dict[tuple[str, str | None], float] = {}
        self._lock = threading.Lock()
        self.seen = 0  # frames parsed
        self.stored = 0
        self.dropped = 0  # duplicates / too weak

    # -------------------------------------------------------------- ingest
    def process_packet(self, pkt) -> None:
        raw = parse_packet(pkt)
        if raw is not None:
            self.process(raw)

    def process(self, raw: RawProbe) -> None:
        self.seen += 1
        if self.min_rssi is not None and raw.rssi is not None and raw.rssi < self.min_rssi:
            self.dropped += 1
            return
        try:
            device = self.anon.device_id(raw.src_mac, raw.ts)
            randomized = is_randomized(raw.src_mac)
        except ValueError:
            self.dropped += 1
            return
        ssid = self.anon.ssid(raw.ssid)

        # Phones send each probe as a burst of near-identical frames: keep one per interval.
        key = (device, ssid)
        with self._lock:
            last = self._last.get(key)
            if last is not None and 0 <= raw.ts - last < self.min_interval:
                self.dropped += 1
                return
            self._last[key] = raw.ts
            if len(self._last) > 20000:
                cutoff = raw.ts - 60
                self._last = {k: t for k, t in self._last.items() if t >= cutoff}
            lat, lon = self.location.get()
            self._buf.append(
                Probe(
                    ts=raw.ts,
                    device=device,
                    randomized=randomized,
                    ssid=ssid,
                    rssi=raw.rssi,
                    channel=raw.channel,
                    sensor=self.sensor,
                    lat=lat,
                    lon=lon,
                )
            )
            full = len(self._buf) >= self.batch_size
        if full:
            self.flush()

    def flush(self) -> int:
        with self._lock:
            batch, self._buf = self._buf, []
        n = self.store.insert_many(batch)
        self.stored += n
        return n


def replay_pcap(path: str | Path, pipeline: Pipeline) -> int:
    """Run a saved capture through the exact same pipeline (works without any hardware)."""
    from scapy.utils import PcapReader

    n = 0
    with PcapReader(str(path)) as reader:
        for pkt in reader:
            pipeline.process_packet(pkt)
            n += 1
    pipeline.flush()
    return n


def run_live(
    iface: str,
    pipeline: Pipeline,
    *,
    retention_days: float | None = 14.0,
    hopper=None,
    status: Callable[[str], None] = print,
    stop_event: threading.Event | None = None,
) -> None:
    """Sniff `iface` (already in monitor mode) until Ctrl-C / SIGTERM."""
    from scapy.layers.dot11 import Dot11ProbeReq
    from scapy.sendrecv import AsyncSniffer

    stop = stop_event or threading.Event()
    if threading.current_thread() is threading.main_thread():
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: stop.set())

    def lfilter(p) -> bool:
        return p.haslayer(Dot11ProbeReq)

    sniffer = AsyncSniffer(
        iface=iface, prn=pipeline.process_packet, store=False, lfilter=lfilter, filter="type mgt subtype probe-req"
    )
    if hopper:
        hopper.start()
    sniffer.start()
    status(f"listening on {iface} – Ctrl-C to stop")
    last_purge = last_report = time.time()
    try:
        while not stop.wait(1.0):
            pipeline.flush()
            now = time.time()
            if retention_days and now - last_purge > 3600:
                removed = pipeline.store.purge_older_than(retention_days)
                last_purge = now
                if removed:
                    status(f"retention: purged {removed} rows older than {retention_days:g} days")
            if now - last_report >= 30:
                last_report = now
                ch = f" ch{hopper.current}" if hopper and hopper.current else ""
                status(
                    f"[{time.strftime('%H:%M:%S')}]{ch} frames={pipeline.seen} stored={pipeline.stored} "
                    f"dropped={pipeline.dropped}"
                )
    finally:
        if hopper:
            hopper.stop()
        try:
            sniffer.stop()
        except Exception:  # noqa: BLE001 - sniffer may already be stopped when the interface vanished
            pass
        pipeline.flush()
        status("stopped")
