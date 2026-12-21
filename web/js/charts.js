/* DEPENDENCY-FREE CHART HELPERS (hand-written SVG/CSS; styles live in css/results.css, colours come from theme variables).
 * Every chart returns a <figure class="chart"> with an aria-labelled graphic, native hover/focus tooltips (<title>) and a
 * collapsible data table as the text alternative.
 *   lineChart({title, series:[{name, tone:1|2, points:[{label, value, tip}]}], yMax=100, unit='%'})
 *   groupedBar({title, categories:[{label, values:[{name, value, tone:'ok'|'bad'|'skip'|1|2}]}], max?})
 *   donut({title, slices:[{label, value, tone}], centerText, centerSub})
 *   hBars({title, rows:[{label, value(0-100), display?, href?, sub?}]})   (HTML/CSS bars; tone from the value)
 */
import { h } from './ui.js';

const toneClass = (tone) => `ch-${tone}`;
const round = (n) => Math.round(n * 10) / 10;

function dataTable(caption, headers, rows) {
  return h('details', { class: 'chart-data' },
    h('summary', 'View data as a table'),
    h('div', { class: 'table-wrap' },
      h('table', { class: 'table table-compact' },
        h('caption', { class: 'sr-only' }, caption),
        h('thead', h('tr', headers.map((t) => h('th', { scope: 'col' }, t)))),
        h('tbody', rows.map((r) => h('tr', r.map((c) => h('td', c))))))));
}

function legend(items) {
  return h('ul', { class: 'chart-legend' }, items.map((it) => h('li', h('span', { class: `swatch ${toneClass(it.tone)}`, 'aria-hidden': 'true' }), it.label)));
}

function figure(title, desc, graphic, extra) {
  return h('figure', { class: 'chart' }, h('figcaption', { class: 'chart-title' }, title), h('div', { role: 'img', 'aria-label': `${title}. ${desc}` }, graphic), extra);
}

export function lineChart({ title, series, yMax = 100, unit = '%' }) {
  const W = 640; const H = 260; const L = 44; const R = 16; const T = 14; const B = 40;
  const count = Math.max(...series.map((s) => s.points.length), 0);
  const x = (i) => (count <= 1 ? (L + W - R) / 2 : L + ((W - L - R) * i) / (count - 1));
  const y = (v) => T + (H - T - B) * (1 - Math.max(0, Math.min(yMax, v)) / yMax);
  const svg = h('svg', { class: 'chart-svg', viewBox: `0 0 ${W} ${H}`, 'aria-hidden': 'true', focusable: 'false' });
  [0, 0.25, 0.5, 0.75, 1].forEach((f) => {
    const gy = y(yMax * f);
    svg.append(h('line', { class: 'ch-grid', x1: L, x2: W - R, y1: gy, y2: gy }), h('text', { class: 'ch-text', x: L - 8, y: gy + 4, 'text-anchor': 'end' }, `${round(yMax * f)}${unit}`));
  });
  const labels = (series[0] ? series[0].points : []).map((p) => p.label);
  const step = Math.ceil(count / 8) || 1;
  labels.forEach((label, i) => { if (i % step === 0 || i === count - 1) svg.append(h('text', { class: 'ch-text', x: x(i), y: H - B + 18, 'text-anchor': 'middle' }, label)); });
  series.forEach((s, si) => {
    const coords = s.points.map((p, i) => [x(i), y(p.value)]);
    if (coords.length > 1) svg.append(h('polyline', { class: `ch-line ${toneClass(s.tone)}${si ? ' ch-dash' : ''}`, points: coords.map((c) => c.join(',')).join(' ') }));
    s.points.forEach((p, i) => {
      const [cx, cy] = coords[i];
      const dot = si ? h('rect', { class: `ch-fill ${toneClass(s.tone)}`, x: cx - 5, y: cy - 5, width: 10, height: 10, tabindex: '0' }, h('title', p.tip || `${s.name}: ${round(p.value)}${unit}`))
        : h('circle', { class: `ch-fill ${toneClass(s.tone)}`, cx, cy, r: 5.5, tabindex: '0' }, h('title', p.tip || `${s.name}: ${round(p.value)}${unit}`));
      svg.append(dot);
    });
  });
  const table = dataTable(title, ['Attempt', ...series.map((s) => s.name)], labels.map((label, i) => [label, ...series.map((s) => (s.points[i] ? `${round(s.points[i].value)}${unit}` : '—'))]));
  const desc = series.map((s) => `${s.name}: ${s.points.map((p) => `${round(p.value)}${unit}`).join(', ') || 'no data'}`).join('. ');
  return figure(title, desc, svg, [series.length > 1 ? legend(series.map((s) => ({ tone: s.tone, label: s.name }))) : null, table]);
}

