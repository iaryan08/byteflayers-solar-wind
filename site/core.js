// Shared state, colours, parsed data and headline figures for the Solar wind anomaly explorer.
const C = dash.colors;
const CLASSES = ['ICME ejecta', 'ICME sheath', 'Shock/sheath (uncatalogued)', 'SIR/HSS', 'Other'];
const BIT = { S1: 1, S2: 2, IF: 4, LOF: 8, EE: 16, consensus: 32 };
const MCOLOR = { IF: 0, S2: 1, S1: 2, LOF: 3, EE: 4 };
const DAY = 24 * 3600e3;

const SWX = (window.SWX = {
  CLASSES, BIT, DAY,
  METHODS: ['S1', 'S2', 'IF', 'LOF', 'EE', 'consensus'],
  SHORT: { S1: 'S1', S2: 'S2', IF: 'IF', LOF: 'LOF', EE: 'EE', consensus: 'Cons.' },
  method: 'consensus',
  t0: Date.UTC(2024, 4, 8),
  t1: Date.UTC(2024, 4, 15),
  classColor: (c) => {
    const i = CLASSES.indexOf(c);
    return i >= 0 ? C[i % C.length] : 'var(--cds-chart-muted)';
  },
  methodColor: (m) => (m in MCOLOR ? C[MCOLOR[m] % C.length] : 'var(--cds-chart-muted)'),
  parseT: (s) => (s ? Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10), +s.slice(11, 13) || 0) : NaN),
  num: (v) => (v === null || v === undefined || v === '' ? NaN : +v),
  fmtDay: d3.utcFormat('%-d %b %Y'),
  fmtHour: d3.utcFormat('%-d %b %Y, %H:00'),
  fmtStamp: d3.utcFormat('%Y-%m-%d %H:00'),
  fmtInt: d3.format(','),
  fmtPct: d3.format('.0%'),
});

// Hourly series, parsed once into typed arrays for fast drawing.
let hourlyRef = null, hourly = null;
SWX.series = function () {
  const r = dash.data('hourly');
  if (r.status !== 'ok' || !r.data || !r.data.length) return null;
  if (r.data === hourlyRef) return hourly;
  const rows = r.data, n = rows.length;
  const keys = ['V', 'Np', 'Tp', 'B', 'Bz', 'Dst'];
  const out = { n, t: new Float64Array(n), f: new Uint8Array(n) };
  keys.forEach((k) => (out[k] = new Float32Array(n)));
  for (let i = 0; i < n; i++) {
    const o = rows[i];
    out.t[i] = SWX.parseT(o.time);
    out.f[i] = +o.flags || 0;
    for (let j = 0; j < keys.length; j++) out[keys[j]][i] = SWX.num(o[keys[j]]);
  }
  out.days = [];
  for (let i = 0; i < n; i += 24) {
    let m = Infinity;
    for (let j = i; j < Math.min(n, i + 24); j++) if (out.Dst[j] < m) m = out.Dst[j];
    out.days.push({ t: out.t[i], dst: m === Infinity ? NaN : m });
  }
  out.start = out.t[0];
  out.end = out.t[n - 1] + 3600e3;
  hourlyRef = rows;
  hourly = out;
  return out;
};

// Interval catalogues with parsed times.
let ivRef = null, iv = null;
SWX.intervals = function () {
  const r = dash.data('intervals');
  if (r.status !== 'ok' || !r.data) return null;
  if (r.data === ivRef) return iv;
  iv = r.data.map((row) => ({ row, s: SWX.parseT(row.start), e: SWX.parseT(row.end) + 3600e3 }));
  ivRef = r.data;
  return iv;
};

let icRef = null, ic = null;
SWX.icmes = function () {
  const r = dash.data('icme');
  if (r.status !== 'ok' || !r.data) return null;
  if (r.data === icRef) return ic;
  ic = r.data.map((row) => ({ d: SWX.parseT(row.disturbance), s: SWX.parseT(row.icme_start), e: SWX.parseT(row.icme_end) + 3600e3 }));
  icRef = r.data;
  return ic;
};

