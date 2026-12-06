<p align="center"><img src="docs/img/hero.png" alt="ProbeScope – privacy-first Wi-Fi probe-request logger for Raspberry Pi" width="100%"></p>

<p align="center">
<a href="https://github.com/YOUR-USERNAME/probescope/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/YOUR-USERNAME/probescope/actions/workflows/ci.yml/badge.svg"></a>
<img alt="Python" src="https://img.shields.io/badge/python-3.10%2B-3776ab?logo=python&logoColor=white">
<img alt="Platform" src="https://img.shields.io/badge/platform-Raspberry%20Pi-c51a4a?logo=raspberrypi&logoColor=white">
<img alt="License" src="https://img.shields.io/badge/license-MIT-2dd4bf">
<img alt="Privacy" src="https://img.shields.io/badge/privacy-by%20design-fbbf24">
</p>

# ProbeScope

**A passive Wi-Fi probe-request logger for the Raspberry Pi.** Phones constantly shout *"is HomeNet around? is CafeGuest around?"* into the air, looking for networks they have used before. ProbeScope listens to those broadcasts with a monitor-mode Wi-Fi adapter and [Scapy](https://scapy.net), records **timestamp, signal strength (RSSI), channel and network name (SSID)**, stores them in SQLite, and turns them into **charts and an interactive [Folium](https://python-visualization.github.io/folium/) map** of crowd patterns.

It is built for **aggregate insight** – foot-traffic counts, busiest hours, dwell time, coverage zones, Wi-Fi site surveys, education – and it is deliberately **not** a tool for following individual people. See [Privacy & responsible use](#-privacy--responsible-use).

> **Try it right now – no Raspberry Pi, adapter or Wi-Fi needed:**
> ```bash
> pip install -e .
> probescope demo && probescope report --tiles dark --out report/
> ```
> This loads 7 days of 100 % synthetic data through the real pipeline and writes `report/index.html`.

---

## Table of contents

1. [What you get](#-what-you-get)
2. [How it works](#-how-it-works) – architecture · frame anatomy · channel hopping · privacy · signal strength
3. [Hardware](#-hardware)
4. [Raspberry Pi setup](#-raspberry-pi-setup)
5. [Usage](#-usage)
6. [Outputs](#-outputs) – charts · map · CSV
7. [Data model](#-data-model)
8. [Privacy & responsible use](#-privacy--responsible-use)
9. [Limitations (read this)](#-limitations-read-this)
10. [Project layout](#-project-layout) · [Development](#-development) · [Run as a service](#-run-as-a-service) · [Contributing](#-contributing) · [License](#-license)

---

## ✨ What you get

| | |
|---|---|
| 📡 **Passive capture** | Scapy sniffer with a kernel BPF filter (`type mgt subtype probe-req`) – it never transmits, never joins a network |
| 🔀 **Channel hopping** | Built-in hopper across 2.4 GHz (and 5 GHz) channels so you hear phones whichever channel they scan |
| 🔐 **Privacy by design** | Keyed, daily-rotating device pseudonyms; raw MACs never touch the disk; SSID `full / hash / none`; auto-purge retention; first-run acknowledgement |
| 🗃️ **SQLite storage** | Single file, WAL mode, `chmod 600`, batched writes, de-duplicated bursts |
| 📊 **Charts** | Foot-traffic timeline, busiest hours, RSSI histogram, top requested networks, day × hour heatmap, dwell time, MAC-randomisation share |
| 🗺️ **Folium map** | Per-sensor coverage zones, GPS-walk survey heat-map + route, hourly time-lapse, layer control, works offline |
| 🛰️ **GPS optional** | Fixed `--lat/--lon`, or live position from `gpsd` for walking surveys |
| 🧪 **Hardware-free** | `--pcap` replay and a synthetic demo generator use the exact same code path – 28 offline tests |

---

## 🔬 How it works

### 1 · Architecture & data flow

<p align="center"><img src="docs/img/architecture.png" alt="ProbeScope data-flow architecture" width="100%"></p>

1. **Phones** broadcast probe requests while scanning for known networks.
2. The **monitor-mode adapter** hands every frame (with a Radiotap header carrying signal strength) to the kernel; a **channel hopper** keeps retuning the radio.
3. The **Scapy parser** keeps only probe requests and extracts MAC, SSID, RSSI, channel and time into an in-memory `RawProbe`.
4. The **anonymiser** replaces the MAC with a keyed daily pseudonym, applies the SSID mode, de-duplicates bursts and drops frames below `--min-rssi`. **The raw MAC is discarded here.**
5. Rows land in **SQLite** together with the sensor's position (fixed or GPS) and are automatically purged after the retention period.
6. **matplotlib** renders charts, **Folium** renders the map, and everything can be exported as CSV.

### 2 · Anatomy of a probe request

<p align="center"><img src="docs/img/frame.png" alt="Probe request frame anatomy" width="100%"></p>

A probe request is an 802.11 *management* frame (type 0, subtype 4) sent to the broadcast address, so any radio on the right channel can hear it – no association, password or cooperation needed. Two flavours exist:

* **Directed probe** – the SSID element names a remembered network (`"HomeNet_2G"`).
* **Wildcard probe** – the SSID element is empty ("any network out there?"). Modern phones send mostly these.

The adapter's driver prepends a **Radiotap header** containing the RSSI (`dBm_AntSignal`) and the channel frequency.

### 3 · Channel hopping

<p align="center"><img src="docs/img/sequence.png" alt="Channel hopping timeline" width="100%"></p>

A Wi-Fi radio listens on one channel at a time, while phones scan channels in short bursts. ProbeScope retunes the adapter every `--hop-dwell` seconds (default 0.3 s). Restricting to `--channels 1,6,11` raises the hit-rate because most phones probe those three first. Duplicate frames within `--min-interval` (default 2 s) are collapsed into one row per *(device, SSID)*.

### 4 · Privacy pipeline

<p align="center"><img src="docs/img/privacy.png" alt="Daily-rotating keyed pseudonyms" width="100%"></p>

```
day_salt  = HMAC-SHA256(secret_key, "day:YYYY-MM-DD")
device_id = HMAC-SHA256(day_salt, MAC)[:12 hex]
```

* The **secret key** is 32 random bytes generated on first run (`~/.probescope/secret.key`, mode `0600`). It never leaves the Pi.
* A plain hash of a MAC address is trivially brute-forced (only 2⁴⁸ possible addresses). A **keyed HMAC** is not.
* The salt changes every UTC day, so the same phone gets a **different ID each day** – you can count today's visitors but cannot follow a person across days.

### 5 · Why zones, not positions

<p align="center"><img src="docs/img/rssi_distance.png" alt="RSSI vs distance with coarse zones" width="80%"></p>

RSSI falls with distance, but walls, bodies, antenna orientation and phone models add ±10 dB of noise. ProbeScope converts RSSI to **coarse zones** (`near ≲ 5 m`, `mid ≲ 15 m`, `far ≲ 40 m`) using a log-distance path-loss model (−40 dBm at 1 m, exponent 2.7) and **never** tries to triangulate or plot individual devices.

---

## 🧰 Hardware

<p align="center"><img src="docs/img/hardware.png" alt="Raspberry Pi sensor with monitor-mode adapter, GPS and power" width="100%"></p>

| # | Part | Notes | Approx. cost |
|---|------|-------|-------------|
| 1 | Raspberry Pi 3B+ / 4 / 5 (Zero 2 W works too) | Pi 4 with 2 GB is plenty | 35–60 USD |
| 2 | **Monitor-mode capable USB Wi-Fi adapter** | The Pi's built-in chip is *not* recommended for monitor mode. Chipsets with in-kernel drivers: **MediaTek MT7612U / MT7610U** (e.g. Alfa AWUS036ACM), Atheros AR9271 (2.4 GHz only, e.g. Alfa AWUS036NHA) | 20–40 USD |
| 3 | microSD card (16 GB+) and 5 V / 3 A USB-C power supply | A power bank makes it portable | 10–15 USD |
| 4 | *Optional* USB GPS receiver (u-blox 7/8) | Only needed for walking surveys with `--gps` | 12–20 USD |

Keep the Pi's **built-in Wi-Fi** connected to your network for SSH and for viewing reports while the USB adapter does the sniffing. More detail and chipset notes are in [`docs/HARDWARE.md`](docs/HARDWARE.md).

---

## 🍓 Raspberry Pi setup

> Tested design target: Raspberry Pi OS (Bookworm) 64-bit, Python 3.10+.

```bash
# 1 · system packages
sudo apt update
sudo apt install -y python3-venv python3-pip iw iproute2 git gpsd gpsd-clients   # gpsd only if you use a GPS

# 2 · get the code
git clone https://github.com/YOUR-USERNAME/probescope.git
cd probescope
python3 -m venv .venv && source .venv/bin/activate
pip install -e .

# 3 · plug in the adapter and find its name
iw dev                      # look for the USB adapter, e.g. wlan1
iw phy | grep -A8 "Supported interface modes" | grep monitor   # must list "monitor"
```

Or run the helper that does steps 1–2 for you: `bash scripts/install-pi.sh`.

### Put the adapter in monitor mode

ProbeScope can do it for you (needs root, uses `ip`/`iw`, no shell involved):

```bash
sudo .venv/bin/probescope capture --iface wlan1 --enable-monitor --sensor-id door-1 --lat 12.9716 --lon 77.5946
```

…or manually:

```bash
sudo ip link set wlan1 down
sudo iw dev wlan1 set type monitor
sudo ip link set wlan1 up
iw dev wlan1 info            # type monitor
```

> If NetworkManager keeps grabbing the interface: `sudo nmcli device set wlan1 managed no`.

The first run shows the **responsible-use notice** and asks you to type `I UNDERSTAND`. Non-interactive runs (cron, systemd) must pass `--yes` once.

---

## 🚀 Usage

```bash
# live capture (fixed sensor)
sudo .venv/bin/probescope capture --iface wlan1 --enable-monitor --sensor-id cafe-door --lat 12.9716 --lon 77.5946

# live capture while walking, position from gpsd
sudo .venv/bin/probescope capture --iface wlan1 --gps --sensor-id walk-1 --channels 1,6,11

# replay a saved capture (no hardware)
probescope capture --pcap docs/sample.pcap --yes

# look at the data
probescope stats --since 24h
probescope charts --out charts/
probescope map --out map.html --tiles dark
probescope report --out report/                 # charts + map + index.html
probescope export --csv probes.csv
probescope purge --older-than 7d                # or --all
```

### Command reference

| Command | Purpose |
|---|---|
| `capture` | Sniff a monitor-mode interface, or replay a pcap with `--pcap` |
| `demo` | Load synthetic data (`--days`, `--seed`) or write a sample pcap (`--pcap FILE`) |
| `stats` | Print summary numbers |
| `charts` | Render all PNG charts including `overview.png` |
| `map` | Render the Folium map (`--tiles osm`, `dark` or `none`) |
| `report` | `index.html` + charts + map in one folder |
| `export` | CSV export (formula-injection safe) |
| `purge` | Delete old or all rows |

**Common `capture` options**

| Option | Default | Meaning |
|---|---|---|
| `--iface` | – | Monitor-capable interface |
| `--enable-monitor` | off | Switch the interface to monitor mode (root) |
| `--channels` / `--band` | all 2.4 GHz / `2.4` | Channels to hop through |
| `--hop-dwell` | `0.3` | Seconds per channel |
| `--sensor-id` | `sensor-1` | Name used on the map and charts |
| `--lat --lon` / `--gps` | – | Fixed position or live gpsd position |
| `--ssid-mode` | `full` | `full`, `hash` (`ssid#ab12…`) or `none` |
| `--retention-days` | `14` | Automatic purge horizon |
| `--min-interval` | `2.0` | De-duplication window (s) |
| `--min-rssi` | – | Ignore frames weaker than N dBm (e.g. `-85`) |
| `--db` | `~/.probescope/probes.db` | Database path |
| `--yes` | off | Acknowledge the notice non-interactively |

Set `PROBESCOPE_HOME` to relocate the data directory.

---

## 📊 Outputs

All images below were produced by `scripts/render_docs.py` from **synthetic** data (three fictional sensors plus a fictional walking survey).

### Dashboard overview

<p align="center"><img src="docs/img/chart_overview.png" alt="Overview charts" width="100%"></p>

### Individual charts

<table>
<tr>
<td width="50%"><img src="docs/img/chart_timeline.png" alt="Foot-traffic timeline"></td>
<td width="50%"><img src="docs/img/chart_heatmap.png" alt="Day x hour heatmap"></td>
</tr>
<tr>
<td><img src="docs/img/chart_ssids.png" alt="Top requested networks"></td>
<td><img src="docs/img/chart_dwell.png" alt="Dwell time"></td>
</tr>
</table>

### Interactive map (Folium)

<table>
<tr>
<td width="50%"><img src="docs/img/map.png" alt="Survey heat map and sensors"><br><sub>Fixed sensors + a GPS walking survey (heat and route). Switch layers with the control at top right; an hourly time-lapse layer is included.</sub></td>
<td width="50%"><img src="docs/img/map_zones.png" alt="Sensor coverage zones"><br><sub>Zoomed in: near / mid / far signal-zone rings around one sensor. Opacity grows with the sensor's share of visitors.</sub></td>
</tr>
</table>

`--tiles osm` (default) and `--tiles dark` use online map tiles; `--tiles none` draws on a plain dark canvas and works fully offline. The screenshots above use `none`.

---

## 🗄️ Data model

One SQLite table, `probes`:

| Column | Type | Description |
|---|---|---|
| `ts` | REAL | Unix time of the frame |
| `device` | TEXT | 12-hex keyed daily pseudonym (**not** a MAC) |
| `randomized` | INT | 1 if the MAC had the locally-administered bit (private address) |
| `ssid` | TEXT | Requested network per `--ssid-mode`; `<wildcard>` for empty probes; `NULL` for `none` |
| `rssi` | INT | dBm at the sensor |
| `channel` | INT | Wi-Fi channel |
| `sensor` | TEXT | Sensor id |
| `lat`, `lon` | REAL | Sensor position (rounded), not the phone's |

There is **no MAC column**. A test (`tests/test_pipeline.py`) asserts this.

---

## 🔐 Privacy & responsible use

Probe requests are broadcast in the clear, but a stored list of "who was here, when, and which networks they know" can be personal data in many jurisdictions (for example MAC addresses and SSID histories are treated as personal data under the GDPR). ProbeScope therefore ships with guard-rails on by default:

* **No raw MACs on disk** – keyed HMAC pseudonyms that rotate daily.
* **SSID control** – store them, hash them, or drop them. Home-network names can reveal where someone lives or works; `--ssid-mode hash` or `none` is recommended for public deployments.
* **Retention** – rows older than 14 days are deleted automatically (configurable).
* **Aggregate-only visuals** – the map shows sensor zones and survey density, never individual devices; RSSI is converted to coarse zones only.
* **Acknowledgement prompt** on first use; permissions `0600` on the secret and the database.
* **Passive only** – no deauthentication, no probe responses, no association, no payload capture.

**You are responsible for how you use this software.** Only run it where you are allowed to, post notices where required, follow local law (GDPR/ePrivacy, UK GDPR, CCPA, wiretap and computer-misuse laws), and don't use it to track, profile or stalk individuals. See [`docs/PRIVACY_AND_LEGAL.md`](docs/PRIVACY_AND_LEGAL.md) for a deployment checklist. This is not legal advice.

---

## ⚠️ Limitations (read this)

* **MAC randomisation is now the norm.** Modern iOS and Android use random MACs for probing and mostly send **wildcard** probes, so many devices are anonymous *by design*, and one phone can show up as several short-lived devices. Counts are an estimate of activity, **not** a head-count. The "MAC randomisation" chart shows the share you observe.
* **Directed probes are getting rarer** – the "top networks" chart will be sparse on modern phones.
* **RSSI is noisy** – treat zones as ±50 %.
* **Hit rate** depends on channel hopping, adapter quality and distance. Expect to miss many bursts.
* **Live capture on real hardware** depends on driver and chipset; the automated tests use pcap replay and synthetic data rather than a radio.
* Map tiles need internet unless you use `--tiles none`.
* Not intended for, and not validated for, any enforcement, surveillance or security-critical purpose.

---

## 🗂️ Project layout

```
probescope/
├── probescope/
│   ├── cli.py          # argparse commands
│   ├── capture.py      # Pipeline, pcap replay, live sniffing loop
│   ├── parser.py       # Scapy packet → RawProbe (Radiotap, SSID IE)
│   ├── privacy.py      # HMAC pseudonyms, SSID modes, sanitising
│   ├── monitor.py      # iw/ip monitor mode, channel hopper
│   ├── gps.py          # fixed location + gpsd client
│   ├── storage.py      # SQLite, retention, CSV export
│   ├── geo.py          # RSSI → coarse zone model
│   ├── analysis.py     # aggregations used by charts/map
│   ├── demo.py         # synthetic data + sample pcap writer
│   └── viz/            # charts.py · mapview.py · report.py
├── tests/              # 28 offline tests
├── docs/               # HARDWARE, ARCHITECTURE, PRIVACY_AND_LEGAL, TROUBLESHOOTING, img/, sample.pcap
├── deploy/probescope.service   # systemd unit
├── scripts/            # install-pi.sh, render_docs.py
└── .github/            # CI, issue/PR templates, dependabot
```

## 🛠️ Development

```bash
pip install -e ".[dev]"
make lint test          # ruff + pytest
make docs-images        # regenerate docs/img (needs playwright + chromium)
```

CI runs ruff and pytest on Python 3.10 – 3.13.

## 🧷 Run as a service

```bash
sudo cp deploy/probescope.service /etc/systemd/system/
sudo nano /etc/systemd/system/probescope.service    # set interface, sensor id, coordinates, paths
sudo systemctl daemon-reload && sudo systemctl enable --now probescope
journalctl -u probescope -f
```

Run `probescope capture … --yes` once interactively first so the notice is acknowledged for the service user.

## 🤝 Contributing

Issues and PRs are welcome – see [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and the [Code of Conduct](CODE_OF_CONDUCT.md). Changes that weaken the privacy defaults will not be accepted.

## 📄 License

[MIT](LICENSE) © ProbeScope contributors. All demo data is fictional.
