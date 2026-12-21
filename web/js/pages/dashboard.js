// Dashboard: greeting, section rings, streak, next mock, today's plan, weak topics, recent attempts.
import { h, mount, ring, badge, card, stat, emptyState, errorCard, skeleton, disclaimer, fmtDate, fmtPct, plural, icon } from '../ui.js';

const taskLabel = (t) => t.label || t.title || t.text || t.name || t.description || t.key;
const greeting = () => { const hr = new Date().getHours(); return hr < 12 ? 'Good morning' : hr < 18 ? 'Good afternoon' : 'Good evening'; };

function examChip(days) {
  if (days === null || days === undefined) return h('a', { class: 'chip chip-btn', href: '#/profile' }, 'Set your exam date');
  if (days < 0) return h('span', { class: 'chip' }, 'Exam date has passed');
  return h('span', { class: 'chip' }, icon('calendar'), days === 0 ? 'Exam is today' : `${plural(days, 'day')} to exam`);
}

function ringCard(p) {
  return h('div', { class: 'card card-pad ring-card' },
    ring({ value: p.percent, size: 96, label: `Section ${p.section} progress`, color: `var(--sec-${p.section.toLowerCase()})` }),
    h('div', h('h3', h('a', { href: `#/syllabus?section=${p.section}` }, `Section ${p.section}`)),
      h('p', plural(p.completed, 'topic') + ` of ${p.total} completed`),
      p.in_progress ? h('p', `${p.in_progress} in progress`) : null));
}

function nextMockCard(next) {
  if (!next) return card('Next mock test', emptyState('No mock pending', 'You have taken every mock. Review your attempts or retake one from the mocks page.', h('a', { class: 'btn btn-secondary', href: '#/mocks' }, 'Open mock tests')));
  const resuming = next.status === 'in_progress' && next.last_attempt_id;
  return card('Next mock test', h('div', { class: 'stack', style: { gap: '.75rem' } },
    h('div', h('strong', next.title), h('div', { class: 'muted' }, `Day ${next.day}${next.repeat_pct != null ? ` · ${fmtPct(next.repeat_pct, { ratio: next.repeat_pct <= 1 })} repeated-pattern questions` : ''}`)),
    h('div', resuming
      ? h('a', { class: 'btn btn-primary', href: `#/exam/${next.last_attempt_id}` }, 'Resume attempt')
      : h('a', { class: 'btn btn-primary', href: `#/mock/${next.id}` }, 'Start mock'))));
}

function planCard(plan, ctx, state) {
  if (!plan) return card("Today's plan", emptyState('No plan loaded', 'The 20-day plan is not available yet.', h('a', { class: 'btn btn-secondary', href: '#/plan' }, 'Open plan')));
  const list = h('ul', { class: 'task-list' });
  const summary = h('span', { class: 'muted' });
  const refresh = () => { const done = plan.tasks.filter((t) => t.done).length; summary.textContent = `${done}/${plan.tasks.length} done`; };
  plan.tasks.forEach((task) => {
    const box = h('input', { type: 'checkbox', checked: task.done, id: `plan-${plan.day}-${task.key}` });
    box.addEventListener('change', async () => {
      box.disabled = true;
      const res = await ctx.api.safe(ctx.api.setPlanTask(plan.day, task.key, box.checked));
      box.disabled = false;
      if (res === undefined) { box.checked = !box.checked; return; }
      task.done = box.checked;
      refresh();
    });
    list.append(h('li', h('label', { class: 'checkbox-row', for: box.id }, box, h('span', { class: 'task-text' }, taskLabel(task)))));
  });
  refresh();
  return card(`Today's plan · Day ${plan.day}`, h('div', { class: 'stack', style: { gap: '.75rem' } }, h('div', { class: 'row' }, h('strong', plan.title || ''), summary), plan.tasks.length ? list : h('p', { class: 'muted' }, 'No tasks for this day.'), h('a', { href: '#/plan' }, 'View full plan')));
}

