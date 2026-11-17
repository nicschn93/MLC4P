# MLC4P-System

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.XXXXXXX.svg)](https://doi.org/10.5281/zenodo.XXXXXXX)
[![License: CERN-OHL-S-2.0](https://img.shields.io/badge/hardware-CERN--OHL--S--2.0-blue.svg)](LICENSES/CERN-OHL-S-2.0.txt)
[![License: MIT](https://img.shields.io/badge/software-MIT-blue.svg)](LICENSES/MIT.txt)
[![License: CC BY 4.0](https://img.shields.io/badge/docs-CC%20BY%204.0-lightgrey.svg)](LICENSES/CC-BY-4.0.txt)

> One-sentence description of the device and the scientific problem it solves.

Open-source design files of the device described in the *HardwareX* article:

> N. Schneider & J. Meyer *et al.*, MLC4P-System: Modular, Low-Cost 4-Point Probe Measurement System, HardwareX XX (2026) e00000. <https://doi.org/10.1016/j.ohx.XXXX.eXXXXX> *(add after acceptance)*

The archived, citable release of these files is on Zenodo: <https://doi.org/10.5281/zenodo.XXXXXXX> *(add after the first release)*.

![Photo of the assembled device](docs/images/overview.jpg)

## Hardware at a glance

Mirrors the specifications table of the article.

| | |
|---|---|
| **Hardware name** | |
| **Subject area** | e.g. Engineering and materials science, Energy storage |
| **Hardware type** | e.g. Measurement device, Electrochemical cell, Sample handling |
| **Closest commercial analog** | e.g. product name, or "No commercial analog is available" |
| **Open source license** | CERN-OHL-S-2.0 (hardware), MIT (software), CC-BY-4.0 (documentation) |
| **Cost of hardware** | approx. XXX EUR |
| **Source file repository** | <https://doi.org/10.5281/zenodo.XXXXXXX> |
| **OSHWA certification UID** | optional, delete the row if not certified |

## What the device does

Two to four sentences: the measurement or task, key specifications (range, resolution, speed, in SI units), and the demonstrated scientific application.

## Repository content

| Folder | Content |
|---|---|
| [`hardware/cad/`](hardware/cad) | Mechanical design of the enclosure and the probe head: STEP and STL |
| [`hardware/pcb/`](hardware/pcb) | KiCad project, Gerber and drill files, schematic and layout PDFs |
| [`software/`](software) | Firmware and host software |
| [`bom/`](bom) | Bill of materials (`BOM.csv`) |
| [`docs/`](docs) | Build instructions, operation instructions, validation, safety |
| [`LICENSES/`](LICENSES) | Full license texts, scope in [`LICENSE.md`](LICENSE.md) |

## Design files summary

Identical to the "Design files summary" table of the article. Keep both in sync.

| Design filename | File type | Open source license | Location of the file |
|---|---|---|---|
| `MLC4P_device_body.step`, `MLC4P_device_lid.step` | Enclosure CAD (STEP AP214) | CERN-OHL-S-2.0 | [`hardware/cad/step/`](hardware/cad/step) |
| `MLC4P_device_body.stl`, `MLC4P_device_lid.stl` | Enclosure, 3D-print meshes | CERN-OHL-S-2.0 | [`hardware/cad/stl/`](hardware/cad/stl) |
| `MLC4P_probe_head_part_1.step`, `MLC4P_probe_head_part_2.step`, `MLC4P_probe_head_pin_plate.step` | Probe head CAD (STEP AP214) | CERN-OHL-S-2.0 | [`hardware/cad/step/`](hardware/cad/step) |
| `MLC4P_probe_head_part_1.stl`, `MLC4P_probe_head_part_2.stl`, `MLC4P_probe_head_pin_plate.stl` | Probe head, 3D-print meshes | CERN-OHL-S-2.0 | [`hardware/cad/stl/`](hardware/cad/stl) |
| `MLC4P.kicad_sch`, `MLC4P.kicad_pcb`, `MLC4P.kicad_pro` | KiCad 9 project of the measurement PCB | CERN-OHL-S-2.0 | [`hardware/pcb/kicad/`](hardware/pcb/kicad) |
| `4-pt-measurement.zip`, `jlcpcb_bom.csv`, `jlcpcb_positions.csv` | Gerber and drill files, assembly BOM and pick-and-place file | CERN-OHL-S-2.0 | [`hardware/pcb/gerber/`](hardware/pcb/gerber) |
| `MLC4P_circuit-diagram.pdf`, `MLC4P_pcb_layout.pdf` | Schematic and layout drawings | CERN-OHL-S-2.0 | [`hardware/pcb/pdf/`](hardware/pcb/pdf) |
| `MLC4P.step` | 3D model of the assembled PCB | CERN-OHL-S-2.0 | [`hardware/pcb/step/`](hardware/pcb/step) |
| `4pt_web_v4.py` | Measurement software (Python, FastAPI web UI) | MIT | [`software/host/`](software/host) |
| `setup.sh`, `install-autostart.sh`, `requirements.txt` | Installation scripts and Python dependencies | MIT | [`software/host/`](software/host) |
| `BOM.csv` | Bill of materials | CC-BY-4.0 | [`bom/`](bom) |
| `setup.md` | Raspberry Pi setup guide (headless via SSH or with monitor and keyboard) | CC-BY-4.0 | [`docs/`](docs) |
| `build_instructions.md` and other documents | Documentation | CC-BY-4.0 | [`docs/`](docs) |

## Quick start

1. Order the parts listed in [`bom/BOM.csv`](bom/BOM.csv).
2. Manufacture the mechanical parts and PCBs from the files in [`hardware/`](hardware).
3. Assemble the device following [`docs/build_instructions.md`](docs/build_instructions.md).
4. Set up the Raspberry Pi 5 and install the measurement software, see [`docs/setup.md`](docs/setup.md).
5. Verify the build with [`docs/validation.md`](docs/validation.md) and operate it with [`docs/operation_instructions.md`](docs/operation_instructions.md).

Read [`docs/safety.md`](docs/safety.md) before powering the device.

## Versions

The repository follows [Semantic Versioning](https://semver.org). The files described in the article are release `v1.0.0`, archived on Zenodo. The `main` branch may contain later improvements that the article does not describe. Changes are listed in [`CHANGELOG.md`](CHANGELOG.md).

## Licenses

Hardware, software and documentation are licensed separately, see [`LICENSE.md`](LICENSE.md).

## How to cite

Please cite the article and, where you reuse the design files, the Zenodo archive. [`CITATION.cff`](CITATION.cff) holds the metadata, GitHub offers it under "Cite this repository".

## Contact

Corresponding author: Name, institution, email. For questions and bug reports please open a GitHub issue.
