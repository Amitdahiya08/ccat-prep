// Topic page: long-form reading flow with TOC, inline quiz, personal notes autosave, bookmarks, quick practice, prev/next.
import { h, mount, md, mdEl, badge, card, icon, emptyState, errorCard, skeleton, toast, plural, fmtPct } from '../ui.js';
import { storage } from '../store.js';

const STATUS = { not_started: 'Not started', in_progress: 'In progress', completed: 'Completed' };
const TAB_TO_SECTION = { notes: 'sec-c0', formulas: 'sec-formulas', examples: 'sec-examples', traps: 'sec-traps', quiz: 'sec-quiz', mynotes: 'sec-notes' };
const WORDS_PER_MINUTE = 200;
const SPY_OFFSET_PX = 110;
const AUTOSAVE_MS = 800;
const LETTERS = 'ABCDEFGH';

let pendingSave = null;
let teardown = null;

function questionCard(q, index, state) {
  const { selected, result, bookmarked, onSelect, onBookmark } = state;
  const el = h('div', { class: 'question', 'data-state': result ? (result.correct ? 'correct' : 'wrong') : null });
  const group = h('fieldset', { class: 'options' }, h('legend', { class: 'question-text' }, `${index + 1}. ${q.question}`),
    q.options.map((text, i) => {
      const mark = result ? (i === result.answer ? 'right' : (i === result.selected ? 'wrong' : null)) : null;
      const input = h('input', { type: 'radio', name: `q-${q.id}`, value: i, checked: (result ? result.selected : selected) === i, disabled: !!result, onChange: () => onSelect(i) });
      return h('label', { class: 'option', 'data-mark': mark }, input, h('span', h('strong', `${LETTERS[i]}. `), text, result && i === result.answer ? h('span', { class: 'sr-only' }, ' (correct answer)') : null, result && i === result.selected && i !== result.answer ? h('span', { class: 'sr-only' }, ' (your answer)') : null));
    }));
  const bm = h('button', { type: 'button', class: 'btn btn-ghost btn-icon bm-btn', 'aria-pressed': String(!!bookmarked), 'aria-label': 'Bookmark question', title: 'Bookmark question', onClick: () => onBookmark(bm) }, icon('bookmark'));
  el.append(h('div', { class: 'question-head' }, h('div', { style: { flex: 1 } }, group), bm));
  if (result) {
    el.append(h('div', { class: 'explain' }, h('strong', result.correct ? 'Correct. ' : (result.selected == null ? 'Not answered. ' : 'Incorrect. ')), result.explanation || ''));
  }
  return el;
}

