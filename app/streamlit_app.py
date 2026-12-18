"""Solar wind anomaly explorer (Streamlit).

Run from the project folder:   streamlit run app/streamlit_app.py

Shows hourly OMNI solar wind (2023-2025) with anomalies detected by statistical (S1, S2) and
machine-learning (IF, LOF, EE) methods, the consensus catalogue, their physical classification,
the Dst response, and method comparison metrics. Reads the outputs of the notebook and
src/interpret.py from data/processed and results/.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
METHODS = {"S1": "Global robust z (statistical)", "S2": "Rolling 27-day robust z (statistical)",
           "IF": "Isolation Forest (ML)", "LOF": "Local Outlier Factor (ML)",
           "EE": "Elliptic Envelope (ML)", "consensus": "Consensus (S2 and any ML)"}
MCOL = {"S1": "#4c6ef5", "S2": "#1c7ed6", "IF": "#2b8a3e", "LOF": "#94d82d", "EE": "#7048e8", "consensus": "#e8590c"}
CLASS_COL = {"ICME ejecta": "#c92a2a", "ICME sheath": "#e8590c", "Shock/sheath (uncatalogued)": "#e64980",
             "SIR/HSS": "#1971c2", "Other": "#868e96", "": "#adb5bd"}
PANELS = [("V", "V [km/s]"), ("Np", "Np [cm⁻³]"), ("Tp", "Tp [K]"), ("B", "|B| [nT]"),
          ("Bz_gsm", "Bz GSM [nT]"), ("Dst", "Dst [nT]")]

st.set_page_config(page_title="Solar wind anomaly explorer", layout="wide")


# ------------------------------------------------------------------------------------- data
@st.cache_data
def load():
    sw = pd.read_csv(ROOT / "data/processed/solar_wind_hourly.csv", index_col="time", parse_dates=True)
    fl = pd.read_csv(RES / "hourly_flags.csv", index_col=0, parse_dates=True)
    icme = pd.read_csv(ROOT / "data/processed/icme_catalogue.csv", parse_dates=["disturbance", "icme_start", "icme_end"])
    iv = {}
    for m in ["S1", "S2", "IF", "LOF", "EE"]:
        f = RES / f"intervals_{m}.csv"
        iv[m] = pd.read_csv(f, parse_dates=["start", "end", "Dst_time_min"]) if f.exists() else pd.DataFrame()
    cons = pd.read_csv(RES / "classified_consensus.csv", parse_dates=["start", "end", "Dst_time_min"])
    ifc = RES / "classified_IF.csv"
    if ifc.exists():
        iv["IF"] = pd.read_csv(ifc, parse_dates=["start", "end", "Dst_time_min"])
    iv["consensus"] = cons
    storms = pd.read_csv(RES / "storms_with_drivers.csv", parse_dates=["t_min"]) if (RES / "storms_with_drivers.csv").exists() else pd.DataFrame()
    metrics = json.loads((RES / "metrics.json").read_text())
    interp = json.loads((RES / "interpretation.json").read_text()) if (RES / "interpretation.json").exists() else {}
    return sw, fl, icme, iv, storms, metrics, interp


sw, flags, icme, intervals, storms, metrics, interp = load()


def flag_col(m, setting):
    if m == "consensus":
        return "consensus"
    return f"{m}_{'best' if setting == 'Best (tuned)' else 'default'}"


# ------------------------------------------------------------------------------------- sidebar
st.sidebar.header("Controls")
method = st.sidebar.selectbox("Highlight anomalies from", list(METHODS), index=5, format_func=lambda m: METHODS[m])
setting = st.sidebar.radio("Threshold setting", ["Best (tuned)", "Default (equal flag rate)"],
                           help="Best: each method's setting with the highest event-level F1 against ICMEs. "
                                "Default: all methods flag the same share of hours (≈6.9%).",
                           disabled=method == "consensus")
compare = st.sidebar.multiselect("Comparison strip shows", list(METHODS), default=list(METHODS),
                                 format_func=lambda m: m)
show_icme = st.sidebar.checkbox("Shade catalogued ICMEs (Richardson & Cane)", True)
log_np_tp = st.sidebar.checkbox("Log scale for Np and Tp", True)

tmin, tmax = sw.index.min().to_pydatetime(), sw.index.max().to_pydatetime()
if "window_slider" not in st.session_state:
    st.session_state.window_slider = (pd.Timestamp("2024-05-05").to_pydatetime(), pd.Timestamp("2024-05-20").to_pydatetime())

# ------------------------------------------------------------------------------------- header
st.title("Solar wind anomaly explorer")
st.caption("Hourly OMNI solar wind and Kyoto Dst, 2023–2025. Anomalies from statistical and machine-learning detectors, "
           "grouped into continuous intervals, classified by physical origin and compared with geomagnetic activity.")

cons = intervals["consensus"]
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Consensus intervals", len(cons))
k2.metric("Geoeffective (Dst ≤ −50 nT)", f"{cons.geoeffective.mean()*100:.0f}%")
k3.metric("Best single model: Isolation Forest", "IF",
          f"event F1 {metrics['best_settings']['IF']['event F1']:.2f}", delta_color="off")
k4.metric("Storms (Dst ≤ −50 nT)", metrics.get("n_storms", len(storms)))
k5.metric("Catalogued ICMEs", metrics.get("n_icme", len(icme)))

tab_ts, tab_iv, tab_cmp, tab_phys = st.tabs(["Time series", "Interval catalogue", "Method comparison", "Physical origin and Dst"])

# ------------------------------------------------------------------------------------- time series
with tab_ts:
    top = cons.sort_values("Dst_min").head(20)
    jumps = {f"{r.start:%Y-%m-%d %H:%M} · {r['class']} · Dst {r.Dst_min:.0f} nT":
             (max((r.start - pd.Timedelta(days=3)).to_pydatetime(), tmin), min((r.end + pd.Timedelta(days=3)).to_pydatetime(), tmax))
             for _, r in top.iterrows()}

    def on_jump():
        sel = st.session_state.jump
        if sel in jumps:
            st.session_state.window_slider = jumps[sel]

    c1, c2 = st.columns([3, 2])
    with c2:
        st.selectbox("Jump to a consensus interval (strongest storms first)", ["—"] + list(jumps),
                     key="jump", on_change=on_jump)
    with c1:
        window = st.slider("Time window", min_value=tmin, max_value=tmax, format="YYYY-MM-DD", key="window_slider")

    t0, t1 = pd.Timestamp(window[0]), pd.Timestamp(window[1])
    w = sw.loc[t0:t1]
    fw = flags.loc[t0:t1]
    fc = flag_col(method, setting)
    hot = fw[fc].astype(bool) if fc in fw else pd.Series(False, index=fw.index)

    rows = len(PANELS) + 1
    fig = make_subplots(rows=rows, cols=1, shared_xaxes=True, vertical_spacing=0.012,
                        row_heights=[1] * len(PANELS) + [0.25 + 0.12 * len(compare)])
    for i, (c, lab) in enumerate(PANELS, start=1):
        fig.add_trace(go.Scattergl(x=w.index, y=w[c], mode="lines", line=dict(color="#212529", width=1.1),
                                   name=lab, showlegend=False, hovertemplate="%{x|%Y-%m-%d %H:%M}<br>" + lab + " %{y:.3g}<extra></extra>"),
                      row=i, col=1)
        pts = w[c][hot.reindex(w.index, fill_value=False)]
        fig.add_trace(go.Scattergl(x=pts.index, y=pts, mode="markers", marker=dict(color=MCOL[method], size=5),
                                   name=f"anomalous ({method})", showlegend=i == 1, legendgroup="hot",
                                   hovertemplate="%{x|%Y-%m-%d %H:%M}<br>anomalous " + lab + " %{y:.3g}<extra></extra>"),
                      row=i, col=1)
        fig.update_yaxes(title_text=lab, row=i, col=1, title_font_size=11)
        if c in ("Np", "Tp") and log_np_tp:
            fig.update_yaxes(type="log", row=i, col=1)
        if c == "Bz_gsm":
            fig.add_hline(y=0, line=dict(color="#adb5bd", width=1), row=i, col=1)
        if c == "Dst":
            for y, d in [(-50, "dash"), (-100, "dot")]:
                fig.add_hline(y=y, line=dict(color="#e03131", width=1, dash=d), row=i, col=1)

    # shaded intervals of the selected method (with class colour for classified catalogues)
    ivm = intervals.get(method, pd.DataFrame())
    if method != "consensus" and setting != "Best (tuned)":
        ivm = pd.DataFrame()  # interval tables are for the tuned setting; points still show the default flags
    if len(ivm):
        vis = ivm[(ivm.end >= t0) & (ivm.start <= t1)]
        for _, r in vis.iterrows():
            colr = CLASS_COL.get(r.get("class", ""), MCOL[method])
            fig.add_vrect(x0=r.start, x1=r.end + pd.Timedelta(hours=1), fillcolor=colr, opacity=0.13, line_width=0,
                          row="all", col=1)
    if show_icme:
        for _, r in icme[(icme.icme_end >= t0) & (icme.disturbance.fillna(icme.icme_start) <= t1)].iterrows():
            s = r.disturbance if pd.notna(r.disturbance) else r.icme_start
            fig.add_vrect(x0=s, x1=r.icme_start, fillcolor="#fab005", opacity=0.10, line_width=0, row=len(PANELS), col=1)
            fig.add_vrect(x0=r.icme_start, x1=r.icme_end, fillcolor="#fab005", opacity=0.22, line_width=0,
                          row=len(PANELS), col=1)

    # comparison strip
    for j, m in enumerate(compare):
        col = flag_col(m, setting) if m != "consensus" else "consensus"
        if col not in fw:
            continue
        f = fw[col].astype(bool)
        fig.add_trace(go.Scatter(x=fw.index[f], y=[j] * int(f.sum()), mode="markers",
                                 marker=dict(symbol="line-ns", size=10, line=dict(width=2, color=MCOL[m])),
                                 name=m, showlegend=False, hovertemplate=m + " %{x|%Y-%m-%d %H:%M}<extra></extra>"),
                      row=rows, col=1)
    fig.update_yaxes(tickvals=list(range(len(compare))), ticktext=compare, range=[-0.7, len(compare) - 0.3],
                     row=rows, col=1, title_text="flags", title_font_size=11)
    fig.update_layout(height=170 * len(PANELS) + 60 + 30 * len(compare), margin=dict(l=10, r=10, t=30, b=10),
                      hovermode="x unified", legend=dict(orientation="h", y=1.02, x=0))
    st.plotly_chart(fig, width="stretch")
    st.caption("Coloured dots: hours flagged by the selected method. Coloured bands: its anomalous intervals "
               "(colour = physical class for the consensus and Isolation Forest catalogues). "
               "Yellow in the Dst panel: catalogued ICMEs (light = sheath, darker = ejecta). Bottom strip: flagged hours of each method.")

    # intervals in view
    if len(ivm):
        vis = ivm[(ivm.end >= t0) & (ivm.start <= t1)]
        st.subheader(f"{METHODS[method]}: {len(vis)} interval{'s' if len(vis) != 1 else ''} in this window")
        st.dataframe(vis.drop(columns=[c for c in ["method", "Dst_time_min"] if c in vis]), width="stretch", hide_index=True)

# ------------------------------------------------------------------------------------- interval catalogue
with tab_iv:
    m2 = st.selectbox("Catalogue", list(METHODS), index=5, format_func=lambda m: METHODS[m], key="cat")
    d = intervals[m2].copy()
    if d.empty:
        st.info("No intervals for this method.")
    else:
        f1, f2, f3 = st.columns(3)
        if "class" in d:
            classes = f1.multiselect("Physical class", sorted(d["class"].unique()), default=sorted(d["class"].unique()))
            d = d[d["class"].isin(classes)]
            lv = ["quiet", "weak", "moderate", "intense", "severe"]
            lvls = f2.multiselect("Dst level", lv, default=lv)
            d = d[d.storm_level.isin(lvls)]
        mind = f3.slider("Minimum duration (h)", 3, int(max(intervals[m2].duration_h.max(), 4)), 3)
        d = d[d.duration_h >= mind]
        show = ["start", "end", "duration_h", "class", "shock", "recurrent_27d", "overlapping_icme_start", "V_max", "Np_max",
                "Tp_max", "B_max", "Bz_min", "Pdyn_max", "frac_cool", "Dst_min", "storm_level", "geoeffective"]
        d = d[[c for c in show if c in d]]
        st.write(f"**{len(d)} intervals**: start, end, duration and extreme values of each parameter "
                 "(Dst minimum taken from interval start to 6 h after its end).")
        st.dataframe(d, width="stretch", hide_index=True,
                     column_config={"start": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm"),
                                    "end": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm"),
                                    "frac_cool": st.column_config.NumberColumn("Tp/Texp<0.5 share", format="%.2f"),
                                    "Tp_max": st.column_config.NumberColumn(format="%.3g")})
        st.download_button("Download this table (CSV)", d.to_csv(index=False).encode(), f"intervals_{m2}.csv", "text/csv")

# ------------------------------------------------------------------------------------- method comparison
with tab_cmp:
    st.subheader("Statistical vs machine-learning detection")
    st.write("Validated against 75 Richardson & Cane ICMEs (shock to ICME end) and 94 storms with Dst ≤ −50 nT. "
             "“Intervals matching ICME” is a lower bound on precision: SIR/HSS anomalies are real but count as misses.")
    which = st.radio("Settings", ["Default (equal flag rate)", "Best (tuned)"], horizontal=True, key="cmpset")
    if which.startswith("Default"):
        mt = pd.DataFrame(metrics["default_metrics"]).T
        mt = mt.join(pd.DataFrame(metrics["default_summary"]).T[["intervals", "median duration h"]])
    else:
        mt = pd.DataFrame(metrics["best_settings"]).T
    pct = [c for c in mt.columns if c not in ("setting", "intervals", "median duration h", "event F1")]
    show = mt.copy()
    for c in pct:
        show[c] = pd.to_numeric(show[c]) * 100
    st.dataframe(show.round(3), width="stretch")

    bars = ["ICME recall", "intervals matching ICME", "storm recall", "intense storm recall"]
    figm = go.Figure()
    for b in bars:
        figm.add_bar(x=show.index, y=show[b], name=b)
    figm.update_layout(barmode="group", height=360, yaxis_title="%", margin=dict(l=10, r=10, t=20, b=10),
                       legend=dict(orientation="h", y=1.1))
    st.plotly_chart(figm, width="stretch")

    sw_path = RES / "sensitivity_sweep.csv"
    if sw_path.exists():
        sweep = pd.read_csv(sw_path)
        figs = go.Figure()
        for m, g in sweep.groupby("method"):
            figs.add_trace(go.Scatter(x=g["intervals matching ICME"] * 100, y=g["ICME recall"] * 100, mode="lines+markers",
                                      name=m, line=dict(color=MCOL[m]), text=g.setting,
                                      hovertemplate=m + " %{text}<br>match %{x:.0f}%<br>recall %{y:.0f}%<extra></extra>"))
        figs.update_layout(height=380, xaxis_title="intervals matching an ICME (%)", yaxis_title="ICMEs detected (%)",
                           title="Sensitivity sweep: precision–recall trade-off", margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(figs, width="stretch")

    # agreement
    cols = [f"{m}_default" for m in ["S1", "S2", "IF", "LOF", "EE"]]
    F = flags[cols].astype(bool)
    J = np.array([[(F[a] & F[b]).sum() / max((F[a] | F[b]).sum(), 1) for b in cols] for a in cols])
    lab = [c.split("_")[0] for c in cols]
    figj = go.Figure(go.Heatmap(z=J, x=lab, y=lab, colorscale="Viridis", zmin=0, zmax=1, text=np.round(J, 2),
                                texttemplate="%{text}", colorbar=dict(title="Jaccard")))
    figj.update_layout(height=380, title="Overlap of flagged hours (default settings)", margin=dict(l=10, r=10, t=40, b=10))
    st.plotly_chart(figj, width="stretch")

# ------------------------------------------------------------------------------------- physics
with tab_phys:
    st.subheader("Physical origin of anomalies and their geomagnetic effect")
    src = st.radio("Catalogue", ["consensus", "IF"], horizontal=True, format_func=lambda m: METHODS[m], key="physsrc")
    d = intervals[src]
    order = ["ICME ejecta", "ICME sheath", "Shock/sheath (uncatalogued)", "SIR/HSS", "Other"]
    tbl = d.groupby("class").agg(n=("start", "size"), geoeffective=("geoeffective", "mean"),
                                 median_Dst_min=("Dst_min", "median"), median_Bz_min=("Bz_min", "median"),
                                 median_V_max=("V_max", "median"), with_shock=("shock", "mean"),
                                 recurrent=("recurrent_27d", "mean")).reindex(order).dropna(how="all")
    for c in ["geoeffective", "with_shock", "recurrent"]:
        tbl[c] = (tbl[c] * 100).round(0)
    c1, c2 = st.columns([1, 1])
    c1.dataframe(tbl.round(1), width="stretch")
    lv = ["quiet", "weak", "moderate", "intense", "severe"]
    ct = pd.crosstab(d["class"], d.storm_level).reindex(index=[o for o in order if o in d["class"].values], columns=lv).fillna(0)
    figc = go.Figure()
    for l, colr in zip(lv, ["#dee2e6", "#ffd43b", "#fd7e14", "#e03131", "#5c0000"]):
        figc.add_bar(y=ct.index, x=ct[l], name=l, orientation="h", marker_color=colr)
    figc.update_layout(barmode="stack", height=300, margin=dict(l=10, r=10, t=20, b=10), legend_title="Dst level")
    c2.plotly_chart(figc, width="stretch")

    figd = go.Figure()
    for k in order:
        s = d[d["class"] == k]
        if len(s):
            figd.add_trace(go.Scatter(x=s.Bz_min, y=s.Dst_min, mode="markers", name=k,
                                      marker=dict(color=CLASS_COL[k], size=8 + s.duration_h.clip(upper=40) / 3, opacity=.8),
                                      text=s.start.dt.strftime("%Y-%m-%d %H:%M"),
                                      hovertemplate="%{text}<br>Bz min %{x:.1f} nT<br>Dst min %{y:.0f} nT<extra>" + k + "</extra>"))
    for y, dsh in [(-50, "dash"), (-100, "dot")]:
        figd.add_hline(y=y, line=dict(color="#e03131", width=1, dash=dsh))
    figd.update_layout(height=420, xaxis_title="minimum Bz GSM in interval [nT]", yaxis_title="Dst minimum [nT]",
                       title="Southward Bz sets storm strength (marker size = duration)", margin=dict(l=10, r=10, t=40, b=10))
    st.plotly_chart(figd, width="stretch")
    if interp:
        f = interp.get("fit_Dstmin_vs_VBsmax", {})
        st.write(f"Across Isolation Forest intervals, Dst minimum ≈ {f.get('intercept')} {f.get('slope_nT_per_mVm'):+} × peak V·Bs "
                 f"(r² = {f.get('r2')}). Intervals with Bz ≤ −10 nT are geoeffective "
                 f"{interp['geoeff_given_Bzmin']['Bz_min<=-10']['geoeffective_%']:.0f}% of the time.")

    if len(storms):
        st.subheader("What drove each storm?")
        lvl = ["moderate", "intense", "severe"]
        sd = pd.crosstab(storms.level, storms.driver).reindex(lvl).fillna(0)
        figs = go.Figure()
        for dname in sd.columns:
            figs.add_bar(y=sd.index, x=sd[dname], name=dname, orientation="h",
                         marker_color=CLASS_COL.get(dname, "#ced4da"))
        figs.update_layout(barmode="stack", height=280, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(figs, width="stretch")
        st.dataframe(storms.sort_values("Dst_min"), width="stretch", hide_index=True)

st.sidebar.markdown("---")
st.sidebar.caption("Data: NASA OMNI2 hourly (via CDPP/AMDA), WDC Kyoto Dst (provisional), "
                   "Richardson & Cane ICME catalogue. Bz converted GSE→GSM (Hapgood 1992).")
