// Time series explorer: overview with a selectable window, stacked panels, detector strip, intervals in view.
const X = window.SWX;
// Line colours come from page variables when the page defines them (the standalone site does), else the chart palette.
const lc = (v, i) => `var(--sw-${v}, ${i === undefined ? 'var(--color-fg)' : dash.colors[i % dash.colors.length]})`;
const PANELS = [
  { k: 'V', label: 'V (km/s)', unit: 'km/s', fmt: d3.format('.0f'), color: lc('v', 1), area: true },
  { k: 'Np', label: 'Np (cm⁻³)', unit: 'cm⁻³', fmt: d3.format('.1f'), color: lc('np', 3), area: true },
  { k: 'Tp', label: 'Tp (K, log)', unit: 'K', fmt: d3.format('.3~s'), log: true, color: lc('tp', 4) },
  { k: 'B', label: '|B| (nT)', unit: 'nT', fmt: d3.format('.1f'), color: lc('b', 2), area: true },
  { k: 'Bz', label: 'Bz GSM (nT)', unit: 'nT', fmt: d3.format('+.1f'), zero: true, color: lc('bz', 0), signed: true },
  { k: 'Dst', label: 'Dst (nT)', unit: 'nT', fmt: d3.format('.0f'), refs: [-50, -100], color: lc('dst', 5), signed: true },
];
const STRIP = ['consensus', 'IF', 'S2', 'S1', 'LOF', 'EE'];
const stripColor = (m) => (m === 'consensus' ? lc('cons') : X.methodColor(m));

// Time axis ticks that never repeat a label: whole hours, days or months depending on the span shown.
function timeAxis(x, width) {
  const span = x.domain()[1] - x.domain()[0], room = Math.max(2, Math.floor(width / 78));
  if (span <= 2.5 * X.DAY) {
    const h = [1, 2, 3, 6, 12].find((k) => span / (k * 3600e3) <= room) || 24;
    return d3.axisBottom(x).ticks(d3.utcHour.every(h)).tickFormat((d) => (d.getUTCHours() === 0 ? d3.utcFormat('%-d %b')(d) : d3.utcFormat('%H:00')(d)));
  }
  if (span <= 150 * X.DAY) {
    const k = [1, 2, 3, 5, 7, 14, 28].find((q) => span / (q * X.DAY) <= room) || 28;
    return d3.axisBottom(x).ticks(d3.utcDay.every(k)).tickFormat(d3.utcFormat('%-d %b'));
  }
  return d3.axisBottom(x).ticks(Math.min(room, 12)).tickFormat((d) => (d.getUTCMonth() === 0 ? d3.utcFormat('%Y')(d) : d3.utcFormat('%b')(d)));
}

function inWindow(list) {
  return (list || []).filter((d) => d.e > X.t0 && d.s < X.t1);
}
function methodIntervals() {
  return (X.intervals() || []).filter((d) => d.row.method === X.method);
}

