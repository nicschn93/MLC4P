# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Nicolas Schneider, Jens Meyer
"""
Reproduces the validation numbers of the HardwareX article from the raw data in data/.

  python data/scripts/evaluate.py

Prints
  1. TCO cross-validation: finite-size corrected sheet resistance (mean +/- SD, n = 3) for the four
     device / probe-head combinations, and the deviation from the fully commercial reference.
  2. Zinc-ion battery cathodes: four-wire resistance V/I, thickness-corrected sheet resistance and
     conductivity for the MLC4P-System and the commercial system, plus the scatter within and between series.

Needs only the Python standard library (Python >= 3.8).
The geometry correction functions are copied from software/host/4pt_web_v4.py (version 4.1).
"""
import csv
import glob
import math
import os
import statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.dirname(HERE)
LN2 = math.log(2.0)
C_IDEAL = math.pi / LN2  # 4.5324, infinite thin sheet


# ---------------------------------------------------------------- geometry correction (from 4pt_web_v4.py)
def _log_sinh(x):
    return x + math.log1p(-math.exp(-2.0 * x)) - LN2


def thickness_factor(t_mm, s_mm):
    """Weller: C(t/s) = ln2 / ln(sinh(t/s) / sinh(t/2s)), layer on a non-conducting substrate."""
    x = t_mm / s_mm
    if x < 1e-4:
        return 1.0
    return LN2 / (_log_sinh(x) - _log_sinh(x / 2.0))


def _g_neumann(k, x, xi, a):
    xl, xg = (x, xi) if x <= xi else (xi, x)
    return (math.exp(-k * (xg - xl)) * (1.0 + math.exp(-2.0 * k * xl))
            * (1.0 + math.exp(-2.0 * k * (a - xg))) / (2.0 * k * (1.0 - math.exp(-2.0 * k * a))))


def rect_factor(a_mm, w_mm, s_mm):
    """C = Rs/(V/I) for a rectangle a x w (pin row centred, parallel to a); exact series solution."""
    a, w, s = a_mm / s_mm, w_mm / s_mm, 1.0
    xc = a / 2.0
    x1, x2, x3, x4 = xc - 1.5 * s, xc - 0.5 * s, xc + 0.5 * s, xc + 1.5 * s
    y0 = w / 2.0

    def phi(x):
        v = (1.0 / w) * (-abs(x - x1) / 2.0 + abs(x - x4) / 2.0)
        n = 1
        while True:
            k = n * math.pi / w
            v += (2.0 / w) * math.cos(k * y0) ** 2 * (_g_neumann(k, x, x1, a) - _g_neumann(k, x, x4, a))
            if n > 5 and math.exp(-k * 0.5 * s) < 1e-15:
                break
            n += 1
        return v

    return 1.0 / (phi(x2) - phi(x3))


def ms(values):
    return st.mean(values), (st.stdev(values) if len(values) > 1 else float("nan"))


# ---------------------------------------------------------------- 1. TCO cross-validation
def tco():
    # centred coating 17 mm x 25 mm, pin row parallel to the 25 mm side
    c = {1.5: rect_factor(25.0, 17.0, 1.5), 2.5: rect_factor(25.0, 17.0, 2.5)}
    rows = list(csv.DictReader(open(os.path.join(DATA, "tco_cross_validation", "sheet_resistance_individual.csv"))))
    res = {}
    for r in rows:
        s = float(r["pin_spacing_mm"])
        rs = float(r["Rs_infinite_sheet_Ohm_sq"]) * c[s] / C_IDEAL
        res.setdefault((r["configuration"], r["substrate"]), []).append(rs)
    print("TCO cross-validation, corrected sheet resistance / (Ohm/sq), mean +/- SD (n = 3)")
    print(f"  C(s = 1.5 mm) = {c[1.5]:.4f}, C(s = 2.5 mm) = {c[2.5]:.4f}")
    subs = ["ITO 1", "ITO 2", "FTO 1", "FTO 2"]
    ref = "Dev-commercial / PH-commercial"
    for cfg in sorted({k[0] for k in res}, key=lambda x: (x != ref, x)):
        line = []
        for sb in subs:
            m, sd = ms(res[(cfg, sb)])
            dev = 100 * (m / st.mean(res[(ref, sb)]) - 1)
            line.append(f"{m:6.2f} +/- {sd:4.2f} ({dev:+5.1f} %)")
        print(f"  {cfg:32s} " + " | ".join(line))


