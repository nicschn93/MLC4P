# MLC4P measurement software – change log

**File name:** the current program is `4pt_web.py`. During development, before repository release v1.0.0, it was called `4pt_web_v4.py`; the content is the same. Versions 2 and 3 keep their file names in [`legacy/`](legacy/). Version 1 was also called `4pt_web.py` and is no longer part of the repository. The running version is shown at the top of the web UI.

## Version 4.1 (`4pt_web.py`, 30 October 2026)

| Change | Effect |
|---|---|
| ADC load fit only with the settings ±2.048 … ±0.256 V, without a common offset. ±4.096 and ±6.144 V are shown but not included in the fit; default duration 10 s per PGA setting | Measurement on the MLC4P of 30 October: the settings ±6.144/±4.096 V were ≈ 0.5 % (in the 100 kΩ range) off the model; their Z_cm is apparently lower than in the datasheet. The fit with offset in version 4.0 interpreted this as a common offset (−0.55 %) and therefore set the relevant load at ±0.512/±0.256 V 0.6 % too high. Without these settings: Z_diff = 1.077 ± 0.015 × datasheet, V_cm = 0.594 ± 0.013 V, χ² ≈ 0. This agrees with the independent fit of 29 October (1.077 / 0.589 V). ±4.096/±6.144 V are only used above 1.8 V, where the node is tied closely to the supply and the correction is small (simulation: residual error ≤ 0.06 %, e.g. R2 = 10 kΩ in the 100 kΩ range). |
| Simulation: Z_cm of the settings ±6.144/±4.096 V × 0.7 (`MLC4P_SIM_ZC_HIGH`) | Test under the same conditions as on the device. |

## Version 4.0 (`4pt_web.py`)

Replaces version 3 (`4pt_web_v3.py`). Endpoints and CSV columns remain compatible. The calibration has to be repeated; the PGA factors remain valid.

### Why

The ADC load measurement with version 3 of 29 October 2026 could not be described by a pure impedance per PGA setting:
- ±0.512 V: 768 kΩ, as in the datasheet.
- ±1.024 V and ±2.048 V: about ten times less load than in the datasheet.
- ±4.096 V and ±6.144 V: slightly negative load.

In addition, the check of the 100 kΩ range with R2 = 100 kΩ was 0.7 % above the calibration with R2 = 1 kΩ.

A model of the input stage with three parameters explains all values to within ±0.05 %:
- Z_diff to GND or between the inputs,
- Z_cm to an internal common-mode voltage V_cm,
- loading of the sense inputs as well.

Fit: Z_diff = 1.08 × datasheet, Z_cm = datasheet, V_cm = 0.59 V.

### Changes

