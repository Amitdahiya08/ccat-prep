// Exam runner (#/exam/:attemptId): server-synced timer, palette, autosave with retry queue, section flow, fullscreen lock.
import { h, mount, mdEl, fmtTime, badge, confirmDialog, toast, initials } from '../ui.js';
import { ExamLock } from '../lock.js';
import { storage } from '../store.js';

const SYNC_MS = 30000;
const TIME_COMMIT_MS = 20000;
const MAX_ELAPSED_SEC = 600;
const AMBER_SEC = 600;
const RED_SEC = 120;
const AUTO_REDIRECT_MS = 6000;

let active = null;

export function destroy() {
  if (active) active.dispose();
  active = null;
}

export async function render(root, ctx) {
  const { api, params, navigate, store } = ctx;
  const attemptId = params.attemptId;
  const lock = new ExamLock({ report: (kind, detail) => api.reportViolation(attemptId, kind, detail) });
  const timers = new Set();
  const pending = new Map();
  let att = null;
  let questions = [];
  let answers = {};
  let idx = 0;
  let deadline = 0;
  let shownSecs = -1;
  let enteredAt = Date.now();
  let flushing = false;
  let retryTimer = null;
  let finished = false;
  let expiring = false;
  let syncing = false;
  let saveState = 'saved';
  let mockTitle = 'Mock test';
  const refs = {};
  // Display-only preference: the server deadline and auto-submit run regardless.
  const showTimer = storage.get('exam_show_timer', true) !== false;

  const every = (fn, ms) => { const t = setInterval(fn, ms); timers.add(t); return t; };
  const candidate = () => (store.get().profile && store.get().profile.name) || 'Candidate';

  // ---------- state ----------
  const answerOf = (qid) => answers[qid] || { selected: null, marked: false, visited: false, time_spent: 0 };
  const isAnswered = (qid) => answerOf(qid).selected !== null && answerOf(qid).selected !== undefined;
  function stateOf(q) {
    const a = answerOf(q.id);
    const answered = isAnswered(q.id);
    return { answered, marked: !!a.marked, visited: !!a.visited || answered };
  }
  function counts() {
    const c = { answered: 0, notAnswered: 0, notVisited: 0, marked: 0, answeredMarked: 0 };
    questions.forEach((q) => {
      const s = stateOf(q);
      if (s.answered && s.marked) c.answeredMarked += 1;
      else if (s.answered) c.answered += 1;
      else if (s.marked) c.marked += 1;
      else if (s.visited) c.notAnswered += 1;
      else c.notVisited += 1;
    });
    return c;
  }

  function applyAttempt(next) {
    const sectionChanged = !att || att.section !== next.section;
    att = next;
    questions = [...next.questions].sort((a, b) => a.position - b.position);
    answers = { ...next.answers };
    if (sectionChanged) idx = 0;
    deadline = performance.now() + next.seconds_left * 1000;
    shownSecs = -1;
    lock.setCounts(next.violation_count, next.max_violations);
  }

  // ---------- autosave ----------
  function takeElapsed() {
    const now = Date.now();
    const seconds = Math.min(Math.max(0, Math.round((now - enteredAt) / 1000)), MAX_ELAPSED_SEC);
    enteredAt = now;
    return seconds;
  }
  function queue(qid, patch, delta = 0) {
    const entry = pending.get(qid) || { fields: {}, delta: 0 };
    Object.assign(entry.fields, patch);
    entry.delta += delta;
    pending.set(qid, entry);
  }
  function save(qid, patch) {
    answers[qid] = { ...answerOf(qid), ...patch };
    queue(qid, patch);
    flush();
  }
  function commitTime() {
    const q = questions[idx];
    const seconds = takeElapsed();
    if (q && seconds > 0 && att && att.status === 'in_progress') { queue(q.id, {}, seconds); answers[q.id] = { ...answerOf(q.id), time_spent: answerOf(q.id).time_spent + seconds }; }
  }
  function setSaveState(next) {
    saveState = next;
    if (refs.save) {
      refs.save.textContent = { saved: 'All answers saved', saving: 'Saving…', offline: 'Offline: retrying…' }[next];
      refs.save.dataset.state = next;
    }
  }
  async function flush() {
    if (flushing || finished) return;
    flushing = true;
    setSaveState('saving');
    try {
      while (pending.size && !finished) {
        const [qid, snap] = pending.entries().next().value;
        pending.delete(qid);
        try {
          await api.saveAnswer(attemptId, { question_id: qid, ...snap.fields, time_spent_delta: snap.delta });
        } catch (error) {
          if (error.status === 0 || error.status >= 500) {
            const newer = pending.get(qid);
            pending.set(qid, { fields: { ...snap.fields, ...(newer ? newer.fields : {}) }, delta: snap.delta + (newer ? newer.delta : 0) });
            setSaveState('offline');
            clearTimeout(retryTimer);
            retryTimer = setTimeout(() => { flushing = false; flush(); }, 3000);
            timers.add(retryTimer);
            return;
          }
          if (error.status === 409) { resync(true); } else { toast(error.detail || 'Could not save an answer.', 'error'); }
        }
      }
      setSaveState('saved');
    } finally {
      if (saveState !== 'offline') flushing = false; else flushing = true;
    }
  }
  async function flushAll() {
    commitTime();
    for (let i = 0; i < 4 && pending.size; i += 1) { flushing = false; await flush(); if (pending.size) await new Promise((r) => setTimeout(r, 400)); }
  }

  // ---------- timer / server sync ----------
  function tick() {
    if (finished || !att) return;
    const secs = Math.max(0, Math.ceil((deadline - performance.now()) / 1000));
    if (secs !== shownSecs) {
      shownSecs = secs;
      if (refs.timer) {
        refs.timerBox.dataset.level = secs <= RED_SEC ? 'red' : secs <= AMBER_SEC ? 'amber' : 'ok';
        if (showTimer) {
          refs.timer.textContent = fmtTime(secs);
          refs.timerBox.setAttribute('aria-label', `Time left ${fmtTime(secs)}`);
        } else {
          const total = Math.max(1, Math.round((att.section_minutes || 60) * 60));
          refs.timerBar.style.width = `${Math.max(0, Math.min(100, (secs / total) * 100))}%`;
        }
      }
    }
    if (secs === 0 && !expiring) expire();
  }
  async function expire() {
    expiring = true;
    try {
      await flushAll();
      try { await api.submitSection(attemptId, att.section); } catch { /* already closed by the server */ }
      await reload('Time is up. ');
    } finally { expiring = false; }
  }
  // Light poll: refresh deadline and violation count; full reload only if the server moved on.
  async function resync(force = false) {
    if (syncing || finished) return;
    syncing = true;
    try {
      const next = await api.attempt(attemptId);
      if (next.status !== 'in_progress') { finish(next); return; }
      if (force || next.section !== att.section) { await flushAll(); await reload(); return; }
      att = { ...att, violation_count: next.violation_count, max_violations: next.max_violations };
      deadline = performance.now() + next.seconds_left * 1000;
      lock.setCounts(next.violation_count, next.max_violations);
      paintViolations();
    } catch { /* offline: the next poll retries */ } finally { syncing = false; }
  }
  async function reload(prefix = '') {
    const next = await api.attempt(attemptId);
    if (next.status !== 'in_progress') { finish(next); return; }
    const sectionChanged = !att || next.section !== att.section;
    applyAttempt(next);
    enteredAt = Date.now();
    lock.grace(2500);
    if (sectionChanged && prefix) toast(`${prefix}Section ${next.section} is now open.`, 'info');
    paintAll();
  }

  // ---------- finishing ----------
  function finish(final) {
    if (finished) return;
    finished = true;
    pending.clear();
    timers.forEach((t) => { clearInterval(t); clearTimeout(t); });
    lock.stop();
    const result = `#/result/${attemptId}`;
    if (final && final.status === 'auto_submitted') {
      const byViolations = final.violation_count >= final.max_violations && final.max_violations > 0;
      mount(root, h('div', { class: 'exam-notice' }, h('div', { class: 'card card-pad exam-notice-card', role: 'alertdialog', 'aria-labelledby': 'notice-title' },
        h('h1', { id: 'notice-title' }, 'Exam submitted automatically'),
        h('p', byViolations ? `The violation limit (${final.max_violations}) was reached, so your attempt was submitted with the answers saved so far.` : 'Time ran out, so your attempt was submitted with the answers saved so far.'),
        h('a', { class: 'btn btn-primary btn-lg', href: result }, 'View result'))));
      timers.add(setTimeout(() => navigate(result), AUTO_REDIRECT_MS));
      return;
    }
    navigate(result);
  }

  // ---------- actions ----------
  function go(next) {
    if (next < 0 || next >= questions.length || next === idx) return;
    commitTime();
    idx = next;
    visit();
    paintQuestion();
    paintPalette();
    flush();
  }
  function visit() {
    const q = questions[idx];
    if (q && !answerOf(q.id).visited) save(q.id, { visited: true });
  }
  const select = (value) => { save(questions[idx].id, { selected: value, visited: true }); paintQuestion(); paintPalette(); };
  const clearResponse = () => { save(questions[idx].id, { selected: null }); paintQuestion(); paintPalette(); };
  const toggleMark = () => { save(questions[idx].id, { marked: !answerOf(questions[idx].id).marked }); paintQuestion(); paintPalette(); };
  function markAndNext() {
    const q = questions[idx];
    save(q.id, { marked: !answerOf(q.id).marked });
    if (idx < questions.length - 1) go(idx + 1); else { paintQuestion(); paintPalette(); }
  }
  function saveAndNext() {
    if (idx < questions.length - 1) go(idx + 1);
    else toast('This is the last question. Use Submit Section when you are ready.', 'info');
  }

  async function submitSection() {
    commitTime();
    const c = counts();
    const last = att.section === 'B';
    const row = (label, value) => h('tr', null, h('th', { scope: 'row' }, label), h('td', null, String(value)));
    const body = h('div', null,
      h('table', { class: 'table table-compact submit-summary' }, h('tbody', null,
        row('Answered', c.answered + c.answeredMarked), row('Not answered', c.notAnswered), row('Marked for review', c.marked + c.answeredMarked), row('Not visited', c.notVisited))),
      h('p', null, last ? 'This ends the exam and shows your result.' : 'You will not be able to return to Section A. Section B starts immediately with its own 60-minute timer.'),
      c.marked + c.answeredMarked ? h('p', { class: 'hint' }, 'Questions marked for review are submitted with whatever answer is selected.') : null);
    const ok = await confirmDialog({ title: `Submit Section ${att.section}?`, message: body, confirmText: last ? 'Submit exam' : `Submit Section ${att.section}`, danger: true });
    if (!ok || finished) return;
    expiring = true;
    try {
      await flushAll();
      lock.grace(2500);
      await api.submitSection(attemptId, att.section);
      await reload('');
    } catch (error) {
      toast(error.detail || error.message, 'error');
    } finally { expiring = false; }
  }

  // ---------- painting ----------
  function paintViolations() {
    if (!refs.violations) return;
    const n = att.violation_count;
    refs.violations.textContent = `Violations ${n}/${att.max_violations}`;
    refs.violations.dataset.level = n === 0 ? 'none' : n >= att.max_violations - 1 ? 'high' : 'some';
  }
  function paintSectionTabs() {
    mount(refs.sections, ['A', 'B'].map((s) => {
      const state = s === att.section ? 'current' : s < att.section ? 'done' : 'locked';
      const label = state === 'done' ? `Section ${s} (submitted)` : state === 'locked' ? `Section ${s} (locked)` : `Section ${s}`;
      return h('span', { class: 'exam-sec', 'data-state': state, 'aria-current': state === 'current' ? 'true' : null }, state === 'locked' ? '🔒 ' : state === 'done' ? '✓ ' : '', label);
    }));
  }
  function paintPalette() {
    const c = counts();
    mount(refs.legend,
      [['pal-answered', c.answered, 'Answered'], ['pal-notanswered', c.notAnswered, 'Not answered'], ['pal-unvisited', c.notVisited, 'Not visited'],
        ['pal-marked', c.marked, 'Marked for review'], ['pal-answered pal-marked', c.answeredMarked, 'Answered + marked']]
        .map(([cls, n, text]) => h('li', null, h('span', { class: `pal pal-demo ${cls}` }, String(n)), text)));
    mount(refs.palette, questions.map((q, i) => {
      const s = stateOf(q);
      const cls = ['pal'];
      if (s.answered) cls.push('pal-answered');
      if (s.marked) cls.push('pal-marked');
      if (!s.answered && !s.marked) cls.push(s.visited ? 'pal-notanswered' : 'pal-unvisited');
      if (i === idx) cls.push('pal-current');
      const label = `Question ${i + 1}: ${s.answered ? 'answered' : s.visited ? 'not answered' : 'not visited'}${s.marked ? ', marked for review' : ''}`;
      return h('button', { type: 'button', class: cls.join(' '), 'aria-label': label, 'aria-current': i === idx ? 'step' : null, onClick: () => go(i) }, String(i + 1));
    }));
    refs.submit.textContent = att.section === 'B' ? 'Submit exam' : 'Submit Section A';
  }
  function paintQuestion() {
    const q = questions[idx];
    if (!q) { mount(refs.main, h('p', 'No questions in this section.')); return; }
    const a = answerOf(q.id);
    const name = `q-${q.id}`;
    mount(refs.main,
      h('div', { class: 'q-meta' },
        h('h2', { class: 'q-number' }, `Question ${idx + 1} of ${questions.length}`),
        h('span', { class: 'q-marks' }, '+3 / −1'),
        a.marked ? badge('Marked for review', 'primary') : null),
      mdEl(q.question, 'prose q-text'),
      h('fieldset', { class: 'q-options' },
        h('legend', { class: 'sr-only' }, 'Choose one answer'),
        q.options.map((text, i) => h('label', { class: `q-option${a.selected === i ? ' is-selected' : ''}` },
          h('input', { type: 'radio', name, value: String(i), checked: a.selected === i, onChange: () => select(i) }),
          h('span', { class: 'q-key', 'aria-hidden': 'true' }, String(i + 1)),
          h('span', { class: 'q-opt-text' }, text)))));
    refs.mark.textContent = a.marked ? 'Unmark & Next' : 'Mark for Review & Next';
    refs.prev.disabled = idx === 0;
    refs.clear.disabled = a.selected === null || a.selected === undefined;
    refs.mainScroll.scrollTop = 0;
  }
  function paintAll() {
    refs.title.textContent = mockTitle;
    paintSectionTabs();
    paintViolations();
    paintQuestion();
    paintPalette();
    visit();
    tick();
  }

  // ---------- shortcuts ----------
  function onKey(e) {
    if (finished || lock.blocked || e.ctrlKey || e.metaKey || e.altKey) return;
    if (document.querySelector('.modal-backdrop, .lock-overlay')) return;
    if (/^[1-4]$/.test(e.key)) { e.preventDefault(); select(Number(e.key) - 1); return; }
    const key = e.key.toLowerCase();
    if (key === 'n') { e.preventDefault(); saveAndNext(); } else if (key === 'p') { e.preventDefault(); go(idx - 1); } else if (key === 'm') { e.preventDefault(); toggleMark(); }
  }

  // ---------- layout ----------
  const skeletonRoot = h('div', { class: 'exam-root' }, h('p', { class: 'exam-loading' }, 'Loading your exam…'));
  mount(root, skeletonRoot);
  try {
    applyAttempt(await api.attempt(attemptId));
  } catch (error) {
    mount(root, h('div', { class: 'exam-notice' }, h('div', { class: 'card card-pad exam-notice-card' }, h('h1', 'Cannot open this exam'), h('p', error.detail || error.message), h('a', { class: 'btn btn-primary', href: '#/mocks' }, 'Back to mock tests'))));
    finished = true;
    return;
  }
  if (att.status !== 'in_progress') { finish(att); return; }

  refs.title = h('div', { class: 'exam-title' });
  refs.sections = h('div', { class: 'exam-secs' });
  refs.violations = h('span', { class: 'exam-violations', role: 'status' });
  refs.timer = h('span', { class: 'exam-timer-value' }, '--:--');
  refs.timerBar = h('div', { class: 'progress-bar' });
  refs.timerBox = showTimer
    ? h('div', { class: 'exam-timer', role: 'timer', 'data-level': 'ok' }, h('span', { class: 'exam-timer-label' }, 'Time left'), refs.timer)
    : h('div', { class: 'exam-timer', role: 'timer', 'data-level': 'ok', 'aria-label': 'Time remaining bar (countdown hidden in Settings)', style: { minWidth: '8rem' } },
      h('span', { class: 'exam-timer-label' }, 'Time left'), h('div', { class: 'progress progress-sm', style: { width: '8rem' } }, refs.timerBar));
  refs.main = h('div', { class: 'exam-question' });
  refs.mainScroll = h('main', { class: 'exam-main', id: 'main' }, refs.main);
  refs.legend = h('ul', { class: 'legend legend-counts' });
  refs.palette = h('div', { class: 'palette exam-palette', role: 'group', 'aria-label': 'Question palette' });
  refs.submit = h('button', { type: 'button', class: 'btn btn-primary btn-lg exam-submit', onClick: submitSection }, 'Submit');
  refs.save = h('span', { class: 'exam-save', role: 'status', 'data-state': 'saved' }, 'All answers saved');
  refs.prev = h('button', { type: 'button', class: 'btn btn-secondary', onClick: () => go(idx - 1) }, 'Previous');
  refs.clear = h('button', { type: 'button', class: 'btn btn-secondary', onClick: clearResponse }, 'Clear Response');
  refs.mark = h('button', { type: 'button', class: 'btn btn-secondary exam-mark', onClick: markAndNext }, 'Mark for Review & Next');
  refs.next = h('button', { type: 'button', class: 'btn btn-primary', onClick: saveAndNext }, 'Save & Next');

  const examRoot = h('div', { class: 'exam-root' },
    h('header', { class: 'exam-head' },
      h('div', { class: 'exam-head-left' }, h('span', { class: 'exam-brand' }, 'C-CAT Online Test'), refs.title, refs.sections),
      h('div', { class: 'exam-head-right' },
        h('div', { class: 'exam-candidate' }, h('span', { class: 'avatar', 'aria-hidden': 'true' }, initials(candidate())), h('span', { class: 'exam-candidate-name' }, candidate())),
        refs.violations, refs.timerBox)),
    h('div', { class: 'exam-body' },
      refs.mainScroll,
      h('aside', { class: 'exam-side', 'aria-label': 'Question palette' },
        h('h2', { class: 'exam-side-title' }, 'Question palette'), refs.legend, refs.palette, refs.submit)),
    h('footer', { class: 'exam-foot' },
      h('div', { class: 'exam-foot-left' }, refs.prev, refs.mark, refs.clear),
      h('div', { class: 'exam-foot-right' }, h('span', { class: 'exam-hint' }, 'Keys: 1-4 choose · N next · P previous · M mark'), refs.save, refs.next)));
  mount(root, examRoot);

  api.getProfile().then((p) => { store.set({ profile: p }); document.querySelector('.exam-candidate-name').textContent = p.name || 'Candidate'; }).catch(() => {});
  api.mock(att.mock_id).then((m) => { mockTitle = m.title; refs.title.textContent = m.title; }).catch(() => {});

  paintAll();
  every(tick, 250);
  every(() => resync(), SYNC_MS);
  every(() => { commitTime(); flush(); }, TIME_COMMIT_MS);
  const onVisible = () => { if (!document.hidden) { resync(); flush(); } };
  const onOnline = () => { flushing = false; flush(); resync(); };
  document.addEventListener('visibilitychange', onVisible);
  window.addEventListener('online', onOnline);
  document.addEventListener('keydown', onKey);
  lock.on('violation', (v) => {
    att = { ...att, violation_count: v.count, max_violations: v.max };
    paintViolations();
    if (v.autoSubmitted) resync(true);
  });

  active = {
    dispose() {
      const leaving = !finished;
      timers.forEach((t) => { clearInterval(t); clearTimeout(t); });
      document.removeEventListener('visibilitychange', onVisible);
      window.removeEventListener('online', onOnline);
      document.removeEventListener('keydown', onKey);
      finished = true;
      if (leaving) {
        // Navigating away mid-exam: log it and bounce back; the fullscreen state is kept for the return.
        lock.stop({ keepFullscreen: true });
        api.reportViolation(attemptId, 'nav_attempt', 'left the exam page').catch(() => {});
        setTimeout(() => { if (!location.hash.startsWith('#/exam/') && !location.hash.startsWith('#/result/')) location.hash = `#/exam/${attemptId}`; }, 0);
      }
    },
  };

  lock.grace(2500);
  await lock.start();
}
