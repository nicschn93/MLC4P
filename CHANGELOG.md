# Changelog

All notable changes to the design files. Format based on [Keep a Changelog](https://keepachangelog.com), versioning per [SemVer](https://semver.org).

## [Unreleased]

### Changed
- Measurement software renamed from `4pt_web_v4.py` to `4pt_web.py` (content unchanged, version 4.1); scripts and
  documentation adapted. Existing installations: run `sudo ./install-autostart.sh` once after updating.

## [1.0.0] - 2026-12-23

Initial release. Corresponds to the version described in the HardwareX article.

### Added
- Measurement software v4.1 (`software/host/4pt_web_v4.py`) with installation scripts
  (`setup.sh`, `install-autostart.sh`), dependencies (`requirements.txt`), documentation
  (`software/host/docs/`) and software changelog (`software/host/CHANGELOG.md`).
- Earlier software versions v2 and v3 in `software/host/legacy/`.
- Software licensed under MIT (`LICENSES/MIT.txt`, SPDX headers in all source files); third-party components listed in `docs/third_party.md`.
- Chart.js pinned to the tested version 4.4.1 in `setup.sh` and the documentation.
- `.gitignore` rules for device-specific runtime files (calibration, settings, measurement data) and the downloaded Chart.js library.
- PCB design files (`hardware/pcb/`): KiCad 9 project, Gerber and drill files with JLCPCB assembly files,
  schematic and layout PDFs, STEP model of the assembled board.
- Raspberry Pi setup guide `docs/setup.md` (headless via SSH or with monitor and keyboard, static LAN address,
  Wi-Fi hotspot, troubleshooting).
- Enclosure and probe head CAD files (`hardware/cad/`, STEP and STL).
- Validation data (`data/`): TCO cross-validation, zinc-ion battery cathodes (MLC4P series files and commercial
  readings) and `data/scripts/evaluate.py`, which reproduces the numbers of the article.
- Build and operation instructions, validation and safety documents (`docs/`), README with specifications and
  photo of the device.

### Changed
- `bom/BOM.csv` matches the article: designators SBC1 (Raspberry Pi) and X1 (LEMO socket), hand-soldered pin
  headers J1/J2 added, total 216.32 EUR excl. VAT.
- Software documentation and change log translated to English.
- `.gitignore` no longer excludes `data/`.
