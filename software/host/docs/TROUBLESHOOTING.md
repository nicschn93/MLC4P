# Troubleshooting

Common problems and their solutions, based on real stumbling blocks during commissioning.

## "externally-managed-environment" during pip install

```
error: externally-managed-environment
× This environment is externally managed
```

**Cause:** Debian Bookworm/Trixie blocks global pip installs (PEP 668).

**Solution:** always install into the virtual environment (`setup.sh` does this automatically):

```bash
~/4pt-venv/bin/pip install -r requirements.txt
```

Only as a last resort: `pip install --break-system-packages` (not recommended).

## `python3-fastapi` 404 during apt install

```
Err:1 http://deb.debian.org/debian trixie/main arm64 python3-starlette
  404  Not Found
```

**Cause:** Trixie was a rolling testing release; package versions change without notice and the local index becomes outdated.

**Solution:**

```bash
sudo apt update    # fresh index
sudo apt install -y python3-fastapi python3-uvicorn
```

If it fails again, install with pip into the virtual environment (`setup.sh` does it this way anyway):

```bash
~/4pt-venv/bin/pip install fastapi 'uvicorn[standard]'
```

## "GPIO not allocated" → systemd service crashes in a loop

```
RuntimeError: The GPIO channel has not been set up as an OUTPUT
```

**Cause 1:** another Python instance holds the GPIO pins. Typical case: the script was started manually with `python 4pt_web_v4.py` (or an earlier version such as `4pt_web_v3.py`) and the service was enabled in addition.

**Solution:**

```bash
# find all running instances
ps aux | grep 4pt_web | grep -v grep

# kill manual instances (all versions)
sudo pkill -f "4pt_web"

# restart the service
sudo systemctl reset-failed 4pt-web
sudo systemctl restart 4pt-web
```

The current `install-autostart.sh` does this clean-up automatically before it starts the service.

**Cause 2:** on a Pi 5 with the old `python3-rpi.gpio` (instead of `rpi-lgpio`) – this module does not work with the RP1 chip of the Pi 5.

**Solution:**

```bash
sudo apt install -y python3-rpi-lgpio
# removes python3-rpi.gpio automatically (conflict)
sudo systemctl restart 4pt-web
```

## ADS1115 not detected / web UI shows "Simulation (no ADC)"

```bash
sudo i2cdetect -y 1
# shows no address 48
sudo journalctl -u 4pt-web -n 50 --no-pager | grep -i ADS1115
# e.g. "ADS1115 not reachable ([Errno 121] Remote I/O error) → SIMULATION."
```

From version 2 on, the program checks at start-up whether the ADC responds. If not, it runs in simulation – the values shown are then **not measured**.

Checklist:

1. **Check and repair the I²C configuration:**
   ```bash
   grep -i i2c /boot/firmware/config.txt
   ```
   Expected: exactly `dtparam=i2c_arm=on` and `dtparam=i2c_arm_baudrate=…`. Typical errors: double commas (`dtparam=i2c_arm=on,,i2c_arm_baudrate=…`), a wrong clock (e.g. `10000` = 10 kHz) or an additional software I²C `dtoverlay=i2c-gpio,bus=1,i2c_gpio_sda=2,i2c_gpio_scl=3` that collides with the hardware I²C on the same pins. Repair (creates a backup `config.txt.bak-<date>`):
   ```bash
   cd ~/4pt
   I2C_BAUDRATE=100000 ./setup.sh --i2c-only    # test with 100 kHz first
   sudo reboot
   sudo i2cdetect -y 1                           # 48 must appear
   sudo systemctl restart 4pt-web
   ```
   If everything works, switch to 400 kHz with `./setup.sh --i2c-only` and check again.

2. **Wiring:** SDA to GPIO 2 (pin 3), SCL to GPIO 3 (pin 5), VDD to 3.3 V, GND to GND, ADDR to GND (for 0x48).

3. **Pull-ups:** the MLC4P PCB has 4.7 kΩ pull-ups (R9, R10). With other ADS1115 modules: some have pull-ups, some do not; if nothing is found, add 4.7 kΩ between SDA and 3.3 V and between SCL and 3.3 V.

4. **User in the i2c group?**
   ```bash
   groups | grep i2c
   # if empty: sudo usermod -aG i2c $USER and log out and in once
   ```

## Smartphone hotspot (iPhone) not found

```
Error: No network with SSID '<hotspot name>' found.
```

**Solutions, in order:**

1. **Keep the hotspot page open on the iPhone** – iPhones switch the hotspot off after about 90 s if no device is connected.

2. **Rescan and connect immediately** (in one command, so that the hotspot does not go to sleep in between):
   ```bash
   sudo nmcli device wifi rescan && sleep 3 && \
       sudo nmcli device wifi connect "<hotspot name>" password "<password>"
   ```

3. **5 GHz problem:** the iPhone hotspot uses 5 GHz by default, which the Pi 3/Zero 2 W cannot use. On the iPhone: Settings → Personal Hotspot → **"Maximise Compatibility"** on.

