"""Build the standalone website for the Solar wind anomaly explorer into site/.

The page markup and scripts come from dashboard/ unchanged; tools/site/runtime.js stands in for the
Claude dashboard runtime. Deploy to Cloudflare with `npx wrangler deploy` (wrangler.jsonc in the project root points at site/).
"""
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC, OUT = ROOT / "dashboard", ROOT / "site"

HEAD = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Solar wind anomaly explorer</title>
<meta name="description" content="Interactive explorer of anomalous solar wind intervals detected in hourly OMNI data, 2023-2025, with statistical and machine-learning detectors, their physical origin and geomagnetic impact.">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><circle cx='16' cy='16' r='7' fill='%23d9822b'/><g stroke='%23d9822b' stroke-width='2.5' stroke-linecap='round'><path d='M16 2v4M16 26v4M2 16h4M26 16h4M6 6l3 3M23 23l3 3M6 26l3-3M23 9l3-3'/></g></svg>">
<style>
  :root {
    color-scheme: light dark;
    --font-anthropic-sans: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    --font-anthropic-serif: Georgia, "Times New Roman", serif;
    --cds-font-size-caption: 12px; --cds-font-size-body: 14px; --cds-font-size-heading: 16px; --cds-font-size-title: 30px; --cds-font-weight-medium: 600;
    --cds-gap-xs: 4px; --cds-gap-sm: 8px; --cds-gap-md: 12px; --cds-gap-lg: 20px; --cds-gap-xl: 28px;
    --cds-pad-xs: 4px; --cds-pad-sm: 6px; --cds-pad-md: 10px; --cds-pad-lg: 16px; --cds-pad-xl: 24px; --cds-radius: 10px;
    --color-fg: #1f1e1d; --color-fg-muted: #6b6966; --color-bg: #f7f6f2; --color-panel: #ffffff; --color-border-line: #e4e2db;
    --color-ok: #2e7d32; --color-warn: #b26a00; --color-bad: #c62828;
    --cds-chart-muted: #b9b6ad; --cds-chart-grid: #ebe9e3; --cds-chart-axis: #bdbab2; --cds-chart-reference: #8c8a85; --cds-text-secondary: #6b6966;
    --cds-surface-popover: #ffffff; --cds-border: #dcdad3; --cds-shadow-popover: 0 4px 14px rgba(0,0,0,.12);
    --c1: #2f6bd6; --c2: #d9822b; --c3: #8a5cc7; --c4: #2a9d8f; --c5: #c94f6d; --c6: #7a8b3c;
    /* solar wind parameter lines */
    --sw-v: #e8590c; --sw-np: #0ca678; --sw-tp: #d6336c; --sw-b: #7048e8; --sw-bz: #1c7ed6; --sw-dst: #5f3dc4;
    --sw-cons: #212529; --sw-accent: #f08c00; --sw-storm: #e03131;
    --sw-hero-a: #ffd8a8; --sw-hero-b: #ffe8cc; --sw-hero-c: #e5dbff;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --color-fg: #ecebe7; --color-fg-muted: #a3a19b; --color-bg: #1b1b1a; --color-panel: #252524; --color-border-line: #383836;
      --cds-chart-muted: #5f5e5a; --cds-chart-grid: #333331; --cds-chart-axis: #55544f; --cds-chart-reference: #8f8d87; --cds-text-secondary: #a3a19b;
      --cds-surface-popover: #2c2c2b; --cds-border: #444441; --cds-shadow-popover: 0 4px 14px rgba(0,0,0,.5);
      --c1: #5b8ff0; --c2: #ec8f3a; --c3: #a77ce0; --c4: #36b3a3; --c5: #e0698a; --c6: #98aa52;
      --sw-v: #ffa94d; --sw-np: #38d9a9; --sw-tp: #f783ac; --sw-b: #b197fc; --sw-bz: #4dabf7; --sw-dst: #ffd43b;
      --sw-cons: #f8f9fa; --sw-accent: #ffc078; --sw-storm: #ff6b6b;
      --sw-hero-a: #4a2511; --sw-hero-b: #2b1d0e; --sw-hero-c: #2a1f4d;
    }
  }
  html, body { margin: 0; background: var(--color-bg); color: var(--color-fg); font-family: var(--font-anthropic-sans); font-size: 14px; }
  #dash-root { max-width: 1240px; margin: 0 auto; padding: 28px 20px 12px; box-sizing: border-box; }
  .dash-skeleton { background: var(--cds-chart-grid); border-radius: 6px; }
  .dash-select { font: inherit; color: inherit; background: var(--color-panel); border: 1px solid var(--cds-border); border-radius: 6px; padding: 5px 8px; max-width: 100%; }
  .site-foot { max-width: 1240px; margin: 0 auto; padding: 8px 20px 32px; box-sizing: border-box; color: var(--color-fg-muted); font-size: 12px; line-height: 1.6; }
  .site-foot a { color: inherit; }

  /* colour and motion for the standalone site */
  #overview-head { position: relative; overflow: hidden; border-radius: 16px; padding: 26px 28px 24px 112px;
    background: radial-gradient(circle at 56px 50%, var(--sw-hero-a) 0, transparent 120px), linear-gradient(120deg, var(--sw-hero-b), var(--sw-hero-c)); }
  #overview-head::before { content: ""; position: absolute; left: 30px; top: 50%; width: 52px; height: 52px; margin-top: -26px; border-radius: 50%;
    background: radial-gradient(circle at 38% 36%, #fff3bf, #fcc419 45%, #f76707 100%); box-shadow: 0 0 0 8px rgba(252,196,25,.18), 0 0 46px 10px rgba(247,103,7,.45);
    animation: sw-pulse 4s ease-in-out infinite; }
  @keyframes sw-pulse { 50% { box-shadow: 0 0 0 12px rgba(252,196,25,.12), 0 0 62px 18px rgba(247,103,7,.55); } }
  #overview-head h1 { background: linear-gradient(90deg, #e8590c, #d6336c 45%, #7048e8); -webkit-background-clip: text; background-clip: text; color: transparent; font-weight: 600; }
  @media (prefers-color-scheme: dark) { #overview-head h1 { background-image: linear-gradient(90deg, #ffa94d, #f783ac 45%, #b197fc); } }
  @media (max-width: 560px) { #overview-head { padding: 92px 18px 18px; background-position: 0 0; } #overview-head::before { left: 22px; top: 22px; margin-top: 0; } }
  .sw-kpis > .sw-card { border-top: 4px solid var(--k, var(--sw-accent)); transition: transform .15s ease, box-shadow .15s ease; }
  .sw-kpis > .sw-card:hover { transform: translateY(-3px); box-shadow: 0 8px 22px rgba(0,0,0,.12); }
  .sw-kpis > .sw-card:nth-child(1) { --k: var(--sw-v); } .sw-kpis > .sw-card:nth-child(2) { --k: var(--sw-np); }
  .sw-kpis > .sw-card:nth-child(3) { --k: var(--sw-b); } .sw-kpis > .sw-card:nth-child(4) { --k: var(--sw-bz); }
  .sw-kpis > .sw-card:nth-child(5) { --k: var(--sw-storm); }
  .sw-kpis > .sw-card .sw-kpi-value { color: var(--k); }
  .sw-tab[aria-selected="true"] { border-bottom-color: var(--sw-accent) !important; }
  .sw-tab:hover { color: var(--color-fg); }
  .sw-btn[aria-pressed="true"] { background: var(--sw-accent) !important; color: #1b1b1a !important; border-color: var(--sw-accent) !important; }
  .sw-tour { background: linear-gradient(90deg, #f76707, #d6336c); color: #fff; border: 0; font-weight: 600; }
  .sw-tour[aria-pressed="true"] { background: linear-gradient(90deg, #d6336c, #7048e8) !important; color: #fff !important; }
  .sw-card { transition: box-shadow .2s ease; }
  .sw-card:hover { box-shadow: 0 6px 20px rgba(0,0,0,.08); }
  .sw-line { stroke-dasharray: 1; stroke-dashoffset: 1; animation: sw-draw .9s ease-out forwards; }
  @keyframes sw-draw { to { stroke-dashoffset: 0; } }
  .sw-detail > div:focus-visible { outline: 2px solid var(--sw-accent); outline-offset: 4px; border-radius: 6px; }
  .sw-tip { backdrop-filter: blur(6px); }
  @media (prefers-reduced-motion: reduce) { .sw-line { animation: none; stroke-dasharray: none; } #overview-head::before { animation: none; } }
</style>
<script src="https://cdn.jsdelivr.net/npm/d3@7.9.0/dist/d3.min.js"></script>
</head>
<body>
<div id="dash-root">
"""

FOOT = """</div>
<footer class="site-foot">
  Data: hourly solar wind from NASA/GSFC OMNIWeb (<a href="https://omniweb.gsfc.nasa.gov/">omniweb.gsfc.nasa.gov</a>),
  Dst index from WDC for Geomagnetism, Kyoto (<a href="https://wdc.kugi.kyoto-u.ac.jp/">wdc.kugi.kyoto-u.ac.jp</a>),
  ICME list of Richardson &amp; Cane (<a href="https://izw1.caltech.edu/ACE/ASC/DATA/level3/icmetable2.htm">Caltech ACE Science Center</a>).
  Detections and classifications are this project's own results. Built by team byteFlayers, IIT Roorkee.
</footer>
<script src="runtime.js"></script>
<script src="core.js"></script>
<script src="explorer.js"></script>
<script src="panels.js"></script>
</body>
</html>
"""


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "data").mkdir(parents=True)
    page = (SRC / "index.html").read_text(encoding="utf-8")
    page = re.sub(r'<meta name="dash-[^"]+"[^>]*>\s*', "", page)
    page = re.sub(r'<script src="[^"]+"></script>\s*', "", page)
    (OUT / "index.html").write_text(HEAD + page.strip() + "\n" + FOOT, encoding="utf-8")
    for f in ["core.js", "explorer.js", "panels.js"]:
        shutil.copy(SRC / f, OUT / f)
    shutil.copy(ROOT / "tools" / "site" / "runtime.js", OUT / "runtime.js")
    for f in (SRC / "data").glob("*.csv"):
        shutil.copy(f, OUT / "data" / f.name)
    (OUT / "_headers").write_text("/data/*\n  Cache-Control: public, max-age=3600\n", encoding="utf-8")
    print("site/ built:", sorted(p.relative_to(OUT).as_posix() for p in OUT.rglob("*") if p.is_file()))


if __name__ == "__main__":
    main()
