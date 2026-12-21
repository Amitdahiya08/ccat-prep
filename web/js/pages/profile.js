// Profile: editable details with inline validation plus a read-only progress summary.
import { h, mount, stat, plural, errorCard, card, spinner } from '../ui.js';
import { daysUntil } from '../store.js';

const COURSES = ['PG-DAC', 'PG-DBDA', 'PG-DESD', 'PG-DITISS', 'PG-DIoT', 'PG-DCSF', 'Other'];

const asList = (v) => (Array.isArray(v) ? v : (v && (v.attempts || v.items)) || []);

export async function render(root, ctx) {
  const { api, store } = ctx;
  let profile;
  try { profile = await api.getProfile(); } catch (e) { mount(root, h('div', { class: 'page' }, errorCard(e, () => render(root, ctx)))); return; }

  const name = h('input', { class: 'input', id: 'p-name', maxlength: 80, autocomplete: 'name', value: profile.name || '', 'aria-describedby': 'p-name-err' });
  const courseOptions = COURSES.includes(profile.target_course) || !profile.target_course ? COURSES : [profile.target_course, ...COURSES];
  const course = h('select', { class: 'select', id: 'p-course' }, h('option', { value: '' }, 'Select a course'), courseOptions.map((c) => h('option', { value: c, selected: c === profile.target_course }, c)));
  const date = h('input', { class: 'input', id: 'p-date', type: 'date', value: profile.exam_date || '', 'aria-describedby': 'p-date-err' });
  const goal = h('input', { class: 'input', id: 'p-goal', type: 'number', min: 0, max: 1440, step: 5, value: profile.daily_goal_min ?? 60, 'aria-describedby': 'p-goal-err' });
  const err = (id) => h('div', { class: 'error-text', id, role: 'alert', hidden: true });
  const nameErr = err('p-name-err'); const dateErr = err('p-date-err'); const goalErr = err('p-goal-err');
  const setErr = (el, input, msg) => { el.textContent = msg || ''; el.hidden = !msg; if (msg) input.setAttribute('aria-invalid', 'true'); else input.removeAttribute('aria-invalid'); };

  const saveBtn = h('button', { type: 'submit', class: 'btn btn-primary' }, 'Save profile');
  const form = h('form', { novalidate: true, onSubmit: async (e) => {
    e.preventDefault();
    const goalNum = Number(goal.value);
    let ok = true;
    if (name.value.trim().length > 80) { setErr(nameErr, name, 'Name must be 80 characters or fewer.'); ok = false; } else setErr(nameErr, name, '');
    if (!Number.isInteger(goalNum) || goalNum < 0 || goalNum > 1440) { setErr(goalErr, goal, 'Enter whole minutes between 0 and 1440.'); ok = false; } else setErr(goalErr, goal, '');
    if (date.value && Number.isNaN(new Date(`${date.value}T00:00:00`).getTime())) { setErr(dateErr, date, 'Enter a valid date.'); ok = false; } else setErr(dateErr, date, '');
    if (!ok) return;
    saveBtn.disabled = true;
    try {
      const body = { name: name.value.trim(), daily_goal_min: goalNum, exam_date: date.value || '' };
      if (course.value) body.target_course = course.value;
      const saved = await api.saveProfile(body);
      store.set({ profile: saved, daysToExam: daysUntil(saved.exam_date) });
      ctx.ui.toast('Profile saved.', 'success');
    } catch (ex) { ctx.ui.toast(ex.detail || ex.message, 'error'); } finally { saveBtn.disabled = false; }
  } },
  h('div', { class: 'field' }, h('label', { for: 'p-name' }, 'Name'), name, nameErr),
  h('div', { class: 'field' }, h('label', { for: 'p-course' }, 'Target course'), course),
  h('div', { class: 'field' }, h('label', { for: 'p-date' }, 'Exam date'), date, h('div', { class: 'hint' }, 'Used for the countdown in the top bar. Leave empty if unknown.'), dateErr),
  h('div', { class: 'field' }, h('label', { for: 'p-goal' }, 'Daily study goal (minutes)'), goal, h('div', { class: 'hint' }, 'A personal target only; it does not lock anything.'), goalErr),
  saveBtn);

  const statsBox = h('div', { class: 'stack' }, spinner());
  mount(root, h('div', { class: 'page' },
    h('div', { class: 'page-head' }, h('div', {}, h('h1', {}, 'Profile'), h('p', {}, 'Your details and a summary of your preparation so far.'))),
    h('div', { class: 'profile-grid' },
      card('Your details', form),
      h('div', { class: 'stack' }, h('h2', { class: 'mt-0' }, 'Summary'), statsBox,
        h('div', { class: 'callout callout-info' }, h('div', {}, h('strong', {}, 'Where your data lives. '), 'Everything is stored on this computer in ', h('code', {}, 'data/ccat.db'), ' inside the app folder. Nothing is sent anywhere.'))))));

  const [dash, syl, atts] = await Promise.allSettled([api.dashboard(), api.syllabus(), api.attempts()]);
  const d = dash.status === 'fulfilled' ? dash.value : null;
  const overall = syl.status === 'fulfilled' ? syl.value.overall : null;
  const taken = atts.status === 'fulfilled' ? asList(atts.value).filter((a) => a.status && a.status !== 'in_progress').length : null;
  const show = (v, fn) => (v === null || v === undefined ? '—' : fn(v));
  mount(statsBox, h('div', { class: 'grid grid-2' },
    stat('Current streak', show(d && d.streak, (v) => plural(v, 'day')), d ? `Longest: ${plural(d.longest_streak || 0, 'day')}` : ''),
    stat('Topics completed', show(overall, (o) => `${o.completed}/${o.total}`), overall ? `${overall.percent}% of the syllabus` : ''),
    stat('Mocks taken', show(taken, String), 'Submitted attempts'),
    stat('Questions today', show(d && d.today_activity, (a) => String(a.questions_answered)), d && d.today_activity ? `${d.today_activity.minutes} min studied today` : '')));
}
