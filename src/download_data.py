"""Download the raw data for the project.

Sources
-------
1. OMNI hourly solar wind (NASA/GSFC OMNI2), served through the CDPP/AMDA HAPI mirror
   (https://amda.irap.omp.eu/service/hapi, dataset ``omni-hour-all``). NASA's own SPDF /
   OMNIWeb servers (*.gsfc.nasa.gov) were unreachable from this network, so the mirror is
   used. It carries the same OMNI2 hourly values; the IMF vector is in GSE.
2. Dst index, hourly, straight from the World Data Center for Geomagnetism, Kyoto
   (WDC format files; final -> provisional -> real-time, whichever exists for the month).
3. ACE real-time hourly magnetometer data in GSM from NOAA SWPC (mirrored at
   sohoftp.nascom.nasa.gov) -- used only to validate our GSE->GSM conversion of Bz.

Usage:  python src/download_data.py 2023 2025
"""
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

HAPI = "https://amda.irap.omp.eu/service/hapi/data"
OMNI_PARAMS = [
    "omni_imf_mag",   # |B| (average of field magnitudes), nT
    "omni_imf",       # Bx, By, Bz GSE, nT
    "omni_sw_n",      # proton density, cm^-3
    "omni_sw_t",      # proton temperature, K
    "omni_sw_v",      # bulk speed, km/s
    "omni_sw_ram",    # flow pressure, nPa
    "omni_sw_e",      # electric field, mV/m
    "omni_sw_beta",   # plasma beta
    "omni_sw_mach",   # Alfven Mach number
    "omni_kp",        # Kp*10
    "omni_dst",       # Dst as carried in OMNI (cross-check only)
]
KYOTO = "https://wdc.kugi.kyoto-u.ac.jp/{kind}/{y}{m:02d}/dst{yy:02d}{m:02d}.for.request"
ACE = "https://sohoftp.nascom.nasa.gov/sdb/goes/ace/monthly/{y}{m:02d}_ace_mag_1h.txt"


def get(url, **kw):
    for attempt in range(3):
        try:
            r = requests.get(url, timeout=180, **kw)
            return r
        except requests.RequestException as e:
            print(f"  retry {attempt + 1}: {e.__class__.__name__}")
            time.sleep(5)
    raise RuntimeError(f"failed: {url}")


def omni(year):
    out = RAW / "omni" / f"omni_hour_{year}.csv"
    if out.exists() and out.stat().st_size > 0:
        return print(f"{out.name}: present")
    out.parent.mkdir(parents=True, exist_ok=True)
    r = get(HAPI, params={
        "id": "omni-hour-all",
        "time.min": f"{year}-01-01T00:00:00Z",
        "time.max": f"{year + 1}-01-01T00:00:00Z",
        "parameters": ",".join(OMNI_PARAMS),
        "format": "csv",
    })
    r.raise_for_status()
    out.write_text(r.text)
    print(f"{out.name}: {r.text.count(chr(10))} rows")


def kyoto_dst(year):
    d = RAW / "dst"
    d.mkdir(parents=True, exist_ok=True)
    for m in range(1, 13):
        out = d / f"dst{year}{m:02d}.txt"
        if out.exists() and out.stat().st_size > 0:
            continue
        for kind in ("dst_final", "dst_provisional", "dst_realtime"):
            r = get(KYOTO.format(kind=kind, y=year, m=m, yy=year % 100))
            if r.ok and r.text.startswith("DST"):
                out.write_text(r.text)
                print(f"{out.name}: {kind}")
                break
        else:
            print(f"{out.name}: NOT FOUND")


def ace(year):
    d = RAW / "ace"
    d.mkdir(parents=True, exist_ok=True)
    for m in range(1, 13):
        out = d / f"{year}{m:02d}_ace_mag_1h.txt"
        if out.exists() and out.stat().st_size > 0:
            continue
        r = get(ACE.format(y=year, m=m))
        if r.ok and "Bz" in r.text:
            out.write_text(r.text)
        else:
            print(f"{out.name}: not found")


if __name__ == "__main__":
    start, end = (int(a) for a in sys.argv[1:3]) if len(sys.argv) >= 3 else (2023, 2025)
    for y in range(start, end + 1):
        omni(y)
        kyoto_dst(y)
        ace(y)
