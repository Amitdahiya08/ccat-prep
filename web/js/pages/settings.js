// Settings: theme, max violations, timer display, JSON export, typed-RESET data wipe, honest "About this content".
import { h, mount, errorCard, card, callout } from '../ui.js';
import { applyTheme, storage } from '../store.js';

const THEMES = [['light', 'Light'], ['dark', 'Dark'], ['system', 'System']];
const MIN_VIOLATIONS = 1;
const MAX_VIOLATIONS = 10;

export async function render(root, ctx) {
  const { api, store, ui } = ctx;
  let profile;
  try { profile = await api.getProfile(); } catch (e) { mount(root, h('div', { class: 'page' }, errorCard(e, () => render(root, ctx)))); return; }
  const saveField = async (patch, msg) => {
    try {
      profile = await api.saveProfile(patch);
      store.set({ profile });
      ui.toast(msg, 'success');
      return true;
    } catch (e) { ui.toast(e.detail || e.message, 'error'); return false; }
  };

  // theme
  const themeGroup = h('div', { class: 'segmented', role: 'group', 'aria-label': 'Theme' });
  const paintTheme = () => themeGroup.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.value === store.get().theme)));
  THEMES.forEach(([value, label]) => themeGroup.append(h('button', { type: 'button', dataset: { value }, onClick: async () => { applyTheme(value); paintTheme(); await saveField({ theme: value }, 'Theme saved.'); } }, label)));
  paintTheme();

  // daily goal
  const goal = h('input', { class: 'input', id: 's-goal', type: 'number', min: 0, max: 1440, step: 5, value: profile.daily_goal_min ?? 60, style: { maxWidth: '10rem' }, 'aria-describedby': 's-goal-err' });
  const goalErr = h('div', { class: 'error-text', id: 's-goal-err', role: 'alert', hidden: true });
  const goalForm = h('form', { novalidate: true, onSubmit: async (e) => {
    e.preventDefault();
    const n = Number(goal.value);
    const bad = goal.value === '' || !Number.isInteger(n) || n < 0 || n > 1440;
    goalErr.hidden = !bad; goalErr.textContent = bad ? 'Enter whole minutes between 0 and 1440.' : '';
    if (bad) { goal.setAttribute('aria-invalid', 'true'); return; }
    goal.removeAttribute('aria-invalid');
    await saveField({ daily_goal_min: n }, 'Daily goal saved.');
  } }, h('div', { class: 'field' }, h('label', { for: 's-goal' }, 'Daily study goal (minutes)'), goal, goalErr), h('button', { class: 'btn btn-primary', type: 'submit' }, 'Save goal'));

  // max violations
  const viol = h('input', { class: 'input', id: 's-viol', type: 'number', min: MIN_VIOLATIONS, max: MAX_VIOLATIONS, step: 1, value: Math.min(MAX_VIOLATIONS, Math.max(MIN_VIOLATIONS, profile.max_violations ?? 3)), style: { maxWidth: '10rem' }, 'aria-describedby': 's-viol-hint s-viol-err' });
  const violErr = h('div', { class: 'error-text', id: 's-viol-err', role: 'alert', hidden: true });
  const violForm = h('form', { novalidate: true, onSubmit: async (e) => {
    e.preventDefault();
    const n = Number(viol.value);
    const bad = viol.value === '' || !Number.isInteger(n) || n < MIN_VIOLATIONS || n > MAX_VIOLATIONS;
    violErr.hidden = !bad; violErr.textContent = bad ? `Enter a whole number from ${MIN_VIOLATIONS} to ${MAX_VIOLATIONS}.` : '';
    if (bad) { viol.setAttribute('aria-invalid', 'true'); return; }
    viol.removeAttribute('aria-invalid');
    await saveField({ max_violations: n }, 'Violation limit saved.');
  } }, h('div', { class: 'field' }, h('label', { for: 's-viol' }, 'Maximum violations before auto-submit'), viol,
    h('div', { class: 'hint', id: 's-viol-hint' }, 'In a mock, leaving fullscreen or switching tabs counts as a violation. When the count reaches this limit the mock is submitted automatically. Default 3; applies to mocks you start after saving.'), violErr),
  h('button', { class: 'btn btn-primary', type: 'submit' }, 'Save limit'));

  // timer visibility
  const timerToggle = h('input', { type: 'checkbox', id: 's-timer', checked: storage.get('exam_show_timer', true) !== false });
  timerToggle.addEventListener('change', () => { storage.set('exam_show_timer', timerToggle.checked); ui.toast(timerToggle.checked ? 'Timer will be shown in mocks.' : 'Timer hidden in mocks (it still runs).', 'success'); });
  const timerRow = h('label', { class: 'checkbox-row', for: 's-timer' }, timerToggle, h('span', {}, 'Show the countdown timer in mocks'));

  // export
  const exportBtn = h('button', { type: 'button', class: 'btn btn-secondary', onClick: async () => {
    exportBtn.disabled = true;
    try {
      const names = ['profile', 'dashboard', 'syllabus', 'plan', 'bookmarks', 'attempts', 'analytics'];
      const calls = { profile: api.getProfile, dashboard: api.dashboard, syllabus: api.syllabus, plan: api.plan, bookmarks: api.bookmarks, attempts: api.attempts, analytics: api.analytics };
      const results = await Promise.allSettled(names.map((n) => calls[n]()));
      const out = { exported_at: new Date().toISOString(), app: 'ccat-prep' };
      names.forEach((n, i) => { out[n] = results[i].status === 'fulfilled' ? results[i].value : { error: results[i].reason.message }; });
      const url = URL.createObjectURL(new Blob([JSON.stringify(out, null, 2)], { type: 'application/json' }));
      const a = h('a', { href: url, download: `ccat-prep-progress-${new Date().toISOString().slice(0, 10)}.json` });
      document.body.append(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      ui.toast('Progress exported.', 'success');
    } catch (e) { ui.toast(e.message, 'error'); } finally { exportBtn.disabled = false; }
  } }, 'Download progress (JSON)');

  // reset
  const confirmInput = h('input', { class: 'input', id: 's-reset', autocomplete: 'off', placeholder: 'RESET', style: { maxWidth: '14rem' }, 'aria-describedby': 's-reset-hint' });
  const resetBtn = h('button', { type: 'submit', class: 'btn btn-danger', disabled: true }, 'Reset my progress');
  confirmInput.addEventListener('input', () => { resetBtn.disabled = confirmInput.value !== 'RESET'; });
  const resetForm = h('form', { onSubmit: async (e) => {
    e.preventDefault();
    if (confirmInput.value !== 'RESET') return;
    const ok = await ui.confirmDialog({ title: 'Reset all progress?', message: 'This deletes topic progress, notes, quiz and mock attempts, bookmarks and plan ticks. Your profile and settings stay. This cannot be undone.', confirmText: 'Reset', danger: true });
    if (!ok) return;
    resetBtn.disabled = true;
    try {
      await api.resetData();
      confirmInput.value = '';
      store.set({ streak: { current: 0, longest: 0 } });
      ui.toast('Progress reset.', 'success');
    } catch (ex) { ui.toast(ex.detail || ex.message, 'error'); resetBtn.disabled = confirmInput.value !== 'RESET'; }
  } }, h('div', { class: 'field' }, h('label', { for: 's-reset' }, 'Type RESET to enable the button'), confirmInput, h('div', { class: 'hint', id: 's-reset-hint' }, 'Capital letters, exactly RESET.')), resetBtn);

  const about = h('div', {},
    h('ul', { class: 'about-list' },
      h('li', {}, 'All questions are original practice questions written for this app, modelled on the pattern candidates report for C-CAT. They are not real past papers and are not copied from any.'),
      h('li', {}, 'The "repeat rate" in a mock means how many of its questions come back from earlier mocks, as spaced revision of facts that real papers tend to re-ask. It is not a prediction that those exact questions will appear.'),
      h('li', {}, 'The mock screen lock (fullscreen, tab-switch and copy detection) is best-effort. A browser cannot fully prevent switching away, so treat it as practice for exam discipline, not as proctoring.'),
      h('li', {}, 'Scores here are for self-assessment only and do not predict your real result.')));

  mount(root, h('div', { class: 'page' },
    h('div', { class: 'page-head' }, h('div', {}, h('h1', {}, 'Settings'), h('p', {}, 'Preferences are saved on this computer.'))),
    h('div', { class: 'settings-stack' },
      card('Appearance', h('div', { class: 'setting-row' }, h('div', {}, h('strong', {}, 'Theme'), h('div', { class: 'hint' }, 'System follows your operating system.')), themeGroup)),
      card('Study', goalForm),
      card('Mock tests', h('div', { class: 'stack' }, violForm, h('div', { class: 'divider' }), timerRow)),
      card('Your data', h('div', { class: 'stack' }, h('p', { class: 'mt-0' }, 'Download a JSON copy of your profile, progress, plan, bookmarks and attempts. Stored locally in ', h('code', {}, 'data/ccat.db'), '.'), h('div', {}, exportBtn))),
      card('Reset progress', h('div', { class: 'stack' }, callout('danger', h('strong', {}, 'Danger zone. '), 'Clears progress, notes, quiz/mock attempts, bookmarks and plan ticks. Content, profile and settings are kept.'), resetForm), { className: 'reset-zone' }),
      card('About this content', about))));
}