// Runs a set of questions: pick answers, submit via `submit(answers)`, show results. Shared by topic quiz and quick practice.
function questionSet({ questions, submit, draftKey, bookmarkIds, ctx, onResult, retryLabel = 'Retry quiz', onRetry }) {
  const box = h('div');
  const answers = draftKey ? (storage.get(draftKey, {}) || {}) : {};
  const valid = new Set(questions.map((q) => q.id));
  Object.keys(answers).forEach((k) => { if (!valid.has(k)) delete answers[k]; });
  const saveDraft = () => { if (draftKey) storage.set(draftKey, answers); };

  async function toggleBookmark(q, btn) {
    const on = !bookmarkIds.has(q.id);
    btn.disabled = true;
    const res = await ctx.api.safe(on ? ctx.api.addBookmark({ question_id: q.id }) : ctx.api.del(`/bookmarks/${encodeURIComponent(q.id)}`));
    btn.disabled = false;
    if (res === undefined) return;
    if (on) bookmarkIds.add(q.id); else bookmarkIds.delete(q.id);
    btn.setAttribute('aria-pressed', String(on));
    toast(on ? 'Question bookmarked' : 'Bookmark removed', 'success');
  }

  function paintQuestions(results) {
    const byId = results ? Object.fromEntries(results.results.map((r) => [r.id, r])) : null;
    const cards = questions.map((q, i) => questionCard(q, i, {
      selected: answers[q.id], result: byId && byId[q.id], bookmarked: bookmarkIds.has(q.id),
      onSelect: (idx) => { answers[q.id] = idx; saveDraft(); updateCount(); },
      onBookmark: (btn) => toggleBookmark(q, btn),
    }));
    const count = h('span', { class: 'muted', role: 'status' });
    function updateCount() { count.textContent = `${Object.keys(answers).length} of ${questions.length} answered`; }
    updateCount();
    if (results) {
      mount(box,
        h('div', { class: 'score-banner', role: 'status' }, h('strong', `${results.score}/${results.total}`), h('span', `${fmtPct(results.total ? (100 * results.score) / results.total : 0)} correct`),
          h('button', { type: 'button', class: 'btn btn-secondary', onClick: () => { questions.forEach((q) => delete answers[q.id]); saveDraft(); if (onRetry) onRetry(); else paintQuestions(null); } }, retryLabel)),
        cards);
      return;
    }
    const submitBtn = h('button', { type: 'button', class: 'btn btn-primary', onClick: async () => {
      if (!Object.keys(answers).length) { toast('Pick at least one answer first.', 'error'); return; }
      submitBtn.disabled = true;
      const res = await ctx.api.safe(submit({ ...answers }));
      submitBtn.disabled = false;
      if (!res) return;
      if (draftKey) storage.remove(draftKey);
      if (onResult) onResult(res);
      paintQuestions(res);
      box.scrollIntoView({ block: 'start' });
    } }, 'Submit answers');
    mount(box, cards, h('div', { class: 'row' }, submitBtn, count));
  }
  paintQuestions(null);
  return box;
}

function quickPractice(topic, bookmarkIds, ctx) {
  const out = h('div');
  const n = h('input', { class: 'input', id: 'qp-n', type: 'number', min: 1, max: 30, value: 5, style: { width: '6rem' } });
  const diff = h('select', { class: 'select', id: 'qp-diff' }, [['', 'Any difficulty'], ['easy', 'Easy'], ['medium', 'Medium'], ['hard', 'Hard']].map(([v, l]) => h('option', { value: v }, l)));
  const hy = h('input', { type: 'checkbox', id: 'qp-hy' });
  const go = h('button', { type: 'button', class: 'btn btn-secondary', onClick: async () => {
    go.disabled = true;
    const res = await ctx.api.safe(ctx.api.practice({ topic: topic.id, n: Math.max(1, Math.min(30, Number(n.value) || 5)), difficulty: diff.value, high_yield: hy.checked ? 'true' : '' }));
    go.disabled = false;
    if (!res) return;
    if (!res.questions.length) { mount(out, emptyState('No questions match', 'Try another difficulty or turn off the high-yield filter.')); return; }
    mount(out, questionSet({ questions: res.questions, submit: (answers) => ctx.api.checkPractice({ answers }), bookmarkIds, ctx, retryLabel: 'New practice set', onRetry: () => go.click() }));
  } }, 'Start practice');
  return card('Quick custom practice', h('div', { class: 'stack' },
    h('div', { class: 'row' },
      h('div', { class: 'field', style: { margin: 0 } }, h('label', { for: 'qp-n' }, 'Questions'), n),
      h('div', { class: 'field', style: { margin: 0 } }, h('label', { for: 'qp-diff' }, 'Difficulty'), diff),
      h('label', { class: 'checkbox-row', for: 'qp-hy' }, hy, 'High-yield only'), go),
    out), { className: 'mt-4' });
}

