# Hardware

## Overview

```
┌─────────────────────┐
│   Raspberry Pi      │
│                     │
│   I²C-1 ───────────────────┐
│   GPIO 17 ────┐            │
│   GPIO 27 ──┐ │            │
│   GPIO 22 ┐ │ │            │
│   GPIO 24 ┐│ │ │           │
│           │││ │ │          ▼
└───────────┼┼┼┼┼┼──────────────────┐
            ││││││   ADS1115       │
            ││││││   (0x48)         │
            ││││││                  │
            ▼▼▼▼ ▼▼                  │
  ┌────────────────────┐     AIN0   │
  │   Range switch     │ ◄─── AIN1  │
  │  100 / 1k / 10k    │     AIN2 ──┤
  │  / 100k shunt R    │     AIN3   │
  └──────────┬─────────┘            │
             │                       │
             └──┬───┬────────────────┘
                ▼   ▼
         ┌──────────────────┐
         │ Four-point probe │
         │                  │
         │  F+  S+  S-  F-  │
         └──┬───┬───┬───┬───┘
            │   │   │   │
          Sample under test
```

## ADS1115 channel mapping

| ADC pin | Net       | Measurement in `4pt_web_v4.py`                               |
|---------|-----------|--------------------------------------------------------------|
| AIN0    | SENSE+    | `probe`: AIN0 − AIN1 differential (voltage across the sample) |
| AIN1    | SENSE−    |                                                              |
| AIN2    | FORCE+ = 3.3 V | `supply`: AIN2 to GND (supply, diagnostics); `force`: AIN2 − AIN3 (voltage across the whole sample circuit, for auto-range and outer resistance) |
| AIN3    | FORCE−    | `shunt`: AIN3 to GND = voltage across shunt + MOSFET → current |

Current: `I = U(AIN3) / R_range,cal`, corrected for the current into the ADC input (see below); resistance: `R = U(AIN0−AIN1) / I`. Conversions run in single-shot mode at 860 SPS; each channel is averaged over a window of whole mains periods (default 100 ms). The gain (PGA) is selected automatically per channel (up to 90 % of the full-scale range).

### ADC input stage (loading of shunt and sense)

The ADS1115 has switched-capacitor inputs. Only the inputs that are being converted are loaded: AIN3 during the shunt measurement, AIN0/AIN1 during the sense measurement. Averaged over time, the input stage behaves per PGA setting like:

- Z_diff between the converted inputs (single-ended: to GND), datasheet SBAS444 typ. 22 MΩ (±6.144 V) … 0.71 MΩ (±0.512/±0.256 V);
- Z_cm from each converted input to an internal common-mode voltage V_cm, datasheet typ. 10 MΩ (±6.144 V) … 3 MΩ (±1.024 V), 100 MΩ (±0.512/±0.256 V).

Current drawn from a node measured single-ended:

    I_ADC = U/Z_diff + (U − V_cm)/Z_cm

If U is below V_cm, the ADC feeds current into the node through Z_cm. At U ≈ 0.3 V the load at ±1.024 V and ±2.048 V is therefore about ten times smaller than Z_diff ∥ Z_cm, and at ±4.096 V and ±6.144 V even negative. Measured on the MLC4P (29 and 30 October 2026, two independent measurements): Z_diff = 1.077 × datasheet, Z_cm = datasheet, V_cm = 0.59 V (V_cm is not given in the datasheet). Exception: at ±4.096/±6.144 V, Z_cm is apparently smaller (≈ 0.5 % more feed-in in the 100 kΩ range at 0.3 V).

**Shunt (every measurement, version 4):** sample current from U(FORCE−) with the supply U_supply (AIN2, measured every 10 s):

    I = (U/R_s + I_ADC) / (1 + R_s · I_ADC / U_supply)

- R_ext ≫ R_s (current-source case, auto-range): I = U/R_s + I_ADC. In the 100 kΩ range at ±0.256 V this is ≈ 13 %.
- R_ext ≪ R_s (FORCE− tied to 3.3 V, e.g. R2 = 100 Ω in the 100 kΩ range): I = U_supply/R_s, practically no correction.

Version 2 always assumed the current-source case (−2.3 % with a low-impedance chain in the 100 kΩ range). Version 3 omitted V_cm.

**Sense:** Z_diff lies in parallel with R2, and Z_cm draws current from both sense nodes. During calibration the software solves the whole network R1 – R2 – R3 – shunt. During a measurement the sense load is not corrected but reported in the validation as the expected deviation ("Model"). Examples (simulation): R2 = 10 kΩ in the 100 kΩ range −1.1 %, R2 = 100 kΩ in the 100 kΩ range −0.4 %, R2 = 1 MΩ in the 100 kΩ range −0.7 %. For layer samples (R between the sense needles ≪ 1 kΩ) the sense load is below 0.01 %.

**Open connector:** the feed-in produces U ≈ V_cm · R_s/Z_cm at the open FORCE− node, ≈ 0.5 mV in the 100 kΩ range. The zero adjustment removes this contribution.

## I²C

| Signal | GPIO       | Pi header pin |
|--------|------------|---------------|
| SDA    | GPIO 2     | Pin 3         |
| SCL    | GPIO 3     | Pin 5         |
| 3V3    | -          | Pin 1 or 17   |
| GND    | -          | Pin 6 (e.g.)  |

ADS1115 I²C address: **0x48** (ADDR pin to GND).

Enable via `raspi-config` or with `dtparam=i2c_arm=on` in `/boot/firmware/config.txt`. The `setup.sh` script does this automatically.

