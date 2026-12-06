# Changelog

All notable changes are documented here. Format: [Keep a Changelog](https://keepachangelog.com/), versioning: [SemVer](https://semver.org/).

## [0.1.0] - 2026-12-05

### Added
- Passive probe-request capture with Scapy, BPF filter and channel hopping.
- Privacy by design: keyed daily-rotating HMAC pseudonyms, SSID `full/hash/none`, retention purge, first-run acknowledgement.
- SQLite storage, CSV export (formula-injection safe).
- matplotlib charts, Folium map (zones, survey heat, time-lapse) and HTML report.
- GPS support (fixed or gpsd), pcap replay, synthetic demo data.
- systemd unit, Raspberry Pi install script, documentation and diagrams.
