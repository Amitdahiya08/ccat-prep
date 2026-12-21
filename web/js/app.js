// Boot: theme, profile, shell layout (sidebar/topbar/bottom bar), router, first-run welcome.
import { api } from './api.js';
import { store, applyTheme, effectiveTheme, daysUntil, storage } from './store.js';
import { ROUTES } from './routes.js';
import { startRouter, navigate } from './router.js';
import { h, mount, icon, ICONS, initials, modal, toast, plural, disclaimer } from './ui.js';

const root = document.getElementById('app');
let mainEl;
let navLinks = [];
let bottomLinks = [];
let topbarSlot;
let closeMenuOutside = () => {};

applyTheme(storage.get('theme', 'system'));

function navGroups() {
  const groups = new Map();
  ROUTES.filter((r) => r.nav).forEach((r) => {
    if (!groups.has(r.nav.group)) groups.set(r.nav.group, []);
    groups.get(r.nav.group).push(r);
  });
  return groups;
}

function iconSpan(svgString) {
  const span = h('span', { 'aria-hidden': 'true', style: { display: 'contents' } });
  span.innerHTML = svgString;
  return span;
}

function buildShell() {
  const groups = navGroups();
  const sidebar = h('aside', { class: 'sidebar', id: 'sidebar' },
    h('a', { class: 'brand', href: '#/', 'aria-label': 'CCAT Prep home' }, h('span', { class: 'brand-mark' }, 'CC'), 'CCAT Prep'),
    h('nav', { 'aria-label': 'Main navigation', class: 'stack', style: { gap: '.75rem' } },
      [...groups].map(([title, routes]) => h('div', { class: 'nav-group', role: 'group', 'aria-label': title },
        h('div', { class: 'nav-title' }, title),
        routes.map((r) => {
          const a = h('a', { class: 'nav-link', href: `#${r.path}`, dataset: { path: r.path } }, iconSpan(r.nav.icon), r.nav.label);
          navLinks.push(a);
          return a;
        })))),
    h('div', { class: 'sidebar-foot' }, 'Practice items are original. Local-only, works offline.'));

  const menuBtn = h('button', { type: 'button', class: 'btn btn-ghost btn-icon menu-btn', 'aria-label': 'Open navigation', 'aria-controls': 'sidebar', 'aria-expanded': 'false', onClick: () => toggleNav() }, icon('menu'));
  topbarSlot = h('div', { class: 'row', style: { gap: '.6rem' } });
  const topbar = h('header', { class: 'topbar', role: 'banner' }, menuBtn, h('div', { class: 'spacer' }), topbarSlot);

  mainEl = h('main', { class: 'main', id: 'main', tabindex: '-1', 'aria-label': 'Page content' });

  const bottom = h('nav', { class: 'bottombar', 'aria-label': 'Quick navigation' },
    ROUTES.filter((r) => r.bottom).map((r) => {
      const a = h('a', { href: `#${r.path}`, dataset: { path: r.path } }, iconSpan(r.nav.icon), r.nav.label);
      bottomLinks.push(a);
      return a;
    }));

  mount(root, sidebar, topbar, mainEl, bottom);
  sidebar.addEventListener('click', (e) => { if (e.target.closest('a')) toggleNav(false); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && document.body.classList.contains('nav-open')) { toggleNav(false); menuBtn.focus(); } });
  function toggleNav(force) {
    const open = force === undefined ? !document.body.classList.contains('nav-open') : force;
    document.body.classList.toggle('nav-open', open);
    menuBtn.setAttribute('aria-expanded', String(open));
  }
  document.addEventListener('click', (e) => {
    if (document.body.classList.contains('nav-open') && !e.target.closest('#sidebar') && !e.target.closest('.menu-btn')) toggleNav(false);
  });
}