4. **Apostrophe check:** copy the SSID from `nmcli device wifi list` – some iPhones use typographic apostrophes (’) instead of ASCII (').

## Captive portal in a university Wi-Fi

Public Wi-Fi networks often redirect to a login page (HTTP/HTTPS redirect). `apt` and `wget` cannot get through without a browser.

**Solutions:**

- A **phone hotspot** is usually the quickest workaround.
- **USB tethering** from the phone to the Pi (no Wi-Fi needed).
- **eduroam** on the Pi needs WPA2-Enterprise with username and password – complex to set up and only worth it if the Pi runs permanently at the university.

## Service is "active (running)", but nothing works

Sometimes `systemctl status` is called too early and shows `active` although the script crashes after 1–2 s.

**Test for longer:**

```bash
sleep 5 && sudo systemctl status 4pt-web --no-pager
```

If the restart counter is high (`restart counter is at N`), the service is in a restart loop. Look at the logs:

```bash
sudo journalctl -u 4pt-web -n 50 --no-pager
```

Break the loop for diagnosis:

```bash
sudo systemctl stop 4pt-web
sudo systemctl reset-failed 4pt-web
# start manually and see the error directly:
source ~/4pt-venv/bin/activate
python ~/4pt/4pt_web_v4.py
```

## Plot is empty / Chart.js does not load

The browser console (F12) shows:

```
GET http://<pi-ip>:8000/static/chart.umd.min.js 404 Not Found
```

**Solution:** Chart.js is missing in the `static/` folder:

```bash
cd ~/4pt
mkdir -p static
wget -O static/chart.umd.min.js \
    https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js
sudo systemctl restart 4pt-web
```

## Port 8000 in use

```
[Errno 98] Address already in use
```

**Who holds the port?**

```bash
sudo lsof -i :8000
# or
sudo ss -tlnp | grep :8000
```

Usually an old manual instance or a duplicate service:

```bash
sudo pkill -f "4pt_web"
sudo systemctl restart 4pt-web
```

## Auto-range switches between ranges

The program selects the range from the measured resistance of the external circuit, with hysteresis; a series always stays in one range. If the range nevertheless changes in continuous mode, the contact is usually unstable (warning "Current changed during the point"). Remedy: hold the probe head still or use a test stand, or fix the range manually (100/1k/10k/100k). The threshold can be changed with `auto_ratio` (`POST /api/settings`).

## High-resistance samples (≳ 100 kΩ) are noisy

At 3.3 V only ≈ 3 µA flow through 1 MΩ; the current noise in the measurement circuit (≈ 0.2 µA) is then the limiting factor, independent of the shunt.

- Extend the measurement window (**Acquisition → Integration time** 200 or 500 ms).
- I²C at 400 kHz (more conversions per window), see `docs/HARDWARE.md`.
- Short, twisted leads; locate the noise source with **Diagnostics → Raw data capture** (FFT).

## Systematic deviation (e.g. +1 % in all measurements of one range)

Almost always a wrong range value in `calibration.json` (e.g. from version 1 or 2). Recalibrate the range (notes in the calibration dialog) and check in the mode **Resistor validation**. The column "Cal. needed" of the results table shows which range value would have made the measurement exact.

## Deviation grows with the sample resistance (values too low at 100 kΩ … 1 MΩ)

Typical of a leakage current or offset in the current path (FORCE−). Leave the probe head open, **Diagnostics → Run diagnostics**: if the current shows a few µA in all ranges, clean the board (flux residues between the ADS1115 pins) and run **Calibration → Measure zero (open)**.

## Deviation in the high ranges depends on the measured object (ADC input load)

The ADC inputs load the shunt and the sense inputs (model in `docs/HARDWARE.md`). Version 4 corrects the shunt load in every measurement and solves the whole network during calibration. The sense load on R2 remains in the measurement and is shown in the validation as "Model".

- First check that **Calibration → 4 ADC input load** has been measured and saved. The note under the switch **ADC input load on FORCE−** shows "Measured input model".
- In the validation, the column **Residual** counts: values above about 0.05 % at R2 ≤ 100 kΩ indicate calibration or wiring errors.
- Implausible result of the ADC load step (warning "implausible fit", χ²/dof ≫ 1, all settings deviate in the same direction): check R1 + R2 + R3, recalibrate the 100 kΩ range with R2 = 1 kΩ and save, repeat the measurement with 10 s per PGA setting. Deviations only at ±4.096/±6.144 V ("not in fit") are known and not critical.
- Comparison **Circuit model / Off**: with a low-impedance chain (R2 ≤ 1 kΩ) both must be almost equal (< 0.05 %).

## Large errors in all ranges, current without sample ≠ 0: defective MOSFET

A BSS138 with a damaged gate oxide (ESD during soldering or plugging) forms a path FORCE− → gate → GPIO (≈ 1–10 kΩ). Symptoms: the 100 Ω range is ≈ 1 % off, the larger ranges by 10 % to > 100 %, "Cal. needed" is implausible (e.g. 888 Ω for the 1 kΩ range).

Check with a multimeter (Pi switched off and disconnected):

1. Drain–gate of each MOSFET (Q1–Q4): intact > 1 MΩ, defective a few kΩ.
2. J1 pin 4 (FORCE−) to J2 pin 2 (GND) with the probe head open: intact high-impedance (≫ 100 kΩ, all MOSFETs off), defective a few kΩ (e.g. 12 kΩ).

Remedy: replace all four MOSFETs (or the board); use a grounding wrist strap (through 1 MΩ to ground) when soldering and plugging. Then recalibrate.