| Change | Effect |
|---|---|
| ADC input model `AdcInputModel`: I = U/Z_diff + (U − V_cm)/Z_cm per PGA setting (datasheet impedances, scaling sd, V_cm) | If the node is below V_cm, the ADC feeds current in. This also describes apparently negative loads correctly. Default without a measurement: sd = 1, V_cm = 0.59 V. |
| Current: I = (U/R_s + I_ADC)/(1 + R_s · I_ADC/U_supply) with the measured supply (AIN2, every 10 s) | Replaces the node model of version 3 (there without V_cm and with U_force). Simulation (R2 = 100 Ω … 100 kΩ, all ranges): measurement minus model expectation ≤ 0.03 %. The remaining deviations are the uncorrected sense load, e.g. −1.1 % at R2 = 10 kΩ in the 100 kΩ range or −0.7 % at R2 = 1 MΩ in the 100 kΩ range (there +11 % without correction). |
| Range calibration through the network R1 – R2 – R3 (enter R1, R3) with ADC load on shunt **and** sense; raw data are stored | The calibration is free of the sense load, which would otherwise be ≈ 0.05 % with R2 = 1 kΩ in the 100 kΩ range and ≈ 0.1 % with R2 = 10 kΩ in the 10 kΩ range. New rule: R2 = 100 Ω for the 100 Ω range, **R2 = 1 kΩ for all other ranges**. After every change of the model, the range values are recalculated from the raw data. |
| Calibration step "ADC input load": weighted fit of sd, V_cm and a common offset *(from 4.1 without offset and without ±4.096/±6.144 V)* to the apparent load of all measurable PGA settings; R_100k is recalculated from the raw data with the respective new model (iteration) | Simulation (true: sd = 1.08, V_cm = 0.55 V): fit sd = 1.079 ± 0.005, V_cm = 0.556 ± 0.006 V; range values afterwards correct to ≤ 40 ppm. The table shows measured and modelled load, residuals in σ, χ²/dof and the offset. The warning "common offset" points to an error in R_ext or in the 100 kΩ calibration. |
| Zero adjustment: the feed-in of the ADC into the open node (model) is subtracted from the measured value; longer measurement in the high ranges (×4, ×10); if the remainder is not significant, the offset of the 100 Ω range is used | Previously the feed-in (≈ 0.5 mV in the 100 kΩ range) ended up in the zero value together with a lot of hum. New order: PGA → **zero** → ranges → ADC load. |
| PGA alignment removes the load contribution of the source (≈ 95 Ω) with the model | Errors of the factors for ±1.024/±2.048 V caused by V_cm (up to ≈ 0.01 %) disappear. |
| Validation table and ZIP (`validation_summary.csv`): new columns "Model" (deviation expected from the input model, mainly sense load on R2) and "Residual" (deviation − model) | High-impedance combinations can be explained (e.g. R2 = 10 kΩ in the 100 kΩ range: −1.1 %, model −1.1 %). The residuals measure the electronics; the model documents the influence of the ADC inputs. |
| Calibration file version 4 (`adc_load.model`, raw data per range). Ranges from version 3 are marked "v3 – recalibrate", ADC load values from version 3 are discarded | |
| Simulation with the same network and input model (`MLC4P_SIM_SD`, `MLC4P_SIM_SC`, `MLC4P_SIM_VCM`, `MLC4P_SIM_INOISE`) | Test of the whole procedure without hardware. |

**Limit:** in sheet mode the sense load is not corrected. For layer samples (R between the sense needles ≪ 1 kΩ) it is below 0.01 %.

**After the update:**
1. PGA alignment (Save).
2. Zero adjustment with the connector open.
3. Ranges (R1 = R3 = 100 Ω; R2 = 100 Ω or 1 kΩ), Save.
4. ADC load with R2 ≈ 1 MΩ, Save.
5. Validation.

## Version 3.0 (`4pt_web_v3.py`)

Replaces version 2 (`4pt_web_v2.py`). Endpoints, CSV columns and files remain compatible; new are one CSV column at the end and one calibration step.

### ADC input load at FORCE− (AIN3)

| Change | Effect |
|---|---|
| **Bug in version 2 fixed:** the load correction calculated R_eff = R_shunt ∥ Z_ADC, as if the measurement chain were always a current source. This only holds if the outer resistance R_ext (FORCE+ → FORCE−) is much larger than the shunt. | With a low-impedance chain in a high range (e.g. R2 = 100 Ω in the 100 kΩ range), the current was calculated too large by R_shunt/Z_ADC: validation of 29 October 2026 −2.5 % (100 kΩ), −0.36 % (10 kΩ). The correct correction would have been 0.007 % and 0.001 %. |
| New node model with the measured U_force (AIN2 − AIN3): I = U/R_s · k, k = (1 + x)/(1 + x · U/(U_force + U)), x = R_s/Z_ADC *(replaced in version 4 by the input model with V_cm)* | Correct for both limiting cases: current source (auto-range, k = 1 + x) and node tied to 3.3 V (k ≈ 1). Simulation with an impedance deviating by a factor of 1.4: deviation in the 100 kΩ range with R2 = 100 Ω … 1 kΩ ≤ 0.005 %. |
| New calibration step 3 "ADC input load" (`POST /api/calibrate/adc_load`): measures Z_ADC per PGA setting from 1/Z = (U_supply − U)/(U · R_ext) − 1/R_100k with R2 ≈ 1 MΩ | The correction then uses measured instead of typical datasheet values. Simulation (true Z = 1.4 × datasheet): error at R2 = 1 MΩ in the 100 kΩ range reduced from −3.6 % (datasheet values) or +9.2 % (no correction) to ≈ 0.2 % (noise limit). The table shows Z, the ratio to the datasheet and the effect in the 100 kΩ range with uncertainty. Without a measurement, the datasheet values still apply. |
| Switch "ADC input load on FORCE−" in "Acquisition" (setting `adc_load_mode`: `model` or `off`, default `model`) | Comparison with and without correction without changing the program. The setting `adc_load_correction` of version 2 is ignored. |
| Range calibration with the same node model (fixed-point iteration); display "Load corr." per range; warning if the correction exceeds 0.2 % and is still based on datasheet values | Recommendation for the 100 kΩ range: chain R1 = R3 = 100 Ω, R2 = 1 kΩ (reference = R2). The calibration then practically does not depend on Z_ADC (correction ≈ 0.02 %), and U_sense ≈ 33 mV is large enough. |
| PGA alignment selects the lowest-impedance source found (instead of the first) and warns if its impedance can shift the factors for ±0.256/±0.512 V by > 0.03 % | The PGA factors no longer contain load contributions. |
| New CSV column `ADC_load_factor_k` (last column); k also in the status line and in the diagnostics (there now with U_force) | The correction can be traced for every point. |
| Calibration file version 3 (section `adc_load`). Values from version 2 are converted back to the uncorrected measured value and marked "v2 – recalibrate"; values from version 1 are taken over unchanged | Old calibrations remain readable but should be repeated with version 3. |
| Simulation: node model with ADC load; `MLC4P_SIM_ZFACTOR` (true Z / datasheet), `MLC4P_SIM_ROUTER` (R1 + R3) | Test of the correction and of the calibration step without hardware. |

