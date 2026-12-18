# Detection, comparison and physical interpretation: results

Period 2023-01-01 to 2025-12-31, hourly (26,304 h). The EDA is in `reports/eda_summary.md`.

| Piece | File |
|---|---|
| Detection code | `notebooks/anomaly_detection.ipynb` (Google Colab) |
| Interpretation code | `src/interpret.py` |
| Outputs | `results/` (CSV catalogues, `metrics.json`, `interpretation.json`, figures 10–18) |

**Bottom line**
- Isolation Forest is the best single detector, with event F1 0.58. It catches 64% of catalogued ICMEs and 92% of intense storms.
- The two detector families agree on a consensus catalogue of 50 intervals. Of these, 64% are ICME sheaths or ejecta, 22% are recurrent SIR/high-speed streams and 4% are uncatalogued shock-led disturbances.
- Whether an anomaly is geoeffective depends on southward B_z, not on how extreme V or |B| is:
  - Dst minimum vs peak V·Bs: Spearman ρ = −0.75, linear r² = 0.78.
  - Intervals with B_z ≤ −10 nT are geoeffective 94% of the time.
- All 5 severe storms (Dst ≤ −200 nT) were driven by ICME ejecta.

---

## 1. Detection methods compared

All methods use the same 5 project parameters, with log Np and log Tp. The ML models add three more features: Tp/Texp and the 3-hour jumps in V and |B|.

Validation uses two references:
- **ICME windows:** the 75 Richardson & Cane ICMEs, each counted from disturbance (shock) arrival to ICME end. They cover 11.3% of hours.
- **Storms:** the 94 storms with Dst ≤ −50 nT, 24 of them intense.

### At equal flag rate (6.8–6.9% of hours flagged by every method)

| Method | Hour F1 | ICMEs detected | Intervals matching an ICME | Storms detected | Intense storms detected | Intervals |
|---|---|---|---|---|---|---|
| S1 global robust z | 34.9% | 66.7% | 38.0% | 60.6% | 100% | 142 |
| S2 rolling 27-day robust z | 36.9% | 70.7% | 43.9% | 61.7% | 95.8% | 139 |
| **Isolation Forest** | **39.2%** | **70.7%** | 41.8% | **64.9%** | **100%** | 165 |
| Local Outlier Factor | 33.7% | 65.3% | 37.9% | 44.7% | 79.2% | 174 |
| Elliptic Envelope (MCD) | 26.5% | 54.7% | 42.9% | 39.4% | 75.0% | 105 |

### Best setting of each method (sweep: K = 2.5–5 for the z-score methods, top 2–12% of hours for the ML models; ranked by event F1)

| Method | Best setting | Event F1 | ICMEs detected | Intervals matching an ICME |
|---|---|---|---|---|
| **Isolation Forest** | top 4% | **0.58** | 64% | 53% |
| S2 rolling z | K = 5 | 0.54 | 48% | 63% |
| LOF | top 4% | 0.52 | 52% | 52% |
| S1 global z | K = 4 | 0.50 | 57% | 44% |
| Elliptic Envelope | top 6% | 0.47 | 52% | 42% |

**Interpretation**
- **Isolation Forest wins** at both equal flag rate and best setting. Its tree splits find hours that are unusual in a *combination* of parameters, such as cool plasma with strong field, or a speed jump with a density jump. Its ICME precision–recall curve lies above the others for flag rates of 4–12%. At the strictest setting (2% of hours), S2 matches it (figure 12).
- **Rolling beats global for the z-score methods.** Removing the 27-day baseline means a fast stream during 2025's faster background is not over-flagged, so precision is higher.
- **LOF is the most fragmented.** It produces the most and shortest intervals (median 5 h) and finds only 45% of storms. Local density is not a good notion of "unusual" for solar wind, whose quiet state is itself highly variable.
- **Elliptic Envelope is worst.** It assumes one elliptical Gaussian core, which the heavy-tailed, multi-regime solar wind (slow wind vs fast streams) breaks. Because Isolation Forest beats this multivariate-Gaussian baseline, the ML gain is real and not just correlated z-scores.
- **Agreement between methods** is only moderate (Jaccard overlap of flagged hours, figure 10):
  - S1 with S2: 0.54
  - IF with S1 and with S2: 0.45 and 0.44
  - LOF with anything: at most 0.26

  The statistical methods react to *one* extreme parameter; the ML models react to unusual *combinations*. That complementarity is why the final catalogue is a **consensus**: an hour is kept if it is flagged by S2 at K = 5 *and* by at least one ML model at its best setting. This gives 1.87% of hours and 50 intervals.
