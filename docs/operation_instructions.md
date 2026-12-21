# Operation instructions

How to use the finished MLC4P-System. Corresponds to the "Operation instructions" section of the article. Installation and network setup are described in [`setup.md`](setup.md).

## Start-up

1. Connect the official Raspberry Pi 27 W USB-C power supply. The Raspberry Pi boots and the systemd service `4pt-web` starts the measurement software (`4pt_web_v4.py` in `~/4pt`).
2. Open the web interface in a browser:
   - LAN: set the computer to the static address 192.168.50.1 and open <http://192.168.50.2:8000>.
   - Wi-Fi: connect to the access point of the Raspberry Pi and open <http://10.42.0.1:8000>.
3. The Raspberry Pi has no real-time clock. Set the time before calibration and measurements, because it is written to file names and metadata: `sudo date -s "YYYY-MM-DD hh:mm:ss"` (over SSH).

## Sample preparation and placement

- Place the sample on a stable, flat surface. Put the probe head as centrally as possible on the sample, with the pin row parallel to the longest edge, to keep the boundary corrections small.
- Place the probe head perpendicular to the surface and apply a light, steady pressure so that the spring-loaded tips compress by about 1 mm.
- Electrodes coated on a metal current collector cannot be measured directly: most of the current flows through the foil. Use free-standing films or coatings on an insulating substrate.

## Measurement

1. **Range.** In "RANGE", select a fixed range (100, 1k, 10k, 100k) or "Auto". In auto mode the software determines the resistance of the external circuit and selects the largest shunt with R_range ≤ R_ext/30; a measurement series keeps the range it selected at its start.
2. **Sample parameters.** Enter the sample shape and dimensions and the probe head in "PARAMETERS"; the software applies the lateral correction after Smits (circle or centred rectangle) and, for thick layers, the thickness correction after Weller. The layer thickness (in µm) is needed to convert sheet resistance into resistivity and conductivity. "Rolling Window (σ)" sets the smoothing of the display. Recurring settings can be stored as named sample profiles.
3. **Continuous measurement.** "Start" under "CONTINUOUS" shows resistance, sheet resistance and conductivity live (about 2 points per second).
4. **Measurement series.** Enter the duration in "SERIES" and press "Start Series". When the series ends, the "Series Result" dialog shows the time-averaged results with confidence interval (Student t), minimum and maximum.
5. **Export.** "CSV" / "Export CSV" saves the raw values (shunt and probe voltage, current, zero values, PGA settings, flags) and the derived quantities; settings and metadata are written to an accompanying JSON file. See [`data/README.md`](../data/README.md) for the column definitions.

## Calibration

Calibrate before first use and after any change to the measurement PCB, the shunts, the MOSFETs or the connection J2. Mechanical changes (enclosure, probe head, cables) do not affect the calibration. The "Calibration" dialog guides through four steps with a three-resistor chain R1–R2–R3 (R1 = R3 emulate the contact resistances) whose middle resistor R2 has been measured in four-wire mode:

1. **PGA alignment:** R1 = R3 = 1 kΩ, R2 = 100 Ω. Must be saved before step 3.
2. **Zero adjustment:** probe connector open.
3. **Range resistors:** 100 Ω range with R2 = 100 Ω, the other ranges with R2 = 1 kΩ, one after another without re-plugging.
4. **ADC input load:** R2 = 1 MΩ; enter the sum R1 + R2 + R3. Takes about 2.5 min.

The result is stored in `calibration.json`; back it up after each calibration, e.g. `scp pi@<IP>:~/4pt/calibration.json .`

## Shut-down

Run `sudo shutdown -h now` and disconnect the power supply only after the status LED of the Raspberry Pi has turned red; otherwise calibration and settings files on the SD card can be corrupted.

## Troubleshooting

| Symptom | Likely cause | Remedy |
|---|---|---|
| Web interface not reachable over LAN | Computer not on 192.168.50.x | Set the static address 192.168.50.1/24 on the computer, see [`setup.md`](setup.md) |
| ADC not found (`0x48` missing in `i2cdetect -y 1`) | I²C disabled or wiring of J2 | Enable I²C (`raspi-config`), check SDA/SCL and 3.3 V/GND |
| Large scatter between placements | Contact of the spring-loaded pins | Place the probe head again; the column `R_outer_Ohm` (resistance outside the sense probes) indicates the contact quality |
| Flag `overrange` or `unstable` | Range too small, or signal close to full scale | Use "Auto" or a larger range |
| Wrong time stamps | No real-time clock | Set the time with `sudo date -s` |

More software-related problems are covered in [`software/host/docs/TROUBLESHOOTING.md`](../software/host/docs/TROUBLESHOOTING.md).
