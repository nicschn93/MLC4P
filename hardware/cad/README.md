# Mechanical design (CAD)

| Folder | Content | Format |
|---|---|---|
| `source/` | Editable native design (Autodesk Fusion 360 archive) | `.f3z` (preferred over `.f3d`, includes references) |
| `step/` | Neutral exchange format for each part and the assembly | `.step` (AP214) |
| `stl/` | Print-ready meshes, one file per printed part | `.stl` |
| `drawings/` | 2D drawings with dimensions and tolerances for machined parts | `.pdf`, `.dxf` for laser cutting |

## Conventions

- One file per part, English names, `lowercase_with_underscores`, no spaces: `housing_top.step`.
- Assembly file: `assembly.f3z` / `assembly.step`.
- Add the revision to the file header or title block, not to the file name. Git tags carry the version.
- Units: mm.
- Always provide the STEP export, so that the design can be opened without Fusion 360.
- Print settings and material for each printed part go into [`docs/build_instructions.md`](../../docs/build_instructions.md).
