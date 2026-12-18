"""Exploratory data analysis of the processed hourly solar-wind dataset.

Writes figures to reports/figures/ and tables to reports/tables/, plus
reports/eda_stats.json with the numbers quoted in the EDA summary.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
FIG, TAB = ROOT / "reports" / "figures", ROOT / "reports" / "tables"
FIG.mkdir(parents=True, exist_ok=True)
TAB.mkdir(parents=True, exist_ok=True)

df = pd.read_csv(ROOT / "data" / "processed" / "solar_wind_hourly.csv", index_col="time", parse_dates=True)
P = {"V": ("Solar wind speed", "km/s"), "Np": ("Proton density", "cm$^{-3}$"),
     "Tp": ("Proton temperature", "K"), "B": ("|B|", "nT"), "Bz_gsm": ("$B_z$ (GSM)", "nT"),
     "Dst": ("Dst", "nT")}
C = {"V": "#d9480f", "Np": "#1c7ed6", "Tp": "#c2255c", "B": "#5f3dc4", "Bz_gsm": "#2b8a3e", "Dst": "#212529"}
plt.rcParams.update({"figure.dpi": 110, "savefig.dpi": 150, "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False})
out = {}


def save(fig, name):
    fig.savefig(FIG / f"{name}.png", bbox_inches="tight")
    plt.close(fig)


# 1. Descriptive statistics -------------------------------------------------------------
rows = []
for c in P:
    s = df[c].dropna()
    q = s.quantile([0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99])
    rows.append({"parameter": c, "n": len(s), "mean": s.mean(), "std": s.std(), "min": s.min(),
                 "p1": q[0.01], "p5": q[0.05], "p25": q[0.25], "median": q[0.5], "p75": q[0.75],
                 "p95": q[0.95], "p99": q[0.99], "max": s.max(), "skew": stats.skew(s),
                 "excess_kurtosis": stats.kurtosis(s),
                 "MAD": stats.median_abs_deviation(s, scale="normal")})
desc = pd.DataFrame(rows).set_index("parameter")
desc.round(3).to_csv(TAB / "descriptive_stats.csv")
out["descriptive"] = desc.round(3).to_dict(orient="index")
# skewness after log transform
out["skew_log"] = {c: round(stats.skew(np.log10(df[c].dropna())), 3) for c in ["Np", "Tp", "V", "B"]}

# 2. Overview time series --------------------------------------------------------------
fig, ax = plt.subplots(6, 1, figsize=(13, 12), sharex=True)
for a, c in zip(ax, P):
    a.plot(df.index, df[c], lw=0.4, color=C[c])
    a.plot(df[c].rolling(27 * 24, center=True, min_periods=24 * 10).median(), lw=1.4, color="k", alpha=.7)
    a.set_ylabel(f"{P[c][0]}\n[{P[c][1]}]")
    if c in ("Tp", "Np"):
        a.set_yscale("log")
    if c in ("Bz_gsm",):
        a.axhline(0, color="grey", lw=.6)
ax[-1].axhline(-50, color="r", lw=.6, ls="--")
ax[-1].axhline(-100, color="r", lw=.6, ls=":")
ax[0].set_title("Hourly OMNI solar wind and Kyoto Dst, 2023–2025 (black: 27-day running median)")
ax[-1].xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 4, 7, 10]))
ax[-1].xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
save(fig, "01_overview_timeseries")

# 3. Data coverage --------------------------------------------------------------------
cov = df[list(P)].notna().groupby(df.index.to_period("M")).mean() * 100
fig, a = plt.subplots(figsize=(13, 2.8))
im = a.imshow(cov.T.values, aspect="auto", cmap="RdYlGn", vmin=80, vmax=100)
a.set_yticks(range(len(P)), [P[c][0] for c in P])
a.set_xticks(range(0, len(cov), 3), [str(p) for p in cov.index[::3]], rotation=45, ha="right")
fig.colorbar(im, ax=a, label="% hours with data")
a.set_title("Monthly data coverage after cleaning")
save(fig, "02_data_coverage")
out["coverage_min_month"] = {c: [str(cov[c].idxmin()), round(cov[c].min(), 1)] for c in P}

# 4. Distributions ---------------------------------------------------------------------
fig, ax = plt.subplots(2, 3, figsize=(13, 7))
for a, c in zip(ax.flat, P):
    s = df[c].dropna()
    logx = c in ("Np", "Tp")
    bins = np.logspace(np.log10(s.min()), np.log10(s.max()), 80) if logx else 80
    a.hist(s, bins=bins, color=C[c], alpha=.8, density=True)
    if logx:
        a.set_xscale("log")
    for qv, ls in [(s.median(), "-"), (s.quantile(.01), ":"), (s.quantile(.99), ":")]:
        a.axvline(qv, color="k", lw=.8, ls=ls)
    a.set_title(f"{P[c][0]}  (skew {stats.skew(np.log10(s) if logx else s):.2f}{' in log' if logx else ''})")
    a.set_xlabel(P[c][1])
fig.suptitle("Distributions (solid: median, dotted: 1st / 99th percentile)")
fig.tight_layout()
save(fig, "03_distributions")

# Q-Q plots against normal (raw vs log) for skewed parameters
fig, ax = plt.subplots(1, 4, figsize=(14, 3.4))
for a, (c, lg) in zip(ax, [("Np", False), ("Np", True), ("Tp", False), ("Tp", True)]):
    s = df[c].dropna()
    s = np.log10(s) if lg else s
    stats.probplot((s - s.mean()) / s.std(), dist="norm", plot=a)
    a.get_lines()[0].set(markersize=1.5, color=C[c])
    a.set_title(f"{'log10 ' if lg else ''}{c}  Q-Q vs normal")
fig.tight_layout()
save(fig, "04_qq_plots")

# 5. Correlations ----------------------------------------------------------------------
cols = ["V", "Np", "Tp", "B", "Bz_gsm", "Pdyn", "VBs", "Dst"]
corr = df[cols].corr(method="spearman")
corr.round(3).to_csv(TAB / "spearman_correlation.csv")
fig, a = plt.subplots(figsize=(7, 6))
im = a.imshow(corr, cmap="RdBu_r", vmin=-1, vmax=1)
a.set_xticks(range(len(cols)), cols, rotation=45)
a.set_yticks(range(len(cols)), cols)
for i in range(len(cols)):
    for j in range(len(cols)):
        a.text(j, i, f"{corr.iloc[i, j]:.2f}", ha="center", va="center", fontsize=8,
               color="w" if abs(corr.iloc[i, j]) > .5 else "k")
fig.colorbar(im, ax=a, label="Spearman ρ")
a.set_title("Spearman correlation between parameters")
save(fig, "05_correlation_matrix")
out["spearman"] = corr.round(3).to_dict()

# 6. Physical relationships ------------------------------------------------------------
fig, ax = plt.subplots(1, 3, figsize=(15, 4.4))
a = ax[0]
a.hexbin(df["V"], df["Tp"], gridsize=70, yscale="log", bins="log", cmap="magma_r", mincnt=1)
v = np.linspace(250, 900, 200)
texp = np.where(v < 500, (0.031 * v - 5.1) ** 2, 0.51 * v - 142) * 1e3
a.plot(v, texp, "c-", lw=2, label="Lopez (1987) $T_{exp}$")
a.plot(v, 0.5 * texp, "c--", lw=1.2, label="0.5 $T_{exp}$ (ICME-like)")
a.set(xlabel="V [km/s]", ylabel="Tp [K]", title="Speed–temperature relation")
a.legend(fontsize=8)
a = ax[1]
a.hexbin(df["V"], df["Np"], gridsize=70, yscale="log", bins="log", cmap="viridis_r", mincnt=1)
a.set(xlabel="V [km/s]", ylabel="Np [cm$^{-3}$]", title="Fast wind is tenuous: V vs Np")
a = ax[2]
lag3 = df["Dst"].shift(-3)  # Dst responds with a few-hour delay
a.hexbin(df["VBs"], lag3, gridsize=60, bins="log", cmap="Blues", mincnt=1)
a.set(xlabel="V·Bs [mV/m]", ylabel="Dst 3 h later [nT]", title="Southward driving vs Dst")
fig.tight_layout()
save(fig, "06_physical_relationships")
out["frac_Tratio_below_0.5_pct"] = round((df["Tratio"] < 0.5).mean() * 100, 2)

# Dst response lag: correlation of Dst(t+lag) with V*Bs(t)
lags = range(0, 13)
lagcorr = {L: df["VBs"].corr(df["Dst"].shift(-L), method="spearman") for L in lags}
out["dst_vbs_lag_corr"] = {k: round(v, 3) for k, v in lagcorr.items()}
out["dst_vbs_best_lag_h"] = int(min(lagcorr, key=lagcorr.get))

# 7. Recurrence: 27-day solar rotation signature in V -------------------------------------
vd = df["V"].resample("D").mean().interpolate(limit=3)
acf = [vd.autocorr(lag=k) for k in range(0, 61)]
out["V_daily_acf_27d"] = round(acf[27], 3)
out["V_daily_acf_13d"] = round(acf[13], 3)
fig, a = plt.subplots(figsize=(8, 3.2))
a.bar(range(61), acf, color=C["V"])
for k in (27, 54):
    a.axvline(k, color="k", ls="--", lw=.8)
a.set(xlabel="lag [days]", ylabel="autocorrelation", title="Daily-mean speed autocorrelation: 27-day solar rotation peak")
save(fig, "07_speed_autocorrelation_27d")

# 8. Monthly behaviour & storm statistics ---------------------------------------------------
mon = df[["V", "Np", "B", "Dst"]].resample("MS").median()
mon["Dst_min"] = df["Dst"].resample("MS").min()
mon.round(2).to_csv(TAB / "monthly_medians.csv")
fig, ax = plt.subplots(2, 1, figsize=(12, 5), sharex=True)
ax[0].plot(mon.index, mon["V"], "o-", color=C["V"], label="median V")
ax[0].set_ylabel("km/s")
ax0 = ax[0].twinx()
ax0.plot(mon.index, mon["B"], "s-", color=C["B"], label="median |B|")
ax0.set_ylabel("nT")
ax[0].set_title("Monthly medians of V and |B|; monthly minimum Dst")
ax[1].bar(mon.index, mon["Dst_min"], width=20, color=np.where(mon["Dst_min"] <= -100, "#c92a2a", "#868e96"))
ax[1].axhline(-50, color="r", ls="--", lw=.6)
ax[1].set_ylabel("min Dst [nT]")
save(fig, "08_monthly_trends")

storm_lvls = {"weak (≤ -30)": -30, "moderate (≤ -50)": -50, "intense (≤ -100)": -100, "severe (≤ -200)": -200}
out["hours_below_dst"] = {k: int((df["Dst"] <= v).sum()) for k, v in storm_lvls.items()}
# count storms: contiguous runs where Dst <= -50, merging runs closer than 12 h
below = df["Dst"] <= -50
run = (below != below.shift()).cumsum()
ev = df[below].groupby(run[below]).agg(start=("Dst", lambda s: s.index[0]), end=("Dst", lambda s: s.index[-1]),
                                         min_dst=("Dst", "min"))
merged = []
for _, r in ev.iterrows():
    if merged and (r.start - merged[-1]["end"]) <= pd.Timedelta(hours=12):
        merged[-1]["end"] = r.end
        merged[-1]["min_dst"] = min(merged[-1]["min_dst"], r.min_dst)
    else:
        merged.append(r.to_dict())
storms = pd.DataFrame(merged)
storms["time_of_min"] = [df.loc[s:e, "Dst"].idxmin() for s, e in zip(storms.start, storms.end)]
for c in ["V", "B", "Np"]:
    storms[f"max_{c}"] = [df.loc[s - pd.Timedelta(hours=24):e, c].max() for s, e in zip(storms.start, storms.end)]
storms["min_Bz_gsm"] = [df.loc[s - pd.Timedelta(hours=24):e, "Bz_gsm"].min() for s, e in zip(storms.start, storms.end)]
storms.to_csv(TAB / "geomagnetic_storms_dst_le_-50.csv", index=False)
out["n_storms_dst_le_50"] = len(storms)
out["n_storms_dst_le_100"] = int((storms.min_dst <= -100).sum())
out["top5_storms"] = storms.nsmallest(5, "min_dst")[["time_of_min", "min_dst", "max_V", "max_B", "min_Bz_gsm"]] \
    .astype({"time_of_min": str}).round(1).to_dict(orient="records")

# 9. Zoom on the strongest storm --------------------------------------------------------
t0 = storms.loc[storms.min_dst.idxmin(), "time_of_min"]
w = df.loc[t0 - pd.Timedelta(days=3): t0 + pd.Timedelta(days=4)]
fig, ax = plt.subplots(6, 1, figsize=(11, 11), sharex=True)
for a, c in zip(ax, P):
    a.plot(w.index, w[c], color=C[c], lw=1.3)
    a.set_ylabel(f"{P[c][0]}\n[{P[c][1]}]")
    if c == "Tp":
        a.plot(w.index, w["Texp"] * 0.5, "k--", lw=.8, label="0.5 $T_{exp}$")
        a.set_yscale("log")
        a.legend(fontsize=8)
    if c == "Bz_gsm":
        a.axhline(0, color="grey", lw=.6)
ax[0].set_title(f"Strongest storm in period: Dst min {df.loc[t0, 'Dst']:.0f} nT at {t0:%Y-%m-%d %H:%M} UT")
ax[-1].xaxis.set_major_formatter(mdates.DateFormatter("%d %b\n%H:%M"))
save(fig, "09_strongest_storm_zoom")

# 10. Baseline anomaly rates with simple global thresholds (preview of next phase) -------
z = {}
for c in ["V", "logNp", "logTp", "B", "Bz_gsm"]:
    s = df[c]
    rz = (s - s.median()) / stats.median_abs_deviation(s.dropna(), scale="normal")
    z[c] = round((rz.abs() > 3).mean() * 100, 2)
out["pct_hours_robust_z_gt_3"] = z

(ROOT / "reports" / "eda_stats.json").write_text(json.dumps(out, indent=2, default=str))
print(json.dumps(out, indent=2, default=str))
