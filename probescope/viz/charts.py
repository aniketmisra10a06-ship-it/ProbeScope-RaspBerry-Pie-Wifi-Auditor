"""matplotlib charts (dark theme). Every function takes DB rows and returns the written PNG path."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless: works on a Raspberry Pi without a display
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

from .. import analysis as an
from ..geo import ZONES

BG, PANEL, GRID, TEXT, MUTED = "#0b1220", "#111a2c", "#22304a", "#dbe7ff", "#8aa0c4"
TEAL, AMBER, CORAL, VIOLET, BLUE = "#2dd4bf", "#fbbf24", "#fb7185", "#a78bfa", "#60a5fa"
SENSOR_COLORS = [TEAL, AMBER, CORAL, VIOLET, BLUE]


def _style() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": BG,
            "axes.facecolor": PANEL,
            "savefig.facecolor": BG,
            "axes.edgecolor": GRID,
            "axes.labelcolor": MUTED,
            "text.color": TEXT,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "grid.color": GRID,
            "grid.alpha": 0.7,
            "axes.grid": True,
            "axes.axisbelow": True,
            "font.size": 10,
            "axes.titlesize": 12,
            "axes.titleweight": "bold",
            "axes.titlecolor": TEXT,
            "legend.frameon": False,
            "font.family": "DejaVu Sans",
        }
    )


def _ax_title(ax, title: str, sub: str | None = None) -> None:
    ax.set_title(title, loc="left", pad=14 if sub else 8)
    if sub:
        ax.text(0, 1.015, sub, transform=ax.transAxes, color=MUTED, fontsize=8.5, va="bottom")


def _save(fig, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


def _empty(ax, msg="no data") -> None:
    ax.text(0.5, 0.5, msg, ha="center", va="center", color=MUTED, transform=ax.transAxes)
    ax.set_xticks([])
    ax.set_yticks([])


# ------------------------------------------------------------------------- panels (draw on an Axes)
def panel_timeline(ax, rows) -> None:
    per = an.unique_devices_per_hour(rows, by_sensor=True)
    sensors = sorted({s for s, _ in per})
    if not sensors:
        return _empty(ax)
    for i, sensor in enumerate(sensors):
        pts = [(datetime.fromtimestamp(h, tz=timezone.utc), n) for (s, h), n in per.items() if s == sensor]
        ax.plot(*zip(*pts), color=SENSOR_COLORS[i % len(SENSOR_COLORS)], lw=1.4, label=sensor)
        ax.fill_between([p[0] for p in pts], [p[1] for p in pts], alpha=0.10, color=SENSOR_COLORS[i % 5])
    ax.legend(loc="upper left", ncol=min(len(sensors), 4), fontsize=8)
    ax.set_ylabel("unique devices / hour")
    ax.margins(x=0.01)
    ax.figure.autofmt_xdate(rotation=0, ha="center")
    _ax_title(ax, "Foot-traffic timeline", "unique devices seen per hour, per sensor (UTC)")


def panel_hour_of_day(ax, rows, utc_offset_h: float = 0.0) -> None:
    prof = an.hour_of_day_profile(rows, utc_offset_h)
    if not any(prof):
        return _empty(ax)
    peak = max(range(24), key=prof.__getitem__)
    ax.bar(range(24), prof, color=[AMBER if h == peak else TEAL for h in range(24)], width=0.78)
    ax.set_xticks(range(0, 24, 3))
    ax.set_xlabel("hour of day" + (f" (UTC{utc_offset_h:+g})" if utc_offset_h else " (UTC)"))
    ax.set_ylabel("avg unique devices")
    _ax_title(ax, "Busiest hours", f"peak at {peak:02d}:00")


def panel_rssi(ax, rows) -> None:
    vals = an.rssi_values(rows)
    if not vals:
        return _empty(ax)
    near_edge = -40 - 27 * __import__("math").log10(ZONES[0][1])  # RSSI at the near/mid boundary
    mid_edge = -40 - 27 * __import__("math").log10(ZONES[1][1])
    ax.axvspan(near_edge, -20, color=ZONES[0][2], alpha=0.10)
    ax.axvspan(mid_edge, near_edge, color=ZONES[1][2], alpha=0.10)
    ax.axvspan(-100, mid_edge, color=ZONES[2][2], alpha=0.10)
    ax.hist(vals, bins=range(-100, -19, 2), color=BLUE, edgecolor=BG, linewidth=0.5)
    ax.set_xlim(-100, -25)
    ax.set_xlabel("RSSI (dBm) – closer to 0 = stronger")
    ax.set_ylabel("frames")
    ax.legend(
        handles=[Patch(color=c, alpha=0.5, label=f"{n} (≲{u:.0f} m)") for n, u, c in ZONES],
        fontsize=8,
        loc="upper left",
    )
    _ax_title(ax, "Signal strength", "coarse distance zones (log-distance model, ±50 %)")


def panel_ssids(ax, rows, n: int = 10) -> None:
    top = an.top_ssids(rows, n)
    if not top:
        return _empty(ax, "no directed probes")
    names, counts = zip(*top)
    ax.barh(range(len(names)), counts, color=VIOLET)
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels([x if len(x) <= 22 else x[:21] + "…" for x in names], fontsize=9)
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("devices asking for it")
    for i, c in enumerate(counts):
        ax.text(c, i, f" {c}", va="center", color=MUTED, fontsize=8)
    _ax_title(ax, "Most-requested networks", "directed probes only – wildcards excluded")


def panel_channels(ax, rows) -> None:
    ch = an.channel_counts(rows)
    if not ch:
        return _empty(ax)
    keys = sorted(ch)
    ax.bar([str(k) for k in keys], [ch[k] for k in keys], color=[TEAL if k in (1, 6, 11) else BLUE for k in keys])
    ax.set_xlabel("Wi-Fi channel")
    ax.set_ylabel("frames")
    _ax_title(ax, "Channels", "phones scan 1 / 6 / 11 most")


def panel_mac_types(ax, rows) -> None:
    rnd, static = an.mac_split(rows)
    if rnd + static == 0:
        return _empty(ax)
    ax.pie(
        [rnd, static],
        colors=[AMBER, TEAL],
        startangle=90,
        counterclock=False,
        wedgeprops={"width": 0.38, "edgecolor": BG, "linewidth": 2},
        labels=[f"randomised\n{rnd}", f"static\n{static}"],
        textprops={"color": TEXT, "fontsize": 9},
    )
    ax.set_aspect("equal")
    ax.grid(False)
    ax.text(0, 0, f"{rnd / (rnd + static):.0%}", ha="center", va="center", fontsize=17, fontweight="bold", color=AMBER)
    _ax_title(ax, "MAC randomisation", "devices using a private MAC")


def panel_dwell(ax, rows) -> None:
    d = [s.dwell_min for s in an.sessions(rows) if s.frames >= 2]
    if not d:
        return _empty(ax)
    ax.hist([min(x, 120) for x in d], bins=24, range=(0, 120), color=CORAL, edgecolor=BG, linewidth=0.5)
    ax.set_xlabel("minutes between first and last frame (capped at 120)")
    ax.set_ylabel("devices")
    med = an._median(d)
    ax.axvline(med, color=AMBER, ls="--", lw=1.2)
    ax.text(med, ax.get_ylim()[1] * 0.92, f" median {med:.0f} min", color=AMBER, fontsize=8)
    _ax_title(ax, "Dwell time", "how long a device stays in range")


def panel_heatmap(ax, rows) -> None:
    days, mat = an.day_hour_matrix(rows)
    if not days:
        return _empty(ax)
    im = ax.imshow(mat, aspect="auto", cmap="viridis", origin="upper")
    ax.set_xticks(range(0, 24, 3))
    ax.set_yticks(range(len(days)))
    ax.set_yticklabels([datetime.fromtimestamp(d * 86400, tz=timezone.utc).strftime("%a %d") for d in days], fontsize=8)
    ax.set_xlabel("hour of day (UTC)")
    ax.grid(False)
    cb = ax.figure.colorbar(im, ax=ax, fraction=0.035, pad=0.02)
    cb.outline.set_edgecolor(GRID)
    cb.ax.tick_params(colors=MUTED, labelsize=8)
    _ax_title(ax, "Day × hour activity", "unique devices")


PANELS = {
    "timeline": (panel_timeline, (11, 3.6)),
    "hour_of_day": (panel_hour_of_day, (6, 3.6)),
    "rssi": (panel_rssi, (6, 3.6)),
    "ssids": (panel_ssids, (6, 3.8)),
    "channels": (panel_channels, (6, 3.6)),
    "mac_types": (panel_mac_types, (4.2, 4.2)),
    "dwell": (panel_dwell, (6, 3.6)),
    "heatmap": (panel_heatmap, (7, 3.6)),
}


def overview(rows, path: Path) -> Path:
    """One-page dashboard image with the most useful panels."""
    _style()
    fig = plt.figure(figsize=(16, 11.5))
    gs = fig.add_gridspec(3, 6, hspace=0.62, wspace=0.95)
    layout = [
        (panel_timeline, gs[0, :]),
        (panel_hour_of_day, gs[1, 0:2]),
        (panel_rssi, gs[1, 2:4]),
        (panel_ssids, gs[1, 4:6]),
        (panel_heatmap, gs[2, 0:2]),
        (panel_dwell, gs[2, 2:4]),
        (panel_mac_types, gs[2, 4:6]),
    ]
    for fn, spec in layout:
        fn(fig.add_subplot(spec), rows)
    fig.suptitle("ProbeScope · overview", x=0.01, ha="left", fontsize=17, fontweight="bold", color=TEXT, y=0.94)
    return _save(fig, Path(path))


def generate_all(rows, outdir: str | Path) -> dict[str, Path]:
    _style()
    out = Path(outdir)
    result: dict[str, Path] = {}
    for name, (fn, size) in PANELS.items():
        fig, ax = plt.subplots(figsize=size)
        fn(ax, rows)
        result[name] = _save(fig, out / f"{name}.png")
    result["overview"] = overview(rows, out / "overview.png")
    return result