// Overview: daily minimum Dst for the whole period, with a brush for the window.
dash.draw('overview', {
  mount(el) {
    const svg = d3.select(el).append('svg')
      .attr('role', 'img')
      .attr('aria-label', 'Daily minimum Dst from 2023 to 2025, with consensus intervals marked above the line. Drag to choose the window shown below.');
    return { svg, g: svg.append('g'), brushG: svg.append('g'), brush: null };
  },
  update(el, m) {
    const r = dash.data('hourly');
    dash.data('intervals');
    if (r.status !== 'loading') el.classList.remove('dash-skeleton');
    m.g.selectAll('*').remove();
    const s = X.series();
    if (!s) {
      m.brushG.selectAll('*').remove();
      m.svg.attr('height', 40).attr('viewBox', null);
      if (r.status === 'error') m.g.append('text').attr('x', 0).attr('y', 20).text('The hourly data could not be loaded.');
      return;
    }
    const W = Math.max(el.clientWidth, 280), H = 104, ml = 46, mr = 8, mt = 16, mb = 20;
    m.svg.attr('viewBox', `0 0 ${W} ${H}`).attr('height', H);
    const x = d3.scaleUtc([s.start, s.end], [ml, W - mr]);
    const y = d3.scaleLinear([Math.min(-60, d3.min(s.days, (d) => d.dst)), 40], [H - mb, mt + 8]);
    m.g.append('line').attr('x1', ml).attr('x2', W - mr).attr('y1', y(-50)).attr('y2', y(-50))
      .style('stroke', 'var(--cds-chart-reference)').style('stroke-dasharray', '3 3');
    m.g.append('text').attr('x', ml + 4).attr('y', y(-50) + 11).text('−50 nT');
    m.g.append('path').datum(s.days)
      .attr('d', d3.area().defined((d) => !isNaN(d.dst)).x((d) => x(d.t)).y0(y(0)).y1((d) => y(Math.min(0, d.dst))))
      .style('fill', lc('dst', 5)).style('fill-opacity', 0.16);
    m.g.append('path').datum(s.days)
      .attr('d', d3.line().defined((d) => !isNaN(d.dst)).x((d) => x(d.t)).y((d) => y(d.dst)))
      .style('fill', 'none').style('stroke', lc('dst', 5)).style('stroke-width', 1);
    // Severe storms (daily minimum Dst at or below -200 nT), one marker per storm
    const severe = [];
    s.days.forEach((d) => { if (d.dst <= -200 && !(severe.length && d.t - severe[severe.length - 1].t < 3 * X.DAY)) severe.push(d); });
    m.g.append('g').selectAll('circle').data(severe).join('circle')
      .attr('cx', (d) => x(d.t)).attr('cy', (d) => y(d.dst)).attr('r', 4)
      .style('fill', lc('storm', 4)).style('stroke', 'var(--color-panel)').style('stroke-width', 1.5)
      .append('title').text((d) => `Severe storm, ${X.fmtDay(d.t)}: Dst ${d3.format('.0f')(d.dst)} nT`);
    const cons = (X.intervals() || []).filter((d) => d.row.method === 'consensus');
    m.g.append('g').selectAll('rect').data(cons).join('rect')
      .attr('x', (d) => x(d.s)).attr('y', mt - 10).attr('width', (d) => Math.max(2, x(d.e) - x(d.s))).attr('height', 9)
      .style('fill', (d) => X.classColor(d.row.class))
      .attr('data-source', 'intervals').attr('data-field', 'start').attr('data-where', (d) => 'id=' + encodeURIComponent(d.row.id))
      .append('title').text((d) => `${X.fmtHour(d.s)} · ${d.row.class || 'unclassified'} · Dst ${d.row.Dst_min} nT`);
    m.g.append('g').attr('transform', `translate(0,${H - mb})`)
      .call(timeAxis(x, W - ml - mr).tickSizeOuter(0));
    m.g.append('g').attr('transform', `translate(${ml},0)`)
      .call(d3.axisLeft(y).tickValues([0, -200, -400].filter((v) => v >= y.domain()[0])).tickSizeOuter(0));

    m.brush = d3.brushX().extent([[ml, mt - 12], [W - mr, H - mb]]).on('end', (ev) => {
      if (!ev.sourceEvent) return;
      if (ev.selection) {
        const [a, b] = ev.selection.map((p) => +x.invert(p));
        X.setWindow(a, b);
      } else {
        const px = d3.pointer(ev.sourceEvent, m.svg.node())[0];
        const len = X.t1 - X.t0, c = +x.invert(px);
        X.setWindow(c - len / 2, c + len / 2);
      }
    });
    m.brushG.call(m.brush);
    m.brushG.selectAll('.selection').style('fill', 'var(--sw-accent, var(--color-fg))').style('fill-opacity', 0.18).style('stroke', 'var(--sw-accent, var(--color-fg-muted))');
    m.brushG.call(m.brush.move, [x(X.t0), Math.max(x(X.t1), x(X.t0) + 3)]);
  },
});

