// Syllabus tracker: sections -> groups -> topics with status toggle, search and filters.
import { h, mount, progressBar, badge, emptyState, errorCard, skeleton, plural, fmtPct } from '../ui.js';

const STATUS = { not_started: 'Not started', in_progress: 'In progress', completed: 'Completed' };
const NEXT_STATUS = { not_started: 'in_progress', in_progress: 'completed', completed: 'not_started' };

export async function render(root, ctx) {
  mount(root, h('div', { class: 'page' }, skeleton(4)));
  let data;
  try { data = await ctx.api.syllabus(); } catch (error) {
    mount(root, h('div', { class: 'page' }, errorCard(error, () => render(root, ctx))));
    return;
  }
  const filters = { q: '', section: ['A', 'B', 'C'].includes(ctx.query.section) ? ctx.query.section : '', status: '' };
  const overallBar = h('div');
  const overallText = h('span', { class: 'muted' });
  const listEl = h('div', { class: 'stack' });
  const liveRegion = h('p', { class: 'sr-only', role: 'status', 'aria-live': 'polite' });

  const allTopics = () => data.sections.flatMap((s) => s.groups.flatMap((g) => g.topics));
  function paintOverall() {
    const topics = allTopics();
    const done = topics.filter((t) => t.status === 'completed').length;
    const percent = topics.length ? Math.round((100 * done) / topics.length) : 0;
    overallText.textContent = `${done} of ${plural(topics.length, 'topic')} completed (${percent}%)`;
    mount(overallBar, progressBar(percent, { tone: 'success', label: 'Overall syllabus progress' }));
  }

  async function cycle(topic, button) {
    const target = NEXT_STATUS[topic.status] || 'in_progress';
    button.disabled = true;
    const res = await ctx.api.safe(ctx.api.setTopicProgress(topic.id, target));
    button.disabled = false;
    if (!res) return;
    topic.status = res.status;
    if (res.quiz_best !== undefined) topic.quiz_best = res.quiz_best;
    liveRegion.textContent = `${topic.title}: ${STATUS[topic.status]}`;
    paintOverall();
    paintList();
    document.getElementById(`st-${topic.id}`)?.focus();
  }

  function topicRow(topic) {
    const button = h('button', { type: 'button', id: `st-${topic.id}`, class: 'status-btn', 'data-status': topic.status, 'aria-label': `${topic.title}: ${STATUS[topic.status]}. Change status.`, title: 'Click to change status', onClick: () => cycle(topic, button) }, STATUS[topic.status] || topic.status);
    return h('div', { class: 'topic-row' },
      h('div', h('a', { class: 'topic-link', href: `#/topic/${encodeURIComponent(topic.id)}` }, topic.title),
        h('div', { class: 'topic-meta' }, `${topic.est_minutes || '—'} min`, topic.question_count ? `${plural(topic.question_count, 'question')}` : null,
          topic.quiz_best != null ? badge(`Quiz best ${fmtPct(topic.quiz_best)}`, topic.quiz_best >= 70 ? 'success' : 'warning') : h('span', 'No quiz yet'))),
      button);
  }

  function paintList() {
    const q = filters.q.trim().toLowerCase();
    const blocks = [];
    data.sections.filter((s) => !filters.section || s.id === filters.section).forEach((section) => {
      const groups = section.groups.map((g) => ({ g, topics: g.topics.filter((t) => (!filters.status || t.status === filters.status) && (!q || t.title.toLowerCase().includes(q) || g.title.toLowerCase().includes(q))) })).filter((x) => x.topics.length);
      if (!groups.length) return;
      const done = section.groups.flatMap((g) => g.topics).filter((t) => t.status === 'completed').length;
      const total = section.groups.flatMap((g) => g.topics).length;
      blocks.push(h('section', { class: 'card card-pad', 'aria-labelledby': `sec-${section.id}` },
        h('div', { class: 'card-head' }, h('h2', { class: 'card-title', id: `sec-${section.id}` }, h('span', { class: 'sec-dot', 'data-sec': section.id }), ' ', section.title), h('span', { class: 'muted' }, `${done}/${total}`, section.required ? null : ' · optional')),
        progressBar(total ? (100 * done) / total : 0, { small: true, label: `Section ${section.id} progress`, tone: 'success' }),
        h('div', { class: 'stack', style: { marginTop: 'var(--space-4)' } }, groups.map(({ g, topics }) => h('div', h('h3', { class: 'group-title' }, g.title, h('span', { class: 'muted', style: { fontSize: '.85rem', fontWeight: 500 } }, plural(topics.length, 'topic'))), topics.map(topicRow))))));
    });
    mount(listEl, blocks.length ? blocks : h('div', { class: 'card card-pad' }, emptyState('No topics match', 'Try a different search or clear the filters.', h('button', { type: 'button', class: 'btn btn-secondary', onClick: () => { Object.assign(filters, { q: '', section: '', status: '' }); search.value = ''; sectionSel.value = ''; statusSel.value = ''; paintList(); } }, 'Clear filters'))));
  }

  const search = h('input', { class: 'input', type: 'search', placeholder: 'Search topics…', 'aria-label': 'Search topics', onInput: (e) => { filters.q = e.target.value; paintList(); } });
  const sectionSel = h('select', { class: 'select', 'aria-label': 'Filter by section', onChange: (e) => { filters.section = e.target.value; paintList(); } },
    h('option', { value: '' }, 'All sections'), data.sections.map((s) => h('option', { value: s.id, selected: s.id === filters.section }, `Section ${s.id}`)));
  const statusSel = h('select', { class: 'select', 'aria-label': 'Filter by status', onChange: (e) => { filters.status = e.target.value; paintList(); } },
    h('option', { value: '' }, 'Any status'), Object.entries(STATUS).map(([v, l]) => h('option', { value: v }, l)));

  paintOverall();
  paintList();
  mount(root, h('div', { class: 'page stack' },
    h('div', { class: 'page-head' }, h('div', h('h1', 'Syllabus'), h('p', 'Track every topic. Click a status to move it forward.'))),
    h('div', { class: 'card card-pad stack', style: { gap: '.5rem' } }, h('div', { class: 'row', style: { justifyContent: 'space-between' } }, h('strong', 'Overall progress'), overallText), overallBar),
    h('div', { class: 'toolbar' }, search, sectionSel, statusSel),
    liveRegion, listEl));
}
