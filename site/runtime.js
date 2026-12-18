// Standalone runtime for the Solar wind anomaly explorer website.
// It provides the small part of the Claude dashboard runtime the page uses (dash.data, dash.calc,
// dash.draw, dash.colors, dash.setLink) so the same scripts in dashboard/ run on any static host.
(function () {
  const CSVS = ['hourly', 'intervals', 'icme', 'methods', 'sweep', 'storms'];
  const sets = {}, calcs = {}, draws = {};
  CSVS.forEach((id) => (sets[id] = { status: 'loading', data: [] }));
  const rowsOf = (id) => (sets[id] ? sets[id].data : (calcs[id] && calcs[id].value) || []);

  function run(name) {
    const spec = draws[name];
    if (!spec) return;
    document.querySelectorAll(`[data-draw="${name}"]`).forEach((el) => {
      if (el.closest('[hidden]')) return;
      try {
        if (typeof spec === 'function') spec(el);
        else {
          if (!el.__made) { el.replaceChildren(); el.__made = spec.mount ? spec.mount(el) : null; }
          if (spec.update) spec.update(el, el.__made);
        }
        el.classList.remove('dash-skeleton');
      } catch (err) { console.error(`draw ${name}:`, err); }
    });
  }
  const runAll = () => Object.keys(draws).forEach(run);

  window.dash = {
    colors: ['var(--c1)', 'var(--c2)', 'var(--c3)', 'var(--c4)', 'var(--c5)', 'var(--c6)'],
    data(id) {
      if (sets[id]) return { status: sets[id].status, data: sets[id].data, columns: sets[id].columns };
      const c = calcs[id];
      if (!c) return { status: 'missing', data: [] };
      return c.value === undefined ? { status: 'loading', data: null } : { status: 'ok', data: c.value };
    },
    calc(id, spec) { calcs[id] = { spec }; },
    draw(name, spec) { if (spec) draws[name] = spec; else run(name); },
    setLink(h) { history.replaceState(null, '', '#' + h); },
    params: () => ({}), setParams() {}, resetParams() {}, refresh() {}, onData(fn) { fn(); },
  };

  async function start() {
    runAll();
    await Promise.all(CSVS.map(async (id) => {
      const text = await (await fetch(`data/${id}.csv`)).text();
      const rows = d3.csvParse(text, (r) => { for (const k in r) if (r[k] === '') r[k] = null; return r; });
      sets[id] = { status: 'ok', data: rows, columns: rows.columns };
    }));
    for (const [id, c] of Object.entries(calcs)) {
      try { c.value = c.spec.fn(...c.spec.inputs.map(rowsOf)); } catch (err) { console.error(`calc ${id}:`, err); }
    }
    runAll();
    const root = document.getElementById('dash-root');
    new MutationObserver(runAll).observe(root, { attributes: true, subtree: true, attributeFilter: ['hidden'] });
    let w = root.clientWidth, t;
    new ResizeObserver(() => {
      if (root.clientWidth === w) return;
      w = root.clientWidth; clearTimeout(t); t = setTimeout(runAll, 120);
    }).observe(root);
    if (matchMedia) matchMedia('(prefers-color-scheme: dark)').addEventListener('change', runAll);
  }
  document.addEventListener('DOMContentLoaded', start);
})();