export function groupedBar({ title, categories, max }) {
  const W = 640; const H = 240; const L = 40; const R = 12; const T = 14; const B = 40;
  const top = max || Math.max(1, ...categories.flatMap((c) => c.values.map((v) => v.value)));
  const y = (v) => T + (H - T - B) * (1 - v / top);
  const svg = h('svg', { class: 'chart-svg', viewBox: `0 0 ${W} ${H}`, 'aria-hidden': 'true', focusable: 'false' });
  [0, 0.5, 1].forEach((f) => {
    const gy = y(top * f);
    svg.append(h('line', { class: 'ch-grid', x1: L, x2: W - R, y1: gy, y2: gy }), h('text', { class: 'ch-text', x: L - 6, y: gy + 4, 'text-anchor': 'end' }, String(Math.round(top * f))));
  });
  const groupW = (W - L - R) / categories.length;
  categories.forEach((cat, ci) => {
    const barW = Math.min(46, (groupW * 0.8) / cat.values.length);
    const start = L + groupW * ci + (groupW - barW * cat.values.length) / 2;
    cat.values.forEach((v, vi) => {
      const bx = start + barW * vi;
      const by = y(v.value);
      svg.append(h('rect', { class: `ch-fill ${toneClass(v.tone)}`, x: bx + 2, y: by, width: barW - 4, height: Math.max(0, H - B - by), rx: 3, tabindex: '0' }, h('title', `${cat.label} · ${v.name}: ${v.value}`)),
        h('text', { class: 'ch-text ch-value', x: bx + barW / 2, y: by - 4, 'text-anchor': 'middle' }, String(v.value)));
    });
    svg.append(h('text', { class: 'ch-text', x: L + groupW * ci + groupW / 2, y: H - B + 18, 'text-anchor': 'middle' }, cat.label));
  });
  const names = categories[0] ? categories[0].values.map((v) => ({ tone: v.tone, label: v.name })) : [];
  const table = dataTable(title, ['Group', ...names.map((n) => n.label)], categories.map((c) => [c.label, ...c.values.map((v) => String(v.value))]));
  const desc = categories.map((c) => `${c.label}: ${c.values.map((v) => `${v.name} ${v.value}`).join(', ')}`).join('. ');
  return figure(title, desc, svg, [legend(names), table]);
}

export function donut({ title, slices, centerText, centerSub }) {
  const S = 180; const stroke = 26; const r = (S - stroke) / 2; const c = 2 * Math.PI * r;
  const total = slices.reduce((sum, s) => sum + s.value, 0);
  const svg = h('svg', { class: 'chart-svg chart-donut', viewBox: `0 0 ${S} ${S}`, 'aria-hidden': 'true', focusable: 'false' },
    h('circle', { class: 'ch-track', cx: S / 2, cy: S / 2, r, fill: 'none', 'stroke-width': stroke }));
  let offset = 0;
  slices.filter((s) => s.value > 0).forEach((s) => {
    const len = (s.value / total) * c;
    svg.append(h('circle', { class: `ch-ring ${toneClass(s.tone)}`, cx: S / 2, cy: S / 2, r, fill: 'none', 'stroke-width': stroke, 'stroke-dasharray': `${len} ${c - len}`, 'stroke-dashoffset': -offset, transform: `rotate(-90 ${S / 2} ${S / 2})`, tabindex: '0' }, h('title', `${s.label}: ${s.value}`)));
    offset += len;
  });
  const middle = h('div', { class: 'donut-wrap' }, svg, h('div', { class: 'donut-center' }, h('strong', centerText || String(total)), centerSub ? h('small', centerSub) : null));
  const desc = slices.map((s) => `${s.label} ${s.value}`).join(', ');
  const table = dataTable(title, ['Segment', 'Count'], slices.map((s) => [s.label, String(s.value)]));
  return figure(title, desc, middle, [legend(slices.map((s) => ({ tone: s.tone, label: `${s.label} (${s.value})` }))), table]);
}

const barTone = (v) => (v >= 70 ? 'ok' : v >= 50 ? 'warn' : 'bad');
const barWord = (v) => (v >= 70 ? 'strong' : v >= 50 ? 'average' : 'weak');

export function hBars({ title, rows, empty = 'No data yet.' }) {
  if (!rows.length) return h('p', { class: 'hint' }, empty);
  return h('ul', { class: 'hbars', 'aria-label': title }, rows.map((row) => {
    const v = Math.max(0, Math.min(100, Number(row.value) || 0));
    const name = row.href ? h('a', { href: row.href }, row.label) : row.label;
    return h('li', { class: 'hbar' },
      h('div', { class: 'hbar-top' }, h('span', { class: 'hbar-label' }, name), h('span', { class: 'hbar-value' }, row.display || `${round(v)}%`, h('span', { class: 'sr-only' }, ` (${barWord(v)})`))),
      h('div', { class: 'hbar-track', 'aria-hidden': 'true' }, h('div', { class: `hbar-fill ${toneClass(barTone(v))}`, style: { width: `${v}%` } })),
      row.sub ? h('div', { class: 'hint' }, row.sub) : null);
  }));
}