function notesPanel(topic, ctx) {
  const area = h('textarea', { class: 'textarea notes-area', id: 'my-notes', 'aria-label': 'Your notes', placeholder: 'Write your own tips, mistakes and reminders. Saved automatically.' });
  area.value = topic.notes_text || '';
  const status = h('span', { class: 'save-state', role: 'status' }, area.value ? 'Saved' : 'Nothing saved yet');
  let timer = null;
  let dirty = false;
  async function save() {
    clearTimeout(timer);
    if (!dirty) return;
    dirty = false;
    status.textContent = 'Saving…';
    try { await ctx.api.saveTopicNotes(topic.id, area.value); status.textContent = 'Saved'; } catch (e) { dirty = true; status.textContent = 'Could not save, will retry'; toast(e.detail || e.message, 'error'); }
  }
  pendingSave = save;
  area.addEventListener('input', () => { dirty = true; status.textContent = 'Unsaved changes…'; clearTimeout(timer); timer = setTimeout(save, AUTOSAVE_MS); });
  area.addEventListener('blur', save);
  return h('div', { class: 'card card-pad stack' }, h('div', { class: 'row', style: { justifyContent: 'space-between' } }, h('label', { for: 'my-notes', class: 'label' }, 'Your notes'), status), area);
}

const bullets = (items, cls) => (items && items.length ? h('ul', { class: `bullets ${cls || ''}` }, items.map((t) => h('li', mdInline(t)))) : null);
function mdInline(text) { const s = h('span'); s.innerHTML = md(text).replace(/^<p>|<\/p>$/g, ''); return s; }
const none = (what) => h('div', { class: 'card card-pad' }, emptyState(`No ${what}`, 'This topic has no content in this section yet.'));

