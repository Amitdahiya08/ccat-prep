/* UI HELPERS for pages (import { h, md, ... } from '../ui.js'; also on ctx.ui).
 *
 * DOM:      h(tag, attrs, ...children) -> Element. attrs: class/className, style (obj|string), dataset (obj), on<Event> handlers,
 *           boolean attrs (hidden, disabled...), aria-*; children: strings, nodes, arrays, null/false skipped (strings are text, never HTML).
 *           html(str) -> DocumentFragment from TRUSTED html (e.g. md() output). clear(el), mount(el, ...children).
 * Markdown: md(text) -> safe HTML string (escapes everything first; headings, lists, blockquotes, bold/italic, `code`, ``` fences, tables, links).
 *           mdEl(text, className='prose') -> Element wrapping md(text).
 * Format:   fmtTime(sec) 'mm:ss' (or 'h:mm:ss'), fmtDate(iso), fmtDateTime(iso), fmtPct(0..1 or 0..100 via {ratio:true}), fmtNum, plural(n,'word'), initials(name)
 * Visual:   ring({value,size,stroke,color,label,sub}) -> .ring element (value 0-100); progressBar(value,{tone,small,label}) ;
 *           badge(text,tone) ; chip(text,{pressed,onClick}) ; icon(name) inline svg from ICONS ; spinner() ; skeleton(lines) ;
 *           emptyState(title,text,actionEl) ; errorCard(error,onRetry) ; tabs({items:[{id,label,render}],active,onChange}) ->Element
 *           card(title, body, {actions,className}) ; stat(label,value,sub) ; callout(tone,...children)
 * Overlays: toast(msg,'info'|'success'|'error') ; confirmDialog({title,message,confirmText,cancelText,danger}) -> Promise<boolean> ;
 *           modal({title,body,actions,wide}) -> {close, el}
 * Banner:   disclaimer() -> honest-disclaimer element (show on mocks, results, research).
 * Pages:    export async function render(root, ctx) {...}; export function destroy() {...} (optional). Add timers/listeners
 *           you create to destroy(). Use ctx.api (api.js), ctx.store, ctx.navigate('#/path'), ctx.params, ctx.query.
 */

const SVG_NS = 'http://www.w3.org/2000/svg';
const SVG_TAGS = new Set(['svg', 'path', 'circle', 'rect', 'line', 'polyline', 'polygon', 'g', 'text', 'defs', 'title']);

export function h(tag, attrs, ...children) {
  const el = SVG_TAGS.has(tag) ? document.createElementNS(SVG_NS, tag) : document.createElement(tag);
  if (attrs && (typeof attrs !== 'object' || attrs instanceof Node || Array.isArray(attrs))) {
    children.unshift(attrs);
    attrs = null;
  }
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === 'class' || key === 'className') el.setAttribute('class', value);
    else if (key === 'style' && typeof value === 'object') Object.assign(el.style, value);
    else if (key === 'dataset') Object.assign(el.dataset, value);
    else if (key.startsWith('on') && typeof value === 'function') el.addEventListener(key.slice(2).toLowerCase(), value);
    else if (value === true) el.setAttribute(key, '');
    else el.setAttribute(key, value);
  }
  append(el, children);
  return el;
}

function append(el, children) {
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
}

export function html(markup) {
  const t = document.createElement('template');
  t.innerHTML = markup;
  return t.content;
}
export function clear(el) { el.replaceChildren(); return el; }
export function mount(el, ...children) { el.replaceChildren(); append(el, children); return el; }

