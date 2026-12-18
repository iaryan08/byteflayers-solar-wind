# Solar wind anomaly detection

Detection of unusual solar wind conditions in hourly OMNI data (2023–2025) using statistical and unsupervised
machine-learning methods. Each anomalous interval is traced to its physical origin (ICME sheath, ICME ejecta,
stream interaction region, shock) and its geomagnetic impact is measured with the Dst index.

**Team byteFlayers** · Indian Institute of Technology Roorkee

**Live dashboard:** https://byteflayers-solar-wind.aryan811182.workers.dev

| | |
|---|---|
| Period | 1 Jan 2023 – 31 Dec 2025, 26,304 hourly samples |
| Parameters | V_sw, N_p, T_p, \|B\|, B_z (GSM) |
| References | 75 Richardson & Cane ICMEs, 94 storms with Dst ≤ −50 nT |
| Best single detector | Isolation Forest (c = 0.04): event F1 0.58, ICME recall 64%, intense-storm recall 92% |
| Final catalogue | 50 consensus intervals (1.9% of hours), 60% followed by a storm |
| Key physical result | Intervals with B_z ≤ −10 nT were followed by a storm 94% of the time, against 39% for the rest; all 5 severe storms (Dst ≤ −200 nT) came from ICME ejecta |

---

## Pipeline

```
 OMNI hourly ─┐
 Kyoto Dst  ──┼─► preprocess ─► EDA ─► detection (5 methods) ─► intervals ─► validation ─► interpretation ─► dashboard
 R&C ICMEs ───┘    (GSE→GSM,           S1, S2, IF, LOF, EE       merge       ICME / storm    class, shock,     site/
                    cleaning)          + consensus               gaps        recall, F1      Dst, drivers
```

### 1. Data (`src/download_data.py`, `src/preprocess.py`)

| Source | Content | Access |
|---|---|---|
| NASA OMNI (hourly, 1 AU) | V, N_p, T_p, \|B\|, B_x,y,z (GSE) | AMDA HAPI mirror |
| WDC Kyoto | Dst (provisional / real-time) | WDC Kyoto web service |
| ACE (GSM) | B_z GSM, used only to validate the rotation | AMDA HAPI |
| Richardson & Cane | ICME list: disturbance, ICME start/end, magnetic cloud flag | Caltech ACE Science Center (`src/fetch_icme_catalogue.py`) |

Preprocessing:

- OMNI fill values (9999.9 etc.) → NaN; physical range checks.
- **GSE → GSM** rotation of B (`src/coords.py`, Hapgood 1992), checked against ACE GSM.
- Gaps of ≤ 3 h are linearly interpolated; longer gaps stay NaN.
- Derived quantities: log N_p, log T_p, expected temperature T_exp (Lopez 1987) and log(T_p/T_exp),
  dynamic pressure, V·B_s, and 3-hour differences ΔV and Δ|B|.
- Output: `data/processed/solar_wind_hourly.csv`.

### 2. Statistical detection

Robust statistics are used throughout (median and MAD × 1.4826), so storms don't inflate the scale.

| ID | Method | Rule |
|---|---|---|
| S1 | Global robust z-score | z = (x − median) / MAD over the full 3 years |
| S2 | Rolling robust z-score | Same, against a centred **27-day** (one solar rotation) rolling median and MAD; removes the solar-cycle trend |

An hour is anomalous if any parameter has |z| > K. The default is K = 3.5 (Iglewicz & Hoaglin), and K is swept over {2.5, 3, 3.5, 4, 5}.

### 3. Machine-learning detection (unsupervised, scikit-learn 1.6.1)

Features (8, scaled with `RobustScaler`): `V, log Np, log Tp, |B|, Bz_gsm, log(Tp/Texp), ΔV_3h, Δ|B|_3h`.

| ID | Model | Settings |
|---|---|---|
| IF | Isolation Forest | 300 trees, `random_state=0` |
| LOF | Local Outlier Factor | 50 neighbours |
| EE | Elliptic Envelope | `support_fraction=0.8` |

Each model is fitted once. Its anomaly score is thresholded at a contamination c (the top c fraction of hours),
swept over {0.02, 0.04, 0.06, 0.08, 0.12}. For a like-for-like comparison, the default c is 6.9%, the share of hours S2 flags at the default K = 3.5.