SWX.setWindow = function (a, b) {
  const s = SWX.series();
  const lo = s ? s.start : Date.UTC(2023, 0, 1), hi = s ? s.end : Date.UTC(2026, 0, 1);
  const len = Math.min(Math.max(b - a, DAY), hi - lo);
  a = Math.max(lo, Math.min(a, hi - len));
  SWX.t0 = a;
  SWX.t1 = a + len;
  ['overview', 'detail', 'window-label', 'inview'].forEach((n) => dash.draw(n));
  SWX.syncButtons();
};

SWX.syncButtons = function () {
  const days = Math.round((SWX.t1 - SWX.t0) / DAY);
  document.querySelectorAll('.sw-btn[data-days]').forEach((b) => b.setAttribute('aria-pressed', String(+b.dataset.days === days)));
};

// Headline figures, worked out from the attached results.
dash.calc('kpis', {
  inputs: ['methods', 'intervals', 'storms', 'hourly'],
  title: 'Headline figures',
  description: 'Best single detector by event F1, the consensus catalogue size, its share of hours and the share followed by a storm (Dst ≤ −50 nT), and storm counts by level and driver.',
  fn: (methods, intervals, storms, hourly) => {
    const single = methods.filter((m) => m.method !== 'consensus' && m.best_event_F1 !== null && m.best_event_F1 !== '');
    const best = single.reduce((a, b) => (a === null || +b.best_event_F1 > +a.best_event_F1 ? b : a), null);
    const cons = intervals.filter((r) => r.method === 'consensus');
    const severe = storms.filter((s) => s.level === 'severe');
    return [{
      best_method: best ? best.label : null,
      best_event_F1: best ? +best.best_event_F1 : null,
      consensus_intervals: cons.length,
      consensus_hours_pct: hourly.length ? hourly.filter((h) => (+h.flags & 32) > 0).length / hourly.length : null,
      consensus_storm_share: cons.length ? cons.filter((r) => +r.Dst_min <= -50).length / cons.length : null,
      storms: storms.length,
      intense_storms: storms.filter((s) => s.level === 'intense' || s.level === 'severe').length,
      severe_storms: severe.length,
      severe_from_ejecta: severe.filter((s) => s.driver === 'ICME ejecta').length,
      hours: hourly.length,
    }];
  },
});

dash.calc('class_stats', {
  inputs: ['intervals'],
  title: 'Consensus intervals by origin',
  description: 'For each origin class of the consensus catalogue: intervals, share followed by a storm (Dst ≤ −50 nT), share intense or worse (≤ −100 nT), and the medians of minimum Dst and minimum Bz.',
  fn: (intervals) => {
    const order = ['ICME ejecta', 'ICME sheath', 'SIR/HSS', 'Other', 'Shock/sheath (uncatalogued)'];
    const median = (xs) => {
      const s = xs.filter((x) => !isNaN(x)).sort((a, b) => a - b);
      if (!s.length) return null;
      const m = Math.floor(s.length / 2);
      return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
    };
    const cons = intervals.filter((r) => r.method === 'consensus');
    return order.map((c) => {
      const g = cons.filter((r) => r.class === c);
      return {
        class: c,
        n: g.length,
        storm_share: g.length ? g.filter((r) => +r.Dst_min <= -50).length / g.length : null,
        intense_share: g.length ? g.filter((r) => +r.Dst_min <= -100).length / g.length : null,
        median_dst: median(g.map((r) => +r.Dst_min)),
        median_bz: median(g.map((r) => +r.Bz_min)),
      };
    }).filter((r) => r.n > 0);
  },
});

