"""Location providers: a fixed position, or a live fix from gpsd (no extra Python dependency)."""

from __future__ import annotations

import json
import socket
import threading
import time


class StaticLocation:
    def __init__(self, lat: float | None = None, lon: float | None = None):
        if lat is not None and not -90 <= lat <= 90:
            raise ValueError("latitude must be between -90 and 90")
        if lon is not None and not -180 <= lon <= 180:
            raise ValueError("longitude must be between -180 and 180")
        self._pos = (lat, lon)

    def get(self) -> tuple[float | None, float | None]:
        return self._pos

    def stop(self) -> None:
        pass


def parse_tpv(line: str) -> tuple[float, float] | None:
    """Extract (lat, lon) from one gpsd JSON line if it is a TPV report with a 2D/3D fix."""
    try:
        msg = json.loads(line)
    except ValueError:
        return None
    if msg.get("class") != "TPV" or msg.get("mode", 0) < 2:
        return None
    lat, lon = msg.get("lat"), msg.get("lon")
    if isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
        return float(lat), float(lon)
    return None


class GpsdLocation(threading.Thread):
    """Background reader for gpsd (default 127.0.0.1:2947). `get()` returns the last fix if it is < max_age old."""

    def __init__(self, host: str = "127.0.0.1", port: int = 2947, max_age: float = 15.0):
        super().__init__(daemon=True, name="gpsd")
        self.host, self.port, self.max_age = host, port, max_age
        self._fix: tuple[float, float] | None = None
        self._fix_time = 0.0
        self._stop_event = threading.Event()

    def run(self) -> None:
        backoff = 1.0
        while not self._stop_event.is_set():
            try:
                with socket.create_connection((self.host, self.port), timeout=5) as s:
                    s.sendall(b'?WATCH={"enable":true,"json":true}\n')
                    s.settimeout(5)
                    buf = b""
                    backoff = 1.0
                    while not self._stop_event.is_set():
                        try:
                            chunk = s.recv(4096)
                        except TimeoutError:
                            continue
                        if not chunk:
                            break
                        buf += chunk
                        while b"\n" in buf:
                            line, buf = buf.split(b"\n", 1)
                            fix = parse_tpv(line.decode("utf-8", "replace"))
                            if fix:
                                self._fix, self._fix_time = fix, time.time()
            except OSError:
                pass
            self._stop_event.wait(backoff)
            backoff = min(backoff * 2, 30)

    def get(self) -> tuple[float | None, float | None]:
        if self._fix and time.time() - self._fix_time <= self.max_age:
            return round(self._fix[0], 5), round(self._fix[1], 5)
        return None, None

    def stop(self) -> None:
        self._stop_event.set()