/* ---------- markdown (escape first, then add our own tags only) ---------- */
const escapeHtml = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
const SAFE_URL = /^(https?:\/\/|mailto:|#|\/|\.\/|\.\.\/)/i;

function inline(raw) {
  const codes = [];
  let s = escapeHtml(raw).replace(/`([^`]+)`/g, (_, c) => { codes.push(c); return `\u0000${codes.length - 1}\u0000`; });
  s = s.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (m, text, url) => {
    const plain = url.replace(/&amp;/g, '&');
    return SAFE_URL.test(plain) ? `<a href="${url}" target="_blank" rel="noopener noreferrer">${text}</a>` : m;
  });
  s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>').replace(/(^|[^*\w])\*([^*\s][^*]*)\*(?!\w)/g, '$1<em>$2</em>');
  s = s.replace(/(^|[^\w])_([^_\s][^_]*)_(?!\w)/g, '$1<em>$2</em>');
  return s.replace(/\u0000(\d+)\u0000/g, (_, i) => `<code>${codes[Number(i)]}</code>`);
}

const splitRow = (line) => line.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim());

export function md(text) {
  const lines = String(text ?? '').replace(/\r\n?/g, '\n').split('\n');
  const out = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i += 1; continue; }
    const fence = line.match(/^\s*```\s*([\w+-]*)/);
    if (fence) {
      const body = [];
      i += 1;
      while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) { body.push(lines[i]); i += 1; }
      i += 1;
      out.push(`<pre><code${fence[1] ? ` class="lang-${escapeHtml(fence[1])}"` : ''}>${escapeHtml(body.join('\n'))}</code></pre>`);
      continue;
    }
    const heading = line.match(/^(#{1,4})\s+(.*)$/);
    if (heading) { const n = Math.min(heading[1].length + 1, 5); out.push(`<h${n}>${inline(heading[2])}</h${n}>`); i += 1; continue; }
    if (/^\s*\|.*\|\s*$/.test(line) && /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(lines[i + 1] || '')) {
      const head = splitRow(line);
      i += 2;
      const rows = [];
      while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) { rows.push(splitRow(lines[i])); i += 1; }
      out.push(`<div class="table-wrap"><table class="table table-compact"><thead><tr>${head.map((c) => `<th>${inline(c)}</th>`).join('')}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${inline(c)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`);
      continue;
    }
    if (/^\s*>/.test(line)) {
      const quoted = [];
      while (i < lines.length && /^\s*>/.test(lines[i])) { quoted.push(lines[i].replace(/^\s*>\s?/, '')); i += 1; }
      out.push(`<blockquote>${md(quoted.join('\n'))}</blockquote>`);
      continue;
    }
    const list = line.match(/^\s*([-*+]|\d+[.)])\s+/);
    if (list) {
      const ordered = /\d/.test(list[1]);
      const items = [];
      while (i < lines.length && /^\s*([-*+]|\d+[.)])\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*([-*+]|\d+[.)])\s+/, ''));
        i += 1;
      }
      out.push(`<${ordered ? 'ol' : 'ul'}>${items.map((t) => `<li>${inline(t)}</li>`).join('')}</${ordered ? 'ol' : 'ul'}>`);
      continue;
    }
    const para = [];
    while (i < lines.length && lines[i].trim() && !/^\s*(```|>|#{1,4}\s|([-*+]|\d+[.)])\s)/.test(lines[i]) && !/^\s*\|.*\|\s*$/.test(lines[i])) { para.push(lines[i]); i += 1; }
    if (!para.length) { para.push(line); i += 1; }
    out.push(`<p>${para.map(inline).join('<br>')}</p>`);
  }
  return out.join('\n');
}
export function mdEl(text, className = 'prose') {
  const el = h('div', { class: className });
  el.innerHTML = md(text);
  return el;
}

/* ---------- formatters ---------- */
export function fmtTime(totalSeconds) {
  const s = Math.max(0, Math.floor(Number(totalSeconds) || 0));
  const hh = Math.floor(s / 3600);
  const mm = String(Math.floor((s % 3600) / 60)).padStart(2, '0');
  const ss = String(s % 60).padStart(2, '0');
  return hh ? `${hh}:${mm}:${ss}` : `${mm}:${ss}`;
}
export function fmtDate(value) {
  if (!value) return '—';
  const d = new Date(/^\d{4}-\d{2}-\d{2}$/.test(value) ? `${value}T00:00:00` : value);
  return Number.isNaN(d.getTime()) ? '—' : d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
}
export function fmtDateTime(value) {
  if (!value) return '—';
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? '—' : d.toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
}
export function fmtPct(value, { ratio = false, digits = 0 } = {}) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—';
  return `${(ratio ? Number(value) * 100 : Number(value)).toFixed(digits)}%`;
}
export const fmtNum = (n) => (n === null || n === undefined ? '—' : Number(n).toLocaleString());
export const plural = (n, word, many) => `${n} ${n === 1 ? word : (many || `${word}s`)}`;
export const initials = (name) => (String(name || '').trim().split(/\s+/).slice(0, 2).map((p) => p[0]).join('').toUpperCase() || '?');

/* ---------- icons (24px stroke icons) ---------- */
const svgIcon = (d) => `<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${d}</svg>`;
export const ICONS = {
  dashboard: svgIcon('<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>'),
  syllabus: svgIcon('<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z"/><path d="M4 19V5"/><path d="M9 8h6M9 12h6"/>'),
  topic: svgIcon('<path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4M9 12h7M9 16h7"/>'),
  research: svgIcon('<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>'),
  mocks: svgIcon('<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h4"/>'),
  instructions: svgIcon('<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.01"/>'),
  exam: svgIcon('<circle cx="12" cy="13" r="8"/><path d="M12 9v4l3 2M9 2h6"/>'),
  result: svgIcon('<path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0zM7 6H4a3 3 0 0 0 3 4M17 6h3a3 3 0 0 1-3 4"/>'),
  review: svgIcon('<path d="m5 12 4 4L19 6"/>'),
  analytics: svgIcon('<path d="M4 20V10M10 20V4M16 20v-8M22 20H2"/>'),
  attempts: svgIcon('<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5M12 7v5l3 2"/>'),
  plan: svgIcon('<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>'),
  profile: svgIcon('<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>'),
  settings: svgIcon('<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>'),
  flame: svgIcon('<path d="M12 22c4 0 7-2.8 7-6.6 0-2.4-1.2-4.2-2.6-5.8-.4 1.5-1.2 2.4-2.2 2.8C14.6 8 13.4 4.8 10.5 2 10.7 6 6 8.5 6 14.4 6 19 8.5 22 12 22z"/>'),
  sun: svgIcon('<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'),
  moon: svgIcon('<path d="M21 13A9 9 0 1 1 11 3a7 7 0 0 0 10 10z"/>'),
  menu: svgIcon('<path d="M4 6h16M4 12h16M4 18h16"/>'),
  calendar: svgIcon('<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>'),
  bookmark: svgIcon('<path d="M6 3h12v18l-6-4-6 4z"/>'),
  check: svgIcon('<path d="m5 12 4 4L19 6"/>'),
  alert: svgIcon('<path d="M12 3 2 20h20zM12 10v4M12 17v.01"/>'),
};
export const icon = (name) => html(ICONS[name] || '').firstElementChild;

/* ---------- visual builders ---------- */
export function ring({ value = 0, size = 96, stroke = 10, color, label, sub } = {}) {
  const v = Math.max(0, Math.min(100, Number(value) || 0));
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const wrap = h('div', { class: 'ring', style: { width: `${size}px`, height: `${size}px` }, role: 'img', 'aria-label': `${label || 'Progress'}: ${Math.round(v)}%` },
    h('svg', { width: size, height: size, viewBox: `0 0 ${size} ${size}` },
      h('circle', { class: 'ring-track', cx: size / 2, cy: size / 2, r, fill: 'none', 'stroke-width': stroke }),
      h('circle', { class: 'ring-fill', cx: size / 2, cy: size / 2, r, fill: 'none', 'stroke-width': stroke, 'stroke-linecap': 'round', 'stroke-dasharray': c, 'stroke-dashoffset': c * (1 - v / 100), style: color ? { stroke: color } : null })),
    h('div', { class: 'ring-label', style: { fontSize: `${Math.round(size / 4.2)}px` } }, `${Math.round(v)}%`, sub ? h('small', sub) : null));
  return wrap;
}
export function progressBar(value, { tone, small = false, label = 'Progress' } = {}) {
  const v = Math.max(0, Math.min(100, Number(value) || 0));
  return h('div', { class: `progress${small ? ' progress-sm' : ''}${tone ? ` progress-${tone}` : ''}`, role: 'progressbar', 'aria-valuemin': 0, 'aria-valuemax': 100, 'aria-valuenow': Math.round(v), 'aria-label': label },
    h('div', { class: 'progress-bar', style: { width: `${v}%` } }));
}
export const badge = (text, tone = 'muted') => h('span', { class: `badge badge-${tone}` }, text);
export function chip(text, { pressed, onClick } = {}) {
  return onClick
    ? h('button', { type: 'button', class: 'chip chip-btn', 'aria-pressed': String(!!pressed), onClick }, text)
    : h('span', { class: 'chip' }, text);
}
export const spinner = () => h('span', { class: 'spinner', role: 'status', 'aria-label': 'Loading' });
export function skeleton(lines = 3) {
  return h('div', { 'aria-busy': 'true', 'aria-label': 'Loading' }, h('div', { class: 'skeleton skeleton-card', style: { marginBottom: '1rem' } }), ...Array.from({ length: lines }, (_, i) => h('div', { class: 'skeleton skeleton-line', style: { width: `${95 - i * 15}%` } })));
}
export function emptyState(title, text, action) {
  return h('div', { class: 'empty' }, h('h3', title), h('p', text), action || null);
}
export function errorCard(error, onRetry) {
  return h('div', { class: 'callout callout-danger', role: 'alert' },
    h('div', { class: 'stack', style: { gap: '.5rem' } },
      h('strong', 'Something went wrong'),
      h('p', { class: 'mt-0' }, (error && (error.detail || error.message)) || 'Unknown error.'),
      onRetry ? h('div', h('button', { type: 'button', class: 'btn btn-secondary btn-sm', onClick: onRetry }, 'Try again')) : null));
}
export const callout = (tone, ...children) => h('div', { class: `callout callout-${tone}` }, h('div', ...children));
export function card(title, body, { actions, className = '' } = {}) {
  return h('section', { class: `card card-pad ${className}` }, title || actions ? h('div', { class: 'card-head' }, h('h2', { class: 'card-title' }, title), actions || null) : null, body);
}
export const stat = (label, value, sub) => h('div', { class: 'card card-pad stat' }, h('div', { class: 'stat-label' }, label), h('div', { class: 'stat-value' }, value), sub ? h('div', { class: 'stat-sub' }, sub) : null);

export function tabs({ items, active, onChange }) {
  let current = active || items[0].id;
  const bar = h('div', { class: 'tabs', role: 'tablist' });
  const panels = h('div');
  const rendered = new Set();
  const paint = () => {
    mount(bar, items.map((t) => h('button', { type: 'button', class: 'tab', role: 'tab', id: `tab-${t.id}`, 'aria-selected': String(t.id === current), 'aria-controls': `panel-${t.id}`, tabindex: t.id === current ? '0' : '-1', onClick: () => select(t.id), onKeydown: (e) => keyNav(e, t.id) }, t.label)));
    items.forEach((t) => {
      let panel = panels.querySelector(`#panel-${CSS.escape(t.id)}`);
      if (!panel) { panel = h('div', { class: 'tab-panel', role: 'tabpanel', id: `panel-${t.id}`, 'aria-labelledby': `tab-${t.id}` }); panels.append(panel); }
      panel.hidden = t.id !== current;
      if (t.id === current && !rendered.has(t.id)) { rendered.add(t.id); mount(panel, t.render ? t.render() : null); }
    });
  };
  const select = (id) => { current = id; paint(); bar.querySelector('[aria-selected="true"]')?.focus(); if (onChange) onChange(id); };
  const keyNav = (e, id) => {
    const idx = items.findIndex((t) => t.id === id);
    const next = e.key === 'ArrowRight' ? idx + 1 : e.key === 'ArrowLeft' ? idx - 1 : null;
    if (next === null) return;
    e.preventDefault();
    select(items[(next + items.length) % items.length].id);
  };
  paint();
  return h('div', bar, panels);
}