- **Caveat:** "intervals matching an ICME" is a lower bound on precision. Many non-matching intervals are genuine SIR/HSS or shock events, as shown in section 2.

## 2. Physical origin of the anomalous intervals

### Classification rules

These are applied in priority order:
1. **ICME ejecta / ICME sheath:** the interval overlaps a Richardson & Cane ICME. It is ejecta if at least half of it lies inside the ICME body, and sheath if it lies between shock arrival and ICME start.
2. **Shock/sheath (uncatalogued):** the interval holds an automatically detected fast-forward shock and is not part of a recurrent stream. This most likely means an ICME the catalogue has not listed.
   - The shock detector compares 3-hour means before and after each hour: ΔV ≥ 40 km/s, and density, |B| and temperature ratios ≥ 1.2, 1.2 and 1.1.
   - It found 76 shocks, and recovers 73.5% of catalogue disturbances that have ΔV ≥ 40 km/s to within ±3 h.
3. **SIR/HSS:** speed rises by at least 100 km/s to at least 450 km/s. The density peak comes before the speed peak (compression at the stream interface), and the plasma is not ICME-cool.
   - The `recurrent_27d` tag marks intervals whose 4-day speed profile repeats one solar rotation earlier or later (r ≥ 0.7 and mean |ΔV| ≤ 60 km/s).
4. **Other:** none of the above.

### Consensus catalogue (50 intervals)

| Origin | n | Geoeffective (Dst ≤ −50) | Intense (≤ −100) | Median Dst min | Median duration | Median min B_z | With shock | Recurrent |
|---|---|---|---|---|---|---|---|---|
| ICME ejecta | 18 | 78% | 56% | −116 nT | 9.5 h | −10.8 nT | 44% | 28% |
| ICME sheath | 14 | 43% | 14% | −32 nT | 5 h | −5.6 nT | 71% | 36% |
| Shock/sheath (uncatalogued) | 2 | 100% | 100% | −138 nT | 11 h | −19.4 nT | 100% | 0% |
| SIR/HSS | 11 | 64% | 18% | −57 nT | 5 h | −12.0 nT | 9% | 82% |
| Other | 5 | 20% | 0% | −13 nT | 4 h | −2.0 nT | 20% | 40% |

The Isolation Forest catalogue (113 intervals) shows the same ordering: ejecta 69% geoeffective, SIR/HSS 55%, sheath 44%, other 17%. It holds relatively more SIR/HSS (35%), because the ML model readily flags the fast-wind regime.

**The superposed-epoch medians (figure 17) show the textbook signatures:**
- **SIR/HSS:** density and |B| build up gradually for about 15 h *before* the start, which is compression ahead of the stream interface. Speed then climbs to about 610 km/s and decays over 2–3 days.
- **ICME ejecta:** |B| stays enhanced for about 30 h, and Dst has the deepest sustained decrease among the larger classes.
- **Sheath / uncatalogued shock:** an abrupt simultaneous jump in V, Np and |B|, with strongly fluctuating B_z. The uncatalogued shock events give the sharpest Dst drop (n = 7 in the IF catalogue).

**Uncatalogued events.** The clearest is **5 Nov 2023** (Dst −163 nT): a shock, |B| 37 nT, Np 44 cm⁻³, not recurrent, and absent from the Richardson & Cane table. It is very likely a CME sheath that is not yet catalogued.

