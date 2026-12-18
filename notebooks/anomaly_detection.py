# %% [markdown]
# # Solar wind anomaly detection: statistical vs machine learning
#
# **Project:** Detection of unusual variations in solar wind conditions (2023–2025, hourly OMNI + Kyoto Dst).
#
# This notebook covers phases 4–5 of the plan:
# 1. **Statistical detection**, per parameter: global robust z-score, and a rolling 27-day robust z-score.
# 2. **Machine learning detection**, multivariate and unsupervised: Isolation Forest, Local Outlier Factor, and robust-covariance (Mahalanobis) Elliptic Envelope.
# 3. **Anomalous intervals:** flagged hours merged into continuous intervals, with their properties.
# 4. **Comparison and validation** against the Richardson & Cane ICME catalogue and geomagnetic storms (Dst ≤ −50 nT), a sensitivity sweep, and a consensus catalogue.
#
# **Running in Google Colab:** run the first code cell and upload `solar_wind_hourly.csv` and `icme_catalogue.csv`
# (or the single `colab_bundle.zip`). Then use *Runtime → Run all*. The last cell zips everything in `results/` and downloads it.
# Unzip it into the project folder.

# %%
import os, sys, json, zipfile
IN_COLAB = "google.colab" in sys.modules
NEEDED = ["solar_wind_hourly.csv", "icme_catalogue.csv"]

if os.path.exists("colab_bundle.zip"):
    zipfile.ZipFile("colab_bundle.zip").extractall(".")
if IN_COLAB and not all(os.path.exists(f) for f in NEEDED):
    from google.colab import files
    print("Upload solar_wind_hourly.csv and icme_catalogue.csv (or colab_bundle.zip)")
    files.upload()
    if os.path.exists("colab_bundle.zip"):
        zipfile.ZipFile("colab_bundle.zip").extractall(".")
# run locally from notebooks/: fall back to the project's data/processed folder
DATA_DIR = "." if all(os.path.exists(f) for f in NEEDED) else os.path.join("..", "data", "processed")
OUT = "results"
os.makedirs(os.path.join(OUT, "figures"), exist_ok=True)
print("data from:", os.path.abspath(DATA_DIR))

# %%
import numpy as np
import pandas as pd
import matplotlib
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from scipy import stats
import sklearn
from sklearn.preprocessing import RobustScaler
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.covariance import EllipticEnvelope