dash.calc('bz_rule', {
  inputs: ['intervals'],
  title: 'Storm share by minimum Bz',
  description: 'Isolation Forest intervals: the share followed by a storm (Dst ≤ −50 nT) among those whose minimum Bz reached −10 nT or lower, and among the rest.',
  fn: (intervals) => {
    const f = intervals.filter((r) => r.method === 'IF' && r.Bz_min !== null && r.Bz_min !== '');
    const a = f.filter((r) => +r.Bz_min <= -10), b = f.filter((r) => +r.Bz_min > -10);
    const share = (g) => (g.length ? g.filter((r) => +r.Dst_min <= -50).length / g.length : null);
    return [{ storm_share_bz10: share(a), n_bz10: a.length, storm_share_other: share(b), n_other: b.length }];
  },
});

dash.calc('driver_counts', {
  inputs: ['storms'],
  title: 'Storms by level and driver',
  description: 'Number of storms (Dst ≤ −50 nT) at each level, split by the solar wind structure that drove them.',
  fn: (storms) => {
    const levels = ['severe', 'intense', 'moderate'];
    const drivers = ['ICME ejecta', 'ICME sheath', 'Shock/sheath (uncatalogued)', 'SIR/HSS', 'Other', 'no anomaly detected'];
    const rows = [];
    levels.forEach((level) => drivers.forEach((driver) => {
      rows.push({ key: level + '|' + driver, level, driver, n: storms.filter((s) => s.level === level && s.driver === driver).length });
    }));
    return rows;
  },
});

// Headline numbers
const kpi = (name, field, fmt) => dash.draw(name, (el) => {
  const r = dash.data('kpis');
  if (r.status !== 'loading') el.classList.remove('dash-skeleton');
  const row = r.status === 'ok' && r.data && r.data[0];
  const v = row ? row[field] : null;
  el.textContent = v === null || v === undefined ? '—' : fmt(v);
});
const same = (v) => String(v);
kpi('t-best', 'best_method', same);
kpi('t-f1', 'best_event_F1', d3.format('.2f'));
kpi('t-cons', 'consensus_intervals', same);
kpi('t-share', 'consensus_storm_share', SWX.fmtPct);
kpi('t-sev', 'severe_from_ejecta', same);
kpi('t-sevn', 'severe_storms', same);
kpi('k-hours', 'hours', SWX.fmtInt);
kpi('k-cons', 'consensus_intervals', same);
kpi('k-conspct', 'consensus_hours_pct', d3.format('.1%'));
kpi('k-f1', 'best_event_F1', d3.format('.2f'));
kpi('k-f1m', 'best_method', same);
kpi('k-storms', 'storms', same);
kpi('k-intense', 'intense_storms', same);
kpi('k-sev', 'severe_from_ejecta', same);
kpi('k-sevn', 'severe_storms', same);

// Legend swatches
document.querySelectorAll('.sw-sw[data-cls]').forEach((s) => (s.style.background = SWX.classColor(s.dataset.cls)));
document.querySelectorAll('.sw-sw[data-m]').forEach((s) => (s.style.background = SWX.methodColor(s.dataset.m)));

// Tabs
const tabs = document.querySelectorAll('.sw-tab');
SWX.openTab = function (id) {
  tabs.forEach((b) => b.setAttribute('aria-selected', String(b.dataset.tab === id)));
  document.querySelectorAll('.sw-section').forEach((s) => (s.hidden = s.id !== id));
  dash.setLink(id);
};
tabs.forEach((b) => b.addEventListener('click', () => SWX.openTab(b.dataset.tab)));
const hash = location.hash.slice(1);
if (['catalogue', 'methods', 'origins'].includes(hash)) SWX.openTab(hash);

// Print every section
let printHidden = [];
window.addEventListener('beforeprint', () => {
  printHidden = [...document.querySelectorAll('.sw-section[hidden]')];
  printHidden.forEach((s) => (s.hidden = false));
});
window.addEventListener('afterprint', () => {
  printHidden.forEach((s) => (s.hidden = true));
  printHidden = [];
});