function weakCard(weak) {
  const body = weak.length
    ? h('ul', { class: 'list-plain' }, weak.map((w) => h('li', { class: 'list-item' },
      h('div', h('a', { class: 'link', href: `#/topic/${encodeURIComponent(w.topic_id)}` }, w.title), h('div', { class: 'muted' }, `${fmtPct(w.accuracy)} accuracy over ${plural(w.attempts, 'question')}`)),
      h('a', { class: 'btn btn-secondary btn-sm', href: `#/topic/${encodeURIComponent(w.topic_id)}?tab=quiz` }, 'Practice'))))
    : emptyState('No weak topics yet', 'Answer at least 5 questions in a topic and the ones under 60% show up here.');
  return card('Weak topics', body);
}

function attemptsCard(rows) {
  if (!rows.length) return card('Recent attempts', emptyState('No attempts yet', 'Take a mock test and your scores appear here.', h('a', { class: 'btn btn-primary', href: '#/mocks' }, 'Browse mocks')));
  const open = (a) => (a.status === 'in_progress' ? `#/exam/${a.id}` : `#/result/${a.id}`);
  return card('Recent attempts', h('div', { class: 'table-wrap' }, h('table', { class: 'table table-compact' },
    h('thead', h('tr', ['Mock', 'Date', 'Score', ''].map((t) => h('th', t)))),
    h('tbody', rows.map((a) => h('tr',
      h('td', a.title),
      h('td', fmtDate(a.submitted_at || a.started_at)),
      h('td', a.status === 'in_progress' ? badge('In progress', 'warning') : `${a.total_score ?? 0}/${a.total_max ?? 0}`),
      h('td', h('a', { href: open(a) }, a.status === 'in_progress' ? 'Resume' : 'View'))))))));
}

export async function render(root, ctx) {
  mount(root, h('div', { class: 'page' }, skeleton(4)));
  let data; let profile;
  try { [data, profile] = await Promise.all([ctx.api.dashboard(), ctx.api.getProfile()]); } catch (error) {
    mount(root, h('div', { class: 'page' }, errorCard(error, () => render(root, ctx))));
    return;
  }
  const rings = data.progress.filter((p) => p.section !== 'C' || p.completed || p.in_progress);
  const fresh = data.progress.every((p) => !p.completed && !p.in_progress) && !data.recent_attempts.length;
  const name = profile && profile.name ? `, ${profile.name.split(' ')[0]}` : '';
  const today = data.today_activity || {};
  mount(root, h('div', { class: 'page stack' },
    h('section', { class: 'hero' },
      h('div', h('h1', `${greeting()}${name}`), h('p', fresh ? 'Welcome. Start with a topic below or take your first mock test.' : `Today: ${plural(today.minutes || 0, 'minute')} studied, ${plural(today.questions_answered || 0, 'question')} answered.`)),
      h('div', { class: 'hero-chips' }, examChip(data.days_to_exam), h('span', { class: 'chip streak-chip', title: `Longest streak: ${data.longest_streak} days` }, icon('flame'), `${plural(data.streak, 'day')} streak`))),
    fresh ? h('div', { class: 'card card-pad' }, emptyState('Nothing tracked yet', 'Open the syllabus, read a topic and mark it complete to see your progress rings fill up.', h('a', { class: 'btn btn-primary', href: '#/syllabus' }, 'Start with the syllabus'))) : null,
    h('div', { class: 'grid grid-3' }, rings.map(ringCard), stat('Streak', plural(data.streak, 'day'), `Longest: ${plural(data.longest_streak, 'day')}`)),
    h('div', { class: 'dash-grid' }, nextMockCard(data.next_mock), planCard(data.today_plan, ctx), weakCard(data.weak_topics), attemptsCard(data.recent_attempts)),
    disclaimer()));
}
