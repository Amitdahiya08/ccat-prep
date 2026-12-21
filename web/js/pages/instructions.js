// Pre-exam page: pattern, palette legend, rules, honest lock explanation, system checks, declaration, then Start/Resume.
import { h, mount, badge, disclaimer, errorCard, skeleton, toast } from '../ui.js';
import { enterFullscreen, fullscreenSupported } from '../lock.js';

const LEGEND = [
  ['pal-unvisited', '1', 'Not visited'],
  ['pal-notanswered', '2', 'Not answered'],
  ['pal-answered', '3', 'Answered'],
  ['pal-marked', '4', 'Marked for review'],
  ['pal-answered pal-marked', '5', 'Answered and marked for review'],
];

function checkRow(ok, label, detail) {
  return h('li', { class: `sys-check ${ok ? 'ok' : 'warn'}` }, h('span', { class: 'sys-dot', 'aria-hidden': 'true' }, ok ? '✓' : '!'), h('div', h('strong', label), h('div', { class: 'hint' }, detail)));
}

export async function render(root, ctx) {
  const { api, params, navigate } = ctx;
  const page = h('div', { class: 'page ins-page' });
  mount(root, page);
  mount(page, skeleton(5));

  let mock;
  let profile = null;
  let health = true;
  try {
    [mock, profile] = await Promise.all([api.mock(params.id), api.getProfile().catch(() => null)]);
  } catch (error) { mount(page, errorCard(error, () => render(root, ctx))); return; }
  try { await api.health(); } catch { health = false; }

  const maxViolations = (profile && profile.max_violations) || 3;
  const resuming = !!mock.in_progress_attempt_id;
  const sections = mock.sections || [];
  const minutes = sections[0] ? sections[0].minutes : 60;
  const marking = mock.marking || { correct: 3, wrong: -1, unattempted: 0 };
  const fsOk = fullscreenSupported();
  const wide = window.innerWidth >= 900;

  const declaration = h('input', { type: 'checkbox', id: 'declare' });
  const startBtn = h('button', { type: 'button', class: 'btn btn-primary btn-lg', disabled: true, onClick: () => start() }, resuming ? 'Resume exam' : 'Start exam');
  const note = h('p', { class: 'error-text', role: 'alert' });
  declaration.addEventListener('change', () => { startBtn.disabled = !declaration.checked || !health; });

  async function start() {
    startBtn.disabled = true;
    note.textContent = '';
    // Fullscreen must be requested synchronously from this click, before any await.
    const fullscreen = fsOk ? enterFullscreen() : Promise.resolve(true);
    if (!(await fullscreen)) {
      note.textContent = 'Fullscreen is required to start. Allow fullscreen in your browser and click again.';
      startBtn.disabled = !declaration.checked;
      return;
    }
    try {
      const { attempt_id: attemptId } = await api.startAttempt(mock.id);
      navigate(`#/exam/${attemptId}`);
    } catch (error) {
      if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
      note.textContent = error.detail || error.message;
      startBtn.disabled = !declaration.checked;
      toast(error.detail || error.message, 'error');
    }
  }

  const patternRows = sections.map((s) => h('tr', null,
    h('th', { scope: 'row' }, `Section ${s.id}`), h('td', null, `${s.questions} questions`), h('td', null, `${s.minutes} min`), h('td', null, `${s.max_marks} marks`)));
  const bp = (id) => {
    const entries = Object.entries((mock.blueprint && mock.blueprint[id]) || {}).filter(([, v]) => typeof v === 'number');
    return entries.length ? entries.map(([k, v]) => `${k.replace(/_/g, ' ')} ${v}`).join(' · ') : null;
  };

  mount(page,
    h('header', { class: 'page-head' },
      h('div', h('p', { class: 'eyebrow' }, `Day ${mock.day} mock`), h('h1', mock.title)),
      resuming ? badge('Attempt in progress: the clock is still running', 'warning') : null),
    disclaimer(),
    h('div', { class: 'ins-grid' },
      h('section', { class: 'card card-pad' },
        h('h2', { class: 'card-title' }, 'Exam pattern'),
        h('div', { class: 'table-wrap' }, h('table', { class: 'table table-compact' }, h('tbody', patternRows))),
        sections.map((s) => (bp(s.id) ? h('p', { class: 'hint' }, `Section ${s.id}: ${bp(s.id)}`) : null)),
        h('p', null, `Marking: +${marking.correct} for a correct answer, ${marking.wrong} for a wrong answer, 0 if unattempted. Each section runs ${minutes} minutes on a server clock; Section B starts only after Section A is submitted or expires.`)),
      h('section', { class: 'card card-pad' },
        h('h2', { class: 'card-title' }, 'Question palette'),
        h('ul', { class: 'legend' }, LEGEND.map(([cls, n, text]) => h('li', null, h('span', { class: `pal pal-demo ${cls}` }, n), text))),
        h('p', { class: 'hint' }, 'Shortcuts: 1-4 choose an option, N next, P previous, M mark for review.'))),
    h('section', { class: 'card card-pad' },
      h('h2', { class: 'card-title' }, 'Rules'),
      h('ul', { class: 'ins-rules' }, (mock.instructions || []).map((text) => h('li', text)))),
    h('section', { class: 'card card-pad' },
      h('h2', { class: 'card-title' }, 'About the screen lock (please read)'),
      h('div', { class: 'callout callout-warning' }, h('div',
        h('p', { class: 'mt-0' }, 'This is a best-effort browser lock, not a real proctor. A web page cannot lock your computer.'),
        h('ul', null,
          h('li', 'The exam runs in fullscreen. Leaving fullscreen, switching tabs, losing window focus, copy/paste, right-click and common devtools, reload and print shortcuts are detected and blocked where the browser allows.'),
          h('li', 'OS-level shortcuts (Alt/Cmd+Tab, the Windows key, screenshots, closing the tab with some shortcuts) cannot be blocked by any website; at best they are noticed afterwards.'),
          h('li', `Every violation is logged with its time and shown on your result. After ${maxViolations} violations the whole attempt is submitted automatically. You can change this limit in Settings.`),
          h('li', 'After each violation the exam is covered until you click to return to fullscreen. The timer keeps running while you are away.'),
          h('li', 'Refreshing the page never resets the timer: it is counted on the server.')))),
      h('h3', null, 'System check'),
      h('ul', { class: 'sys-checks' },
        checkRow(health, 'Local server', health ? 'CCAT Prep is reachable.' : 'Cannot reach the local server. Restart the app.'),
        checkRow(fsOk, 'Fullscreen support', fsOk ? 'Your browser supports fullscreen.' : 'Fullscreen is not supported in this browser; the lock will be degraded.'),
        checkRow(wide, 'Screen size', wide ? 'Window is wide enough for the exam layout.' : 'A wider window (at least 900px) is recommended.'),
        checkRow(!!(navigator.keyboard && navigator.keyboard.lock), 'Esc key capture', navigator.keyboard && navigator.keyboard.lock ? 'Available: Esc is captured in fullscreen.' : 'Not available here: Esc will exit fullscreen and count as a violation.'))),
    h('section', { class: 'card card-pad ins-start' },
      h('label', { class: 'checkbox-row', for: 'declare' }, declaration,
        h('span', `I have read the instructions${profile && profile.name ? `, ${profile.name}` : ''}, and I will attempt this mock honestly in one sitting, without help.`)),
      note,
      h('div', { class: 'ins-start-actions' },
        h('a', { class: 'btn btn-ghost', href: '#/mocks' }, 'Back to mocks'),
        startBtn)));
}
