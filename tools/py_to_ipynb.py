"""Convert a percent-format script (# %% / # %% [markdown]) into a Jupyter notebook, and
build the Colab upload bundle (processed CSVs).

Usage: python tools/py_to_ipynb.py notebooks/anomaly_detection.py
"""
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def convert(src: Path) -> Path:
    cells, kind, buf = [], None, []

    def flush():
        if kind is None:
            return
        lines = buf[:]
        while lines and not lines[-1].strip():
            lines.pop()
        if kind == "markdown":
            lines = [l[2:] if l.startswith("# ") else l.lstrip("#") for l in lines]
            cells.append({"cell_type": "markdown", "metadata": {}, "source": _src(lines)})
        else:
            cells.append({"cell_type": "code", "metadata": {}, "execution_count": None,
                          "outputs": [], "source": _src(lines)})

    for line in src.read_text(encoding="utf-8").splitlines():
        if line.startswith("# %%"):
            flush()
            kind, buf = ("markdown" if "[markdown]" in line else "code"), []
        else:
            buf.append(line)
    flush()
    nb = {"cells": cells, "nbformat": 4, "nbformat_minor": 5,
          "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
                       "language_info": {"name": "python"}, "colab": {"provenance": []}}}
    out = src.with_suffix(".ipynb")
    out.write_text(json.dumps(nb, indent=1, ensure_ascii=False), encoding="utf-8")
    return out


def _src(lines):
    return [l + "\n" for l in lines[:-1]] + lines[-1:] if lines else []


if __name__ == "__main__":
    out = convert(Path(sys.argv[1]).resolve())
    print("wrote", out.relative_to(ROOT))
    bundle = ROOT / "notebooks" / "colab_bundle.zip"
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as z:
        for f in ["solar_wind_hourly.csv", "icme_catalogue.csv"]:
            z.write(ROOT / "data" / "processed" / f, f)
    print("wrote", bundle.relative_to(ROOT), f"{bundle.stat().st_size/1e6:.1f} MB")
