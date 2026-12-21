// Exam research: sections with sources and source conflicts, plus latest C-DAC notices.
import { h, mount, mdEl, badge, card, emptyState, errorCard, skeleton, disclaimer, fmtDate, plural } from '../ui.js';

const isOfficial = (url) => /^https?:\/\/([\w-]+\.)*cdac\.in(\/|$)/i.test(url || '');
const safeUrl = (url) => (/^https?:\/\//i.test(url || '') ? url : null);

function sourceList(sources) {
  if (!sources || !sources.length) return h('div', { class: 'sources' }, 'No external source: this section is this app\'s own synthesis.');
  return h('div', { class: 'sources' }, h('strong', `Sources (${sources.length})`),
    h('ul', sources.map((s) => h('li',
      safeUrl(s.url) ? h('a', { href: safeUrl(s.url), target: '_blank', rel: 'noopener noreferrer' }, s.title || s.url) : (s.title || 'Source'),
      ' ', isOfficial(s.url) ? badge('Official', 'success') : badge('Third-party, unverified', 'warning'),
      s.retrieved ? ` · retrieved ${fmtDate(s.retrieved)}` : ''))));
}

function conflictBox(conflicts) {
  if (!conflicts || !conflicts.length) return null;
  return h('div', { class: 'conflicts', role: 'note' }, h('h4', `Sources disagree (${conflicts.length})`), h('ul', conflicts.map((c) => h('li', c))));
}

function sectionCard(section) {
  const hasThirdParty = (section.sources || []).some((s) => !isOfficial(s.url));
  return h('section', { class: 'card card-pad research-sec', id: `rs-${section.id}`, 'aria-labelledby': `rs-h-${section.id}`, tabindex: '-1' },
    h('div', { class: 'card-head' }, h('h2', { class: 'card-title', id: `rs-h-${section.id}` }, section.title),
      h('div', { class: 'row' }, section.conflicts && section.conflicts.length ? badge('Conflicting sources', 'warning') : null, hasThirdParty ? badge('Contains third-party data', 'info') : null)),
    mdEl(section.body_md), conflictBox(section.conflicts), sourceList(section.sources));
}

function noticesCard(notices) {
  const items = (notices && (Array.isArray(notices) ? notices : notices.items)) || [];
  const meta = notices && !Array.isArray(notices) ? h('p', { class: 'muted mt-0' }, `Fetched ${fmtDate(notices.fetched_on)} from `, safeUrl(notices.source_url) ? h('a', { href: notices.source_url, target: '_blank', rel: 'noopener noreferrer' }, 'cdac.in') : 'C-DAC') : null;
  return card('Latest notices from C-DAC', h('div', meta, items.length
    ? h('ul', { class: 'list-plain' }, items.map((n) => h('li', { class: 'list-item' },
      safeUrl(n.url) ? h('a', { class: 'link', href: n.url, target: '_blank', rel: 'noopener noreferrer' }, n.title) : n.title,
      n.date ? h('span', { class: 'muted' }, fmtDate(n.date)) : null)))
    : emptyState('No notices captured', 'Check cdac.in directly for the latest notices.')));
}

export async function render(root, ctx) {
  mount(root, h('div', { class: 'page' }, skeleton(4)));
  let data;
  try { data = await ctx.api.research(); } catch (error) {
    mount(root, h('div', { class: 'page' }, errorCard(error, () => render(root, ctx))));
    return;
  }
  const overview = data.overview || {};
  const sections = overview.sections || [];
  const conflictTotal = sections.reduce((n, s) => n + ((s.conflicts || []).length), 0);
  const jump = (id) => { const el = document.getElementById(`rs-${id}`); if (el) { el.scrollIntoView({ block: 'start' }); el.focus({ preventScroll: true }); } };
  mount(root, h('div', { class: 'page stack' },
    h('div', { class: 'page-head' }, h('div', h('h1', 'Exam research'), h('p', `Compiled ${fmtDate(overview.retrieved_on)} · ${plural(sections.length, 'section')} · ${plural(conflictTotal, 'source conflict')} flagged`))),
    h('div', { class: 'callout callout-info', role: 'note' }, h('div', h('strong', 'Read this first. '), overview.disclaimer || 'Third-party data is unverified; confirm everything on cdac.in.')),
    disclaimer(),
    sections.length ? h('nav', { 'aria-label': 'Research sections', class: 'research-nav' }, sections.map((s) => h('button', { type: 'button', class: 'chip chip-btn', onClick: () => jump(s.id) }, s.title))) : null,
    sections.length ? sections.map(sectionCard) : h('div', { class: 'card card-pad' }, emptyState('No research data', 'Research content was not loaded with this build.')),
    noticesCard(data.notices)));
}