function renderTopbar() {
  const { profile, streak, daysToExam } = store.get();
  const dark = effectiveTheme() === 'dark';
  const items = [];
  items.push(h('span', { class: 'chip streak-chip', title: `Longest streak: ${streak.longest || 0} days` }, icon('flame'), h('span', {}, plural(streak.current || 0, 'day'), h('span', { class: 'sr-only' }, ' study streak'))));
  if (daysToExam !== null) {
    items.push(h('a', { class: 'chip hide-sm', href: '#/profile', title: 'Change your exam date in Profile' }, icon('calendar'),
      daysToExam > 0 ? `${plural(daysToExam, 'day')} to exam` : daysToExam === 0 ? 'Exam day' : 'Exam date passed'));
  }
  items.push(h('button', { type: 'button', class: 'btn btn-ghost btn-icon', 'aria-label': dark ? 'Switch to light theme' : 'Switch to dark theme', title: 'Toggle theme', onClick: toggleTheme }, icon(dark ? 'sun' : 'moon')));

  const menu = h('div', { class: 'menu', role: 'menu', hidden: true },
    h('div', { style: { padding: '.5rem .75rem' } }, h('strong', profile && profile.name ? profile.name : 'Guest'), h('div', { class: 'hint' }, profile && profile.target_course ? profile.target_course : 'Set a target course in Profile')),
    h('a', { href: '#/profile', role: 'menuitem' }, 'Profile'),
    h('a', { href: '#/settings', role: 'menuitem' }, 'Settings'));
  const avatar = h('button', { type: 'button', class: 'avatar', 'aria-haspopup': 'menu', 'aria-expanded': 'false', 'aria-label': 'Account menu', onClick: () => setMenu(menu.hidden) }, initials(profile && profile.name));
  function setMenu(open) { menu.hidden = !open; avatar.setAttribute('aria-expanded', String(open)); }
  menu.addEventListener('click', () => setMenu(false));
  const wrap = h('div', { class: 'menu-wrap' }, avatar, menu);
  closeMenuOutside = (e) => { if (!wrap.contains(e.target)) setMenu(false); };
  wrap.addEventListener('keydown', (e) => { if (e.key === 'Escape') { setMenu(false); avatar.focus(); } });
  items.push(wrap);
  mount(topbarSlot, items);
}

async function toggleTheme() {
  const next = effectiveTheme() === 'dark' ? 'light' : 'dark';
  applyTheme(next);
  renderTopbar();
  const profile = store.get().profile;
  if (profile) {
    try { store.set({ profile: await api.saveProfile({ ...profile, theme: next }) }); } catch { /* theme is still saved locally */ }
  }
}

function setActive({ route }) {
  const active = route ? (route.activePath || route.path) : null;
  [...navLinks, ...bottomLinks].forEach((a) => {
    if (a.dataset.path === active) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  });
  document.body.classList.toggle('exam-mode', !!(route && route.examMode));
}

async function loadProfileAndStreak() {
  try {
    const profile = await api.getProfile();
    store.set({ profile, daysToExam: daysUntil(profile.exam_date) });
  } catch (e) {
    console.warn('Profile unavailable', e.message);
  }
  try {
    const dash = await api.dashboard();
    store.set({ streak: { current: dash.streak || 0, longest: dash.longest_streak || 0 } });
  } catch { /* dashboard endpoint may not be ready; keep zero streak */ }
}

function welcomeIfNeeded() {
  const profile = store.get().profile;
  if (!profile || profile.name || storage.get('welcome_skipped')) return;
  const name = h('input', { class: 'input', id: 'w-name', autocomplete: 'name', placeholder: 'Your name' });
  const course = h('select', { class: 'select', id: 'w-course' }, ['PG-DAC', 'PG-DBDA', 'PG-DESD', 'PG-DITISS', 'Other'].map((c) => h('option', { value: c }, c)));
  const date = h('input', { class: 'input', id: 'w-date', type: 'date' });
  const save = async () => {
    try {
      const saved = await api.saveProfile({ ...profile, name: name.value.trim(), target_course: course.value, exam_date: date.value || null });
      store.set({ profile: saved, daysToExam: daysUntil(saved.exam_date) });
      renderTopbar();
      m.close();
      toast('Welcome aboard! Your profile is saved.', 'success');
    } catch (e) { toast(e.detail || e.message, 'error'); }
  };
  const m = modal({
    title: 'Welcome to CCAT Prep',
    body: h('form', { onSubmit: (e) => { e.preventDefault(); save(); } },
      h('p', { class: 'muted mt-0' }, 'Tell us a little so we can personalise your plan. You can change this any time in Profile.'),
      h('div', { class: 'field' }, h('label', { for: 'w-name' }, 'Name'), name),
      h('div', { class: 'field' }, h('label', { for: 'w-course' }, 'Target course'), course),
      h('div', { class: 'field' }, h('label', { for: 'w-date' }, 'Exam date (optional)'), date, h('span', { class: 'hint' }, 'Drives the days-to-exam counter.')),
      disclaimer()),
    actions: [
      h('button', { type: 'button', class: 'btn btn-ghost', onClick: () => { storage.set('welcome_skipped', true); m.close(); } }, 'Skip for now'),
      h('button', { type: 'button', class: 'btn btn-primary', onClick: save }, 'Get started'),
    ],
    dismissible: false,
  });
}

async function boot() {
  buildShell();
  document.addEventListener('click', (e) => closeMenuOutside(e));
  renderTopbar();
  store.subscribe(() => renderTopbar());
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', renderTopbar);
  await loadProfileAndStreak();
  renderTopbar();
  startRouter({ root: mainEl, onRoute: setActive });
  welcomeIfNeeded();
  window.addEventListener('ccat:streak-changed', loadProfileAndStreak);
}

boot();
export { navigate, ICONS };
