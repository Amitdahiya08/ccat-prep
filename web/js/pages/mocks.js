// Mock tests list: 20 day-wise cards with status, best score, repeat-pattern label and start/resume/review actions.
import { h, mount, badge, chip, disclaimer, emptyState, errorCard, skeleton } from '../ui.js';

const FILTERS = [['all', 'All'], ['new', 'Not started'], ['in_progress', 'In progress'], ['completed', 'Completed']];
const STATUS = { new: ['Not started', 'muted'], in_progress: ['In progress', 'warning'], completed: ['Completed', 'success'] };
const TOTAL_MARKS = 300;

export async function render(root, ctx) {
  const { api } = ctx;
  let filter = 'all';
  const page = h('div', { class: 'page mocks-page' });
  mount(root, page);
  mount(page, skeleton(4));

  let mocks;
  try { mocks = await api.mocks(); } catch (error) { mount(page, errorCard(error, () => render(root, ctx))); return; }

  const grid = h('div', { class: 'mock-grid' });
  const filters = h('div', { class: 'mock-filters', role: 'group', 'aria-label': 'Filter mocks' });
  const summary = h('p', { class: 'hint mock-summary' });

  const card = (m) => {
    const [label, tone] = STATUS[m.status] || STATUS.new;
    const actions = [];
    if (m.status === 'in_progress') actions.push(h('a', { class: 'btn btn-primary', href: `#/mock/${m.id}` }, 'Resume'));
    else actions.push(h('a', { class: 'btn btn-primary', href: `#/mock/${m.id}` }, m.status === 'completed' ? 'Retake' : 'Start'));
    if (m.last_attempt_id && m.status === 'completed') actions.push(h('a', { class: 'btn btn-secondary', href: `#/review/${m.last_attempt_id}` }, 'Review'));
    return h('article', { class: 'card card-pad mock-card', 'aria-label': m.title },
      h('div', { class: 'mock-card-top' }, h('span', { class: 'mock-day' }, `Day ${m.day}`), badge(label, tone)),
      h('h3', { class: 'mock-title' }, m.title),
      h('p', { class: 'mock-repeat' }, `${Math.round(m.repeat_pct * (m.repeat_pct <= 1 ? 100 : 1))}% questions repeated from earlier mocks`),
      h('p', { class: 'mock-best' }, m.best_score === null || m.best_score === undefined ? 'No score yet' : h('span', null, 'Best score ', h('strong', `${m.best_score}/${TOTAL_MARKS}`))),
      h('div', { class: 'mock-actions' }, actions));
  };

  const paint = () => {
    const shown = mocks.filter((m) => filter === 'all' || m.status === filter);
    mount(filters, FILTERS.map(([id, text]) => {
      const count = id === 'all' ? mocks.length : mocks.filter((m) => m.status === id).length;
      return chip(`${text} (${count})`, { pressed: filter === id, onClick: () => { filter = id; paint(); } });
    }));
    const done = mocks.filter((m) => m.status === 'completed').length;
    summary.textContent = `${done} of ${mocks.length} mocks completed. Each mock: 2 sections x 50 questions, 60 minutes per section, +3 / -1 / 0.`;
    mount(grid, shown.length ? shown.map(card) : emptyState('No mocks here', mocks.length ? 'No mock matches this filter.' : 'Mock tests have not been added yet.'));
  };
  paint();

  mount(page,
    h('header', { class: 'page-head' }, h('h1', 'Mock tests'), summary),
    disclaimer(), filters, grid);
}
