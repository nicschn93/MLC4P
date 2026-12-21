# API Reference (Version 4, `4pt_web_v4.py`)

## REST Endpoints

All endpoints return and accept JSON (except CSV downloads).
Base-URL: `http://<pi-ip>:8000`.

### State / Lifecycle

| Method | Path           | Description                                          |
|--------|----------------|------------------------------------------------------|
| GET    | `/api/state`   | Current state (mode, range, geometry, calibration, …) |
| POST   | `/api/start`   | Start continuous measurement                         |
| POST   | `/api/stop`    | Stop continuous measurement (current off)            |
| POST   | `/api/clear`   | Reset history and rolling statistics                 |
| POST   | `/api/abort`   | Abort a running series or sweep                      |

`/api/state` response (abridged):

```json
{
  "version": "4.1",
  "is_running": false,
  "series_running": false,
  "range_mode": "auto",
  "active_ohm": 1000,
  "current_on": false,
  "geometry": {"probe_head": "mlc4p", "shape": "rectangle", "s_mm": 2.5,
               "d_mm": 17.0, "a_mm": 25.0, "thickness_um": 0.2},
  "geometry_factor": 3.9437,
  "geometry_note": "",
  "window_size": 10,
  "settings": {"integration_s": 0.1, "offset_mode": "point", "auto_ratio": 30.0, "adc_load_mode": "model", ...},
  "adc_load_mode": "model",
  "adc_model": {"sd": 1.077, "sc": 1.0, "vcm": 0.589, "source": "measured"},   // ADC input model
  "z_adc_datasheet": {"0": 6.875e6, ...},           // Z_diff ∥ Z_cm per PGA setting from the datasheet [Ω]
  "v_supply": 3.306,                                // last measured supply (AIN2) [V]
  "calibration": {"100": 99.31, "1000": 1001.9, ...},
  "calibration_full": {"ranges": {...}, "shunt_zero": {...}, "pga_gain": {...}},
  "validation": {"mode": "sheet", "r_nominal": 1000.0, "r_ref": 999.75, ...},
  "reference_info": {"source": "Keithley 2100 (1-year spec)", "range": 1000.0,
                     "limit_pct": 0.015, "u_std_pct": 0.0087},
  "probe_heads": {"mlc4p": {"label": "MLC4P", "s_mm": 2.5}, "gp4test": {...}},
  "i2c_active_hz": 400000,
  "simulation": false,
  "has_gpio": true,
  "gpio_available": true,
  "pga_labels": {"0": "±6.144V", ...}
}
```

### Parameters and settings

| Method | Path              | Body                                                       |
|--------|-------------------|------------------------------------------------------------|
| POST   | `/api/range`      | `{"mode": "auto" \| "100" \| "1000" \| "10000" \| "100000"}` |
| POST   | `/api/geometry`   | `{"probe_head": "mlc4p" \| "gp4test" \| "custom", "shape": "infinite" \| "circle" \| "rectangle", "s_mm": 2.5, "d_mm": 25, "a_mm": 25, "thickness_um": 0.2}` |
| POST   | `/api/thickness`  | `{"thickness_um": 60.0}` (compatible with version 1)         |
| POST   | `/api/window`     | `{"window_size": 10}`                                      |
| POST   | `/api/settings`   | `{"integration_s": 0.1, "offset_mode": "point", "auto_ratio": 30, "adc_load_mode": "model", ...}` (all fields optional; `adc_load_mode`: `model` or `off`) |

For `probe_head` ≠ `"custom"`, `s_mm` is taken from the list of probe heads.
`/api/geometry` returns `geometry_factor`, `thickness_factor` and `note`
(a hint if the geometry is outside the valid range).

### Profiles

| Method | Path                    | Body / description                                    |
|--------|-------------------------|-------------------------------------------------------|
| GET    | `/api/profiles`         | All stored sample profiles                            |
| POST   | `/api/profiles`         | `{"name": "ITO 17x25", "geometry": {...}, "range_mode": "auto"}` |
| DELETE | `/api/profiles/{name}`  | Delete a profile                                      |

### Series Measurement

| Method | Path              | Body                          |
|--------|-------------------|-------------------------------|
| POST   | `/api/series`     | `{"duration": 5.0}`           |

The range is determined once at the start (auto) or taken over (manual) and stays the same for the whole series. Results arrive via the WebSocket message `series_done`.

### Validation (resistor chain R1–R2–R3)

