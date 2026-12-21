# MLC4P – 4-Point Probe Web UI (Version 4)

Browser-based measurement interface for the MLC4P four-point probe on a Raspberry Pi. Live plot, auto-range, measurement series with statistics, geometry correction, calibration, resistor validation and CSV export, all through a web front end without a display on the Pi.

Program: `4pt_web_v4.py` (version 4, shown at the top of the interface). Changes since versions 1–3: see [`CHANGELOG.md`](CHANGELOG.md).

Designed for **mobile measurements**: the Pi opens its own Wi-Fi access point, and a tablet or laptop connects to it and controls the measurement in the browser.

## Features

- Live measurement with dual-axis plot (resistance and conductivity) and σ band
- Averaging over whole mains periods (20–500 ms per channel), offset correction with the current switched off, uncertainty per measurement point
- Auto-range over four shunt resistors (100 Ω / 1 k / 10 k / 100 k) based on the measured resistance of the external circuit; a series stays in one range
- Auto-PGA for the ADS1115 with alignment of the six gain settings
- Probe head selection (MLC4P s = 2.5 mm, GP Solar 4-TEST s = 1.5 mm, user-defined) with lateral correction (Smits: circle, rectangle) and thickness correction; sample profiles
- Measurement series with mean, σ, CI₉₅ (t distribution), min/max
- Validation mode for the resistor chain R1–R2–R3: comparison with the reference value (Keithley 2100 specification stored), range sweep, results table, ZIP export for evaluation
- Calibration: PGA alignment, range calibration with a reference per range, measurement of the ADC input load per PGA setting, zero adjustment (offset and leakage current) with the probe head open
- Model of the ADC input stage (Z_diff, Z_cm, common-mode voltage V_cm) fitted from a measurement; correction of the shunt load in every measurement, network calculation of the chain during calibration, expected deviation in the validation; can be switched off
- Diagnostics: supply, leakage currents per range, I²C clock and conversion rate, raw-data recording for noise analyses
- CSV export (live history and series) with raw values, range, PGA, uncertainty; metadata as JSON
- Responsive UI for tablet, phone and laptop
- Simulation without hardware (`MLC4P_SIM=1`, sample resistance `MLC4P_SIM_R`)
- Autostart at boot via systemd

## Hardware

See [`docs/HARDWARE.md`](docs/HARDWARE.md) for pinout, ADS1115 wiring and range mapping.

| Component    | Value                                         |
|--------------|-----------------------------------------------|
| Pi           | Raspberry Pi 4 or 5 (tested on Pi 5)          |
| ADC          | ADS1115 (I²C, address 0x48)                   |
| Range switch | 4× BSS138 (low side) on BCM 17, 27, 22, 24    |
| Shunts       | 100 Ω / 1 kΩ / 10 kΩ / 100 kΩ, 0.1 %, thin film |
| Probe        | Four-point probe head via LEMO 0B (force/sense) |

## Quick start

The complete setup of a fresh Raspberry Pi (headless via SSH or with monitor and keyboard) is described in [`docs/setup.md`](../../docs/setup.md) at the top level of the repository.

### 1. Clone the repository

The software is in the MLC4P repository under `software/host/`. So that all paths in this guide and in `install-autostart.sh` (`~/4pt`) apply unchanged, the folder is linked to `~/4pt`:

```bash
cd ~
git clone https://github.com/nicschn93/mlc4p.git mlc4p
ln -s ~/mlc4p/software/host ~/4pt
cd ~/4pt
```

### 2. Run the setup

```bash
chmod +x setup.sh
./setup.sh
```

The script installs apt packages (ADS1115/GPIO drivers), creates a Python virtual environment, installs FastAPI/uvicorn and downloads Chart.js for offline use. It needs internet access once.

### 3. Start the app

```bash
source ~/4pt-venv/bin/activate
python 4pt_web_v4.py
```

Open `http://<pi-ip>:8000` in a browser.

### 4. Set up autostart (optional)

```bash
sudo ./install-autostart.sh
```

From now on the service starts automatically at boot. Status:

```bash
sudo systemctl status 4pt-web
sudo journalctl -u 4pt-web -f
```

When switching to a new program version, run `install-autostart.sh` again so that the service starts `4pt_web_v4.py`.

### 5. Calibrate

In the web UI, in this order (details in [`CHANGELOG.md`](CHANGELOG.md) and [`docs/HARDWARE.md`](docs/HARDWARE.md)):

1. **Diagnostics → Check I²C / ADC speed** – should show 400 kHz (set by `setup.sh`).
2. **Diagnostics → Run diagnostics** with the probe head open – leakage currents per range.
3. **Calibration → 1 PGA factors** – needs a stable voltage of 0.05–0.23 V (e.g. R1 = R3 = 1 kΩ, R2 = 100 Ω), then **Save**.
4. **Calibration → 2 Zero** with the connector open.
5. **Calibration → 3 Range resistors** – chain R1 = R3 = 100 Ω; R2 = 100 Ω for the 100 Ω range, R2 = 1 kΩ for the other ranges. Enter the value from a precision DMM (four-wire), then **Save**.
6. **Calibration → 4 ADC input load** with R2 ≈ 1 MΩ (enter the sum R1 + R2 + R3), then **Save** – the ranges are recalculated with the measured model.
7. Check in the mode **Resistor validation** (range sweep; columns "Model" and "Residual").

