"""Folium map: per-sensor coverage zones + survey heat. Deliberately aggregate – never plots individual devices."""

from __future__ import annotations

import html
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import folium
from folium.plugins import HeatMap, HeatMapWithTime

from .. import analysis as an
from ..geo import ZONES

_DARK_CSS = (
    "<style>.folium-map,.leaflet-container{background:#0b1220 !important}"
    ".leaflet-control-scale-line{background:#111a2c;color:#dbe7ff}</style>"
)
_LEGEND = """
<div style="position:fixed;bottom:24px;left:24px;z-index:9999;background:rgba(11,18,32,.92);color:#dbe7ff;
font:12px/1.5 sans-serif;padding:10px 14px;border:1px solid #22304a;border-radius:8px;max-width:260px">
<b>ProbeScope</b><br>Rings = approximate signal zones around a fixed sensor<br>
<span style="color:#00e5a8">&#9679;</span> near &lt;5 m &nbsp;<span style="color:#ffb000">&#9679;</span> mid &lt;15 m
&nbsp;<span style="color:#ff4d6d">&#9679;</span> far &lt;40 m<br>
<i>Zones are estimates (&plusmn;50&nbsp;%). Individual devices are never plotted.</i></div>"""


def _tiles(kind: str):
    if kind == "none":
        return None
    if kind == "dark":
        return "CartoDB dark_matter"
    return "OpenStreetMap"


def build_map(rows, out_path: str | Path, tiles: str = "osm", timelapse: bool = True) -> Path:
    """Write an interactive HTML map. Raises ValueError when the data has no coordinates."""
    located = [r for r in rows if r["lat"] is not None and r["lon"] is not None]
    if not located:
        raise ValueError("no rows with coordinates – capture with --lat/--lon or --gps")

    by_sensor: dict[str, list] = defaultdict(list)
    for r in located:
        by_sensor[r["sensor"]].append(r)

    # A sensor is "moving" when its recorded positions spread over more than ~25 m.
    def spread(rs) -> float:
        lats, lons = [r["lat"] for r in rs], [r["lon"] for r in rs]
        return max(max(lats) - min(lats), max(lons) - min(lons))

    moving = {s for s, rs in by_sensor.items() if spread(rs) > 0.00025}
    static = {s: rs for s, rs in by_sensor.items() if s not in moving}

    all_lat = [r["lat"] for r in located]
    all_lon = [r["lon"] for r in located]
    m = folium.Map(
        location=[sum(all_lat) / len(all_lat), sum(all_lon) / len(all_lon)],
        zoom_start=15,
        tiles=_tiles(tiles),
        control_scale=True,
    )
    m.get_root().header.add_child(folium.Element(_DARK_CSS))

    total_devices = max(sum(len({r["device"] for r in rs}) for rs in static.values()), 1)
    zones_layer = folium.FeatureGroup(name="Sensor zones", show=True)
    for sensor, rs in sorted(static.items()):
        lat = sum(r["lat"] for r in rs) / len(rs)
        lon = sum(r["lon"] for r in rs) / len(rs)
        sess = an.sessions(rs)
        share = len(sess) / total_devices
        zc = an.zone_counts(sess)
        med = an._median([s.dwell_min for s in sess if s.frames >= 2])
        for name, radius, colour in reversed(ZONES):
            folium.Circle(
                [lat, lon],
                radius=radius,
                color=colour,
                weight=1,
                fill=True,
                fill_opacity=0.05 + 0.25 * share,
                opacity=0.7,
                tooltip=f"{name} zone",
            ).add_to(zones_layer)
        rows_html = "".join(
            f"<tr><td>{html.escape(n)}</td><td style='text-align:right'>{zc.get(n, 0)}</td></tr>" for n, _r, _c in ZONES
        )
        popup = (
            f"<b>{html.escape(sensor)}</b><br>{len(rs)} probes · {len(sess)} devices"
            f"<br>median dwell: {'n/a' if med is None else f'{med:.0f} min'}"
            f"<table style='width:100%'>{rows_html}</table>"
        )
        folium.CircleMarker(
            [lat, lon],
            radius=8,
            color="#ffffff",
            weight=2,
            fill=True,
            fill_color="#2dd4bf",
            fill_opacity=1,
            tooltip=html.escape(sensor),
            popup=folium.Popup(popup, max_width=260),
        ).add_to(zones_layer)
    zones_layer.add_to(m)

    # Survey heat: positions binned to ~11 m cells, weight = unique devices per cell.
    if moving:
        cells: dict[tuple[float, float], set] = defaultdict(set)
        for s in moving:
            for r in by_sensor[s]:
                cells[(round(r["lat"], 4), round(r["lon"], 4))].add(r["device"])
        mx = max(len(v) for v in cells.values())
        heat = folium.FeatureGroup(name="Survey heat (walk)", show=True)
        HeatMap([[la, lo, len(v) / mx] for (la, lo), v in cells.items()], radius=26, blur=22, min_opacity=0.25).add_to(
            heat
        )
        for s in moving:
            pts = sorted({(r["ts"], r["lat"], r["lon"]) for r in by_sensor[s]})
            folium.PolyLine(
                [(la, lo) for _t, la, lo in pts],
                color="#60a5fa",
                weight=2,
                opacity=0.6,
                tooltip=f"route: {html.escape(s)}",
            ).add_to(heat)
        heat.add_to(m)

    # Time-lapse of unique devices per hour (static sensors, bucketed by sensor location).
    frames: dict[int, dict[tuple[float, float], set]] = defaultdict(lambda: defaultdict(set))
    for r in located:
        if r["sensor"] in static:
            frames[int(r["ts"] // 3600)][(round(r["lat"], 4), round(r["lon"], 4))].add(r["device"])
    if timelapse and len(frames) > 1:
        hours = sorted(frames)
        mx = max(len(v) for h in frames.values() for v in h.values())
        data = [[[la, lo, len(v) / mx] for (la, lo), v in frames[h].items()] for h in hours]
        labels = [datetime.fromtimestamp(h * 3600, tz=timezone.utc).strftime("%a %d %H:00 UTC") for h in hours]
        ts_layer = folium.FeatureGroup(name="Hourly time-lapse", show=False)
        HeatMapWithTime(data, index=labels, radius=30, auto_play=False, max_opacity=0.8).add_to(ts_layer)
        ts_layer.add_to(m)

    m.fit_bounds([[min(all_lat), min(all_lon)], [max(all_lat), max(all_lon)]], padding=(60, 60), max_zoom=17)
    folium.LayerControl(collapsed=False).add_to(m)
    m.get_root().html.add_child(folium.Element(_LEGEND))
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(out))
    return out
