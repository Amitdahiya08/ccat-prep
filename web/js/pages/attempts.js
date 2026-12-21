// Attempt history: one row per attempt with scores, status, violations and links.
import { h, fmtDateTime, badge, emptyState, errorCard } from '../ui.js';

const STATUS = { completed: ['Completed', 'success'], submitted: ['Completed', 'success'], auto_submitted: ['Auto-submitted', 'warning'], in_progress: ['In progress', 'info'] };

export async function render(root, ctx) {
  let attempts;
  try {
    attempts = await ctx.api.attempts();
  } catch (error) {
    root.append(h('div', { class: 'page' }, errorCard(error, () => ctx.navigate('#/attempts'))));
    return;
  }
  const head = h('div', { class: 'page-head' }, h('div', h('h1', 'Attempt history'), h('p', 'Every mock attempt, newest first.')));
  if (!attempts.length) {
    root.append(h('div', { class: 'page' }, head, h('div', { class: 'card card-pad' }, emptyState('No attempts yet', 'Start a mock test and it will show up here.', h('a', { class: 'btn btn-primary', href: '#/mocks' }, 'Go to mock tests')))));
    return;
  }
  const row = (a) => {
    const id = encodeURIComponent(a.id);
    const [text, tone] = STATUS[a.status] || [a.status, 'muted'];
    const done = a.status !== 'in_progress';
    const sec = a.section_scores || {};
    return h('tr',
      h('td', h('strong', a.mock_title || a.mock_id), a.day ? h('div', { class: 'hint' }, `Day ${a.day}`) : null),
      h('td', { class: 'num' }, fmtDateTime(a.submitted_at || a.started_at)),
      h('td', { class: 'num' }, done && a.total_score !== null ? h('strong', `${a.total_score} / ${a.total_max}`) : '—'),
      h('td', { class: 'num' }, done ? `A ${sec.A ?? '—'} · B ${sec.B ?? '—'}` : '—'),
      h('td', badge(text, tone)),
      h('td', { class: 'num' }, a.violation_count ? badge(String(a.violation_count), 'danger') : '0'),
      h('td', h('div', { class: 'row-actions' }, done
        ? [h('a', { class: 'btn btn-secondary btn-sm', href: `#/result/${id}` }, 'Result'), h('a', { class: 'btn btn-ghost btn-sm', href: `#/review/${id}` }, 'Review')]
        : h('a', { class: 'btn btn-primary btn-sm', href: `#/exam/${id}` }, 'Resume'))));
  };
  root.append(h('div', { class: 'page' }, head,
    h('div', { class: 'table-wrap' }, h('table', { class: 'table' },
      h('caption', { class: 'sr-only' }, 'Mock attempt history'),
      h('thead', h('tr', ['Mock', 'Date', 'Score', 'Sections', 'Status', 'Violations', 'Links'].map((t) => h('th', { scope: 'col' }, t)))),
      h('tbody', attempts.map(row))))));
}
