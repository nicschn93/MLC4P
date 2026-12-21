# Validation and characterization

How to check a newly built MLC4P-System, and the results reported in the article. The raw data and an evaluation script that reproduces the numbers are in [`data/`](../data).

## Check of a new build with reference resistors

1. Build a three-resistor chain R1–R2–R3 with R1 = R3 = 100 Ω (metal film); R1 and R3 emulate the contact resistances at the force probes. Measure R2 (100 Ω to 1 MΩ) in four-wire mode with a 6½-digit multimeter; a two-wire measurement overestimates the 100 Ω resistor by about 0.1 % and must not be used.
2. Calibrate the device with this chain, see [`operation_instructions.md`](operation_instructions.md#calibration).
3. In the mode "Resistor validation (4-wire)", measure each R2 over all ranges (10 s per range).
4. Expected result with automatic range selection: deviation from the four-wire reference within ±0.02 % from 100 Ω to 10 kΩ, about −0.07 % at 100 kΩ and about −0.3 % at 1 MΩ. Manually selected, unfavourable ranges can deviate by up to ±1 % because of the input impedance of the ADC.
5. Quick check after a modification of the PCB: two validation sweeps with R2 = 100 Ω and 1 kΩ; if they deviate by more than about 0.05 % from the values below, recalibrate the ranges.

## Results reported in the article

**Electronics with reference resistors** (R1 = R3 = 100 Ω, automatic range selection, 10 s per measurement, 30 October 2026; reference values from a Keithley 2100 in four-wire mode; U: expanded uncertainty, k = 2):

| R2 (nominal) | Reference / Ω | Range (auto) | Deviation / % | U (k = 2) / % |
|---|---|---|---|---|
| 100 Ω | 99.888 | 100 Ω | −0.003 | 0.022 |
| 1 kΩ | 999.68 | 100 Ω | +0.018 | 0.017 |
| 10 kΩ | 9 971.9 | 100 Ω | +0.001 | 0.017 |
| 100 kΩ | 99 555 | 1 kΩ | −0.073 | 0.019 |
| 1 MΩ | 999 600 | 10 kΩ | −0.30 | 0.12 |

**Cross-validation on TCO coated glass.** Two ITO and two FTO substrates, measured with the four combinations of custom or commercial electronics (Keithley 6220 / 2700) and custom or commercial probe head (GP Solar 4-TEST), three placements each. After finite-size correction, the custom electronics deviated from the fully commercial reference by −1.4 % to +4.5 %, the complete MLC4P-System by −8.5 % to +4.9 %; the larger deviations are mainly associated with the probe head. Data: [`data/tco_cross_validation/`](../data/tco_cross_validation).

**Free-standing zinc-ion battery cathodes** (1–3 mm thick). Within a series, V/I scattered by 0.04–0.35 %; between placements of the probe head by 0.7–8.6 %. After lateral and thickness correction for each probe head, the conductivities (42–436 S m⁻¹) differed from the commercial system by −7.7 % to +9.5 %. Data: [`data/zib_cathodes/`](../data/zib_cathodes).

## Known limitations

- The current is measured, not set, and depends on the external circuit (22–30 mA in the measurements above). It is not reversed: the zero measurement removes static offsets such as thermoelectric voltages, but not effects that depend on the current direction.
- Below 100 Ω, the electronics were not checked with reference resistors; the four-wire resistances of the samples above (0.54–6.1 Ω) lie in this range.
- Above 1 MΩ, the electronics were not validated.
- The geometry corrections assume a homogeneous, isotropic layer on a non-conducting substrate. Electrodes on a metal current collector cannot be measured directly; for thick samples of finite size, the product of thickness and lateral correction is an approximation.
- With the hand-held probe head, contact force and angle depend on the placement; the TCO cross-validation used a test stand with a mechanical stop.
