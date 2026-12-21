/* EXAM LOCK: best-effort "screen lock" for the exam runner (isolated so any page can reuse it).
 *
 * API:  const lock = new ExamLock({ report(kind, detail) -> Promise<{count,max,auto_submitted}> });
 *       await lock.start()   engages now if already fullscreen, else shows a "Enter fullscreen" gate that needs a click
 *       lock.grace(ms)       ignore programmatic transitions (section switch, browser permission prompt)
 *       lock.setCounts(count, max)   seed the violation counter shown in the overlay
 *       lock.stop({keepFullscreen})  removes every listener/overlay and leaves fullscreen unless told not to
 *       lock.on('violation'|'engaged'|'blocked'|'resumed'|'stopped', fn) -> off()
 *       enterFullscreen() / isFullscreen() / fullscreenSupported()  helpers (call enterFullscreen from a click handler).
 * Violation kinds: fullscreen_exit, tab_hidden, window_blur, copy_paste, context_menu, devtools_key, nav_attempt, reload_attempt.
 *
 * What it CAN do: request fullscreen, detect leaving it / hiding the tab / losing window focus, swallow copy/cut/paste, the
 * context menu, selection, dragging and the common devtools/reload/print/save shortcuts the page still receives, guard
 * reload/close with beforeunload, capture Esc via the Keyboard Lock API where the browser offers it, and block the exam
 * behind an overlay until the candidate clicks back into fullscreen. One incident counts once, however many events it fires.
 * What it CANNOT do: browsers cannot truly lock the computer. OS shortcuts (Alt/Cmd+Tab, Win key, Ctrl+Alt+Del, screenshots,
 * Ctrl+T/W/N in most browsers), a second monitor, other devices, or devtools opened from the browser menu cannot be blocked;
 * they are only noticed afterwards (blur / hidden) or not at all. This is deterrence plus an audit trail, not proctoring.
 */
import { h } from './ui.js';

const root = () => document.documentElement;
export const fullscreenSupported = () => !!(root().requestFullscreen || root().webkitRequestFullscreen);
export const isFullscreen = () => !!(document.fullscreenElement || document.webkitFullscreenElement);

// Must be called synchronously inside a user gesture; resolves true when fullscreen is active.
export async function enterFullscreen() {
  if (isFullscreen()) return true;
  const fn = root().requestFullscreen || root().webkitRequestFullscreen;
  if (!fn) return false;
  try {
    await fn.call(root(), { navigationUI: 'hide' });
    return isFullscreen();
  } catch { return false; }
}

async function leaveFullscreen() {
  if (!isFullscreen()) return;
  try { await (document.exitFullscreen || document.webkitExitFullscreen).call(document); } catch { /* already out */ }
}

const REASONS = {
  fullscreen_exit: 'You left fullscreen.',
  tab_hidden: 'You switched to another tab or minimised the window.',
  window_blur: 'The exam window lost focus.',
  copy_paste: 'Copy, cut and paste are disabled during the exam.',
  context_menu: 'The right-click menu is disabled during the exam.',
  devtools_key: 'That keyboard shortcut is disabled during the exam.',
  nav_attempt: 'Leaving the exam page is not allowed.',
  reload_attempt: 'Reloading the page is not allowed during the exam.',
};

const BLOCKED_LETTERS = new Set(['KeyU', 'KeyS', 'KeyP', 'KeyT', 'KeyW', 'KeyN']);
const DEVTOOLS_LETTERS = new Set(['KeyI', 'KeyJ', 'KeyC']);

export class ExamLock {
  constructor({ report, gapMs = 1200 } = {}) {
    this.report = report || (async () => ({ count: 0, max: 0, auto_submitted: false }));
    this.gapMs = gapMs;
    this.listeners = {};
    this.engaged = false;
    this.stopped = false;
    this.blocked = false;
    this.graceUntil = 0;
    this.lastIncident = 0;
    this.count = 0;
    this.max = 0;
    this.overlay = null;
    this.cleanups = [];
  }

