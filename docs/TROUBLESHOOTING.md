# Troubleshooting

| Symptom | Fix |
|---|---|
| `error: wlan1 is not in monitor mode` | Add `--enable-monitor` (as root) or set it manually with `iw dev wlan1 set type monitor`. |
| `iw`/`ip` not found | `sudo apt install iw iproute2` |
| `Operation not permitted` | Run with `sudo` (use the venv's binary: `sudo .venv/bin/probescope …`). |
| `Device or resource busy` when switching mode | `sudo nmcli device set wlan1 managed no`; `sudo systemctl stop wpa_supplicant` is a last resort (it disconnects Wi-Fi). |
| No frames at all | Check `iw dev wlan1 info` shows `type monitor`; try `--channels 6`; test with `sudo tcpdump -i wlan1 -e -c 5 type mgt subtype probe-req`. |
| Very few directed probes | Normal on modern phones – most use wildcard probes and random MACs. See *Limitations* in the README. |
| `Not acknowledged` in scripts/systemd | Run once with `--yes`. |
| Map is grey/empty | Tiles need internet. Use `--tiles none` for offline use. |
| `map` says no rows with coordinates | Capture with `--lat/--lon` or `--gps`. |
| `database is locked` | Another capture is writing; the DB is in WAL mode, so reading is fine, but run only one writer. |
| gpsd shows no fix | Take the dongle outdoors; check `gpsmon`; fixes older than 15 s are ignored. |
