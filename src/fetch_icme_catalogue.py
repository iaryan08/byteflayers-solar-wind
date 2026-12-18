"""Download and parse the Richardson & Cane near-Earth ICME catalogue.

Source: https://izw1.caltech.edu/ACE/ASC/DATA/level3/icmetable2.htm
(Richardson & Cane 2010, Solar Phys. 264, 189; continuously updated)

Output: data/processed/icme_catalogue.csv with one row per ICME:
  disturbance (shock / disturbance arrival at Earth), icme_start, icme_end, qual, dV, V_icme,
  V_max, B, MC (0 = no, 1 = some features, 2 = magnetic cloud), Dst (catalogue minimum)
"""
import re
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
URL = "https://izw1.caltech.edu/ACE/ASC/DATA/level3/icmetable2.htm"


def to_time(s):
    m = re.search(r"(\d{4})/(\d{2})/(\d{2})\s+(\d{2})(\d{2})", s)
    return pd.Timestamp(f"{m[1]}-{m[2]}-{m[3]} {m[4]}:{m[5]}") if m else pd.NaT


def to_num(s):
    m = re.search(r"-?\d+(\.\d+)?", s)
    return float(m[0]) if m else float("nan")


def main(start="2023-01-01", end="2026-01-01"):
    raw = ROOT / "data" / "raw" / "icmetable2.htm"
    raw.parent.mkdir(parents=True, exist_ok=True)
    if not raw.exists():
        raw.write_text(requests.get(URL, timeout=120).text, encoding="utf-8")
    html = raw.read_text(encoding="utf-8")
    rows = []
    for tr in re.split(r"<tr[^>]*>", html, flags=re.I):
        cells = [re.sub(r"<[^>]+>", "", c).strip() for c in re.split(r"</td>\s*<td[^>]*>", tr, flags=re.I)]
        if len(cells) < 17 or not re.match(r"\d{4}/\d{2}/\d{2}", cells[0]):
            continue
        rows.append({
            "disturbance": to_time(cells[0]), "icme_start": to_time(cells[1]), "icme_end": to_time(cells[2]),
            "qual": to_num(cells[9]), "dV": to_num(cells[10]), "V_icme": to_num(cells[11]),
            "V_max": to_num(cells[12]), "B": to_num(cells[13]), "MC": to_num(cells[14]), "Dst": to_num(cells[15]),
        })
    df = pd.DataFrame(rows)
    df = df[(df.icme_start >= start) & (df.icme_start < end)].reset_index(drop=True)
    out = ROOT / "data" / "processed" / "icme_catalogue.csv"
    df.to_csv(out, index=False)
    print(f"{len(df)} ICMEs between {start} and {end} -> {out.relative_to(ROOT)}")
    print(df.head(3).to_string())
    print(df.tail(3).to_string())


if __name__ == "__main__":
    main()
