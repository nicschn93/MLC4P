# Software

The MLC4P system has no separate microcontroller firmware: the ADS1115 ADC and the
range-switching MOSFETs are driven directly over I²C/GPIO by the host software running
on the Raspberry Pi 5.

| Folder | Content |
|---|---|
| [`host/`](host) | Measurement software (FastAPI web server + browser UI): acquisition, auto-range, calibration, geometry correction, sample profiles, conductivity calculation. Current version: `4pt_web_v4.py` (v4.1) |
| [`host/docs/`](host/docs) | API reference, deployment, hardware wiring, troubleshooting |
| [`host/legacy/`](host/legacy) | Earlier software versions (v2, v3), kept for traceability |

All software is licensed under the [MIT License](../LICENSES/MIT.txt). Each source file carries an SPDX header:

```python
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Nicolas Schneider, Jens Meyer; University of Stuttgart, Institute for Photovoltaics (IPV) - Chair for Electrical Energy Storage Systems
```

Third-party components (e.g. Chart.js 4.4.1, MIT) keep their own licenses, see [`docs/third_party.md`](../docs/third_party.md).

## Installation

The complete setup of the Raspberry Pi 5, from flashing the microSD card to the Wi-Fi hotspot, is described in
[`docs/setup.md`](../docs/setup.md) (headless via SSH or with monitor and keyboard). Short version for an already
configured Raspberry Pi with internet access:

```bash
cd ~
git clone https://github.com/nicschn93/mlc4p.git mlc4p
ln -s ~/mlc4p/software/host ~/4pt     # scripts expect the app in ~/4pt
cd ~/4pt
./setup.sh                            # apt packages, venv, Python deps, Chart.js download
sudo ./install-autostart.sh           # optional: systemd service, starts on boot (port 8000)
```

Device-specific runtime files (`calibration.json`, `settings.json`, `profiles.json`,
`validation_results.json`, measurement CSVs) are created on the device and are not
tracked (see the root [`.gitignore`](../.gitignore)).

Dependencies: [`host/requirements.txt`](host/requirements.txt). Developer notes:
[`host/README.md`](host/README.md), [`host/docs/DEPLOYMENT.md`](host/docs/DEPLOYMENT.md) and
[`host/docs/TROUBLESHOOTING.md`](host/docs/TROUBLESHOOTING.md).

## Usage

Open `http://<raspberry-pi-ip>:8000` in a browser on the same network. See
[`host/README.md`](host/README.md) for measurement, calibration and validation workflows.

## Testing without hardware

The software runs in a physical simulation if no ADC is found or if `MLC4P_SIM=1` is set (sample resistance `MLC4P_SIM_R`); see [`host/README.md`](host/README.md). On the device, the build is checked with reference resistors, see [`docs/validation.md`](../docs/validation.md).