**Limits (not corrected):** the sense inputs AIN0/AIN1 also load the sample (Z_diff typ. 15 MΩ at ±4.096 V, Z_cm ≈ 6 MΩ per input). For layer samples (R ≪ 1 kΩ) this is irrelevant. In the resistor validation with R2 = 1 MΩ it causes deviations of up to ≈ 0.1 % in the 10 kΩ range and up to ≈ 1 % in the 100 kΩ range.

**After the update:** calibrate in the order PGA alignment → ranges (100 kΩ range with the 1 kΩ chain) → ADC load (R2 ≈ 1 MΩ) → zero adjustment → Save, then validation.

## Version 2.0 (`4pt_web_v2.py`)

Replaces version 1 (`4pt_web.py`). The REST endpoints of version 1 and the CSV columns 1–7 are kept.

**Compatibility**

- A `calibration.json` from version 1 is taken over at the first start and rewritten in the extended version 2 format at the next save.
- New runtime files in the program folder: `settings.json` (settings, geometry, validation), `profiles.json` (sample profiles), `validation_results.json` (validation results).
- Autostart and setup now use `4pt_web_v2.py` (`install-autostart.sh`, `setup.sh`); `4pt_web.py` has been removed.
- `setup.sh` cleans up the I²C configuration in `config.txt` (exactly one `dtparam=i2c_arm=on` plus clock, broken entries replaced, software I²C on GPIO2/3 commented out, backup `config.txt.bak-<date>`). To run only this step: `./setup.sh --i2c-only`. `apt` and `pip` no longer abort without internet if the packages are already installed.
- The version label ("Version 2") is shown at the top of the interface, in the browser tab and in the exported metadata (`VERSION_LABEL` in the program).

### Validation mode for the resistor chain

