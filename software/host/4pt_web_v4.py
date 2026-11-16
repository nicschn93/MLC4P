# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Nicolas Schneider, Jens Meyer; University of Stuttgart, Institute for Photovoltaics (IPV) - Chair for Electrical Energy Storage Systems
"""
MLC4P-System — Messsoftware (Web UI), Version 4.1
==================================================
FastAPI + WebSocket-Oberfläche für das MLC4P-Vierpunktmessgerät
(Raspberry Pi 5, ADS1115, vier schaltbare Shunts R5–R8 mit BSS138).

Schaltung (Manuskript, Fig. 1):
    FORCE+  = +3,3 V (direkt), am ADC auf AIN2
    FORCE−  = gemeinsamer Knoten der Shunts R5–R8 (100 Ω … 100 kΩ, 0,1 %),
              Low-Side über BSS138 (Gate über 1 kΩ an GPIO17/27/22/24), am ADC auf AIN3
    SENSE+  = AIN0,  SENSE− = AIN1  (differentiell gemessen)
    ADS1115 an I²C 0x48, ALERT/RDY nicht angeschlossen

Messprinzip: I = U(FORCE−)/R_Bereich,kal, korrigiert um den Strom in den ADC-Eingang AIN3 ;  R = U_Sense / I
ADC-Eingangsmodell je PGA: Z_diff gegen GND (bzw. zwischen den Eingängen) und Z_cm gegen eine interne
Gleichtaktspannung V_cm (Datenblatt-Impedanzen, Skalierung und V_cm aus dem Kalibrierschritt „ADC input load“).
Änderungen gegenüber Version 1–3: siehe CHANGELOG.md

Start (Installation siehe README.md / setup.sh):
    source ~/4pt-venv/bin/activate
    python 4pt_web_v4.py
    Browser: http://<pi-ip>:8000

Ohne Hardware (oder mit MLC4P_SIM=1) läuft eine physikalische Simulation;
der simulierte Probenwiderstand wird mit MLC4P_SIM_R (Ω) gesetzt.
"""

import asyncio
import copy
import csv
import io
import json
import math
import os
import random
import re
import statistics
import threading
import time
import zipfile
from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime
from functools import lru_cache
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# --- Hardware-Bibliotheken (auf Nicht-Pi-Systemen optional) ---
try:
    import smbus2 as smbus  # type: ignore
except ImportError:
    try:
        import smbus  # type: ignore
    except ImportError:
        smbus = None

try:
    import RPi.GPIO as GPIO  # type: ignore
    HAS_GPIO = True
except ImportError:
    HAS_GPIO = False

    class _GPIOStub:
        BCM = OUT = LOW = HIGH = 0
        def setmode(self, *a, **k): pass
        def setwarnings(self, *a, **k): pass
        def setup(self, *a, **k): pass
        def output(self, *a, **k): pass
        def cleanup(self, *a, **k): pass
    GPIO = _GPIOStub()


VERSION = "4.1"
VERSION_LABEL = "Version 4.1"   # wird oben in der Oberfläche und im Browser-Tab angezeigt

# ==========================================
# 1. KONFIGURATION
# ==========================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _data_file(name: str) -> str:
    """Bestehende Datei im Arbeitsverzeichnis weiterverwenden, sonst neben dem Skript ablegen."""
    return name if os.path.exists(name) else os.path.join(BASE_DIR, name)


CALIB_FILE = _data_file("calibration.json")
SETTINGS_FILE = _data_file("settings.json")
PROFILES_FILE = _data_file("profiles.json")

GPIO_MAP = {100: 17, 1000: 27, 10000: 22, 100000: 24}   # Bereich → BCM-Pin (Q1–Q4)
RANGE_ORDER = [100, 1000, 10000, 100000]
V_SUPPLY_NOMINAL = 3.3

DEFAULT_SETTINGS = {
    "integration_s": 0.1,      # Messfenster je Kanal; 0,1 s = 5 Perioden (50 Hz) bzw. 6 (60 Hz)
    "offset_mode": "point",    # "point" = Nullmessung je Messpunkt, "periodic", "off"
    "zero_interval_s": 10.0,   # nur für "periodic"
    "auto_ratio": 30.0,        # Auto-Bereich: größter Shunt mit R_shunt ≤ R_extern / auto_ratio
    "settle_s": 0.02,          # Wartezeit nach Bereichs-/Stromumschaltung
    "adc_load_mode": "model",  # Belastung von FORCE− durch den ADC: "model" (ADC-Eingangsmodell) oder "off"
    "supply_interval_s": 10.0, # Versorgungsspannung (AIN2) für das Lastmodell neu messen
    "loop_pause_s": 0.05,      # Pause zwischen Punkten (kontinuierlich)
    "series_pause_s": 0.0,     # Pause zwischen Punkten (Serie)
}

# Prüfköpfe mit bekanntem Nadelabstand s (benachbarte Nadeln)
PROBE_HEADS = {
    "mlc4p": {"label": "MLC4P", "s_mm": 2.5},
    "gp4test": {"label": "GP Solar 4-TEST", "s_mm": 1.5},
}

DEFAULT_GEOMETRY = {
    "probe_head": "mlc4p",     # Schlüssel aus PROBE_HEADS oder "custom"
    "shape": "infinite",       # "infinite", "circle", "rectangle"
    "s_mm": 2.5,               # Nadelabstand; bei Prüfkopf ≠ "custom" aus PROBE_HEADS
    "d_mm": 0.0,               # Kreis: Durchmesser; Rechteck: Breite (quer zur Nadelreihe)
    "a_mm": 0.0,               # Rechteck: Länge (parallel zur Nadelreihe)
    "thickness_um": 60.0,      # Schichtdicke t; 0 = keine Leitfähigkeit berechnen
}

# Validierung mit diskreten Widerständen (R1 – R2 – R3, Abgriff an R2)
VALIDATION_FILE = _data_file("validation_results.json")
REFERENCE_INSTRUMENTS = {
    # Genauigkeit Widerstand (4-Leiter), 1 Jahr: Bereich [Ω] → (% vom Messwert, % vom Bereich)
    "keithley2100": {"label": "Keithley 2100 (1-year spec)",
                     "spec": {100.0: (0.015, 0.004), 1e3: (0.013, 0.002), 1e4: (0.013, 0.002),
                              1e5: (0.013, 0.002), 1e6: (0.015, 0.002), 1e7: (0.045, 0.004),
                              1e8: (0.850, 0.010)},
                     "overrange": 1.2},
    "manual": {"label": "Manual uncertainty", "spec": None},
}
DEFAULT_VALIDATION = {
    "mode": "sheet",           # "sheet" = Schichtprobe mit Prüfkopf, "resistor" = Widerstandsvalidierung
    "r_nominal": 1000.0,       # Nennwert von R2
    "r_ref": None,             # Referenzwert von R2 (Präzisions-DMM, 4-Leiter); None = Nennwert
    "instrument": "keithley2100",
    "u_manual_pct": 0.01,      # Standardunsicherheit der Referenz (k = 1), nur für "manual"
    "r1": 100.0,
    "r3": 100.0,
    "tol_pct": 1.0,
}


def reference_uncertainty(r_ref: float, instrument: str, u_manual_pct: Optional[float]) -> dict:
    """Fehlergrenze und Standardunsicherheit (Rechteckverteilung, u = Grenze/√3) der Referenzmessung."""
    inst = REFERENCE_INSTRUMENTS.get(instrument) or REFERENCE_INSTRUMENTS["manual"]
    spec = inst.get("spec")
    if spec and r_ref and r_ref > 0:
        ovr = inst.get("overrange", 1.0)
        rng = next((b for b in sorted(spec) if b * ovr >= r_ref), max(spec))
        a, b = spec[rng]
        limit = a + b * rng / r_ref
        return {"source": inst["label"], "range": rng, "limit_pct": limit, "u_std_pct": limit / math.sqrt(3)}
    return {"source": inst["label"], "range": None, "limit_pct": None, "u_std_pct": float(u_manual_pct or 0.0)}


def r_tag(r: float) -> str:
    """Kurzform für Dateinamen: 100 → '100', 1000 → '1k', 1e6 → '1M', 4700 → '4.7k'."""
    for f, p in ((1e6, "M"), (1e3, "k")):
        if r >= f:
            return f"{r / f:g}{p}"
    return f"{r:g}"


ROLLING_WINDOW = 10
SERIES_DURATION = 5.0
I_MIN_A = 2e-9                 # darunter gilt: kein Strom / kein Kontakt
SHUNT_POWER_WARN_W = 0.05      # Eigenerwärmung des 0805-Shunts
DRIFT_WARN_REL = 0.01          # Abweichung der beiden Shunt-Fenster
ZERO_PLAUSIBLE_V = 0.005       # größere Sense-Nullwerte gelten als unplausibel (z. B. offene Leitung)
MAX_HISTORY = 20_000         # Punkte im Speicher (kontinuierlicher Export), ≈ 2 h

I2C_BUS = 1
BOOT_CONFIG_FILES = ("/boot/firmware/config.txt", "/boot/config.txt")
ADS1115_MAX_I2C_HZ = 400_000   # Fast Mode; High-Speed-Mode (3,4 MHz) wird vom Pi nicht unterstützt
I2C_STANDARD_HZ = (100_000, 400_000, 1_000_000)


# ==========================================
# 1a. I²C-BUS (Systemabfrage)
# ==========================================

def _read_dt_u32(path: str) -> Optional[int]:
    """Device-Tree-Eigenschaft (32 bit, big endian) lesen."""
    try:
        with open(path, "rb") as f:
            b = f.read(4)
        return int.from_bytes(b, "big") if len(b) == 4 else None
    except OSError:
        return None


def i2c_clock_from_system(bus: int = I2C_BUS) -> dict:
    """
    Aktiver I²C-Takt aus dem Device Tree und zugehörige Einträge in config.txt.
    Kein Eintrag in config.txt bedeutet Standardtakt 100 kHz.
    """
    info = {"bus": bus, "active_hz": None, "active_source": None,
            "config_file": None, "config_lines": [], "config_hz": None}
    cands = [f"/sys/class/i2c-adapter/i2c-{bus}/of_node/clock-frequency",
             f"/sys/bus/i2c/devices/i2c-{bus}/of_node/clock-frequency"]
    try:
        with open("/proc/device-tree/aliases/i2c_arm", "rb") as f:   # Pi-Header GPIO2/GPIO3
            node = f.read().rstrip(b"\x00").decode()
        cands.append("/proc/device-tree" + node + "/clock-frequency")
    except OSError:
        pass
    for path in cands:
        v = _read_dt_u32(path)
        if v:
            info["active_hz"], info["active_source"] = v, path
            break
    for cfg in BOOT_CONFIG_FILES:
        try:
            with open(cfg, "r", errors="replace") as f:
                lines = f.read().splitlines()
        except OSError:
            continue
        info["config_file"] = cfg
        section = "[all]"
        for ln in lines:
            st = ln.strip()
            if st.startswith("["):
                section = st
                continue
            if not st or st.startswith("#") or "i2c" not in st.lower():
                continue
            info["config_lines"].append(st if section == "[all]" else f"{section} {st}")
            m = re.search(r"i2c(?:_arm)?_baudrate=(\d+)", st)
            if m and st.startswith("dtparam"):
                info["config_hz"] = int(m.group(1))
        break
    return info


def nearest_standard_clock(f_hz: Optional[float]) -> Optional[int]:
    if not f_hz or f_hz <= 0:
        return None
    return min(I2C_STANDARD_HZ, key=lambda c: abs(math.log(c / f_hz)))


# ==========================================
# 2. GEOMETRIE-KORREKTUREN (Smits 1958, Valdes 1954)
# ==========================================

LN2 = math.log(2.0)
C_IDEAL = math.pi / LN2        # ≈ 4,532 (unendlich ausgedehnte dünne Schicht)


def _log_sinh(x: float) -> float:
    """ln(sinh x), numerisch stabil auch für große x."""
    return x + math.log1p(-math.exp(-2.0 * x)) - LN2


def thickness_factor(t_mm: float, s_mm: float) -> float:
    """
    Dickenkorrektur C(t/s) für nicht leitende Unterlage:
        C(t/s) = ln2 / ln( sinh(t/s) / sinh(t/2s) )
    → 1 für t ≪ s, → 2·ln2·s/t für t ≫ s (geht in ρ = 2π s V/I über).
    """
    if t_mm <= 0 or s_mm <= 0:
        return 1.0
    x = t_mm / s_mm
    if x < 1e-4:
        return 1.0
    return LN2 / (_log_sinh(x) - _log_sinh(x / 2.0))


def _g_neumann(k: float, x: float, xi: float, a: float) -> float:
    """1D-Greensche Funktion (Neumann-Ränder bei 0 und a), exponentiell stabil geschrieben."""
    xl, xg = (x, xi) if x <= xi else (xi, x)
    return (math.exp(-k * (xg - xl)) * (1.0 + math.exp(-2.0 * k * xl))
            * (1.0 + math.exp(-2.0 * k * (a - xg))) / (2.0 * k * (1.0 - math.exp(-2.0 * k * a))))


@lru_cache(maxsize=256)
def _rect_factor(a_s: float, w_s: float) -> float:
    """
    Faktor C = R_s / (V/I) für eine rechteckige dünne Schicht (Länge a, Breite w, in Einheiten von s),
    Nadelreihe mittig und parallel zu a. Exakte Reihenlösung (Neumann-Ränder);
    stimmt mit der Tabelle von Smits (1958) auf ≤ 0,05 % überein.
    """
    a, w, s = a_s, w_s, 1.0
    xc = a / 2.0
    x1, x2, x3, x4 = xc - 1.5 * s, xc - 0.5 * s, xc + 0.5 * s, xc + 1.5 * s
    y0 = w / 2.0

    def phi(x: float) -> float:
        v = (1.0 / w) * (-abs(x - x1) / 2.0 + abs(x - x4) / 2.0)
        n = 1
        while True:
            k = n * math.pi / w
            c = math.cos(k * y0) ** 2
            v += (2.0 / w) * c * (_g_neumann(k, x, x1, a) - _g_neumann(k, x, x4, a))
            if n > 5 and math.exp(-k * 0.5 * s) < 1e-15:
                break
            n += 1
        return v

    return 1.0 / (phi(x2) - phi(x3))


def lateral_factor(geom: dict) -> tuple[float, str]:
    """Faktor C = R_s/(V/I) und ein Hinweistext (leer, wenn im gültigen Bereich)."""
    shape = geom.get("shape", "infinite")
    s = float(geom.get("s_mm") or 0)
    d = float(geom.get("d_mm") or 0)
    a = float(geom.get("a_mm") or 0)
    if shape == "circle":
        if s <= 0 or d <= 0:
            return C_IDEAL, "Kreis: Durchmesser und Nadelabstand angeben"
        r = (d / s) ** 2
        if r <= 3.0:
            return C_IDEAL, "Kreis: d/s muss größer als 1,73 sein"
        c = math.pi / (LN2 + math.log((r + 3.0) / (r - 3.0)))
        return c, ("" if d / s >= 3.0 else "d/s < 3: außerhalb der Smits-Tabelle")
    if shape == "rectangle":
        if s <= 0 or d <= 0 or a <= 0:
            return C_IDEAL, "Rechteck: Länge, Breite und Nadelabstand angeben"
        if a <= 3.0 * s:
            return C_IDEAL, "Rechteck: Länge muss größer als 3·s sein"
        if d / s > 400 and a / s > 400:
            return C_IDEAL, ""
        return _rect_factor(round(a / s, 4), round(d / s, 4)), ""
    return C_IDEAL, ""


def derived_quantities(r_ohm: float, geom: dict) -> dict:
    c_lat, note = lateral_factor(geom)
    t_um = float(geom.get("thickness_um") or 0)
    s_mm = float(geom.get("s_mm") or 0)
    c_t = thickness_factor(t_um / 1000.0, s_mm) if t_um > 0 else 1.0
    rs = c_lat * r_ohm if math.isfinite(r_ohm) else float("nan")
    if t_um > 0 and math.isfinite(rs) and rs > 0:
        rho = rs * (t_um * 1e-6) * c_t
        sigma = 1.0 / rho
    else:
        rho = sigma = float("nan")
    return {"rs": rs, "rho": rho, "c": sigma, "c_lat": c_lat, "c_t": c_t, "geom_note": note}


# ==========================================
# 3. STATISTIK
# ==========================================

_T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262,
         10: 2.228, 11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110,
         18: 2.101, 19: 2.093, 20: 2.086, 22: 2.074, 24: 2.064, 26: 2.056, 28: 2.048, 30: 2.042,
         40: 2.021, 60: 2.000, 120: 1.980}


def t975(df: int) -> float:
    """Zweiseitiges 95-%-Quantil der t-Verteilung (ohne SciPy)."""
    if df < 1:
        return float("nan")
    if df in _T975:
        return _T975[df]
    keys = sorted(_T975)
    for lo, hi in zip(keys, keys[1:]):
        if lo < df < hi:   # lineare Interpolation in 1/df
            f = (1 / df - 1 / lo) / (1 / hi - 1 / lo)
            return _T975[lo] + f * (_T975[hi] - _T975[lo])
    return 1.960


def _finite(values):
    return [v for v in values if v is not None and isinstance(v, (int, float)) and math.isfinite(v)]


class RollingStats:
    def __init__(self, window_size=ROLLING_WINDOW):
        self.window_size = window_size
        self.buffer = deque(maxlen=window_size)

    def add(self, value):
        if value is not None and math.isfinite(value):
            self.buffer.append(value)

    def clear(self):
        self.buffer.clear()

    def mean(self):
        return sum(self.buffer) / len(self.buffer) if self.buffer else float("nan")

    def std(self):
        n = len(self.buffer)
        if n < 2:
            return float("nan")
        m = self.mean()
        return math.sqrt(sum((x - m) ** 2 for x in self.buffer) / (n - 1))

    def confidence_95(self):
        n = len(self.buffer)
        if n < 2:
            return float("nan")
        return t975(n - 1) * self.std() / math.sqrt(n)


def compute_series_stats(values):
    vals = _finite(values)
    n = len(vals)
    nan = float("nan")
    if n == 0:
        return {"mean": nan, "std": nan, "ci95": nan, "min": nan, "max": nan, "n": 0, "rel_std": nan}
    mean = sum(vals) / n
    if n < 2:
        return {"mean": mean, "std": nan, "ci95": nan, "min": mean, "max": mean, "n": n, "rel_std": nan}
    std = math.sqrt(sum((x - mean) ** 2 for x in vals) / (n - 1))
    return {"mean": mean, "std": std, "ci95": t975(n - 1) * std / math.sqrt(n),
            "min": min(vals), "max": max(vals), "n": n,
            "rel_std": std / abs(mean) if mean else nan}


def _json_safe(obj):
    """NaN/Inf → None, damit JSON/WebSocket gültig bleibt."""
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    return obj


# ==========================================
# 4. ADS1115-TREIBER
# ==========================================

class ADCError(RuntimeError):
    pass


class Acquisition:
    """Ergebnis eines Messfensters auf einem Kanal."""
    __slots__ = ("mean", "std", "n", "clipped", "pga", "t0", "t1")

    def __init__(self, values, clipped, pga, t0, t1):
        n = len(values)
        self.n = n
        self.mean = sum(values) / n if n else float("nan")
        self.std = (math.sqrt(sum((v - self.mean) ** 2 for v in values) / (n - 1)) if n > 1 else float("nan"))
        self.clipped = clipped
        self.pga = pga
        self.t0, self.t1 = t0, t1

    @property
    def sem(self):
        return self.std / math.sqrt(self.n) if self.n > 1 else float("nan")


class ADS1115:
    """
    Einzelwandlung (Single-Shot) mit 860 SPS und Abfrage des OS-Bits.
    Jeder Wert ist damit eine frische, vollständig eingeschwungene Wandlung;
    Mittelwerte werden über ganze Netzperioden gebildet.
    """
    REG_CONV, REG_CFG = 0x00, 0x01
    PGA_FS = {0: 6.144, 1: 4.096, 2: 2.048, 3: 1.024, 4: 0.512, 5: 0.256}
    PGA_LSB = {k: v / 32768.0 for k, v in PGA_FS.items()}
    PGA_LABELS = {0: "±6.144V", 1: "±4.096V", 2: "±2.048V", 3: "±1.024V", 4: "±0.512V", 5: "±0.256V"}
    # Typische Eingangsimpedanzen laut Datenblatt SBAS444 (switched capacitor) – für die Lastkorrektur
    Z_DIFF = {0: 22e6, 1: 15e6, 2: 4.9e6, 3: 2.4e6, 4: 0.71e6, 5: 0.71e6}
    Z_CM = {0: 10e6, 1: 6e6, 2: 6e6, 3: 3e6, 4: 100e6, 5: 100e6}
    MUX = {"probe": 0x0000,    # AIN0 − AIN1  (SENSE+ − SENSE−)
           "force": 0x3000,    # AIN2 − AIN3  (FORCE+ − FORCE−)
           "supply": 0x6000,   # AIN2 − GND   (FORCE+ = 3,3 V)
           "shunt": 0x7000}    # AIN3 − GND   (FORCE− = Spannung über Shunt + MOSFET)
    CFG_OS, CFG_SINGLE, CFG_DR860, CFG_COMP_OFF = 0x8000, 0x0100, 0x00E0, 0x0003
    CONV_TIME_S = 1.0 / 860

    def __init__(self, address=0x48, bus=1, sim=None):
        self.addr = address
        self.sim = sim
        self.simulation = sim is not None
        self.errors = 0
        self.gain_corr = {k: 1.0 for k in self.PGA_FS}   # Abgleich der PGA-Verstärkungen (relativ zu ±4,096 V)
        self.n_conv = 0          # Zähler für die Diagnose
        self.n_poll = 0
        self.bus = None
        if self.simulation:
            return
        if smbus is None:
            raise ADCError("smbus/smbus2 nicht installiert")
        self.bus = smbus.SMBus(bus)
        self.bus.read_i2c_block_data(self.addr, self.REG_CFG, 2)   # Erreichbarkeit prüfen

    @classmethod
    def z_single_ended(cls, pga: int) -> float:
        zd, zc = cls.Z_DIFF[pga], cls.Z_CM[pga]
        return zd * zc / (zd + zc)

    @staticmethod
    def best_pga(voltage: float, margin: float = 0.9) -> int:
        """Höchste Verstärkung, bei der |U| unter margin·Vollausschlag bleibt."""
        for pga in (5, 4, 3, 2, 1, 0):
            if abs(voltage) < ADS1115.PGA_FS[pga] * margin:
                return pga
        return 0

    def _xfer(self, fn, *args):
        last = None
        for _ in range(3):
            try:
                return fn(*args)
            except OSError as e:   # I²C-Fehler: kurz warten und wiederholen
                last = e
                time.sleep(0.002)
        self.errors += 1
        raise ADCError(f"I²C-Fehler: {last}")

    def convert(self, channel: str, pga: int = 1) -> tuple[float, bool]:
        """Eine Wandlung. Rückgabe: Spannung (vorzeichenrichtig, PGA-abgeglichen) und Übersteuerungs-Flag."""
        self.n_conv += 1
        if self.simulation:
            self.n_poll += 1
            v, c = self.sim.voltage(channel, pga)
            return v * self.gain_corr.get(pga, 1.0), c
        cfg = (self.CFG_OS | self.MUX[channel] | (pga << 9) | self.CFG_SINGLE
               | self.CFG_DR860 | self.CFG_COMP_OFF)
        self._xfer(self.bus.write_i2c_block_data, self.addr, self.REG_CFG, [(cfg >> 8) & 0xFF, cfg & 0xFF])
        time.sleep(self.CONV_TIME_S * 0.9)
        deadline = time.perf_counter() + 0.02
        while True:
            d = self._xfer(self.bus.read_i2c_block_data, self.addr, self.REG_CFG, 2)
            self.n_poll += 1
            if d[0] & 0x80:
                break
            if time.perf_counter() > deadline:
                self.errors += 1
                raise ADCError("ADS1115: Wandlung nicht fertig (Timeout)")
        d = self._xfer(self.bus.read_i2c_block_data, self.addr, self.REG_CONV, 2)
        raw = (d[0] << 8) | d[1]
        if raw > 32767:
            raw -= 65536
        return raw * self.PGA_LSB[pga] * self.gain_corr.get(pga, 1.0), (raw >= 32767 or raw <= -32768)

    def acquire(self, channel: str, pga: int, duration_s: float, discard: int = 1, min_n: int = 4) -> Acquisition:
        """Wandlungen über ein festes Zeitfenster (ganze Netzperioden) und Mittelwert."""
        for _ in range(discard):
            self.convert(channel, pga)
        values, clipped = [], False
        t0 = time.perf_counter()
        while True:
            v, c = self.convert(channel, pga)
            values.append(v)
            clipped |= c
            if time.perf_counter() - t0 >= duration_s and len(values) >= min_n:
                break
        return Acquisition(values, clipped, pga, t0, time.perf_counter())

    def config_word(self, channel: str, pga: int) -> int:
        return (self.MUX[channel] | (pga << 9) | self.CFG_SINGLE | self.CFG_DR860 | self.CFG_COMP_OFF)

    def read_config(self) -> Optional[int]:
        """Konfigurationsregister zurücklesen (None in der Simulation)."""
        if self.simulation:
            return None
        d = self._xfer(self.bus.read_i2c_block_data, self.addr, self.REG_CFG, 2)
        return (d[0] << 8) | d[1]

    def measure_conversion_rate(self, channel: str = "supply", pga: int = 1, duration_s: float = 1.0) -> dict:
        """Tatsächlich erreichte Wandlungen pro Sekunde (Einzelwandlung inkl. I²C und Python)."""
        c0, p0 = self.n_conv, self.n_poll
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < duration_s or self.n_conv - c0 < 5:
            self.convert(channel, pga)
        dt = time.perf_counter() - t0
        n = self.n_conv - c0
        return {"n": n, "sps": n / dt, "t_conv_ms": dt / n * 1e3,
                "polls_per_conv": (self.n_poll - p0) / n, "adc_conv_ms": self.CONV_TIME_S * 1e3}

    def measure_bus_timing(self, repeats: int = 60) -> dict:
        """
        Effektiver I²C-Takt aus der Laufzeitdifferenz zweier Lesezugriffe auf das Konversionsregister
        (2 und 32 Byte). Der Software-Overhead ist in beiden gleich und fällt heraus:
            f_eff ≈ 30 Byte · 9 Takte / (t32 − t2)
        Lesen über 2 Byte hinaus ist beim ADS1115 unkritisch (Registerinhalt wird wiederholt).
        """
        if self.simulation:
            return {"simulation": True}
        t2, t32 = [], []
        for _ in range(repeats):
            for n, lst in ((2, t2), (32, t32)):
                t0 = time.perf_counter()
                self._xfer(self.bus.read_i2c_block_data, self.addr, self.REG_CONV, n)
                lst.append(time.perf_counter() - t0)
        m2, m32 = statistics.median(t2), statistics.median(t32)
        dt = m32 - m2
        f_eff = 30 * 9 / dt if dt > 0 else None
        return {"t_read2_ms": m2 * 1e3, "t_read32_ms": m32 * 1e3, "f_eff_hz": f_eff,
                "f_nominal_hz": nearest_standard_clock(f_eff), "repeats": repeats}

    def capture(self, channel: str, pga: int, duration_s: float):
        """Rohdaten mit Zeitstempel (für Rausch-/FFT-Analysen)."""
        out = []
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < duration_s:
            v, _ = self.convert(channel, pga)
            out.append((time.perf_counter() - t0, v))
        return out


