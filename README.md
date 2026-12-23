# MLC4P-System

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25559934.svg)](https://doi.org/10.5281/zenodo.25559934)
[![License: CERN-OHL-S-2.0](https://img.shields.io/badge/hardware-CERN--OHL--S--2.0-blue.svg)](LICENSES/CERN-OHL-S-2.0.txt)
[![License: MIT](https://img.shields.io/badge/software-MIT-blue.svg)](LICENSES/MIT.txt)
[![License: CC BY 4.0](https://img.shields.io/badge/docs-CC%20BY%204.0-lightgrey.svg)](LICENSES/CC-BY-4.0.txt)

> A modular, low-cost four-point probe for the sheet resistance and electrical conductivity of thin films and battery electrodes, small enough to be operated over Wi-Fi inside a glovebox.

Open-source design files of the device described in the *HardwareX* article:

> N. Schneider, J. Meyer, A. Fill, K.P. Birke, MLC4P-System: Modular, Low-Cost 4-Point Probe Measurement System, HardwareX (2026), *submitted*.

The citable release `v1.0.0` of these files is archived on Zenodo: <https://doi.org/10.5281/zenodo.25559934>.

![MLC4P-System inside a glovebox: the measurement unit next to the sample, the hand-held probe head on an electrode disc](docs/images/overview.jpg)

## Hardware at a glance

Mirrors the specifications table of the article.

| | |
|---|---|
| **Hardware name** | MLC4P-System: Modular, Low-Cost 4-Point Probe Measurement System |
| **Subject area** | Engineering and material science; Educational tools and open source alternatives to existing infrastructure |
| **Hardware type** | Measuring physical properties and in-lab sensors |
| **Closest commercial analog** | Ossila Four-Point Probe System T2001A5 |
| **Open source license** | CERN-OHL-S-2.0 (hardware), MIT (software), CC BY 4.0 (documentation) |
| **Cost of hardware** | approx. 216 € excl. VAT per unit; approx. 260 € for a single unit because the PCB is ordered in batches of five |
| **Source file repository** | <https://doi.org/10.5281/zenodo.25559934> (release `v1.0.0`); development version: <https://github.com/nicschn93/MLC4P> |

## What the device does

A Raspberry Pi 5 controls a measurement board with four switchable 0.1 % shunt resistors (100 Ω to 100 kΩ) and a 16-bit ADC (ADS1115). Instead of a current source, the sample is driven from the 3.3 V supply and the current is measured (up to about 33 mA). Probe heads are exchanged through a LEMO 0B connector; the custom 3D-printed probe head has spring-loaded pins at 2.5 mm spacing. A web interface, reached over LAN or Wi-Fi, runs the measurement, applies finite-geometry corrections (lateral after Smits, thickness after Weller) and exports the data as CSV.

Validation, summarised from the article (raw data and evaluation script in [`data/`](data)):

- Electronics against four-wire reference resistors measured with a 6½-digit multimeter: within ±0.02 % from 100 Ω to 10 kΩ, −0.07 % at 100 kΩ, −0.30 % at 1 MΩ.
- Cross-validation against a commercial four-point probe on ITO and FTO coated glass (7.7–25.9 Ω/□): custom electronics −1.4 % to +4.5 %, complete system −8.5 % to +4.9 %.
- Free-standing zinc-ion battery cathodes, 1–3 mm thick: conductivity within −7.7 % to +9.5 % of the commercial system after geometry correction; scatter 0.04–0.35 % within a series and 0.7–8.6 % between placements of the probe head.

## Repository content

| Folder | Content |
|---|---|
| [`hardware/cad/`](hardware/cad) | Mechanical design of the enclosure and the probe head: STEP and STL |
| [`hardware/pcb/`](hardware/pcb) | KiCad project, Gerber and drill files, assembly files, schematic and layout PDFs, STEP model of the board |
| [`software/`](software) | Measurement software for the Raspberry Pi (Python, FastAPI web interface) and installation scripts |
| [`bom/`](bom) | Bill of materials (`BOM.csv`) |
| [`docs/`](docs) | Setup guide, build and operation instructions, validation, safety, third-party components |
| [`data/`](data) | Validation data and the script that reproduces the numbers of the article |
| [`LICENSES/`](LICENSES) | Full license texts, scope in [`LICENSE.md`](LICENSE.md) |

## Design files summary

Corresponds to the "Design files summary" table of the article.

| Design filename | File type | Open source license | Location of the file |
|---|---|---|---|
| `MLC4P.kicad_pro`, `MLC4P.kicad_sch`, `MLC4P.kicad_pcb` | KiCad 9 project of the measurement PCB | CERN-OHL-S-2.0 | [`hardware/pcb/kicad/`](hardware/pcb/kicad) |
| `MLC4P_device_body`, `MLC4P_device_lid` | Enclosure CAD, STEP (AP214) and STL | CERN-OHL-S-2.0 | [`hardware/cad/step/`](hardware/cad/step), [`hardware/cad/stl/`](hardware/cad/stl) |
| `MLC4P_probe_head_part_1`, `MLC4P_probe_head_part_2`, `MLC4P_probe_head_pin_plate` | Probe head CAD, STEP (AP214) and STL | CERN-OHL-S-2.0 | [`hardware/cad/step/`](hardware/cad/step), [`hardware/cad/stl/`](hardware/cad/stl) |
| `4pt_web_v4.py` | Measurement software (Python source) | MIT | [`software/host/`](software/host) |
| `setup.sh`, `install-autostart.sh` | Installation scripts (shell) | MIT | [`software/host/`](software/host) |
| `MLC4P_circuit-diagram.pdf`, `MLC4P_pcb_layout.pdf`, `4-pt-measurement.zip`, `jlcpcb_bom.csv`, `jlcpcb_positions.csv`, `MLC4P.step` | Schematic and fabrication files: PDF drawings, Gerber/drill files, assembly BOM and pick-and-place file, STEP model of the assembled board | CERN-OHL-S-2.0 | [`hardware/pcb/`](hardware/pcb) (`pdf/`, `gerber/`, `step/`) |
| `BOM.csv` | Bill of materials (CSV) | CC BY 4.0 | [`bom/`](bom) |

The documentation in [`docs/`](docs) and the validation data in [`data/`](data) complement these files.

## Quick start

1. Order the parts listed in [`bom/BOM.csv`](bom/BOM.csv) and the measurement PCB from the files in [`hardware/pcb/`](hardware/pcb).
2. Print the enclosure and the probe head from [`hardware/cad/stl/`](hardware/cad/stl).
3. Assemble the device following [`docs/build_instructions.md`](docs/build_instructions.md).
4. Set up the Raspberry Pi 5 and install the measurement software, see [`docs/setup.md`](docs/setup.md).
5. Calibrate and check the build with reference resistors ([`docs/validation.md`](docs/validation.md)), then measure following [`docs/operation_instructions.md`](docs/operation_instructions.md).

Read [`docs/safety.md`](docs/safety.md) before powering the device.

## Versions

The repository follows [Semantic Versioning](https://semver.org). The files described in the article are release `v1.0.0`, archived on Zenodo. The `main` branch may contain later improvements that the article does not describe. Changes are listed in [`CHANGELOG.md`](CHANGELOG.md).

## Licenses

Hardware, software and documentation are licensed separately, see [`LICENSE.md`](LICENSE.md).

## How to cite

Please cite the article and, where you reuse the design files, the Zenodo archive. [`CITATION.cff`](CITATION.cff) holds the metadata; GitHub offers it under "Cite this repository".

## Contact

Nicolas Schneider (<nicolas.schneider@ipv.uni-stuttgart.de>) and Jens Meyer (<jens.meyer@ipv.uni-stuttgart.de>), University of Stuttgart, Institute for Photovoltaics, Chair for Electrical Energy Storage Systems. For questions and bug reports please open a GitHub issue.
