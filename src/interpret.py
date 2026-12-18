"""Physical interpretation of anomalous intervals and their geomagnetic effect.

Input : results/consensus_intervals.csv (final catalogue) and results/intervals_IF.csv (best single model),
        data/processed/solar_wind_hourly.csv, data/processed/icme_catalogue.csv
Output: results/classified_<name>.csv, results/shocks.csv, results/interpretation.json,
        results/figures/15-19_*.png

Classification (priority order; each interval gets one class plus a shock tag)
  ICME ejecta   >= 50% of the interval inside a Richardson & Cane ICME body (icme_start..icme_end)
  ICME sheath   otherwise overlapping the disturbance..icme_start window (shock-compressed sheath)
  Shock/sheath (uncatalogued)  not in the catalogue, contains a detected shock, and is not a recurrent
                (27-day) stream -> most likely an ICME/sheath missing from the catalogue
  SIR/HSS      not ICME; within [start-24h, end+24h] speed rises >= 100 km/s to >= 450 km/s, with the
                density maximum before the speed maximum (compression at the stream interface), and the
                plasma not ICME-cool (Tp/Texp < 0.5 in < 30% of hours)
  Other         none of the above (slow-wind density structures, sector boundary / HCS crossings, ...)
  shock tag     an automatically detected fast-forward shock within [start-3h, end]
Geoeffectiveness: Dst minimum from start to end+6 h (as in the detection notebook);
  weak <= -30, moderate <= -50, intense <= -100, severe <= -200 nT (Gonzalez et al. 1994 style levels).
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
RES, FIG = ROOT / "results", ROOT / "results" / "figures"
FIG.mkdir(parents=True, exist_ok=True)
H = pd.Timedelta(hours=1)
plt.rcParams.update({"figure.dpi": 110, "savefig.dpi": 140, "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False})

df = pd.read_csv(ROOT / "data/processed/solar_wind_hourly.csv", index_col="time", parse_dates=True)
icme = pd.read_csv(ROOT / "data/processed/icme_catalogue.csv", parse_dates=["disturbance", "icme_start", "icme_end"])
icme["dist"] = icme.disturbance.fillna(icme.icme_start)
out = {}

# ---------------------------------------------------------------------------------------------
# 1. Shock detection on hourly data: compare 3 h upstream mean with 3 h downstream mean
#    Fast-forward shock: V, Np, |B| and Tp all jump up. Thresholds follow common database criteria
#    (e.g. IPShocks / Kilpua et al. 2015: dV >= 20 km/s, N and B ratios >= 1.2, T ratio >= 1/1.1),
#    with dV raised to 40 km/s because hourly averages smooth the jump.
# ---------------------------------------------------------------------------------------------
up = df[["V", "Np", "B", "Tp"]].rolling(3).mean().shift(1)          # hours t-3..t-1
dn = df[["V", "Np", "B", "Tp"]][::-1].rolling(3).mean()[::-1]        # hours t..t+2
cand = ((dn.V - up.V) >= 40) & (dn.Np / up.Np >= 1.2) & (dn.B / up.B >= 1.2) & (dn.Tp / up.Tp >= 1.1)
strength = (dn.B / up.B).where(cand)
shocks = []
for t in strength.dropna().index:                                     # keep strongest per 12 h
    if shocks and t - shocks[-1]["time"] <= 12 * H:
        if strength[t] > shocks[-1]["B_ratio"]:
            shocks[-1].update(time=t, B_ratio=strength[t])
        continue
    shocks.append({"time": t, "B_ratio": strength[t]})
shocks = pd.DataFrame(shocks)
for c, lab in [("V", "dV"), ("Np", "N_ratio"), ("Tp", "T_ratio")]:
    shocks[lab] = [(dn[c][t] - up[c][t]) if c == "V" else dn[c][t] / up[c][t] for t in shocks.time]
shocks.to_csv(RES / "shocks.csv", index=False, float_format="%.3g")
# validation: R&C disturbance times with a stated speed jump are mostly shock arrivals
dist_with_jump = icme[icme.dV >= 40]
hit = [((shocks.time - t).abs() <= 3 * H).any() for t in dist_with_jump.disturbance]
out["shocks"] = {"n_detected": len(shocks),
                 "RC_disturbances_with_dV>=40": len(dist_with_jump),
                 "of_which_detected_within_3h_pct": round(100 * np.mean(hit), 1)}


# ---------------------------------------------------------------------------------------------
# 2. Classify intervals
# ---------------------------------------------------------------------------------------------
def frac_inside(s, e, a, b):
    """fraction of hours of [s, e] inside [a, b]"""
    lo, hi = max(s, a), min(e, b)
    return max(((hi - lo) / H) + 1, 0) / (((e - s) / H) + 1)


def classify(row):
    s, e = row.start, row.end
    body = max((frac_inside(s, e, r.icme_start, r.icme_end) for r in icme.itertuples()), default=0)
    ov = icme[(icme.dist <= e) & (s <= icme.icme_end)]
    shock = bool(((shocks.time >= s - 3 * H) & (shocks.time <= e)).any())
    mc = ""
    if len(ov):
        r = ov.iloc[0]
        mc = {2: "MC", 1: "MC-like", 0: "ejecta"}.get(int(r.MC) if pd.notna(r.MC) else -1, "")
    if body >= 0.5:
        return "ICME ejecta", shock, mc
    if len(ov):
        sheath = frac_inside(s, e, ov.iloc[0].dist, ov.iloc[0].icme_start)
        return ("ICME sheath" if sheath > 0 else "ICME ejecta"), shock, mc
    # a shock that is not part of a recurrent stream: most likely an ICME (sheath) missing from the catalogue
    if shock and not recurrence(row):
        return "Shock/sheath (uncatalogued)", shock, ""
    w = df.loc[s - 24 * H: e + 24 * H]
    v = w.V.dropna()
    if len(v) > 6:
        tmax = v.idxmax()
        vmin_before = v.loc[:tmax].min()
        nmax_t = w.Np.loc[: tmax].idxmax() if w.Np.loc[:tmax].notna().any() else tmax
        cool = (df.loc[s:e, "Tratio"] < 0.5).mean()
        if v.max() >= 450 and v.max() - vmin_before >= 100 and nmax_t <= tmax and cool < 0.3:
            return "SIR/HSS", shock, ""
    return "Other", shock, ""


def recurrence(row, days=27, r_min=0.7, mad_max=60):
    """Recurrent stream: the 4-day speed profile around the interval matches the profile one solar
    rotation (27 d +- 36 h) earlier or later in shape (r >= r_min) AND level (mean |dV| <= mad_max km/s),
    and reaches >= 450 km/s."""
    seg = df.V.loc[row.start - 48 * H: row.start + 48 * H]
    if seg.max() < 450 or seg.notna().sum() < 48:
        return False
    for sgn in (-1, 1):
        for d in range(-36, 37, 6):
            shift = sgn * pd.Timedelta(days=days) + d * H
            other = df.V.reindex(seg.index + shift).values
            ok = ~np.isnan(other) & seg.notna().values
            if ok.sum() < 48:
                continue
            a, b = seg.values[ok], other[ok]
            if np.corrcoef(a, b)[0, 1] >= r_min and np.mean(np.abs(a - b)) <= mad_max:
                return True
    return False


def storm_level(d):
    return ("severe" if d <= -200 else "intense" if d <= -100 else "moderate" if d <= -50
            else "weak" if d <= -30 else "quiet")


def enrich(iv):
    iv = iv.copy()
    iv[["start", "end"]] = iv[["start", "end"]].apply(pd.to_datetime)
    cls = iv.apply(classify, axis=1, result_type="expand")
    iv["class"], iv["shock"], iv["icme_type"] = cls[0], cls[1], cls[2]
    iv["recurrent_27d"] = iv.apply(recurrence, axis=1)
    iv["storm_level"] = iv.Dst_min.apply(storm_level)
    iv["geoeffective"] = iv.Dst_min <= -50
    # southward driving inside the interval
    iv["Bs_hours"] = [(df.loc[s:e, "Bz_gsm"] < -5).sum() for s, e in zip(iv.start, iv.end)]
    iv["VBs_max"] = [df.loc[s:e, "VBs"].max() for s, e in zip(iv.start, iv.end)]
    iv["VBs_int"] = [df.loc[s:e, "VBs"].sum() for s, e in zip(iv.start, iv.end)]   # mV/m * h
    return iv


cats = {"consensus": pd.read_csv(RES / "consensus_intervals.csv"),
        "IF": pd.read_csv(RES / "intervals_IF.csv")}
cl = {k: enrich(v) for k, v in cats.items()}
for k, v in cl.items():
    v.to_csv(RES / f"classified_{k}.csv", index=False, float_format="%.4g")

ORDER = ["ICME sheath", "ICME ejecta", "Shock/sheath (uncatalogued)", "SIR/HSS", "Other"]
for k, v in cl.items():
    g = v.groupby("class")
    tbl = pd.DataFrame({"n": g.size(), "share_%": g.size() / len(v) * 100,
                        "geoeffective_%": g.geoeffective.mean() * 100,
                        "intense_%": g.Dst_min.apply(lambda d: (d <= -100).mean() * 100),
                        "median_Dst_min": g.Dst_min.median(), "median_duration_h": g.duration_h.median(),
                        "median_V_max": g.V_max.median(), "median_B_max": g.B_max.median(),
                        "median_Bz_min": g.Bz_min.median(), "with_shock_%": g.shock.mean() * 100,
                        "recurrent_%": g.recurrent_27d.mean() * 100}).reindex(ORDER).round(1)
    out[f"classes_{k}"] = tbl.to_dict(orient="index")
    out[f"n_{k}"] = len(v)
    out[f"geoeffective_{k}_%"] = round(v.geoeffective.mean() * 100, 1)
    print(f"\n== {k}: {len(v)} intervals ==\n{tbl.to_string()}")

# ---------------------------------------------------------------------------------------------
# 3. What drives Dst? (consensus + IF combined, de-duplicated by IF catalogue which is larger)
# ---------------------------------------------------------------------------------------------
v = cl["IF"].dropna(subset=["Dst_min"])
drivers = {}
for c in ["Bz_min", "VBs_max", "VBs_int", "B_max", "V_max", "Np_max", "Pdyn_max", "Bs_hours", "duration_h"]:
    rho, p = stats.spearmanr(v[c], v.Dst_min, nan_policy="omit")
    drivers[c] = {"spearman_rho": round(rho, 3), "p": float(f"{p:.2g}")}
out["dst_drivers_IF_intervals"] = drivers
# simple linear fit: Dst_min vs VBs_max
ok = v[["VBs_max", "Dst_min"]].dropna()
fit = stats.linregress(ok.VBs_max, ok.Dst_min)
out["fit_Dstmin_vs_VBsmax"] = {"slope_nT_per_mVm": round(fit.slope, 2), "intercept": round(fit.intercept, 1),
                               "r2": round(fit.rvalue ** 2, 3)}
# Bz threshold for geoeffectiveness
for thr in [-5, -10, -15]:
    sel = v.Bz_min <= thr
    out.setdefault("geoeff_given_Bzmin", {})[f"Bz_min<={thr}"] = {
        "n": int(sel.sum()), "geoeffective_%": round(v[sel].geoeffective.mean() * 100, 1),
        "not_given_%": round(v[~sel].geoeffective.mean() * 100, 1)}

# ---------------------------------------------------------------------------------------------
# 4. Storms: which drivers, and were they detected?
# ---------------------------------------------------------------------------------------------
below = df.Dst <= -50
run = (below != below.shift()).cumsum()
ev = [(g.index[0], g.index[-1]) for _, g in df[below].groupby(run[below])]
st = []
for s, e in ev:
    if st and s - st[-1][1] <= 12 * H:
        st[-1] = (st[-1][0], e)
    else:
        st.append((s, e))
storms = pd.DataFrame([{"t_min": df.Dst[s:e].idxmin(), "Dst_min": df.Dst[s:e].min()} for s, e in st])


def storm_driver(t):
    """Driver: the catalogued ICME containing the Dst minimum (sheath or ejecta, 6 h response allowed);
    otherwise the class of the detected interval in the 24 h before the minimum; otherwise unclassified."""
    found = "none"
    for k in ("consensus", "IF"):
        m = cl[k][(cl[k].start <= t) & (cl[k].end >= t - 24 * H)]
        if len(m):
            found, cls_det = k, m.sort_values("Dst_min").iloc[0]["class"]
            break
    ic = icme[(icme.dist <= t) & (icme.icme_end + 6 * H >= t)]
    if len(ic):
        # the driving region is where V*Bs peaked in the 6 h before the Dst minimum (Dst lags by ~2 h)
        drive = df.VBs.loc[t - 6 * H: t]
        t_drive = drive.idxmax() if drive.notna().any() and drive.max() > 0 else t
        return ("ICME sheath" if t_drive < ic.iloc[0].icme_start else "ICME ejecta"), found
    if found != "none":
        return cls_det, found
    return "no anomaly detected", found


sd = storms.t_min.apply(storm_driver)
storms["driver"], storms["found_by"] = [d[0] for d in sd], [d[1] for d in sd]
storms["has_shock_24h"] = [((shocks.time <= t) & (shocks.time >= t - 24 * H)).any() for t in storms.t_min]
storms["level"] = storms.Dst_min.apply(storm_level)
storms.to_csv(RES / "storms_with_drivers.csv", index=False)
out["storm_drivers"] = storms.groupby(["level", "driver"]).size().unstack(fill_value=0).to_dict(orient="index")
out["storm_found_by"] = storms.found_by.value_counts().to_dict()

# ---------------------------------------------------------------------------------------------
# 5. Figures
# ---------------------------------------------------------------------------------------------
COL = {"ICME sheath": "#e8590c", "ICME ejecta": "#c92a2a", "Shock/sheath (uncatalogued)": "#e64980",
       "SIR/HSS": "#1971c2", "Other": "#868e96"}
c = cl["consensus"]

fig, ax = plt.subplots(1, 2, figsize=(12, 4))
cnt = c["class"].value_counts().reindex(ORDER).fillna(0)
ax[0].barh(ORDER, cnt, color=[COL[k] for k in ORDER])
for i, n in enumerate(cnt):
    ax[0].text(n + .3, i, int(n), va="center")
ax[0].invert_yaxis(); ax[0].set_title(f"Consensus intervals by origin (n = {len(c)})")
lv = ["quiet", "weak", "moderate", "intense", "severe"]
tab = pd.crosstab(c["class"], c.storm_level).reindex(index=ORDER, columns=lv).fillna(0)
left = np.zeros(len(ORDER))
for l, colr in zip(lv, ["#dee2e6", "#ffd43b", "#fd7e14", "#e03131", "#5c0000"]):
    ax[1].barh(ORDER, tab[l], left=left, color=colr, label=l); left += tab[l].values
ax[1].invert_yaxis(); ax[1].legend(title="Dst level", fontsize=8); ax[1].set_title("Geomagnetic response by origin")
fig.tight_layout(); fig.savefig(FIG / "15_classes_and_geoeffectiveness.png", bbox_inches="tight"); plt.close(fig)

v = cl["IF"]
fig, ax = plt.subplots(1, 3, figsize=(15, 4.2))
for k in ORDER:
    m = v["class"] == k
    ax[0].scatter(v.Bz_min[m], v.Dst_min[m], s=16 + v.duration_h[m], color=COL[k], label=k, alpha=.75)
    ax[1].scatter(v.VBs_max[m], v.Dst_min[m], s=20, color=COL[k], alpha=.75)
    ax[2].scatter(v.V_max[m], v.B_max[m], s=20, color=COL[k], alpha=.75)
xx = np.linspace(0, ok.VBs_max.max(), 50)
ax[1].plot(xx, fit.intercept + fit.slope * xx, "k--", lw=1, label=f"fit r² = {fit.rvalue**2:.2f}")
for a in ax[:2]:
    a.axhline(-50, color="r", lw=.6, ls="--"); a.axhline(-100, color="r", lw=.6, ls=":")
ax[0].set(xlabel="min Bz GSM [nT]", ylabel="Dst min [nT]", title="Southward Bz controls storm strength")
ax[1].set(xlabel="max V·Bs [mV/m]", ylabel="Dst min [nT]", title="Dawn-dusk electric field vs Dst")
ax[2].set(xlabel="max V [km/s]", ylabel="max |B| [nT]", title="Interval extremes by origin")
ax[0].legend(fontsize=8); ax[1].legend(fontsize=8)
fig.tight_layout(); fig.savefig(FIG / "16_dst_drivers.png", bbox_inches="tight"); plt.close(fig)

# superposed epoch analysis around interval starts per class (IF catalogue)
fig, ax = plt.subplots(5, 1, figsize=(9, 11), sharex=True)
lags = np.arange(-24, 73)
for k in ORDER:
    starts = v.loc[v["class"] == k, "start"]
    if len(starts) < 3:
        continue
    for a, p in zip(ax, ["V", "Np", "B", "Bz_gsm", "Dst"]):
        M = np.array([df[p].reindex(t + lags * H).values for t in starts])
        a.plot(lags, np.nanmedian(M, axis=0), color=COL[k], lw=1.8, label=f"{k} (n={len(starts)})")
for a, p in zip(ax, ["V [km/s]", "Np [cm⁻³]", "|B| [nT]", "Bz GSM [nT]", "Dst [nT]"]):
    a.set_ylabel(p); a.axvline(0, color="k", lw=.6)
ax[0].legend(fontsize=8); ax[-1].set_xlabel("hours from interval start")
ax[0].set_title("Superposed epoch (median) around anomaly start, Isolation Forest intervals")
fig.tight_layout(); fig.savefig(FIG / "17_superposed_epoch.png", bbox_inches="tight"); plt.close(fig)

# storm drivers bar
fig, a = plt.subplots(figsize=(9, 3.6))
sdt = pd.crosstab(storms.level, storms.driver).reindex(["moderate", "intense", "severe"]).fillna(0)
left = np.zeros(len(sdt))
pal = {**COL, "no anomaly detected": "#ced4da"}
for d in [x for x in list(COL) + ["no anomaly detected"] if x in sdt]:
    a.barh(sdt.index, sdt[d], left=left, color=pal[d], label=d); left += sdt[d].values
a.legend(fontsize=8, ncol=3); a.set_xlabel("number of storms")
a.set_title(f"Drivers of the {len(storms)} Dst ≤ −50 nT storms (from detected intervals)")
fig.tight_layout(); fig.savefig(FIG / "18_storm_drivers.png", bbox_inches="tight"); plt.close(fig)

(RES / "interpretation.json").write_text(json.dumps(out, indent=2, default=str))
print(json.dumps({k: out[k] for k in ["shocks", "dst_drivers_IF_intervals", "fit_Dstmin_vs_VBsmax",
                                      "geoeff_given_Bzmin", "storm_drivers", "storm_found_by"]}, indent=1, default=str))
