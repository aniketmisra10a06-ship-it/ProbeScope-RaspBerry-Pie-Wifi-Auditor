"""Monitor-mode and channel-hopping helpers (Linux, needs root + `iw`/`ip`)."""

from __future__ import annotations

import re
import shutil
import subprocess
import threading

_IFACE_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,15}$")

CHANNELS_24 = [1, 6, 11, 2, 7, 3, 8, 4, 9, 5, 10]  # non-overlapping channels first
CHANNELS_5 = [36, 40, 44, 48, 149, 153, 157, 161, 165]


class MonitorError(RuntimeError):
    pass


def validate_iface(name: str) -> str:
    if not _IFACE_RE.match(name):
        raise MonitorError(f"invalid interface name: {name!r}")
    return name


def _run(cmd: list[str]) -> str:
    """Run a command without a shell (the interface name is user input)."""
    if shutil.which(cmd[0]) is None:
        raise MonitorError(f"`{cmd[0]}` not found – install it (sudo apt install iw iproute2)")
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=15, check=False)
    if res.returncode != 0:
        raise MonitorError(f"{' '.join(cmd)} failed: {res.stderr.strip() or res.stdout.strip()}")
    return res.stdout


def is_monitor(iface: str) -> bool:
    return "type monitor" in _run(["iw", "dev", validate_iface(iface), "info"])


def enable_monitor_mode(iface: str) -> None:
    """Put `iface` into monitor mode (requires root; this takes the interface away from NetworkManager)."""
    validate_iface(iface)
    _run(["ip", "link", "set", iface, "down"])
    _run(["iw", "dev", iface, "set", "type", "monitor"])
    _run(["ip", "link", "set", iface, "up"])


def parse_channels(spec: str | None, band: str = "2.4") -> list[int]:
    if spec:
        chans = [int(c) for c in spec.split(",") if c.strip()]
        if not chans or any(c < 1 or c > 233 for c in chans):
            raise ValueError("channels must be numbers between 1 and 233, e.g. 1,6,11")
        return chans
    return {"2.4": CHANNELS_24, "5": CHANNELS_5, "both": CHANNELS_24 + CHANNELS_5}[band]


class ChannelHopper(threading.Thread):
    """Phones scan one channel at a time, so a sensor that sits on one channel misses most probes."""

    def __init__(self, iface: str, channels: list[int], dwell: float = 0.3):
        super().__init__(daemon=True, name="channel-hopper")
        self.iface = validate_iface(iface)
        self.channels = channels
        self.dwell = dwell
        self._stop_event = threading.Event()
        self.current: int | None = None

    def run(self) -> None:
        i = 0
        while not self._stop_event.is_set():
            ch = self.channels[i % len(self.channels)]
            try:
                _run(["iw", "dev", self.iface, "set", "channel", str(ch)])
                self.current = ch
            except MonitorError:
                pass  # the adapter may not support this channel – keep going
            i += 1
            self._stop_event.wait(self.dwell)

    def stop(self) -> None:
        self._stop_event.set()
