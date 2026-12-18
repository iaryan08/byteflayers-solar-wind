# Data acquisition & exploratory data analysis — summary

Period: **1 Jan 2023 – 31 Dec 2025**, hourly (26,304 hours), rising phase and maximum of Solar Cycle 25.
Code: `src/download_data.py`, `src/coords.py`, `src/preprocess.py`, `src/eda.py`.
Figures: `reports/figures/`, tables: `reports/tables/`, all numbers: `reports/eda_stats.json`.

## 1. Data sources

| Data | Source | Notes |
|---|---|---|
| V, Np, Tp, \|B\|, B (GSE), Pdyn, Ey, β, M_A, Kp | NASA OMNI2 hourly via CDPP/AMDA HAPI mirror (`omni-hour-all`) | NASA's SPDF/OMNIWeb servers (*.gsfc.nasa.gov) were unreachable from this network; AMDA serves the same OMNI2 hourly values. |
| Dst | WDC for Geomagnetism, Kyoto (WDC-format monthly files) | All 36 months are *provisional* Dst. Identical (r = 1.000, mean diff 0.0 nT) to the Dst carried in OMNI. |
| B_z (GSM) validation | NOAA SWPC ACE real-time hourly MAG (GSM) | Used only to check our coordinate conversion. |

## 2. Preprocessing

- Fill values (−1e31) → NaN; duplicate boundary hour removed; reindexed to a complete hourly grid.
- **GSE → GSM rotation** of B_y, B_z (Hapgood 1992; dipole axis from IGRF-13/14). Validation against ACE GSM:

  | | r (1 h lag) | MAE (1 h lag) |
  |---|---|---|
  | OMNI B_z GSE vs ACE GSM | 0.829 | 1.48 nT |
  | **OMNI B_z GSM (converted) vs ACE GSM** | **0.914** | **0.99 nT** |

  The improvement confirms the rotation; best agreement at 1 h lag = ACE's L1→bow-shock propagation time.
- Physical range checks (e.g. 200 < V < 1500 km/s): **no values removed** — OMNI is already quality-controlled.
- Gaps ≤ 3 h linearly interpolated and flagged (`*_filled` columns); longer gaps left as NaN.
  Missing after cleaning: V/Np/Tp 1.8 %, |B| 0.4 %, B_z 0.5 %, Dst 0 %. **98.0 % of hours complete.** Worst month: Feb 2023 (86.8 % plasma coverage).
- Derived: log10 Np, log10 Tp, expected temperature T_exp(V) (Lopez 1987) and T_p/T_exp, V·B_s (B_s = southward B_z), Kp.

Output: `data/processed/solar_wind_hourly.csv`.

## 3. Key findings

**Distributions.** V, Np, Tp, |B| are right-skewed with heavy tails (Np skew 3.4, Tp skew 6.2, kurtosis up to 98). Log-transforming Np and Tp makes them almost symmetric (skew −0.10 and −0.11), so **anomaly thresholds should be set on log Np and log Tp**, and robust statistics (median/MAD) should be preferred over mean/std.

| | median | 1st pct | 99th pct | max |
|---|---|---|---|---|
| V [km/s] | 417 | 296 | 744 | 1092 |
| Np [cm⁻³] | 4.8 | 0.9 | 27.9 | 87.4 |
| Tp [K] | 7.9×10⁴ | 1.1×10⁴ | 4.8×10⁵ | 3.3×10⁶ |
| \|B\| [nT] | 6.2 | 2.5 | 19.9 | 68.9 |
| B_z GSM [nT] | −0.07 | −10.2 | +10.0 | min −42.2 |
| Dst [nT] | −9 | −100 | +22 | min −406 |

**Physical relationships (Spearman ρ).**
- V–Tp ρ = +0.68: the well-known speed–temperature relation. T_p/T_exp < 0.5 (an ICME signature) occurs in 6.9 % of hours.
- V–Np ρ = −0.46: fast wind is tenuous. Np–Pdyn ρ = +0.74.
- Dst correlates best with V (ρ = −0.43) and V·B_s (ρ = −0.41 at **2 h lag**), and B_z alone (ρ = +0.28): southward IMF + fast wind drive storms, with a ~2 h response delay.

**Recurrence.** Daily-mean V autocorrelation peaks at **27 days (r = 0.39)** vs 0.17 at 13 days — recurring high-speed streams from long-lived coronal holes (HSS/SIR source).

**Trend.** The 27-day median V and Tp rise through 2025 (more recurrent coronal-hole streams), while the two largest storms of the period (May and Oct 2024) fall in 2024, near solar maximum.

**Geomagnetic activity.** 94 storms with Dst ≤ −50 nT (runs merged if < 12 h apart); 24 intense (≤ −100 nT). Hours below −50 / −100 / −200 nT: 1557 / 268 / 46.

| Dst min | time (UT) | max V | max \|B\| | min B_z |
|---|---|---|---|---|
| −406 nT | 2024-05-11 02:00 (Gannon storm) | 1006 | 68.9 | −35.1 |
| −333 nT | 2024-10-11 01:00 | 753 | 43.7 | −42.2 |
| −217 nT | 2025-11-12 04:00 | 942 | 51.2 | −32.2 |
| −213 nT | 2023-04-24 05:00 | 711 | 33.6 | −32.4 |
| −212 nT | 2025-01-01 15:00 | 546 | 24.7 | −21.6 |

The May 2024 zoom (fig. 09) shows the textbook sequence: shock (jump in V, Np, |B|, Tp) → sheath → strong, sustained southward B_z (≈ −35 nT) → Dst drop to −406 nT.

**Preview for the detection phase.** A global robust-z > 3 rule flags 3.6 % (V), 1.1 % (log Np), 0.3 % (log Tp), 5.7 % (|B|), 3.3 % (B_z) of hours — the per-parameter tail behaviour differs, so thresholds should be tuned per parameter, and a slowly varying (e.g. 27-day rolling) baseline will help separate the solar-cycle trend from short disturbances.

## 4. Figures

| File | Content |
|---|---|
| 01_overview_timeseries | All six parameters, 2023–2025, with 27-day running median |
| 02_data_coverage | Monthly % coverage per parameter |
| 03_distributions | Histograms (log axis for Np, Tp) with median and 1/99 percentiles |
| 04_qq_plots | Normal Q-Q for Np, Tp, raw vs log |
| 05_correlation_matrix | Spearman correlation incl. Pdyn, V·B_s, Dst |
| 06_physical_relationships | V–Tp with Lopez T_exp, V–Np, V·B_s vs Dst |
| 07_speed_autocorrelation_27d | 27-day recurrence in daily V |
| 08_monthly_trends | Monthly medians and monthly min Dst |
| 09_strongest_storm_zoom | 8–15 May 2024 |

## 5. Limitations

- Dst is provisional for the whole period (final Dst not yet released).
- OMNI data come from a mirror (AMDA) because NASA GSFC was unreachable; values are OMNI2 but the version/date of the mirror copy is that of AMDA's last sync (data through Nov 2026).
- The GSE→GSM conversion is computed by us (validated vs ACE, residual MAE ≈ 1 nT, which includes the ACE–OMNI spacecraft/timing differences).