**Consensus:** hours flagged by the best statistical method (S2) **and** at least one ML model.

### 4. Intervals

Flagged hours are merged into intervals, bridging gaps of ≤ 2 h and keeping only intervals of ≥ 3 h. Each interval records
its start, end, duration, parameter extremes (V_max, N_p max, |B| max, B_z min, P_dyn max), the fraction of ICME-cool
hours, and the Dst minimum from its start to 6 h after its end.

### 5. Validation

- **ICMEs:** the reference window runs from disturbance (shock) arrival to ICME end, so it includes the sheath.
- **Storms:** Dst ≤ −50 nT runs, merged when < 12 h apart. A storm counts as detected if an interval overlaps the 24 h before its Dst minimum.
- Metrics:
  - hour-level precision, recall and F1
  - ICME recall
  - fraction of intervals matching an ICME
  - storm recall and intense-storm recall
  - **event F1** = harmonic mean of ICME recall and the fraction of intervals matching an ICME

Each method's best setting is the one with the highest event F1:

| Method | Best setting | Hours flagged | Event F1 | ICME recall | Storm recall | Intense-storm recall |
|---|---|---|---|---|---|---|
| S1 global z | K = 4.0 | 4.4% | 0.50 | 57% | 54% | 100% |
| S2 rolling z | K = 5.0 | 2.5% | 0.54 | 48% | 35% | 71% |
| **Isolation Forest** | c = 0.04 | 3.9% | **0.58** | **64%** | **54%** | 92% |
| LOF | c = 0.04 | 3.9% | 0.52 | 52% | 31% | 58% |
| Elliptic Envelope | c = 0.06 | 5.9% | 0.46 | 52% | 38% | 71% |
| Consensus | S2 ∧ any ML | 1.9% | — | 40% | 31% | 67% |

The consensus has 75% hour-level precision: it trades recall for a short, reliable catalogue.

### 6. Physical interpretation (`src/interpret.py`)

Each interval gets one class, assigned in this priority order:

| Class | Rule |
|---|---|
| ICME ejecta | ≥ 50% of the interval inside a Richardson & Cane ICME body |
| ICME sheath | Otherwise overlaps the disturbance → ICME-start window |
| Shock/sheath (uncatalogued) | Not catalogued, contains a detected shock, and not a recurrent (27-day) stream |
| SIR/HSS | Speed rises ≥ 100 km/s to ≥ 450 km/s within ±24 h, density peak before speed peak, plasma not ICME-cool |
| Other | None of the above |

It also gets a **shock tag** for any automatically detected fast-forward shock within [start − 3 h, end].

Storm levels for the interval's Dst minimum: weak ≤ −30, moderate ≤ −50, intense ≤ −100, severe ≤ −200 nT.

Consensus catalogue by class:

| Class | n | Followed by storm | Median Dst (nT) |
|---|---|---|---|
| ICME ejecta | 18 | 78% | −116 |
| ICME sheath | 14 | 43% | −32 |
| SIR/HSS | 11 | 64% | −57 |
| Other | 5 | 20% | −13 |
| Shock/sheath (uncatalogued) | 2 | 100% | −138 |

The Dst minimum follows the peak of V·B_s with r² = 0.78. Geoeffectiveness is set by southward B_z, not by how extreme the speed or density is.

---

## Repository layout