| Method | Path                       | Body / description                                       |
|--------|----------------------------|----------------------------------------------------------|
| POST   | `/api/validation/config`   | `{"mode": "sheet" \| "resistor", "r_nominal": 1000, "r_ref": 999.75, "instrument": "keithley2100" \| "manual", "u_manual_pct": 0.01, "r1": 100, "r3": 100, "tol_pct": 1.0}` (all fields optional; `r_ref` ≤ 0 deletes the reference value) |
| POST   | `/api/validation/sweep`    | `{"ranges": [100, 1000, 10000, 100000], "duration": 10}` – one series per range, only in the mode `resistor` |
| GET    | `/api/validation/results`  | Results table (per R2 and range)                         |
| DELETE | `/api/validation/results`  | Delete the results                                       |
| GET    | `/api/validation/zip`      | ZIP: CSV per series, `references.csv`, `validation_summary.csv`, metadata |

Result row (excerpt): `r_nominal`, `r_ref`, `range`, `n`, `mean`, `std`,
`rel_std_pct`, `dev_pct`, `dev_model_pct`, `dev_resid_pct`, `U_k2_pct`, `within_tol`, `consistent`, `current`,
`u_shunt`, `r_outer_meas`, `r_outer_set`, `cal_used`, `cal_suggest`, `file`.

### Calibration

| Method | Path                       | Body                                                  |
|--------|----------------------------|-------------------------------------------------------|
| POST   | `/api/calibrate/pga`       | `{"duration": 1.0}` – PGA factors (needs a voltage of 0.05–0.23 V) |
| POST   | `/api/calibrate`           | `{"resistor": 100000, "ref_ohm": 999.75, "duration": 10.0, "r1": 100, "r3": 100}` (`r1`/`r3` optional, otherwise from the validation configuration) |
| POST   | `/api/calibrate/adc_load`  | `{"r_ext": 999870, "duration": 3.0}` – fit of the ADC input model (100 kΩ range, R_ext = R1 + R2 + R3 ≈ 1 MΩ) |
| POST   | `/api/calibrate/zero`      | `{"duration": 1.0}` – zero adjustment with the probe head open |
| POST   | `/api/calibration/save`    | `{"values": {...}, "zero": {...}, "pga_gain": {...}, "adc_load": {...}}` |

`/api/calibrate` measures the shunt, sense and force voltages and the supply with automatic gain and offset correction. It returns the range value from the network calculation of the chain with ADC loads. `r_eff` is the value without correction, `load_k = r_true/r_eff`, and `raw` contains the raw data for a later recalculation:

```json
{"ok": true, "resistor": 100000, "calibrated_value": 100076.4, "r_true": 100076.4,
 "r_eff": 100110.6, "load_k": 0.99966, "raw": {"u_s": 3.2585, "u_p": 0.03255, "u_f": 0.0399,
 "u_sup": 3.3061, "pga_shunt": 1, "pga_probe": 5, "ref": 999.75, "r1": 100, "r3": 100},
 "u_shunt": 3.2585, "u_probe": 0.03255, "u_rel": 2.4e-4, "warning": "", "date": "2026-10-29T10:00:00"}
```

`/api/calibrate/adc_load` returns `fit` (`sd`, `sd_sigma`, `vcm`, `vcm_sigma`, `chi2_dof`, `n_points`; fit to ±2.048 … ±0.256 V), `r_shunt` and, per PGA setting in `rows`: `u_node`, `y` (apparent conductance 1/Z in S), `y_fit`, `resid_sigma`, `in_fit`, `x_meas`, `x_fit` (effect in the 100 kΩ range), `measured`. In addition `adc_load` (passed directly to `/api/calibration/save`) and `warning`. `{"adc_load": {"reset": true}}` restores the default model.

`/api/calibration/save` takes over everything or nothing. After saving, all ranges with raw data are recalculated with the current model (response: `recomputed`).

Only `/api/calibration/save` writes to `calibration.json`. `values` accepts, per range, an object (from `/api/calibrate`) or a number (manual entry, version 1 format).

### Diagnostics

| Method | Path                | Description                                                    |
|--------|---------------------|----------------------------------------------------------------|
| GET    | `/api/diagnostics`  | Supply, sense zero, current/voltage per range, I²C check       |
| GET    | `/api/i2c`          | I²C clock (system, measured), conversion rate, ADC configuration, recommendations |
| GET    | `/api/raw?channel=shunt&range_ohm=1000&duration=5` | Raw values as CSV (`channel`: `probe`, `shunt`, `force`, `supply`; `range_ohm=0`: all ranges off) |

Calibration, diagnostics and raw data are only possible with the measurement stopped (otherwise HTTP 409).

### CSV / metadata download

