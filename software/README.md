# Software

| Folder | Content |
|---|---|
| `firmware/` | Microcontroller firmware (source; optional precompiled binary in `firmware/release/`) |
| `host/` | Host-side software for control, acquisition and analysis |

All software: `GPL-3.0-or-later`. Add an SPDX header to each source file:

```python
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) YEAR Author Name(s)
```

## Installation

State tested versions explicitly: OS, Python, libraries, toolchain. Pin dependencies (`requirements.txt` / `environment.yml` / `platformio.ini`).

```bash
cd software/host
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Usage

Minimal example that reproduces a measurement or figure from the article.

## Tests

How to run unit tests / hardware-in-the-loop self-test.
