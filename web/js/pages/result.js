// Result page: scores, charts, topic accuracy, violations, repeat insight and next-step CTAs.
import { h, fmtTime, fmtDateTime, fmtPct, plural, ring, badge, card, stat, callout, emptyState, errorCard, disclaimer } from '../ui.js';
import { donut, groupedBar, hBars } from '../charts.js';

const SECTION_TITLES = { A: 'Section A · Aptitude', B: 'Section B · Technical & Programming' };
const VIOLATION_LABELS = { tab_switch: 'Switched tab', blur: 'Window lost focus', fullscreen_exit: 'Left full screen', copy: 'Copy attempt', paste: 'Paste attempt', contextmenu: 'Right-click', devtools: 'Developer tools', keyboard: 'Blocked shortcut' };
const STATUS = { completed: ['Completed', 'success'], submitted: ['Completed', 'success'], auto_submitted: ['Auto-submitted', 'warning'] };

export async function topicTitleMap(api) {
  try {
    const syllabus = await api.syllabus();
    const map = {};
    (syllabus.sections || []).forEach((s) => (s.groups || []).forEach((g) => (g.topics || []).forEach((t) => { map[t.id] = t.title; })));
    return map;
  } catch { return {}; }
}

async function nextMock(api, currentId) {
  try {
    const mocks = await api.mocks();
    return mocks.find((m) => m.status === 'new' && m.id !== currentId) || null;
  } catch { return null; }
}

function sectionCard(id, score, seconds, tone) {
  return h('section', { class: `card card-pad sec-card ch-${tone}`, 'aria-label': SECTION_TITLES[id] || `Section ${id}` },
    h('div', { class: 'stat-label' }, SECTION_TITLES[id] || `Section ${id}`),
    h('div', { class: 'score-big' }, score.score, h('small', ` / ${score.max}`)),
    h('div', { class: 'sec-stats' },
      h('div', h('b', score.correct), h('span', 'Correct')), h('div', h('b', score.wrong), h('span', 'Wrong')), h('div', h('b', score.unattempted), h('span', 'Skipped'))),
    h('div', { class: 'stat-sub' }, `Accuracy ${fmtPct(score.accuracy)} of attempted · Time used ${fmtTime(seconds || 0)}`));
}

function topicBlocks(topicAccuracy, titles) {
  const rows = topicAccuracy.map((t) => ({ label: titles[t.topic] || t.topic, value: t.score_pct, display: `${t.score_pct}%`, sub: `${t.correct}/${t.total} correct`, href: `#/topic/${encodeURIComponent(t.topic)}`, raw: t })).sort((a, b) => a.value - b.value);
  const half = Math.min(6, Math.ceil(rows.length / 2));
  const weakest = rows.slice(0, half);
  const strongest = rows.slice(rows.length - Math.min(half, rows.length - half)).reverse();
  return { rows, weakest, strongest };
}

function repeatInsight(result) {
  const items = result.review || [];
  const repeats = items.filter((q) => q.is_repeat);
  const fresh = items.filter((q) => !q.is_repeat);
  const right = (list) => list.filter((q) => q.correct === true).length;
  const pct = (list) => (list.length ? Math.round((right(list) / list.length) * 100) : 0);
  if (!repeats.length) return h('p', { class: 'hint' }, 'This mock had no repeated questions.');
  const repeatPct = pct(repeats);
  const freshPct = pct(fresh);
  const verdict = repeatPct >= freshPct ? 'Repeats are paying off: you did at least as well on them as on new questions.' : 'You did better on new questions than on repeats. Revisit the earlier mocks’ explanations for these patterns.';
  return h('div', { class: 'stack' },
    h('div', { class: 'grid-cards' },
      stat('Repeated questions right', `${right(repeats)} / ${repeats.length}`, `${repeatPct}% accuracy`),
      stat('New questions right', `${right(fresh)} / ${fresh.length}`, `${freshPct}% accuracy`)),
    h('p', { class: 'mt-0' }, verdict),
    h('p', { class: 'hint' }, `Repeats come from high-yield patterns seen in ${result.repeat_info.earlier_mocks.length ? result.repeat_info.earlier_mocks.join(', ') : 'earlier mocks'}. ${repeats.filter((q) => q.high_yield).length} of the ${repeats.length} are tagged high-yield.`));
}