dash.draw('window-label', (el) => {
  const s = X.series();
  if (!s) { el.textContent = '—'; return; }
  const n = inWindow(methodIntervals()).length;
  const opt = document.querySelector(`#sw-method option[value="${X.method}"]`);
  el.textContent = `${X.fmtHour(X.t0)} to ${X.fmtHour(X.t1)} UT · ${n} ${n === 1 ? 'interval' : 'intervals'} from ${opt ? opt.textContent : X.method}`;
});

// Stacked panels with interval shading, ICME lane, detector strip and a hover readout.
dash.draw('detail', {
  mount(el) {
    const wrap = d3.select(el).append('div').style('position', 'relative').attr('tabindex', 0)
      .attr('aria-label', 'Solar wind chart. Drag across it to zoom in, double-click to zoom out, arrow keys to move, plus and minus to zoom.')
      .on('keydown', (ev) => {
        const len = X.t1 - X.t0, c = (X.t0 + X.t1) / 2;
        if (ev.key === 'ArrowLeft' || ev.key === 'ArrowRight') X.setWindow(X.t0 + (ev.key === 'ArrowLeft' ? -0.25 : 0.25) * len, X.t1 + (ev.key === 'ArrowLeft' ? -0.25 : 0.25) * len);
        else if (ev.key === '+' || ev.key === '=') X.setWindow(c - len / 4, c + len / 4);
        else if (ev.key === '-' || ev.key === '_') X.setWindow(c - len, c + len);
        else return;
        ev.preventDefault();
      });
    const svg = wrap.append('svg').attr('role', 'img');
    const tip = wrap.append('div').attr('class', 'sw-tip').style('display', 'none');
    return { wrap, svg, tip };
  },
  update(el, m) {
    const r = dash.data('hourly');
    dash.data('intervals');
    dash.data('icme');
    if (r.status !== 'loading') el.classList.remove('dash-skeleton');
    m.svg.selectAll('*').remove();
    m.tip.style('display', 'none');
    const s = X.series();
    if (!s) {
      m.svg.attr('height', 40).attr('viewBox', null);
      if (r.status === 'error') m.svg.append('text').attr('x', 0).attr('y', 20).text('The hourly data could not be loaded.');
      return;
    }
    const W = Math.max(el.clientWidth, 280), ml = 52, mr = 10, laneY = 4, laneH = 10, top0 = 22, ph = 70, gap = 8;
    const stripY = top0 + PANELS.length * (ph + gap) + 2, rowH = 12, axisY = stripY + STRIP.length * rowH + 4, H = axisY + 24;
    m.svg.attr('viewBox', `0 0 ${W} ${H}`).attr('height', H)
      .attr('aria-label', `Solar wind speed, density, temperature, field strength, Bz and Dst from ${X.fmtHour(X.t0)} to ${X.fmtHour(X.t1)}, with detected intervals shaded.`);
    const x = d3.scaleUtc([X.t0, X.t1], [ml, W - mr]);
    const i0 = Math.max(0, d3.bisectLeft(s.t, X.t0) - 1), i1 = Math.min(s.n, d3.bisectRight(s.t, X.t1) + 1);
    const idx = d3.range(i0, i1);
    const bottom = top0 + PANELS.length * (ph + gap) - gap;
    const svg = m.svg;

    // ICME lane: light = sheath (shock to ICME start), dark = ejecta
    svg.append('text').attr('x', ml - 6).attr('y', laneY + 9).attr('text-anchor', 'end').text('ICME');
    const lane = svg.append('g').attr('data-source', 'icme');
    (X.icmes() || []).filter((d) => d.e > X.t0 && d.d < X.t1).forEach((d) => {
      const xa = x(Math.max(d.d, X.t0)), xb = x(Math.min(Math.max(d.s, X.t0), X.t1)), xc = x(Math.min(d.e, X.t1));
      if (xb > xa) lane.append('rect').attr('x', xa).attr('y', laneY).attr('width', xb - xa).attr('height', laneH).attr('rx', 2).style('fill', X.classColor('ICME sheath')).style('fill-opacity', 0.75)
        .append('title').text('ICME sheath (shock to ICME start)');
      if (xc > xb) lane.append('rect').attr('x', xb).attr('y', laneY).attr('width', xc - xb).attr('height', laneH).attr('rx', 2).style('fill', X.classColor('ICME ejecta')).style('fill-opacity', 0.85)
        .append('title').text('ICME ejecta');
    });

    // Detected intervals of the chosen detector
    const shade = svg.append('g').attr('data-source', 'intervals');
    inWindow(methodIntervals()).forEach((d) => {
      const a = x(Math.max(d.s, X.t0)), b = x(Math.min(d.e, X.t1));
      shade.append('rect').attr('x', a).attr('y', top0 - 2).attr('width', Math.max(1, b - a)).attr('height', bottom - top0 + 4)
        .style('fill', X.classColor(d.row.class)).style('fill-opacity', 0.2)
        .attr('data-field', 'start').attr('data-where', 'id=' + encodeURIComponent(d.row.id));
    });

    // Panels
    const ys = PANELS.map((p, i) => {
      const top = top0 + i * (ph + gap);
      const vals = idx.map((j) => s[p.k][j]).filter((v) => !isNaN(v) && (!p.log || v > 0));
      let lo = d3.min(vals), hi = d3.max(vals);
      if (lo === undefined) { lo = p.log ? 1e4 : 0; hi = p.log ? 1e5 : 1; }
      if (p.zero) { lo = Math.min(lo, 0); hi = Math.max(hi, 0); }
      if (p.refs) { lo = Math.min(lo, -60); hi = Math.max(hi, 10); }
      let y;
      if (p.log) y = d3.scaleLog([lo / 1.2, hi * 1.2], [top + ph, top]);
      else { const pad = (hi - lo || 1) * 0.08; y = d3.scaleLinear([lo - pad, hi + pad], [top + ph, top]); }
      const g = svg.append('g').attr('data-source', 'hourly').attr('data-field', p.k);
      g.append('rect').attr('x', ml).attr('y', top).attr('width', W - mr - ml).attr('height', ph)
        .style('fill', 'none').style('stroke', 'var(--cds-chart-grid)');
      if (p.zero) g.append('line').attr('x1', ml).attr('x2', W - mr).attr('y1', y(0)).attr('y2', y(0)).style('stroke', 'var(--cds-chart-axis)');
      let lastLabel = -Infinity;
      (p.refs || []).forEach((v) => {
        if (v < y.domain()[0]) return;
        g.append('line').attr('x1', ml).attr('x2', W - mr).attr('y1', y(v)).attr('y2', y(v))
          .style('stroke', 'var(--cds-chart-reference)').style('stroke-dasharray', '3 3');
        if (y(v) - lastLabel < 12) return;
        lastLabel = y(v);
        g.append('text').attr('x', W - mr - 2).attr('y', y(v) + 11).attr('text-anchor', 'end').text(`${v} nT`);
      });
      const ok = (j) => !isNaN(s[p.k][j]) && (!p.log || s[p.k][j] > 0);
      if (p.area || p.signed) {
        const base = p.signed ? y(0) : top + ph;
        g.append('path').datum(idx)
          .attr('d', d3.area().defined(ok).x((j) => x(s.t[j])).y0(base).y1((j) => (p.signed ? y(Math.min(0, s[p.k][j])) : y(s[p.k][j]))))
          .style('fill', p.color).style('fill-opacity', 0.14);
      }
      g.append('path').datum(idx).attr('class', 'sw-line').attr('pathLength', 1)
        .attr('d', d3.line().defined(ok).x((j) => x(s.t[j])).y((j) => y(s[p.k][j])))
        .style('fill', 'none').style('stroke', p.color).style('stroke-width', 1.4).style('stroke-linejoin', 'round');
      g.append('g').attr('transform', `translate(${ml},0)`)
        .call(p.log ? d3.axisLeft(y).tickValues([1e3, 1e4, 1e5, 1e6, 1e7].filter((v) => v >= y.domain()[0] && v <= y.domain()[1])).tickFormat(d3.format('.0s'))
          : d3.axisLeft(y).ticks(3)).call((a) => a.select('.domain').remove());
      g.append('text').attr('x', ml + 6).attr('y', top + 12).text(p.label)
        .style('fill', p.color).style('font-weight', 600).style('paint-order', 'stroke').style('stroke', 'var(--color-panel)').style('stroke-width', 3);
      return y;
    });

    // Detector strip
    const strip = svg.append('g').attr('data-source', 'hourly').attr('data-field', 'flags');
    STRIP.forEach((meth, k) => {
      const yy = stripY + k * rowH, bit = X.BIT[meth], on = meth === X.method;
      strip.append('text').attr('x', ml - 6).attr('y', yy + 9).attr('text-anchor', 'end').text(X.SHORT[meth])
        .style('fill', on ? stripColor(meth) : null).style('font-weight', on ? 600 : null);
      strip.append('rect').attr('x', ml).attr('y', yy + 1).attr('width', W - mr - ml).attr('height', rowH - 2).style('fill', 'var(--cds-chart-grid)').style('fill-opacity', 0.35);
      let run = -1;
      for (let j = i0; j <= i1; j++) {
        const flagged = j < i1 && s.t[j] >= X.t0 && s.t[j] < X.t1 && (s.f[j] & bit);
        if (flagged && run < 0) run = j;
        if (!flagged && run >= 0) {
          const a = x(s.t[run]), b = x(Math.min(s.t[j - 1] + 3600e3, X.t1));
          strip.append('rect').attr('x', a).attr('y', yy + 1).attr('width', Math.max(1, b - a)).attr('height', rowH - 2)
            .attr('rx', 1.5).style('fill', stripColor(meth)).style('fill-opacity', on ? 1 : 0.55);
          run = -1;
        }
      }
    });

    svg.append('g').attr('transform', `translate(0,${axisY})`).call(timeAxis(x, W - ml - mr).tickSizeOuter(0));

    // Hover readout
    const cross = svg.append('line').attr('y1', laneY).attr('y2', axisY).style('stroke', 'var(--color-fg-muted)').style('display', 'none');
    const dots = svg.append('g').style('display', 'none');
    PANELS.forEach((p) => dots.append('circle').attr('r', 3.5).style('fill', p.color).style('stroke', 'var(--color-panel)').style('stroke-width', 1.5));
    const sel = svg.append('rect').attr('y', laneY).attr('height', axisY - laneY).style('display', 'none')
      .style('fill', 'var(--sw-accent, var(--color-fg))').style('fill-opacity', 0.15).style('stroke', 'var(--sw-accent, var(--color-fg))').style('stroke-dasharray', '4 3');
    const clampX = (v) => Math.max(ml, Math.min(W - mr, v));
    let dragFrom = null;
    svg.append('rect').attr('x', ml).attr('y', laneY).attr('width', W - mr - ml).attr('height', axisY - laneY)
      .style('fill', 'transparent').style('cursor', 'crosshair')
      .on('pointerleave', () => { cross.style('display', 'none'); dots.style('display', 'none'); m.tip.style('display', 'none'); })
      .on('pointerdown', (ev) => {
        if (ev.pointerType === 'touch') return;
        dragFrom = clampX(d3.pointer(ev, svg.node())[0]);
        ev.currentTarget.setPointerCapture(ev.pointerId);
      })
      .on('pointerup', (ev) => {
        if (dragFrom === null) return;
        const to = clampX(d3.pointer(ev, svg.node())[0]), a = Math.min(dragFrom, to), b = Math.max(dragFrom, to);
        dragFrom = null;
        sel.style('display', 'none');
        if (b - a > 6) X.setWindow(+x.invert(a), +x.invert(b));
      })
      .on('dblclick', () => {
        const len = X.t1 - X.t0, c = (X.t0 + X.t1) / 2;
        X.setWindow(c - len, c + len);
      })
      .on('pointermove', (ev) => {
        const [px, py] = d3.pointer(ev, svg.node());
        if (dragFrom !== null) {
          const to = clampX(px);
          sel.style('display', null).attr('x', Math.min(dragFrom, to)).attr('width', Math.abs(to - dragFrom));
        }
        const t = +x.invert(px);
        let j = d3.bisectLeft(s.t, t);
        if (j > 0 && (j >= s.n || t - s.t[j - 1] < s.t[j] - t)) j -= 1;
        if (j < 0 || j >= s.n) return;
        const cx = x(s.t[j]);
        cross.attr('x1', cx).attr('x2', cx).style('display', null);
        dots.style('display', null).selectAll('circle').each(function (_, k) {
          const v = s[PANELS[k].k][j];
          d3.select(this).style('display', isNaN(v) ? 'none' : null).attr('cx', cx).attr('cy', isNaN(v) ? 0 : ys[k](v));
        });
        const flagged = STRIP.filter((meth) => s.f[j] & X.BIT[meth]).map((meth) => X.SHORT[meth]);
        m.tip.selectAll('*').remove();
        m.tip.append('div').append('b').text(`${X.fmtHour(s.t[j])} UT`);
        PANELS.forEach((p) => {
          const v = s[p.k][j];
          const line = m.tip.append('div');
          line.append('span').attr('class', 'sw-dot').style('background', p.color);
          line.append('span').attr('class', 'sw-muted').text(`${p.label.split(' (')[0]} `);
          line.append('span').text(isNaN(v) ? 'no data' : `${p.fmt(v)} ${p.unit}`);
        });
        m.tip.append('div').attr('class', 'sw-muted').text(flagged.length ? `Flagged by ${flagged.join(', ')}` : 'Not flagged');
        const hit = inWindow(methodIntervals()).find((d) => s.t[j] >= d.s && s.t[j] < d.e);
        if (hit) {
          const line = m.tip.append('div').style('margin-top', '4px');
          line.append('span').attr('class', 'sw-dot').style('background', X.classColor(hit.row.class));
          line.append('b').text(hit.row.class || 'Detected interval');
          m.tip.append('div').attr('class', 'sw-muted').text(`${hit.row.duration_h} h · min Dst ${d3.format('.0f')(+hit.row.Dst_min)} nT`);
        }
        m.tip.style('display', null);
        const tw = m.tip.node().offsetWidth, th = m.tip.node().offsetHeight;
        const scale = el.clientWidth / W;
        let left = cx * scale + 12;
        if (left + tw > el.clientWidth) left = cx * scale - tw - 12;
        const topPx = Math.min(Math.max(0, py * scale - th / 2), H * scale - th);
        m.tip.style('left', `${Math.max(0, left)}px`).style('top', `${topPx}px`);
      });
  },
});

