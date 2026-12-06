# Hardware guide

![hardware](img/hardware.png)

## Choosing an adapter

You need a USB Wi-Fi adapter whose driver supports **monitor mode** and reports signal strength in the Radiotap header.

| Chipset | Bands | Driver | Notes |
|---|---|---|---|
| MediaTek MT7612U / MT7610U | 2.4 + 5 GHz | `mt76x2u` (in kernel) | Good default (e.g. Alfa AWUS036ACM) |
| Atheros AR9271 | 2.4 GHz | `ath9k_htc` (in kernel) | Very reliable, 2.4 GHz only (e.g. Alfa AWUS036NHA) |
| Realtek RTL88xx | 2.4 + 5 GHz | out-of-tree | Works but needs DKMS drivers; not covered here |

Check support:

```bash
iw phy | grep -B2 -A10 "Supported interface modes" | grep -E "Wiphy|monitor"
```

The Raspberry Pi's built-in Broadcom/Cypress chip needs patched firmware for monitor mode and is not recommended.

## Antenna and placement

* Higher, central, line-of-sight placement hears more phones; metal enclosures hurt range.
* A 5 dBi omni antenna is a good default. Directional antennas make zone estimates meaningless.

## Power

Pi 4/5 need 5 V / 3 A. A USB GPS plus a high-gain adapter can draw noticeable current: use a good supply or a powered USB hub.

## GPS (optional)

```bash
sudo apt install gpsd gpsd-clients
sudo systemctl enable --now gpsd     # then point it at /dev/ttyACM0 (see /etc/default/gpsd)
gpsmon                               # should show a fix outdoors
probescope capture --iface wlan1 --gps ...
```