# ==========================================
# 4b. ADC-EINGANGSMODELL UND NETZWERK DER MESSKETTE
# ==========================================

VCM_DEFAULT = 0.59   # V – interne Gleichtaktspannung der Eingangsstufe (nicht im Datenblatt; Messung MLC4P 29.10.2026)


class AdcInputModel:
    """
    Eingangsstufe des ADS1115 je PGA p (switched capacitor, zeitlich gemittelt):
      Z_diff,p = sd · Datenblatt  – zwischen den gewandelten Eingängen (single-ended: gegen GND)
      Z_cm,p   = sc · Datenblatt  – von jedem gewandelten Eingang gegen V_cm
    Nur die gerade gewandelten Eingänge sind belastet.
    Strom aus einem single-ended gemessenen Knoten mit Spannung U:  I = U/Z_diff + (U − V_cm)/Z_cm.
    Liegt U unter V_cm, speist der ADC über Z_cm Strom ein (scheinbar sehr große oder negative Last).
    """
    def __init__(self, sd: float = 1.0, sc: float = 1.0, vcm: float = VCM_DEFAULT, source: str = "default"):
        self.sd, self.sc, self.vcm, self.source = float(sd), float(sc), float(vcm), source

    def zd(self, pga: int) -> float:
        return ADS1115.Z_DIFF[pga] * self.sd

    def zc(self, pga: int) -> float:
        return ADS1115.Z_CM[pga] * self.sc

    def i_single(self, pga: int, u: float) -> float:
        """Strom vom Knoten in den Eingang (single-ended gegen GND)."""
        return u / self.zd(pga) + (u - self.vcm) / self.zc(pga)

    def z_apparent(self, pga: int, u: float) -> float:
        """Scheinbare Impedanz U/I bei der Knotenspannung U (kann negativ oder unendlich sein)."""
        i = self.i_single(pga, u)
        return u / i if i else float("inf")

    def as_dict(self) -> dict:
        return {"sd": self.sd, "sc": self.sc, "vcm": self.vcm, "source": self.source}


def _solve3(G, I):
    """Lineares 3×3-Gleichungssystem (Gauß mit Pivotsuche, ohne numpy)."""
    n = 3
    M = [list(G[i]) + [I[i]] for i in range(n)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(M[r][c]))
        M[c], M[piv] = M[piv], M[c]
        if M[c][c] == 0:
            raise ZeroDivisionError("singular network")
        for r in range(c + 1, n):
            f = M[r][c] / M[c][c]
            for k in range(c, n + 1):
                M[r][k] -= f * M[c][k]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (M[r][n] - sum(M[r][k] * x[k] for k in range(r + 1, n))) / M[r][r]
    return x


def chain_voltages(r1: float, r2: float, r3: float, rs: float, u_sup: float, phase: str, pga: int,
                   model: Optional[AdcInputModel]) -> tuple:
    """
    Knotenspannungen (A = SENSE+, B = SENSE−, C = FORCE−) der Kette
    FORCE+ (u_sup) – R1 – A – R2 – B – R3 – C – R_s – GND während einer Wandlung:
      phase "shunt": AIN3 (C) gegen GND belastet,  "probe": AIN0 − AIN1 (A, B),
      "force": AIN2 − AIN3 (FORCE+ und C),          "none": keine Last.
    """
    G = [[0.0] * 3 for _ in range(3)]
    I = [0.0] * 3

    def res(i, j, r, v_ext=0.0):          # j ≥ 0: Knoten; j = None: gegen feste Spannung v_ext
        if not (r and math.isfinite(r)):
            return
        g = 1.0 / r
        G[i][i] += g
        if j is None:
            I[i] += g * v_ext
        else:
            G[i][j] -= g
            G[j][i] -= g
            G[j][j] += g
    A, B, C = 0, 1, 2
    res(A, None, r1, u_sup)
    res(A, B, r2)
    res(B, C, r3)
    res(C, None, rs, 0.0)
    if model is not None:
        if phase == "shunt":
            res(C, None, model.zd(pga), 0.0)
            res(C, None, model.zc(pga), model.vcm)
        elif phase == "probe":
            res(A, B, model.zd(pga))
            res(A, None, model.zc(pga), model.vcm)
            res(B, None, model.zc(pga), model.vcm)
        elif phase == "force":
            res(C, None, model.zd(pga), u_sup)
            res(C, None, model.zc(pga), model.vcm)
    return tuple(_solve3(G, I))


def probe_current(u: float, rs: float, pga: int, u_sup: float, model: Optional[AdcInputModel]) -> float:
    """
    Strom durch die Probe (während der Sense-Wandlung, AIN3 unbelastet) aus U(FORCE−) während der Shunt-Wandlung.
    Ersatzschaltung: FORCE+ (u_sup) – R_ext – FORCE− – R_s ∥ ADC-Eingang.
        I_Probe = (U/R_s + I_ADC) / (1 + R_s · I_ADC / u_sup),   I_ADC = U/Z_diff + (U − V_cm)/Z_cm
    Grenzfälle: R_ext ≫ R_s (Stromquelle) → I = U/R_s + I_ADC;  R_ext → 0 → I = u_sup/R_s.
    """
    if model is None:
        return u / rs
    i_adc = model.i_single(pga, u)
    den = 1.0 + rs * i_adc / u_sup if u_sup > 0 else 1.0
    return (u / rs + i_adc) / den if den > 0 else u / rs


def simulate_reading(r1: float, r2: float, r3: float, rs: float, u_sup: float, pga_s: int, pga_p: int,
                     model: AdcInputModel) -> tuple:
    """Vom Modell erwartete Messwerte (U_shunt, U_sense) für eine bekannte Kette."""
    u_s = chain_voltages(r1, r2, r3, rs, u_sup, "shunt", pga_s, model)[2]
    a, b, _ = chain_voltages(r1, r2, r3, rs, u_sup, "probe", pga_p, model)
    return u_s, a - b


def solve_shunt(raw: dict, model: Optional[AdcInputModel]) -> float:
    """
    Bereichswiderstand R_s aus einer Kalibriermessung an der Kette R1 – R_ref – R3:
    R_s so, dass das Modell dasselbe Verhältnis U_shunt/U_sense liefert wie gemessen
    (ratiometrisch; die ADC-Last auf Shunt und Sense wird damit vollständig berücksichtigt).
    """
    ratio = raw["u_s"] / raw["u_p"]
    r0 = ratio * raw["ref"]
    if model is None:
        return r0
    r1, r3, ref, u_sup = raw["r1"], raw["r3"], raw["ref"], raw["u_sup"]
    ps, pp = int(raw["pga_shunt"]), int(raw["pga_probe"])

    def f(rs):
        us, up = simulate_reading(r1, ref, r3, rs, u_sup, ps, pp, model)
        return us / up - ratio
    x0, x1 = r0, r0 * 1.001
    f0, f1 = f(x0), f(x1)
    for _ in range(40):
        if f1 == f0:
            break
        x2 = x1 - f1 * (x1 - x0) / (f1 - f0)
        x0, f0, x1 = x1, f1, x2
        f1 = f(x1)
        if abs(x1 - x0) < 1e-10 * abs(x1):
            break
    return x1


def fit_adc_load(points: list, sc: float = 1.0, with_offset: bool = False) -> dict:
    """
    Gewichteter linearer Fit der scheinbaren Eingangsleitwerte y_p = 1/Z_schein,p (gemessen bei U_p):
        y_p − 1/(sc·Z_cm,p) = a / Z_diff,p − (V_cm/sc) / (U_p · Z_cm,p) [+ o]
    Parameter: a = 1/sd, V_cm und optional ein gemeinsamer Versatz o.
    points: [{"pga", "u", "y", "sigma"}]
    """
    rows = []
    for pt in points:
        p, u = pt["pga"], pt["u"]
        zd, zc = ADS1115.Z_DIFF[p], ADS1115.Z_CM[p] * sc
        w = 1.0 / max(pt["sigma"], 1e-12) ** 2
        rows.append(([1.0 / zd, -1.0 / (u * zc), 1.0], pt["y"] - 1.0 / zc, w, pt))
    n = 3 if (with_offset and len(rows) >= 4) else 2
    if len(rows) < 2:
        raise RuntimeError("at least two PGA steps are needed for the fit")
    if n == 2:   # zu wenige Punkte: Versatz o = 0
        rows = [([x[0], x[1]], y, w, pt) for x, y, w, pt in rows]
    N = [[sum(w * x[i] * x[j] for x, _, w, _ in rows) for j in range(n)] for i in range(n)]
    b = [sum(w * x[i] * y for x, y, w, _ in rows) for i in range(n)]
    if n == 3:
        theta = _solve3(N, b)
        # Kovarianz = N⁻¹ (Spalten einzeln lösen)
        cov = [_solve3(N, [1.0 if k == j else 0.0 for k in range(3)]) for j in range(3)]
    else:
        det = N[0][0] * N[1][1] - N[0][1] * N[1][0]
        theta = [(b[0] * N[1][1] - b[1] * N[0][1]) / det, (N[0][0] * b[1] - N[1][0] * b[0]) / det]
        cov = [[N[1][1] / det, -N[0][1] / det], [-N[1][0] / det, N[0][0] / det]]
    a, vcm_sc = theta[0], theta[1]
    o = theta[2] if n == 3 else 0.0
    chi2 = 0.0
    res = []
    for x, y, w, pt in rows:
        yhat = sum(xi * ti for xi, ti in zip(x, theta))
        chi2 += w * (y - yhat) ** 2
        res.append({"pga": pt["pga"], "y": pt["y"], "y_fit": yhat + 1.0 / (ADS1115.Z_CM[pt["pga"]] * sc),
                    "resid_sigma": (y - yhat) * math.sqrt(w)})
    dof = max(1, len(rows) - n)
    return {"sd": 1.0 / a if a > 0 else float("nan"), "sd_sigma": math.sqrt(cov[0][0]) / a ** 2 if a > 0 else float("nan"),
            "vcm": vcm_sc * sc, "vcm_sigma": math.sqrt(cov[1][1]) * sc, "sc": sc,
            "offset": o, "offset_sigma": math.sqrt(cov[2][2]) if n == 3 else 0.0,
            "chi2_dof": chi2 / dof, "dof": len(rows) - n, "residuals": res, "n_points": len(rows)}


class SimHardware:
    """
    Physikalisches Modell des Messkreises für Tests ohne Pi:
    3,3 V → R_außen/2 → SENSE+ → Probe → SENSE− → R_außen/2 → FORCE− → Shunt + R_on → GND.
    Während jeder Wandlung belastet der ADC die gewandelten Eingänge (AdcInputModel mit „wahren“
    Parametern MLC4P_SIM_SD, MLC4P_SIM_SC, MLC4P_SIM_VCM). Dazu Stromrauschen im FORCE−-Knoten,
    Offsets, Leckstrom, Quantisierung und Übersteuerung.
    """
    def __init__(self, r_sample: float = 1000.0):
        self.r_sample = r_sample
        self.r_outer = float(os.environ.get("MLC4P_SIM_ROUTER", "200"))   # R1 + R3 bzw. Kontaktwiderstände
        self.r_on = 2.0                # BSS138
        self.v = V_SUPPLY_NOMINAL + 0.006
        self.i_noise = float(os.environ.get("MLC4P_SIM_INOISE", "0.2e-6"))   # A rms, injiziert in FORCE−
        self.i_leak = 0.0              # A, Leckstrom in FORCE−
        self.offset_probe = 50e-6      # V
        self.offset_shunt = -20e-6     # V
        self.pga_gain_err = {0: 1.0, 1: 1.0, 2: 1.0, 3: 1.0, 4: 1.0, 5: 1.0}
        self.model = AdcInputModel(float(os.environ.get("MLC4P_SIM_SD", "1.08")),
                                   float(os.environ.get("MLC4P_SIM_SC", "1.0")),
                                   float(os.environ.get("MLC4P_SIM_VCM", "0.55")), "simulation")
        # wie am MLC4P beobachtet: Z_cm der Stufen ±6,144/±4,096 V kleiner als im Datenblatt
        zc_hi = float(os.environ.get("MLC4P_SIM_ZC_HIGH", "0.7"))
        base_zc = self.model.zc
        self.model.zc = lambda pga: base_zc(pga) * (zc_hi if pga <= 1 else 1.0)
        self.connected = True
        self.active_range: Optional[int] = None

    def voltage(self, channel: str, pga: int):
        time.sleep(ADS1115.CONV_TIME_S)
        rng = self.active_range
        phase = {"shunt": "shunt", "probe": "probe", "force": "force"}.get(channel, "none")
        if channel == "supply":
            v = self.v
        elif rng is None:
            # alle Bereiche aus: FORCE− hängt über die Probe an FORCE+ (offen: kein Strom)
            if channel == "shunt":
                v = (self.v if self.connected else 0.0) + self.offset_shunt
            elif channel == "force":
                v = 0.0
            else:
                v = self.offset_probe + random.gauss(0, 5e-6)
        else:
            rs = rng + self.r_on
            if self.connected:
                r1 = r3 = self.r_outer / 2
                r2 = self.r_sample
            else:                     # offener Prüfkopf: Kette praktisch unterbrochen
                r1 = r3 = 1e15
                r2 = 1.0
            va, vb, vc = chain_voltages(r1, r2, r3, rs, self.v, phase, pga, self.model)
            # Rauschen und Leckstrom als Strom in den FORCE−-Knoten (wirksam über R_s ∥ Rest)
            z_node = rs
            vc += (self.i_leak + random.gauss(0, self.i_noise)) * z_node
            if channel == "shunt":
                v = vc + self.offset_shunt + random.gauss(0, 3e-6)
            elif channel == "probe":
                v = (va - vb) + self.offset_probe + random.gauss(0, 5e-6)
            else:
                v = self.v - vc
        lsb = ADS1115.PGA_LSB[pga]
        v *= self.pga_gain_err.get(pga, 1.0)
        raw = max(-32768, min(32767, round(v / lsb)))
        return raw * lsb, raw in (32767, -32768)


class RangeSwitch:
    """Bereichsumschaltung über GPIO; Grundzustand: alle Bereiche aus (kein Strom)."""
    def __init__(self, sim: Optional[SimHardware] = None):
        self.sim = sim
        self.active: Optional[int] = None
        self.available = self._init_gpio()

    def _init_gpio(self) -> bool:
        if not HAS_GPIO:
            return False
        try:
            GPIO.setmode(GPIO.BCM)
            GPIO.setwarnings(False)
            for pin in GPIO_MAP.values():
                GPIO.setup(pin, GPIO.OUT)
                GPIO.output(pin, GPIO.LOW)
            return True
        except Exception as e:
            print(f"GPIO Setup Error: {e}")
            try:
                GPIO.cleanup()
            except Exception:
                pass
            return False

    def set(self, ohm: Optional[int]):
        """Erst alle aus, dann höchstens einen Bereich ein (nie zwei gleichzeitig)."""
        if self.available:
            for pin in GPIO_MAP.values():
                GPIO.output(pin, GPIO.LOW)
            if ohm is not None:
                GPIO.output(GPIO_MAP[int(ohm)], GPIO.HIGH)
        self.active = int(ohm) if ohm is not None else None
        if self.sim is not None:
            self.sim.active_range = self.active

    def all_off(self):
        self.set(None)


# ==========================================
# 5. KALIBRIERUNG & EINSTELLUNGEN
# ==========================================

def _now_iso():
    return datetime.now().isoformat(timespec="seconds")


def _load_json(path, default):
    try:
        with open(path, "r") as f:
            return json.load(f)
    except Exception:
        return default


def _save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def default_adc_load():
    """Parameter des ADC-Eingangsmodells (AdcInputModel); ohne Messung: Datenblatt-Impedanzen, V_cm = VCM_DEFAULT."""
    return {"model": {"sd": 1.0, "sc": 1.0, "vcm": VCM_DEFAULT}, "status": "default", "fit": None, "rows": None,
            "date": None, "r_ext": None, "range": None, "r_shunt": None}


def default_calibration():
    return {"version": 4,
            "ranges": {str(r): {"r_true": float(r), "ref_ohm": None, "pga_shunt": None,
                                "u_rel": None, "date": None, "n": 0, "source": "nominal", "raw": None}
                       for r in RANGE_ORDER},
            "shunt_zero": {str(r): {"v": 0.0, "i_leak": 0.0, "date": None} for r in RANGE_ORDER},
            "pga_gain": {"factors": {str(k): 1.0 for k in ADS1115.PGA_FS}, "date": None, "voltage": None},
            "adc_load": default_adc_load()}


def load_calibration():
    """
    Lädt calibration.json.
    Format von Version 1 ({"100": 100.41, …}): Werte werden unverändert als Bereichswiderstand übernommen.
    Format von Version 2: R_true wurde mit dem Stromquellen-Lastmodell aus dem Messwert gerechnet; diese
    Korrektur wird rückgängig gemacht (Messwert ohne Korrektur), Hinweis „recalibrate“.
    """
    data = _load_json(CALIB_FILE, None)
    cal = default_calibration()
    if not isinstance(data, dict):
        return cal
    if "ranges" in data:
        file_version = int(data.get("version") or 2)
        for k, v in data.get("ranges", {}).items():
            if k in cal["ranges"] and isinstance(v, dict):
                cal["ranges"][k].update(v)
                e = cal["ranges"][k]
                if file_version < 3 and e.get("source") == "measured" and e.get("pga_shunt") is not None:
                    z = ADS1115.z_single_ended(int(e["pga_shunt"]))
                    e["r_true"] = 1.0 / (1.0 / float(e["r_true"]) + 1.0 / z)
                    e["source"] = "v2"
                elif e.get("source") == "measured" and not isinstance(e.get("raw"), dict):
                    e["source"] = "v3"          # Version 3: ohne Rohdaten, Sense-Last nicht berücksichtigt
        for k, v in data.get("shunt_zero", {}).items():
            if k in cal["shunt_zero"] and isinstance(v, dict):
                cal["shunt_zero"][k].update(v)
        pg = data.get("pga_gain", {})
        if isinstance(pg, dict):
            cal["pga_gain"]["factors"].update({str(k): float(v) for k, v in pg.get("factors", {}).items()})
            cal["pga_gain"]["date"] = pg.get("date")
            cal["pga_gain"]["voltage"] = pg.get("voltage")
        al = data.get("adc_load")
        if isinstance(al, dict) and isinstance(al.get("model"), dict):   # Format von Version 3.0 wird verworfen
            for key in ("status", "fit", "rows", "date", "r_ext", "range", "r_shunt"):
                cal["adc_load"][key] = al.get(key)
            cal["adc_load"]["model"].update({k: float(v) for k, v in al["model"].items() if k in ("sd", "sc", "vcm")})
        return cal
    for k, v in data.items():   # Format von Version 1
        if k in cal["ranges"]:
            r = float(v)
            if abs(r - float(k)) < 1e-9:
                continue            # nie kalibriert → Nennwert bleibt
            cal["ranges"][k].update({"r_true": r, "pga_shunt": 1, "source": "v1"})
    return cal


# ==========================================
# 6. MESS-CONTROLLER
# ==========================================

