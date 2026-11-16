# API Reference (Version 4, `4pt_web_v4.py`)

## REST Endpoints

Alle Endpoints liefern und nehmen JSON entgegen (außer CSV-Downloads).
Base-URL: `http://<pi-ip>:8000`.

### State / Lifecycle

| Method | Path           | Beschreibung                                         |
|--------|----------------|------------------------------------------------------|
| GET    | `/api/state`   | Aktueller Zustand (Modus, Bereich, Geometrie, Kalibrierung, …) |
| POST   | `/api/start`   | Kontinuierliche Messung starten                      |
| POST   | `/api/stop`    | Kontinuierliche Messung stoppen (Strom aus)          |
| POST   | `/api/clear`   | Verlauf + Rolling-Stats zurücksetzen                 |
| POST   | `/api/abort`   | Laufende Serie bzw. Sweep abbrechen                  |

`/api/state` Response (gekürzt):

```json
{
  "version": "2.0",
  "is_running": false,
  "series_running": false,
  "range_mode": "auto",
  "active_ohm": 1000,
  "current_on": false,
  "geometry": {"probe_head": "mlc4p", "shape": "rectangle", "s_mm": 2.5,
               "d_mm": 25.0, "a_mm": 25.0, "thickness_um": 0.2},
  "geometry_factor": 4.2208,
  "geometry_note": "",
  "window_size": 10,
  "settings": {"integration_s": 0.1, "offset_mode": "point", "auto_ratio": 30.0, "adc_load_mode": "model", ...},
  "adc_load_mode": "model",
  "adc_model": {"sd": 1.077, "sc": 1.0, "vcm": 0.589, "source": "measured"},   // ADC-Eingangsmodell
  "z_adc_datasheet": {"0": 6.875e6, ...},           // Z_diff ∥ Z_cm laut Datenblatt je PGA [Ω]
  "v_supply": 3.306,                                // zuletzt gemessene Versorgung (AIN2) [V]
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

### Parameter und Einstellungen

| Method | Path              | Body                                                       |
|--------|-------------------|------------------------------------------------------------|
| POST   | `/api/range`      | `{"mode": "auto" \| "100" \| "1000" \| "10000" \| "100000"}` |
| POST   | `/api/geometry`   | `{"probe_head": "mlc4p" \| "gp4test" \| "custom", "shape": "infinite" \| "circle" \| "rectangle", "s_mm": 2.5, "d_mm": 25, "a_mm": 25, "thickness_um": 0.2}` |
| POST   | `/api/thickness`  | `{"thickness_um": 60.0}` (kompatibel zu Version 1)         |
| POST   | `/api/window`     | `{"window_size": 10}`                                      |
| POST   | `/api/settings`   | `{"integration_s": 0.1, "offset_mode": "point", "auto_ratio": 30, "adc_load_mode": "model", ...}` (alle Felder optional; `adc_load_mode`: `model` oder `off`) |

Bei `probe_head` ≠ `"custom"` wird `s_mm` aus der Prüfkopfliste übernommen.
`/api/geometry` liefert `geometry_factor`, `thickness_factor` und `note`
(Hinweis, wenn die Geometrie außerhalb des gültigen Bereichs liegt).

### Profile

| Method | Path                    | Body / Beschreibung                                   |
|--------|-------------------------|-------------------------------------------------------|
| GET    | `/api/profiles`         | Alle gespeicherten Probenprofile                      |
| POST   | `/api/profiles`         | `{"name": "ITO 25x25", "geometry": {...}, "range_mode": "auto"}` |
| DELETE | `/api/profiles/{name}`  | Profil löschen                                        |

### Series Measurement

| Method | Path              | Body                          |
|--------|-------------------|-------------------------------|
| POST   | `/api/series`     | `{"duration": 5.0}`           |

Der Bereich wird zu Beginn einmal bestimmt (Auto) bzw. übernommen (manuell)
und bleibt für die ganze Serie gleich. Ergebnisse kommen via WebSocket
`series_done`.

### Validierung (Widerstandskette R1–R2–R3)

| Method | Path                       | Body / Beschreibung                                      |
|--------|----------------------------|----------------------------------------------------------|
| POST   | `/api/validation/config`   | `{"mode": "sheet" \| "resistor", "r_nominal": 1000, "r_ref": 999.75, "instrument": "keithley2100" \| "manual", "u_manual_pct": 0.01, "r1": 100, "r3": 100, "tol_pct": 1.0}` (alle Felder optional; `r_ref` ≤ 0 löscht den Referenzwert) |
| POST   | `/api/validation/sweep`    | `{"ranges": [100, 1000, 10000, 100000], "duration": 10}` – eine Serie je Bereich, nur im Modus `resistor` |
| GET    | `/api/validation/results`  | Ergebnistabelle (je R2 und Bereich)                      |
| DELETE | `/api/validation/results`  | Ergebnisse löschen                                       |
| GET    | `/api/validation/zip`      | ZIP: CSV je Messreihe, `references.csv`, `validation_summary.csv`, Metadaten |

Ergebniszeile (Auszug): `r_nominal`, `r_ref`, `range`, `n`, `mean`, `std`,
`rel_std_pct`, `dev_pct`, `dev_model_pct`, `dev_resid_pct`, `U_k2_pct`, `within_tol`, `consistent`, `current`,
`u_shunt`, `r_outer_meas`, `r_outer_set`, `cal_used`, `cal_suggest`, `file`.

### Calibration

| Method | Path                       | Body                                                  |
|--------|----------------------------|-------------------------------------------------------|
| POST   | `/api/calibrate/pga`       | `{"duration": 1.0}` – PGA-Faktoren (Spannung 0,05–0,23 V nötig) |
| POST   | `/api/calibrate`           | `{"resistor": 100000, "ref_ohm": 999.75, "duration": 10.0, "r1": 100, "r3": 100}` (`r1`/`r3` optional, sonst aus der Validierungskonfiguration) |
| POST   | `/api/calibrate/adc_load`  | `{"r_ext": 999870, "duration": 3.0}` – Fit des ADC-Eingangsmodells (100-kΩ-Bereich, R_ext = R1 + R2 + R3 ≈ 1 MΩ) |
| POST   | `/api/calibrate/zero`      | `{"duration": 1.0}` – Nullabgleich bei offenem Prüfkopf |
| POST   | `/api/calibration/save`    | `{"values": {...}, "zero": {...}, "pga_gain": {...}, "adc_load": {...}}` |

`/api/calibrate` misst Shunt-, Sense- und Force-Spannung und die Versorgung mit
automatischer Verstärkung und Offsetkorrektur. Zurück kommt der Bereichswert
aus der Netzwerkrechnung der Kette mit ADC-Lasten. `r_eff` ist der Wert ohne
Korrektur, `load_k = r_true/r_eff`, `raw` enthält die Rohdaten für die spätere
Neuberechnung:

```json
{"ok": true, "resistor": 100000, "calibrated_value": 100076.4, "r_true": 100076.4,
 "r_eff": 100110.6, "load_k": 0.99966, "raw": {"u_s": 3.2585, "u_p": 0.03255, "u_f": 0.0399,
 "u_sup": 3.3061, "pga_shunt": 1, "pga_probe": 5, "ref": 999.75, "r1": 100, "r3": 100},
 "u_shunt": 3.2585, "u_probe": 0.03255, "u_rel": 2.4e-4, "warning": "", "date": "2026-10-29T10:00:00"}
