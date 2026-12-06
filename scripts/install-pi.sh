#!/usr/bin/env bash
# Install ProbeScope on Raspberry Pi OS / Debian. Run from the repository root.
set -euo pipefail

echo "==> system packages"
sudo apt-get update
sudo apt-get install -y python3-venv python3-pip iw iproute2 libpcap0.8 gpsd gpsd-clients

echo "==> virtual environment"
python3 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip
pip install -e .

echo "==> adapters with monitor-mode support:"
for phy in $(iw phy | awk '/^Wiphy/{print $2}'); do
  if iw phy "$phy" info | grep -q "\* monitor"; then echo "  $phy: monitor OK"; else echo "  $phy: no monitor mode"; fi
done

cat <<'MSG'

Done. Next:
  probescope demo && probescope report --tiles dark --out report/     # try it with synthetic data
  sudo .venv/bin/probescope capture --iface wlan1 --enable-monitor --sensor-id my-sensor --lat 0 --lon 0

Read docs/PRIVACY_AND_LEGAL.md before deploying.
MSG
