# Validation data

Raw and tabulated data behind the validation section of the HardwareX article, and a script that reproduces the reported numbers. Licensed under CC BY 4.0 (data) and MIT (script), see [`LICENSE.md`](../LICENSE.md).

```
python data/scripts/evaluate.py
```

prints the finite-size corrected sheet resistances of the TCO cross-validation and the four-wire resistance, thickness-corrected sheet resistance and conductivity of the zinc-ion battery cathodes, for both instruments. The script needs only the Python standard library; its geometry correction is the one implemented in the measurement software (`software/host/4pt_web_v4.py`, version 4.1).

## Folder content

| Path | Content |
|---|---|
| [`tco_cross_validation/sheet_resistance_individual.csv`](tco_cross_validation/sheet_resistance_individual.csv) | Individual sheet resistance values of two ITO and two FTO coated glass substrates, four device / probe-head combinations, three placements each (recorded 10 November 2026) |
| [`zib_cathodes/mlc4p/E1` … `E3`](zib_cathodes/mlc4p) | Series files exported by the MLC4P measurement software (one CSV per series, ten points each) for three free-standing zinc-ion battery cathodes (recorded 26 November 2026, see the note on time stamps) |
| [`zib_cathodes/commercial/`](zib_cathodes/commercial) | Readings of the commercial reference system on the same cathodes: original spreadsheet and a tidy CSV (`commercial_readings.csv`) |
| [`scripts/evaluate.py`](scripts/evaluate.py) | Evaluation script |

The results of the check with reference resistors are listed in [`docs/validation.md`](../docs/validation.md); their raw data are not part of this folder.

## Instruments and conditions

- **MLC4P-System:** custom measurement electronics and custom probe head, pin spacing s = 2.5 mm, software version 4.1, auto-range (100 Ω range for all samples shown here).
- **Commercial reference:** GP Solar 4-TEST probe stage (s = 1.5 mm, pin diameter 0.54 mm) with a Keithley 6220 current source (10 mA) and a Keithley 2700 multimeter.

## TCO cross-validation

`Rs_infinite_sheet_Ohm_sq` is calculated with C = π/ln 2 (infinite sheet). The coating is a centred 17 mm × 25 mm strip on a 25 mm × 25 mm glass substrate; the probe head was placed in the centre with the pin row parallel to the 25 mm side. The finite-size corrected values follow by multiplication with C/4.5324, where C = 4.2966 for s = 1.5 mm and C = 3.9437 for s = 2.5 mm. Laboratory sample IDs: ITO 1 = ITO (V), ITO 2 = ITO (VI), FTO 1 = FTO (V), FTO 2 = FTO (VI). For the fully custom configuration, the two ITO rows were swapped according to a note in the laboratory book.

## Zinc-ion battery cathodes

| Electrode | Thickness t / mm | Length along the pin row a / mm | Width w / mm |
|---|---|---|---|
| E1 | 3.0 | 28 | 18 |
| E2 | 1.0 | 20 | 15 |
| E3 | 2.2 | 20 | 15 |

**MLC4P series files.** The probe head was placed again before each series. Main columns: `Resistance_Ohm` (four-wire resistance V/I), `SheetResistance_Ohm_sq` (lateral correction only), `Conductivity_S_m` (lateral and thickness correction), `Current_A`, `U_shunt_V`, `U_probe_V`, raw voltages and zero values, PGA settings, `R_ext_Ohm` (resistance of the external circuit), `R_outer_Ohm` (R_ext − R, force path outside the sense probes), `Geometry_factor` (C_lat), `Thickness_factor` (C_t), `Flags`, `Conv_rate_SPS` and `ADC_load_factor_k`. Points with `Valid` = 0 are excluded from the evaluation. The flag `shunt_power` marks a shunt dissipation above the software's warning threshold of 50 mW (self-heating of the 0805 shunt possible); in these series it was 58–91 mW at 24–30 mA in the 100 Ω range.

Notes on the files:
- `E1/series_20261030_204314.csv` was exported as `…_run1.csv`; it was renamed without changing its content.
- A second export of `E1/series_20261030_205148.csv` under another name was identical and has been left out.
- A 10 s series of E2 (20261030_212121, marked as not to be used) and a series of E3 (20261030_213808) are not part of the evaluation in the article and are not included.
- Line endings of the CSV files were normalised to LF by the repository settings; the content is unchanged.
- **Time stamps of the MLC4P series files:** the clock of the Raspberry Pi was not set before the cathode measurements. The date in the file names (30 October 2026) is wrong; the measurements were made on 26 November 2026, the same day as those with the commercial system. The device clock was behind by 26 days, 18 hours and 15 minutes, constant within 7 s over all 16 files (file name compared with the time of the download). The file names were left unchanged.

**Commercial readings.** The spreadsheet lists ten readings per cathode. The instrument displays either the four-wire resistance V/I or the sheet resistance 4.532·V/I, and the spreadsheet column names do not always match the displayed quantity. `commercial_readings.csv` therefore assigns the quantity from the magnitude of the value (`displayed_quantity`) and converts all readings to `V_over_I_Ohm`. Consecutive readings form pairs with the same value within rounding (column `placement`, inferred from this pairing): the ten readings correspond to five placements of the probe head, each read twice.

**Evaluation.** Sheet resistance R□ = C_lat · C_t · V/I = ρ/t and conductivity σ = 1/(R□ · t), with C_lat for a centred rectangle (exact series solution after Smits) and C_t after Weller for a layer on a non-conducting substrate, each for the pin spacing of the respective probe head. For thick, finite samples the product of the two factors is an approximation.