  on(event, fn) {
    (this.listeners[event] ||= new Set()).add(fn);
    return () => this.listeners[event].delete(fn);
  }

  emit(event, payload) {
    (this.listeners[event] || []).forEach((fn) => { try { fn(payload); } catch (e) { console.error(e); } });
  }

  setCounts(count, max) {
    this.count = count;
    if (max) this.max = max;
  }

  grace(ms = 1500) {
    this.graceUntil = Math.max(this.graceUntil, Date.now() + ms);
  }

  async start() {
    this.stopped = false;
    if (!fullscreenSupported() || isFullscreen()) { this.engage(); return; }
    this.showOverlay({ title: 'Enter fullscreen to continue', message: 'The exam runs in fullscreen. The timer is already running on the server.', button: 'Enter fullscreen and continue', gate: true });
  }

  engage() {
    if (this.engaged || this.stopped) return;
    this.engaged = true;
    const on = (target, type, fn, opts) => { target.addEventListener(type, fn, opts); this.cleanups.push(() => target.removeEventListener(type, fn, opts)); };
    const stop = (e) => e.preventDefault();

    on(document, 'fullscreenchange', () => { if (!isFullscreen()) this.trigger('fullscreen_exit'); });
    on(document, 'webkitfullscreenchange', () => { if (!isFullscreen()) this.trigger('fullscreen_exit'); });
    on(document, 'visibilitychange', () => { if (document.hidden) this.trigger('tab_hidden'); });
    on(window, 'blur', () => setTimeout(() => { if (!document.hidden && !document.hasFocus()) this.trigger('window_blur'); }, 150));
    on(window, 'resize', () => { if (fullscreenSupported() && !isFullscreen()) this.trigger('fullscreen_exit', 'resize'); });
    on(document, 'copy', (e) => { stop(e); this.trigger('copy_paste', 'copy'); }, true);
    on(document, 'cut', (e) => { stop(e); this.trigger('copy_paste', 'cut'); }, true);
    on(document, 'paste', (e) => { stop(e); this.trigger('copy_paste', 'paste'); }, true);
    on(document, 'contextmenu', (e) => { stop(e); this.trigger('context_menu'); }, true);
    on(document, 'selectstart', (e) => { if (!e.target.closest || !e.target.closest('input,textarea')) stop(e); }, true);
    on(document, 'dragstart', stop, true);
    on(window, 'beforeprint', () => this.trigger('devtools_key', 'print'));
    on(window, 'beforeunload', (e) => { e.preventDefault(); e.returnValue = ''; });
    on(document, 'keydown', (e) => this.onKey(e), true);
    on(document, 'keyup', (e) => { if (e.code === 'PrintScreen') this.trigger('devtools_key', 'PrintScreen'); }, true);

    if (navigator.keyboard && navigator.keyboard.lock && isFullscreen()) {
      try { navigator.keyboard.lock(['Escape']).catch(() => {}); } catch { /* unsupported */ }
    }
    this.emit('engaged');
  }

  onKey(e) {
    const mod = e.ctrlKey || e.metaKey;
    if (e.key === 'Escape') { e.preventDefault(); return; }
    if (e.key === 'F5' || (mod && e.code === 'KeyR')) { e.preventDefault(); this.trigger('reload_attempt', e.key); return; }
    const devtoolsCombo = (mod && e.shiftKey && DEVTOOLS_LETTERS.has(e.code)) || (e.metaKey && e.altKey && DEVTOOLS_LETTERS.has(e.code));
    const blockedCombo = mod && !e.shiftKey && !e.altKey && BLOCKED_LETTERS.has(e.code);
    if (e.key === 'F12' || e.key === 'F11' || e.key === 'PrintScreen' || devtoolsCombo || blockedCombo) {
      e.preventDefault();
      this.trigger('devtools_key', `${mod ? 'Ctrl/Cmd+' : ''}${e.shiftKey ? 'Shift+' : ''}${e.key}`);
    }
  }

