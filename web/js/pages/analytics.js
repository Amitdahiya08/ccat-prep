// Analytics page: score trend, section A vs B, topic accuracy ranking, time per question and weak topics.
import { h, fmtDate, card, stat, emptyState, errorCard, tabs } from '../ui.js';
import { lineChart, hBars } from '../charts.js';
import { topicTitleMap } from './result.js';

const shortDate = (iso) => (iso ? fmtDate(iso).replace(/,? \d{4}$/, '') : '');

export async function render(root, ctx) {
  const { api } = ctx;
  let data;
  try {
    data = await api.analytics();
  } catch (error) {
    root.append(h('div', { class: 'page' }, errorCard(error, () => ctx.navigate('#/analytics'))));
    return;
  }
  const head = h('div', { class: 'page-head' }, h('div', h('h1', 'Analytics'), h('p', 'Trends across all your finished mock attempts.')));
  if (data.empty || !data.trend.length) {
    root.append(h('div', { class: 'page' }, head, h('div', { class: 'card card-pad' }, emptyState('No finished mocks yet', data.message || 'Finish a mock to see your score trend and weak topics here.', h('a', { class: 'btn btn-primary', href: '#/mocks' }, 'Go to mock tests')))));
    return;
  }
  const titles = await topicTitleMap(api);
  const nameOf = (t) => titles[t.topic] || t.title || t.topic;
  const label = (p, i) => `#${i + 1}`;

  const trend = lineChart({
    title: 'Total score per attempt (% of marks)',
    series: [{ name: 'Total score', tone: 1, points: data.trend.map((p, i) => ({ label: label(p, i), value: p.percent, tip: `${p.title || p.mock_id} · ${p.score}/${p.max} (${p.percent}%) · ${shortDate(p.date)}` })) }],
  });
  const secIds = Object.keys(data.section_trend).filter((s) => data.section_trend[s].length).sort();
  const sectionTrend = lineChart({
    title: 'Section A vs Section B (% of section marks)',
    series: secIds.map((s, i) => ({ name: `Section ${s}`, tone: i === 0 ? 1 : 2, points: data.section_trend[s].map((p, k) => ({ label: label(p, k), value: (p.score / p.max) * 100, tip: `Section ${s} · ${p.score}/${p.max} · accuracy ${p.accuracy}%` })) })),
  });

  const topicRows = (section) => data.topic_accuracy.filter((t) => !section || t.section === section)
    .sort((a, b) => a.score_pct - b.score_pct)
    .map((t) => ({ label: nameOf(t), value: t.score_pct, sub: `${t.correct}/${t.total} correct · ${t.avg_time}s avg per question`, href: `#/topic/${encodeURIComponent(t.topic)}` }));
  const ranking = tabs({ items: [
    { id: 'all', label: 'All topics', render: () => hBars({ title: 'Topic accuracy, weakest first', rows: topicRows('') }) },
    ...['A', 'B'].map((s) => ({ id: s, label: `Section ${s}`, render: () => hBars({ title: `Section ${s} topic accuracy`, rows: topicRows(s), empty: 'No topics in this section yet.' }) })),
  ] });

  const weak = data.weak_topics.length
    ? h('ul', { class: 'plain-list' }, data.weak_topics.map((t) => h('li', h('span', h('a', { href: `#/topic/${encodeURIComponent(t.topic)}` }, nameOf(t)), h('span', { class: 'hint' }, ` · Section ${t.section}`)), h('span', { class: 'num' }, `${t.score_pct}% · ${t.correct}/${t.total}`))))
    : h('p', { class: 'mt-0' }, 'No weak topics yet: every topic with enough questions is at 60% or better.');

  const tpq = data.time_per_question;
  root.append(h('div', { class: 'page' }, head,
    h('div', { class: 'grid-cards' },
      stat('Attempts finished', data.attempts_count), stat('Best score', data.best_score ?? '—', 'out of 300'), stat('Average score', data.avg_score ?? '—', 'out of 300'),
      stat('Avg time / question', `${tpq.overall}s`, `A ${tpq.A}s · B ${tpq.B}s`)),
    card('Score trend', trend),
    card('Section A vs B', sectionTrend),
    card('Topic accuracy', ranking, { className: '' }),
    card('Weak topics (below 60%, 3+ questions)', weak)));
}
