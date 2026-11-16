# Changelog

All notable changes to the design files. Format based on [Keep a Changelog](https://keepachangelog.com), versioning per [SemVer](https://semver.org).

## [Unreleased]

### Added
- Measurement software v4.1 (`software/host/4pt_web_v4.py`) with installation scripts
  (`setup.sh`, `install-autostart.sh`), dependencies (`requirements.txt`), documentation
  (`software/host/docs/`) and software changelog (`software/host/CHANGELOG.md`).
- Earlier software versions v2 and v3 in `software/host/legacy/`.
- Software licensed under MIT (`LICENSES/MIT.txt`, SPDX headers in all source files); third-party components listed in `docs/third_party.md`.
- Chart.js pinned to the tested version 4.4.1 in `setup.sh` and the documentation.
- `.gitignore` rules for device-specific runtime files (calibration, settings, measurement data) and the downloaded Chart.js library.

## [1.0.0] - YYYY-MM-DD

- Initial release. Corresponds to the version described in the HardwareX article.
