# T-Beam Setup Guide

When the T-Beam arrives, follow these steps to bring it into the mesh.

---

## 1. Flash Firmware
- Download latest Meshtastic firmware for T-Beam from https://meshtastic.org/downloads
- Flash via esptool or the Meshtastic web flasher at https://flasher.meshtastic.org

---

## 2. Configure Channels (all 5 at once via URL)

Open the Meshtastic web client or app, connect to the T-Beam, go to:
**Settings → Radio Config → Channels → Import**

Paste this URL (contains all 5 channels with correct PSKs):
```
https://meshtastic.org/e/#ChUSAQEaCExvbmdGYXN0KAEwAToCCA0KLRIgv-V1mPsPlB9Efts4A1ddMtpxSrMmeZvPcxVWLBWuHF8aBWNzdXNiKAEwAQoxEiDh7qmOq_MfMEnLxxcW-QL86sEf5j4MUhQKGpHQcCktBhoJQ3liZXJDcmV3KAEwAQonEiBCmHWjmvlER9UPHywWV11N9-9_2HKSUiWweBXDHS1mYhoDU09TCisSIEByCCPsV94WPcqZjUAlXqVUU1akJN3SIvYq_gVpPgwFGgdUZXN0aW5nEhMIARj6ASALKAU4AUADSAFQHmgB
```

### Channel layout:
| Slot     | Name      | Role      |
|----------|-----------|-----------|
| Primary  | LongFast  | Primary   |
| Ch 1     | csusb     | Secondary |
| Ch 2     | CyberCrew | Secondary |
| Ch 3     | SOS       | Secondary |
| Ch 4     | Testing   | Secondary |

### PSKs (hex) — for manual entry if needed:
- **csusb:**    `bfe57598fb0f941f447edb3803575d32da714ab326799bcf7315562c15ae1c5f`
- **CyberCrew:** `e1eea98eabf31f3049cbc71716f902fceac11fe63e0c52140a1a91d070292d06`
- **SOS:**      `429875a39af94447d50f1f2c16575d4df7ef7fd872925225b07815c31d2d6662`
- **Testing:**  `40720823ec57de163dca998d40255ea5545356a424ddd222f62afe05693e0c05`

---

## 3. Device Config

**Device Config → Device:**
- Role: `ROUTER_CLIENT`
- Node info broadcast: every 900s (15 min)

**Device Config → Network (WiFi):**
- Enable WiFi
- Enter home WiFi SSID and password
- This enables TCP API access (bridge can connect via IP instead of serial)

**Device Config → MQTT:**
- Enable MQTT
- Server: `mqtt.meshtastic.org`
- Username: `meshdev`
- Password: `large4cats`
- Enable uplink + downlink on LongFast channel

---

## 4. Update the Bridge

Once the T-Beam is on WiFi, get its IP from your router.

**Option A — TCP (recommended for T-Beam):**
Edit `/home/ronald/meshtastic-discord-bridge/config.py` on the Pi:
```python
CONNECTION_TYPE = "tcp"
TCP_HOST        = "192.168.1.XXX"   # T-Beam's IP address
```

**Option B — Serial:**
Plug T-Beam into Pi USB, then edit config.py:
```python
CONNECTION_TYPE = "serial"
SERIAL_PORT     = "/dev/ttyACM0"    # or ttyUSB0 — check with: ls /dev/tty*
```

Then restart the bridge:
```bash
sudo systemctl restart meshtastic-bridge.service
```

---

## 5. Antenna
- T-Beam Plus LoRa port uses **SMA male** connector
- Buy a **915 MHz** antenna for USA use
