# Deployment

Step-by-step guide from a fresh Pi OS image to a working mobile measurement device. The complete first setup, including headless access over SSH, the static LAN address and the Wi-Fi access point, is described in [`docs/setup.md`](../../../docs/setup.md) at the top level of the repository; this file summarises the software side.

## Requirements

- Raspberry Pi 4 or 5 with an SD card (≥ 8 GB)
- Pi OS Bookworm or Trixie (Lite is sufficient, no desktop needed)
- Internet access once (Wi-Fi, tethering or Ethernet)
- ADS1115 and range switch wired as described in [`HARDWARE.md`](HARDWARE.md)

## 1. Flash Pi OS and initial setup

Raspberry Pi Imager with "Pi OS Lite" (64-bit) → enable SSH, set the credentials of a first Wi-Fi network and the Wi-Fi country, user `pi` and password.

Log in (hostname as set in the Imager):

```bash
ssh pi@<hostname>.local
```

Update the system:

```bash
sudo apt update && sudo apt upgrade -y
```

## 2. Clone the repository

```bash
cd ~
git clone https://github.com/nicschn93/mlc4p.git mlc4p
ln -s ~/mlc4p/software/host ~/4pt
cd ~/4pt
```

## 3. Run the setup

```bash
chmod +x setup.sh
./setup.sh
```

What it does:

- apt packages: `python3-full`, `python3-smbus`, `python3-rpi-lgpio`, `i2c-tools`
- virtual environment in `~/4pt-venv` with `--system-site-packages`
- `fastapi` and `uvicorn[standard]` installed into the environment with pip
- I²C enabled in `config.txt` (if not already) and set to 400 kHz (`dtparam=i2c_arm_baudrate=400000`; `I2C_BAUDRATE=100000 ./setup.sh` for 100 kHz). Faulty I²C entries are repaired; to run only this step: `./setup.sh --i2c-only`
- user added to the groups `gpio` and `i2c`
- Chart.js 4.4.1 downloaded to `static/chart.umd.min.js`
- `i2cdetect` sanity check for the ADS1115

If new groups were set or I²C was newly enabled:

```bash
sudo reboot
```

## 4. Test manually

```bash
source ~/4pt-venv/bin/activate
cd ~/4pt
python 4pt_web.py
```

Find the IP address in another terminal:

```bash
hostname -I
```

In the browser (laptop or tablet in the same network):

```
http://<pi-ip>:8000
```

Status pill at the top right:

- **🟢 Hardware live** → ADS1115 and GPIO work
- **🟠 Simulation** → no hardware detected (or I²C not active)

Check under **Diagnostics → Check I²C / ADC speed** that the bus runs at 400 kHz.

If everything works: Ctrl+C in the Pi terminal.

## 5. Set up autostart

```bash
sudo ./install-autostart.sh
```

What it does:

- systemd unit in `/etc/systemd/system/4pt-web.service`
- service enabled (autostart at boot) and started
- IP addresses printed

Verify:

```bash
sudo systemctl status 4pt-web
sudo journalctl -u 4pt-web -f
```

After `sudo reboot` the web UI should be reachable without login after about 30 s.

## 6. First calibration

Needed: a resistor chain R1–R2–R3 with sense taps at R2, and resistors of 100 Ω, 1 kΩ and ≈ 1 MΩ (for R2) as well as 100 Ω and 1 kΩ (for R1/R3), measured with a precision DMM in four-wire mode (e.g. Keithley 2100). For the validation, additionally 10 kΩ and 100 kΩ.

1. **Diagnostics → Run diagnostics** with the probe head open: check the leakage currents per range (expected ≈ 0).
2. **Calibration → 1 Measure PGA factors** (voltage 0.05–0.23 V, e.g. R1 = R3 = 1 kΩ, R2 = 100 Ω), **Save**.
3. **Calibration → 2 Measure zero (open)** without a sample.
4. **Calibration → 3 Range resistors** (enter R1 = R3 = 100 Ω): 100 Ω range with R2 = 100 Ω; 1 kΩ, 10 kΩ and 100 kΩ ranges with R2 = 1 kΩ. Enter the DMM value of R2, **Measure**, finally **Save**.
5. **Calibration → 4 ADC input load** with R2 ≈ 1 MΩ, enter the sum R1 + R2 + R3, **Measure ADC load** (3–10 s per PGA setting), **Save**.
6. Check: mode **Resistor validation**, enter R2 and its reference value, **Run sweep**, export the results as ZIP.

## 7. Pi access point for mobile use

So that the Pi works independently of a Wi-Fi network (in the lab, inside a glovebox, on the move), it opens its own access point:

```bash
sudo nmcli device wifi hotspot \
    ssid "MLC4P" \
    password "YOUR_PASSWORD" \
    ifname wlan0

sudo nmcli connection modify Hotspot connection.autoconnect yes
sudo nmcli connection modify Hotspot connection.autoconnect-priority 100
```

Optional: change the default subnet (in case of a conflict with another network):

```bash
sudo nmcli connection modify Hotspot ipv4.addresses 192.168.42.1/24
```

Show a QR code for joining the access point:

```bash
sudo nmcli device wifi show-password
```

From now on:

1. Switch on the Pi
2. Wait about 30 s
3. Connect the tablet or laptop to the Wi-Fi network **MLC4P**
4. Browser: `http://10.42.0.1:8000` (default address of the NetworkManager hotspot)
5. Measure

## 8. Clone the SD card as a master image (optional)

For several devices of the same build:

```bash
# On the laptop (with SD card reader):
sudo dd if=/dev/sdX of=4pt-master.img bs=4M status=progress
# Shrink with PiShrink (optional):
sudo pishrink.sh 4pt-master.img

# Write to a new SD card:
sudo dd if=4pt-master.img of=/dev/sdY bs=4M status=progress conv=fsync
```

`calibration.json` is specific to each device – calibrate every cloned device again.

After booting: change the hostname (`sudo raspi-config` → System Options → Hostname) and regenerate the SSH host keys if needed:

```bash
sudo rm /etc/ssh/ssh_host_*
sudo dpkg-reconfigure openssh-server
```

## 9. Pull updates from the repository

```bash
cd ~/mlc4p
git pull
sudo systemctl restart 4pt-web
```

If dependencies changed (`requirements.txt`):

```bash
~/4pt-venv/bin/pip install -r ~/4pt/requirements.txt
sudo systemctl restart 4pt-web
```

### Switching to version 4 (`4pt_web.py`)

If version 4 is already installed under its former name `4pt_web_v4.py` (up to repository release v1.0.0), the service still points to that file. After updating, run `sudo ./install-autostart.sh` once; otherwise the service does not start. A new calibration is not necessary.

From version 2 or 3 (I²C is already set up):

```bash
cd ~/4pt                                      # copy 4pt_web.py and the scripts here
chmod +x setup.sh install-autostart.sh        # needed after copying from Windows
sudo ./install-autostart.sh                   # the service now starts 4pt_web.py
```

From version 1 (same file name `4pt_web.py`, which is overwritten), additionally beforehand:

```bash
./setup.sh                                    # sets, among other things, the I²C clock to 400 kHz
sudo reboot
```

Then recalibrate (section 6). The existing `calibration.json` is taken over and rewritten in the new format at the next save. Older program files (`4pt_web_v2.py`, `4pt_web_v3.py`) can stay in the folder; the service only starts the version set in `install-autostart.sh` (`SCRIPT_NAME`).
