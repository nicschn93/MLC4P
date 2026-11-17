# PCB design

Measurement PCB of the MLC4P system: two-layer board, approx. 28 mm × 30 mm, with the ADS1115 ADC, four switchable precision shunts (100 Ω, 1 kΩ, 10 kΩ, 100 kΩ; 0.1 %) and BSS138 range-switching MOSFETs. Designed with KiCad 9.0.

| Folder | Content |
|---|---|
| [`kicad/`](kicad) | KiCad project: `MLC4P.kicad_pro`, `MLC4P.kicad_sch` (schematic), `MLC4P.kicad_pcb` (layout). Symbols and footprints are taken from the KiCad standard libraries and embedded in the project files. |
| [`gerber/`](gerber) | Fabrication files as ordered at JLCPCB: Gerber and drill files (`4-pt-measurement.zip`), assembly BOM with LCSC part numbers (`jlcpcb_bom.csv`), pick-and-place file (`jlcpcb_positions.csv`), designator list (`jlcpcb_designators.csv`) and IPC netlist (`jlcpcb_netlist.ipc`) |
| [`pdf/`](pdf) | Schematic (`MLC4P_circuit-diagram.pdf`) and layout drawings (`MLC4P_pcb_layout.pdf`) for reviewers and builders |
| [`step/`](step) | 3D model of the assembled board (`MLC4P.step`), e.g. for enclosure design |

## Fabrication

1. Upload `gerber/4-pt-measurement.zip` to the PCB manufacturer (2 layers, 1.6 mm FR-4).
2. For SMT assembly, upload `gerber/jlcpcb_bom.csv` and `gerber/jlcpcb_positions.csv`. The pin headers J1 (1 × 4) and J2 (1 × 10) are soldered by hand.
3. The shunt resistors R5–R8 must be 0.1 % thin-film types; do not replace them with 1 % parts. If the ADS1115 is out of stock at the assembly service, exclude it and solder it by hand (0.5 mm pitch).

The complete assembly is described in the build instructions of the article and in [`docs/build_instructions.md`](../../docs/build_instructions.md).

## Conventions

- Run ERC and DRC without errors before each release; fix or document warnings.
- Before tagging a release, export the schematic PDF, the Gerber/drill zip, the BOM and the STEP model from the current KiCad files, so that all outputs match the design.
- Check the license of every imported symbol, footprint and 3D model; third-party components are listed in [`docs/third_party.md`](../../docs/third_party.md).