class MeasurementController:
    """Hardware-Zustand, Messablauf (Hintergrund-Threads) und Broadcast an die Oberfläche."""

    def __init__(self):
        self.sim: Optional[SimHardware] = None
        force_sim = os.environ.get("MLC4P_SIM") == "1" or os.environ.get("FORCE_SIMULATION") == "1"
        self.hw = None
        if not force_sim:
            try:
                self.hw = ADS1115()
            except Exception as e:
                print(f"ADS1115 nicht erreichbar ({e}) → SIMULATION.")
        if self.hw is None:
            self.sim = SimHardware(float(os.environ.get("MLC4P_SIM_R", "1000")))
            self.hw = ADS1115(sim=self.sim)
        self.switch = RangeSwitch(self.sim)
        self.gpio_available = self.switch.available

        self.settings = dict(DEFAULT_SETTINGS)
        self.settings.update({k: v for k, v in _load_json(SETTINGS_FILE, {}).get("settings", {}).items()
                              if k in DEFAULT_SETTINGS})
        if self.settings.get("adc_load_mode") not in ("model", "off"):
            self.settings["adc_load_mode"] = "model"
        self.geometry = dict(DEFAULT_GEOMETRY)
        saved_geom = _load_json(SETTINGS_FILE, {}).get("geometry", {})
        self.geometry.update({k: v for k, v in saved_geom.items() if k in DEFAULT_GEOMETRY})
        if saved_geom and "probe_head" not in saved_geom:   # Einstellungen einer Vorabversion übernehmen
            if abs(float(saved_geom.get("s_mm", 1.0)) - 1.0) < 1e-9:   # alter Platzhalter 1 mm
                self.geometry.update(probe_head="mlc4p", s_mm=PROBE_HEADS["mlc4p"]["s_mm"])
            else:
                self.geometry["probe_head"] = "custom"
        self.apply_probe_head()
        self.validation = dict(DEFAULT_VALIDATION)
        self.validation.update({k: v for k, v in _load_json(SETTINGS_FILE, {}).get("validation", {}).items()
                                if k in DEFAULT_VALIDATION})
        self.validation_results: list = _load_json(VALIDATION_FILE, [])
        if not isinstance(self.validation_results, list):
            self.validation_results = []
        self.abort_flag = False
        self.i2c_system = i2c_clock_from_system()
        self.i2c_last: Optional[dict] = None
        self.cal = load_calibration()
        self.apply_pga_gain()

        self.range_mode = "auto"             # "auto" oder "100"/"1000"/"10000"/"100000"
        self.current_range = 100000          # Startbereich für Auto (kleinster Strom)
        self.rolling_window = ROLLING_WINDOW
        self.stats_res = RollingStats()
        self.stats_cond = RollingStats()
        self.stats_sheet = RollingStats()

        self.probe_zero = 0.0
        self.probe_zero_time = 0.0
        self.last_supply = float("nan")
        self.last_supply_time = 0.0

        self.is_running = False
        self.series_running = False
        self.busy_reason = ""
        self.data_history = deque(maxlen=MAX_HISTORY)
        self.last_series_data = []
        self.last_series_stats = None
        self.last_series_meta = None
        self.start_time = 0.0

        self.hw_lock = threading.RLock()
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._series_thread: Optional[threading.Thread] = None
        self.subscribers: list[asyncio.Queue] = []
        self.loop: Optional[asyncio.AbstractEventLoop] = None

        self.switch.all_off()

    # ---------- Persistenz ----------
    def save_settings(self):
        _save_json(SETTINGS_FILE, {"settings": self.settings, "geometry": self.geometry,
                                   "validation": self.validation})

    def apply_probe_head(self):
        head = self.geometry.get("probe_head", "custom")
        if head in PROBE_HEADS:
            self.geometry["s_mm"] = PROBE_HEADS[head]["s_mm"]
        else:
            self.geometry["probe_head"] = "custom"

    def apply_pga_gain(self):
        f = self.cal.get("pga_gain", {}).get("factors", {})
        self.hw.gain_corr = {k: float(f.get(str(k), 1.0)) for k in ADS1115.PGA_FS}

    def save_calibration(self):
        _save_json(CALIB_FILE, self.cal)

    # ---------- Kalibrierwerte und ADC-Last ----------
    def adc_model_params(self) -> AdcInputModel:
        al = self.cal.get("adc_load") or {}
        m = al.get("model") or {}
        return AdcInputModel(m.get("sd", 1.0), m.get("sc", 1.0), m.get("vcm", VCM_DEFAULT), al.get("status", "default"))

    def adc_model(self) -> Optional[AdcInputModel]:
        """Aktives ADC-Eingangsmodell (None = Lastkorrektur aus)."""
        if self.settings.get("adc_load_mode", "model") == "off":
            return None
        return self.adc_model_params()

    def r_shunt(self, rng: int) -> float:
        """Kalibrierter Bereichswiderstand (Shunt + R_on, ohne ADC-Last)."""
        return float(self.cal["ranges"][str(rng)]["r_true"])

    def supply(self, force: bool = False) -> float:
        """Versorgung FORCE+ (AIN2, niederohmig), zwischengespeichert; Aufruf mit hw_lock."""
        now = time.time()
        if force or not math.isfinite(self.last_supply) or \
                now - self.last_supply_time > float(self.settings.get("supply_interval_s", 10.0)):
            try:
                a = self.hw.acquire("supply", 1, 0.02, discard=1, min_n=8)
                if 2.5 < a.mean < 4.0:
                    self.last_supply, self.last_supply_time = a.mean, now
            except ADCError:
                pass
        return self.last_supply if math.isfinite(self.last_supply) else V_SUPPLY_NOMINAL

    def current(self, rng: int, pga: int, u: float, u_sup: Optional[float] = None) -> float:
        """Probenstrom aus U(FORCE−) (offsetkorrigiert) mit ADC-Lastkorrektur."""
        u_sup = self.last_supply if u_sup is None else u_sup
        if not math.isfinite(u_sup):
            u_sup = V_SUPPLY_NOMINAL
        return probe_current(u, self.r_shunt(rng), pga, u_sup, self.adc_model())

    def r_eff(self, rng: int, pga: int, u: float = float("nan")) -> float:
        """Wirksamer Bereichswiderstand U/I (nur Anzeige); ohne gültige Spannung der Kalibrierwert."""
        rs = self.r_shunt(rng)
        if not math.isfinite(u) or abs(u) < 1e-3:
            return rs
        i = self.current(rng, pga, u)
        return u / i if i else rs

    def open_circuit_voltage(self, rng: int, pga: int) -> float:
        """Vom Modell erwartete Spannung an FORCE− ohne Probe (Einspeisung des ADC über Z_cm)."""
        m = self.adc_model()
        if m is None:
            return 0.0
        rs = self.r_shunt(rng)
        rp = rs * m.zd(pga) / (rs + m.zd(pga))
        return m.vcm * rp / (m.zc(pga) + rp)

    def recompute_ranges(self):
        """Bereichswerte aus den gespeicherten Kalibrier-Rohdaten mit dem aktuellen Modell neu berechnen."""
        model = self.adc_model()
        out = {}
        for k, e in self.cal["ranges"].items():
            raw = e.get("raw")
            if isinstance(raw, dict) and e.get("source") == "measured":
                try:
                    e["r_true"] = solve_shunt(raw, model)
                    e["load_k"] = e["r_true"] / (raw["u_s"] / raw["u_p"] * raw["ref"])
                    out[k] = e["r_true"]
                except (KeyError, ZeroDivisionError, ValueError):
                    pass
        return out

    def shunt_zero(self, rng: int) -> float:
        return float(self.cal["shunt_zero"][str(rng)].get("v") or 0.0)

    # ---------- Broadcast ----------
    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=200)
        self.subscribers.append(q)
        return q

    def unsubscribe(self, q):
        if q in self.subscribers:
            self.subscribers.remove(q)

    def broadcast(self, msg: dict):
        if self.loop is None or self.loop.is_closed():
            return
        msg = _json_safe(msg)
        for q in list(self.subscribers):
            try:
                self.loop.call_soon_threadsafe(q.put_nowait, msg)
            except Exception:
                pass

    # ---------- Bereich ----------
    def _activate(self, rng: Optional[int]):
        if self.switch.active != rng:
            self.switch.set(rng)
            time.sleep(self.settings["settle_s"])

    def choose_range(self, r_ext: float) -> int:
        """Größter Bereich mit R_shunt ≤ R_extern / auto_ratio (mindestens 100 Ω)."""
        ratio = float(self.settings["auto_ratio"])
        best = RANGE_ORDER[0]
        for r in RANGE_ORDER:
            if r <= r_ext / ratio:
                best = r
        return best

    def _range_ok(self, rng: int, r_ext: float) -> bool:
        """Hysterese: der aktuelle Bereich bleibt, solange R_shunt im Band [R_ext/(30·k), 1,5·R_ext/k] liegt."""
        ratio = float(self.settings["auto_ratio"])
        if rng == self.choose_range(r_ext):
            return True
        return r_ext / (30.0 * ratio) <= rng <= 1.5 * r_ext / ratio

    def _scout(self, rng: int):
        """Schnelle Einzelwandlungen für PGA-Wahl und Bereichsschätzung."""
        u_s, _ = self.hw.convert("shunt", 1)
        u_p, _ = self.hw.convert("probe", 1)
        u_f, _ = self.hw.convert("force", 1)
        pga_f = ADS1115.best_pga(u_f)
        if pga_f > 1:
            u_f, _ = self.hw.convert("force", pga_f)
        v = u_s - self.shunt_zero(rng)
        i = self.current(rng, 1, v, self.supply())
        r_ext = u_f / i if i > I_MIN_A else float("inf")
        return u_s, u_p, u_f, i, r_ext

    def autorange(self) -> int:
        """Bereich direkt aus dem gemessenen Kreiswiderstand bestimmen (höchstens zwei Schritte)."""
        with self.hw_lock:
            rng = self.current_range if self.switch.active is None else self.switch.active
            self._activate(rng)
            for _ in range(2):
                _, _, _, i, r_ext = self._scout(rng)
                if not math.isfinite(r_ext):
                    break
                if self._range_ok(rng, r_ext):
                    break
                rng = self.choose_range(r_ext)
                self._activate(rng)
            self.current_range = rng
            return rng

    # ---------- Nullmessungen ----------
    def measure_probe_zero(self) -> tuple[float, bool]:
        """Sense-Nullwert bei abgeschaltetem Strom (ADC-Offset + Thermospannungen)."""
        with self.hw_lock:
            prev = self.switch.active
            self._activate(None)
            time.sleep(self.settings["settle_s"])
            u0, _ = self.hw.convert("probe", 1)
            pga = ADS1115.best_pga(u0)
            acq = self.hw.acquire("probe", pga, self.settings["integration_s"])
            ok = abs(acq.mean) < ZERO_PLAUSIBLE_V
            if ok:
                self.probe_zero = acq.mean
                self.probe_zero_time = time.time()
            self._activate(prev)
            return acq.mean, ok

    # ---------- Messpunkt ----------
    def take_single_measurement(self, allow_autorange: bool = True) -> dict:
        flags = []
        t_meas = time.time()
        try:
            with self.hw_lock:
                mode = self.settings["offset_mode"]
                if mode == "point" or (mode == "periodic" and
                                       time.time() - self.probe_zero_time > self.settings["zero_interval_s"]):
                    _, ok = self.measure_probe_zero()
                    if not ok:
                        flags.append("zero_implausible")
                zero_p = self.probe_zero if mode != "off" else 0.0

                if self.range_mode == "auto" and allow_autorange:
                    rng = self.autorange()
                else:
                    rng = int(self.range_mode) if self.range_mode != "auto" else self.current_range
                    self._activate(rng)
                self.current_range = rng

                u_s0, u_p0, u_f0, _, _ = self._scout(rng)
                pga_s = ADS1115.best_pga(u_s0)
                pga_p = ADS1115.best_pga(u_p0)
                pga_f = ADS1115.best_pga(u_f0)

                w = float(self.settings["integration_s"])
                a1 = self.hw.acquire("shunt", pga_s, w)
                a2 = self.hw.acquire("probe", pga_p, w)
                a3 = self.hw.acquire("shunt", pga_s, w)
                af = self.hw.acquire("force", pga_f, min(w, 0.02), discard=0)
                u_sup = self.supply()
                if mode == "point":
                    self._activate(None)        # Strom zwischen den Punkten aus
        except ADCError as e:
            return self._invalid_point(t_meas, [f"adc_error: {e}"])

        zero_s = self.shunt_zero(rng)
        u_s_raw = 0.5 * (a1.mean + a3.mean)
        u_p_raw = a2.mean
        u_s = u_s_raw - zero_s
        u_p = u_p_raw - zero_p
        i = self.current(rng, pga_s, u_s, u_sup)
        k_load = i * self.r_shunt(rng) / u_s if u_s else float("nan")
        r_eff = u_s / i if i else float("nan")
        sem_s = 0.5 * math.sqrt(a1.sem ** 2 + a3.sem ** 2) if a1.n > 1 and a3.n > 1 else float("nan")
        drift = (a3.mean - a1.mean) / u_s if u_s else float("nan")

        if a1.clipped or a2.clipped or a3.clipped:
            flags.append("overrange")
        lsb_s = ADS1115.PGA_LSB[pga_s]
        if u_s / lsb_s < 100:
            flags.append("low_current_signal")
        # Drift nur melden, wenn sie das Rauschen der beiden Fenster deutlich übersteigt
        noise_lim = 4.0 * math.sqrt(a1.sem ** 2 + a3.sem ** 2) / abs(u_s) if u_s and math.isfinite(sem_s) else 0.0
        if math.isfinite(drift) and abs(drift) > max(DRIFT_WARN_REL, noise_lim):
            flags.append("unstable")
        p_shunt = u_s * u_s / self.r_shunt(rng) if self.r_shunt(rng) > 0 else 0.0
        if p_shunt > SHUNT_POWER_WARN_W:
            flags.append("shunt_power")

        valid = i > I_MIN_A and "overrange" not in flags
        if not valid and "overrange" not in flags:
            flags.append("no_contact")
        res = u_p / i if valid else float("nan")
        u_rel = (math.sqrt((a2.sem / u_p) ** 2 + (sem_s / u_s) ** 2)
                 if valid and u_p and math.isfinite(sem_s) and a2.n > 1 else float("nan"))
        r_ext = af.mean / i if valid else float("nan")
        resistor_mode = self.validation.get("mode") == "resistor"
        nan = float("nan")
        if resistor_mode:   # Widerstandsvalidierung: keine Geometrie, nur R = U/I
            der = {"rs": nan, "rho": nan, "c": nan, "c_lat": nan, "c_t": nan, "geom_note": ""}
        elif valid:
            der = derived_quantities(res, self.geometry)
        else:
            der = {"rs": nan, "rho": nan, "c": nan, "c_lat": lateral_factor(self.geometry)[0], "c_t": 1.0,
                   "geom_note": ""}
        r_cmp = self.validation_reference()
        dev = (res / r_cmp - 1.0) if (resistor_mode and valid and r_cmp) else nan

        return {
            "valid": valid, "flags": flags, "timestamp": datetime.fromtimestamp(t_meas).isoformat(timespec="milliseconds"),
            "r": res, "rs": der["rs"], "c": der["c"], "rho": der["rho"],
            "vs": u_s, "up": u_p, "i": i if valid else float("nan"),
            "vs_raw": u_s_raw, "up_raw": u_p_raw, "zero_s": zero_s, "zero_p": zero_p,
            "pga_probe": pga_p, "pga_shunt": pga_s, "range_ohm": rng, "r_eff": r_eff, "load_k": k_load,
            "n_shunt": a1.n + a3.n, "n_probe": a2.n, "u_rel": u_rel, "drift": drift,
            "sps": a2.n / (a2.t1 - a2.t0) if a2.t1 > a2.t0 else float("nan"),
            "vs_lsb": u_s / lsb_s, "u_force": af.mean, "r_ext": r_ext,
            "r_outer": (r_ext - res) if valid else float("nan"), "p_shunt": p_shunt,
            "c_lat": der["c_lat"], "c_t": der["c_t"], "geom_note": der["geom_note"], "dev": dev,
        }

    def _invalid_point(self, t_meas, flags):
        nan = float("nan")
        with self.hw_lock:
            if self.settings["offset_mode"] == "point":
                self.switch.all_off()
        return {"valid": False, "flags": flags, "timestamp": datetime.fromtimestamp(t_meas).isoformat(timespec="milliseconds"),
                "r": nan, "rs": nan, "c": nan, "rho": nan, "vs": nan, "up": nan, "i": nan,
                "vs_raw": nan, "up_raw": nan, "zero_s": nan, "zero_p": nan, "pga_probe": None, "pga_shunt": None,
                "range_ohm": self.current_range, "r_eff": nan, "load_k": nan, "n_shunt": 0, "n_probe": 0, "u_rel": nan,
                "drift": nan, "sps": nan, "vs_lsb": nan, "u_force": nan, "r_ext": nan, "r_outer": nan, "p_shunt": nan,
                "c_lat": nan, "c_t": nan, "geom_note": "", "dev": nan}

    # ---------- Kontinuierlich ----------
    def start_continuous(self):
        with self._lock:
            if self.is_running or self.series_running:
                return
            self.is_running = True
            self.start_time = time.time()
            self._thread = threading.Thread(target=self._continuous_loop, daemon=True)
            self._thread.start()

    def stop_continuous(self, wait=False):
        with self._lock:
            self.is_running = False
            th = self._thread
        if wait and th is not None and th is not threading.current_thread():
            th.join(timeout=5)
        with self.hw_lock:
            if not self.series_running:
                self.switch.all_off()

    def _continuous_loop(self):
        while self.is_running:
            d = self.take_single_measurement(allow_autorange=True)
            d["t"] = time.time() - self.start_time
            self.stats_res.add(d["r"])
            self.stats_cond.add(d["c"])
            self.stats_sheet.add(d["rs"])
            d.update({"std_r": self.stats_res.std(), "std_c": self.stats_cond.std(),
                      "std_s": self.stats_sheet.std(), "ci_r": self.stats_res.confidence_95(),
                      "ci_c": self.stats_cond.confidence_95(), "ci_s": self.stats_sheet.confidence_95(),
                      "mean_r": self.stats_res.mean(), "n_window": len(self.stats_res.buffer),
                      "window_size": self.stats_res.window_size})
            self.data_history.append(d)
            self.broadcast({"type": "measurement", "data": d})
            time.sleep(self.settings["loop_pause_s"])
        with self.hw_lock:
            if not self.series_running:
                self.switch.all_off()

    # ---------- Serie ----------
    def start_series(self, duration: float) -> bool:
        if self.series_running:
            return False
        if self.is_running:
            self.stop_continuous(wait=True)
        self.series_running = True
        self.abort_flag = False
        self._series_thread = threading.Thread(target=self._series_loop, args=(duration,), daemon=True)
        self._series_thread.start()
        return True

    def _run_series(self, duration: float, rng: Optional[int] = None, step: Optional[tuple] = None):
        """
        Eine Messreihe in EINEM Bereich (rng=None: Auto-Bereich einmal bestimmen bzw. manuell gewählter Bereich).
        Rückgabe: Messpunkte, Statistik, Metadaten, Bereich, Validierungsergebnis (nur im Widerstandsmodus).
        """
        with self.hw_lock:
            if rng is None:
                if self.range_mode == "auto":
                    rng = self.autorange()           # Bereich einmal bestimmen und für die Serie festhalten
                else:
                    rng = int(self.range_mode)
                    self._activate(rng)
            else:
                self._activate(rng)
                time.sleep(0.1)
            self.current_range = rng
            if self.settings["offset_mode"] != "off":
                self.measure_probe_zero()
        saved_mode = self.range_mode
        self.range_mode = str(rng)
        series_data = []
        start_time = time.time()
        try:
            while (time.time() - start_time) < duration and not self.abort_flag:
                d = self.take_single_measurement(allow_autorange=False)
                d["t"] = time.time() - start_time
                series_data.append(d)
                elapsed = time.time() - start_time
                msg = {"type": "series_progress", "elapsed": elapsed, "duration": duration, "range_ohm": rng,
                       "n": len(series_data), "pct": min(100, int(elapsed / duration * 100))}
                if step:
                    msg.update({"step": step[0], "steps": step[1]})
                self.broadcast(msg)
                time.sleep(self.settings["series_pause_s"])
        finally:
            self.range_mode = saved_mode
            with self.hw_lock:
                self.switch.all_off()

        valid = [d for d in series_data if d["valid"]]
        stats = {"r": compute_series_stats([d["r"] for d in valid]),
                 "rs": compute_series_stats([d["rs"] for d in valid]),
                 "c": compute_series_stats([d["c"] for d in valid])}
        u_rel = _finite([d["u_rel"] for d in valid])
        meta = self.metadata()
        meta.update({"series_range_ohm": rng, "n_points": len(series_data), "n_invalid": len(series_data) - len(valid),
                     "u_rel_point_median": (sorted(u_rel)[len(u_rel) // 2] if u_rel else None),
                     "flags": sorted({f for d in series_data for f in d["flags"]}),
                     "aborted": self.abort_flag})
        self.last_series_data = series_data
        self.last_series_stats = stats
        self.last_series_meta = meta
        result = None
        if self.validation.get("mode") == "resistor" and len(valid) >= 2 and not self.abort_flag:
            result = self.record_validation(series_data, stats, rng)
        return series_data, stats, meta, rng, result

    def _series_loop(self, duration: float):
        try:
            self.broadcast({"type": "series_start", "duration": duration})
            series_data, stats, meta, rng, result = self._run_series(duration)
            self.broadcast({"type": "series_done",
                            "samples": [{"t": d["t"], "r": d["r"], "rs": d["rs"], "c": d["c"], "valid": d["valid"]}
                                        for d in series_data],
                            "stats": stats, "meta": meta, "validation": result,
                            "duration": series_data[-1]["t"] if series_data else 0})
        except Exception as e:
            self.broadcast({"type": "error", "message": f"Serie abgebrochen: {e}"})
        finally:
            self.series_running = False

    # ---------- Validierung (Widerstandskette) ----------
    def validation_reference(self) -> Optional[float]:
        v = self.validation
        r = v.get("r_ref") or v.get("r_nominal")
        return float(r) if r else None

    def reference_info(self) -> Optional[dict]:
        v = self.validation
        if not v.get("r_ref"):
            return None
        return reference_uncertainty(float(v["r_ref"]), v.get("instrument", "manual"), v.get("u_manual_pct"))

    def predicted_deviation(self, rng: int, r2: float, rows: list) -> Optional[float]:
        """
        Vom ADC-Eingangsmodell erwartete relative Abweichung der Messung von R2 in der Kette R1 – R2 – R3
        (Sense-Last auf R2 und Rest der Shunt-Last nach der Korrektur), bei korrekt kalibriertem Bereich.
        """
        try:
            ps = statistics.mode([d["pga_shunt"] for d in rows if d.get("pga_shunt") is not None])
            pp = statistics.mode([d["pga_probe"] for d in rows if d.get("pga_probe") is not None])
            u_sup = self.last_supply if math.isfinite(self.last_supply) else V_SUPPLY_NOMINAL
            rs = self.r_shunt(rng)
            r1, r3 = float(self.validation.get("r1", 100.0)), float(self.validation.get("r3", 100.0))
            u_s, u_p = simulate_reading(r1, r2, r3, rs, u_sup, ps, pp, self.adc_model_params())
            i = probe_current(u_s, rs, ps, u_sup, self.adc_model())
            return (u_p / i) / r2 - 1.0
        except (statistics.StatisticsError, ZeroDivisionError, ValueError, KeyError):
            return None

    def record_validation(self, series_data: list, stats: dict, rng: int) -> dict:
        """Auswertung einer Messreihe gegen die Referenz; ersetzt ein vorhandenes Ergebnis gleicher R2/Bereich."""
        v = self.validation
        r_nom = float(v["r_nominal"])
        ref_given = bool(v.get("r_ref"))
        r_ref = float(v["r_ref"]) if ref_given else r_nom
        refu = self.reference_info() or {"source": "nominal value (no reference)", "range": None,
                                         "limit_pct": None, "u_std_pct": 0.0}
        sr = stats["r"]
        valid = [d for d in series_data if d["valid"]]
        dev = (sr["mean"] / r_ref - 1.0) * 100.0
        u_a95 = sr["ci95"] / r_ref * 100.0 if math.isfinite(sr["ci95"]) else float("nan")
        u_tot = math.sqrt((u_a95 if math.isfinite(u_a95) else 0.0) ** 2 + (2.0 * refu["u_std_pct"]) ** 2)
        med = lambda key: statistics.median(_finite([d[key] for d in valid])) if _finite([d[key] for d in valid]) else float("nan")
        r_cal_used = float(self.cal["ranges"][str(rng)]["r_true"])
        dev_model = self.predicted_deviation(rng, r_ref, valid)
        ts = datetime.now()
        res = {
            "key": f"{r_nom:g}|{rng}", "timestamp": ts.isoformat(timespec="seconds"),
            "r_nominal": r_nom, "r_ref": r_ref, "ref_given": ref_given, "range": rng,
            "n": sr["n"], "mean": sr["mean"], "std": sr["std"], "rel_std_pct": sr["rel_std"] * 100.0,
            "ci95": sr["ci95"], "dev_pct": dev, "u_a95_pct": u_a95,
            "dev_model_pct": dev_model * 100.0 if dev_model is not None else None,
            "dev_resid_pct": (dev - dev_model * 100.0) if dev_model is not None else None,
            "ref_source": refu["source"], "ref_range": refu["range"], "ref_limit_pct": refu["limit_pct"],
            "u_ref_std_pct": refu["u_std_pct"], "U_k2_pct": u_tot, "tol_pct": float(v["tol_pct"]),
            "within_tol": abs(dev) <= float(v["tol_pct"]), "consistent": abs(dev) <= u_tot,
            "u_shunt": med("vs"), "u_probe": med("up"), "current": med("i"), "shunt_lsb": med("vs_lsb"),
            "sps": med("sps"), "r_outer_meas": med("r_outer"), "r_outer_set": float(v["r1"]) + float(v["r3"]),
            "r_outer_std": (statistics.stdev(_finite([d["r_outer"] for d in valid]))
                            if len(_finite([d["r_outer"] for d in valid])) > 1 else float("nan")),
            "cal_used": r_cal_used, "cal_suggest": r_cal_used * r_ref / sr["mean"],
            "integration_s": self.settings["integration_s"], "offset_mode": self.settings["offset_mode"],
            "flags": sorted({f for d in series_data for f in d["flags"]}),
            "file": f"series_{ts:%Y%m%d}_3Rsetup_{r_tag(r_nom)}ohm_v{r_tag(rng)}ohm.csv",
        }
        full = dict(res, rows=series_data)
        self.validation_results = [r for r in self.validation_results if r.get("key") != res["key"]] + [full]
        try:
            _save_json(VALIDATION_FILE, _json_safe(self.validation_results))
        except OSError as e:
            print(f"Validierungsergebnisse nicht gespeichert: {e}")
        return _json_safe(res)

    def validation_summaries(self) -> list:
        out = [{k: v for k, v in r.items() if k != "rows"} for r in self.validation_results]
        return _json_safe(sorted(out, key=lambda r: (r.get("r_nominal") or 0, r.get("range") or 0)))

    def clear_validation(self):
        self.validation_results = []
        _save_json(VALIDATION_FILE, [])

    def start_sweep(self, ranges: list, duration: float) -> bool:
        if self.series_running:
            return False
        if self.is_running:
            self.stop_continuous(wait=True)
        self.series_running = True
        self.abort_flag = False
        self._series_thread = threading.Thread(target=self._sweep_loop, args=(ranges, duration), daemon=True)
        self._series_thread.start()
        return True

    def _sweep_loop(self, ranges: list, duration: float):
        """Eine Messreihe je ausgewähltem Bereich mit demselben R2 (Validierungsmatrix)."""
        done = []
        try:
            self.broadcast({"type": "series_start", "duration": duration, "sweep": True, "steps": len(ranges)})
            for k, rng in enumerate(ranges, 1):
                if self.abort_flag:
                    break
                _, _, _, _, result = self._run_series(duration, rng, step=(k, len(ranges)))
                if result:
                    done.append(result)
                self.broadcast({"type": "sweep_step", "step": k, "steps": len(ranges), "range_ohm": rng,
                                "result": result})
        except Exception as e:
            self.broadcast({"type": "error", "message": f"Sweep abgebrochen: {e}"})
        finally:
            self.series_running = False
            self.broadcast({"type": "sweep_done", "results": done, "aborted": self.abort_flag})

    def validation_zip(self) -> bytes:
        """ZIP mit einer CSV je Messreihe (Dateinamen passend zum Auswerteskript), Übersicht, Referenzen, Metadaten."""
        buf = io.BytesIO()
        summaries = self.validation_summaries()
        c = lambda x, d=6: "" if x is None else (f"{x:.{d}g}".replace(".", ",") if isinstance(x, float) else str(x))
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for r in self.validation_results:
                z.writestr(r["file"], rows_to_csv(r.get("rows", [])))
            cols = [("R2_nominal_Ohm", "r_nominal"), ("R_ref_Ohm", "r_ref"), ("Range_Ohm", "range"), ("n", "n"),
                    ("R_mean_Ohm", "mean"), ("s_Ohm", "std"), ("VK_%", "rel_std_pct"), ("KI95_Ohm", "ci95"),
                    ("Deviation_%", "dev_pct"), ("Model_deviation_%", "dev_model_pct"),
                    ("Residual_%", "dev_resid_pct"), ("U_k2_%", "U_k2_pct"), ("u_ref_std_%", "u_ref_std_pct"),
                    ("Tolerance_%", "tol_pct"), ("Within_tolerance", "within_tol"), ("Consistent_with_ref", "consistent"),
                    ("U_shunt_V", "u_shunt"), ("U_probe_V", "u_probe"), ("Current_A", "current"),
                    ("Shunt_signal_LSB", "shunt_lsb"), ("Conv_rate_SPS", "sps"), ("R_outer_meas_Ohm", "r_outer_meas"),
                    ("R_outer_set_Ohm", "r_outer_set"), ("Cal_used_Ohm", "cal_used"), ("Cal_suggest_Ohm", "cal_suggest"),
                    ("Reference_source", "ref_source"), ("Flags", "flags"), ("Timestamp", "timestamp"), ("File", "file")]
            lines = [";".join(h for h, _ in cols)]
            for r in summaries:
                lines.append(";".join("|".join(r[k]) if k == "flags" else c(r.get(k), 8) for _, k in cols))
            z.writestr("validation_summary.csv", "\n".join(lines) + "\n")
            refs = {}
            for r in summaries:
                if r.get("ref_given"):
                    refs[r["r_nominal"]] = r["r_ref"]
            z.writestr("references.csv", "R_nominal_Ohm;R_ref_Ohm\n" +
                       "".join(f"{k:.0f};{c(v, 10)}\n" if float(k).is_integer() else f"{c(k, 10)};{c(v, 10)}\n"
                               for k, v in sorted(refs.items())))
            meta = self.metadata()
            z.writestr("validation_meta.json", json.dumps(_json_safe(meta), indent=2, ensure_ascii=False))
            z.writestr("README.txt",
                       "MLC4P validation export\n"
                       "Evaluation: python auswertung_validierung_v3.py series_*_3Rsetup_*.csv --ref references.csv\n"
                       "validation_summary.csv: one row per R2 and range (semicolon, decimal comma).\n")
        return buf.getvalue()

    # ---------- Kalibrierung ----------
    def calibrate_range(self, rng: int, ref_ohm: float, duration_s: float = 3.0,
                        r1: Optional[float] = None, r3: Optional[float] = None) -> dict:
        """
        Kalibriert einen Bereich mit einem bekannten Widerstand R_ref (= R2) in der Kette R1 – R2 – R3,
        Sense direkt an R2. R_s wird so bestimmt, dass das Netzwerkmodell (solve_shunt) mit den
        ADC-Lasten auf Shunt UND Sense dasselbe Verhältnis U_shunt/U_sense ergibt wie gemessen.
        Die Rohwerte werden gespeichert; bei einem neuen ADC-Modell wird R_s daraus neu berechnet.
        Empfehlung: R1 = R3 = 100 Ω; R2 = 100 Ω für den 100-Ω-Bereich, R2 = 1 kΩ für alle anderen.
        """
        if self.is_running or self.series_running:
            raise RuntimeError("Messung läuft")
        r1 = float(self.validation.get("r1", 100.0) if r1 is None else r1)
        r3 = float(self.validation.get("r3", 100.0) if r3 is None else r3)
        with self.hw_lock:
            zp, ok = self.measure_probe_zero()
            if not ok:
                zp = 0.0
            self._activate(rng)
            time.sleep(0.2)
            u_s0, u_p0, u_f0, _, _ = self._scout(rng)
            pga_s, pga_p, pga_f = ADS1115.best_pga(u_s0), ADS1115.best_pga(u_p0), ADS1115.best_pga(u_f0)
            w = max(0.1, duration_s / 3.0)
            a1 = self.hw.acquire("shunt", pga_s, w)
            a2 = self.hw.acquire("probe", pga_p, w)
            a3 = self.hw.acquire("shunt", pga_s, w)
            af = self.hw.acquire("force", pga_f, min(w, 0.2), discard=0)
            u_sup = self.supply(force=True)
            self.switch.all_off()
        u_s = 0.5 * (a1.mean + a3.mean) - self.shunt_zero(rng)
        u_p = a2.mean - zp
        if u_p < 1e-3 or u_s < 1e-4:
            raise RuntimeError("Signal zu klein – Referenzwiderstand und Anschluss prüfen")
        raw = {"u_s": u_s, "u_p": u_p, "u_f": af.mean, "u_sup": u_sup, "pga_shunt": pga_s, "pga_probe": pga_p,
               "ref": ref_ohm, "r1": r1, "r3": r3}
        r_uncorr = u_s / u_p * ref_ohm
        r_s = solve_shunt(raw, self.adc_model())
        k = r_s / r_uncorr
        sem_s = 0.5 * math.sqrt(a1.sem ** 2 + a3.sem ** 2)
        u_rel = math.sqrt((a2.sem / u_p) ** 2 + (sem_s / u_s) ** 2)
        warn = []
        if u_rel > 2e-4:
            warn.append(f"statistical uncertainty {u_rel * 1e6:.0f} ppm – increase the duration or the signal")
        if abs(k - 1.0) > 2e-3:
            warn.append(f"ADC load correction {100 * (k - 1):.2f} % – a smaller reference makes the result less "
                        f"model-dependent (R2 = 1 kΩ for the 10 kΩ and 100 kΩ ranges)")
        if self.adc_model_params().source != "measured" and rng >= 10000 and abs(k - 1.0) > 5e-4:
            warn.append("ADC model not measured yet – the value is recomputed after step 4")
        return {"resistor": rng, "ref_ohm": ref_ohm, "r_eff": r_uncorr, "r_true": r_s, "load_k": k, "raw": raw,
                "r1": r1, "r3": r3, "u_force": af.mean, "u_supply": u_sup,
                "pga_shunt": pga_s, "pga_probe": pga_p, "u_shunt": u_s, "u_probe": u_p, "u_rel": u_rel,
                "n": a1.n + a2.n + a3.n, "zero_probe": zp, "warning": "; ".join(warn), "date": _now_iso()}

    def calibrate_zero(self, duration_s: float = 1.0) -> dict:
        """
        Nullabgleich der Strommessung bei OFFENEM Prüfkopf (keine Probe), je Bereich:
        gemessen U0 = ADC-Offset + Leckstrom · R + Einspeisung des ADC über Z_cm (Modell).
        Gespeichert wird U0 ohne den Modellanteil (der wird bei jeder Messung über das Modell berücksichtigt).
        Der offene, hochohmige Knoten fängt Brummen ein: Messdauer steigt mit dem Bereich (×1, ×1, ×4, ×10).
        Ist der Rest in den großen Bereichen nicht signifikant (< 3 σ gegenüber dem Offset des
        100-Ω-Bereichs), wird dieser Offset verwendet.
        """
        if self.is_running or self.series_running:
            raise RuntimeError("Messung läuft")
        out = {}
        factor = {100: 1.0, 1000: 1.0, 10000: 4.0, 100000: 10.0}
        with self.hw_lock:
            for rng in RANGE_ORDER:
                self._activate(rng)
                time.sleep(0.2)
                u0, _ = self.hw.convert("shunt", 1)
                acq = self.hw.acquire("shunt", ADS1115.best_pga(u0), duration_s * factor[rng])
                u_model = self.open_circuit_voltage(rng, acq.pga)
                v = acq.mean - u_model
                out[str(rng)] = {"v": v, "v_raw": acq.mean, "v_model": u_model, "std": acq.std, "sem": acq.sem,
                                 "pga": acq.pga, "date": _now_iso(), "note": ""}
            self.switch.all_off()
        v_off = out["100"]["v"]
        for rng in RANGE_ORDER:
            e = out[str(rng)]
            if rng > 100 and math.isfinite(e["sem"]) and abs(e["v"] - v_off) < 3 * e["sem"]:
                e["v"], e["note"] = v_off, "offset of the 100 Ω range (residual not significant)"
            e["i_leak"] = (e["v"] - v_off) / self.r_shunt(rng)
        return out

    def calibrate_pga(self, duration_s: float = 1.0) -> dict:
        """
        Abgleich der sechs PGA-Verstärkungen untereinander mit EINER stabilen Spannung von 0,05–0,23 V
        (passt in alle Messbereiche). Bezug: ±4,096 V. Gesucht wird auf FORCE− (je Bereich) und auf SENSE.
        Reihenfolge 1,0,2,3,4,5,1 – die doppelte Bezugsmessung zeigt die Drift.
        """
        if self.is_running or self.series_running:
            raise RuntimeError("Messung läuft")
        saved = dict(self.hw.gain_corr)
        self.hw.gain_corr = {k: 1.0 for k in ADS1115.PGA_FS}
        try:
            with self.hw_lock:
                cands = []          # (Quellimpedanz, Bereich, Kanal, Spannung)
                for rng in RANGE_ORDER:
                    self._activate(rng)
                    time.sleep(0.1)
                    vs, _ = self.hw.convert("shunt", 1)
                    vp, _ = self.hw.convert("probe", 1)
                    vf, _ = self.hw.convert("force", 1)
                    i = vs / rng if vs > 0 else 0.0
                    r_ext = vf / i if i > I_MIN_A else float("inf")
                    for ch, v in (("shunt", vs), ("probe", vp)):
                        if 0.05 <= abs(v) <= 0.23:
                            if ch == "shunt":
                                r_src = rng * r_ext / (rng + r_ext) if math.isfinite(r_ext) else float(rng)
                            else:
                                r_src = abs(vp) / i if i > I_MIN_A else float("inf")
                            cands.append((r_src, rng, ch, v))
                if not cands:
                    self.switch.all_off()
                    raise RuntimeError("Keine Spannung zwischen 0,05 und 0,23 V gefunden – Probe/Widerstand so wählen, "
                                       "dass U(FORCE−) oder U_Sense in einem Bereich in diesem Fenster liegt "
                                       "(z. B. R1 = R3 = 1 kΩ und R2 = 100 Ω: U(FORCE−) ≈ 0,15 V im 100-Ω-Bereich)")
                # niederohmigste Quelle: dort verfälscht die PGA-abhängige Eingangsimpedanz den Abgleich am wenigsten
                r_src, rng, ch, _ = min(cands)
                found = (rng, ch)
                self._activate(rng)
                time.sleep(0.1)
                rng, ch = found
                order = [1, 0, 2, 3, 4, 5, 1]
                vals = {}
                ref = []
                for pga in order:
                    a = self.hw.acquire(ch, pga, duration_s)
                    if pga == 1:
                        ref.append(a.mean)
                    else:
                        vals[pga] = a
                self.switch.all_off()
        finally:
            self.hw.gain_corr = saved
        # Lastanteil je PGA herausrechnen (nur Shunt-Kanal: Quelle r_src, Strom in den ADC nach Modell)
        m = self.adc_model()
        corr = (lambda p, v: v + r_src * m.i_single(p, v)) if (m is not None and ch == "shunt") else (lambda p, v: v)
        ref_c = [corr(1, v) for v in ref]
        v_ref = 0.5 * (ref_c[0] + ref_c[1])
        drift = (ref[1] - ref[0]) / v_ref
        factors = {"1": 1.0}
        detail = {}
        for pga, a in vals.items():
            vc = corr(pga, a.mean)
            factors[str(pga)] = v_ref / vc
            detail[str(pga)] = {"v": a.mean, "v_corr": vc, "sem_rel": a.sem / abs(a.mean), "factor": v_ref / vc}
        warn = []
        if abs(drift) > 1e-4:
            warn.append("drift > 0.01 % during the match – repeat")
        load_err = r_src / ADS1115.z_single_ended(5)
        if load_err > 1e-3:
            warn.append(f"source impedance ≈ {r_src:.0f} Ω: the ADC input load can shift the ±0.256/±0.512 V factors "
                        f"by up to {100 * load_err:.2f} % – use a lower-ohmic setup (e.g. FORCE− in the 100 Ω range)")
        return {"channel": ch, "range": rng, "voltage": v_ref, "drift_rel": drift, "r_source": r_src,
                "factors": factors, "detail": detail, "date": _now_iso(), "warning": "; ".join(warn)}

    def calibrate_adc_load(self, r_ext: float, duration_s: float = 3.0, rng: int = 100000) -> dict:
        """
        Bestimmt die Parameter des ADC-Eingangsmodells (sd, V_cm) aus der scheinbaren Last von AIN3.

        Aufbau: Kette FORCE+ – R_ext – FORCE− mit bekanntem, hochohmigem R_ext (R1 + R2 + R3, R2 ≈ 1 MΩ),
        Bereich 100 kΩ (zuvor mit der 1-kΩ-Kette kalibriert). Für jede PGA-Stufe p, in die U passt:
            y_p = 1/Z_schein,p = (U_supply − U_p) / (U_p · R_ext) − 1/R_s
        Modell: y_p = 1/(sd·Z_diff,p) + (1 − V_cm/U_p)/Z_cm,p (+ gemeinsamer Versatz) → fit_adc_load.
        R_s wird dabei aus den Kalibrier-Rohdaten des 100-kΩ-Bereichs mit dem jeweils neuen Modell
        nachgerechnet (Iteration), weil die Sense-Last der Kalibrierung vom Modell abhängt.
        """
        if self.is_running or self.series_running:
            raise RuntimeError("Messung läuft")
        if not (r_ext > 0):
            raise RuntimeError("R_ext must be > 0")
        entry = self.cal["ranges"][str(rng)]
        raw_cal = entry.get("raw") if entry.get("source") == "measured" else None
        u_rs = float(entry.get("u_rel") or 0.0)
        with self.hw_lock:
            self._activate(rng)
            time.sleep(0.3)
            v0, _ = self.hw.convert("shunt", 1)
            pgas = [p for p in sorted(ADS1115.PGA_FS) if abs(v0) < ADS1115.PGA_FS[p] * 0.9]
            if len(pgas) < 3 or abs(v0) < 0.02:
                self.switch.all_off()
                raise RuntimeError(f"U(FORCE−) = {v0:.3f} V – a high-ohmic chain is needed "
                                   f"(R_ext ≈ 1 MΩ gives ≈ 0.3 V in the 100 kΩ range)")
            meas = {}
            for p in pgas:
                s1 = self.hw.acquire("supply", 1, duration_s / 2)
                a = self.hw.acquire("shunt", p, duration_s)
                s2 = self.hw.acquire("supply", 1, duration_s / 2)
                meas[p] = (a.mean - self.shunt_zero(rng), a.sem, 0.5 * (s1.mean + s2.mean),
                           math.hypot(s1.sem, s2.sem) / 2, a.n)
            self.last_supply, self.last_supply_time = 0.5 * (s1.mean + s2.mean), time.time()
            self.switch.all_off()

        model = self.adc_model_params()
        r_s = self.r_shunt(rng)
        fit = None
        for _ in range(6):
            if isinstance(raw_cal, dict):
                r_s = solve_shunt(raw_cal, model)
            points = []
            for p, (u, sem, u_sup, sem_sup, n) in meas.items():
                y = (u_sup - u) / (u * r_ext) - 1.0 / r_s
                sig = math.hypot(u_sup * sem / (u * u * r_ext), sem_sup / (u * r_ext))
                points.append({"pga": p, "u": u, "y": y, "sigma": sig, "u_sup": u_sup, "n": n})
            # Fit nur mit ±2,048 … ±0,256 V: diese Stufen bestimmen die Korrektur (U < 1,8 V, hochohmige Kette).
            # ±4,096/±6,144 V werden nur bei U > 1,8 V verwendet, wo die Korrektur klein ist; ihre Z_cm weichen
            # am MLC4P um ≈ 0,5 % (im 100-kΩ-Bereich) vom Datenblatt ab und würden sd und V_cm verfälschen.
            fit_pts = [pt for pt in points if pt["pga"] >= 2]
            if len(fit_pts) < 2:
                fit_pts = points
            fit = fit_adc_load(fit_pts)
            if not (math.isfinite(fit["sd"]) and fit["sd"] > 0):
                break
            new = AdcInputModel(fit["sd"], 1.0, fit["vcm"], "measured")
            if abs(new.sd - model.sd) < 1e-6 and abs(new.vcm - model.vcm) < 1e-6:
                model = new
                break
            model = new
        rows = {}
        fitted = {r["pga"] for r in fit["residuals"]}
        for pt in points:
            p = pt["pga"]
            y_fit = model.i_single(p, pt["u"]) / pt["u"]
            rows[str(p)] = {"pga": p, "u_node": pt["u"], "u_supply": pt["u_sup"], "y": pt["y"], "sigma": pt["sigma"],
                            "y_fit": y_fit, "resid_sigma": (pt["y"] - y_fit) / pt["sigma"], "in_fit": p in fitted,
                            "x_meas": pt["y"] * r_s, "x_fit": y_fit * r_s, "x_sigma": pt["sigma"] * r_s,
                            "z_meas": 1.0 / pt["y"] if pt["y"] > 0 else None, "z_datasheet": ADS1115.z_single_ended(p),
                            "n": pt["n"], "measured": True}
        u_ref = min(pt["u"] for pt in points)
        for p in ADS1115.PGA_FS:                     # nicht messbare Stufen: Modellwert bei gleicher Spannung
            if str(p) not in rows and math.isfinite(fit["sd"]):
                y_fit = model.i_single(p, u_ref) / u_ref
                rows[str(p)] = {"pga": p, "u_node": u_ref, "y": None, "y_fit": y_fit, "x_fit": y_fit * r_s,
                                "z_datasheet": ADS1115.z_single_ended(p), "measured": False}
        warn = []
        if not isinstance(raw_cal, dict):
            warn.append(f"the {rng // 1000} kΩ range has no Version 4 calibration – calibrate it first "
                        f"(R1 = R3 = 100 Ω, R2 = 1 kΩ) and save")
        if not (0.5 < fit["sd"] < 2.0) or not (-0.5 < fit["vcm"] < 2.0):
            warn.append(f"implausible fit (Z_diff scale {fit['sd']:.2f}, V_cm {fit['vcm']:.2f} V) – check R_ext and wiring")
        if fit["dof"] > 0 and fit["chi2_dof"] > 4:
            warn.append(f"model does not describe all PGA steps (χ²/dof = {fit['chi2_dof']:.1f}) – repeat with a longer duration")
        off_pct, off_sig = None, None
        fitted_res = [r for r in rows.values() if r.get("measured") and r.get("in_fit")]
        if len(fitted_res) >= 3 and all(r["resid_sigma"] > 2 for r in fitted_res) or \
                len(fitted_res) >= 3 and all(r["resid_sigma"] < -2 for r in fitted_res):
            warn.append("all fitted PGA steps deviate in the same direction – check R_ext and the 100 kΩ calibration")
        noisy = [ADS1115.PGA_LABELS[r["pga"]] for r in rows.values() if r.get("measured") and r["x_sigma"] > 0.005]
        if noisy:
            warn.append(f"noisy result for {', '.join(noisy)} – increase the duration")
        adc_load = {"model": {"sd": model.sd, "sc": 1.0, "vcm": model.vcm}, "status": "measured",
                    "fit": {k: v for k, v in fit.items() if k != "residuals"}, "rows": rows,
                    "date": _now_iso(), "r_ext": r_ext, "range": rng, "r_shunt": r_s}
        return {"rows": rows, "fit": fit, "adc_load": adc_load, "r_shunt": r_s, "r_ext": r_ext, "range": rng,
                "offset_pct": off_pct, "offset_sigma_pct": off_sig,
                "warning": "; ".join(warn), "date": adc_load["date"]}

    # ---------- Diagnose ----------
    def i2c_check(self, duration_s: float = 1.0) -> dict:
        """I²C-Takt (System und gemessen), Wandlungsrate, Rücklesen der ADC-Konfiguration, Empfehlungen."""
        if self.is_running or self.series_running:
            raise RuntimeError("Messung läuft")
        self.i2c_system = i2c_clock_from_system()
        sysi = self.i2c_system
        with self.hw_lock:
            self.switch.all_off()
            rate = self.hw.measure_conversion_rate("supply", 1, duration_s)
            timing = self.hw.measure_bus_timing()
            cfg = self.hw.read_config()
        expected = self.hw.config_word("supply", 1)
        cfg_ok = None if cfg is None else ((cfg & 0x7FFF) == (expected & 0x7FFF))

        f_meas = timing.get("f_eff_hz")
        f_nom = timing.get("f_nominal_hz")
        f_active = sysi.get("active_hz") or f_nom or sysi.get("config_hz") or 100_000
        advice = []
        projection = None
        if not self.hw.simulation:
            # Projektion für 400 kHz: Bits pro Wandlung ≈ Konfig schreiben (4 Byte) + (Polls + 1) · Lesen (5 Byte)
            bits = 38 + (rate["polls_per_conv"] + 1) * 48
            eff = (f_meas / f_nom) if (f_meas and f_nom) else 1.0
            f_cur = f_meas or f_active
            if f_active < ADS1115_MAX_I2C_HZ:
                t_new = rate["t_conv_ms"] * 1e-3 - bits / f_cur + bits / (ADS1115_MAX_I2C_HZ * eff)
                t_new = max(t_new, self.hw.CONV_TIME_S)
                gain = rate["t_conv_ms"] * 1e-3 / t_new
                projection = {"f_hz": ADS1115_MAX_I2C_HZ, "sps": 1.0 / t_new, "gain": gain,
                              "noise_factor": 1.0 / math.sqrt(gain)}
                advice.append(
                    f"I²C runs at about {f_active / 1e3:.0f} kHz. Add 'dtparam=i2c_arm_baudrate=400000' to "
                    f"{sysi.get('config_file') or '/boot/firmware/config.txt'} (below dtparam=i2c_arm=on) and reboot: "
                    f"≈ {projection['sps']:.0f} instead of {rate['sps']:.0f} conversions/s, "
                    f"noise per point ≈ −{(1 - projection['noise_factor']) * 100:.0f} %.")
            if f_active > ADS1115_MAX_I2C_HZ * 1.05:
                advice.append(f"I²C clock {f_active / 1e3:.0f} kHz is above the ADS1115 limit of 400 kHz – "
                              f"set i2c_arm_baudrate=400000.")
            if sysi.get("config_hz") and sysi.get("active_hz") and abs(sysi["config_hz"] - sysi["active_hz"]) > 1000:
                advice.append(f"config.txt sets {sysi['config_hz'] / 1e3:.0f} kHz but {sysi['active_hz'] / 1e3:.0f} kHz "
                              f"is active – reboot pending or entry in a filtered section ([pi4] …).")
            if f_meas and sysi.get("active_hz") and f_meas < 0.6 * sysi["active_hz"]:
                advice.append("Measured bus throughput is well below the set clock (long gaps between bytes, "
                              "clock stretching or a slow I²C driver).")
            if cfg_ok is False:
                advice.append(f"ADC configuration read back 0x{cfg:04X} instead of 0x{expected:04X} – check ADC/I²C.")
            if rate["polls_per_conv"] > 1.5:
                advice.append("Several status polls per conversion – ADC oscillator slower than nominal (harmless).")
            if not advice:
                advice.append("I²C and ADC run at full speed.")
        else:
            advice.append("Simulation – no I²C bus.")

        res = {"timestamp": _now_iso(), "simulation": self.hw.simulation, "system": sysi, "timing": timing,
               "rate": rate, "conv_per_window": rate["sps"] * float(self.settings["integration_s"]),
               "integration_s": self.settings["integration_s"], "config_read": cfg, "config_expected": expected,
               "config_ok": cfg_ok, "f_active_hz": f_active, "projection_400k": projection, "advice": advice,
               "i2c_errors": self.hw.errors}
        self.i2c_last = res
        return res

    def diagnostics(self, duration_s: float = 0.5) -> dict:
        """Versorgung, Sense-Nullwert und je Bereich Strom-/Spannungswerte mit aktuellem Anschluss."""
        if self.is_running or self.series_running:
            raise RuntimeError("Messung läuft")
        res = {"timestamp": _now_iso(), "ranges": {}}
        with self.hw_lock:
            self.switch.all_off()
            time.sleep(0.05)
            sup = self.hw.acquire("supply", 1, duration_s)
            self.last_supply, self.last_supply_time = sup.mean, time.time()
            res["v_supply"] = sup.mean
            res["v_supply_std"] = sup.std
            zp, ok = self.measure_probe_zero()
            res["probe_zero"] = zp
            res["probe_zero_ok"] = ok
            for rng in RANGE_ORDER:
                self._activate(rng)
                time.sleep(0.1)
                u0, _ = self.hw.convert("shunt", 1)
                a_s = self.hw.acquire("shunt", ADS1115.best_pga(u0), duration_s)
                p0, _ = self.hw.convert("probe", 1)
                a_p = self.hw.acquire("probe", ADS1115.best_pga(p0), duration_s)
                f0, _ = self.hw.convert("force", 1)
                a_f = self.hw.acquire("force", ADS1115.best_pga(f0), min(duration_s, 0.05), discard=0)
                v = a_s.mean - self.shunt_zero(rng)
                i = self.current(rng, a_s.pga, v, sup.mean)
                rs = self.r_shunt(rng)
                res["ranges"][str(rng)] = {
                    "u_shunt": a_s.mean, "u_shunt_std": a_s.std, "pga_shunt": a_s.pga,
                    "u_probe": a_p.mean - zp, "u_probe_std": a_p.std, "pga_probe": a_p.pga,
                    "u_force": a_f.mean, "load_k": i * rs / v if abs(v) > 1e-3 else None,
                    "u_open_model": self.open_circuit_voltage(rng, a_s.pga),
                    "i": i, "i_std": a_s.std / rs,
                    "r": (a_p.mean - zp) / i if i > I_MIN_A else None}
            self.switch.all_off()
        res["adc_i2c_errors"] = self.hw.errors
        try:
            res["i2c"] = self.i2c_check(min(1.0, max(0.3, duration_s)))
        except Exception as e:   # Diagnose soll auch ohne diesen Teil ein Ergebnis liefern
            res["i2c"] = {"error": str(e)}
        return res

    def raw_capture(self, channel: str, rng: Optional[int], pga: Optional[int], duration_s: float):
        if self.is_running or self.series_running:
            raise RuntimeError("Messung läuft")
        with self.hw_lock:
            self._activate(rng)
            time.sleep(0.1)
            if pga is None:
                v0, _ = self.hw.convert(channel, 1)
                pga = ADS1115.best_pga(v0)
            data = self.hw.capture(channel, pga, duration_s)
            self.switch.all_off()
        return pga, data

    # ---------- Einstellungen ----------
    def set_range_mode(self, mode: str):
        self.range_mode = mode
        if mode != "auto":
            self.current_range = int(mode)
            if self.is_running:
                with self.hw_lock:
                    self._activate(int(mode))

    def set_window(self, size: int):
        size = max(2, int(size))
        self.rolling_window = size
        self.stats_res = RollingStats(size)
        self.stats_cond = RollingStats(size)
        self.stats_sheet = RollingStats(size)

    def clear_history(self):
        self.data_history.clear()
        self.stats_res.clear()
        self.stats_cond.clear()
        self.stats_sheet.clear()

    def metadata(self) -> dict:
        c_lat, note = lateral_factor(self.geometry)
        return {"software_version": VERSION, "software_version_label": VERSION_LABEL, "exported": _now_iso(), "simulation": self.hw.simulation,
                "range_mode": self.range_mode, "settings": dict(self.settings), "geometry": dict(self.geometry),
                "geometry_factor": c_lat, "geometry_note": note,
                "thickness_factor": thickness_factor(float(self.geometry.get("thickness_um") or 0) / 1000.0,
                                                     float(self.geometry.get("s_mm") or 0)),
                "calibration": self.cal, "v_supply_last": self.last_supply,
                "probe_head": PROBE_HEADS.get(self.geometry.get("probe_head"), {"label": "custom"})["label"],
                "measurement_mode": self.validation.get("mode"),
                "validation": dict(self.validation) if self.validation.get("mode") == "resistor" else None,
                "i2c_system": self.i2c_system,
                "i2c_check": ({k: self.i2c_last.get(k) for k in ("timestamp", "f_active_hz", "timing", "rate")}
                              if self.i2c_last else None)}

    def state_dict(self):
        c_lat, note = lateral_factor(self.geometry)
        return _json_safe({
            "version": VERSION, "version_label": VERSION_LABEL,
            "is_running": self.is_running, "series_running": self.series_running,
            "range_mode": self.range_mode, "active_ohm": self.current_range,
            "current_on": self.switch.active is not None,
            "thickness_um": self.geometry.get("thickness_um"), "geometry": self.geometry,
            "geometry_factor": c_lat, "geometry_note": note,
            "window_size": self.rolling_window, "settings": self.settings,
            "calibration": {r: v["r_true"] for r, v in self.cal["ranges"].items()},
            "calibration_full": self.cal,
            "simulation": self.hw.simulation, "has_gpio": HAS_GPIO, "gpio_available": self.gpio_available,
            "pga_labels": ADS1115.PGA_LABELS,
            "probe_heads": PROBE_HEADS,
            "validation": self.validation, "reference_info": self.reference_info(),
            "reference_instruments": {k: v["label"] for k, v in REFERENCE_INSTRUMENTS.items()},
            "i2c_active_hz": self.i2c_system.get("active_hz") or self.i2c_system.get("config_hz"),
            "adc_load_mode": self.settings.get("adc_load_mode", "model"),
            "adc_model": self.adc_model_params().as_dict(),
            "z_adc_datasheet": {str(p): ADS1115.z_single_ended(p) for p in ADS1115.PGA_FS},
            "v_supply": self.last_supply,
        })


# ==========================================
# 7. CSV-EXPORT
# ==========================================

CSV_COLUMNS = [
    # die ersten sieben Spalten entsprechen dem bisherigen Serienexport
    ("Time_s", "t", "{:.4f}"), ("Resistance_Ohm", "r", "{:.6f}"), ("SheetResistance_Ohm_sq", "rs", "{:.6f}"),
    ("Conductivity_S_m", "c", "{:.6e}"), ("U_shunt_V", "vs", "{:.8f}"), ("U_probe_V", "up", "{:.8f}"),
    ("Current_A", "i", "{:.8e}"),
    ("Valid", "valid", None), ("Flags", "flags", None), ("Range_Ohm", "range_ohm", None),
    ("R_shunt_eff_Ohm", "r_eff", "{:.6f}"), ("PGA_shunt_FS_V", "pga_shunt", None), ("PGA_probe_FS_V", "pga_probe", None),
    ("n_shunt", "n_shunt", None), ("n_probe", "n_probe", None), ("u_rel_R", "u_rel", "{:.3e}"),
    ("U_shunt_raw_V", "vs_raw", "{:.8f}"), ("U_probe_raw_V", "up_raw", "{:.8f}"),
    ("Zero_shunt_V", "zero_s", "{:.8f}"), ("Zero_probe_V", "zero_p", "{:.8f}"),
    ("Drift_shunt_rel", "drift", "{:.3e}"), ("U_force_V", "u_force", "{:.6f}"),
    ("R_ext_Ohm", "r_ext", "{:.4f}"), ("R_outer_Ohm", "r_outer", "{:.4f}"), ("P_shunt_W", "p_shunt", "{:.3e}"),
    ("Resistivity_Ohm_m", "rho", "{:.6e}"), ("Geometry_factor", "c_lat", "{:.5f}"),
    ("Thickness_factor", "c_t", "{:.5f}"), ("Timestamp", "timestamp", None),
    ("Conv_rate_SPS", "sps", "{:.1f}"), ("Deviation_ref_rel", "dev", "{:.4e}"),
    ("ADC_load_factor_k", "load_k", "{:.7f}"),
]


def _csv_value(d: dict, key: str, fmt):
    v = d.get(key)
    if key in ("pga_shunt", "pga_probe"):
        return "" if v is None else ADS1115.PGA_FS[v]
    if key == "flags":
        return "|".join(v or [])
    if key == "valid":
        return int(bool(v))
    if v is None:
        return ""
    if isinstance(v, float):
        if not math.isfinite(v):
            return "nan"
        return fmt.format(v) if fmt else v
    return v


def rows_to_csv(rows) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([c[0] for c in CSV_COLUMNS])
    for d in rows:
        w.writerow([_csv_value(d, key, fmt) for _, key, fmt in CSV_COLUMNS])
    return buf.getvalue()


def _download(text: str, prefix: str, ext: str = "csv", media="text/csv"):
    fname = f"{prefix}_{time.strftime('%Y%m%d_%H%M%S')}.{ext}"
    return StreamingResponse(iter([text]), media_type=media,
                             headers={"Content-Disposition": f'attachment; filename="{fname}"'})


# ==========================================
# 8. FASTAPI-APP
# ==========================================

ctrl = MeasurementController()


@asynccontextmanager
async def lifespan(app: FastAPI):
    ctrl.loop = asyncio.get_running_loop()
    yield
    ctrl.stop_continuous()
    ctrl.switch.all_off()
    if HAS_GPIO:
        try:
            GPIO.cleanup()
        except Exception:
            pass

app = FastAPI(lifespan=lifespan, title="MLC4P 4-Point Probe Web UI", version=VERSION)

STATIC_DIR = os.path.join(BASE_DIR, "static")
os.makedirs(STATIC_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
if not os.path.exists(os.path.join(STATIC_DIR, "chart.umd.min.js")):
    print("=" * 60)
    print("⚠  Chart.js nicht in static/ gefunden. Einmalig herunterladen:")
    print("   wget -O static/chart.umd.min.js https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js")
    print("=" * 60)


class RangeSet(BaseModel):
    mode: str

class ThicknessSet(BaseModel):
    thickness_um: float

class WindowSet(BaseModel):
    window_size: int

class SeriesStart(BaseModel):
    duration: float = SERIES_DURATION

class CalibrationPoint(BaseModel):
    resistor: int
    ref_ohm: float = 1000.0
    duration: float = 3.0
    r1: Optional[float] = None      # Kette R1 – R_ref – R3; None = Werte aus der Validierungskonfiguration
    r3: Optional[float] = None

class PgaRequest(BaseModel):
    duration: float = 1.0

class ZeroRequest(BaseModel):
    duration: float = 1.0

class AdcLoadRequest(BaseModel):
    r_ext: float                # FORCE+ → FORCE− (z. B. R1 + R2 + R3), Ω
    duration: float = 3.0       # je PGA-Stufe

class CalibrationSave(BaseModel):
    values: dict = {}           # {"100": {"r_true":…, "ref_ohm":…, …}} oder {"100": 100.2}
    zero: dict = {}             # {"100": {"v":…, "i_leak":…, "date":…}}
    pga_gain: dict = {}         # {"factors": {"0": …, …}, "date": …, "voltage": …}
    adc_load: dict = {}         # Ergebnis von /api/calibrate/adc_load ("adc_load") oder {"reset": true}

class ValidationSet(BaseModel):
    mode: Optional[str] = None
    r_nominal: Optional[float] = None
    r_ref: Optional[float] = None          # ≤ 0 löscht den Referenzwert
    instrument: Optional[str] = None
    u_manual_pct: Optional[float] = None
    r1: Optional[float] = None
    r3: Optional[float] = None
    tol_pct: Optional[float] = None

class SweepStart(BaseModel):
    ranges: list = [100, 1000, 10000, 100000]
    duration: float = 10.0

class GeometrySet(BaseModel):
    probe_head: str = "custom"
    shape: str = "infinite"
    s_mm: float = 2.5
    d_mm: float = 0.0
    a_mm: float = 0.0
    thickness_um: float = 0.0

class SettingsSet(BaseModel):
    integration_s: Optional[float] = None
    offset_mode: Optional[str] = None
    zero_interval_s: Optional[float] = None
    auto_ratio: Optional[float] = None
    settle_s: Optional[float] = None
    adc_load_mode: Optional[str] = None
    loop_pause_s: Optional[float] = None
    series_pause_s: Optional[float] = None

class Profile(BaseModel):
    name: str
    geometry: dict = {}
    range_mode: str = "auto"


def _require_idle():
    if ctrl.is_running or ctrl.series_running:
        raise HTTPException(409, "measurement running — stop it first")


@app.get("/", response_class=HTMLResponse)
async def index():
    return HTMLResponse(INDEX_HTML.replace("__VERSION_LABEL__", VERSION_LABEL))

@app.get("/api/state")
async def get_state():
    return ctrl.state_dict()

@app.post("/api/start")
async def start():
    ctrl.start_continuous()
    return {"ok": True, "is_running": ctrl.is_running}

@app.post("/api/stop")
async def stop():
    await asyncio.to_thread(ctrl.stop_continuous, True)
    return {"ok": True, "is_running": ctrl.is_running}

@app.post("/api/clear")
async def clear():
    ctrl.clear_history()
    return {"ok": True}

@app.post("/api/range")
async def set_range(r: RangeSet):
    if r.mode not in {"auto", "100", "1000", "10000", "100000"}:
        raise HTTPException(400, "invalid range mode")
    if ctrl.series_running:
        raise HTTPException(409, "series running")
    ctrl.set_range_mode(r.mode)
    return {"ok": True, "range_mode": r.mode, "active_ohm": ctrl.current_range}

@app.post("/api/thickness")
async def set_thickness(t: ThicknessSet):
    ctrl.geometry["thickness_um"] = max(0.0, float(t.thickness_um))
    ctrl.save_settings()
    return {"ok": True, "thickness_um": ctrl.geometry["thickness_um"]}

@app.post("/api/geometry")
async def set_geometry(g: GeometrySet):
    if g.shape not in {"infinite", "circle", "rectangle"}:
        raise HTTPException(400, "invalid shape")
    if g.probe_head not in PROBE_HEADS and g.probe_head != "custom":
        raise HTTPException(400, "invalid probe head")
    ctrl.geometry.update({"probe_head": g.probe_head, "shape": g.shape, "s_mm": max(0.0, g.s_mm),
                          "d_mm": max(0.0, g.d_mm), "a_mm": max(0.0, g.a_mm),
                          "thickness_um": max(0.0, g.thickness_um)})
    ctrl.apply_probe_head()
    ctrl.save_settings()
    c, note = await asyncio.to_thread(lateral_factor, ctrl.geometry)
    t_f = thickness_factor(ctrl.geometry["thickness_um"] / 1000.0, ctrl.geometry["s_mm"])
    return {"ok": True, "geometry": ctrl.geometry, "geometry_factor": c, "thickness_factor": t_f, "note": note}

@app.post("/api/settings")
async def set_settings(s: SettingsSet):
    upd = {k: v for k, v in s.__dict__.items() if v is not None}
    if "offset_mode" in upd and upd["offset_mode"] not in {"point", "periodic", "off"}:
        raise HTTPException(400, "invalid offset_mode")
    if "adc_load_mode" in upd and upd["adc_load_mode"] not in {"model", "off"}:
        raise HTTPException(400, "adc_load_mode: model or off")
    if "integration_s" in upd:
        upd["integration_s"] = min(1.0, max(0.005, float(upd["integration_s"])))
    if "auto_ratio" in upd:
        upd["auto_ratio"] = min(1000.0, max(1.0, float(upd["auto_ratio"])))
    ctrl.settings.update(upd)
    ctrl.save_settings()
    return {"ok": True, "settings": ctrl.settings}

@app.post("/api/window")
async def set_window(w: WindowSet):
    ctrl.set_window(w.window_size)
    return {"ok": True, "window_size": ctrl.rolling_window}

@app.post("/api/series")
async def start_series(s: SeriesStart):
    if s.duration <= 0:
        raise HTTPException(400, "duration must be > 0")
    if not await asyncio.to_thread(ctrl.start_series, s.duration):
        raise HTTPException(409, "series already running")
    return {"ok": True}

@app.post("/api/abort")
async def abort():
    ctrl.abort_flag = True
    return {"ok": True}

@app.post("/api/validation/config")
async def set_validation(v: ValidationSet):
    upd = {k: val for k, val in v.__dict__.items() if val is not None}
    if "mode" in upd and upd["mode"] not in {"sheet", "resistor"}:
        raise HTTPException(400, "mode: sheet or resistor")
    if "instrument" in upd and upd["instrument"] not in REFERENCE_INSTRUMENTS:
        raise HTTPException(400, "invalid instrument")
    if "r_nominal" in upd and upd["r_nominal"] <= 0:
        raise HTTPException(400, "nominal value must be > 0")
    if "r_ref" in upd and upd["r_ref"] <= 0:
        upd["r_ref"] = None
    for k in ("r1", "r3", "u_manual_pct"):
        if k in upd:
            upd[k] = max(0.0, float(upd[k]))
    if "tol_pct" in upd:
        upd["tol_pct"] = max(0.001, float(upd["tol_pct"]))
    if "mode" in upd and ctrl.series_running and upd["mode"] != ctrl.validation.get("mode"):
        raise HTTPException(409, "series running")
    fields_set = getattr(v, "model_fields_set", None) or getattr(v, "__fields_set__", set())
    if "r_ref" in fields_set and v.r_ref is None:
        upd["r_ref"] = None
    ctrl.validation.update(upd)
    ctrl.save_settings()
    return _json_safe({"ok": True, "validation": ctrl.validation, "reference_info": ctrl.reference_info()})

@app.post("/api/validation/sweep")
async def start_sweep(sw: SweepStart):
    if ctrl.validation.get("mode") != "resistor":
        raise HTTPException(409, "switch to resistor validation mode first")
    try:
        ranges = sorted({int(r) for r in sw.ranges})
    except (TypeError, ValueError):
        raise HTTPException(400, "invalid ranges")
    if not ranges or any(r not in GPIO_MAP for r in ranges):
        raise HTTPException(400, "ranges must be a subset of 100, 1000, 10000, 100000")
    if sw.duration <= 0:
        raise HTTPException(400, "duration must be > 0")
    if not await asyncio.to_thread(ctrl.start_sweep, ranges, sw.duration):
        raise HTTPException(409, "series already running")
    return {"ok": True, "ranges": ranges}

@app.get("/api/validation/results")
async def validation_results():
    return {"results": ctrl.validation_summaries()}

@app.delete("/api/validation/results")
async def clear_validation():
    if ctrl.series_running:
        raise HTTPException(409, "series running")
    ctrl.clear_validation()
    return {"ok": True}

@app.get("/api/validation/zip")
async def validation_zip():
    if not ctrl.validation_results:
        raise HTTPException(404, "no validation results")
    data = await asyncio.to_thread(ctrl.validation_zip)
    fname = f"mlc4p_validation_{time.strftime('%Y%m%d_%H%M%S')}.zip"
    return StreamingResponse(iter([data]), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="{fname}"'})

@app.post("/api/calibrate")
async def calibrate_point(p: CalibrationPoint):
    if p.resistor not in GPIO_MAP:
        raise HTTPException(400, "invalid resistor channel")
    if p.ref_ohm <= 0:
        raise HTTPException(400, "reference must be > 0")
    _require_idle()
    try:
        res = await asyncio.to_thread(ctrl.calibrate_range, p.resistor, p.ref_ohm, min(30.0, max(0.5, p.duration)),
                                      p.r1, p.r3)
    except (RuntimeError, ADCError) as e:
        raise HTTPException(422, str(e))
    return _json_safe({"ok": True, "calibrated_value": res["r_true"], **res})

@app.post("/api/calibrate/zero")
async def calibrate_zero(z: ZeroRequest):
    _require_idle()
    try:
        res = await asyncio.to_thread(ctrl.calibrate_zero, z.duration)
    except (RuntimeError, ADCError) as e:
        raise HTTPException(422, str(e))
    return _json_safe({"ok": True, "zero": res})

@app.post("/api/calibrate/pga")
async def calibrate_pga(p: PgaRequest):
    _require_idle()
    try:
        res = await asyncio.to_thread(ctrl.calibrate_pga, min(5.0, max(0.2, p.duration)))
    except (RuntimeError, ADCError) as e:
        raise HTTPException(422, str(e))
    return _json_safe({"ok": True, **res})

@app.post("/api/calibrate/adc_load")
async def calibrate_adc_load(r: AdcLoadRequest):
    if r.r_ext <= 0:
        raise HTTPException(400, "r_ext must be > 0")
    _require_idle()
    try:
        res = await asyncio.to_thread(ctrl.calibrate_adc_load, r.r_ext, min(20.0, max(0.2, r.duration)))
    except (RuntimeError, ADCError) as e:
        raise HTTPException(422, str(e))
    return _json_safe({"ok": True, **res})

@app.post("/api/calibration/save")
async def save_calibration(c: CalibrationSave):
    """Übernimmt Kalibrierergebnisse (alles oder nichts) und rechnet die Bereiche mit dem ADC-Modell neu."""
    old = copy.deepcopy(ctrl.cal)
    try:
        cal = copy.deepcopy(ctrl.cal)
        if c.pga_gain and isinstance(c.pga_gain.get("factors"), dict):
            f = {str(int(k)): float(v) for k, v in c.pga_gain["factors"].items() if str(int(k)) in cal["pga_gain"]["factors"]}
            if any(not (0.95 < v < 1.05) for v in f.values()):
                raise ValueError("PGA factor outside 0.95…1.05 – calibration not plausible")
            cal["pga_gain"]["factors"].update(f)
            cal["pga_gain"]["date"] = c.pga_gain.get("date", _now_iso())
            cal["pga_gain"]["voltage"] = c.pga_gain.get("voltage")
        if c.adc_load:
            if c.adc_load.get("reset"):
                cal["adc_load"] = default_adc_load()
            else:
                m = c.adc_load.get("model") or {}
                sd, sc, vcm = float(m.get("sd", "nan")), float(m.get("sc", 1.0)), float(m.get("vcm", "nan"))
                if not (0.3 < sd < 3.0 and 0.3 < sc < 3.0 and -0.5 < vcm < 2.5):
                    raise ValueError(f"ADC model not plausible (sd={sd}, sc={sc}, vcm={vcm})")
                al = default_adc_load()
                al["model"] = {"sd": sd, "sc": sc, "vcm": vcm}
                al["status"] = "measured"
                for key in ("fit", "rows", "date", "r_ext", "range", "r_shunt"):
                    al[key] = c.adc_load.get(key)
                cal["adc_load"] = al
        for k, v in (c.values or {}).items():
            if str(int(k)) not in cal["ranges"]:
                continue
            entry = cal["ranges"][str(int(k))]
            if isinstance(v, dict):
                entry.update({kk: vv for kk, vv in v.items()
                              if kk in {"r_true", "ref_ohm", "pga_shunt", "pga_probe", "u_rel", "date", "n",
                                        "load_k", "u_force", "u_supply", "raw", "r1", "r3"}})
                entry["r_true"] = float(entry["r_true"])
                entry["source"] = "measured" if isinstance(entry.get("raw"), dict) else "manual"
            elif abs(float(v) - float(entry["r_true"])) > max(1e-4, 1e-9 * abs(float(entry["r_true"]))):   # Eingabefeld zeigt 4 Nachkommastellen
                entry.update({"r_true": float(v), "source": "manual", "date": _now_iso(), "raw": None})
        for k, v in (c.zero or {}).items():
            if str(int(k)) in cal["shunt_zero"] and isinstance(v, dict):
                cal["shunt_zero"][str(int(k))].update(
                    {kk: float(vv) if kk in ("v", "i_leak", "v_raw", "v_model") else vv for kk, vv in v.items()
                     if kk in {"v", "i_leak", "v_raw", "v_model", "pga", "date", "note", "sem"}})
        cal["version"] = 4
        ctrl.cal = cal
        ctrl.apply_pga_gain()
        recomputed = ctrl.recompute_ranges()
        ctrl.save_calibration()
        return _json_safe({"ok": True, "calibration": {r: e["r_true"] for r, e in ctrl.cal["ranges"].items()},
                           "recomputed": recomputed, "calibration_full": ctrl.cal})
    except Exception as e:
        ctrl.cal = old
        ctrl.apply_pga_gain()
        raise HTTPException(400, str(e))

@app.get("/api/i2c")
async def i2c_check(duration: float = 1.0):
    """I²C-Takt und Wandlungsrate (nur bei gestoppter Messung)."""
    _require_idle()
    try:
        return _json_safe(await asyncio.to_thread(ctrl.i2c_check, min(5.0, max(0.2, duration))))
    except (RuntimeError, ADCError) as e:
        raise HTTPException(422, str(e))

@app.get("/api/diagnostics")
async def diagnostics(duration: float = 0.5):
    _require_idle()
    try:
        return _json_safe(await asyncio.to_thread(ctrl.diagnostics, duration))
    except (RuntimeError, ADCError) as e:
        raise HTTPException(422, str(e))

@app.get("/api/raw")
async def raw_capture(channel: str = "shunt", range_ohm: int = 0, pga: int = -1, duration: float = 5.0):
    """Rohwerte (≈ 400–800 Werte/s) als CSV, z. B. für eine FFT des Rauschens."""
    if channel not in ADS1115.MUX:
        raise HTTPException(400, "channel: probe, shunt, force, supply")
    if range_ohm and range_ohm not in GPIO_MAP:
        raise HTTPException(400, "invalid range")
    _require_idle()
    duration = min(60.0, max(0.1, duration))
    try:
        pga_used, data = await asyncio.to_thread(ctrl.raw_capture, channel, range_ohm or None,
                                                 None if pga < 0 else pga, duration)
    except (RuntimeError, ADCError) as e:
        raise HTTPException(422, str(e))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["t_s", f"U_{channel}_V", "PGA_FS_V", "Range_Ohm"])
    for t, v in data:
        w.writerow([f"{t:.6f}", f"{v:.9f}", ADS1115.PGA_FS[pga_used], range_ohm or ""])
    return _download(buf.getvalue(), f"raw_{channel}")

@app.get("/api/profiles")
async def list_profiles():
    return _load_json(PROFILES_FILE, {})

@app.post("/api/profiles")
async def save_profile(p: Profile):
    if not p.name.strip():
        raise HTTPException(400, "name required")
    profiles = _load_json(PROFILES_FILE, {})
    geom = {k: p.geometry.get(k, v) for k, v in DEFAULT_GEOMETRY.items()}
    profiles[p.name.strip()] = {"geometry": geom, "range_mode": p.range_mode, "saved": _now_iso()}
    _save_json(PROFILES_FILE, profiles)
    return {"ok": True, "profiles": profiles}

@app.delete("/api/profiles/{name}")
async def delete_profile(name: str):
    profiles = _load_json(PROFILES_FILE, {})
    profiles.pop(name, None)
    _save_json(PROFILES_FILE, profiles)
    return {"ok": True, "profiles": profiles}

@app.get("/api/csv/continuous")
async def download_csv_continuous():
    return _download(rows_to_csv(list(ctrl.data_history)), "measurement")

@app.get("/api/csv/series")
async def download_csv_series():
    if not ctrl.last_series_data:
        raise HTTPException(404, "no series data")
    return _download(rows_to_csv(ctrl.last_series_data), "series")

@app.get("/api/meta/series")
async def download_series_meta():
    if not ctrl.last_series_meta:
        raise HTTPException(404, "no series data")
    meta = dict(ctrl.last_series_meta)
    meta["stats"] = ctrl.last_series_stats
    return _download(json.dumps(_json_safe(meta), indent=2, ensure_ascii=False), "series_meta",
                     ext="json", media="application/json")

@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    q = ctrl.subscribe()
    await ws.send_json({"type": "state", "data": ctrl.state_dict()})
    try:
        while True:
            msg = await q.get()
            await ws.send_json(msg)
    except WebSocketDisconnect:
        pass
    finally:
        ctrl.unsubscribe(q)


# ==========================================
# 9. FRONTEND
# ==========================================

INDEX_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>MLC4P 4-Point Probe – __VERSION_LABEL__</title>
<script src="/static/chart.umd.min.js"></script>
<style>
  :root {
    --bg: #f6f7f9; --card: #ffffff; --border: #e3e6ea; --ink: #1a1f29; --ink-soft: #5a6573;
    --accent: #4a86e8; --accent-soft: #e8f0fd; --green: #2e9e5b; --green-soft: #d9ead3;
    --red: #d93a3a; --blue: #2b78d4; --warn: #b26a00; --warn-soft: #fff4e0;
    --shadow: 0 1px 2px rgba(0,0,0,.04), 0 4px 12px rgba(0,0,0,.05);
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg); color: var(--ink); -webkit-font-smoothing: antialiased; }
  .app { max-width: 1400px; margin: 0 auto; padding: 16px; }
  header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; gap: 12px; flex-wrap: wrap; }
  header h1 { font-size: 20px; margin: 0; font-weight: 600; }
  .ver-badge { display: inline-block; font-size: 12px; font-weight: 600; color: var(--accent); background: var(--accent-soft);
    border-radius: 999px; padding: 3px 10px; margin-left: 8px; vertical-align: middle; }
  .status-pill { display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 999px;
    font-size: 12px; font-weight: 500; background: var(--accent-soft); color: var(--accent); }
  .status-pill .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--accent); }
  .status-pill.live { background: #d9ead3; color: var(--green); }
  .status-pill.live .dot { background: var(--green); animation: pulse 1.2s infinite; }
  .status-pill.sim { background: #fef3d0; color: var(--warn); }
  .status-pill.sim .dot { background: var(--warn); }
  @keyframes pulse { 0%,100% { opacity: 1; } 50% { opacity: .3; } }
  .grid { display: grid; gap: 16px; grid-template-columns: 300px 1fr; }
  @media (max-width: 900px) { .grid { grid-template-columns: 1fr; } }
  .card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px; box-shadow: var(--shadow); }
  .card h2 { font-size: 13px; text-transform: uppercase; letter-spacing: .04em; color: var(--ink-soft); margin: 0 0 12px 0; font-weight: 600; }
  .sidebar > .card { margin-bottom: 16px; }
  button { font: inherit; cursor: pointer; border: 1px solid var(--border); border-radius: 8px; padding: 10px 14px;
    background: #f8f9fb; color: var(--ink); transition: background .12s, border-color .12s; width: 100%; font-weight: 500; }
  button:hover { background: #eef0f4; }
  button:disabled { opacity: .5; cursor: not-allowed; }
  button.primary { background: var(--accent); color: white; border-color: var(--accent); }
  button.primary:hover { background: #3b76d3; }
  button.success { background: var(--green); color: white; border-color: var(--green); }
  button.success:hover { background: #267a47; }
  button.danger { background: var(--red); color: white; border-color: var(--red); }
  button.small { padding: 6px 10px; font-size: 13px; width: auto; }
  .btn-row { display: flex; gap: 8px; }
  .btn-row > button { flex: 1; }
  .range-row { display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px; }
  .range-btn { padding: 8px 6px; font-size: 13px; text-align: center; border: 1px solid var(--border); border-radius: 6px;
    background: white; cursor: pointer; user-select: none; }
  .range-btn.active { background: var(--accent); color: white; border-color: var(--accent); }
  .hint { font-size: 12px; color: var(--ink-soft); margin-top: 8px; line-height: 1.4; }
  input[type=number], input[type=text], select { font: inherit; padding: 7px 9px; border: 1px solid var(--border);
    border-radius: 6px; background: #fff8e1; width: 100%; }
  select { background: white; }
  .field { display: flex; flex-direction: column; gap: 4px; margin-bottom: 10px; }
  .field label { font-size: 12px; color: var(--ink-soft); font-weight: 500; }
  .field-row { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .metrics { display: grid; gap: 12px; grid-template-columns: repeat(3, 1fr); }
  @media (max-width: 600px) { .metrics { grid-template-columns: 1fr; } }
  .metric { background: var(--green-soft); border: 1px solid #c8d9b9; border-radius: 10px; padding: 14px; text-align: center; }
  .metric .label { font-size: 11px; text-transform: uppercase; letter-spacing: .04em; color: var(--ink-soft); font-weight: 600; }
  .metric .value { font-size: 26px; font-weight: 600; margin: 6px 0; font-variant-numeric: tabular-nums; }
  .metric .sigma { font-size: 11px; color: var(--ink-soft); font-variant-numeric: tabular-nums; }
  .quality { display: grid; gap: 8px; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); margin-top: 12px; }
  .q { background: var(--card); border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; }
  .q .k { font-size: 11px; color: var(--ink-soft); }
  .q .v { font-size: 15px; font-weight: 600; font-variant-numeric: tabular-nums; }
  .warnings { margin-top: 12px; display: none; background: var(--warn-soft); border: 1px solid #f1d29b; color: var(--warn);
    border-radius: 8px; padding: 8px 12px; font-size: 13px; }
  .warnings.show { display: block; }
  .plot-card { padding: 12px; }
  .plot-wrap { position: relative; height: 340px; }
  @media (max-width: 600px) { .plot-wrap { height: 260px; } }
  .debug { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px; color: var(--ink-soft);
    background: #f0f2f5; border-radius: 6px; padding: 8px 10px; margin-top: 10px; overflow-x: auto; white-space: nowrap; }
  .series-status { margin-top: 10px; font-size: 12px; color: var(--ink-soft); text-align: center; min-height: 16px; }
  .progress-bar { height: 6px; background: #e3e6ea; border-radius: 3px; overflow: hidden; margin-top: 6px; }
  .progress-bar-fill { height: 100%; background: var(--green); width: 0%; transition: width .15s; }
  .modal-bg { position: fixed; inset: 0; background: rgba(0,0,0,.4); display: none; align-items: center;
    justify-content: center; z-index: 100; padding: 16px; }
  .modal-bg.open { display: flex; }
  .modal { background: white; border-radius: 12px; padding: 20px; max-width: 820px; width: 100%; max-height: 90vh;
    overflow-y: auto; box-shadow: 0 12px 40px rgba(0,0,0,.2); }
  .modal h3 { margin: 0 0 6px 0; }
  .modal h4 { margin: 18px 0 8px 0; font-size: 14px; }
  .modal .close-x { float: right; background: none; border: none; width: auto; font-size: 20px; color: var(--ink-soft); padding: 0 4px; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th, td { padding: 6px 8px; border: 1px solid var(--border); text-align: right; font-variant-numeric: tabular-nums; }
  th { background: #f0f2f5; font-weight: 600; font-size: 11px; letter-spacing: .02em; }
  th:first-child, td:first-child { text-align: left; white-space: nowrap; }
  td input { width: 110px; }
  .msg { font-size: 12px; margin-top: 8px; min-height: 16px; }
  .msg.err { color: var(--red); }
  .msg.ok { color: var(--green); }
  .chk { display: flex; align-items: center; gap: 5px; font-size: 13px; border: 1px solid var(--border); border-radius: 6px;
    padding: 6px 6px; background: white; cursor: pointer; user-select: none; }
  .chk input { margin: 0; }
  .pass { color: var(--green); font-weight: 600; }
  .fail { color: var(--red); font-weight: 600; }
  #v-table td, #v-table th { white-space: nowrap; }
</style>
</head>
<body>
<div class="app">
  <header>
    <h1>MLC4P 4-Point Probe <span class="ver-badge" id="ver" title="Software version">__VERSION_LABEL__</span></h1>
    <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
      <span id="status" class="status-pill"><span class="dot"></span>Connecting…</span>
      <button class="small" onclick="openDiag()">Diagnostics</button>
      <button class="small" onclick="openCal()">⚙ Calibration</button>
    </div>
  </header>

  <div class="grid">
    <div class="sidebar">
      <div class="card">
        <h2>Mode</h2>
        <select id="v-mode" onchange="setMode()">
          <option value="sheet">Sheet sample (probe head)</option>
          <option value="resistor">Resistor validation (4-wire)</option>
        </select>
        <div class="hint" id="mode-hint"></div>
      </div>

      <div class="card">
        <h2>Continuous</h2>
        <div class="btn-row" style="margin-bottom:10px;">
          <button id="btn-start" class="primary" onclick="toggleRun()">▶ Start</button>
        </div>
        <div class="btn-row">
          <button onclick="clearGraph()">Clear</button>
          <button onclick="downloadCSV('continuous')">⬇ CSV</button>
        </div>
      </div>

      <div class="card">
        <h2>Series</h2>
        <div class="field">
          <label>Duration [s]</label>
          <input id="series-dur" type="number" value="5" min="0.5" step="0.5">
        </div>
        <button id="btn-series" class="success" onclick="startSeries()">▶ Start Series</button>
        <button id="btn-abort" class="danger" style="display:none; margin-top:8px;" onclick="abortRun()">■ Abort</button>
        <div class="series-status" id="series-status"></div>
        <div class="progress-bar"><div class="progress-bar-fill" id="series-progress"></div></div>
      </div>

      <div class="card">
        <h2>Range</h2>
        <div class="range-row" id="range-row">
          <div class="range-btn" data-range="100">100</div>
          <div class="range-btn" data-range="1000">1k</div>
          <div class="range-btn" data-range="10000">10k</div>
          <div class="range-btn" data-range="100000">100k</div>
          <div class="range-btn active" data-range="auto">Auto</div>
        </div>
        <div class="hint">Active: <b id="active-range">–</b> · Current: <span id="current-on">off</span><br>
          Auto selects the range from the measured circuit resistance; a series keeps one range.</div>
      </div>

      <div class="card" id="card-sample">
        <h2>Sample</h2>
        <div class="field">
          <label>Profile</label>
          <div class="btn-row">
            <select id="profile-select" onchange="loadProfile()"><option value="">—</option></select>
            <button class="small" onclick="saveProfile()">Save</button>
            <button class="small" onclick="deleteProfile()">✕</button>
          </div>
        </div>
        <div class="field">
          <label>Probe head</label>
          <select id="g-probe" onchange="probeChanged(true)"></select>
        </div>
        <div class="field">
          <label>Shape</label>
          <select id="g-shape" onchange="geomShapeChanged(); setGeometry()">
            <option value="infinite">Large sheet (no edge correction)</option>
            <option value="circle">Circular (probe centred)</option>
            <option value="rectangle">Rectangular (probe centred, along length)</option>
          </select>
        </div>
        <div class="field-row">
          <div class="field"><label>Probe spacing s [mm]</label>
            <input id="g-s" type="number" step="0.01" min="0" onchange="setGeometry()"></div>
          <div class="field"><label>Layer thickness t [µm]</label>
            <input id="g-t" type="number" step="0.1" min="0" onchange="setGeometry()"></div>
        </div>
        <div class="field-row">
          <div class="field" id="g-d-wrap"><label id="g-d-label">Diameter d [mm]</label>
            <input id="g-d" type="number" step="0.1" min="0" onchange="setGeometry()"></div>
          <div class="field" id="g-a-wrap"><label>Length a [mm]</label>
            <input id="g-a" type="number" step="0.1" min="0" onchange="setGeometry()"></div>
        </div>
        <div class="hint" id="geom-info">–</div>
      </div>

      <div class="card" id="card-valid" style="display:none">
        <h2>Validation – resistor chain</h2>
        <div class="hint" style="margin:-4px 0 10px 0">FORCE+ → R1 → R2 → R3 → FORCE−, SENSE at both ends of R2.</div>
        <div class="field-row">
          <div class="field"><label>R2 nominal [Ω]</label>
            <input id="v-nom" type="number" step="any" min="0" list="v-nom-list" onchange="setValidation()"></div>
          <div class="field"><label>R2 reference [Ω]</label>
            <input id="v-ref" type="number" step="any" min="0" placeholder="DMM, 4-wire" onchange="setValidation()"></div>
        </div>
        <datalist id="v-nom-list"><option value="1"><option value="10"><option value="100"><option value="1000">
          <option value="10000"><option value="100000"><option value="1000000"></datalist>
        <div class="field"><label>Reference instrument</label><select id="v-inst" onchange="setValidation()"></select></div>
        <div class="field" id="v-uman-wrap"><label>Standard uncertainty of the reference [%] (k=1)</label>
          <input id="v-uman" type="number" step="any" min="0" onchange="setValidation()"></div>
        <div class="field-row">
          <div class="field"><label>R1 [Ω]</label><input id="v-r1" type="number" step="any" min="0" onchange="setValidation()"></div>
          <div class="field"><label>R3 [Ω]</label><input id="v-r3" type="number" step="any" min="0" onchange="setValidation()"></div>
        </div>
        <div class="field"><label>Tolerance for pass/fail [%]</label>
          <input id="v-tol" type="number" step="any" min="0" onchange="setValidation()"></div>
        <div class="hint" id="v-refinfo"></div>
        <h2 style="margin-top:16px">Range sweep</h2>
        <div class="range-row" style="grid-template-columns: repeat(2, 1fr);" id="v-ranges"></div>
        <div class="hint" id="v-est"></div>
        <div class="field-row" style="margin-top:8px">
          <div class="field"><label>Duration per range [s]</label>
            <input id="v-sdur" type="number" value="10" min="1" step="1"></div>
          <div class="field"><label>&nbsp;</label>
            <button id="btn-sweep" class="success small" style="width:100%" onclick="startSweep()">▶ Run sweep</button></div>
        </div>
        <div class="hint">“Start Series” measures in the selected range only; every series in this mode is added to the results.</div>
      </div>

      <div class="card">
        <h2>Acquisition</h2>
        <div class="field">
          <label>Rolling window (σ)</label>
          <input id="window" type="number" value="10" min="2" step="1" onchange="setWindow()">
        </div>
        <div class="field">
          <label>Integration time per channel</label>
          <select id="s-int" onchange="setSettings()">
            <option value="0.02">20 ms (1 mains cycle, fast)</option>
            <option value="0.1">100 ms (5×50 Hz / 6×60 Hz)</option>
            <option value="0.2">200 ms (low noise)</option>
            <option value="0.5">500 ms (very low noise)</option>
          </select>
        </div>
        <div class="field">
          <label>Offset correction (sense channel, current off)</label>
          <select id="s-off" onchange="setSettings()">
            <option value="point">Every point (most accurate)</option>
            <option value="periodic">Every 10 s (faster)</option>
            <option value="off">Off</option>
          </select>
        </div>
        <div class="field">
          <label>ADC input load on FORCE− (current channel)</label>
          <select id="s-load" onchange="setSettings()">
            <option value="model">Circuit model (recommended)</option>
            <option value="off">Off (no correction)</option>
          </select>
          <div class="hint" id="s-load-hint"></div>
        </div>
      </div>
    </div>

    <div class="main">
      <div class="card plot-card"><div class="plot-wrap"><canvas id="chart"></canvas></div></div>
      <div style="height:16px;"></div>
      <div class="metrics">
        <div class="metric"><div class="label">Resistance (V/I)</div>
          <div class="value" id="m-r" style="color:var(--red)">—</div><div class="sigma" id="m-r-sigma">σ: —</div></div>
        <div class="metric"><div class="label" id="m-rs-label">Sheet resistance</div>
          <div class="value" id="m-rs" style="color:#7b3aa1">—</div><div class="sigma" id="m-rs-sigma">σ: —</div></div>
        <div class="metric"><div class="label" id="m-c-label">Conductivity</div>
          <div class="value" id="m-c" style="color:var(--blue)">—</div><div class="sigma" id="m-c-sigma">σ: —</div></div>
      </div>
      <div class="quality">
        <div class="q"><div class="k">Point uncertainty (1σ)</div><div class="v" id="q-u">—</div></div>
        <div class="q"><div class="k">Current</div><div class="v" id="q-i">—</div></div>
        <div class="q"><div class="k">Current signal</div><div class="v" id="q-lsb">—</div></div>
        <div class="q"><div class="k" id="q-out-label">Outer resistance (contacts)</div><div class="v" id="q-out">—</div></div>
      </div>
      <div class="warnings" id="warnings"></div>
      <div class="debug" id="debug">Waiting for measurements…</div>
      <div class="card" id="card-results" style="display:none; margin-top:16px;">
        <h2>Validation results</h2>
        <div style="overflow-x:auto;"><table id="v-table"></table></div>
        <div class="hint" id="v-summary"></div>
        <div class="btn-row" style="margin-top:10px; justify-content:flex-end;">
          <button class="small" onclick="clearValidation()">Clear results</button>
          <button class="small primary" onclick="downloadValidationZip()">⬇ ZIP for evaluation</button>
        </div>
        <div class="hint">One row per R2 and range; measuring the same combination again replaces the row.
          The ZIP contains one CSV per row (file names for auswertung_validierung_v3.py), references.csv and a summary.</div>
      </div>
    </div>
  </div>
</div>

<!-- Calibration -->
<div class="modal-bg" id="modal-cal">
  <div class="modal">
    <button class="close-x" onclick="closeCal()">×</button>
    <h3>Calibration</h3>
    <div class="hint">Order: 1 PGA match → Save → 2 zero → 3 range resistors → Save → 4 ADC input load → Save (the
      ranges are then recomputed with the new model). References in the R1 – R2 – R3 chain with the sense leads on R2;
      enter values measured with a precision DMM (four-wire).</div>
    <h4>1 · ADC gain match (all six PGA ranges)</h4>
    <div class="hint">Needs one stable voltage of 0.05–0.23 V on FORCE− or SENSE in any range
      (e.g. R1 = R3 = 1 kΩ and R2 = 100 Ω: U(FORCE−) ≈ 0.15 V in the 100 Ω range). The software uses the
      lowest-impedance source it finds, so that the ADC input load does not enter the factors.</div>
    <div style="margin:8px 0;"><button class="small" onclick="measurePga()">Measure PGA factors</button></div>
    <table id="pga-table"></table>
    <div class="msg" id="pga-msg"></div>
    <h4>2 · Zero of the current channel (probe head open, no sample)</h4>
    <div class="hint">Measures the offset and any leakage current into FORCE− for every range (longer in the high ranges,
      ≈ 20 s in total). The current the ADC itself feeds into the open node is taken from the model. Remove the sample first.</div>
    <div style="margin:8px 0;"><button class="small" onclick="measureZero()">Measure zero (open)</button></div>
    <table id="zero-table"></table>
    <div class="msg" id="zero-msg"></div>
    <h4>3 · Range resistors</h4>
    <div class="hint">Reference = R2: 100 Ω for the 100 Ω range, 1 kΩ for the 1 kΩ, 10 kΩ and 100 kΩ ranges.
      The software solves the whole chain including the ADC load on shunt and sense (“Load corr.”); with these
      references the correction stays below ≈ 0.15 % and hardly depends on the model.</div>
    <div class="field-row">
      <div class="field"><label>R1 [Ω]</label><input id="cal-r1" type="number" step="any" min="0"></div>
      <div class="field"><label>R3 [Ω]</label><input id="cal-r3" type="number" step="any" min="0"></div>
    </div>
    <table id="cal-table"></table>
    <div class="msg" id="cal-msg"></div>
    <h4>4 · ADC input load (model of the ADS1115 input)</h4>
    <div class="hint">Needs the saved 100 kΩ range calibration (step 3) and a high-ohmic chain: R1 = R3 = 100 Ω,
      R2 ≈ 1 MΩ; enter R1 + R2 + R3. Measures the apparent load of AIN3 for every PGA that fits U(FORCE−) ≈ 0.3 V and
      fits the input model I = U/Z<sub>diff</sub> + (U − V<sub>cm</sub>)/Z<sub>cm</sub>
      (Z<sub>diff</sub> scaled, V<sub>cm</sub> free, Z<sub>cm</sub> from the datasheet) to the steps ±2.048 … ±0.256 V.
      ±4.096 and ±6.144 V are shown for comparison only (used above 1.8 V, where the correction is small).
      Duration 10 s per PGA (≈ 2.5 min).</div>
    <div class="field-row">
      <div class="field"><label>R1 + R2 + R3 [Ω]</label><input id="al-rext" type="number" step="any" min="0"></div>
      <div class="field"><label>Duration per PGA [s]</label><input id="al-dur" type="number" value="10" min="0.5" max="20" step="0.5"></div>
    </div>
    <div class="btn-row" style="margin:8px 0; justify-content:flex-start;">
      <button class="small" onclick="measureAdcLoad()">Measure ADC load</button>
      <button class="small" onclick="resetAdcLoad()">Use default model</button>
    </div>
    <div class="hint" id="al-fit"></div>
    <table id="al-table"></table>
    <div class="msg" id="al-msg"></div>
    <div class="btn-row" style="margin-top: 16px;">
      <button onclick="closeCal()">Cancel</button>
      <button class="primary" onclick="saveCal()">💾 Save</button>
    </div>
  </div>
</div>

<!-- Diagnostics -->
<div class="modal-bg" id="modal-diag">
  <div class="modal">
    <button class="close-x" onclick="closeDiag()">×</button>
    <h3>Diagnostics</h3>
    <div class="hint">Measures supply voltage, sense offset and, for each range, current and voltage with the present connection.
      With the probe head open this shows leakage currents; with a reference resistor it compares the ranges.</div>
    <div style="margin:10px 0;"><button class="small primary" onclick="runDiag()">Run diagnostics</button></div>
    <div id="diag-head" class="hint"></div>
    <table id="diag-table"></table>
    <h4>I²C bus and ADC conversion rate</h4>
    <div class="hint">Reads the I²C clock from the system, measures the effective bus clock and the conversions per second
      (included in “Run diagnostics”; the button below runs only this part).</div>
    <div style="margin:8px 0;"><button class="small" onclick="runI2c()">Check I²C / ADC speed</button></div>
    <table id="i2c-table"></table>
    <div class="hint" id="i2c-advice"></div>
    <h4>Raw data capture (for noise / FFT analysis)</h4>
    <div class="field-row">
      <div class="field"><label>Channel</label>
        <select id="raw-ch"><option value="shunt">Shunt (AIN3)</option><option value="probe">Sense (AIN0–AIN1)</option>
          <option value="force">Force (AIN2–AIN3)</option><option value="supply">Supply (AIN2)</option></select></div>
      <div class="field"><label>Range</label>
        <select id="raw-range"><option value="0">all off</option><option value="100">100 Ω</option><option value="1000">1 kΩ</option>
          <option value="10000">10 kΩ</option><option value="100000">100 kΩ</option></select></div>
    </div>
    <div class="field-row">
      <div class="field"><label>Duration [s]</label><input id="raw-dur" type="number" value="5" min="0.1" max="60" step="0.5"></div>
      <div class="field"><label>&nbsp;</label><button class="small" onclick="rawCapture()">⬇ Capture CSV</button></div>
    </div>
    <div class="msg" id="diag-msg"></div>
  </div>
</div>

<!-- Series result -->
<div class="modal-bg" id="modal-series">
  <div class="modal" style="max-width: 900px;">
    <button class="close-x" onclick="closeSeries()">×</button>
    <h3>Series Result</h3>
    <div id="series-summary" style="font-size:13px; color:var(--ink-soft); margin-bottom: 12px;"></div>
    <table id="series-stats-table"></table>
    <div style="height:280px; margin-top: 16px;"><canvas id="series-chart"></canvas></div>
    <div class="btn-row" style="margin-top: 16px;">
      <button onclick="closeSeries()">Close</button>
      <button onclick="downloadMeta()">⬇ Metadata (JSON)</button>
      <button class="primary" onclick="downloadCSV('series')">⬇ Export CSV</button>
    </div>
  </div>
</div>

<script>
let state = {};
let ws = null, chart = null, seriesChart = null;
let pendingCal = {}, pendingZero = {}, pendingPga = {};
let profiles = {};
const data = { t: [], r: [], c: [], stdR: [] };
const MAX_POINTS = 600;
const RANGES = [100, 1000, 10000, 100000];
const FLAG_TEXT = {
  no_contact: 'No current – check probe contact',
  overrange: 'ADC overrange',
  low_current_signal: 'Current signal small (< 100 LSB) – consider a larger range',
  unstable: 'Current changed during the point (> 1 %) – contact or drift',
  shunt_power: 'High shunt power – self-heating possible',
  zero_implausible: 'Sense zero implausible (open sense lines?)',
};

function isNum(v) { return typeof v === 'number' && isFinite(v); }
function fmt(v, decimals = 2, sci = false) {
  if (!isNum(v)) return '—';
  if (sci || Math.abs(v) >= 1e5 || (Math.abs(v) > 0 && Math.abs(v) < 1e-3)) return v.toExponential(decimals);
  return v.toFixed(decimals);
}
function fmtSI(v, unit, digits = 4) {
  if (!isNum(v)) return '—';
  const a = Math.abs(v);
  const p = [[1e6, 'M'], [1e3, 'k'], [1, ''], [1e-3, 'm'], [1e-6, 'µ'], [1e-9, 'n']];
  for (const [f, s] of p) { if (a >= f) return (v / f).toPrecision(digits) + ' ' + s + unit; }
  return v.toExponential(2) + ' ' + unit;
}
function rangeLabel(ohm) { return ohm >= 1e6 ? (ohm / 1e6) + ' MΩ' : ohm >= 1000 ? (ohm / 1000) + ' kΩ' : ohm + ' Ω'; }

// ---------- Chart ----------
function initChart() {
  const ctx = document.getElementById('chart').getContext('2d');
  chart = new Chart(ctx, {
    type: 'line',
    data: { datasets: [
      { label: 'Resistance [Ω]', data: [], borderColor: '#d93a3a', yAxisID: 'y', pointRadius: 0, borderWidth: 2, tension: 0.15, fill: false, spanGaps: false },
      { label: 'σ-band R', data: [], borderColor: 'rgba(0,0,0,0)', backgroundColor: 'rgba(217,58,58,0.12)', yAxisID: 'y', pointRadius: 0, fill: '+1', tension: 0.15 },
      { label: 'σ-band R lower', data: [], borderColor: 'rgba(0,0,0,0)', yAxisID: 'y', pointRadius: 0, fill: false, tension: 0.15 },
      { label: 'Conductivity [S/m]', data: [], borderColor: '#2b78d4', yAxisID: 'y1', pointRadius: 0, borderWidth: 2, tension: 0.15, fill: false },
    ] },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      interaction: { mode: 'nearest', axis: 'x', intersect: false },
      plugins: { legend: { labels: { filter: (item) => !item.text.startsWith('σ-band') } },
                 tooltip: { filter: (item) => !item.dataset.label.startsWith('σ-band') } },
      scales: {
        x: { type: 'linear', title: { display: true, text: 'Time [s]' } },
        y: { position: 'left', title: { display: true, text: 'Resistance [Ω]', color: '#d93a3a' }, ticks: { color: '#d93a3a' } },
        y1: { position: 'right', title: { display: true, text: 'Conductivity [S/m]', color: '#2b78d4' },
              ticks: { color: '#2b78d4' }, grid: { drawOnChartArea: false } },
      }
    }
  });
}

function pushMeasurement(d) {
  data.t.push(d.t); data.r.push(isNum(d.r) ? d.r : null); data.c.push(isNum(d.c) ? d.c : null);
  data.stdR.push(isNum(d.std_r) ? d.std_r : 0);
  if (data.t.length > MAX_POINTS) { data.t.shift(); data.r.shift(); data.c.shift(); data.stdR.shift(); }
  chart.data.datasets[0].data = data.t.map((t, i) => ({ x: t, y: data.r[i] }));
  chart.data.datasets[1].data = data.t.map((t, i) => ({ x: t, y: data.r[i] === null ? null : data.r[i] + data.stdR[i] }));
  chart.data.datasets[2].data = data.t.map((t, i) => ({ x: t, y: data.r[i] === null ? null : data.r[i] - data.stdR[i] }));
  chart.data.datasets[3].data = data.t.map((t, i) => ({ x: t, y: data.c[i] }));
  chart.update('none');
}

function clearChart() {
  data.t.length = 0; data.r.length = 0; data.c.length = 0; data.stdR.length = 0;
  chart.data.datasets.forEach(d => d.data = []);
  chart.update();
}

// ---------- Live values ----------
function fmtPct(v, dec = 3) { return isNum(v) ? (v >= 0 ? '+' : '−') + Math.abs(v).toFixed(dec) + ' %' : '—'; }
function updateMetrics(d) {
  document.getElementById('m-r').textContent = fmtSI(d.r, 'Ω', 6);
  document.getElementById('m-r-sigma').textContent = `σ=${fmtSI(d.std_r, 'Ω', 3)}  CI₉₅=±${fmtSI(d.ci_r, 'Ω', 3)}`;
  if (isResistor()) {
    const v = state.validation || {}, ri = state.reference_info;
    const ref = v.r_ref || v.r_nominal;
    const devMean = isNum(d.mean_r) && ref ? (d.mean_r / ref - 1) * 100 : NaN;
    const devPt = isNum(d.r) && ref ? (d.r / ref - 1) * 100 : NaN;
    const el = document.getElementById('m-rs');
    el.textContent = fmtPct(devMean);
    el.style.color = !isNum(devMean) ? '' : (Math.abs(devMean) <= (v.tol_pct || 1) ? 'var(--green)' : 'var(--red)');
    document.getElementById('m-rs-sigma').textContent =
      `window mean · point ${fmtPct(devPt)} · CI₉₅ ±${isNum(d.ci_r) && ref ? (d.ci_r / ref * 100).toFixed(3) : '—'} %`;
    document.getElementById('m-c').textContent = fmtSI(ref, 'Ω', 6);
    document.getElementById('m-c-sigma').textContent = ri
      ? `u = ${ri.u_std_pct.toFixed(4)} % (k=1) · ${ri.source}` : 'nominal value – no reference entered';
  } else {
    document.getElementById('m-rs').style.color = '#7b3aa1';
    document.getElementById('m-rs').textContent = isNum(d.rs) ? fmtSI(d.rs, 'Ω/□', 6) : '—';
    document.getElementById('m-c').textContent = isNum(d.c) ? fmt(d.c, 3, true) + ' S/m' : '—';
    document.getElementById('m-rs-sigma').textContent = `σ=${fmtSI(d.std_s, 'Ω/□', 3)}  CI₉₅=±${fmtSI(d.ci_s, 'Ω/□', 3)}`;
    document.getElementById('m-c-sigma').textContent = `σ=${fmt(d.std_c, 2, true)}  CI₉₅=±${fmt(d.ci_c, 2, true)}`;
  }
  document.getElementById('q-u').textContent = isNum(d.u_rel) ? (d.u_rel * 100).toFixed(3) + ' %' : '—';
  document.getElementById('q-i').textContent = fmtSI(d.i, 'A', 4);
  document.getElementById('q-lsb').textContent = isNum(d.vs_lsb) ? Math.round(d.vs_lsb) + ' LSB' : '—';
  document.getElementById('q-out').textContent = fmtSI(d.r_outer, 'Ω', 3);

  const w = document.getElementById('warnings');
  const msgs = (d.flags || []).map(f => FLAG_TEXT[f] || f);
  if (d.geom_note) msgs.push('Geometry: ' + d.geom_note);
  w.innerHTML = msgs.join('<br>');
  w.classList.toggle('show', msgs.length > 0);

  const pgaP = d.pga_probe !== null && state.pga_labels ? state.pga_labels[d.pga_probe] : '?';
  const pgaS = d.pga_shunt !== null && state.pga_labels ? state.pga_labels[d.pga_shunt] : '?';
  document.getElementById('debug').textContent =
    `U_shunt=${fmt(d.vs, 6)} V | U_sense=${fmt(d.up, 6)} V | I=${fmtSI(d.i, 'A', 5)} | R_eff=${fmt(d.r_eff, 3)} Ω (k=${isNum(d.load_k) ? d.load_k.toFixed(5) : '–'}) | ` +
    `PGA sense=${pgaP} shunt=${pgaS} | n=${d.n_probe}/${d.n_shunt} (${isNum(d.sps) ? Math.round(d.sps) : '–'} SPS) | ` +
    `zero=${fmt((d.zero_p || 0) * 1e6, 1)} µV | ` +
    (isResistor() ? 'resistor mode (no geometry)' : `C=${fmt(d.c_lat, 4)} C(t/s)=${fmt(d.c_t, 4)}`) +
    ` | window ${d.n_window}/${d.window_size}`;
  updateActiveRangeLabel(d.range_ohm);
}

function updateActiveRangeLabel(ohm) {
  if (ohm) document.getElementById('active-range').textContent = rangeLabel(ohm);
}

function applyState(s) {
  state = s;
  if (s.version_label) document.getElementById('ver').textContent = s.version_label;
  const pill = document.getElementById('status');
  if (s.simulation) { pill.className = 'status-pill sim'; pill.innerHTML = '<span class="dot"></span>Simulation (no ADC)'; }
  else { pill.className = 'status-pill live'; pill.innerHTML = '<span class="dot"></span>Hardware live'; }
  document.getElementById('btn-start').textContent = s.is_running ? '■ Stop' : '▶ Start';
  document.getElementById('btn-start').className = s.is_running ? 'danger' : 'primary';
  document.querySelectorAll('.range-btn').forEach(b => b.classList.toggle('active', b.dataset.range === s.range_mode));
  updateActiveRangeLabel(s.active_ohm);
  document.getElementById('current-on').textContent = s.current_on ? 'on' : 'off';
  const g = s.geometry || {};
  buildProbeOptions();
  document.getElementById('g-probe').value = g.probe_head || 'custom';
  document.getElementById('g-shape').value = g.shape || 'infinite';
  document.getElementById('g-s').value = g.s_mm ?? 2.5;
  probeChanged(false);
  document.getElementById('g-t').value = g.thickness_um ?? 0;
  document.getElementById('g-d').value = g.d_mm ?? 0;
  document.getElementById('g-a').value = g.a_mm ?? 0;
  geomShapeChanged();
  showGeomInfo(s.geometry_factor, null, s.geometry_note);
  document.getElementById('window').value = s.window_size;
  if (s.settings) {
    document.getElementById('s-int').value = String(s.settings.integration_s);
    document.getElementById('s-off').value = s.settings.offset_mode;
    document.getElementById('s-load').value = s.settings.adc_load_mode || 'model';
    const am = s.adc_model || {};
    document.getElementById('s-load-hint').textContent = am.source === 'measured'
      ? `Measured input model: Z_diff × ${fmt(am.sd, 3)}, V_cm = ${fmt(am.vcm, 3)} V.`
      : 'Default input model – measure the ADC load (calibration step 4).';
  }
  applyValidation(s);
}

async function refreshState() { applyState(await api('/api/state')); }

// ---------- API ----------
async function api(path, opts = {}) {
  const r = await fetch(path, { method: opts.method || 'GET', headers: { 'Content-Type': 'application/json' },
    body: opts.body ? JSON.stringify(opts.body) : undefined });
  if (!r.ok) {
    let msg = await r.text();
    try { msg = JSON.parse(msg).detail || msg; } catch (e) {}
    throw new Error(msg);
  }
  return r.json();
}

async function toggleRun() {
  try {
    if (state.is_running) await api('/api/stop', { method: 'POST' });
    else await api('/api/start', { method: 'POST' });
    await refreshState();
  } catch (e) { alert(e.message); }
}
async function clearGraph() { await api('/api/clear', { method: 'POST' }); clearChart(); }
async function setRange(mode) {
  try { await api('/api/range', { method: 'POST', body: { mode } }); await refreshState(); } catch (e) { alert(e.message); }
}
async function setWindow() {
  const v = parseInt(document.getElementById('window').value);
  await api('/api/window', { method: 'POST', body: { window_size: v } });
}
async function setSettings() {
  const body = { integration_s: parseFloat(document.getElementById('s-int').value),
                 offset_mode: document.getElementById('s-off').value,
                 adc_load_mode: document.getElementById('s-load').value };
  await api('/api/settings', { method: 'POST', body });
}
function buildProbeOptions() {
  const sel = document.getElementById('g-probe');
  if (sel.dataset.built) return;
  const heads = state.probe_heads || {};
  sel.innerHTML = Object.entries(heads).map(([k, h]) =>
    `<option value="${k}">${h.label} – s = ${h.s_mm} mm</option>`).join('') + '<option value="custom">Other (enter s)</option>';
  sel.dataset.built = '1';
}
function probeChanged(send) {
  const k = document.getElementById('g-probe').value;
  const h = (state.probe_heads || {})[k];
  const s = document.getElementById('g-s');
  if (h) s.value = h.s_mm;
  s.readOnly = !!h;
  s.style.background = h ? '#f0f2f5' : '';
  if (send) setGeometry();
}
function geomBody() {
  return { probe_head: document.getElementById('g-probe').value,
           shape: document.getElementById('g-shape').value,
           s_mm: parseFloat(document.getElementById('g-s').value) || 0,
           d_mm: parseFloat(document.getElementById('g-d').value) || 0,
           a_mm: parseFloat(document.getElementById('g-a').value) || 0,
           thickness_um: parseFloat(document.getElementById('g-t').value) || 0 };
}
function geomShapeChanged() {
  const sh = document.getElementById('g-shape').value;
  document.getElementById('g-d-wrap').style.visibility = sh === 'infinite' ? 'hidden' : 'visible';
  document.getElementById('g-a-wrap').style.visibility = sh === 'rectangle' ? 'visible' : 'hidden';
  document.getElementById('g-d-label').textContent = sh === 'rectangle' ? 'Width d [mm]' : 'Diameter d [mm]';
}
function showGeomInfo(c, ct, note) {
  let txt = `Geometry factor C = ${fmt(c, 4)} (ideal 4.532)`;
  if (isNum(ct)) txt += ` · thickness factor C(t/s) = ${fmt(ct, 4)}`;
  if (note) txt += `<br><b>${note}</b>`;
  document.getElementById('geom-info').innerHTML = txt;
}
async function setGeometry() {
  try {
    const r = await api('/api/geometry', { method: 'POST', body: geomBody() });
    showGeomInfo(r.geometry_factor, r.thickness_factor, r.note);
  } catch (e) { alert(e.message); }
}
async function startSeries() {
  const dur = parseFloat(document.getElementById('series-dur').value);
  try { await api('/api/series', { method: 'POST', body: { duration: dur } }); } catch (e) { alert(e.message); }
}
function downloadCSV(kind) { window.location.href = '/api/csv/' + kind; }
function downloadMeta() { window.location.href = '/api/meta/series'; }
document.querySelectorAll('.range-btn').forEach(b => b.addEventListener('click', () => setRange(b.dataset.range)));

// ---------- Validation (resistor chain) ----------
const RANGE_RON = 2.0;   // grobe Annahme für den MOSFET-Widerstand (nur Abschätzung)
function isResistor() { return (state.validation || {}).mode === 'resistor'; }
function applyValidation(s) {
  const v = s.validation || {};
  const r = v.mode === 'resistor';
  document.getElementById('v-mode').value = r ? 'resistor' : 'sheet';
  document.getElementById('card-sample').style.display = r ? 'none' : '';
  document.getElementById('card-valid').style.display = r ? '' : 'none';
  document.getElementById('card-results').style.display = r ? '' : 'none';
  document.getElementById('m-rs-label').textContent = r ? 'Deviation from reference' : 'Sheet resistance';
  document.getElementById('m-c-label').textContent = r ? 'Reference R2' : 'Conductivity';
  document.getElementById('q-out-label').textContent = r
    ? `Outer resistance (R1+R3 = ${fmtSI((v.r1 || 0) + (v.r3 || 0), 'Ω', 4)})` : 'Outer resistance (contacts)';
  document.getElementById('mode-hint').textContent = r
    ? 'R = V/I is compared with the reference value. Probe head and sample geometry are not used.'
    : 'Sheet resistance and conductivity use the probe head and the sample geometry.';
  const inst = document.getElementById('v-inst');
  if (!inst.dataset.built) {
    inst.innerHTML = Object.entries(s.reference_instruments || {}).map(([k, l]) => `<option value="${k}">${l}</option>`).join('');
    inst.dataset.built = '1';
  }
  const setIfIdle = (id, val) => { const e = document.getElementById(id); if (document.activeElement !== e) e.value = val ?? ''; };
  setIfIdle('v-nom', v.r_nominal); setIfIdle('v-ref', v.r_ref); setIfIdle('v-r1', v.r1); setIfIdle('v-r3', v.r3);
  setIfIdle('v-tol', v.tol_pct); setIfIdle('v-uman', v.u_manual_pct);
  inst.value = v.instrument || 'keithley2100';
  document.getElementById('v-uman-wrap').style.display = inst.value === 'manual' ? '' : 'none';
  showRefInfo(s.reference_info, v);
  renderRangeChecks(false);
}
function showRefInfo(ri, v) {
  const el = document.getElementById('v-refinfo');
  if (!ri) { el.innerHTML = 'No reference value: the deviation refers to the nominal value (resistor tolerance not included).'; return; }
  el.innerHTML = ri.limit_pct !== null && ri.limit_pct !== undefined
    ? `${ri.source}, ${rangeLabel(ri.range)} range: limit ±${ri.limit_pct.toFixed(4)} % → u = ${ri.u_std_pct.toFixed(4)} % (k=1)`
    : `${ri.source}: u = ${ri.u_std_pct.toFixed(4)} % (k=1)`;
}
function estimates() {
  const v = state.validation || {};
  const r2 = v.r_nominal || 0, out = (v.r1 || 0) + (v.r3 || 0);
  return RANGES.map(rs => {
    const i = 3.3 / (out + r2 + rs + RANGE_RON);
    return { rs, i, us: i * rs, up: i * r2 };
  });
}
function renderRangeChecks(suggest) {
  const box = document.getElementById('v-ranges');
  const prev = {};
  box.querySelectorAll('input').forEach(c => prev[c.value] = c.checked);
  const est = estimates();
  box.innerHTML = est.map(e => {
    const ok = e.us >= 0.01 && e.up >= 0.01;
    const checked = (suggest || !(String(e.rs) in prev)) ? ok : prev[String(e.rs)];
    return `<label class="chk"><input type="checkbox" value="${e.rs}" ${checked ? 'checked' : ''}>${rangeLabel(e.rs)}</label>`;
  }).join('');
  document.getElementById('v-est').innerHTML = 'Estimate (3.3 V supply): ' + est.map(e =>
    `${rangeLabel(e.rs)}: I ${fmtSI(e.i, 'A', 3)}, U<sub>shunt</sub> ${fmtSI(e.us, 'V', 3)}, U<sub>R2</sub> ${fmtSI(e.up, 'V', 3)}`).join('<br>') +
    '<br>Pre-selected: both voltages ≥ 10 mV.';
}
async function setMode() {
  try {
    await api('/api/validation/config', { method: 'POST', body: { mode: document.getElementById('v-mode').value } });
    await refreshState(); clearChart(); await loadValidation();
  } catch (e) { alert(e.message); await refreshState(); }
}
async function setValidation() {
  const num = id => { const x = parseFloat(document.getElementById(id).value); return isNum(x) ? x : null; };
  const nomChanged = num('v-nom') !== (state.validation || {}).r_nominal;
  const body = { r_nominal: num('v-nom'), r_ref: num('v-ref') ?? 0, instrument: document.getElementById('v-inst').value,
                 u_manual_pct: num('v-uman'), r1: num('v-r1'), r3: num('v-r3'), tol_pct: num('v-tol') };
  Object.keys(body).forEach(k => { if (body[k] === null) delete body[k]; });
  try {
    await api('/api/validation/config', { method: 'POST', body });
    await refreshState();
    if (nomChanged) renderRangeChecks(true);
  } catch (e) { alert(e.message); }
}
async function startSweep() {
  const ranges = [...document.querySelectorAll('#v-ranges input:checked')].map(c => parseInt(c.value));
  const duration = parseFloat(document.getElementById('v-sdur').value) || 10;
  if (!ranges.length) { alert('Select at least one range.'); return; }
  try { await api('/api/validation/sweep', { method: 'POST', body: { ranges, duration } }); } catch (e) { alert(e.message); }
}
async function abortRun() { try { await api('/api/abort', { method: 'POST' }); } catch (e) {} }
function setBusy(busy, label) {
  const b = document.getElementById('btn-series'), sw = document.getElementById('btn-sweep');
  b.disabled = busy; sw.disabled = busy;
  b.textContent = busy ? (label || '⏳ Measuring…') : '▶ Start Series';
  document.getElementById('btn-abort').style.display = busy ? '' : 'none';
}
async function loadValidation() {
  try { renderResults((await api('/api/validation/results')).results || []); } catch (e) {}
}
function renderResults(rs) {
  const t = document.getElementById('v-table');
  if (!rs.length) { t.innerHTML = '<tr><td>No results yet – run a series or a sweep.</td></tr>'; document.getElementById('v-summary').textContent = ''; return; }
  let html = '<tr><th>R2</th><th>Reference</th><th>Range</th><th>n</th><th>R mean</th><th>σ/R</th><th>Deviation</th>' +
             '<th title="deviation expected from the ADC input model (sense load, rest of the shunt load)">Model</th><th>Residual</th>' +
             '<th>±U (k=2)</th><th>Result</th><th>Current</th><th>U<sub>shunt</sub></th><th>Outer R</th><th>Cal. needed</th></tr>';
  rs.forEach(r => {
    const ok = r.within_tol;
    html += `<tr><td>${fmtSI(r.r_nominal, 'Ω', 3)}</td><td>${r.ref_given ? fmtSI(r.r_ref, 'Ω', 6) : 'nominal'}</td>
      <td>${rangeLabel(r.range)}</td><td>${r.n}</td><td>${fmtSI(r.mean, 'Ω', 6)}</td>
      <td>${isNum(r.rel_std_pct) ? r.rel_std_pct.toFixed(3) + ' %' : '—'}</td><td>${fmtPct(r.dev_pct)}</td>
      <td>${isNum(r.dev_model_pct) ? fmtPct(r.dev_model_pct) : '—'}</td><td>${isNum(r.dev_resid_pct) ? fmtPct(r.dev_resid_pct) : '—'}</td>
      <td>±${isNum(r.U_k2_pct) ? r.U_k2_pct.toFixed(3) : '—'} %</td>
      <td class="${ok ? 'pass' : 'fail'}">${ok ? '✓ within' : '✗ outside'} ±${r.tol_pct} %</td>
      <td>${fmtSI(r.current, 'A', 3)}</td><td>${fmtSI(r.u_shunt, 'V', 3)}</td>
      <td>${isNum(r.r_outer_std) && r.r_outer_std > 0.2 * Math.max(r.r_outer_set, 1)
            ? '<span style="color:var(--ink-soft)">noisy</span>' : fmtSI(r.r_outer_meas, 'Ω', 4)}</td>
      <td>${isNum(r.cal_suggest) ? r.cal_suggest.toFixed(3) + ' Ω' : '—'}</td></tr>`;
  });
  t.innerHTML = html;
  const nOk = rs.filter(r => r.within_tol).length;
  document.getElementById('v-summary').innerHTML =
    `${nOk} of ${rs.length} within tolerance. “Model” is the deviation expected from the ADC input load ` +
    `(mainly the sense inputs loading R2), “Residual” = deviation − model. “Cal. needed” is the range value that ` +
    `would make this row exact – use it as a check only and calibrate in the calibration dialog.`;
}
async function clearValidation() {
  if (!confirm('Delete all validation results?')) return;
  try { await api('/api/validation/results', { method: 'DELETE' }); await loadValidation(); } catch (e) { alert(e.message); }
}
function downloadValidationZip() { window.location.href = '/api/validation/zip'; }

// ---------- Profiles ----------
async function loadProfiles() {
  profiles = await api('/api/profiles');
  const sel = document.getElementById('profile-select');
  sel.innerHTML = '<option value="">—</option>' +
    Object.keys(profiles).sort().map(n => `<option value="${n.replace(/"/g, '&quot;')}">${n}</option>`).join('');
}
async function saveProfile() {
  const name = prompt('Profile name (sample type / geometry):');
  if (!name) return;
  await api('/api/profiles', { method: 'POST', body: { name, geometry: geomBody(), range_mode: state.range_mode } });
  await loadProfiles();
  document.getElementById('profile-select').value = name;
}
async function deleteProfile() {
  const name = document.getElementById('profile-select').value;
  if (!name || !confirm(`Delete profile "${name}"?`)) return;
  await api('/api/profiles/' + encodeURIComponent(name), { method: 'DELETE' });
  await loadProfiles();
}
async function loadProfile() {
  const p = profiles[document.getElementById('profile-select').value];
  if (!p) return;
  const g = p.geometry || {};
  document.getElementById('g-probe').value = (g.probe_head && (state.probe_heads || {})[g.probe_head]) ? g.probe_head : 'custom';
  document.getElementById('g-shape').value = g.shape || 'infinite';
  document.getElementById('g-s').value = g.s_mm ?? 2.5;
  probeChanged(false);
  document.getElementById('g-d').value = g.d_mm ?? 0;
  document.getElementById('g-a').value = g.a_mm ?? 0;
  document.getElementById('g-t').value = g.thickness_um ?? 0;
  geomShapeChanged();
  await setGeometry();
  if (p.range_mode && !state.series_running) await setRange(p.range_mode);
}

// ---------- Calibration ----------
let pendingAdc = {};
function openCal() {
  pendingCal = {}; pendingZero = {}; pendingPga = {}; pendingAdc = {};
  const full = state.calibration_full || { ranges: {}, shunt_zero: {} };
  renderPga((full.pga_gain || {}).factors || {}, (full.pga_gain || {}).date);
  document.getElementById('pga-msg').textContent = '';
  let html = '<tr><th>Range</th><th>Reference [Ω]</th><th></th><th>R calibrated [Ω]</th><th>u (k=1)</th><th>Load corr.</th><th>Last</th></tr>';
  RANGES.forEach(r => {
    const e = full.ranges[String(r)] || {};
    const old = ['v1', 'v2', 'v3'].includes(e.source) ? ` (${e.source} – recalibrate)` : '';
    const refDefault = (e.source === 'measured' && e.ref_ohm) ? e.ref_ohm : (r === 100 ? 100 : 1000);
    html += `<tr><td>${rangeLabel(r)}</td>
      <td><input type="number" step="any" id="cal-ref-${r}" value="${refDefault}"></td>
      <td><button class="small" onclick="measureCal(${r})">Measure</button></td>
      <td><input type="number" step="any" id="cal-${r}" value="${isNum(e.r_true) ? e.r_true.toFixed(4) : r}"></td>
      <td id="cal-u-${r}">${isNum(e.u_rel) ? (e.u_rel * 1e6).toFixed(0) + ' ppm' : '—'}</td>
      <td id="cal-k-${r}">${isNum(e.load_k) ? ((e.load_k - 1) * 100).toFixed(3) + ' %' : '—'}</td>
      <td style="font-size:11px">${e.date ? e.date.replace('T', ' ') : (e.source || '')}${old}</td></tr>`;
  });
  document.getElementById('cal-table').innerHTML = html;
  const v = state.validation || {};
  document.getElementById('cal-r1').value = v.r1 ?? 100;
  document.getElementById('cal-r3').value = v.r3 ?? 100;
  document.getElementById('al-rext').value = (full.adc_load && full.adc_load.r_ext) || 1000200;
  renderAdcLoad(null);
  document.getElementById('al-msg').textContent = '';
  renderZero(full.shunt_zero || {});
  document.getElementById('cal-msg').textContent = '';
  document.getElementById('zero-msg').textContent = '';
  document.getElementById('modal-cal').classList.add('open');
}
function closeCal() { document.getElementById('modal-cal').classList.remove('open'); }
function renderPga(f, date) {
  const labels = state.pga_labels || {};
  let html = '<tr><th>PGA</th>' + [0, 1, 2, 3, 4, 5].map(k => `<th>${labels[k] || k}</th>`).join('') + '</tr><tr><td>Factor</td>';
  html += [0, 1, 2, 3, 4, 5].map(k => `<td>${isNum(f[String(k)]) ? f[String(k)].toFixed(5) : '1.00000'}</td>`).join('') + '</tr>';
  document.getElementById('pga-table').innerHTML = html + (date ? `<tr><td colspan="7" style="font-size:11px">${date.replace('T', ' ')}</td></tr>` : '');
}
async function measurePga() {
  const msg = document.getElementById('pga-msg');
  msg.className = 'msg'; msg.textContent = 'Measuring all PGA ranges …';
  try {
    const r = await api('/api/calibrate/pga', { method: 'POST', body: { duration: 1.0 } });
    pendingPga = { factors: r.factors, date: r.date, voltage: r.voltage };
    renderPga(r.factors, r.date);
    msg.className = r.warning ? 'msg err' : 'msg ok';
    msg.textContent = r.warning || `Measured on ${r.channel} (${rangeLabel(r.range)} range) at ${(r.voltage * 1e3).toFixed(1)} mV – press Save to apply.`;
  } catch (e) { msg.className = 'msg err'; msg.textContent = 'PGA match failed: ' + e.message; }
}
function renderZero(z) {
  let html = '<tr><th>Range</th><th>Measured</th><th>ADC (model)</th><th>Zero used</th><th>Leakage current</th><th>Date / note</th></tr>';
  const uv = x => isNum(x) ? (x * 1e6).toFixed(1) + ' µV' : '—';
  RANGES.forEach(r => {
    const e = z[String(r)] || {};
    html += `<tr><td>${rangeLabel(r)}</td><td>${uv(e.v_raw)}${isNum(e.sem) ? ' ± ' + (e.sem * 1e6).toFixed(1) : ''}</td>
      <td>${uv(e.v_model)}</td><td>${uv(e.v)}</td>
      <td>${isNum(e.i_leak) ? fmtSI(e.i_leak, 'A', 3) : '—'}</td>
      <td style="font-size:11px">${e.date ? e.date.replace('T', ' ') : ''}${e.note ? '<br>' + e.note : ''}</td></tr>`;
  });
  document.getElementById('zero-table').innerHTML = html;
}
async function measureCal(r) {
  const ref = parseFloat(document.getElementById(`cal-ref-${r}`).value);
  const msg = document.getElementById('cal-msg');
  msg.className = 'msg'; msg.textContent = `Calibrating ${rangeLabel(r)} …`;
  try {
    const r1 = parseFloat(document.getElementById('cal-r1').value), r3 = parseFloat(document.getElementById('cal-r3').value);
    if (!(r1 >= 0 && r3 >= 0)) throw new Error('enter R1 and R3');
    msg.textContent = `Calibrating ${rangeLabel(r)} (${r === 100000 ? 10 : 3} s) …`;
    const res = await api('/api/calibrate', { method: 'POST',
      body: { resistor: r, ref_ohm: ref, duration: r === 100000 ? 10 : 3, r1, r3 } });
    document.getElementById(`cal-${r}`).value = res.r_true.toFixed(4);
    document.getElementById(`cal-u-${r}`).textContent = (res.u_rel * 1e6).toFixed(0) + ' ppm';
    document.getElementById(`cal-k-${r}`).textContent = ((res.load_k - 1) * 100).toFixed(3) + ' %';
    pendingCal[String(r)] = { r_true: res.r_true, ref_ohm: ref, pga_shunt: res.pga_shunt, pga_probe: res.pga_probe,
                              u_rel: res.u_rel, date: res.date, n: res.n, load_k: res.load_k, raw: res.raw,
                              r1: res.r1, r3: res.r3, u_force: res.u_force, u_supply: res.u_supply };
    msg.className = res.warning ? 'msg err' : 'msg ok';
    msg.textContent = `${rangeLabel(r)}: R = ${res.r_true.toFixed(4)} Ω (U_shunt ${res.u_shunt.toFixed(3)} V, ` +
      `U_sense ${res.u_probe.toFixed(4)} V, load corr. ${((res.load_k - 1) * 100).toFixed(3)} %)` +
      (res.warning ? ' – ' + res.warning : '');
  } catch (e) { msg.className = 'msg err'; msg.textContent = 'Calibration failed: ' + e.message; }
}
function renderAdcLoad(res) {
  const labels = state.pga_labels || {};
  const ds = state.z_adc_datasheet || {};
  const rs = (state.calibration || {})['100000'] || 100000;
  const fitBox = document.getElementById('al-fit');
  let html;
  if (res) {
    const f = res.fit;
    html = '<tr><th>PGA</th><th>U(FORCE−)</th><th>Measured load (100 kΩ range)</th><th>Model</th><th>Residual</th><th>Z<sub>apparent</sub></th><th>Datasheet Z</th></tr>';
    [0, 1, 2, 3, 4, 5].forEach(k => {
      const r = res.rows[String(k)];
      if (!r) return;
      const meas = r.measured ? `${(r.x_meas * 100).toFixed(2)} ± ${(r.x_sigma * 100).toFixed(2)} %` : 'not measurable';
      const zap = r.measured ? (r.y > 0 ? fmtSI(1 / r.y, 'Ω', 3) : 'negative') : '—';
      const resid = r.measured ? r.resid_sigma.toFixed(1) + ' σ' + (r.in_fit ? '' : ' <span style="color:var(--ink-soft)">(not in fit)</span>') : '—';
      html += `<tr><td>${labels[k] || k}</td><td>${fmtSI(r.u_node, 'V', 3)}</td><td>${meas}</td>
        <td>${(r.x_fit * 100).toFixed(2)} %</td><td>${resid}</td>
        <td>${zap}</td><td>${fmtSI(ds[String(k)], 'Ω', 3)}</td></tr>`;
    });
    fitBox.innerHTML = `Fit: Z<sub>diff</sub> = ${f.sd.toFixed(3)} ± ${f.sd_sigma.toFixed(3)} × datasheet, ` +
      `V<sub>cm</sub> = ${f.vcm.toFixed(3)} ± ${f.vcm_sigma.toFixed(3)} V, Z<sub>cm</sub> = datasheet · ` +
      `χ²/dof = ${f.chi2_dof.toFixed(2)} (fit: ±2.048 … ±0.256 V, ${f.n_points} steps) · R<sub>100k</sub> = ${res.r_shunt.toFixed(1)} Ω`;
  } else {
    const m = state.adc_model || {};
    html = '<tr><th>PGA</th><th>Model load at 0.3 V (100 kΩ range)</th><th>Datasheet Z</th></tr>';
    [0, 1, 2, 3, 4, 5].forEach(k => {
      const zd = ds[String(k)];
      html += `<tr><td>${labels[k] || k}</td><td>${isNum(m.sd) ? (modelX(m, k, 0.3, rs) * 100).toFixed(2) + ' %' : '—'}</td><td>${fmtSI(zd, 'Ω', 3)}</td></tr>`;
    });
    fitBox.innerHTML = `Current model: Z<sub>diff</sub> = ${fmt(m.sd, 3)} × datasheet, V<sub>cm</sub> = ${fmt(m.vcm, 3)} V ` +
      `(${m.source === 'measured' ? 'measured' : 'default values – not measured yet'}).`;
  }
  document.getElementById('al-table').innerHTML = html;
}
const ZD_DS = {0: 22e6, 1: 15e6, 2: 4.9e6, 3: 2.4e6, 4: 0.71e6, 5: 0.71e6};
const ZC_DS = {0: 10e6, 1: 6e6, 2: 6e6, 3: 3e6, 4: 100e6, 5: 100e6};
function modelX(m, k, u, rs) {
  const i = u / (ZD_DS[k] * m.sd) + (u - m.vcm) / (ZC_DS[k] * (m.sc || 1));
  return rs * i / u;
}
async function measureAdcLoad() {
  const msg = document.getElementById('al-msg');
  const r_ext = parseFloat(document.getElementById('al-rext').value);
  const duration = parseFloat(document.getElementById('al-dur').value) || 3;
  if (!(r_ext > 0)) { msg.className = 'msg err'; msg.textContent = 'Enter R1 + R2 + R3 first.'; return; }
  msg.className = 'msg'; msg.textContent = 'Measuring the ADC input load for every PGA …';
  try {
    const r = await api('/api/calibrate/adc_load', { method: 'POST', body: { r_ext, duration } });
    pendingAdc = r.adc_load; renderAdcLoad(r);
    msg.className = r.warning ? 'msg err' : 'msg ok';
    msg.textContent = (r.warning ? r.warning + ' – ' : '') + 'press Save to apply (the ranges are then recomputed with the new model).';
  } catch (e) { msg.className = 'msg err'; msg.textContent = 'ADC load failed: ' + e.message; }
}
function resetAdcLoad() {
  pendingAdc = { reset: true };
  const msg = document.getElementById('al-msg');
  msg.className = 'msg ok'; msg.textContent = 'The default model (datasheet impedances, V_cm = 0.59 V) will be used after Save.';
}
async function measureZero() {
  const msg = document.getElementById('zero-msg');
  if (!confirm('Remove the sample / open the probe head, then press OK.')) return;
  msg.className = 'msg'; msg.textContent = 'Measuring zero for all ranges …';
  try {
    const res = await api('/api/calibrate/zero', { method: 'POST', body: { duration: 1.0 } });
    pendingZero = res.zero; renderZero(res.zero);
    msg.className = 'msg ok'; msg.textContent = 'Zero measured – press Save to apply.';
  } catch (e) { msg.className = 'msg err'; msg.textContent = 'Zero failed: ' + e.message; }
}
async function saveCal() {
  const values = {};
  RANGES.forEach(r => {
    const v = parseFloat(document.getElementById(`cal-${r}`).value);
    values[String(r)] = pendingCal[String(r)] || v;
  });
  try {
    await api('/api/calibration/save', { method: 'POST', body: { values, zero: pendingZero, pga_gain: pendingPga, adc_load: pendingAdc } });
    await refreshState(); closeCal();
  } catch (e) { alert('Save failed: ' + e.message); }
}

// ---------- Diagnostics ----------
function openDiag() { document.getElementById('modal-diag').classList.add('open'); }
function closeDiag() { document.getElementById('modal-diag').classList.remove('open'); }
async function runDiag() {
  const msg = document.getElementById('diag-msg');
  msg.className = 'msg'; msg.textContent = 'Running …';
  try {
    const d = await api('/api/diagnostics');
    document.getElementById('diag-head').innerHTML =
      `Supply (FORCE+) = ${fmt(d.v_supply, 4)} V (σ ${fmt((d.v_supply_std || 0) * 1e3, 2)} mV) · ` +
      `sense zero = ${fmt((d.probe_zero || 0) * 1e6, 1)} µV${d.probe_zero_ok ? '' : ' (implausible)'} · I²C errors: ${d.adc_i2c_errors}`;
    let html = '<tr><th>Range</th><th>U(FORCE−)</th><th>σ</th><th>Current</th><th>σ(I)</th><th>U sense</th><th>R = U/I</th></tr>';
    RANGES.forEach(r => {
      const e = d.ranges[String(r)];
      html += `<tr><td>${rangeLabel(r)}</td><td>${fmtSI(e.u_shunt, 'V', 4)}</td><td>${fmtSI(e.u_shunt_std, 'V', 2)}</td>
        <td>${fmtSI(e.i, 'A', 4)}</td><td>${fmtSI(e.i_std, 'A', 2)}</td><td>${fmtSI(e.u_probe, 'V', 4)}</td><td>${fmtSI(e.r, 'Ω', 5)}</td></tr>`;
    });
    document.getElementById('diag-table').innerHTML = html;
    if (d.i2c) renderI2c(d.i2c);
    msg.className = 'msg ok'; msg.textContent = 'Done.';
  } catch (e) { msg.className = 'msg err'; msg.textContent = e.message; }
}
function fmtHz(v) { return isNum(v) ? (v >= 1e6 ? (v / 1e6).toFixed(2) + ' MHz' : (v / 1e3).toFixed(0) + ' kHz') : '—'; }
function renderI2c(i) {
  const t = document.getElementById('i2c-table'), a = document.getElementById('i2c-advice');
  if (i.error) { t.innerHTML = ''; a.innerHTML = '<b>' + i.error + '</b>'; return; }
  const sy = i.system || {}, tm = i.timing || {}, r = i.rate || {}, pr = i.projection_400k;
  const cfgTxt = sy.config_file
    ? (sy.config_lines.length ? sy.config_lines.join('<br>') : 'no I²C entry → default 100 kHz') + `<br><span style="font-size:11px">${sy.config_file}</span>`
    : 'config.txt not found';
  const rows = [
    ['Active clock (device tree)', sy.active_hz ? fmtHz(sy.active_hz) : 'not readable'],
    ['Setting in config.txt', cfgTxt],
    ['Measured effective clock', tm.simulation ? 'simulation' :
      (isNum(tm.f_eff_hz) ? `${fmtHz(tm.f_eff_hz)} (≈ ${fmtHz(tm.f_nominal_hz)} standard)` : '—')],
    ['Read 2 / 32 bytes', isNum(tm.t_read2_ms) ? `${tm.t_read2_ms.toFixed(3)} / ${tm.t_read32_ms.toFixed(3)} ms` : '—'],
    ['Conversion rate', isNum(r.sps) ? `${r.sps.toFixed(0)} conversions/s (${r.t_conv_ms.toFixed(2)} ms each, ADC alone ${r.adc_conv_ms.toFixed(2)} ms)` : '—'],
    ['Conversions per channel window', isNum(i.conv_per_window) ? `${i.conv_per_window.toFixed(0)} in ${(i.integration_s * 1e3).toFixed(0)} ms` : '—'],
    ['Status polls per conversion', isNum(r.polls_per_conv) ? r.polls_per_conv.toFixed(2) : '—'],
    ['ADC configuration read back', i.config_ok === null ? '—' : (i.config_ok ? 'OK (860 SPS, single shot)' : `mismatch 0x${(i.config_read || 0).toString(16)}`)],
  ];
  if (pr) rows.push(['Expected at 400 kHz', `≈ ${pr.sps.toFixed(0)} conversions/s (×${pr.gain.toFixed(2)}), noise ×${pr.noise_factor.toFixed(2)}`]);
  t.innerHTML = rows.map(([k, v]) => `<tr><td>${k}</td><td style="text-align:left">${v}</td></tr>`).join('');
  a.innerHTML = (i.advice || []).map(x => '• ' + x).join('<br>');
}
async function runI2c() {
  const msg = document.getElementById('diag-msg');
  msg.className = 'msg'; msg.textContent = 'Checking I²C …';
  try { renderI2c(await api('/api/i2c')); msg.className = 'msg ok'; msg.textContent = 'Done.'; }
  catch (e) { msg.className = 'msg err'; msg.textContent = e.message; }
}
function rawCapture() {
  const ch = document.getElementById('raw-ch').value;
  const rg = document.getElementById('raw-range').value;
  const dur = parseFloat(document.getElementById('raw-dur').value) || 5;
  window.location.href = `/api/raw?channel=${ch}&range_ohm=${rg}&duration=${dur}`;
}

// ---------- Series result ----------
function showSeriesResult(msg) {
  const s = msg.stats, m = msg.meta || {};
  document.getElementById('series-summary').innerHTML =
    `Valid points: ${s.r.n} of ${m.n_points ?? s.r.n} · Duration: ${msg.duration.toFixed(1)} s · Range: ${rangeLabel(m.series_range_ohm || 0)} · ` +
    `median point uncertainty: ${isNum(m.u_rel_point_median) ? (m.u_rel_point_median * 100).toFixed(3) + ' %' : '—'}` +
    (m.flags && m.flags.length ? `<br>Flags: ${m.flags.map(f => FLAG_TEXT[f] || f).join('; ')}` : '');
  const row = (name, st, sci) => `<tr><td>${name}</td><td>${fmt(st.mean, 5, sci)}</td><td>${fmt(st.std, 4, sci)}</td>
      <td>${fmt(st.ci95, 4, sci)}</td><td>${isNum(st.rel_std) ? (st.rel_std * 100).toFixed(3) + ' %' : '—'}</td>
      <td>${fmt(st.min, 5, sci)}</td><td>${fmt(st.max, 5, sci)}</td></tr>`;
  document.getElementById('series-stats-table').innerHTML =
    '<tr><th></th><th>Mean</th><th>σ</th><th>±CI₉₅ (t)</th><th>σ/mean</th><th>Min</th><th>Max</th></tr>' +
    row('Resistance [Ω]', s.r, false) +
    (m.measurement_mode === 'resistor' ? '' : row('Sheet [Ω/□]', s.rs, false) + row('Conductivity [S/m]', s.c, true));
  const val = msg.validation;
  if (val) {
    document.getElementById('series-summary').innerHTML +=
      `<br><b>Validation:</b> R2 ref ${fmtSI(val.r_ref, 'Ω', 6)} · deviation <b>${fmtPct(val.dev_pct)}</b> ± ${val.U_k2_pct.toFixed(3)} % (k=2) · ` +
      `<span class="${val.within_tol ? 'pass' : 'fail'}">${val.within_tol ? 'within' : 'outside'} ±${val.tol_pct} %</span>` +
      ` · outer R ${fmtSI(val.r_outer_meas, 'Ω', 4)} (set ${fmtSI(val.r_outer_set, 'Ω', 4)})`;
  } else if (m.measurement_mode === 'resistor' && m.aborted) {
    document.getElementById('series-summary').innerHTML += '<br>Aborted – not added to the validation results.';
  }
  if (seriesChart) seriesChart.destroy();
  const ctx = document.getElementById('series-chart').getContext('2d');
  const samples = msg.samples.filter(d => d.valid && isNum(d.r)).map(d => ({ x: d.t, y: d.r }));
  const mean = s.r.mean;
  const x0 = samples[0]?.x ?? 0, x1 = samples[samples.length - 1]?.x ?? 1;
  seriesChart = new Chart(ctx, {
    type: 'line',
    data: { datasets: [
      { label: 'Samples', data: samples, borderColor: '#d93a3a', backgroundColor: '#d93a3a', pointRadius: 2.5, showLine: true, borderWidth: 1, tension: 0 },
      { label: `Mean (${fmt(mean, 4)})`, data: [{ x: x0, y: mean }, { x: x1, y: mean }], borderColor: '#600', borderWidth: 2, pointRadius: 0, fill: false },
      { label: 'CI₉₅', data: [{ x: x0, y: mean + (s.r.ci95 || 0) }, { x: x1, y: mean + (s.r.ci95 || 0) }], borderColor: 'rgba(0,0,0,0)', backgroundColor: 'rgba(217,58,58,0.18)', pointRadius: 0, fill: '+1' },
      { data: [{ x: x0, y: mean - (s.r.ci95 || 0) }, { x: x1, y: mean - (s.r.ci95 || 0) }], borderColor: 'rgba(0,0,0,0)', pointRadius: 0, fill: false },
    ] },
    options: { responsive: true, maintainAspectRatio: false, animation: false,
      plugins: { legend: { labels: { filter: i => i.text } } },
      scales: { x: { type: 'linear', title: { display: true, text: 'Time [s]' } }, y: { title: { display: true, text: 'Resistance [Ω]' } } } }
  });
  document.getElementById('modal-series').classList.add('open');
}
function closeSeries() { document.getElementById('modal-series').classList.remove('open'); }

// ---------- WebSocket ----------
function connectWS() {
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
  ws = new WebSocket(`${proto}//${location.host}/ws`);
  ws.onclose = () => {
    document.getElementById('status').innerHTML = '<span class="dot"></span>Reconnecting…';
    setTimeout(connectWS, 1500);
  };
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === 'state') applyState(msg.data);
    else if (msg.type === 'measurement') {
      pushMeasurement(msg.data); updateMetrics(msg.data);
      state.active_ohm = msg.data.range_ohm;
    } else if (msg.type === 'series_start') {
      setBusy(true, msg.sweep ? '⏳ Sweep running…' : '⏳ Measuring…');
    } else if (msg.type === 'series_progress') {
      const stepTxt = msg.step ? `Range ${msg.step}/${msg.steps} (${rangeLabel(msg.range_ohm)}) · ` : '';
      document.getElementById('series-status').textContent =
        `${stepTxt}${msg.pct}% · ${msg.n} points · ${msg.elapsed.toFixed(1)}/${msg.duration.toFixed(1)} s`;
      document.getElementById('series-progress').style.width = msg.pct + '%';
    } else if (msg.type === 'series_done') {
      setBusy(false);
      document.getElementById('series-status').textContent =
        `Done: ${msg.stats.r.n} points · R̄ = ${fmtSI(msg.stats.r.mean, 'Ω', 6)}`;
      document.getElementById('series-progress').style.width = '0%';
      showSeriesResult(msg); refreshState();
      if (msg.validation) loadValidation();
    } else if (msg.type === 'sweep_step') {
      loadValidation();
    } else if (msg.type === 'sweep_done') {
      setBusy(false);
      document.getElementById('series-progress').style.width = '0%';
      document.getElementById('series-status').textContent =
        (msg.aborted ? 'Sweep aborted' : 'Sweep done') + `: ${msg.results.length} range(s) evaluated`;
      loadValidation(); refreshState();
    } else if (msg.type === 'error') {
      setBusy(false);
      alert(msg.message);
    }
  };
}

initChart();
refreshState().then(() => renderRangeChecks(true)).then(loadProfiles).then(loadValidation).then(connectWS);
</script>
</body>
</html>
"""


# ==========================================
# 10. MAIN
# ==========================================
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
