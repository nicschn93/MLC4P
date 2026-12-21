# Licensing

This repository uses separate licenses for hardware, software and documentation, as required for an open-hardware publication. Full texts are in [`LICENSES/`](LICENSES). Every file is covered by exactly one license:

| Scope | Paths | License | SPDX identifier |
|---|---|---|---|
| Hardware designs (CAD, PCB, schematics, drawings) | `hardware/` | CERN Open Hardware Licence v2, strongly reciprocal | `CERN-OHL-S-2.0` |
| Software | `software/`, `data/scripts/` | MIT License | `MIT` |
| Documentation, BOM, images, validation data | `docs/`, `bom/`, `data/` (except `data/scripts/`), `README.md` | Creative Commons Attribution 4.0 | `CC-BY-4.0` |

Copyright (c) 2026 Nicolas Schneider, Jens Meyer; University of Stuttgart, Institute for Photovoltaics (IPV) - Chair for Electrical Energy Storage Systems.

Software (`software/`): Copyright (c) 2026 Nicolas Schneider, Jens Meyer; University of Stuttgart, Institute for Photovoltaics (IPV) - Chair for Electrical Energy Storage Systems.

## Notes

- Third-party components (libraries, footprints, symbols, 3D models) keep their original licenses. They are listed in [`docs/third_party.md`](docs/third_party.md).
- If you choose different licenses, change this file, the license column in `README.md`, the SPDX headers in source files and the `license` field in `CITATION.cff`, and use the same licenses in the HardwareX design files table.