export async function render(root, ctx) {
  const { api, params } = ctx;
  const id = params.attemptId;
  let result;
  try {
    result = await api.result(id);
  } catch (error) {
    root.append(h('div', { class: 'page' }, error.status === 409
      ? h('div', { class: 'card card-pad' }, emptyState('This attempt is still in progress', 'Finish the exam to see your result.', h('a', { class: 'btn btn-primary', href: `#/exam/${encodeURIComponent(id)}` }, 'Back to the exam')))
      : errorCard(error, () => ctx.navigate(`#/result/${id}`))));
    return;
  }
  const [titles, next] = await Promise.all([topicTitleMap(api), nextMock(api, result.mock_id)]);
  const total = result.total;
  const [statusText, statusTone] = STATUS[result.status] || [result.status, 'muted'];
  const sectionIds = Object.keys(result.scores).sort();
  const sums = sectionIds.reduce((acc, s) => ({ correct: acc.correct + result.scores[s].correct, wrong: acc.wrong + result.scores[s].wrong, unattempted: acc.unattempted + result.scores[s].unattempted }), { correct: 0, wrong: 0, unattempted: 0 });
  const { rows, weakest, strongest } = topicBlocks(result.topic_accuracy, titles);
  const weakForQuiz = rows.filter((r) => r.raw.score_pct < 60).slice(0, 3);
  const base = `#/review/${encodeURIComponent(id)}`;

  const hero = h('section', { class: 'card card-pad score-hero', 'aria-label': 'Total score' },
    ring({ value: total.percent, size: 120, stroke: 12, label: 'Total score percent', sub: 'of marks' }),
    h('div',
      h('div', { class: 'stat-label' }, 'Total score'),
      h('div', { class: 'score-big' }, total.score, h('small', ` / ${total.max}`)),
      h('p', { class: 'stat-sub mt-0' }, `${plural(sums.correct, 'correct answer')}, ${sums.wrong} wrong, ${sums.unattempted} skipped. Marking: +3 correct, −1 wrong, 0 skipped.`),
      h('p', { class: 'hint' }, `Illustrative reference only, not an official cut-off: 60% of marks would be ${Math.round(total.max * 0.6)}/${total.max}. Real cut-offs vary by course and batch, so track your own trend instead.`)));

  const violations = result.violations.length
    ? h('ul', { class: 'plain-list' }, result.violations.map((v) => h('li', h('span', VIOLATION_LABELS[v.kind] || v.kind, v.detail ? h('span', { class: 'hint' }, ` · ${v.detail}`) : null), h('span', { class: 'hint num' }, fmtDateTime(v.at)))))
    : h('p', { class: 'mt-0' }, 'No exam-discipline violations were recorded.');

  const ctas = h('div', { class: 'row-actions' },
    h('a', { class: 'btn btn-primary', href: base }, 'Review all answers'),
    h('a', { class: 'btn btn-secondary', href: `${base}?filter=wrong` }, 'Review wrong answers'),
    weakForQuiz.map((r) => h('a', { class: 'btn btn-secondary', href: r.href }, `Retake quiz: ${r.label}`)),
    next ? h('a', { class: 'btn btn-secondary', href: `#/mock/${encodeURIComponent(next.id)}` }, `Next mock: ${next.title}`) : h('a', { class: 'btn btn-secondary', href: '#/mocks' }, 'All mock tests'));

  root.append(h('div', { class: 'page' },
    h('div', { class: 'page-head' },
      h('div', h('h1', `Result · ${result.mock_title}`), h('p', `Submitted ${fmtDateTime(result.submitted_at)}`)),
      h('div', { class: 'row-actions' }, badge(statusText, statusTone), result.violations.length ? badge(plural(result.violations.length, 'violation'), 'danger') : null)),
    result.status === 'auto_submitted' ? callout('warning', h('strong', 'Auto-submitted. '), 'This attempt ended automatically (timer expiry or the violation limit). Unanswered questions count as skipped.') : null,
    hero,
    h('div', { class: 'grid-cards' }, sectionIds.map((s, i) => sectionCard(s, result.scores[s], result.time.by_section[s], i === 0 ? 1 : 2))),
    h('div', { class: 'grid-2' },
      card('Answer split', donut({ title: 'Answers overall', slices: [{ label: 'Correct', value: sums.correct, tone: 'ok' }, { label: 'Wrong', value: sums.wrong, tone: 'bad' }, { label: 'Skipped', value: sums.unattempted, tone: 'skip' }], centerText: `${sums.correct}`, centerSub: 'correct' })),
      card('Sections compared', groupedBar({ title: 'Answers by section', categories: sectionIds.map((s) => ({ label: `Section ${s}`, values: [{ name: 'Correct', value: result.scores[s].correct, tone: 'ok' }, { name: 'Wrong', value: result.scores[s].wrong, tone: 'bad' }, { name: 'Skipped', value: result.scores[s].unattempted, tone: 'skip' }] })) }))),
    card('Topic-wise accuracy', h('div', { class: 'grid-2' },
      h('div', h('h3', 'Needs work'), hBars({ title: 'Weakest topics', rows: weakest })),
      h('div', h('h3', 'Strongest'), hBars({ title: 'Strongest topics', rows: strongest, empty: 'Not enough topics to compare.' })))),
    h('div', { class: 'grid-2' },
      card('Time', h('dl', { class: 'kv' }, h('dt', 'Total used'), h('dd', fmtTime(result.time.total_seconds)), h('dt', 'Average per question'), h('dd', `${result.time.avg_per_question}s`), sectionIds.map((s) => [h('dt', `Section ${s}`), h('dd', fmtTime(result.time.by_section[s]))]))),
      card('Exam-discipline violations', violations)),
    card('Repeated questions', repeatInsight(result)),
    card('What next?', ctas),
    disclaimer()));
}