```
src/
  download_data.py          OMNI, Dst and ACE download
  coords.py                 GSE → GSM rotation (Hapgood 1992)
  preprocess.py             cleaning, gap filling, derived quantities, merge
  eda.py                    exploratory analysis → reports/figures, reports/tables
  fetch_icme_catalogue.py   Richardson & Cane ICME list → data/processed/icme_catalogue.csv
  interpret.py              shocks, classification, storm drivers → results/
notebooks/
  anomaly_detection.py      detection, intervals, validation, sensitivity sweep (source)
  anomaly_detection.ipynb   the same, executed in Google Colab with outputs
  colab_bundle.zip          the two input CSVs, for upload to Colab
results/
  hourly_flags.csv          per-hour flags for every method
  intervals_{S1,S2,IF,LOF,EE}.csv, consensus_intervals.csv
  classified_{consensus,IF}.csv   intervals with class, shock tag, storm level
  storms_with_drivers.csv   every Dst ≤ −50 nT storm and the structure behind it
  sensitivity_sweep.csv, metrics.json, interpretation.json, shocks.csv, figures/
dashboard/                  interactive dashboard: index.html, core.js, explorer.js, panels.js, data/*.csv
site/                       standalone build of the dashboard (deployed to Cloudflare)
tools/
  build_dashboard_data.py   results → dashboard/data/*.csv
  build_site.py             dashboard/ → site/ (adds tools/site/runtime.js)
  py_to_ipynb.py            notebook builder (+ colab_bundle.zip)
  dev_server.py, dashboard_harness.html, pyodide_runner.html   local test tools
reports/                    final_report.pdf / .docx, EDA and results summaries, figures
app/streamlit_app.py        earlier Streamlit explorer (superseded by the dashboard)
wrangler.jsonc              Cloudflare static-assets config (serves site/)
```

## Reproducing

Requires Python ≥ 3.11 and Node.js (for deployment only).

```bash
python -m pip install -r requirements.txt

# data
python src/download_data.py 2023 2025
python src/preprocess.py
python src/eda.py
python src/fetch_icme_catalogue.py

# detection, locally (writes notebooks/results/; copy it over the top-level results/) ...
cd notebooks && python anomaly_detection.py && cd ..
# ... or in Google Colab: upload notebooks/anomaly_detection.ipynb, Runtime → Run all,
#     upload colab_bundle.zip when asked, then unzip the downloaded results.zip into the project folder.
#     Rebuild the notebook and bundle after editing the script with:
#     python tools/py_to_ipynb.py notebooks/anomaly_detection.py

# interpretation
python src/interpret.py

# dashboard and website
python tools/build_dashboard_data.py
python tools/build_site.py
python tools/dev_server.py          # open http://localhost:8765/site/
npx wrangler deploy                 # publish site/ to Cloudflare
```

All random seeds are fixed (`random_state=0`), so a rerun reproduces the results in `results/`.

## Dashboard

A static site (HTML + d3 v7, no build step). It loads six compact CSVs (≈ 1.2 MB in total) and computes every
headline figure in the browser from them. It has four tabs:

- **Time series explorer:**
  - a 3-year Dst overview with a brushable window
  - six stacked panels (V, N_p, T_p, |B|, B_z, Dst) with intervals shaded by origin and an ICME lane
  - a per-detector flag strip, and values when you point at the chart
  - a jump list of the strongest events
- **Interval catalogue:** every detector's intervals, filterable by detector, origin and storm level, and sortable.
- **Method comparison:** event F1 bars, the threshold sweep and the validation table.
- **Origins and storms:** class statistics, a B_z vs Dst scatter, and storm drivers by level.

## Limitations

- Kyoto Dst for 2023–2025 is provisional or real-time, not final.
- The ICME list is a reference, not complete ground truth: some "false positives" are uncatalogued ICMEs or sheaths.
- The classification rules are heuristic. SIR/HSS identification uses no composition data.
- OMNI is time-shifted to the bow-shock nose, so propagation errors of tens of minutes remain.

## References

- King, J. H. & Papitashvili, N. E. (2005), OMNI hourly solar wind data, *JGR* 110, A02104.
- Richardson, I. G. & Cane, H. V. (2010), Near-Earth ICMEs during solar cycle 23, *Solar Phys.* 264, 189.
- Gonzalez, W. D. et al. (1994), What is a geomagnetic storm?, *JGR* 99, 5771.
- Lopez, R. E. (1987), Solar cycle invariance in solar wind proton temperature relationships, *JGR* 92, 11189.
- Hapgood, M. A. (1992), Space physics coordinate transformations, *Planet. Space Sci.* 40, 711.
- Liu, F. T., Ting, K. M. & Zhou, Z.-H. (2008), Isolation Forest, *ICDM*.
- Breunig, M. M. et al. (2000), LOF: identifying density-based local outliers, *SIGMOD*.
- Iglewicz, B. & Hoaglin, D. (1993), *How to Detect and Handle Outliers*, ASQC.

## Team

Team **byteFlayers**, IIT Roorkee:

- Aryan Mehra
- Tamanna
- Nainish S Kothari