// Jump list: the 15 consensus intervals with the deepest Dst response
dash.draw('event-select', (sel) => {
  const list = (X.intervals() || []).filter((d) => d.row.method === 'consensus' && d.row.Dst_min !== null)
    .sort((a, b) => +a.row.Dst_min - +b.row.Dst_min).slice(0, 15);
  const first = new Option(list.length ? 'Strongest consensus events…' : 'Loading events…', '');
  sel.replaceChildren(first, ...list.map((d) => new Option(`${X.fmtDay(d.s)} · ${d.row.class || 'unclassified'} · Dst ${d3.format('.0f')(+d.row.Dst_min)} nT`, d.row.id)));
  sel.value = '';
  sel.onchange = () => {
    const d = list.find((q) => q.row.id === sel.value);
    if (d) X.setWindow(d.s - 3 * X.DAY, d.e + 4 * X.DAY);
    sel.value = '';
  };
});

// Table of the chosen detector's intervals in the window
dash.draw('inview', (tb) => {
  tb.replaceChildren();
  const r = dash.data('intervals');
  const msg = (text) => {
    const td = tb.insertRow().insertCell();
    td.colSpan = 7;
    td.className = 'sw-l';
    td.textContent = text;
  };
  if (r.status === 'loading') return msg('Loading…');
  if (r.status === 'error') return msg('The interval catalogue could not be loaded.');
  if (r.status !== 'ok') return;
  const rows = inWindow(methodIntervals()).sort((a, b) => a.s - b.s);
  if (!rows.length) return msg('No intervals from this detector in this window.');
  rows.forEach((d) => {
    const tr = tb.insertRow();
    tr.className = 'sw-click';
    tr.dataset.key = d.row.id;
    tr.insertCell().textContent = X.fmtStamp(d.s);
    tr.insertCell().textContent = d.row.duration_h;
    const c2 = tr.insertCell();
    c2.className = 'sw-l';
    const dot = document.createElement('span');
    dot.className = 'sw-dot';
    dot.style.background = X.classColor(d.row.class);
    c2.append(dot, document.createTextNode(d.row.class || 'not classified'));
    ['V_max', 'B_max', 'Bz_min', 'Dst_min'].forEach((k) => {
      const v = X.num(d.row[k]);
      tr.insertCell().textContent = isNaN(v) ? '—' : d3.format(k === 'Bz_min' || k === 'B_max' ? '.1f' : '.0f')(v);
    });
    tr.onclick = () => {
      const len = X.t1 - X.t0, c = (d.s + d.e) / 2;
      X.setWindow(c - len / 2, c + len / 2);
    };
  });
});