## Pi access point for mobile use

So that the Pi works independently of a Wi-Fi network, it opens its own access point:

```bash
sudo nmcli device wifi hotspot ssid MLC4P password "YOUR_PASSWORD" ifname wlan0
sudo nmcli connection modify Hotspot connection.autoconnect yes
sudo nmcli connection modify Hotspot connection.autoconnect-priority 100
```

The Pi is then reachable at `http://10.42.0.1:8000` as soon as the tablet or laptop is connected to `MLC4P`.

Show a QR code for the connection:

```bash
sudo nmcli device wifi show-password
```

## Configuration

Most settings are made and stored in the web UI. Fixed defaults are at the top of `4pt_web_v4.py`:

```python
GPIO_MAP = {100: 17, 1000: 27, 10000: 22, 100000: 24}   # range → BCM pin
PROBE_HEADS = {"mlc4p": {"s_mm": 2.5}, "gp4test": {"s_mm": 1.5}}   # probe heads
DEFAULT_SETTINGS = {
    "integration_s": 0.1,     # measurement window per channel (whole mains periods)
    "offset_mode": "point",   # sense zero measurement: "point", "periodic", "off"
    "auto_ratio": 30.0,       # auto-range: R_shunt ≤ R_external / 30
    "adc_load_mode": "model", # ADC load at FORCE−: "model" or "off"
    ...
}
REFERENCE_INSTRUMENTS = {...}  # reference DMM for the validation (Keithley 2100)
```

Files stored in the program folder (device-specific, not in git):

| File                      | Content                                                 |
|---------------------------|---------------------------------------------------------|
| `calibration.json`        | Range values, PGA factors, ADC load, zero adjustment    |
| `settings.json`           | Measurement settings, geometry, validation information  |
| `profiles.json`           | Sample profiles                                         |
| `validation_results.json` | Results of the validation mode                          |

A `calibration.json` from versions 1–3 is taken over at the first start and rewritten in the version 4 format at the next save. The ranges must be recalibrated with version 4 (note "recalibrate" in the dialog); the PGA factors remain valid.

## Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│  Browser (tablet/laptop)                                          │
│  ┌──────────────────┐  ┌──────────────────┐  ┌────────────────┐  │
│  │  Live chart      │  │  Metric tiles    │  │  Series modal  │  │
│  │  (Chart.js)      │  │  (R, R_s, σ)     │  │  + stats       │  │
│  └────────▲─────────┘  └────────▲─────────┘  └────────────────┘  │
│           │                     │                                  │
│        WebSocket           REST calls                              │
│           │                     │                                  │
└───────────┼─────────────────────┼──────────────────────────────────┘
            │                     │
┌───────────▼─────────────────────▼──────────────────────────────────┐
│  FastAPI / uvicorn  (port 8000)                                    │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │  MeasurementController (thread)                              │   │
│  │   ├── take_single_measurement()                              │   │
│  │   ├── auto-range, auto-PGA                                   │   │
│  │   ├── RollingStats (mean/σ/CI₉₅)                             │   │
│  │   └── broadcast() → asyncio.Queue → WebSocket                │   │
│  └────────┬────────────────────────────┬───────────────────────┘   │
│           │                            │                            │
│           ▼                            ▼                            │
│   ADS1115 (I²C, single-shot)   GPIO (rpi-lgpio)                     │
└─────────┬──────────────────────────────┬───────────────────────────┘
          │ I²C                          │ GPIO BCM 17/27/22/24
          ▼                              ▼
   ┌──────────────┐              ┌─────────────────┐
   │   ADS1115    │              │  Range switch   │
   │   (4 ch.)    │              │  100/1k/10k/100k│
   └──────┬───────┘              └────────┬────────┘
          └─────┬────────────────┬────────┘
                ▼                ▼
             Probe (four-point configuration)
```

## Tech stack

| Layer       | Technology                                        |
|-------------|---------------------------------------------------|
| Backend     | Python 3.11+, FastAPI, uvicorn, smbus, rpi-lgpio  |
| Frontend    | Vanilla JS, Chart.js (served locally), CSS Grid   |
| Transport   | REST (control), WebSocket (live stream)           |
| Deployment  | systemd service, optional NetworkManager hotspot  |

## Documentation

- [`docs/HARDWARE.md`](docs/HARDWARE.md) — pinout, ADS1115 wiring, range mapping
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) — step by step from a fresh Pi OS to a working device
- [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md) — common problems (GPIO conflicts, Trixie quirks, captive portal)
- [`docs/API.md`](docs/API.md) — REST endpoints and WebSocket message format
- [`CHANGELOG.md`](CHANGELOG.md) — changes from version 1 to 4

## License

MIT, see [`LICENSES/MIT.txt`](../../LICENSES/MIT.txt) and [`LICENSE.md`](../../LICENSE.md).
