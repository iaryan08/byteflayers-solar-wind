// Interval catalogue, method comparison, and origins and storms.
const S = window.SWX;
const CAT = { method: 'consensus', cls: '', level: '', sort: 'start', dir: 1 };
const NUMERIC = new Set(['duration_h', 'V_max', 'Np_max', 'B_max', 'Bz_min', 'Dst_min']);
const pct = d3.format('.0%');

function tableMessage(tb, cols, text) {
  const td = tb.insertRow().insertCell();
  td.colSpan = cols;
  td.className = 'sw-l';
  td.textContent = text;
}
function catRows() {
  const r = dash.data('intervals');
  if (r.status !== 'ok') return null;
  let rows = r.data.filter((d) => d.method === CAT.method);
  if (CAT.cls) rows = rows.filter((d) => d.class === CAT.cls);
  if (CAT.level === 'storm') rows = rows.filter((d) => +d.Dst_min <= -50);
  else if (CAT.level) rows = rows.filter((d) => d.storm_level === CAT.level);
  const k = CAT.sort;
  return rows.slice().sort((a, b) => {
    const va = NUMERIC.has(k) ? +a[k] : String(a[k] || ''), vb = NUMERIC.has(k) ? +b[k] : String(b[k] || '');
    return (va < vb ? -1 : va > vb ? 1 : 0) * CAT.dir;
  });
}
function addDotCell(tr, cls, text) {
  const td = tr.insertCell();
  td.className = 'sw-l';
  const dot = document.createElement('span');
  dot.className = 'sw-dot';
  dot.style.background = S.classColor(cls);
  td.append(dot, document.createTextNode(text));
}

// Interval catalogue
dash.draw('catalogue', (tb) => {
  tb.replaceChildren();
  const r = dash.data('intervals');
  if (r.status === 'loading') return tableMessage(tb, 10, 'Loading…');
  if (r.status === 'error') return tableMessage(tb, 10, 'The interval catalogue could not be loaded.');
  const rows = catRows();
  if (!rows) return;
  if (!rows.length) return tableMessage(tb, 10, 'No intervals match these filters.');
  const stamp = (s) => (s ? s.replace('T', ' ') + ':00' : '—');
  const f1 = d3.format('.1f');
  rows.forEach((d) => {
    const tr = tb.insertRow();
    tr.className = 'sw-click';
    tr.dataset.key = d.id;
    tr.insertCell().textContent = stamp(d.start);
    const c1 = tr.insertCell();
    c1.className = 'sw-l';
    c1.textContent = stamp(d.end);
    tr.insertCell().textContent = d.duration_h;
    addDotCell(tr, d.class, d.class || 'not classified');
    const c4 = tr.insertCell();
    c4.className = 'sw-l';
    c4.textContent = d.shock || '—';
    [['V_max', 0], ['Np_max', 1], ['B_max', 1], ['Bz_min', 1], ['Dst_min', 0]].forEach(([k, p]) => {
      const v = S.num(d[k]);
      tr.insertCell().textContent = isNaN(v) ? '—' : p ? f1(v) : d3.format('.0f')(v);
    });
    tr.onclick = () => {
      const s = S.parseT(d.start), e = S.parseT(d.end) + 3600e3;
      const len = Math.max(7 * S.DAY, (e - s) * 2);
      document.querySelectorAll('#sw-method').forEach((sel) => (sel.value = CAT.method));
      S.method = CAT.method;
      S.openTab('explorer');
      S.setWindow((s + e) / 2 - len / 2, (s + e) / 2 + len / 2);
    };
  });
});

dash.draw('cat-count', (el) => {
  const rows = catRows();
  el.textContent = rows ? `${rows.length} ${rows.length === 1 ? 'interval' : 'intervals'}.` : '—';
});

