# MLC4P – Raspberry Pi setup

This guide sets up the Raspberry Pi 5 of the MLC4P system from a blank microSD card to a working measurement unit with Wi-Fi hotspot. Two paths are described:

- **Path A – headless via SSH:** only a host computer and a LAN cable are needed.
- **Path B – with monitor, keyboard and mouse:** the Raspberry Pi is operated directly.

Both paths end with the same result: the measurement software starts automatically at boot, and the web interface is reachable via the Pi's own Wi-Fi hotspot and via LAN.

Tested with Raspberry Pi OS **[INSERT version]** (64-bit) on a Raspberry Pi 5.

## Requirements

| Item | Path A | Path B |
|---|---|---|
| Raspberry Pi 5 with power supply (USB-C, ≥ 27 W) | ✓ | ✓ |
| microSD card (≥ 16 GB) and card reader | ✓ | ✓ |
| Host computer with Raspberry Pi Imager | ✓ | ✓ |
| LAN cable | ✓ | optional |
| Wi-Fi network with internet access (e.g., smartphone hotspot) | ✓ | ✓ |
| Monitor with micro-HDMI cable, USB keyboard and mouse | – | ✓ |

The internet connection is only needed once, for downloading the software.

## 1. Flash the microSD card (both paths)

1. Start Raspberry Pi Imager and select *Raspberry Pi 5*, *Raspberry Pi OS (64-bit)* and the microSD card.
2. Open the OS customisation settings and set:
   - **Hostname**, e.g. `mlc4p`
   - **User name and password**
   - **Wireless LAN country**, e.g. `DE`. Without a country setting, Wi-Fi stays disabled.
   - Path B, optionally: the Wi-Fi network with internet access
   - **Services → Enable SSH** (password authentication)
3. Write the card, insert it into the Raspberry Pi and connect the measurement PCB as described in the build instructions.

Note down hostname, user name and password. They are needed later and cannot be read from the running system without logging in.

---

## Path A – headless via SSH

### A1. First connection

