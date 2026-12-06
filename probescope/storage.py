"""SQLite storage (stdlib only). One table of privacy-processed probe observations."""

from __future__ import annotations

import csv
import sqlite3
import threading
import time
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from .models import Probe

SCHEMA = """
CREATE TABLE IF NOT EXISTS probes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ts         REAL    NOT NULL,          -- unix seconds (UTC)
    device     TEXT    NOT NULL,          -- salted HMAC of the MAC, rotates daily
    randomized INTEGER NOT NULL,          -- 1 = locally-administered (randomised) MAC
    ssid       TEXT,                      -- '<wildcard>' | SSID | 'ssid#hash' | NULL
    rssi       INTEGER,                   -- dBm
    channel    INTEGER,
    sensor     TEXT    NOT NULL,
    lat        REAL,
    lon        REAL
);
CREATE INDEX IF NOT EXISTS idx_probes_ts ON probes(ts);
CREATE INDEX IF NOT EXISTS idx_probes_sensor ON probes(sensor, ts);
"""

COLUMNS = ("ts", "device", "randomized", "ssid", "rssi", "channel", "sensor", "lat", "lon")


def parse_duration(text: str) -> float:
    """'90m', '24h', '7d', '2w' -> seconds."""
    text = text.strip().lower()
    units = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
    if not text or text[-1] not in units or not text[:-1].replace(".", "", 1).isdigit():
        raise ValueError("duration must look like 90m, 24h, 7d or 2w")
    return float(text[:-1]) * units[text[-1]]


class Store:
    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        if self.path != ":memory:":
            self._conn.execute("PRAGMA journal_mode = WAL")
            try:
                Path(self.path).chmod(0o600)  # recon data: owner only
            except OSError:
                pass
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # --------------------------------------------------------------- writes
    def insert_many(self, probes: Iterable[Probe]) -> int:
        rows = [(p.ts, p.device, int(p.randomized), p.ssid, p.rssi, p.channel, p.sensor, p.lat, p.lon) for p in probes]
        if not rows:
            return 0
        with self._lock:
            self._conn.executemany(
                "INSERT INTO probes(ts, device, randomized, ssid, rssi, channel, sensor, lat, lon) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                rows,
            )
            self._conn.commit()
        return len(rows)

    def purge_older_than(self, days: float, now: float | None = None) -> int:
        cutoff = (now if now is not None else time.time()) - days * 86400
        with self._lock:
            cur = self._conn.execute("DELETE FROM probes WHERE ts < ?", (cutoff,))
            self._conn.commit()
            return cur.rowcount

    def purge_all(self) -> int:
        with self._lock:
            cur = self._conn.execute("DELETE FROM probes")
            self._conn.commit()
            self._conn.execute("VACUUM")
            return cur.rowcount

    # ---------------------------------------------------------------- reads
    def query(
        self, since: float | None = None, until: float | None = None, sensor: str | None = None
    ) -> list[sqlite3.Row]:
        q, args = "SELECT * FROM probes WHERE 1=1", []
        if since is not None:
            q += " AND ts >= ?"
            args.append(since)
        if until is not None:
            q += " AND ts <= ?"
            args.append(until)
        if sensor:
            q += " AND sensor = ?"
            args.append(sensor)
        q += " ORDER BY ts"
        with self._lock:
            return self._conn.execute(q, args).fetchall()

    def summary(self) -> dict[str, Any]:
        with self._lock:
            r = self._conn.execute(
                "SELECT COUNT(*) n, COUNT(DISTINCT device) d, MIN(ts) t0, MAX(ts) t1, "
                "COUNT(DISTINCT sensor) s FROM probes"
            ).fetchone()
        return {"probes": r["n"], "device_days": r["d"], "first": r["t0"], "last": r["t1"], "sensors": r["s"]}

    def iter_export(self) -> Iterator[tuple]:
        with self._lock:
            rows = self._conn.execute(f"SELECT {', '.join(COLUMNS)} FROM probes ORDER BY ts").fetchall()
        for r in rows:
            yield tuple(r)


def csv_safe(value: Any) -> Any:
    """SSIDs are attacker-controlled: neutralise spreadsheet formula injection."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def export_csv(store: Store, path: str | Path) -> int:
    n = 0
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(COLUMNS)
        for row in store.iter_export():
            w.writerow([csv_safe(v) for v in row])
            n += 1
    return n