const redrawCatalogue = () => ['catalogue', 'cat-count'].forEach((n) => dash.draw(n));
[['#cat-method', 'method'], ['#cat-class', 'cls'], ['#cat-level', 'level']].forEach(([q, key]) => {
  document.querySelectorAll(q).forEach((sel) => sel.addEventListener('change', () => {
    CAT[key] = sel.value;
    redrawCatalogue();
  }));
});
document.querySelectorAll('#catalogue th[data-sort]').forEach((th) => {
  th.setAttribute('aria-sort', th.dataset.sort === CAT.sort ? 'ascending' : 'none');
  th.addEventListener('click', () => {
    const k = th.dataset.sort;
    // a new column sorts most notable first: largest values, most negative Bz and Dst, earliest dates
    CAT.dir = CAT.sort === k ? -CAT.dir : ['duration_h', 'V_max', 'Np_max', 'B_max'].includes(k) ? -1 : 1;
    CAT.sort = k;
    document.querySelectorAll('#catalogue th[data-sort]').forEach((h) =>
      h.setAttribute('aria-sort', h.dataset.sort === k ? (CAT.dir > 0 ? 'ascending' : 'descending') : 'none'));
    redrawCatalogue();
  });
});

// Method comparison table
dash.draw('methods-table', (tb) => {
  tb.replaceChildren();
  const r = dash.data('methods');
  if (r.status === 'loading') return tableMessage(tb, 8, 'Loading…');
  if (r.status !== 'ok') return tableMessage(tb, 8, 'The method results could not be loaded.');
  const f2 = d3.format('.2f'), f1p = d3.format('.1%');
  r.data.forEach((d) => {
    const tr = tb.insertRow();
    tr.dataset.key = d.method;
    const c0 = tr.insertCell();
    c0.textContent = d.label;
    if (d.method === 'IF') c0.style.fontWeight = '600';
    const c1 = tr.insertCell();
    c1.className = 'sw-l';
    c1.textContent = d.best_setting;
    const v = (k, f) => (d[k] === null || d[k] === '' ? '—' : f(+d[k]));
    tr.insertCell().textContent = v('best_flagged', f1p);
    tr.insertCell().textContent = v('best_event_F1', f2);
    tr.insertCell().textContent = v('best_icme_recall', pct);
    tr.insertCell().textContent = v('best_match', pct);
    tr.insertCell().textContent = v('best_intense_recall', pct);
    tr.insertCell().textContent = v('eq_storm_recall', pct);
  });
});

// Horizontal bars: event F1 at the best setting
dash.draw('f1-bars', (el) => {
  const r = dash.data('methods');
  if (r.status !== 'loading') el.classList.remove('dash-skeleton');
  d3.select(el).selectAll('*').remove();
  el.textContent = '';
  if (r.status !== 'ok') {
    if (r.status === 'error') el.textContent = 'The method results could not be loaded.';
    return;
  }
  const rows = r.data.filter((d) => d.best_event_F1 !== null && d.best_event_F1 !== '').sort((a, b) => +b.best_event_F1 - +a.best_event_F1);
  const W = Math.max(el.clientWidth, 260), rh = 34, H = rows.length * rh + 8;
  const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H)
    .attr('role', 'img').attr('aria-label', 'Event F1 of each detector at its best setting, as horizontal bars');
  const probe = svg.append('g').style('font-size', '12px');
  const lw = d3.max(rows, (d) => probe.append('text').text(d.label).node().getComputedTextLength()) || 120;
  probe.remove();
  const ml = Math.ceil(lw) + 12, mr = 44;
  const x = d3.scaleLinear([0, d3.max(rows, (d) => +d.best_event_F1)], [ml, W - mr]);
  const top = rows[0];
  rows.forEach((d, i) => {
    const y = 4 + i * rh, lead = d === top;
    svg.append('text').attr('x', ml - 8).attr('y', y + rh / 2 + 1).attr('text-anchor', 'end')
      .style('fill', 'var(--color-fg)').style('font-weight', lead ? 600 : null).style('font-size', '12px').text(d.label);
    svg.append('rect').attr('x', ml).attr('y', y + 6).attr('width', x(+d.best_event_F1) - ml).attr('height', rh - 14)
      .style('fill', lead ? dash.colors[0] : 'var(--cds-chart-muted)')
      .attr('data-source', 'methods').attr('data-field', 'best_event_F1').attr('data-where', 'method=' + d.method);
    svg.append('text').attr('x', x(+d.best_event_F1) + 6).attr('y', y + rh / 2 + 1)
      .style('fill', 'var(--color-fg)').style('font-size', '12px')
      .attr('data-source', 'methods').attr('data-field', 'best_event_F1').attr('data-where', 'method=' + d.method)
      .text(d3.format('.2f')(+d.best_event_F1));
  });
});

