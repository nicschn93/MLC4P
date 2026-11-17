# Mechanical design (CAD)

| Folder | Content | Format |
|---|---|---|
| `step/` | Neutral exchange format for each part, for modification in any CAD software | `.step` (AP214) |
| `stl/` | Print-ready meshes, one file per printed part | `.stl` (binary) |

## Parts

| Part | STEP | STL | Outer dimensions |
|---|---|---|---|
| Enclosure, body | [`MLC4P_device_body.step`](step/MLC4P_device_body.step) | [`MLC4P_device_body.stl`](stl/MLC4P_device_body.stl) | 110 × 75 × 55 mm |
| Enclosure, lid | [`MLC4P_device_lid.step`](step/MLC4P_device_lid.step) | [`MLC4P_device_lid.stl`](stl/MLC4P_device_lid.stl) | 110 × 75 × 4 mm |
| Probe head, housing half 1 | [`MLC4P_probe_head_part_1.step`](step/MLC4P_probe_head_part_1.step) | [`MLC4P_probe_head_part_1.stl`](stl/MLC4P_probe_head_part_1.stl) | half cylinder, Ø 45 × 30 mm |
| Probe head, housing half 2 | [`MLC4P_probe_head_part_2.step`](step/MLC4P_probe_head_part_2.step) | [`MLC4P_probe_head_part_2.stl`](stl/MLC4P_probe_head_part_2.stl) | half cylinder, Ø 45 × 30 mm |
| Probe head, pin holder plate | [`MLC4P_probe_head_pin_plate.step`](step/MLC4P_probe_head_pin_plate.step) | [`MLC4P_probe_head_pin_plate.stl`](stl/MLC4P_probe_head_pin_plate.stl) | 20 × 14 × 2 mm, four Ø 1.1 mm holes |

The probe head parts share one coordinate system, so they are in their assembled position when imported together.

## Conventions

- One file per part, the same base name for the STEP and the STL file.
- Units: mm.
- Add the revision to the file header or title block, not to the file name. Git tags carry the version.
- Print settings and material for each printed part go into [`docs/build_instructions.md`](../../docs/build_instructions.md).