export async function render(root, ctx) {
  pendingSave = null;
  if (teardown) teardown();
  mount(root, h('div', { class: 'page' }, skeleton(4)));
  let topic; let syllabus = null; let bookmarks = [];
  try {
    topic = await ctx.api.topic(ctx.params.id);
    [syllabus, bookmarks] = await Promise.all([ctx.api.syllabus().catch(() => null), ctx.api.bookmarks().then((b) => b.bookmarks.map((x) => x.id)).catch(() => [])]);
  } catch (error) {
    mount(root, h('div', { class: 'page' }, error.status === 404
      ? emptyState('Topic not found', 'That topic does not exist.', h('a', { class: 'btn btn-primary', href: '#/syllabus' }, 'Back to syllabus'))
      : errorCard(error, () => render(root, ctx))));
    return;
  }
  document.title = `${topic.title} · CCAT Prep`;
  const bookmarkIds = new Set(bookmarks);
  const progress = topic.progress || { status: 'not_started' };
  const flat = syllabus ? syllabus.sections.flatMap((s) => s.groups.flatMap((g) => g.topics)) : [];
  const idx = flat.findIndex((t) => t.id === topic.id);
  const prev = idx > 0 ? flat[idx - 1] : null;
  const next = idx >= 0 && idx < flat.length - 1 ? flat[idx + 1] : null;

  const statusBadge = h('span');
  const completeBtn = h('button', { type: 'button', class: 'btn btn-primary' });
  const quizBadge = h('span');
  const paintStatus = () => {
    const done = progress.status === 'completed';
    mount(statusBadge, badge(STATUS[progress.status] || progress.status, done ? 'success' : progress.status === 'in_progress' ? 'warning' : 'muted'));
    mount(quizBadge, progress.quiz_best != null ? badge(`Quiz best ${fmtPct(progress.quiz_best)}`, progress.quiz_best >= 70 ? 'success' : 'warning') : null);
    completeBtn.textContent = done ? 'Completed. Undo' : 'Mark complete';
    completeBtn.className = `btn ${done ? 'btn-secondary' : 'btn-primary'}`;
    completeBtn.setAttribute('aria-pressed', String(done));
  };
  completeBtn.addEventListener('click', async () => {
    completeBtn.disabled = true;
    const res = await ctx.api.safe(ctx.api.setTopicProgress(topic.id, progress.status === 'completed' ? 'in_progress' : 'completed'));
    completeBtn.disabled = false;
    if (!res) return;
    Object.assign(progress, res);
    paintStatus();
    if (res.status === 'completed') toast('Topic marked complete', 'success');
  });
  paintStatus();

  const n = topic.notes || topic;
  const sections = []; // { id, label, el }
  const addSection = (id, label, ...body) => { const el = h('section', { class: 'chapter-sec', id }, h('h2', label), body); sections.push({ id, label, el }); return el; };

  if (n.summary) {
    const summary = h('div', { class: 'callout callout-info reader-summary', id: 'sec-summary' }, h('div', mdInline(n.summary)));
    sections.push({ id: 'sec-summary', label: 'Summary', el: summary });
  }
  (n.concepts || []).forEach((c, i) => addSection(`sec-c${i}`, c.heading, mdEl(c.body_md, 'prose reading')));
  if (!(n.concepts || []).length) sections.push({ id: 'sec-c0', label: 'Notes', el: h('section', { class: 'chapter-sec', id: 'sec-c0' }, none('notes')) });
  if ((n.formulas || []).length) {
    addSection('sec-formulas', 'Formulas', (n.formulas).map((f) => h('div', { class: 'formula' }, f.name ? h('span', { class: 'formula-name' }, f.name) : null, h('code', f.formula || ''), f.note ? h('span', { class: 'formula-note' }, f.note) : null)));
  }
  if ((n.shortcuts || []).length) addSection('sec-shortcuts', 'Shortcuts', bullets(n.shortcuts, 'reading-list'));
  if ((n.worked_examples || []).length) {
    addSection('sec-examples', 'Worked examples', n.worked_examples.map((ex, i) => h('details', { class: 'example', open: i === 0 }, h('summary', ex.problem), h('div', { class: 'example-body' }, mdEl(ex.solution_md, 'prose reading')))));
  }
  if ((n.traps || []).length) addSection('sec-traps', 'Common traps', bullets(n.traps, 'trap-list reading-list'));
  if ((n.high_yield || []).length) addSection('sec-hy', 'High-yield points', bullets(n.high_yield, 'hy-list reading-list'));

  const quizBody = () => {
    const wrap = h('div');
    if (!(topic.quiz || []).length) { mount(wrap, none('quiz questions')); return wrap; }
    const paint = () => mount(wrap, h('p', { class: 'muted mt-0' }, `${plural(topic.quiz.length, 'question')}. Pick answers, then submit to see explanations.`),
      questionSet({ questions: topic.quiz, draftKey: `quizdraft.${topic.id}`, bookmarkIds, ctx, submit: (answers) => ctx.api.submitTopicQuiz(topic.id, answers),
        onResult: (res) => { if (res.progress) { Object.assign(progress, res.progress); paintStatus(); } }, onRetry: paint }),
      quickPractice(topic, bookmarkIds, ctx));
    paint();
    return wrap;
  };
  addSection('sec-quiz', 'Check yourself: quiz', quizBody());
  addSection('sec-notes', 'Your notes', notesPanel(topic, ctx));

  const textOf = (v) => (v == null ? '' : String(v));
  const words = [n.summary, ...(n.concepts || []).map((c) => `${textOf(c.heading)} ${textOf(c.body_md)}`), ...(n.formulas || []).map((f) => `${textOf(f.name)} ${textOf(f.formula)} ${textOf(f.note)}`),
    ...(n.shortcuts || []), ...(n.worked_examples || []).map((e) => `${textOf(e.problem)} ${textOf(e.solution_md)}`), ...(n.traps || []), ...(n.high_yield || [])]
    .map(textOf).join(' ').split(/\s+/).filter(Boolean).length;
  const readMinutes = Math.max(1, Math.round(words / WORDS_PER_MINUTE));

  const tocEntries = sections.map(({ id, label }) => ({ id, label }));
  const scrollToSection = (id, smooth = true) => { const el = document.getElementById(id); if (el && el.scrollIntoView) el.scrollIntoView({ behavior: smooth ? 'smooth' : 'auto', block: 'start' }); };
  const tocLinks = tocEntries.map((e) => h('li', h('button', { type: 'button', class: 'toc-link', 'data-target': e.id, onClick: () => scrollToSection(e.id) }, e.label)));
  const tocSelect = h('select', { class: 'select toc-select', 'aria-label': 'Jump to section', onChange: (e) => { scrollToSection(e.target.value); } },
    tocEntries.map((e) => h('option', { value: e.id }, e.label)));
  const tocSide = h('nav', { class: 'toc', 'aria-label': 'On this page' }, h('p', { class: 'toc-title' }, 'On this page'), h('ol', { class: 'toc-list' }, tocLinks));
  const bar = h('div', { class: 'read-progress-bar' });
  const barWrap = h('div', { class: 'read-progress', role: 'progressbar', 'aria-label': 'Reading progress', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-valuenow': '0' }, bar);
  const article = h('article', { class: 'reader' }, sections.map((x) => x.el));

  const onScroll = () => {
    const rect = article.getBoundingClientRect();
    const span = rect.height - window.innerHeight;
    const pct = span > 0 ? Math.min(100, Math.max(0, (-rect.top / span) * 100)) : 100;
    bar.style.width = `${pct.toFixed(1)}%`;
    barWrap.setAttribute('aria-valuenow', String(Math.round(pct)));
    let current = tocEntries[0] && tocEntries[0].id;
    for (const e of tocEntries) { const el = document.getElementById(e.id); if (el && el.getBoundingClientRect().top <= SPY_OFFSET_PX) current = e.id; }
    tocLinks.forEach((li) => { const btn = li.firstChild; if (btn.dataset.target === current) btn.setAttribute('aria-current', 'true'); else btn.removeAttribute('aria-current'); });
    if (current) tocSelect.value = current;
  };
  let frame = null;
  const onScrollThrottled = () => { if (frame) return; frame = requestAnimationFrame(() => { frame = null; onScroll(); }); };
  window.addEventListener('scroll', onScrollThrottled, { passive: true });
  window.addEventListener('resize', onScrollThrottled);
  teardown = () => { window.removeEventListener('scroll', onScrollThrottled); window.removeEventListener('resize', onScrollThrottled); if (frame) cancelAnimationFrame(frame); teardown = null; };

  mount(root, h('div', { class: 'page topic-page' },
    barWrap,
    h('header', { class: 'topic-head' },
      h('p', { class: 'crumbs' }, h('a', { href: '#/syllabus' }, 'Syllabus'), ` / Section ${topic.section} / ${topic.group}`),
      h('div', { class: 'row' }, h('h1', topic.title), h('div', { class: 'row' }, statusBadge, quizBadge, h('span', { class: 'muted' }, `~${readMinutes} min read`), completeBtn))),
    h('div', { class: 'reader-layout' },
      h('aside', { class: 'toc-wrap' }, h('div', { class: 'toc-mobile' }, h('label', { class: 'toc-mobile-label', for: 'toc-select' }, 'On this page'), tocSelect), tocSide),
      article),
    h('nav', { class: 'topic-nav', 'aria-label': 'Topic navigation' },
      prev ? h('a', { class: 'btn btn-secondary topic-nav-link', href: `#/topic/${encodeURIComponent(prev.id)}`, rel: 'prev' }, h('span', { class: 'muted' }, '← Previous'), h('strong', prev.title)) : h('span'),
      next ? h('a', { class: 'btn btn-secondary topic-nav-link topic-nav-next', href: `#/topic/${encodeURIComponent(next.id)}`, rel: 'next' }, h('span', { class: 'muted' }, 'Next →'), h('strong', next.title)) : h('span'))));
  tocSelect.setAttribute('id', 'toc-select');
  onScroll();
  const target = TAB_TO_SECTION[ctx.query.tab];
  if (target && document.getElementById(target)) scrollToSection(target, false);
}

export function destroy() {
  if (teardown) teardown();
  if (pendingSave) { pendingSave(); pendingSave = null; }
}
