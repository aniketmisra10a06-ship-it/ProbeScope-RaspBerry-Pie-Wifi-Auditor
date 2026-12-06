"""Self-contained-ish HTML report: summary tiles + chart images + link to the map."""

from __future__ import annotations

import html
from datetime import datetime, timezone
from pathlib import Path

from .. import analysis as an
from . import charts
from .mapview import build_map

_CSS = """body{margin:0;background:#0b1220;color:#dbe7ff;font:15px/1.55 system-ui,sans-serif}
main{max-width:1100px;margin:0 auto;padding:32px 20px}h1{margin:0 0 4px}p.sub{color:#8aa0c4;margin:0 0 24px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin-bottom:24px}
.tile{background:#111a2c;border:1px solid #22304a;border-radius:10px;padding:14px}
.tile b{display:block;font-size:26px;color:#2dd4bf}.tile span{color:#8aa0c4;font-size:12px}
img{width:100%;border-radius:10px;border:1px solid #22304a;margin:8px 0 20px}a{color:#60a5fa}
.note{background:#111a2c;border-left:3px solid #fbbf24;padding:10px 14px;border-radius:6px;color:#c9d6ee}"""


def _fmt(ts):
    return "n/a" if ts is None else datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def build_report(rows, outdir: str | Path, tiles: str = "osm") -> Path:
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    charts.generate_all(rows, out)
    has_map = True
    try:
        build_map(rows, out / "map.html", tiles=tiles)
    except ValueError:
        has_map = False
    s = an.summary(rows)
    med = s["median_dwell_min"]
    tiles_html = "".join(
        f'<div class="tile"><b>{html.escape(str(v))}</b><span>{html.escape(k)}</span></div>'
        for k, v in [
            ("probe frames", s["frames"]),
            ("unique devices", s["devices"]),
            ("sensors", s["sensors"]),
            ("randomised MACs", f"{s['randomized_devices'] / max(s['devices'], 1):.0%}"),
            ("wildcard probes", f"{s['wildcard_share']:.0%}"),
            ("median dwell", "n/a" if med is None else f"{med:.0f} min"),
        ]
    )
    body = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ProbeScope report</title><style>{_CSS}</style><main>
<h1>ProbeScope report</h1><p class="sub">{html.escape(_fmt(s["first"]))} → {html.escape(_fmt(s["last"]))}</p>
<div class="tiles">{tiles_html}</div>
<img src="overview.png" alt="overview charts">
{'<p><a href="map.html">Open the interactive map →</a></p>' if has_map else ""}
<p class="note">Device IDs are daily-rotating keyed hashes. Distances are coarse estimates from signal strength.
This report describes aggregate crowd patterns and cannot identify or follow individuals.</p></main></html>"""
    path = out / "index.html"
    path.write_text(body, encoding="utf-8")
    return path
