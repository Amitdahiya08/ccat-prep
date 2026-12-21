// API client. Errors throw ApiError(status, detail); pages catch and show ui.errorCard / toast.
// api.get/post/put/del(path, body) are generic; every contract endpoint has a named function below.
import { toast } from './ui.js';

export class ApiError extends Error {
  constructor(status, detail) {
    super(detail || `Request failed (${status})`);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail || this.message;
  }
}

async function request(method, path, body) {
  const opts = { method, headers: { Accept: 'application/json' } };
  if (body !== undefined) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(`/api${path}`, opts);
  } catch {
    throw new ApiError(0, 'Cannot reach the local server. Is CCAT Prep still running?');
  }
  let data = null;
  const text = await res.text();
  if (text) {
    try { data = JSON.parse(text); } catch { data = null; }
  }
  if (!res.ok) {
    const detail = data && data.detail;
    throw new ApiError(res.status, typeof detail === 'string' ? detail : (detail ? JSON.stringify(detail) : `Request failed (${res.status})`));
  }
  return data;
}

const qs = (params = {}) => {
  const p = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') p.set(k, v); });
  const s = p.toString();
  return s ? `?${s}` : '';
};
const enc = encodeURIComponent;

export const api = {
  get: (path) => request('GET', path),
  post: (path, body = {}) => request('POST', path, body),
  put: (path, body = {}) => request('PUT', path, body),
  del: (path, body) => request('DELETE', path, body),
  // shows an error toast and returns undefined; use for fire-and-forget actions
  async safe(promise) {
    try { return await promise; } catch (e) { toast(e.detail || e.message, 'error'); return undefined; }
  },

  health: () => request('GET', '/health'),
  getProfile: () => request('GET', '/profile'),
  saveProfile: (profile) => request('PUT', '/profile', profile),
  syllabus: () => request('GET', '/syllabus'),
  topic: (id) => request('GET', `/topics/${enc(id)}`),
  setTopicProgress: (id, status) => request('POST', `/topics/${enc(id)}/progress`, { status }),
  saveTopicNotes: (id, text) => request('PUT', `/topics/${enc(id)}/notes`, { text }),
  submitTopicQuiz: (id, answers) => request('POST', `/topics/${enc(id)}/quiz`, { answers }),
  practice: (params) => request('GET', `/practice${qs(params)}`),
  checkPractice: (body) => request('POST', '/practice/check', body),
  bookmarks: () => request('GET', '/bookmarks'),
  addBookmark: (body) => request('POST', '/bookmarks', body),
  removeBookmark: (questionId) => request('DELETE', `/bookmarks/${enc(questionId)}`),
  dashboard: () => request('GET', '/dashboard'),
  plan: () => request('GET', '/plan'),
  setPlanTask: (day, key, done) => request('POST', `/plan/${enc(day)}/tasks/${enc(key)}`, { done }),
  research: () => request('GET', '/research'),
  resetData: () => request('POST', '/data/reset', { confirm: 'RESET' }),
  mocks: () => request('GET', '/mocks'),
  mock: (id) => request('GET', `/mocks/${enc(id)}`),
  startAttempt: (mockId) => request('POST', `/mocks/${enc(mockId)}/attempts`, {}),
  attempts: () => request('GET', '/attempts'),
  attempt: (id) => request('GET', `/attempts/${enc(id)}`),
  saveAnswer: (id, body) => request('PUT', `/attempts/${enc(id)}/answers`, body),
  reportViolation: (id, kind, detail = '') => request('POST', `/attempts/${enc(id)}/violations`, { kind, detail }),
  submitSection: (id, section) => request('POST', `/attempts/${enc(id)}/sections/${enc(section)}/submit`, {}),
  submitAttempt: (id) => request('POST', `/attempts/${enc(id)}/submit`, {}),
  result: (id) => request('GET', `/attempts/${enc(id)}/result`),
  analytics: () => request('GET', '/analytics'),
};
