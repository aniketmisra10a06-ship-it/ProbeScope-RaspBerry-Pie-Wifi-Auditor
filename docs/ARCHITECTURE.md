# Architecture

![architecture](img/architecture.png)

## Modules

| Module | Responsibility |
|---|---|
| `parser.py` | Scapy packet → `RawProbe(ts, src_mac, ssid, rssi, channel)`. Accepts only `Dot11ProbeReq`, ignores broadcast transmitters, validates RSSI (−127…0 dBm), walks at most 64 information elements for the SSID. |
| `privacy.py` | `Anonymizer`: `device_id = HMAC(HMAC(secret,"day:D"), MAC)[:12]`; SSID modes; control/bidi character stripping; 32-byte limit. |
| `capture.py` | `Pipeline` (thread-safe): min-RSSI filter → anonymise → de-duplicate per (device, SSID) within `min_interval` → batch insert. `replay_pcap`, `run_live`. |
| `monitor.py` | Strict interface-name validation, `ip`/`iw` calls without a shell, `ChannelHopper` thread. |
| `gps.py` | `StaticLocation` and `GpsdLocation` (gpsd JSON `TPV`, stale fixes ignored). |
| `storage.py` | SQLite (WAL, `chmod 600`), purge, export, `csv_safe` guard against spreadsheet formula injection. |
| `geo.py` | Log-distance model → `near / mid / far` zones. |
| `analysis.py` | Pure aggregation functions shared by charts, map, report. |
| `viz/` | `charts.py` (matplotlib), `mapview.py` (Folium), `report.py` (HTML). |
| `demo.py` | Synthetic sensors, devices and networks that run through the real pipeline; pcap writer. |

## Threading model

`AsyncSniffer` calls `Pipeline.process_packet` from its own thread; the main loop flushes the buffer every second, purges old rows hourly and prints a status line every 30 s. `ChannelHopper` is a separate daemon thread. A lock protects the buffer and dedupe table.

## Design decisions

* **Raw MAC never leaves memory.** `RawProbe` is not a persisted type; `Probe` has no MAC field.
* **Pseudonym rotation is cryptographic, not a cron job.** The salt is derived from the date, so there is nothing to forget to rotate.
* **Hardware-free testing.** Anything the radio produces can be replayed from a pcap; the demo generator writes the same packets.
* **Map is aggregate-only.** Zones around sensors and binned survey density; no per-device markers.
