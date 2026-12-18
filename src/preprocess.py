"""Build the processed hourly solar-wind + Dst dataset.

Steps
1. Read OMNI hourly CSVs (AMDA HAPI), replace fill values (-1e31) with NaN, drop duplicate hours.
2. Convert Bz (and By) from GSE to GSM (src/coords.py), validated against ACE real-time GSM data.
3. Read hourly Dst from the WDC Kyoto files (fixed-width WDC format).
4. Physical range checks: values outside plausible solar-wind limits are set to NaN.
5. Fill short gaps (<= 3 h) by linear interpolation and flag them; longer gaps stay NaN.
6. Derived quantities: log10 Np, log10 Tp, expected temperature (Lopez 1987) and Tp/Texp,
   V*Bs (rectified dawn-dusk electric field proxy).
Outputs: data/processed/solar_wind_hourly.csv and data/processed/quality_report.json
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from coords import gse_to_gsm

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data" / "raw", ROOT / "data" / "processed"
START, END = "2023-01-01 00:00", "2025-12-31 23:00"

OMNI_COLS = ["time", "B", "Bx_gse", "By_gse", "Bz_gse", "Np", "Tp", "V",
             "Pdyn", "Ey", "beta", "MA", "Kp10", "Dst_omni"]
# plausible physical limits for hourly averages at L1
LIMITS = {"V": (200, 1500), "Np": (0.05, 150), "Tp": (5e2, 5e6), "B": (0.1, 100),
          "Bz_gsm": (-100, 100), "Dst": (-1000, 200)}
MAX_GAP_H = 3


def read_omni():
    files = sorted((RAW / "omni").glob("omni_hour_*.csv"))
    df = pd.concat(pd.read_csv(f, header=None, names=OMNI_COLS) for f in files)
    df["time"] = pd.to_datetime(df["time"], utc=True).dt.tz_localize(None)
    df = df.drop_duplicates("time").set_index("time").sort_index()
    return df.mask(df <= -1e30)


def read_kyoto_dst():
    rows = []
    for f in sorted((RAW / "dst").glob("dst*.txt")):
        for line in f.read_text().splitlines():
            if not line.startswith("DST"):
                continue
            yy, mm, dd = int(line[3:5]), int(line[5:7]), int(line[8:10])
            century = int(line[14:16]) if line[14:16].strip() else 20
            base = int(line[16:20])
            day = pd.Timestamp(century * 100 + yy, mm, dd)
            for h in range(24):
                v = int(line[20 + 4 * h: 24 + 4 * h])
                rows.append((day + pd.Timedelta(hours=h), np.nan if v == 9999 else base * 100 + v))
    # WDC hour h covers h-1..h UT ending at h; Kyoto's 1st value is hour 01 (00-01 UT).
    # OMNI also labels the hour by its start, so value index h -> start time h.
    return pd.Series(dict(rows), name="Dst").sort_index()


def read_ace():
    frames = []
    for f in sorted((RAW / "ace").glob("*_ace_mag_1h.txt")):
        d = pd.read_csv(f, sep=r"\s+", comment="#", header=None,
                        names=["y", "m", "d", "hhmm", "mjd", "sod", "S", "Bx", "By", "Bz", "Bt", "lat", "lon"])
        frames.append(d)
    d = pd.concat(frames)
    d = d[d["S"] == 0]
    t = pd.to_datetime(dict(year=d.y, month=d.m, day=d.d, hour=d.hhmm // 100))
    return pd.Series(d["Bz"].values, index=t, name="Bz_ace_gsm").mask(lambda s: s < -999)


def lopez_texp(v):
    """Expected proton temperature (K) for a given speed, Lopez (1987)."""
    v = np.asarray(v, float)
    return np.where(v < 500, (0.031 * v - 5.1) ** 2, 0.51 * v - 142) * 1e3


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    report = {}
    df = read_omni().loc[START:END]
    full = pd.date_range(START, END, freq="h")
    df = df.reindex(full)
    df.index.name = "time"

    # --- GSE -> GSM
    df["By_gsm"], df["Bz_gsm"] = gse_to_gsm(df["By_gse"], df["Bz_gse"], df.index)

    # validation against ACE GSM (ACE sits at L1, ~1 h upstream of OMNI's bow-shock time)
    ace = read_ace().reindex(full)
    val = {}
    for lag in range(0, 3):
        a = ace.shift(lag)
        val[lag] = {"r_gsm": round(df["Bz_gsm"].corr(a), 4), "r_gse": round(df["Bz_gse"].corr(a), 4),
                    "mae_gsm": round((df["Bz_gsm"] - a).abs().mean(), 3),
                    "mae_gse": round((df["Bz_gse"] - a).abs().mean(), 3)}
    report["bz_gsm_validation_vs_ACE"] = val

    # --- Dst from Kyoto
    dst = read_kyoto_dst().reindex(full)
    df["Dst"] = dst.values
    report["dst_kyoto_vs_omni"] = {
        "r": round(df["Dst"].corr(df["Dst_omni"]), 4),
        "mean_abs_diff_nT": round((df["Dst"] - df["Dst_omni"]).abs().mean(), 3)}

    core = ["V", "Np", "Tp", "B", "Bz_gsm", "Dst"]
    report["rows"] = len(df)
    report["missing_raw_pct"] = {c: round(df[c].isna().mean() * 100, 2) for c in core}

    # --- range checks
    removed = {}
    for c, (lo, hi) in LIMITS.items():
        bad = df[c].notna() & ~df[c].between(lo, hi)
        removed[c] = int(bad.sum())
        df.loc[bad, c] = np.nan
    df.loc[df["Bz_gsm"].isna(), ["By_gsm"]] = np.nan
    report["out_of_range_removed"] = removed

    # --- short-gap interpolation
    for c in core + ["By_gsm", "Pdyn"]:
        isna = df[c].isna()
        run_id = (isna != isna.shift()).cumsum()
        run_len = isna.groupby(run_id).transform("sum")
        fillable = isna & (run_len <= MAX_GAP_H)
        interp = df[c].interpolate(method="time", limit_area="inside")
        df.loc[fillable, c] = interp[fillable]
        df[f"{c}_filled"] = fillable
    report["filled_short_gaps"] = {c: int(df[f"{c}_filled"].sum()) for c in core}
    report["missing_after_pct"] = {c: round(df[c].isna().mean() * 100, 2) for c in core}
    report["complete_rows_pct"] = round(df[core].notna().all(axis=1).mean() * 100, 2)

    # --- derived
    df["logNp"] = np.log10(df["Np"])
    df["logTp"] = np.log10(df["Tp"])
    df["Texp"] = lopez_texp(df["V"])
    df["Tratio"] = df["Tp"] / df["Texp"]
    df["VBs"] = df["V"] * (-df["Bz_gsm"]).clip(lower=0) * 1e-3   # mV/m
    df["Kp"] = df["Kp10"] / 10

    keep = ["V", "Np", "Tp", "B", "Bz_gsm", "By_gsm", "Bx_gse", "By_gse", "Bz_gse", "Pdyn", "Ey",
            "beta", "MA", "Kp", "Dst", "Dst_omni", "logNp", "logTp", "Texp", "Tratio", "VBs"] + \
           [f"{c}_filled" for c in core]
    df[keep].to_csv(OUT / "solar_wind_hourly.csv", float_format="%.4g")
    (OUT / "quality_report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