| Method | Path                     | Description                                    |
|--------|--------------------------|------------------------------------------------|
| GET    | `/api/csv/continuous`    | Live history as CSV (all columns)              |
| GET    | `/api/csv/series`        | Last series as CSV                             |
| GET    | `/api/meta/series`       | Metadata of the last series (JSON)             |

The browser starts a download. Header: `Content-Disposition: attachment`.

CSV columns 1–7 as in version 1 (`Time_s, Resistance_Ohm,
SheetResistance_Ohm_sq, Conductivity_S_m, U_shunt_V, U_probe_V, Current_A`),
followed by, among others, `Valid, Flags, Range_Ohm, R_shunt_eff_Ohm, PGA_shunt_FS_V,
PGA_probe_FS_V, n_shunt, n_probe, u_rel_R, U_shunt_raw_V, U_probe_raw_V,
Zero_shunt_V, Zero_probe_V, Drift_shunt_rel, U_force_V, R_ext_Ohm,
R_outer_Ohm, P_shunt_W, Resistivity_Ohm_m, Geometry_factor, Thickness_factor,
Timestamp, Conv_rate_SPS, Deviation_ref_rel, ADC_load_factor_k` (k = I · R_s / U). Invalid values: `nan`.

## WebSocket

Endpoint: `ws://<pi-ip>:8000/ws`

After connecting, the server immediately sends the current state, followed by live measurement data. Message types:

### `state` (initially after connecting)

```json
{"type": "state", "data": { ...state_dict... }}
```

### `measurement` (during continuous measurement)

```json
{
  "type": "measurement",
  "data": {
    "t": 12.4,            // time since start [s]
    "valid": true,
    "flags": [],          // e.g. "no_contact", "low_current_signal", "unstable", "shunt_power"
    "r": 1234.5,          // resistance U/I [Ω]
    "rs": 5210.3,         // sheet resistance [Ω/□] (with geometry factor), null in validation mode
    "c": 1.34e7,          // conductivity [S/m]
    "vs": 0.0405,         // U_shunt, offset-corrected [V]
    "up": 0.0500,         // U_sense, offset-corrected [V]
    "i": 4.05e-5,         // current [A]
    "u_rel": 0.0004,      // relative uncertainty of the point (1σ)
    "range_ohm": 1000,    // active range
    "pga_probe": 5, "pga_shunt": 5,
    "n_probe": 76, "n_shunt": 152, "sps": 530,
    "r_outer": 201.4,     // outer resistance (contacts, or R1+R3) [Ω]
    "dev": 0.0012,        // deviation from the reference (validation mode only)
    "std_r": 1.2, "ci_r": 0.7, "mean_r": 1234.4,
    "n_window": 8, "window_size": 10
  }
}
```

### Series and sweep

`series_start` (in a sweep additionally `"sweep": true, "steps": 4`):
```json
{"type": "series_start", "duration": 5.0}
```

`series_progress` (after each point; in a sweep additionally `step`/`steps`):
```json
{"type": "series_progress", "elapsed": 2.4, "duration": 5.0, "n": 6, "pct": 48,
 "range_ohm": 1000, "step": 2, "steps": 4}
```

`series_done`:
```json
{
  "type": "series_done",
  "duration": 5.02,
  "samples": [{"t": 0.45, "r": 1234.1, "rs": 5210.0, "c": 1.34e7, "valid": true}, ...],
  "stats": {
    "r":  {"mean": 1234.5, "std": 1.2, "ci95": 0.8, "min": 1232.1, "max": 1237.8, "n": 11, "rel_std": 0.001},
    "rs": {...},
    "c":  {...}
  },
  "meta": {"series_range_ohm": 1000, "n_points": 11, "n_invalid": 0, "flags": [], ...},
  "validation": {...}     // result row, validation mode only
}
```

`sweep_step` (after each range) and `sweep_done`:
```json
{"type": "sweep_done", "results": [...], "aborted": false}
```

`error`:
```json
{"type": "error", "message": "Series aborted: …"}
```

## OpenAPI / Swagger

FastAPI generates a Swagger UI automatically at:

```
http://<pi-ip>:8000/docs
```

and a ReDoc UI at:

```
http://<pi-ip>:8000/redoc
```

Useful for testing individual endpoints without curl boilerplate.

## Example: curl

Start a continuous measurement, run it for 2 s, stop it and download the CSV:

```bash
PI=http://10.42.0.1:8000

curl -X POST "$PI/api/range" -H "Content-Type: application/json" \
     -d '{"mode": "1000"}'

curl -X POST "$PI/api/start"
sleep 2
curl -X POST "$PI/api/stop"

curl -OJ "$PI/api/csv/continuous"
```

Live stream via `websocat`:

```bash
websocat ws://10.42.0.1:8000/ws
```
