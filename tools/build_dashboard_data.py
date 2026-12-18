"""Write the compact CSV files that the web dashboard (Solar wind anomaly explorer) loads.

Reads data/processed and results/, writes dashboard/data/*.csv. Run after interpret.py.
"""
import json
import os

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "dashboard", "data")
os.makedirs(OUT, exist_ok=True)
P = lambda *a: os.path.join(ROOT, *a)

METHODS = ["S1", "S2", "IF", "LOF", "EE"]
BITS = {"S1": 1, "S2": 2, "IF": 4, "LOF": 8, "EE": 16, "consensus": 32}
LABELS = {
    "S1": "Global z-score (S1)",
    "S2": "Rolling 27-day z-score (S2)",
    "IF": "Isolation Forest",
    "LOF": "Local Outlier Factor",
    "EE": "Elliptic Envelope",
    "consensus": "Consensus (S2 and any ML)",
}
FAMILY = {"S1": "Statistical", "S2": "Statistical", "IF": "ML", "LOF": "ML", "EE": "ML", "consensus": "Combined"}

# hourly series with flags at each method's best setting, packed into one bitmask
sw = pd.read_csv(P("data", "processed", "solar_wind_hourly.csv"), index_col="time", parse_dates=True)
fl = pd.read_csv(P("results", "hourly_flags.csv"), index_col="time", parse_dates=True)
mask = sum(fl[f"{m}_best"].fillna(False).astype(bool).astype(int) * BITS[m] for m in METHODS)
mask = mask + fl["consensus"].fillna(False).astype(bool).astype(int) * BITS["consensus"]
h = pd.DataFrame({
    "time": sw.index.strftime("%Y-%m-%dT%H"),
    "V": sw["V"].round(0),
    "Np": sw["Np"].round(1),
    "Tp": sw["Tp"].round(-2),
    "B": sw["B"].round(1),
    "Bz": sw["Bz_gsm"].round(1),
    "Dst": sw["Dst"].round(0),
    "flags": mask.reindex(sw.index).fillna(0).astype(int).values,
})
for c in ["V", "Tp", "Dst"]:
    h[c] = h[c].astype("Int64")
h.to_csv(os.path.join(OUT, "hourly.csv"), index=False)

# interval catalogues (best setting); class only exists for consensus and IF
cols = ["method", "start", "end", "duration_h", "V_max", "Np_max", "B_max", "Bz_min", "Dst_min", "class", "shock", "storm_level"]
frames = []
for m, f in [("consensus", "classified_consensus.csv"), ("IF", "classified_IF.csv")] + [
        (m, f"intervals_{m}.csv") for m in ["S1", "S2", "LOF", "EE"]]:
    d = pd.read_csv(P("results", f))
    d["method"] = m
    for c in cols:
        if c not in d:
            d[c] = pd.NA
    # same levels as src/interpret.py, for every method
    d["storm_level"] = d["Dst_min"].map(lambda x: "severe" if x <= -200 else "intense" if x <= -100 else
                                        "moderate" if x <= -50 else "weak" if x <= -30 else "quiet")
    frames.append(d[cols])
iv = pd.concat(frames, ignore_index=True)
iv["start"] = pd.to_datetime(iv["start"]).dt.strftime("%Y-%m-%dT%H")
iv["end"] = pd.to_datetime(iv["end"]).dt.strftime("%Y-%m-%dT%H")
iv["id"] = iv["method"] + "-" + iv["start"]
iv["shock"] = iv["shock"].map({True: "yes", False: "no", "True": "yes", "False": "no"}).fillna("")
iv = iv[["id"] + cols]
iv.to_csv(os.path.join(OUT, "intervals.csv"), index=False, float_format="%.4g")

# ICME catalogue
ic = pd.read_csv(P("data", "processed", "icme_catalogue.csv"))
for c in ["disturbance", "icme_start", "icme_end"]:
    ic[c] = pd.to_datetime(ic[c]).dt.strftime("%Y-%m-%dT%H")
ic["magnetic_cloud"] = ic["MC"].map({2.0: "yes", 1.0: "partial", 0.0: "no"}).fillna("")
ic[["disturbance", "icme_start", "icme_end", "magnetic_cloud", "Dst"]].to_csv(
    os.path.join(OUT, "icme.csv"), index=False, float_format="%.4g")

# per-method metrics: equal flag rate, and each method's best setting
mt = json.load(open(P("results", "metrics.json")))
rows = []
for m in METHODS + ["consensus"]:
    eq = mt["default_metrics"].get(m) if m != "consensus" else mt["consensus"]
    best = mt["best_settings"].get(m, {})
    rows.append({
        "method": m, "label": LABELS[m], "family": FAMILY[m],
        "eq_icme_recall": eq["ICME recall"], "eq_storm_recall": eq["storm recall"], "eq_hour_F1": eq["hour F1"],
        "best_setting": best.get("setting", "S2 K=5 and any ML"),
        "best_flagged": best.get("flagged", mt["consensus"]["pct_hours"] / 100),
        "best_event_F1": best.get("event F1"),
        "best_icme_recall": best.get("ICME recall", eq["ICME recall"]),
        "best_match": best.get("intervals matching ICME", eq["intervals matching ICME"]),
        "best_intense_recall": best.get("intense storm recall", eq["intense storm recall"]),
    })
pd.DataFrame(rows).to_csv(os.path.join(OUT, "methods.csv"), index=False, float_format="%.4g")

sw_ = pd.read_csv(P("results", "sensitivity_sweep.csv"))
sw_[["method", "setting", "flagged", "event F1", "ICME recall", "intervals matching ICME", "intense storm recall"]].rename(
    columns={"event F1": "event_F1", "ICME recall": "icme_recall", "intervals matching ICME": "match",
             "intense storm recall": "intense_recall"}).to_csv(os.path.join(OUT, "sweep.csv"), index=False, float_format="%.4g")

st = pd.read_csv(P("results", "storms_with_drivers.csv"))
st["t_min"] = pd.to_datetime(st["t_min"]).dt.strftime("%Y-%m-%dT%H")
st[["t_min", "Dst_min", "driver", "level"]].to_csv(os.path.join(OUT, "storms.csv"), index=False)

for f in sorted(os.listdir(OUT)):
    print(f, os.path.getsize(os.path.join(OUT, f)), "bytes")
