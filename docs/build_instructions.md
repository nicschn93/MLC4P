# Build instructions

Step-by-step assembly so that a person with the listed tools can reproduce the device without further information. Corresponds to the "Build instructions" section of the article.

## Required tools and equipment

| Tool | Purpose | Note |
|---|---|---|
| Example: FDM 3D printer | Housing | Layer height 0.2 mm, PETG |
| Example: Soldering iron | PCB assembly | |

## 1. Mechanical parts

1. Print / machine the parts from `hardware/cad/stl/` or `hardware/cad/step/`. Print settings: …
2. Post-processing: …

## 2. Electronics

1. Order PCB with the files in `hardware/pcb/gerber/` (parameters: 2 layers, 1.6 mm, HASL, …).
2. Solder components according to `hardware/pcb/pdf/assembly_*.pdf` and `bom/BOM.csv`.
3. Check: no shorts between supply rails before first power-up.

## 3. Software

No firmware needs to be flashed. Install the measurement software on the Raspberry Pi 5 (`software/host/setup.sh`), see [`software/README.md`](../software/README.md).

## 4. Final assembly

Numbered steps with photos (`docs/images/build_01.jpg`, …). Name each image file logically and reference it in the text.

## Estimated build time and cost

- Build time: … h
- Total material cost: … EUR (from `bom/BOM.csv`)