  trigger(kind, detail = '') {
    if (!this.engaged || this.stopped || this.blocked) return;
    const now = Date.now();
    if (now < this.graceUntil || now - this.lastIncident < this.gapMs) return;
    this.lastIncident = now;
    this.blocked = true;
    this.showOverlay({ title: 'Exam paused: return to fullscreen', message: REASONS[kind] || 'A restricted action was detected.', button: 'Return to fullscreen and continue', kind });
    this.emit('blocked', { kind });
    this.sendReport(kind, detail);
  }

  async sendReport(kind, detail) {
    for (let attempt = 0; !this.stopped; attempt += 1) {
      try {
        const res = await this.report(kind, detail);
        if (this.stopped) return;
        this.setCounts(res.count, res.max);
        this.updateCounter();
        this.emit('violation', { kind, detail, count: res.count, max: res.max, autoSubmitted: !!res.auto_submitted });
        return;
      } catch (error) {
        if (error && error.status && error.status < 500 && error.status !== 0) return;
        await new Promise((r) => setTimeout(r, Math.min(1000 * 2 ** attempt, 8000)));
      }
    }
  }

  counterText(pending) {
    if (pending) return 'Recording violation…';
    return this.max ? `Violation ${this.count} of ${this.max}. Reaching ${this.max} submits your exam automatically.` : '';
  }

  updateCounter() {
    if (this.overlay && this.overlay.counter) this.overlay.counter.textContent = this.counterText(false);
  }

  showOverlay({ title, message, button, kind, gate = false }) {
    this.removeOverlay();
    const counter = h('p', { class: 'lock-counter', role: 'status' }, gate ? '' : this.counterText(true));
    const status = h('p', { class: 'lock-status', role: 'alert' });
    const btn = h('button', { type: 'button', class: 'btn btn-primary btn-lg', onClick: () => this.resume(btn, status, gate) }, button);
    const box = h('div', { class: 'lock-overlay', role: 'alertdialog', 'aria-modal': 'true', 'aria-labelledby': 'lock-title' },
      h('div', { class: `lock-box${gate ? '' : ' lock-box-warn'}` },
        h('h2', { id: 'lock-title' }, title),
        h('p', { class: 'lock-msg' }, message),
        counter, status, btn));
    box.addEventListener('keydown', (e) => { if (e.key === 'Tab') { e.preventDefault(); btn.focus(); } });
    document.body.append(box);
    this.overlay = { el: box, counter, kind };
    btn.focus();
  }

  async resume(btn, status, gate) {
    this.grace(2500);
    if (fullscreenSupported() && !isFullscreen()) {
      btn.disabled = true;
      const ok = await enterFullscreen();
      btn.disabled = false;
      if (!ok) { status.textContent = 'The browser refused fullscreen. Click the button again.'; btn.focus(); return; }
    }
    if (navigator.keyboard && navigator.keyboard.lock) { try { navigator.keyboard.lock(['Escape']).catch(() => {}); } catch { /* unsupported */ } }
    this.removeOverlay();
    this.blocked = false;
    this.lastIncident = Date.now();
    if (gate) this.engage();
    this.emit('resumed');
  }

  removeOverlay() {
    if (this.overlay) this.overlay.el.remove();
    this.overlay = null;
  }

  async stop({ keepFullscreen = false } = {}) {
    if (this.stopped) return;
    this.stopped = true;
    this.engaged = false;
    this.blocked = false;
    this.cleanups.splice(0).forEach((fn) => fn());
    this.removeOverlay();
    if (navigator.keyboard && navigator.keyboard.unlock) { try { navigator.keyboard.unlock(); } catch { /* unsupported */ } }
    this.grace(2000);
    if (!keepFullscreen) await leaveFullscreen();
    this.emit('stopped');
  }
}