plt.rcParams.update({"figure.dpi": 100, "savefig.dpi": 140, "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False})
print("scikit-learn", sklearn.__version__, "| pandas", pd.__version__)
SEED = 0

# %% [markdown]
# ## 1. Load data
# `solar_wind_hourly.csv` is the cleaned hourly dataset from `src/preprocess.py`. It holds V, Np, Tp, |B|, B_z (GSM), Dst,
# log Np, log Tp, the Lopez expected temperature ratio Tp/Texp, and V·Bs. Gaps of 3 h or less are interpolated, and longer gaps are NaN.

# %%
df = pd.read_csv(os.path.join(DATA_DIR, "solar_wind_hourly.csv"), index_col="time", parse_dates=True)
icme = pd.read_csv(os.path.join(DATA_DIR, "icme_catalogue.csv"),
                   parse_dates=["disturbance", "icme_start", "icme_end"])
df["logTratio"] = np.log10(df["Tratio"])
df["dV3"] = df["V"] - df["V"].shift(3)      # 3-hour speed jump (shocks / stream interfaces)
df["dB3"] = df["B"] - df["B"].shift(3)      # 3-hour field jump
print(df.shape, df.index.min(), "→", df.index.max())
print(len(icme), "ICMEs in catalogue")

# the five project parameters, on the scale used for detection (log for the skewed Np, Tp)
PARAMS = {"V": "V", "Np": "logNp", "Tp": "logTp", "B": "B", "Bz": "Bz_gsm"}

# %% [markdown]
# ## 2. Statistical detection (per parameter)
#
# The EDA showed heavy tails (Np kurtosis 21, Tp kurtosis 98) and an upward drift in V and Tp through 2025. So:
# * **Robust statistics** are used: the median and the MAD scaled by 1.4826. A mean and standard deviation would themselves be inflated by the storms we want to find.
# * Np and Tp are taken in **log10**, which made them nearly symmetric (skew ≈ −0.1).
# * **S1, global robust z:** z = (x − median) / MAD over the whole 3 years. It is simple, but it is biased by the solar-cycle trend.
# * **S2, rolling robust z:** the same statistic against a **centred 27-day** (one solar rotation) rolling median and MAD. This removes the slow trend,
#   so "unusual" means unusual for the current solar-wind regime.
#
# An hour is anomalous if **any** parameter has |z| > K. The default K = 3.5 is the common robust-outlier cut (Iglewicz & Hoaglin).

# %%
K = 3.5
WIN = 27 * 24

def robust_z_global(s):
    med = s.median()
    mad = stats.median_abs_deviation(s.dropna(), scale="normal")
    return (s - med) / mad

def robust_z_rolling(s, win=WIN):
    med = s.rolling(win, center=True, min_periods=win // 3).median()
    mad = (s - med).abs().rolling(win, center=True, min_periods=win // 3).median() * 1.4826
    return (s - med) / mad

zg = pd.DataFrame({p: robust_z_global(df[c]) for p, c in PARAMS.items()})
zr = pd.DataFrame({p: robust_z_rolling(df[c]) for p, c in PARAMS.items()})

def stat_flags(z, k=K):
    f = z.abs() > k
    return f.any(axis=1) & z.notna().any(axis=1), f

S1, S1_par = stat_flags(zg)
S2, S2_par = stat_flags(zr)
rates = pd.DataFrame({"S1 global": S1_par.mean() * 100, "S2 rolling 27d": S2_par.mean() * 100}).round(2)
rates.loc["any parameter"] = [S1.mean() * 100, S2.mean() * 100]
print(f"% of hours flagged (|z| > {K})")
print(rates.round(2))

# %% [markdown]
# ## 3. Machine learning detection (multivariate, unsupervised)
#
# **Why unsupervised.** There are no hour-by-hour labels of "anomalous" solar wind. Event catalogues such as Richardson & Cane cover only ICMEs,
# their boundaries are subjective, and they leave out SIRs/HSSs and other unusual wind. A supervised classifier would learn
# the catalogue's selection rules, not "unusual". So unsupervised models score how atypical each hour is, and the catalogues are kept
# **only for validation**.
#
# **Features (8):** V, log Np, log Tp, |B|, B_z, log(Tp/Texp), and the 3-hour changes ΔV and Δ|B|.
# * log(Tp/Texp) adds the classic ICME signature: plasma much cooler than expected for its speed.
# * ΔV and Δ|B| add the sudden jumps at shocks and stream interfaces, which a single hour's value cannot show.
#
# Features are scaled with **RobustScaler** (median / IQR), so storm hours do not dominate the scaling.
#
# **Models.** They detect anomalies in three different ways:
# | Model | Idea | Why it is included |
# |---|---|---|
# | Isolation Forest | Anomalies are isolated by few random splits | Fast, has no distance or shape assumptions, handles mixed scales and non-Gaussian tails, and is the standard tabular baseline |
# | Local Outlier Factor | Local density compared with that of the neighbours | Finds points in sparse regions even if they are not globally extreme |
# | Elliptic Envelope (MCD) | Robust Mahalanobis distance from a Gaussian core | A multivariate statistical baseline that tests whether the ML models add anything beyond correlated z-scores |
#
# **Contamination.** Each model gives a continuous anomaly score. A contamination *c* just flags the top *c* fraction of hours by that score,
# which is what scikit-learn's `contamination` does internally. So the models are fitted once and thresholded at any *c*.
# For a like-for-like comparison, the default *c* equals the fraction of hours flagged by the rolling statistical method S2.
# A sensitivity sweep follows in section 6.

# %%
FEATURES = ["V", "logNp", "logTp", "B", "Bz_gsm", "logTratio", "dV3", "dB3"]
X = df[FEATURES].dropna()
Xs = RobustScaler().fit_transform(X)
CONT = float(np.clip(S2.mean(), 0.02, 0.10))
print(f"{len(X)} complete hours of {len(df)}; default contamination = {CONT:.3f}")

iso = IsolationForest(n_estimators=300, random_state=SEED).fit(Xs)
lof = LocalOutlierFactor(n_neighbors=50).fit(Xs)
ee = EllipticEnvelope(support_fraction=0.8, random_state=SEED).fit(Xs)
ml_scores = pd.DataFrame({"IF": -iso.score_samples(Xs),            # higher = more anomalous
                          "LOF": -lof.negative_outlier_factor_,
                          "EE": ee.mahalanobis(Xs)}, index=X.index).reindex(df.index)

def ml_flags_at(c):
    return pd.DataFrame({m: ml_scores[m] > ml_scores[m].quantile(1 - c) for m in ml_scores})

ml_flags = ml_flags_at(CONT)
print((ml_flags.mean() * 100).round(2))

# %% [markdown]
# ## 4. From flagged hours to anomalous intervals
#
# Isolated flagged hours are mostly noise. Real structures (ICMEs, SIRs) last many hours and their signatures switch on and off.
# Each method's hourly flags are therefore:
# 1. **closed**: gaps of 2 h or less between flagged hours are bridged,
# 2. **filtered**: intervals shorter than 3 h are dropped.
#
# For each interval we record its start, end, duration, the extremes of each parameter, the fraction of hours with Tp/Texp < 0.5,
# the largest 3-hour speed jump, and the **minimum Dst from the start to 6 h after the end** (to allow for the Dst response delay; the EDA found the best V·Bs→Dst lag is 2 h).

# %%
MAX_GAP, MIN_LEN, DST_LAG = 2, 3, 6

def to_intervals(flag, max_gap=MAX_GAP, min_len=MIN_LEN):
    """Flagged hours -> list of (start, end); gaps <= max_gap hours are bridged, spans < min_len hours dropped."""
    idx = np.flatnonzero(flag.fillna(False).astype(bool).values)
    if len(idx) == 0:
        return []
    brk = np.flatnonzero(np.diff(idx) > max_gap + 1)
    starts, ends = np.r_[idx[0], idx[brk + 1]], np.r_[idx[brk], idx[-1]]
    t = flag.index
    return [(t[s], t[e]) for s, e in zip(starts, ends) if e - s + 1 >= min_len]

def describe(segs, method):
    rows = []
    for s, e in segs:
        w = df.loc[s:e]
        dst_w = df.loc[s:e + pd.Timedelta(hours=DST_LAG), "Dst"]
        rows.append({"method": method, "start": s, "end": e, "duration_h": int((e - s) / pd.Timedelta(hours=1)) + 1,
                     "V_max": w.V.max(), "Np_max": w.Np.max(), "Tp_max": w.Tp.max(), "B_max": w.B.max(),
                     "Bz_min": w.Bz_gsm.min(), "Pdyn_max": w.Pdyn.max(), "dV3_max": w.dV3.max(),
                     "frac_cool": (w.Tratio < 0.5).mean(), "Dst_min": dst_w.min(),
                     "Dst_time_min": dst_w.idxmin() if dst_w.notna().any() else pd.NaT})
    return pd.DataFrame(rows)

hourly = pd.DataFrame({"S1": S1, "S2": S2}).join(ml_flags)
METHODS = list(hourly.columns)
intervals = {m: describe(to_intervals(hourly[m]), m) for m in METHODS}
summary = pd.DataFrame({m: {"flagged hours %": hourly[m].mean() * 100,
                            "intervals": len(iv),
                            "median duration h": iv.duration_h.median(),
                            "geoeffective (Dst ≤ −50) %": (iv.Dst_min <= -50).mean() * 100}
                        for m, iv in intervals.items()}).T.round(1)
summary

# %% [markdown]
# ## 5. Validation against reference events
#
# Two independent references are used. Neither is a perfect "truth":
# * **ICMEs (Richardson & Cane).** The reference window runs from the disturbance (shock) arrival to the ICME end, so it includes the sheath.
#   ICMEs are only part of all unusual wind: SIR/HSS intervals are real anomalies but count as "false positives" here, so **precision is a lower bound**.
# * **Geomagnetic storms.** Dst ≤ −50 nT, with runs less than 12 h apart merged. A storm counts as detected if a detected interval overlaps the 24 h before Dst minimum.
#
# Metrics:
# * hour-level precision, recall and F1 against the ICME windows,
# * event-level ICME recall (an ICME overlapped by at least one interval),
# * the fraction of intervals that match an ICME,
# * storm recall,
# * the fraction of intervals that are geoeffective.

# %%
ref = pd.Series(False, index=df.index)
for _, r in icme.iterrows():
    s = r.disturbance if pd.notna(r.disturbance) else r.icme_start
    ref.loc[s.floor("h"): r.icme_end] = True

def storm_list(thr=-50, merge_h=12):
    below = df.Dst <= thr
    run = (below != below.shift()).cumsum()
    ev = [(g.index[0], g.index[-1]) for _, g in df[below].groupby(run[below])]
    merged = []
    for s, e in ev:
        if merged and s - merged[-1][1] <= pd.Timedelta(hours=merge_h):
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))
    return pd.DataFrame([{"start": s, "end": e, "t_min": df.Dst[s:e].idxmin(), "Dst_min": df.Dst[s:e].min()}
                         for s, e in merged])

storms = storm_list()
print(len(storms), "storms with Dst ≤ −50 nT,", (storms.Dst_min <= -100).sum(), "intense")

def overlaps(a_s, a_e, b_s, b_e):
    return (a_s <= b_e) & (b_s <= a_e)

def evaluate(flag, iv):
    tp = (flag & ref).sum(); fp = (flag & ~ref).sum(); fn = (~flag & ref).sum()
    prec = tp / max(tp + fp, 1); rec = tp / max(tp + fn, 1)
    ic_s = icme.disturbance.fillna(icme.icme_start).values; ic_e = icme.icme_end.values
    if len(iv):
        hit_icme = [overlaps(iv.start.values, iv.end.values, s, e).any() for s, e in zip(ic_s, ic_e)]
        iv_match = [overlaps(s, e, ic_s, ic_e).any() for s, e in zip(iv.start.values, iv.end.values)]
        hit_storm = [overlaps(iv.start.values, iv.end.values, (t - pd.Timedelta(hours=24)).to_datetime64(), t.to_datetime64()).any()
                     for t in storms.t_min]
    else:
        hit_icme, iv_match, hit_storm = [False], [False], [False]
    st = np.array(hit_storm)
    return {"hour precision": prec, "hour recall": rec, "hour F1": 2 * prec * rec / max(prec + rec, 1e-9),
            "ICME recall": np.mean(hit_icme), "intervals matching ICME": np.mean(iv_match),
            "storm recall": st.mean(), "intense storm recall": st[storms.Dst_min.values <= -100].mean(),
            "geoeffective intervals": (iv.Dst_min <= -50).mean() if len(iv) else 0}

metrics = pd.DataFrame({m: evaluate(hourly[m], intervals[m]) for m in METHODS}).T
print(f"reference: ICME windows cover {ref.mean()*100:.1f}% of hours")
(metrics * 100).round(1)

# %% [markdown]
# ### How much do the methods agree?
# The table shows the Jaccard overlap of flagged hours: |A ∩ B| / |A ∪ B|, where 1 means identical. It is followed by the Spearman rank correlation of the continuous anomaly scores.

# %%
jac = pd.DataFrame(index=METHODS, columns=METHODS, dtype=float)
for a in METHODS:
    for b in METHODS:
        jac.loc[a, b] = (hourly[a] & hourly[b]).sum() / max((hourly[a] | hourly[b]).sum(), 1)
score_tbl = ml_scores.copy()
score_tbl["S1"] = zg.abs().max(axis=1)
score_tbl["S2"] = zr.abs().max(axis=1)
score_corr = score_tbl[METHODS].corr(method="spearman")
fig, ax = plt.subplots(1, 2, figsize=(12, 4.6))
for a, m, t in [(ax[0], jac, "Jaccard overlap of flagged hours"), (ax[1], score_corr, "Spearman ρ of anomaly scores")]:
    im = a.imshow(m.values.astype(float), cmap="viridis", vmin=0, vmax=1)
    a.set_xticks(range(len(METHODS)), METHODS); a.set_yticks(range(len(METHODS)), METHODS)
    for i in range(len(METHODS)):
        for j in range(len(METHODS)):
            a.text(j, i, f"{float(m.iloc[i, j]):.2f}", ha="center", va="center", color="w" if float(m.iloc[i, j]) < .6 else "k")
    a.set_title(t)
fig.tight_layout(); fig.savefig(f"{OUT}/figures/10_method_agreement.png", bbox_inches="tight"); plt.show()

# %%
fig, ax = plt.subplots(figsize=(11, 4))
mm = (metrics[["hour F1", "ICME recall", "intervals matching ICME", "storm recall", "intense storm recall", "geoeffective intervals"]] * 100)
mm.plot.bar(ax=ax, width=.8, colormap="tab10")
ax.set_ylabel("%"); ax.set_title("Detection performance against ICMEs and Dst storms"); ax.legend(fontsize=8, ncol=3)
ax.set_xticklabels(mm.index, rotation=0)
fig.savefig(f"{OUT}/figures/11_method_metrics.png", bbox_inches="tight"); plt.show()

# %% [markdown]
# ## 6. Sensitivity and choice of the best model
# The thresholds above are conventions. Here each method is swept over its main knob: K for the statistical methods, and the contamination for the ML models.
# The best setting of each is picked by an **event-level F1** that balances catching ICMEs (ICME recall) against not flagging too much else (intervals matching ICME).
# Storm recall is reported alongside it.

# %%
def event_f1(r):
    p, q = r["intervals matching ICME"], r["ICME recall"]
    return 2 * p * q / max(p + q, 1e-9)

sweep = []
for k in [2.5, 3.0, 3.5, 4.0, 5.0]:
    for name, z in [("S1", zg), ("S2", zr)]:
        f, _ = stat_flags(z, k)
        r = evaluate(f, describe(to_intervals(f), name)); r.update(method=name, setting=f"K={k}", flagged=f.mean())
        sweep.append(r)
for c in [0.02, 0.04, 0.06, 0.08, 0.12]:
    fl = ml_flags_at(c)
    for name in fl:
        r = evaluate(fl[name], describe(to_intervals(fl[name]), name)); r.update(method=name, setting=f"c={c}", flagged=fl[name].mean())
        sweep.append(r)
sweep = pd.DataFrame(sweep)
sweep["event F1"] = sweep.apply(event_f1, axis=1)
best = sweep.loc[sweep.groupby("method")["event F1"].idxmax()].set_index("method")
cols = ["setting", "flagged", "event F1", "ICME recall", "intervals matching ICME", "hour F1", "storm recall", "intense storm recall"]
print("Best setting per method (by event-level F1):")
best[cols].round(3)

# %%
fig, ax = plt.subplots(1, 2, figsize=(12, 4.2))
for m, g in sweep.groupby("method"):
    ax[0].plot(g["flagged"] * 100, g["event F1"], "o-", label=m)
    ax[1].plot(g["intervals matching ICME"] * 100, g["ICME recall"] * 100, "o-", label=m)
ax[0].set(xlabel="% hours flagged", ylabel="event F1", title="Sensitivity: event F1 vs flag rate")
ax[1].set(xlabel="intervals matching an ICME (%)", ylabel="ICMEs detected (%)", title="Precision–recall trade-off (ICME events)")
ax[0].legend()
fig.tight_layout(); fig.savefig(f"{OUT}/figures/12_sensitivity.png", bbox_inches="tight"); plt.show()

# %% [markdown]
# ## 7. Consensus catalogue
# The final catalogue combines the two families. An hour is **consensus-anomalous** if the best statistical method **and** at least one ML model flag it,
# each at its best setting. Agreement between different families is more trustworthy than either alone. The consensus hours are then turned into
# intervals in the same way as before. This catalogue goes into the physical-interpretation phase (ICME / HSS-SIR / shock classification and geoeffectiveness).

# %%
def flags_for(method, setting):
    if method in ("S1", "S2"):
        k = float(setting.split("=")[1]); return stat_flags(zg if method == "S1" else zr, k)[0]
    c = float(setting.split("=")[1]); return ml_flags_at(c)[method]

best_flags = {m: flags_for(m, best.loc[m, "setting"]) for m in best.index}
best_stat = max(["S1", "S2"], key=lambda m: best.loc[m, "event F1"])
ml_any = pd.concat([best_flags[m] for m in ["IF", "LOF", "EE"]], axis=1).any(axis=1)
consensus = best_flags[best_stat] & ml_any
cons_iv = describe(to_intervals(consensus), "consensus")
cons_metrics = evaluate(consensus, cons_iv)
print(f"consensus = {best_stat} AND (IF or LOF or EE): {consensus.mean()*100:.2f}% of hours, {len(cons_iv)} intervals")
pd.Series(cons_metrics).mul(100).round(1)

# %%
# label each consensus interval with the overlapping ICME (if any) for the next phase
ic_s = icme.disturbance.fillna(icme.icme_start); ic_e = icme.icme_end
def match_icme(s, e):
    m = icme[(ic_s <= e) & (s <= ic_e)]
    return "" if m.empty else "; ".join(m.icme_start.dt.strftime("%Y-%m-%d %H:%M"))
cons_iv["overlapping_icme_start"] = [match_icme(s, e) for s, e in zip(cons_iv.start, cons_iv.end)]
cons_iv["geoeffective"] = cons_iv.Dst_min <= -50
cons_iv.sort_values("Dst_min").head(15).round(2)

# %% [markdown]
# ## 8. Visual check: May 2024 (Gannon storm) and October 2024

# %%
def plot_window(t0, t1, fname):
    w = df.loc[t0:t1]
    fig, ax = plt.subplots(6, 1, figsize=(12, 11), sharex=True, gridspec_kw={"height_ratios": [1, 1, 1, 1, 1, 1.3]})
    for a, (c, lab) in zip(ax, [("V", "V [km/s]"), ("Np", "Np [cm⁻³]"), ("B", "|B| [nT]"), ("Bz_gsm", "Bz GSM [nT]"), ("Dst", "Dst [nT]")]):
        a.plot(w.index, w[c], lw=1.1, color="k"); a.set_ylabel(lab)
        for _, r in icme.iterrows():
            s = r.disturbance if pd.notna(r.disturbance) else r.icme_start
            if s <= w.index[-1] and r.icme_end >= w.index[0]:
                a.axvspan(max(s, w.index[0]), min(r.icme_end, w.index[-1]), color="gold", alpha=.25, lw=0)
    rows = METHODS + ["consensus"]
    allf = hourly.copy(); allf["consensus"] = consensus
    for i, m in enumerate(rows):
        f = allf.loc[t0:t1, m]
        ax[-1].fill_between(f.index, i, i + 0.8 * f.astype(float), step="post", color=plt.cm.tab10(i))
    ax[-1].set_yticks(np.arange(len(rows)) + .4, rows); ax[-1].set_ylim(0, len(rows))
    ax[0].set_title("Detected anomalies by method (bottom) — shaded: ICME incl. sheath (Richardson & Cane)")
    ax[-1].xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    fig.tight_layout(); fig.savefig(f"{OUT}/figures/{fname}", bbox_inches="tight"); plt.show()

plot_window("2024-05-05", "2024-05-20", "13_window_may2024.png")
plot_window("2024-10-01", "2024-10-20", "14_window_oct2024.png")

# %% [markdown]
# ## 9. Save results
# Files written to `results/`:
# * `hourly_flags.csv`: flags of every method at default and best settings, the consensus flag, and anomaly scores
# * `intervals_<method>.csv`: the interval catalogue per method at its best setting
# * `consensus_intervals.csv`: the final anomalous-interval catalogue
# * `metrics.json`: default metrics, the sweep, and the best settings
# * `figures/*.png`

# %%
hf = hourly.add_suffix("_default")
for m, f in best_flags.items():
    hf[f"{m}_best"] = f
hf["consensus"] = consensus
hf = hf.join(score_tbl.add_prefix("score_"))
hf.to_csv(f"{OUT}/hourly_flags.csv", float_format="%.4g")
for m, f in best_flags.items():
    describe(to_intervals(f), m).to_csv(f"{OUT}/intervals_{m}.csv", index=False, float_format="%.4g")
cons_iv.to_csv(f"{OUT}/consensus_intervals.csv", index=False, float_format="%.4g")
sweep.to_csv(f"{OUT}/sensitivity_sweep.csv", index=False, float_format="%.4g")
json.dump({"default_contamination": CONT, "K_default": K,
           "default_metrics": metrics.round(4).to_dict(orient="index"),
           "default_summary": summary.round(2).to_dict(orient="index"),
           "best_settings": best[cols].round(4).to_dict(orient="index"),
           "best_stat_method": best_stat,
           "consensus": {k: round(float(v), 4) for k, v in cons_metrics.items()} | {"n_intervals": len(cons_iv), "pct_hours": round(consensus.mean() * 100, 3)},
           "n_storms": len(storms), "n_icme": len(icme), "sklearn": sklearn.__version__},
          open(f"{OUT}/metrics.json", "w"), indent=2, default=str)
print(sorted(os.listdir(OUT)))

if IN_COLAB:
    import shutil
    shutil.make_archive("results", "zip", OUT)
    from google.colab import files
    files.download("results.zip")
