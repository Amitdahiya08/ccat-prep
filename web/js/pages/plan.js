// 20-day plan: day cards with persisted task checkboxes, today highlighted, catch-up hint when behind.
import { h, mount, ring, progressBar, badge, emptyState, errorCard } from '../ui.js';

const TYPE_TONE = { study: 'primary', practice: 'info', revision: 'warning', mock: 'success' };

const taskText = (t) => t.label || `Task ${t.key}`;
const taskType = (t) => String(t.type || '').toLowerCase();

function taskLinks(t) {
  const links = [];
  const topics = [...new Set([t.topic_id, ...(t.topic_ids || [])].filter(Boolean))];
  topics.forEach((id) => links.push(h('a', { href: `#/topic/${encodeURIComponent(id)}` }, `Topic: ${id}`)));
  if (t.mock_id) links.push(h('a', { href: `#/mock/${encodeURIComponent(t.mock_id)}` }, 'Open mock'));
  return links;
}

export async function render(root, ctx) {
  const { api } = ctx;
  let data;
  try { data = await api.plan(); } catch (e) { mount(root, h('div', { class: 'page' }, errorCard(e, () => render(root, ctx)))); return; }
  const days = data.days || [];
  const current = data.current_day || 1;
  const total = data.total_days || days.length || 20;
  const header = h('div', { class: 'page-head' }, h('div', {}, h('h1', {}, '20-day study plan'), h('p', {}, 'Tick tasks as you finish them; progress is saved on this computer.')));

  if (!days.length) {
    mount(root, h('div', { class: 'page' }, header, h('div', { class: 'card card-pad' }, emptyState('The plan is not loaded yet', 'No plan days were found in the content. Restart the app after the plan file is added.', h('a', { class: 'btn btn-primary', href: '#/' }, 'Back to dashboard')))));
    return;
  }

  const summary = h('div', { class: 'card card-pad plan-summary' });
  const grid = h('div', { class: 'plan-days' });
  const hintSlot = h('div', {});

  const isDone = (d) => d.total > 0 && d.done_count >= d.total;
  const behindDays = () => days.filter((d) => d.day < current && d.total && !isDone(d));

  function renderSummary() {
    const totalTasks = days.reduce((n, d) => n + d.total, 0);
    const doneTasks = days.reduce((n, d) => n + d.done_count, 0);
    const doneDays = days.filter(isDone).length;
    const pct = totalTasks ? Math.round((doneTasks / totalTasks) * 100) : 0;
    mount(summary, ring({ value: pct, size: 96, label: `${pct}%`, sub: 'done' }),
      h('div', { class: 'stack' },
        h('div', {}, h('strong', {}, `${doneDays} of ${total} days complete`), h('div', { class: 'muted' }, `${doneTasks} of ${totalTasks} tasks · you are on day ${current}`)),
        progressBar(pct, { label: 'Plan progress' })));
    const behind = behindDays();
    mount(hintSlot, behind.length ? h('div', { class: 'callout callout-warning', role: 'status' }, h('div', {},
      h('strong', {}, `You are ${behind.length} ${behind.length === 1 ? 'day' : 'days'} behind. `),
      `Unfinished: ${behind.map((d) => `day ${d.day}`).join(', ')}. Finish the oldest day first, then move the rest forward by a day; the dashboard already shows the earliest unfinished day as today's focus.`)) : null);
  }

  function dayCard(d) {
    const done = isDone(d);
    const behind = d.day < current && !done && d.total > 0;
    const body = h('div', { class: `card day-card${d.day === current ? ' is-today' : ''}${done ? ' is-done' : ''}${behind ? ' is-behind' : ''}`, id: `day-${d.day}` });
    const pct = d.total ? Math.round((d.done_count / d.total) * 100) : 0;
    const list = h('ul', { class: 'task-list' });
    (d.tasks || []).forEach((t) => {
      const input = h('input', { type: 'checkbox', id: `t-${d.day}-${t.key}`, checked: !!t.done });
      const li = h('li', { class: `task-item${t.done ? ' is-checked' : ''}` }, input,
        h('div', { class: 'task-body' },
          h('label', { class: 'task-label', for: input.id }, taskText(t), taskType(t) ? [' ', badge(taskType(t), TYPE_TONE[taskType(t)] || 'muted')] : null),
          t.est_minutes ? h('span', { class: 'hint' }, `${t.est_minutes} min${t.optional ? ' · optional' : ''}`) : null,
          h('div', { class: 'task-links' }, taskLinks(t))));
      input.addEventListener('change', async () => {
        const want = input.checked;
        input.disabled = true;
        try {
          await api.setPlanTask(d.day, t.key, want);
          t.done = want;
          d.done_count = d.tasks.filter((x) => x.done).length;
          paint();
        } catch (e) {
          input.checked = !want;
          input.disabled = false;
          ctx.ui.toast(e.detail || e.message, 'error');
        }
      });
      list.append(li);
    });
    body.append(
      h('div', { class: 'day-head' }, h('div', {}, h('div', { class: 'day-num' }, `Day ${d.day}`), h('h3', { class: 'day-title' }, d.title || `Day ${d.day}`)),
        done ? badge('Done', 'success') : d.day === current ? badge('Today', 'primary') : behind ? badge('Behind', 'warning') : null),
      d.total ? list : h('p', { class: 'muted' }, 'No tasks listed for this day.'),
      d.total ? h('div', {}, progressBar(pct, { small: true, tone: done ? 'success' : undefined, label: `Day ${d.day} progress` }), h('div', { class: 'hint' }, `${d.done_count}/${d.total} tasks`)) : null);
    return body;
  }

  function paint() {
    renderSummary();
    mount(grid, days.map(dayCard));
  }
  paint();
  mount(root, h('div', { class: 'page' }, header, summary, hintSlot, grid));
  const today = grid.querySelector(`#day-${current}`);
  if (today && today.scrollIntoView) today.scrollIntoView({ block: 'center', behavior: 'auto' });
}