```

`/api/calibrate/adc_load` liefert `fit` (`sd`, `sd_sigma`, `vcm`, `vcm_sigma`,
`chi2_dof`, `n_points`; Fit an ±2,048 … ±0,256 V), `r_shunt` und je PGA in `rows`:
`u_node`, `y` (scheinbarer Leitwert 1/Z in S), `y_fit`, `resid_sigma`, `in_fit`, `x_meas`,
`x_fit` (Wirkung im 100-kΩ-Bereich), `measured`. Dazu kommen `adc_load` (direkt
an `/api/calibration/save` übergeben) und `warning`. `{"adc_load": {"reset": true}}`
stellt das Standardmodell wieder her.

`/api/calibration/save` übernimmt alles oder nichts. Nach dem Speichern werden
alle Bereiche mit Rohdaten mit dem aktuellen Modell neu berechnet (Antwort:
`recomputed`).

Erst `/api/calibration/save` schreibt nach `calibration.json`. `values`
akzeptiert je Bereich ein Objekt (aus `/api/calibrate`) oder eine Zahl
(manuelle Eingabe, Format von Version 1).

### Diagnose

| Method | Path                | Beschreibung                                                   |
|--------|---------------------|----------------------------------------------------------------|
| GET    | `/api/diagnostics`  | Versorgung, Sense-Null, je Bereich Strom/Spannung, I²C-Prüfung |
| GET    | `/api/i2c`          | I²C-Takt (System, gemessen), Wandlungsrate, ADC-Konfiguration, Empfehlungen |
| GET    | `/api/raw?channel=shunt&range_ohm=1000&duration=5` | Rohwerte als CSV (`channel`: `probe`, `shunt`, `force`, `supply`; `range_ohm=0`: alle Bereiche aus) |

Kalibrierung, Diagnose und Rohdaten sind nur bei gestoppter Messung möglich
(sonst HTTP 409).

### CSV / Metadaten Download

| Method | Path                     | Beschreibung                                   |
|--------|--------------------------|------------------------------------------------|
| GET    | `/api/csv/continuous`    | Live-Verlauf als CSV (alle Spalten)            |
| GET    | `/api/csv/series`        | Letzte Serien-Messung als CSV                  |
| GET    | `/api/meta/series`       | Metadaten der letzten Serie (JSON)             |

Browser triggert Download. Header: `Content-Disposition: attachment`.

CSV-Spalten 1–7 wie in Version 1 (`Time_s, Resistance_Ohm,
SheetResistance_Ohm_sq, Conductivity_S_m, U_shunt_V, U_probe_V, Current_A`),
danach u. a. `Valid, Flags, Range_Ohm, R_shunt_eff_Ohm, PGA_shunt_FS_V,
PGA_probe_FS_V, n_shunt, n_probe, u_rel_R, U_shunt_raw_V, U_probe_raw_V,
Zero_shunt_V, Zero_probe_V, Drift_shunt_rel, U_force_V, R_ext_Ohm,
R_outer_Ohm, P_shunt_W, Resistivity_Ohm_m, Geometry_factor, Thickness_factor,
Timestamp, Conv_rate_SPS, Deviation_ref_rel, ADC_load_factor_k` (k = I · R_s / U). Ungültige Werte: `nan`.

## WebSocket

Endpoint: `ws://<pi-ip>:8000/ws`

