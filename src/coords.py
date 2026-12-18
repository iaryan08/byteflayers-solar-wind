"""GSE -> GSM rotation of a magnetic-field vector (Hapgood 1992, Planet. Space Sci. 40, 711).

GSM is GSE rotated about the Earth-Sun (X) axis by the angle psi that brings the
Earth's magnetic dipole axis into the X-Z plane. psi depends on time (Earth rotation,
season) and on the dipole orientation, taken here from the IGRF degree-1 coefficients.
"""
import numpy as np
import pandas as pd

# IGRF-13 (2020) and IGRF-14 (2025) degree-1 Gauss coefficients, nT; secular variation after 2025
IGRF = {2020.0: (-29404.8, -1450.9, 4652.5), 2025.0: (-29350.0, -1410.3, 4545.5)}
IGRF_SV = (12.6, 10.0, -21.5)


def _dipole_geo(year):
    """Unit vector of the north geomagnetic pole in geographic (GEO) Cartesian coordinates."""
    y0, y1 = 2020.0, 2025.0
    if year <= y1:
        w = np.clip((year - y0) / (y1 - y0), 0, 1)
        g10, g11, h11 = (a + w * (b - a) for a, b in zip(IGRF[y0], IGRF[y1]))
    else:
        g10, g11, h11 = (c + (year - y1) * s for c, s in zip(IGRF[y1], IGRF_SV))
    q = -np.array([g11, h11, g10], dtype=float)
    return q / np.linalg.norm(q)


def dipole_tilt_psi(times: pd.DatetimeIndex) -> np.ndarray:
    """Rotation angle psi (radians) from GSE to GSM for each UTC time."""
    t = pd.DatetimeIndex(times).tz_localize(None) if times.tz is not None else pd.DatetimeIndex(times)
    mjd = t.to_julian_date().values - 2400000.5
    mjd0 = np.floor(mjd)
    H = (mjd - mjd0) * 24.0
    T0 = (mjd0 - 51544.5) / 36525.0
    d2r = np.pi / 180

    theta = (100.461 + 36000.770 * T0 + 15.04107 * H) % 360 * d2r          # GMST
    eps = (23.439 - 0.013 * T0) * d2r                                        # obliquity
    M = (357.528 + 35999.050 * T0 + 0.04107 * H) * d2r                       # Sun mean anomaly
    L = 280.460 + 36000.772 * T0 + 0.04107 * H                               # Sun mean longitude
    lam = (L + (1.915 - 0.0048 * T0) * np.sin(M) + 0.020 * np.sin(2 * M)) * d2r

    dec_year = t.year + (t.dayofyear - 1 + H / 24) / 365.25
    psi = np.empty(len(t))
    # dipole changes slowly: evaluate it once per year
    for yr in np.unique(t.year):
        sel = t.year == yr
        q = _dipole_geo(float(np.mean(dec_year[sel])))
        # GEO -> GEI: rotate by GMST about Z
        c, s = np.cos(theta[sel]), np.sin(theta[sel])
        x1 = c * q[0] - s * q[1]
        y1 = s * q[0] + c * q[1]
        z1 = np.full(sel.sum(), q[2])
        # GEI -> GSE: <eps, X> then <lambda_sun, Z>
        ce, se = np.cos(eps[sel]), np.sin(eps[sel])
        y2 = ce * y1 + se * z1
        z2 = -se * y1 + ce * z1
        cl, sl = np.cos(lam[sel]), np.sin(lam[sel])
        ye = -sl * x1 + cl * y2
        ze = z2
        psi[sel] = np.arctan2(ye, ze)
    return psi


def gse_to_gsm(by_gse, bz_gse, times):
    """Return (By_GSM, Bz_GSM)."""
    psi = dipole_tilt_psi(pd.DatetimeIndex(times))
    c, s = np.cos(psi), np.sin(psi)
    by, bz = np.asarray(by_gse, float), np.asarray(bz_gse, float)
    return c * by - s * bz, s * by + c * bz