// Threshold sweep: event F1 against share of hours flagged
dash.draw('sweep', {
  mount(el) {
    const wrap = d3.select(el).append('div').style('position', 'relative');
    return { wrap, svg: wrap.append('svg'), tip: wrap.append('div').attr('class', 'sw-tip').style('display', 'none') };
  },
  update(el, m) {
    const r = dash.data('sweep');
    if (r.status !== 'loading') el.classList.remove('dash-skeleton');
    m.svg.selectAll('*').remove();
    if (r.status !== 'ok') return;
    const W = Math.max(el.clientWidth, 260), H = 240, ml = 40, mr = 12, mt = 10, mb = 34;
    m.svg.attr('viewBox', `0 0 ${W} ${H}`).attr('height', H).attr('role', 'img')
      .attr('aria-label', 'Event F1 against the share of hours flagged, one line per detector');
    const rows = r.data.map((d) => ({ d, fx: +d.flagged * 100, fy: +d.event_F1 }));
    const x = d3.scaleLinear([0, d3.max(rows, (p) => p.fx) * 1.05], [ml, W - mr]);
    const y = d3.scaleLinear(d3.extent(rows, (p) => p.fy), [H - mb, mt]).nice();
    m.svg.append('g').attr('transform', `translate(0,${H - mb})`).call(d3.axisBottom(x).ticks(5).tickFormat((v) => v + '%'));
    m.svg.append('g').attr('transform', `translate(${ml},0)`).call(d3.axisLeft(y).ticks(5));
    m.svg.append('text').attr('x', (ml + W - mr) / 2).attr('y', H - 4).attr('text-anchor', 'middle').text('Hours flagged');
    d3.groups(rows, (p) => p.d.method).forEach(([meth, g]) => {
      g.sort((a, b) => a.fx - b.fx);
      const col = S.methodColor(meth);
      m.svg.append('path').datum(g).attr('d', d3.line().x((p) => x(p.fx)).y((p) => y(p.fy)))
        .style('fill', 'none').style('stroke', col).style('stroke-width', meth === 'IF' ? 2.4 : 1.4);
      g.forEach((p) => {
        const d = p.d;
        m.svg.append('circle').attr('cx', x(p.fx)).attr('cy', y(p.fy)).attr('r', 3.5).style('fill', col)
          .attr('data-source', 'sweep').attr('data-field', 'event_F1')
          .attr('data-where', 'method=' + encodeURIComponent(d.method) + '&setting=' + encodeURIComponent(d.setting))
          .on('pointerenter', () => {
            m.tip.selectAll('*').remove();
            m.tip.append('div').append('b').text(`${d.method}, ${d.setting}`);
            m.tip.append('div').text(`${d3.format('.1f')(p.fx)}% of hours flagged`);
            m.tip.append('div').text(`Event F1 ${d3.format('.2f')(p.fy)}`);
            m.tip.append('div').attr('class', 'sw-muted').text(`ICMEs found ${pct(+d.icme_recall)} · matching ${pct(+d.match)}`);
            const sc = el.clientWidth / W, tw = 190;
            let left = x(p.fx) * sc + 10;
            if (left + tw > el.clientWidth) left = x(p.fx) * sc - tw - 10;
            m.tip.style('display', null).style('left', `${Math.max(0, left)}px`).style('top', `${Math.max(0, y(p.fy) * sc - 30)}px`);
          })
          .on('pointerleave', () => m.tip.style('display', 'none'));
      });
    });
  },
});