Sanity check:

```bash
sudo i2cdetect -y 1
# Expected output:
#      0  1  2  3  4  5  6  7  8  9  a  b  c  d  e  f
# 40: -- -- -- -- -- -- -- -- 48 -- -- -- -- -- -- --
```

### I²C clock

Without an entry in `config.txt` the clock is 100 kHz. The ADS1115 supports 400 kHz (fast mode), which fits about 1.5 times as many conversions into each measurement window. `setup.sh` sets the clock (this step only: `./setup.sh --i2c-only`; for 100 kHz `I2C_BAUDRATE=100000 ./setup.sh --i2c-only`):

```
dtparam=i2c_arm_baudrate=400000
```

Check after the reboot in the web UI: **Diagnostics → Check I²C / ADC speed** (shows the clock according to the system, the measured clock and the conversions per second), or:

```bash
od -An -tu4 --endian=big /sys/class/i2c-adapter/i2c-1/of_node/clock-frequency
```

## Range switching (GPIO)

Four resistors serve as the shunt for the current measurement; the Pi selects one (GPIO HIGH = active), the other three are isolated.

| Value   | GPIO (BCM) | Pi header pin | Variable                |
|---------|------------|---------------|-------------------------|
| 100 Ω   | GPIO 17    | Pin 11        | `GPIO_MAP[100]`         |
| 1 kΩ    | GPIO 27    | Pin 13        | `GPIO_MAP[1000]`        |
| 10 kΩ   | GPIO 22    | Pin 15        | `GPIO_MAP[10000]`       |
| 100 kΩ  | GPIO 24    | Pin 18        | `GPIO_MAP[100000]`      |

Switched by low-side N-MOSFETs BSS138 (Q1–Q4, gate through 1 kΩ), shunts R5–R8 with 0.1 % (thin film). Active-HIGH logic. At most one range is switched on at a time; in the idle state all are off (no sample current). The on-resistance of the MOSFET is included in the calibrated range value.

## Auto-range algorithm

```
External resistance R_ext = U(FORCE+ − FORCE−) / I   (sample + contacts, or R1+R2+R3)
Target: largest shunt with R_shunt ≤ R_ext / 30        (setting auto_ratio)
Hysteresis: the range is kept as long as R_ext/(30·30) ≤ R_shunt ≤ 1.5·R_ext/30
```

U(FORCE−) is then typically 10–100 mV and almost the whole voltage drops across the sample. A series determines the range once at its start and keeps it. Implemented in `autorange()` / `choose_range()`.

## Four-point correction

```
R_s = C · U/I                    C = π/ln2 ≈ 4.532 for a laterally infinite thin sheet
ρ   = R_s · t · C(t/s)           σ = 1/ρ
```

- **Lateral correction C** after Smits (1958): circle (closed-form expression) or rectangle (probe head centred, pin row parallel to the length a; exact series solution, deviation from Smits' table ≤ 0.05 %).
- **Thickness correction** C(t/s) = ln2 / ln[sinh(t/s) / sinh(t/2s)] for a non-conducting substrate; t is the thickness of the conductive layer, not of the substrate.
- **Pin spacing s** from the probe head selection: MLC4P 2.5 mm, GP Solar 4-TEST 1.5 mm, or user-defined.

Example: centred coating of 17 mm × 25 mm (probe head centred, pin row parallel to the 25 mm side): C = 4.2966 for s = 1.5 mm and C = 3.9437 for s = 2.5 mm, i.e. +5.5 % and +14.9 % without correction.

In the mode **Resistor validation** no geometry is used (only R = U/I).

## Calibration

Stored in `calibration.json` (device-specific, not in git). In the web UI under **Calibration**, in this order:

1. **PGA alignment**: aligns the six gain settings of the ADS1115 to ±4.096 V. Needs a stable voltage of 0.05–0.23 V in one range, e.g. the resistor chain R1 = R3 = 1 kΩ, R2 = 100 Ω (U(FORCE−) ≈ 0.15 V in the 100 Ω range). The lowest-impedance source found is used; its load contribution is removed with the model. **Save.**
2. **Zero adjustment**: connector open (no sample) – stores the offset per range (and a significant leakage current), without the model contribution of the ADC feed-in.
3. **Ranges**: chain R1 – R2 – R3, sense across R2; enter R1 and R3 (default 100 Ω). R2 = 100 Ω for the 100 Ω range, R2 = 1 kΩ for the other ranges; enter the value measured with a precision DMM (four-wire), **Measure**. R_s is determined such that the network model with the ADC loads on shunt and sense gives the same ratio U_shunt/U_sense as measured; the raw values are stored. **Save.**
4. **ADC load**: R1 = R3 = 100 Ω, R2 ≈ 1 MΩ, enter the sum R1 + R2 + R3. For each PGA setting that fits U(FORCE−) ≈ 0.3 V, the apparent load y = (U_supply − U)/(U · R_ext) − 1/R_100k is measured (10 s per setting). A weighted fit to the settings ±2.048 … ±0.256 V gives the scaling of Z_diff and V_cm; ±4.096/±6.144 V are only shown for comparison (on the MLC4P ≈ 0.5 % off the model; they act only at U > 1.8 V, with a small correction). **Save** – all ranges are recalculated from their raw data with the new model.

Then check in the mode **Resistor validation** with a range sweep. A `calibration.json` from versions 1–3 is taken over at the first start (ranges marked "recalibrate", PGA factors valid); after saving, older versions can no longer read the file reliably.
