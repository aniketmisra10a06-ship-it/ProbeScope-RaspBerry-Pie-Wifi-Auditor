#!/usr/bin/env python3
"""Regenerate every image in docs/img from the SVG sources + synthetic demo data.

python scripts/render_docs.py        # needs: playwright (+ chromium), matplotlib, folium, scapy
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
IMG = ROOT / "docs" / "img"
SEED_NOW = 1_796_400_000  # fixed "now" -> reproducible screenshots


def render_svgs(page) -> None:
    for svg in sorted(IMG.glob("*.svg")):
        txt = svg.read_text()
        import re

        w, h = map(float, re.search(r'viewBox="0 0 (\d+) (\d+)"', txt).groups())
        page.set_viewport_size({"width": int(w), "height": int(h)})
        page.set_content(f"<body style='margin:0;background:#0b1220'>{txt}</body>")
        page.screenshot(path=str(IMG / f"{svg.stem}.png"), clip={"x": 0, "y": 0, "width": w, "height": h})
        print("svg ->", svg.stem + ".png")


def rssi_distance_chart() -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    from probescope.geo import PATH_LOSS_EXP, REF_RSSI_1M, ZONES
    from probescope.viz import charts

    charts._style()
    d = np.linspace(1, 60, 300)
    fig, ax = plt.subplots(figsize=(9, 4.2))
    rssi = REF_RSSI_1M - 10 * PATH_LOSS_EXP * np.log10(d)
    lo, hi = REF_RSSI_1M - 10 * 3.5 * np.log10(d) - 6, REF_RSSI_1M - 10 * 2.0 * np.log10(d) + 6
    ax.fill_between(d, lo, hi, color=charts.BLUE, alpha=0.15, label="real-world spread (walls, bodies, antennas)")
    ax.plot(d, rssi, color=charts.BLUE, lw=2.4, label=f"model: n = {PATH_LOSS_EXP}")
    prev = 0
    for name, edge, colour in ZONES:
        ax.axvspan(prev, edge, color=colour, alpha=0.10)
        ax.text((prev + edge) / 2, -33, name, ha="center", color=colour, fontweight="bold")
        prev = edge
    ax.set_xlim(0, 60)
    ax.set_ylim(-100, -30)
    ax.set_xlabel("distance (m)")
    ax.set_ylabel("RSSI (dBm)")
    ax.legend(loc="upper right", fontsize=8)
    charts._ax_title(
        ax, "Why ProbeScope reports zones, not positions", "signal strength vs distance is noisy – ±10 dB is normal"
    )
    charts._save(fig, IMG / "rssi_distance.png")
    print("chart -> rssi_distance.png")


def _offline_leaflet(page) -> None:
    """Folium pulls Leaflet from a CDN; for screenshots in a sandbox serve a local copy (npm i leaflet leaflet.heat)."""
    import os

    nm = Path(os.environ.get("LEAFLET_NODE_MODULES", "/tmp/lf/node_modules"))
    files = {
        "leaflet@1.9.4/dist/leaflet.js": nm / "leaflet/dist/leaflet.js",
        "leaflet@1.9.4/dist/leaflet.css": nm / "leaflet/dist/leaflet.css",
        "leaflet_heat.min.js": nm / "leaflet.heat/dist/leaflet-heat-global.js",
        "jquery-3.7.1.min.js": nm / "jquery/dist/jquery.min.js",
    }
    stub = "L.AwesomeMarkers={icon:function(){return new L.Icon.Default();}};"

    def handle(route):
        url = route.request.url
        for key, path in files.items():
            if key in url and path.exists():
                kind = "text/css" if url.endswith(".css") else "application/javascript"
                return route.fulfill(body=path.read_bytes(), content_type=kind)
        if "awesome-markers" in url and url.endswith(".js"):
            return route.fulfill(body=stub, content_type="application/javascript")
        if url.startswith("http"):
            return route.fulfill(body="", content_type="text/css" if url.endswith(".css") else "application/javascript")
        return route.continue_()

    page.route("**/*", handle)


def demo_outputs(page) -> None:
    from probescope.demo import populate_store
    from probescope.storage import Store
    from probescope.viz import charts, mapview

    tmp = Path(tempfile.mkdtemp())
    store = Store(tmp / "demo.db")
    populate_store(store, days=7, seed=7, scale=0.6, now=SEED_NOW)
    rows = store.query()
    store.close()
    out = charts.generate_all(rows, tmp / "charts")
    for name in ("overview", "timeline", "ssids", "heatmap", "mac_types", "dwell"):
        shutil.copy(out[name], IMG / f"chart_{name}.png")
    print("charts ->", IMG)
    html = mapview.build_map(rows, tmp / "map.html", tiles="none", timelapse=False)
    page.set_viewport_size({"width": 1200, "height": 720})
    _offline_leaflet(page)
    page.goto(html.as_uri())
    page.wait_for_timeout(1500)
    page.screenshot(path=str(IMG / "map.png"))
    print("map -> map.png")
    cafe = [r for r in rows if r["sensor"] == "demo-cafe"]
    zoom = mapview.build_map(cafe, tmp / "zoom.html", tiles="none", timelapse=False)
    page.goto(zoom.as_uri())
    page.wait_for_timeout(1500)
    page.screenshot(path=str(IMG / "map_zones.png"))
    print("map -> map_zones.png")


def main() -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(device_scale_factor=2)
        page = ctx.new_page()
        render_svgs(page)
        rssi_distance_chart()
        demo_outputs(page)
        browser.close()
    print("done in", round(time.process_time(), 1), "s")


if __name__ == "__main__":
    main()