Nach dem Connect schickt der Server sofort den aktuellen State, danach
fließen Live-Messdaten ein. Nachrichten-Typen:

### `state` (initial nach connect)

```json
{"type": "state", "data": { ...state_dict... }}
```

### `measurement` (während kontinuierlicher Messung)

```json
{
  "type": "measurement",
  "data": {
    "t": 12.4,            // Zeit seit Start [s]
    "valid": true,
    "flags": [],          // z. B. "no_contact", "low_current_signal", "unstable", "shunt_power"
    "r": 1234.5,          // Widerstand U/I [Ω]
    "rs": 5210.3,         // Schichtwiderstand [Ω/□] (mit Geometriefaktor), null im Validierungsmodus
    "c": 1.34e7,          // Leitfähigkeit [S/m]
    "vs": 0.0405,         // U_shunt, offsetkorrigiert [V]
    "up": 0.0500,         // U_Sense, offsetkorrigiert [V]
    "i": 4.05e-5,         // Strom [A]
    "u_rel": 0.0004,      // relative Unsicherheit des Punkts (1σ)
    "range_ohm": 1000,    // aktiver Bereich
    "pga_probe": 5, "pga_shunt": 5,
    "n_probe": 76, "n_shunt": 152, "sps": 530,
    "r_outer": 201.4,     // Außenwiderstand (Kontakte bzw. R1+R3) [Ω]
    "dev": 0.0012,        // Abweichung zur Referenz (nur Validierungsmodus)
    "std_r": 1.2, "ci_r": 0.7, "mean_r": 1234.4,
    "n_window": 8, "window_size": 10
  }
}
```

### Serien-Messungen und Sweep

`series_start` (im Sweep zusätzlich `"sweep": true, "steps": 4`):
```json
{"type": "series_start", "duration": 5.0}
```

`series_progress` (nach jedem Messpunkt; im Sweep zusätzlich `step`/`steps`):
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
  "validation": {...}     // Ergebniszeile, nur im Validierungsmodus
}
```

`sweep_step` (nach jedem Bereich) und `sweep_done`:
```json
{"type": "sweep_done", "results": [...], "aborted": false}
```

`error`:
```json
{"type": "error", "message": "Serie abgebrochen: …"}
```

## OpenAPI / Swagger

FastAPI generiert automatisch ein Swagger-UI unter:

```
http://<pi-ip>:8000/docs
```

und ein Redoc-UI unter:

```
http://<pi-ip>:8000/redoc
```

Praktisch zum Testen einzelner Endpoints ohne curl-Boilerplate.

## Beispiel: curl

Continuous starten, 2 s laufen lassen, stoppen, CSV runterladen:

```bash
PI=http://10.42.0.1:8000

curl -X POST "$PI/api/range" -H "Content-Type: application/json" \
     -d '{"mode": "1000"}'

curl -X POST "$PI/api/start"
sleep 2
curl -X POST "$PI/api/stop"

curl -OJ "$PI/api/csv/continuous"
```

Live-Stream via `websocat`:

```bash
websocat ws://10.42.0.1:8000/ws
```
