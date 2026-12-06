# Privacy & legal checklist

*This is general information, not legal advice. Laws differ by country and even by city.*

## Why this matters

A log of "device X was here at time T and asked for networks A, B, C" can identify and profile people, even without names. In the EU/UK, MAC addresses and SSID histories can be personal data; in many places, intercepting wireless communications is regulated. ProbeScope only reads **unencrypted management frames that are broadcast to anyone**, and it never reads payloads, but you are still responsible for how you collect and use the data.

## Built-in safeguards

| Safeguard | Where |
|---|---|
| Keyed, daily-rotating pseudonyms; raw MAC discarded | `privacy.py`, `capture.py` |
| `--ssid-mode hash` / `none` | `privacy.py` |
| Retention purge (default 14 days) | `capture.run_live`, `probescope purge` |
| `0600` on secret key and database | `privacy.py`, `storage.py` |
| Aggregate map: zones, not individuals | `viz/mapview.py`, `geo.py` |
| First-run acknowledgement | `config.py`, `cli.py` |

## Deployment checklist

- [ ] I have a legitimate, specific purpose (e.g. footfall statistics, Wi-Fi survey, teaching).
- [ ] I own or have permission for the location and the sensor placement.
- [ ] I checked local law (GDPR/ePrivacy, UK GDPR, CCPA/CPRA, wiretap/computer-misuse laws) or asked someone who can advise.
- [ ] Signage tells people what is collected, why, and who to contact.
- [ ] I use `--ssid-mode hash` or `none` unless I truly need names.
- [ ] Retention is as short as the purpose allows.
- [ ] The database and `secret.key` are on an encrypted disk with limited access.
- [ ] I will not attempt to re-identify devices, link IDs across days, or combine this data with other data about individuals.
- [ ] I will not share raw databases; I share aggregates (counts per hour, per zone).

## What ProbeScope will not do

Per-device location tracking, cross-day linking, de-anonymisation, active attacks (deauth, evil twin), payload capture. Pull requests adding these will be declined.