| Change | Effect |
|---|---|
| New mode "Resistor validation (4-wire)" next to "Sheet sample" | Geometry, probe head and pin spacing are not used; sheet resistance and conductivity are omitted (CSV: `nan`). R = U/I is compared directly with the reference. The selected mode is written to the metadata. |
| Entry of R2 (nominal and reference value), R1, R3, tolerance and reference instrument; Keithley 2100 specification (1 year) stored, alternatively a user-defined uncertainty | The reference uncertainty is calculated automatically for each range of the DMM (u = limit/√3) and included in the total uncertainty (k = 2). |
| Live display: deviation from the reference (window mean and single point), reference value with uncertainty, measured outer resistance against R1 + R3 | Wiring errors (e.g. sense not directly at R2) and range errors are visible immediately. |
| Range sweep: one series per selected shunt with the same R2; preselection of the sensible ranges from an estimate (U_shunt and U_R2 ≥ 10 mV); can be aborted at any time | The complete validation matrix (R2 × range) is recorded without manual switching. |
| Results table per R2 and range (mean, σ/R, deviation, ±U, passed, current, U_shunt, outer resistance, "Cal. needed"); stored in `validation_results.json`, a repetition replaces the row | Results survive a restart; "Cal. needed" shows the range value with which the row would be exact (plausibility check of the calibration). |
| ZIP export: one CSV per row with file name `series_<date>_3Rsetup_<R2>ohm_v<shunt>ohm.csv`, `references.csv`, `validation_summary.csv` (semicolon, decimal comma), metadata | Ready for evaluation. |
| Every series in validation mode is added to the table automatically; the results dialog shows deviation, ±U and passed | Single measurements in a selected range also count for the validation. |
| General abort button for series and sweep (`POST /api/abort`) | Long sweeps can be ended without a restart; aborted series are not evaluated. |
| New CSV column `Deviation_ref_rel`; "Rolling window" moved to the card "Acquisition" | Applies in both modes. |

### Probe head and I²C

| Change | Effect |
|---|---|
| Probe head selection: MLC4P (s = 2.5 mm, default), GP Solar 4-TEST (s = 1.5 mm) or user-defined | Lateral and thickness corrections use the correct pin spacing. The probe head is written to the metadata. |
| I²C check (diagnostics or own button, `GET /api/i2c`): clock from device tree and `config.txt`, measured effective clock, conversions per second and per measurement window, read-back of the ADC configuration | Shows whether the bus runs at 100 or 400 kHz and how many conversions enter the averaging. At 100 kHz a concrete recommendation with the expected gain is given (simulation: ≈ 355 → ≈ 550 conversions/s, noise per point ≈ −20 %). |
| Measurement of the effective clock from the run-time difference of two read accesses (2 and 32 bytes) | Independent of Python and driver overhead. Also detects if a configured clock is not active after the reboot. |
| Conversion rate per point in the status line and as CSV column `Conv_rate_SPS` | Differences in the averaging between measurements can be traced. |

### Measurement accuracy

| Change | Effect |
|---|---|
| ADC in single-shot mode (860 SPS, polling of the conversion-ready bit) instead of continuous mode with a fixed 50 ms wait | Every value is a fresh conversion. Each point now averages ~70–150 values per channel instead of a single one. |
| Averaging over whole mains periods (default 100 ms = 5 × 50 Hz or 6 × 60 Hz, selectable 20–500 ms) | 50 Hz interference averages out. The current noise decreases by about √N (estimated for 1 MΩ: from ≈ 6 % to ≈ 0.5 % per point). |
| Sequence shunt – sense – shunt, mean of the two shunt windows | Linear drift between current and voltage measurement cancels. |
| PGA alignment (calibration step 1): all six ADC ranges against ±4.096 V | Compensates gain differences between the ADC ranges (datasheet typ. ≈ 0.02 %, max. ≈ 0.15 %). It did not explain the +0.8 … +1.3 % in the 100 Ω range of the validation of 12 May 2026; *the cause turned out later to be defective BSS138 (gate leakage; board replaced).* |
| Calibration per range with its own reference value, automatic PGA selection, 3 s averaging and zero adjustment (previously: one reference value for all ranges, fixed ±4.096 V, 5 values) | The statistical calibration uncertainty is shown per range (simulation: 1–500 ppm). Warning if the reference does not suit the range. |
| Sense zero measurement with the current switched off (every point, every 10 s or off) | ADC offset and thermoelectric voltages are subtracted, similar to a current reversal. |
| Zero adjustment of the current measurement with the probe head open (calibration step 3) | Offset and leakage currents in FORCE− are stored per range and subtracted. In the simulation, a leakage current of 2 µA is corrected from −40 % to < 1 %. |
| Correction of the ADC input impedance at AIN3 (typ. 0.7–6.9 MΩ per PGA setting) | Intended to compensate the loading of the shunt by the ADC. *The model was only correct for high-impedance chains – replaced in version 3.* |
| Signed measured values (previously negative values were set to 0) | No systematic error for very small signals any more. |
| Gain selection up to 90 % instead of 80 % of the full-scale range | Twice the resolution at the range limits, e.g. 0.21–0.23 V now with ±0.256 V instead of ±0.512 V. |
| Confidence interval with the t quantile instead of 1.96 | At n ≈ 15 the interval is now correct (previously about 9 % too narrow). |