/* ---------- overlays ---------- */
export function toast(message, tone = 'info') {
  let region = document.getElementById('toast-region');
  if (!region) {
    region = h('div', { id: 'toast-region', class: 'toast-region', role: 'status', 'aria-live': 'polite' });
    document.body.append(region);
  }
  const el = h('div', { class: `toast${tone === 'success' ? ' toast-success' : tone === 'error' ? ' toast-error' : ''}` }, message);
  region.append(el);
  setTimeout(() => el.remove(), tone === 'error' ? 6000 : 3500);
}

export function modal({ title, body, actions = [], wide = false, dismissible = true } = {}) {
  const previous = document.activeElement;
  const backdrop = h('div', { class: 'modal-backdrop' });
  const dialog = h('div', { class: `modal${wide ? ' modal-wide' : ''}`, role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'modal-title', tabindex: '-1' },
    h('div', { class: 'modal-head' }, h('h2', { id: 'modal-title' }, title)),
    h('div', { class: 'modal-body' }, body),
    actions.length ? h('div', { class: 'modal-foot' }, actions) : null);
  backdrop.append(dialog);
  const close = () => { document.removeEventListener('keydown', onKey, true); backdrop.remove(); if (previous && previous.focus) previous.focus(); };
  function onKey(e) {
    if (e.key === 'Escape' && dismissible) { e.stopPropagation(); close(); return; }
    if (e.key !== 'Tab') return;
    const f = [...dialog.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')].filter((n) => !n.disabled);
    if (!f.length) return;
    if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
    else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
  }
  document.addEventListener('keydown', onKey, true);
  if (dismissible) backdrop.addEventListener('mousedown', (e) => { if (e.target === backdrop) close(); });
  document.body.append(backdrop);
  (dialog.querySelector('input, select, textarea') || dialog.querySelector('.btn-primary, .btn-danger') || dialog).focus();
  return { close, el: dialog };
}

export function confirmDialog({ title = 'Are you sure?', message = '', confirmText = 'Confirm', cancelText = 'Cancel', danger = false } = {}) {
  return new Promise((resolve) => {
    const done = (v) => { m.close(); resolve(v); };
    const m = modal({
      title,
      body: typeof message === 'string' ? h('p', { class: 'mt-0' }, message) : message,
      actions: [
        h('button', { type: 'button', class: 'btn btn-secondary', onClick: () => done(false) }, cancelText),
        h('button', { type: 'button', class: `btn ${danger ? 'btn-danger' : 'btn-primary'}`, onClick: () => done(true) }, confirmText),
      ],
    });
    m.el.parentElement.addEventListener('mousedown', (e) => { if (e.target === m.el.parentElement) resolve(false); });
    m.el.addEventListener('keydown', (e) => { if (e.key === 'Escape') resolve(false); });
  });
}

export const DISCLAIMER_TEXT = 'Questions are original practice items modelled on reported C-CAT patterns, not copies of past papers. "Repeat rate" refers to high-yield question patterns that reappear across these mocks.';
export function disclaimer() {
  return h('div', { class: 'disclaimer', role: 'note' }, h('strong', 'Honest note: '), DISCLAIMER_TEXT);
}