# ---------------------------------------------------------------- 2. zinc-ion battery cathodes
SAMPLES = {  # thickness t, length a along the pin row, width w (mm)
    "E1": (3.0, 28.0, 18.0),
    "E2": (1.0, 20.0, 15.0),
    "E3": (2.2, 20.0, 15.0),
}
S_MLC4P, S_COMM = 2.5, 1.5


def zib():
    comm = {}
    for r in csv.DictReader(open(os.path.join(DATA, "zib_cathodes", "commercial", "commercial_readings.csv"))):
        comm.setdefault(r["electrode"], []).append((int(r["placement"]), float(r["V_over_I_Ohm"])))
    print("\nZinc-ion battery cathodes (MLC4P: mean +/- SD of the series means; commercial: of the readings)")
    for e, (t, a, w) in SAMPLES.items():
        files = sorted(glob.glob(os.path.join(DATA, "zib_cathodes", "mlc4p", e, "series_*.csv")))
        means, rsd_in, router = [], [], []
        for f in files:
            pts = [row for row in csv.DictReader(open(f)) if row["Valid"] == "1"]
            r = [float(p["Resistance_Ohm"]) for p in pts]
            m, sd = ms(r)
            means.append(m)
            rsd_in.append(100 * sd / m)
            router += [float(p["R_outer_Ohm"]) for p in pts]
        cl_m, ct_m = rect_factor(a, w, S_MLC4P), thickness_factor(t, S_MLC4P)
        cl_c, ct_c = rect_factor(a, w, S_COMM), thickness_factor(t, S_COMM)
        vi_c = [v for _, v in comm[e]]
        sig_m = [1.0 / (v * cl_m * ct_m * t * 1e-3) for v in means]
        sig_c = [1.0 / (v * cl_c * ct_c * t * 1e-3) for v in vi_c]
        rq_m = [v * cl_m * ct_m for v in means]
        rq_c = [v * cl_c * ct_c for v in vi_c]
        # the commercial readings come in pairs (same placement, read twice): scatter between placements
        pl = {}
        for p, v in comm[e]:
            pl.setdefault(p, []).append(v)
        pl_means = [st.mean(v) for v in pl.values()]
        (mm, sm), (mc, sc) = ms(means), ms(vi_c)
        (sgm, ssm), (sgc, ssc) = ms(sig_m), ms(sig_c)
        (rqm, srm), (rqc, src) = ms(rq_m), ms(rq_c)
        print(f"  {e}: t = {t} mm, {a:.0f} x {w:.0f} mm, t/s = {t / S_MLC4P:.2f} / {t / S_COMM:.2f}")
        print(f"      C_lat = {cl_m:.3f} / {cl_c:.3f}, C_t = {ct_m:.3f} / {ct_c:.3f}   (MLC4P / commercial)")
        print(f"      V/I       MLC4P {mm:.3f} +/- {sm:.3f} Ohm ({len(means)} series)   commercial {mc:.3f} +/- {sc:.3f} Ohm ({len(vi_c)} readings)")
        print(f"      R_sq      MLC4P {rqm:.2f} +/- {srm:.2f}   commercial {rqc:.2f} +/- {src:.2f} Ohm/sq   ({100 * (rqm / rqc - 1):+.1f} %)")
        print(f"      sigma     MLC4P {sgm:.1f} +/- {ssm:.1f}   commercial {sgc:.1f} +/- {ssc:.1f} S/m   ({100 * (sgm / sgc - 1):+.1f} %)")
        print(f"      RSD within series {st.mean(rsd_in):.2f} %, between series {100 * sm / mm:.1f} %;"
              f" commercial: readings {100 * sc / mc:.1f} %, placements {100 * st.stdev(pl_means) / st.mean(pl_means):.1f} % (n = {len(pl_means)})")
        print(f"      R_ext - R  {min(router):.0f}-{max(router):.0f} Ohm")


if __name__ == "__main__":
    tco()
    zib()
