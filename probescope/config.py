"""Paths and first-run acknowledgement."""

from __future__ import annotations

import os
from pathlib import Path

HOME = Path(os.environ.get("PROBESCOPE_HOME", Path.home() / ".probescope"))
DEFAULT_DB = HOME / "probes.db"
SECRET_PATH = HOME / "secret.key"
ACK_PATH = HOME / "acknowledged"

NOTICE = """\
┌──────────────────────────────────────────────────────────────────────────────┐
│ ProbeScope listens passively to Wi-Fi management frames sent by nearby       │
│ devices. Even with MAC hashing, probe data can be personal data.             │
│                                                                              │
│  • Only run it where you are allowed to (your property, a venue you manage,  │
│    a research setup with consent/ethics approval). Laws differ by country.   │
│  • Tell people (signage) where required, keep retention short, never try to  │
│    identify or follow individuals.                                           │
│  • You are responsible for how you use it.                                   │
└──────────────────────────────────────────────────────────────────────────────┘
"""


def acknowledged() -> bool:
    return ACK_PATH.exists()


def acknowledge() -> None:
    HOME.mkdir(parents=True, exist_ok=True)
    ACK_PATH.write_text("acknowledged\n")