### Measurement range and procedure

| Change | Effect |
|---|---|
| Auto-range from the resistance of the external circuit (U(FORCE+→FORCE−)/I): largest shunt with R_shunt ≤ R_ext/30, with hysteresis | Jumps directly to the suitable range instead of one step per measurement. U_shunt is ≈ 10–100 mV; current and signal-to-noise ratio stay high. The fixed thresholds 0.1 V / 3.0 V of version 1 no longer apply. |
| Series: the range is determined once and kept | No mixed ranges within a series. |
| Idle state: all ranges off. Current only during the measurement; with a zero measurement at every point, off between the points | The probe head can be placed without current. Less self-heating of shunt and sample. |
| Invalid points (no contact, overrange, I²C error) return NaN with a flag instead of 0 | Statistics and means are no longer distorted by zero values. |
| Common hardware lock for all I²C/GPIO accesses; calibration and diagnostics only without a running measurement | No interference from simultaneous accesses. |
| I²C errors: 3 retries, error counter | More robust against occasional bus errors. |

### Geometry and results

| Change | Effect |
|---|---|
| Lateral correction after Smits: circle (closed-form expression), rectangle (exact series solution, deviation from Smits' table ≤ 0.05 %) | The geometry correction is now implemented; previously 4.532 always applied. |
| Thickness correction C(t/s) = ln2 / ln[sinh(t/s)/sinh(t/2s)] | Correct conductivity also for t ≳ s/2 (e.g. thick electrodes). |
| Save and load sample profiles (geometry, thickness, range) | Material and geometry database. |
| Pin spacing s as an input | Prerequisite for both corrections. |

### Quality, export and diagnostics

| Change | Effect |
|---|---|
| Uncertainty per point, current signal in LSB, outer resistance (contacts), warnings (no contact, small signal, drift, shunt power > 50 mW) | Poor contacts and unfavourable ranges are visible directly. |
| CSV: columns 1–7 unchanged, plus 23 columns (range, R_eff, PGA, raw values, zero values, n, u, R_ext, conversion rate …); continuous export now with all columns | Measurements can be traced completely; existing evaluation scripts keep working. |
| Metadata export (JSON: version, settings, geometry, calibration) | Traceability for publication. |
| Diagnostics: supply voltage (AIN2), sense zero, current/voltage per range | Leakage currents and range errors (e.g. of the 1 kΩ range) can be checked in one step. |
| Raw-data recording per channel (CSV, ≈ 350 values/s at 100 kHz, ≈ 550 at 400 kHz) | FFT analysis of the current noise (50 Hz, fans, Wi-Fi). |
| Physical simulation (`MLC4P_SIM=1`, `MLC4P_SIM_R`) | Test of the software without hardware. |

### After switching, in this order

1. Run "Diagnostics → Check I²C / ADC speed"; at 100 kHz add `dtparam=i2c_arm_baudrate=400000` to `/boot/firmware/config.txt` (done automatically by `setup.sh`), reboot and check again.
2. Run the diagnostics with the probe head open: look at the leakage currents per range.
3. PGA alignment, e.g. with R1 = R3 = 1 kΩ and R2 = 100 Ω.
4. Calibrate the ranges, each with a reference ≈ range value, and enter the Keithley value.
5. Zero adjustment with the probe head open.
6. Repeat the validation in the mode "Resistor validation" with a range sweep and export the ZIP.

Measurement time per point: ≈ 0.45 s (100 ms, zero measurement at every point), ≈ 0.1 s in fast mode (20 ms, periodic zero measurement). The number of averaged conversions depends on the I²C clock (see I²C check).

## Version 1 (`4pt_web.py`)

First web version (port of the Tkinter GUI to FastAPI and WebSocket): live measurement, auto-range with fixed thresholds (0.1 V / 3.0 V), series measurement, calibration against one reference resistor, CSV export, correction factor 4.532 without lateral and thickness correction.