**Probable misclassification.** 12 Sep 2024 (−121 nT) is labelled SIR/HSS because its speed profile repeats 27 days earlier. Contemporary space-weather reports attributed that storm to a CME, so the recurrence rule can be fooled near solar maximum.

## 3. Geomagnetic effect (Dst)

**What sets storm strength.** Spearman correlation with the Dst minimum across the 113 Isolation Forest intervals:

| Quantity | ρ |
|---|---|
| peak V·Bs (dawn-dusk electric field) | **−0.75** |
| min B_z | **+0.73** |
| integrated V·Bs | −0.73 |
| hours with B_z < −5 nT | −0.69 |
| duration | −0.31 |
| max Pdyn | −0.30 |
| max \|B\| | −0.29 |
| max V | −0.27 |
| max Np | −0.19 |

- A linear fit gives Dst_min ≈ −18.9 − 11.0 × (V·Bs)_max, in nT with V·Bs in mV/m, with **r² = 0.78**.
- Being extreme in speed, density or field strength is *not* enough. The energy only enters the magnetosphere through dayside reconnection with a **southward** IMF, as in the Burton et al. (1975) driver.
- Fraction of intervals that are geoeffective, by minimum B_z:
  - B_z ≤ −5 nT: 79% (32.7% of the others)
  - B_z ≤ −10 nT: **94%** (39% of the others)
  - B_z ≤ −15 nT: **100%**
- Some intervals with weak B_z still count as geoeffective. Dst is not a pure function of the interval: it can still be depressed from an earlier storm, since the response window extends 6 h past the end.

**Drivers of all 94 storms (Dst ≤ −50 nT).** The driver is the catalogued ICME containing the Dst minimum, split into sheath or ejecta by where V·Bs peaked in the preceding 6 h. Otherwise it is the class of the interval detected in the 24 h before the minimum.

| Level | ICME ejecta | ICME sheath | Uncatalogued shock | SIR/HSS | Other | No anomaly detected | Total |
|---|---|---|---|---|---|---|---|
| severe (≤ −200) | **5** | 0 | 0 | 0 | 0 | 0 | 5 |
| intense (−100 to −199) | 7 | 4 | 3 | 2 | 1 | 2 | 19 |
| moderate (−50 to −99) | 13 | 9 | 0 | 11 | 1 | 36 | 70 |

- **Every severe storm** is ICME-ejecta-driven: 23 Apr 2023, 10–11 May 2024 (Gannon storm, −406 nT), 10–11 Oct 2024 (−333 nT), 1 Jan 2025 and 12 Nov 2025. These are magnetic-cloud-type ejecta with long, strong southward B_z (−21 to −42 nT).
- **SIR/HSS** drive mostly *moderate* storms: 11 of their 13 storms.
- **36 moderate storms had no anomaly detected.** They come from prolonged but modest southward B_z (about −5 to −10 nT for many hours), which never looks unusual hour by hour. Detecting them would need features integrated over time, such as cumulative V·Bs over 6–12 h. This is the main limitation of a point-anomaly approach.

## 4. Limitations

- **Reference catalogues:** the Richardson & Cane list is incomplete and its boundaries are subjective. No SIR catalogue for 2023–2025 was reachable, so SIR/HSS identification is rule-based.
- **Hourly data:** hourly averages smear shocks. The shock detector misses about a quarter of catalogue shocks, and some SIR forward shocks may be called "uncatalogued shock/sheath".
- **Dst:** provisional throughout. Dst also includes ring-current recovery from earlier activity, so per-interval minimum Dst overstates the effect of some weak intervals.
- **Recurrence test:** it can be fooled near solar maximum, as on 12 Sep 2024.
- **Data source:** OMNI came from the AMDA mirror, and B_z GSM was computed by us (validated against ACE, MAE ≈ 1 nT).
