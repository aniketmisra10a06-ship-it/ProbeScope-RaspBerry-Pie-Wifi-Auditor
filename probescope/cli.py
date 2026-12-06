"""Command line interface: `probescope <command>`."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from . import __version__, config
from .analysis import summary
from .capture import Pipeline, replay_pcap, run_live
from .gps import GpsdLocation, StaticLocation
from .monitor import (
    ChannelHopper,
    MonitorError,
    enable_monitor_mode,
    is_monitor,
    parse_channels,
    validate_iface,
)
from .privacy import SSID_MODES, Anonymizer, load_or_create_secret
from .storage import Store, export_csv, parse_duration


def _store(args) -> Store:
    return Store(args.db)


def _rows(args):
    st = _store(args)
    since = time.time() - parse_duration(args.since) if getattr(args, "since", None) else None
    try:
        return st.query(since=since, sensor=getattr(args, "sensor", None))
    finally:
        st.close()


def _need_ack(args) -> bool:
    if config.acknowledged() or getattr(args, "yes", False):
        if getattr(args, "yes", False):
            config.acknowledge()
        return True
    print(config.NOTICE)
    if not sys.stdin.isatty():
        print("Not acknowledged. Re-run with --yes after reading the notice above.", file=sys.stderr)
        return False
    if input("Type 'I UNDERSTAND' to continue: ").strip() != "I UNDERSTAND":
        return False
    config.acknowledge()
    return True


# ------------------------------------------------------------------ commands
def cmd_capture(args) -> int:
    if not _need_ack(args):
        return 2
    anon = Anonymizer(load_or_create_secret(config.SECRET_PATH), ssid_mode=args.ssid_mode)
    if args.gps:
        location = GpsdLocation()
        location.start()
    else:
        location = StaticLocation(args.lat, args.lon)
    store = _store(args)
    pipe = Pipeline(
        store, anon, sensor=args.sensor_id, location=location, min_interval=args.min_interval, min_rssi=args.min_rssi
    )
    try:
        if args.pcap:
            n = replay_pcap(args.pcap, pipe)
            print(f"replayed {n} packets → {pipe.stored} stored, {pipe.dropped} dropped")
            return 0
        if not args.iface:
            print("error: --iface is required for live capture (or use --pcap FILE)", file=sys.stderr)
            return 2
        iface = validate_iface(args.iface)
        if args.enable_monitor:
            enable_monitor_mode(iface)
        if not is_monitor(iface):
            print(
                f"error: {iface} is not in monitor mode (use --enable-monitor, see docs/HARDWARE.md)", file=sys.stderr
            )
            return 2
        hopper = ChannelHopper(iface, parse_channels(args.channels, args.band), args.hop_dwell)
        run_live(iface, pipe, retention_days=args.retention_days, hopper=hopper)
        return 0
    except (MonitorError, ValueError, PermissionError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        location.stop()
        store.close()


def cmd_demo(args) -> int:
    from .demo import populate_store, write_sample_pcap

    if args.pcap:
        n = write_sample_pcap(args.pcap, seed=args.seed)
        print(f"wrote {n} synthetic frames → {args.pcap}")
        return 0
    st = _store(args)
    st.purge_all()
    counts = populate_store(st, days=args.days, seed=args.seed)
    print(f"demo data loaded into {args.db}: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    st.close()
    return 0


def cmd_stats(args) -> int:
    rows = _rows(args)
    if not rows:
        print("no data yet")
        return 0
    s = summary(rows)
    for k, v in s.items():
        print(f"{k:>20}: {round(v, 2) if isinstance(v, float) else v}")
    return 0


def cmd_charts(args) -> int:
    from .viz.charts import generate_all

    out = generate_all(_rows(args), args.out)
    print(f"wrote {len(out)} charts → {args.out}")
    return 0


def cmd_map(args) -> int:
    from .viz.mapview import build_map

    try:
        p = build_map(_rows(args), args.out, tiles=args.tiles)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {p}")
    return 0


def cmd_report(args) -> int:
    from .viz.report import build_report

    print(f"wrote {build_report(_rows(args), args.out, tiles=args.tiles)}")
    return 0


def cmd_export(args) -> int:
    st = _store(args)
    n = export_csv(st, args.csv)
    st.close()
    print(f"exported {n} rows → {args.csv}")
    return 0


def cmd_purge(args) -> int:
    st = _store(args)
    n = st.purge_all() if args.all else st.purge_older_than(parse_duration(args.older_than) / 86400)
    st.close()
    print(f"deleted {n} rows")
    return 0


# ------------------------------------------------------------------ parser
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="probescope",
        description="Passive Wi-Fi probe-request logger with privacy safeguards and aggregate visualisation.",
    )
    p.add_argument("--version", action="version", version=f"probescope {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp, since=False):
        sp.add_argument("--db", type=Path, default=config.DEFAULT_DB, help="SQLite database path")
        if since:
            sp.add_argument("--since", help="only rows newer than e.g. 24h, 7d")
            sp.add_argument("--sensor", help="only this sensor id")

    c = sub.add_parser("capture", help="listen for probe requests (or replay a pcap)")
    common(c)
    c.add_argument("--iface", help="monitor-capable interface, e.g. wlan1")
    c.add_argument("--enable-monitor", action="store_true", help="switch --iface to monitor mode (needs root)")
    c.add_argument("--channels", help="comma list, default: all common channels")
    c.add_argument("--band", choices=("2.4", "5"), default="2.4")
    c.add_argument("--hop-dwell", type=float, default=0.3, help="seconds per channel")
    c.add_argument("--sensor-id", default="sensor-1")
    c.add_argument("--lat", type=float)
    c.add_argument("--lon", type=float)
    c.add_argument("--gps", action="store_true", help="read position from gpsd")
    c.add_argument("--ssid-mode", choices=SSID_MODES, default="full")
    c.add_argument("--retention-days", type=float, default=14.0)
    c.add_argument("--min-interval", type=float, default=2.0)
    c.add_argument("--min-rssi", type=int, help="ignore frames weaker than this (dBm)")
    c.add_argument("--pcap", type=Path, help="replay a saved capture instead of sniffing")
    c.add_argument("--yes", action="store_true", help="acknowledge the responsible-use notice")
    c.set_defaults(fn=cmd_capture)

    d = sub.add_parser("demo", help="load synthetic data (or write a sample pcap)")
    common(d)
    d.add_argument("--days", type=int, default=7)
    d.add_argument("--seed", type=int, default=7)
    d.add_argument("--pcap", type=Path, help="write a synthetic pcap here instead")
    d.set_defaults(fn=cmd_demo)

    s = sub.add_parser("stats", help="print summary numbers")
    common(s, since=True)
    s.set_defaults(fn=cmd_stats)

    ch = sub.add_parser("charts", help="render PNG charts")
    common(ch, since=True)
    ch.add_argument("--out", type=Path, default=Path("charts"))
    ch.set_defaults(fn=cmd_charts)

    m = sub.add_parser("map", help="render the Folium map")
    common(m, since=True)
    m.add_argument("--out", type=Path, default=Path("map.html"))
    m.add_argument("--tiles", choices=("osm", "dark", "none"), default="osm")
    m.set_defaults(fn=cmd_map)

    r = sub.add_parser("report", help="charts + map + index.html")
    common(r, since=True)
    r.add_argument("--out", type=Path, default=Path("report"))
    r.add_argument("--tiles", choices=("osm", "dark", "none"), default="osm")
    r.set_defaults(fn=cmd_report)

    e = sub.add_parser("export", help="export to CSV")
    common(e)
    e.add_argument("--csv", type=Path, required=True)
    e.set_defaults(fn=cmd_export)

    pg = sub.add_parser("purge", help="delete stored data")
    common(pg)
    g = pg.add_mutually_exclusive_group(required=True)
    g.add_argument("--older-than", help="e.g. 24h, 7d")
    g.add_argument("--all", action="store_true")
    pg.set_defaults(fn=cmd_purge)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
