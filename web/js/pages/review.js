// Review page: filterable answer review with explanations, bookmarks and a jump grid. Deep link: #/review/:id?filter=wrong
import { h, mdEl, mount, badge, icon, emptyState, errorCard, fmtTime, plural, toast } from '../ui.js';
import { topicTitleMap } from './result.js';

const FILTERS = [
  ['all', 'All'], ['correct', 'Correct'], ['wrong', 'Wrong'], ['unattempted', 'Unattempted'],
  ['marked', 'Marked'], ['repeat', 'Repeats'], ['high-yield', 'High-yield'],
];
const LETTERS = ['A', 'B', 'C', 'D'];
const FILTER_ALIASES = { repeats: 'repeat', skipped: 'unattempted', highyield: 'high-yield', high_yield: 'high-yield' };

const matches = (q, filter) => ({
  all: () => true,
  correct: () => q.correct === true,
  wrong: () => q.correct === false,
  unattempted: () => q.correct === null,
  marked: () => q.marked === true,
  repeat: () => q.is_repeat,
  'high-yield': () => q.high_yield,
}[filter] || (() => true))();

export async function render(root, ctx) {
  const { api, params, query } = ctx;
  const attemptId = params.attemptId;
  let result;
  try {
    result = await api.result(attemptId);
  } catch (error) {
    root.append(h('div', { class: 'page' }, error.status === 409
      ? h('div', { class: 'card card-pad' }, emptyState('Nothing to review yet', 'Finish the exam first.', h('a', { class: 'btn btn-primary', href: `#/exam/${encodeURIComponent(attemptId)}` }, 'Back to the exam')))
      : errorCard(error, () => ctx.navigate(`#/review/${attemptId}`))));
    return;
  }
  const titles = await topicTitleMap(api);
  const bookmarked = new Set();
  try { (await api.bookmarks()).bookmarks.forEach((b) => bookmarked.add(b.id || b.question_id)); } catch { /* bookmarks are optional here */ }

  const items = result.review.map((q, index) => ({ ...q, number: index + 1 }));
  const requested = FILTER_ALIASES[query.filter] || query.filter;
  const state = {
    filter: FILTERS.some(([key]) => key === requested) ? requested : 'all',
    section: ['A', 'B'].includes(query.section) ? query.section : '',
    topic: items.some((q) => q.topic === query.topic) ? query.topic : '',
  };
  const topicIds = [...new Set(items.map((q) => q.topic))].sort((a, b) => (titles[a] || a).localeCompare(titles[b] || b));
  const sections = [...new Set(items.map((q) => q.section))].sort();

  const list = h('div', { class: 'q-list', 'aria-live': 'polite' });
  const grid = h('div', { class: 'palette', role: 'list' });
  const count = h('p', { class: 'hint mt-0' });
  const filterBar = h('div', { class: 'filter-bar', role: 'group', 'aria-label': 'Filter questions' });

  const visible = () => items.filter((q) => matches(q, state.filter) && (!state.section || q.section === state.section) && (!state.topic || q.topic === state.topic));
  const syncUrl = () => {
    const qs = new URLSearchParams(Object.entries(state).filter(([k, v]) => v && !(k === 'filter' && v === 'all')));
    history.replaceState(null, '', `#/review/${encodeURIComponent(attemptId)}${qs.toString() ? `?${qs}` : ''}`);
  };

  async function toggleBookmark(q, button) {
    const on = !bookmarked.has(q.id);
    try {
      if (on) await api.addBookmark({ question_id: q.id });
      else await api.removeBookmark(q.id);
    } catch (error) { toast(error.detail || error.message, 'error'); return; }
    if (on) bookmarked.add(q.id); else bookmarked.delete(q.id);
    button.setAttribute('aria-pressed', String(on));
    button.lastChild.textContent = on ? 'Bookmarked' : 'Bookmark';
      }

  function option(q, text, index) {
    const isAnswer = index === q.answer;
    const isYours = index === q.selected;
    const cls = isAnswer ? 'opt opt-correct' : isYours ? 'opt opt-wrong' : 'opt';
    const tags = [isAnswer ? '✓ Correct answer' : null, isYours ? 'Your answer' : null].filter(Boolean).join(' · ');
    return h('li', { class: cls }, h('span', { class: 'opt-key' }, `${LETTERS[index]}.`), h('span', { class: 'opt-body' }, text), tags ? h('span', { class: 'opt-tag' }, tags) : null);
  }

  function questionCard(q) {
    const verdict = q.correct === true ? badge('Correct', 'success') : q.correct === false ? badge('Wrong', 'danger') : badge('Unattempted', 'muted');
    const isMarked = bookmarked.has(q.id);
    const button = h('button', { type: 'button', class: 'btn btn-secondary btn-sm bm-btn', 'aria-pressed': String(isMarked), onClick: (e) => toggleBookmark(q, e.currentTarget) }, icon('bookmark'), h('span', isMarked ? 'Bookmarked' : 'Bookmark'));
    return h('article', { class: 'card card-pad q-card', id: `q-${q.number}`, 'aria-label': `Question ${q.number}` },
      h('div', { class: 'q-head' },
        h('span', { class: 'q-num' }, `Q${q.number}`), verdict, badge(`Section ${q.section}`, 'primary'), badge(titles[q.topic] || q.topic, 'muted'),
        q.marked ? badge('Marked', 'primary') : null, q.is_repeat ? h('span', { class: 'badge badge-repeat' }, 'REPEAT') : null, q.high_yield ? badge('High-yield', 'info') : null,
        h('span', { class: 'spacer' }), q.time_spent ? h('span', { class: 'hint num' }, fmtTime(q.time_spent)) : null, button),
      h('div', { class: 'q-text' }, mdEl(q.question)),
      h('ol', { class: 'opts' }, q.options.map((text, i) => option(q, text, i))),
      q.selected === null ? h('p', { class: 'hint' }, 'You did not answer this question.') : null,
      h('div', { class: 'callout callout-info' }, h('div', h('strong', 'Explanation'), mdEl(q.explanation))));
  }

  function paint() {
    const shown = visible();
    filterBar.querySelectorAll('[data-filter]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.filter === state.filter)));
    count.textContent = `Showing ${shown.length} of ${plural(items.length, 'question')}.`;
    mount(list, shown.length ? shown.map(questionCard) : emptyState('No questions match', 'Try a different filter.', h('button', { type: 'button', class: 'btn btn-secondary', onClick: () => { Object.assign(state, { filter: 'all', section: '', topic: '' }); sync(); } }, 'Clear filters')));
    mount(grid, shown.map((q) => h('button', { type: 'button', role: 'listitem', class: `pal ${q.correct === true ? 'pal-answered' : q.correct === false ? 'pal-wrong' : ''}`, 'aria-label': `Question ${q.number}, ${q.correct === true ? 'correct' : q.correct === false ? 'wrong' : 'unattempted'}`, onClick: () => document.getElementById(`q-${q.number}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }) }, q.number)));
    syncUrl();
  }
  const sync = () => { selects.section.value = state.section; selects.topic.value = state.topic; paint(); };

  FILTERS.forEach(([key, label]) => filterBar.append(h('button', { type: 'button', class: 'chip chip-btn', dataset: { filter: key }, 'aria-pressed': 'false', onClick: () => { state.filter = key; paint(); } }, label)));
  const selects = {
    section: h('select', { class: 'select', 'aria-label': 'Section', onChange: (e) => { state.section = e.target.value; paint(); } }, h('option', { value: '' }, 'All sections'), sections.map((s) => h('option', { value: s }, `Section ${s}`))),
    topic: h('select', { class: 'select', 'aria-label': 'Topic', onChange: (e) => { state.topic = e.target.value; paint(); } }, h('option', { value: '' }, 'All topics'), topicIds.map((t) => h('option', { value: t }, titles[t] || t))),
  };
  selects.section.value = state.section;
  selects.topic.value = state.topic;

  root.append(h('div', { class: 'page' },
    h('div', { class: 'page-head' },
      h('div', h('h1', `Review · ${result.mock_title}`), h('p', `Score ${result.total.score}/${result.total.max}. Marked = questions you flagged for review during the exam; the star bookmarks a question for later.`)),
      h('a', { class: 'btn btn-secondary', href: `#/result/${encodeURIComponent(attemptId)}` }, 'Back to result')),
    h('div', { class: 'card card-pad' }, filterBar, h('div', { class: 'filter-bar', style: { marginTop: '.75rem' } }, selects.section, selects.topic)),
    count,
    h('div', { class: 'review-layout' }, list, h('aside', { class: 'card card-pad review-nav', 'aria-label': 'Question navigator' }, h('h2', { class: 'card-title', style: { marginBottom: '.75rem' } }, 'Jump to'), grid))));
  paint();
}