// Origins table
dash.draw('class-table', (tb) => {
  tb.replaceChildren();
  const r = dash.data('class_stats');
  if (r.status === 'loading') return tableMessage(tb, 6, 'Loading…');
  if (r.status !== 'ok' || !r.data) return tableMessage(tb, 6, 'The interval catalogue could not be loaded.');
  r.data.forEach((d) => {
    const tr = tb.insertRow();
    tr.dataset.key = d.class;
    addDotCell(tr, d.class, d.class);
    tr.insertCell().textContent = d.n;
    tr.insertCell().textContent = d.storm_share === null ? '—' : pct(d.storm_share);
    tr.insertCell().textContent = d.intense_share === null ? '—' : pct(d.intense_share);
    tr.insertCell().textContent = d.median_dst === null ? '—' : d3.format('.0f')(d.median_dst);
    tr.insertCell().textContent = d.median_bz === null ? '—' : d3.format('.1f')(d.median_bz);
  });
});

const bzShare = (name, field) => dash.draw(name, (el) => {
  const r = dash.data('bz_rule');
  const v = r.status === 'ok' && r.data && r.data[0] ? r.data[0][field] : null;
  el.textContent = v === null || v === undefined ? '—' : pct(v);
});
bzShare('bz-in', 'storm_share_bz10');
bzShare('bz-out', 'storm_share_other');

// Scatter: minimum Bz against minimum Dst for Isolation Forest intervals
dash.draw('scatter', {
  mount(el) {
    const wrap = d3.select(el).append('div').style('position', 'relative');
    return { wrap, svg: wrap.append('svg'), tip: wrap.append('div').attr('class', 'sw-tip').style('display', 'none') };
  },
  update(el, m) {
    const r = dash.data('intervals');
    if (r.status !== 'loading') el.classList.remove('dash-skeleton');
    m.svg.selectAll('*').remove();
    if (r.status !== 'ok') return;
    const rows = r.data.filter((d) => d.method === 'IF' && d.Bz_min !== null && d.Bz_min !== '' && d.Dst_min !== null);
    const W = Math.max(el.clientWidth, 260), H = 260, ml = 44, mr = 12, mt = 10, mb = 34;
    m.svg.attr('viewBox', `0 0 ${W} ${H}`).attr('height', H).attr('role', 'img')
      .attr('aria-label', 'Minimum Bz against minimum Dst for each Isolation Forest interval, coloured by origin');
    const x = d3.scaleLinear([d3.min(rows, (d) => +d.Bz_min) - 2, Math.max(5, d3.max(rows, (d) => +d.Bz_min) + 1)], [ml, W - mr]);
    const y = d3.scaleLinear([d3.min(rows, (d) => +d.Dst_min) - 15, Math.max(10, d3.max(rows, (d) => +d.Dst_min) + 5)], [H - mb, mt]);
    m.svg.append('g').attr('transform', `translate(0,${H - mb})`).call(d3.axisBottom(x).ticks(6));
    m.svg.append('g').attr('transform', `translate(${ml},0)`).call(d3.axisLeft(y).ticks(5));
    m.svg.append('text').attr('x', (ml + W - mr) / 2).attr('y', H - 4).attr('text-anchor', 'middle').text('Minimum Bz in the interval (nT)');
    m.svg.append('line').attr('x1', x(-10)).attr('x2', x(-10)).attr('y1', mt).attr('y2', H - mb)
      .style('stroke', 'var(--cds-chart-reference)').style('stroke-dasharray', '3 3');
    m.svg.append('text').attr('x', x(-10) + 4).attr('y', mt + 10).text('Bz −10 nT');
    m.svg.append('line').attr('x1', ml).attr('x2', W - mr).attr('y1', y(-50)).attr('y2', y(-50))
      .style('stroke', 'var(--cds-chart-reference)').style('stroke-dasharray', '3 3');
    m.svg.append('text').attr('x', ml + 6).attr('y', y(-50) + 13).text('storm, Dst −50 nT');
    m.svg.append('text').attr('x', ml + 6).attr('y', mt + 4).text('Minimum Dst (nT)');
    rows.forEach((d) => {
      m.svg.append('circle').attr('cx', x(+d.Bz_min)).attr('cy', y(+d.Dst_min)).attr('r', 4)
        .style('fill', S.classColor(d.class)).style('fill-opacity', 0.85).style('stroke', 'var(--color-panel)')
        .attr('data-source', 'intervals').attr('data-field', 'Dst_min').attr('data-where', 'id=' + encodeURIComponent(d.id))
        .on('pointerenter', () => {
          m.tip.selectAll('*').remove();
          m.tip.append('div').append('b').text(d.start.replace('T', ' ') + ':00 UT');
          m.tip.append('div').text(d.class || 'not classified');
          m.tip.append('div').text(`Min Bz ${d3.format('.1f')(+d.Bz_min)} nT · Min Dst ${d.Dst_min} nT`);
          const sc = el.clientWidth / W, tw = 200;
          let left = x(+d.Bz_min) * sc + 10;
          if (left + tw > el.clientWidth) left = x(+d.Bz_min) * sc - tw - 10;
          m.tip.style('display', null).style('left', `${Math.max(0, left)}px`).style('top', `${Math.max(0, y(+d.Dst_min) * sc - 20)}px`);
        })
        .on('pointerleave', () => m.tip.style('display', 'none'));
    });
  },
});

