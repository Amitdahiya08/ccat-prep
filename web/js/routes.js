// Route table. page = module in js/pages/<page>.js; css = optional stylesheet in css/ loaded after the page module loads.
// nav: group + label + icon for the sidebar; hidden routes (nav:false) still resolve. bottom:true shows in the mobile bottom bar.
import { ICONS } from './ui.js';

export const ROUTES = [
  { path: '/', page: 'dashboard', title: 'Dashboard', css: 'study', nav: { group: 'Learn', label: 'Dashboard', icon: ICONS.dashboard }, bottom: true },
  { path: '/syllabus', page: 'syllabus', title: 'Syllabus', css: 'study', nav: { group: 'Learn', label: 'Syllabus', icon: ICONS.syllabus }, bottom: true },
  { path: '/topic/:id', page: 'topic', title: 'Topic', css: 'study', activePath: '/syllabus', nav: false },
  { path: '/research', page: 'research', title: 'Research', css: 'study', nav: { group: 'Learn', label: 'Exam research', icon: ICONS.research } },
  { path: '/plan', page: 'plan', title: 'Study plan', css: 'plan', nav: { group: 'Learn', label: '20-day plan', icon: ICONS.plan } },
  { path: '/mocks', page: 'mocks', title: 'Mock tests', css: 'exam', nav: { group: 'Practice', label: 'Mock tests', icon: ICONS.mocks }, bottom: true },
  { path: '/mock/:id', page: 'instructions', title: 'Instructions', css: 'exam', activePath: '/mocks', nav: false },
  { path: '/exam/:attemptId', page: 'exam', title: 'Exam', css: 'exam', activePath: '/mocks', nav: false, examMode: true },
  { path: '/result/:attemptId', page: 'result', title: 'Result', css: 'results', activePath: '/attempts', nav: false },
  { path: '/review/:attemptId', page: 'review', title: 'Review', css: 'results', activePath: '/attempts', nav: false },
  { path: '/analytics', page: 'analytics', title: 'Analytics', css: 'results', nav: { group: 'Insights', label: 'Analytics', icon: ICONS.analytics }, bottom: true },
  { path: '/attempts', page: 'attempts', title: 'Attempt history', css: 'results', nav: { group: 'Insights', label: 'Attempts', icon: ICONS.attempts } },
  { path: '/profile', page: 'profile', title: 'Profile', css: 'plan', nav: { group: 'Account', label: 'Profile', icon: ICONS.profile } },
  { path: '/settings', page: 'settings', title: 'Settings', css: 'plan', nav: { group: 'Account', label: 'Settings', icon: ICONS.settings } },
];

export function matchRoute(path) {
  const segments = path.split('/').filter(Boolean);
  for (const route of ROUTES) {
    const parts = route.path.split('/').filter(Boolean);
    if (parts.length !== segments.length) continue;
    const params = {};
    const ok = parts.every((part, i) => {
      if (part.startsWith(':')) { params[part.slice(1)] = decodeURIComponent(segments[i]); return true; }
      return part === segments[i];
    });
    if (ok) return { route, params };
  }
  return null;
}
