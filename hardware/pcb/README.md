# PCB design

| Folder | Content |
|---|---|
| `kicad/` | KiCad project (`.kicad_pro`, `.kicad_sch`, `.kicad_pcb`) plus project-local symbol/footprint libraries and 3D models |
| `gerber/` | Fabrication outputs: Gerber and drill files as one `.zip`, plus pick-and-place file |
| `pdf/` | Schematic PDF, assembly drawing, fabrication drawing for reviewers and builders |

## Conventions

- KiCad version: state it here (e.g. KiCad 9.x) and in the article.
- Use **project-local libraries** (`kicad/libs/`) so the project opens without global library setup. Check the license of every imported symbol, footprint and 3D model.
- Run ERC and DRC without errors before each release. Fix or document warnings.
- Export before tagging a release: schematic PDF, Gerber/drill zip, BOM (copy to [`bom/BOM.csv`](../../bom/BOM.csv)), STEP of the board.
- Name outputs with the board name and revision: `board_rev1_gerber.zip`.
