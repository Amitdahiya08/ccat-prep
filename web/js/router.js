// Hash router: lazy-imports js/pages/<page>.js, calls render(root, ctx) and the previous page's destroy().
import { h, mount, emptyState, errorCard } from './ui.js';
import { matchRoute } from './routes.js';
import { api } from './api.js';
import { store } from './store.js';
import * as ui from './ui.js';

let current = null;
let token = 0;
const loadedCss = new Set();

export function navigate(hash) {
  if (location.hash === hash) window.dispatchEvent(new HashChangeEvent('hashchange'));
  else location.hash = hash;
}

function parseHash() {
  const raw = location.hash.replace(/^#/, '') || '/';
  const [path, query = ''] = raw.split('?');
  return { path: path.startsWith('/') ? path : `/${path}`, query: Object.fromEntries(new URLSearchParams(query)) };
}

function loadCss(name) {
  if (!name || loadedCss.has(name)) return;
  loadedCss.add(name);
  document.head.append(h('link', { rel: 'stylesheet', href: `/css/${name}.css` }));
}

async function pageExists(url) {
  try { return (await fetch(url, { cache: 'no-store' })).status !== 404; } catch { return true; }
}

function placeholder(route) {
  return h('div', { class: 'page' }, h('div', { class: 'card card-pad' },
    emptyState('This page is not built yet', `“${route.title}” (js/pages/${route.page}.js) has not been added to this build.`,
      h('a', { class: 'btn btn-primary', href: '#/' }, 'Back to dashboard'))));
}

export function startRouter({ root, onRoute }) {
  async function handle() {
    const my = ++token;
    const { path, query } = parseHash();
    if (current && current.module && typeof current.module.destroy === 'function') {
      try { current.module.destroy(); } catch (e) { console.error('destroy failed', e); }
    }
    current = null;
    window.scrollTo(0, 0);
    const match = matchRoute(path);
    if (!match) {
      onRoute({ route: null, path });
      document.title = 'Not found · CCAT Prep';
      mount(root, h('div', { class: 'page' }, h('div', { class: 'card card-pad' }, emptyState('Page not found', `There is no page at “${path}”.`, h('a', { class: 'btn btn-primary', href: '#/' }, 'Go to dashboard')))));
      return;
    }
    const { route, params } = match;
    onRoute({ route, path });
    document.title = `${route.title} · CCAT Prep`;
    mount(root, h('div', { class: 'page' }, ui.skeleton(3)));
    const url = `/js/pages/${route.page}.js`;
    let module;
    try {
      module = await import(url);
    } catch (error) {
      if (my !== token) return;
      if (!(await pageExists(url))) { mount(root, placeholder(route)); return; }
      console.error(`Failed to load ${url}`, error);
      mount(root, h('div', { class: 'page' }, errorCard({ message: `The ${route.title} page failed to load: ${error.message}` }, () => handle())));
      return;
    }
    if (my !== token) return;
    loadCss(route.css);
    current = { module, route };
    const ctx = { params, query, api, ui, store, navigate, route };
    root.replaceChildren();
    try {
      await module.render(root, ctx);
    } catch (error) {
      if (my !== token) return;
      console.error(`Error rendering ${route.page}`, error);
      mount(root, h('div', { class: 'page' }, errorCard(error, () => handle())));
    }
    root.focus({ preventScroll: true });
  }
  window.addEventListener('hashchange', handle);
  handle();
}