// Stacked bars: storm drivers by level
dash.draw('drivers', (el) => {
  const r = dash.data('driver_counts');
  if (r.status !== 'loading') el.classList.remove('dash-skeleton');
  d3.select(el).selectAll('*').remove();
  if (r.status !== 'ok' || !r.data) return;
  const levels = [['severe', 'Severe (≤ −200 nT)'], ['intense', 'Intense (−100 to −199)'], ['moderate', 'Moderate (−50 to −99)']];
  const W = Math.max(el.clientWidth, 260), rh = 48, H = levels.length * rh + 6;
  const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H)
    .attr('role', 'img').attr('aria-label', 'Number of storms at each level, split by the structure that drove them');
  const totals = levels.map(([lv]) => d3.sum(r.data.filter((d) => d.level === lv), (d) => d.n));
  const narrow = W < 420, ml = narrow ? 8 : 150, mr = 64;
  const x = d3.scaleLinear([0, d3.max(totals)], [0, W - ml - mr]);
  levels.forEach(([lv, label], i) => {
    const y = 4 + i * rh, by = narrow ? y + 14 : y + 8, bh = narrow ? 22 : 26;
    svg.append('text').attr('x', narrow ? ml : ml - 10).attr('y', narrow ? y + 10 : y + 25)
      .attr('text-anchor', narrow ? 'start' : 'end').style('fill', 'var(--color-fg)').style('font-size', '12px').text(label);
    let acc = 0;
    r.data.filter((d) => d.level === lv && d.n > 0).forEach((d) => {
      const x0 = ml + x(acc), w = x(d.n);
      svg.append('rect').attr('x', x0).attr('y', by).attr('width', Math.max(0, w - 1)).attr('height', bh)
        .style('fill', S.classColor(d.driver))
        .attr('data-source', 'driver_counts').attr('data-field', 'n').attr('data-where', 'key=' + encodeURIComponent(d.key))
        .append('title').text(`${d.driver}: ${d.n}`);
      if (w >= 18) svg.append('text').attr('x', x0 + w / 2).attr('y', by + bh / 2 + 4).attr('text-anchor', 'middle')
        .style('fill', 'var(--color-fg)').style('font-size', '11px')
        .attr('data-source', 'driver_counts').attr('data-field', 'n').attr('data-where', 'key=' + encodeURIComponent(d.key)).text(d.n);
      acc += d.n;
    });
    svg.append('text').attr('x', ml + x(acc) + 6).attr('y', by + bh / 2 + 4).style('font-size', '12px').text(`${totals[i]} storms`);
  });
});