1. Connect the Raspberry Pi directly to the host computer with the LAN cable and power it on. The first boot takes 1–2 minutes.
2. Without a DHCP server, the Raspberry Pi is reachable via its IPv6 link-local address and its hostname:
   ```bash
   ping -6 mlc4p.local
   ssh <user>@mlc4p.local
   ```
   On Windows, the name is often only resolved after `ping -6`. If the name cannot be resolved at all, see [Troubleshooting](#troubleshooting).

### A2. Static LAN address

Without a DHCP server, NetworkManager deactivates the Ethernet connection after about 45 s and the SSH session drops. Assign a static address instead:

```bash
nmcli connection show          # name of the Ethernet profile, e.g. netplan-eth0 or "Wired connection 1"
sudo nmcli connection modify "<profile>" ipv4.method manual ipv4.addresses 192.168.50.2/24 ipv6.method link-local connection.autoconnect yes
sudo nmcli connection up "<profile>"
```

The SSH session drops at this point. Set the LAN adapter of the host computer to a static address:

- **Windows:** *Control Panel → Network Connections* → right-click the Ethernet adapter → *Properties → Internet Protocol Version 4 (TCP/IPv4)* → IP address `192.168.50.1`, subnet mask `255.255.255.0`, no gateway.
- **Linux/macOS:** in the network settings, set the wired connection to manual, address `192.168.50.1/24`.

Reconnect:
```bash
ssh <user>@192.168.50.2
```

If a warning *REMOTE HOST IDENTIFICATION HAS CHANGED* appears (e.g., after re-flashing the card), remove the old key on the host computer and connect again:
```bash
ssh-keygen -R 192.168.50.2
```

### A3. Temporary internet access

Connect the Wi-Fi interface to a network with internet access. The SSH session stays active via the LAN cable.

```bash
nmcli radio wifi                       # must show "enabled"
nmcli device wifi list                 # exact network name (SSID)
sudo nmcli device wifi connect "<SSID>" password "<password>"
ping -c 2 github.com
```

If Wi-Fi is disabled or no networks are listed:
```bash
sudo raspi-config nonint do_wifi_country DE
sudo rfkill unblock wifi
sudo nmcli radio wifi on
```
For an iPhone hotspot, keep the *Personal Hotspot* screen open and enable *Maximise Compatibility*.

### A4. Install the measurement software

```bash
sudo raspi-config nonint do_i2c 0                       # enable I²C
git clone https://github.com/nicschn93/mlc4p.git ~/mlc4p
ln -s ~/mlc4p/software/host ~/4pt                       # the scripts expect the app in ~/4pt
cd ~/4pt
./setup.sh                                              # system packages, Python venv, Chart.js, I²C clock 400 kHz
sudo ./install-autostart.sh                             # systemd service 4pt-web, port 8000
```
Reboot if `setup.sh` asks for it (`sudo reboot`), then reconnect with `ssh <user>@192.168.50.2`.

### A5. Wi-Fi hotspot

Disable the temporary Wi-Fi connection and create a hotspot that starts automatically at boot:

```bash
sudo nmcli connection modify "<SSID>" connection.autoconnect no
sudo nmcli connection down "<SSID>"
sudo nmcli device wifi hotspot ifname wlan0 con-name Hotspot ssid MLC4P password "<at least 8 characters>"
sudo nmcli connection modify Hotspot connection.autoconnect yes connection.autoconnect-priority 100 802-11-wireless.powersave 2
sudo nmcli connection up Hotspot
```
`802-11-wireless.powersave 2` disables Wi-Fi power saving, which otherwise causes connection drops during long measurements. If older devices do not find the hotspot, restrict it to 2.4 GHz:
```bash
sudo nmcli connection modify Hotspot 802-11-wireless.band bg
sudo nmcli connection up Hotspot
```

Continue with [Verification](#verification).

---

## Path B – with monitor, keyboard and mouse

### B1. First start

Connect monitor (micro-HDMI port 0, next to the USB-C port), keyboard, mouse and power. After the first boot, the desktop appears; log in with the user defined in the Imager.

### B2. Internet access

If no Wi-Fi network was set in the Imager, click the network icon in the taskbar and select a network with internet access. If Wi-Fi is not available, set the country under *Menu → Preferences → Raspberry Pi Configuration → Localisation → WLAN Country* and reboot.

### B3. Enable I²C

*Menu → Preferences → Raspberry Pi Configuration → Interfaces → I2C* → enable, then confirm with *OK*.

### B4. Install the measurement software

Open a terminal (*Menu → Accessories → Terminal*):
```bash
git clone https://github.com/nicschn93/mlc4p.git ~/mlc4p
ln -s ~/mlc4p/software/host ~/4pt
cd ~/4pt
./setup.sh
sudo ./install-autostart.sh
```
Reboot if `setup.sh` asks for it.

### B5. Wi-Fi hotspot and LAN access

Create the hotspot in the terminal, using the name of your temporary Wi-Fi network as `<SSID>`:
```bash
sudo nmcli connection modify "<SSID>" connection.autoconnect no
sudo nmcli connection down "<SSID>"
sudo nmcli device wifi hotspot ifname wlan0 con-name Hotspot ssid MLC4P password "<at least 8 characters>"
sudo nmcli connection modify Hotspot connection.autoconnect yes connection.autoconnect-priority 100 802-11-wireless.powersave 2
sudo nmcli connection up Hotspot
```
Optionally, set the static LAN address for later access via cable (commands in [A2](#a2-static-lan-address)). Monitor, keyboard and mouse can be removed afterwards.

---

## Verification

After a reboot (`sudo reboot`):

1. Connect a laptop or tablet to the Wi-Fi network **MLC4P** and open `http://10.42.0.1:8000`. Via LAN cable: `http://192.168.50.2:8000`. On the Pi itself (Path B): `http://localhost:8000`.
2. On the Pi:
   ```bash
   systemctl is-active 4pt-web        # "active"
   i2cdetect -y 1                     # "48" with the measurement PCB connected
   ```
3. In the web interface: *Diagnostics → Check I²C / ADC speed* should report 400 kHz.
4. Carry out the calibration once (zero offset, PGA gains, range calibration with precision resistors, ADC input load), see [`software/host/README.md`](../software/host/README.md).

## Network access at a glance

| Connection | Address of the web interface | SSH |
|---|---|---|
| Wi-Fi hotspot **MLC4P** | `http://10.42.0.1:8000` | `ssh <user>@10.42.0.1` |
| LAN cable (host at 192.168.50.1) | `http://192.168.50.2:8000` | `ssh <user>@192.168.50.2` |
| Hostname (if mDNS works) | `http://<hostname>.local:8000` | `ssh <user>@<hostname>.local` |

## Troubleshooting

| Symptom | Cause | Remedy |
|---|---|---|
| `<hostname>.local` cannot be resolved | mDNS filtered (e.g., eduroam) or Windows name resolution | `ping -6 <hostname>.local`; via direct cable: `ping -6 ff02::1%<if>` and `netsh interface ipv6 show neighbors interface=<if>`, then `ssh <user>@fe80::…%<if>` |
| LAN connection drops every ~45 s | No DHCP server | Static address, see [A2](#a2-static-lan-address) |
| Raspberry Pi unreachable after a drop | Network stack hung | Disconnect power for 10 s, wait 90 s |
| *REMOTE HOST IDENTIFICATION HAS CHANGED* | Card re-flashed, new host key | `ssh-keygen -R <address>` on the host computer |
| `No network with SSID … found` | WLAN country not set, Wi-Fi blocked, or hotspot not visible | `do_wifi_country`, `rfkill unblock wifi`, `nmcli device wifi rescan` |
| Hotspot not visible after reboot | Autoconnect missing or other Wi-Fi profile active | `nmcli connection show`; set autoconnect as in [A5](#a5-wi-fi-hotspot) |
| `i2cdetect` shows no `48` | I²C disabled or wiring | Enable I²C, check J2 wiring (see build instructions, Table 1) |
| Web interface not reachable | Service not running | `sudo systemctl status 4pt-web`, `sudo journalctl -u 4pt-web -n 50` |
| `get_throttled` ≠ `0x0` | Insufficient power supply | Use the official power supply, not a laptop USB port |

## Updating the software

```bash
cd ~/mlc4p && git pull
sudo systemctl restart 4pt-web
```