// Controls
document.querySelectorAll('#sw-method').forEach((sel) => sel.addEventListener('change', () => {
  X.method = sel.value;
  ['detail', 'window-label', 'inview'].forEach((n) => dash.draw(n));
}));
document.querySelectorAll('.sw-btn[data-days]').forEach((b) => b.addEventListener('click', () => {
  const c = (X.t0 + X.t1) / 2, half = (+b.dataset.days * X.DAY) / 2;
  X.setWindow(c - half, c + half);
}));
document.querySelectorAll('.sw-btn[data-shift]').forEach((b) => b.addEventListener('click', () => {
  const len = X.t1 - X.t0, d = (+b.dataset.shift * len) / 2;
  X.setWindow(X.t0 + d, X.t1 + d);
}));

// Storm tour: steps through the strongest consensus events, one every few seconds.
let tour = null;
function setTourButton(b) {
  b.setAttribute('aria-pressed', String(!!tour));
  b.querySelectorAll('[data-tour]').forEach((s) => (s.hidden = (s.dataset.tour === 'on') !== !!tour));
}
function stopTour() {
  if (!tour) return;
  clearInterval(tour.timer);
  tour = null;
  document.querySelectorAll('#sw-tour').forEach(setTourButton);
}
document.querySelectorAll('#sw-tour').forEach((b) => b.addEventListener('click', () => {
  if (tour) return stopTour();
  const list = (X.intervals() || []).filter((d) => d.row.method === 'consensus' && d.row.Dst_min !== null)
    .sort((a, c) => +a.row.Dst_min - +c.row.Dst_min).slice(0, 10).sort((a, c) => a.s - c.s);
  if (!list.length) return;
  let k = 0;
  const step = () => {
    const d = list[k % list.length];
    X.setWindow(d.s - 2 * X.DAY, d.e + 3 * X.DAY);
    k += 1;
  };
  tour = { timer: setInterval(step, 4500) };
  setTourButton(b);
  step();
}));
document.querySelectorAll('.sw-btn[data-days], .sw-btn[data-shift], .sw-tab, #sw-method').forEach((el) => el.addEventListener('click', stopTour));
X.syncButtons();
