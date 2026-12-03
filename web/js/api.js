// API client: persona headers, optional bearer tokens, friendly errors.
import { toast } from './ui.js';

const KEY = 'ayur.persona';
export const session = { role: 'patient', user: 'Asha', meta: null, tokens: {} };
try {
  const saved = JSON.parse(localStorage.getItem(KEY) || 'null');
  if (saved && saved.role) { session.role = saved.role; session.user = saved.user || 'Asha'; }
} catch { /* storage unavailable */ }

export function setPersona(role, user) {
  session.role = role; session.user = (user || '').trim() || 'Asha';
  try { localStorage.setItem(KEY, JSON.stringify({ role: session.role, user: session.user })); } catch { /* ignore */ }
}
export const isClinician = () => session.role === 'clinician' || session.role === 'admin';

async function bearer(force = false) {
  const k = `${session.role}|${session.user}`;
  if (!force && session.tokens[k]) return session.tokens[k];
  const q = new URLSearchParams({ role: session.role, user: session.user });
  const r = await fetch(`/api/v1/auth/demo-token?${q}`, { method: 'POST' });
  if (!r.ok) throw new Error('Could not obtain a demo token.');
  const j = await r.json();
  session.tokens[k] = j.token;
  return j.token;
}
async function headers(extra = {}, force = false) {
  const hd = { 'X-Demo-Role': session.role, 'X-Demo-User': session.user, ...extra };
  if (session.meta && session.meta.auth_enabled) hd.Authorization = `Bearer ${await bearer(force)}`;
  return hd;
}
function detailText(d) {
  if (!d) return '';
  if (typeof d === 'string') return d;
  if (Array.isArray(d)) return d.map((x) => (x.loc ? `${x.loc.slice(1).join('.')}: ` : '') + (x.msg || JSON.stringify(x))).join('; ');
  return d.message || JSON.stringify(d);
}

export async function api(path, { method = 'GET', body, query, silent = false, blob = false } = {}) {
  let url = `/api/v1${path}`;
  if (query) {
    const q = new URLSearchParams(Object.entries(query).filter(([, v]) => v !== undefined && v !== null && v !== ''));
    if ([...q].length) url += `?${q}`;
  }
  const go = async (force) => fetch(url, {
    method,
    headers: await headers(body !== undefined ? { 'Content-Type': 'application/json' } : {}, force),
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  let res;
  try {
    res = await go(false);
    if (res.status === 401 && session.meta && session.meta.auth_enabled) res = await go(true);
  } catch (e) {
    const err = new Error('Cannot reach the AyurVaidya server. Is it running?');
    err.network = true;
    if (!silent) toast(err.message, 'error');
    throw err;
  }
  if (!res.ok) {
    let msg = '';
    try { msg = detailText((await res.json()).detail); } catch { /* not json */ }
    const friendly = res.status === 403 ? 'Your current role is not permitted to do that.'
      : res.status === 404 ? 'Not found.' : msg || `Request failed (${res.status}).`;
    const err = new Error(res.status === 403 && msg ? msg : friendly);
    err.status = res.status;
    if (!silent) toast(err.message, 'error');
    throw err;
  }
  if (blob) return res.blob();
  if (res.status === 204) return null;
  return res.json();
}

export async function download(id, ext) {
  const name = `ayurvaidya-dossier-${String(id).slice(0, 8)}.${ext}`;
  try {
    const b = await api(`/consultations/${id}/dossier.${ext}`, { blob: true });
    const u = URL.createObjectURL(b);
    const a = Object.assign(document.createElement('a'), { href: u, download: name });
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(u), 4000);
  } catch { /* toast already shown */ }
}

export async function loadMeta() {
  try {
    session.meta = await api('/meta', { silent: true });
  } catch {
    session.meta = null;
  }
  return session.meta;
}
export const FALLBACK_META = {
  product: 'AyurVaidya', provider: 'unknown', model: 'offline', auth_enabled: false, agno_features: [], collections: [],
  emergency_checklist: ['Chest pain or pressure', 'Difficulty breathing', 'Sudden weakness, facial droop or slurred speech', 'Severe bleeding', 'Loss of consciousness', 'Thoughts of self-harm'],
  critical_fields: {}, pregnancy_options: ['Not pregnant', 'Pregnant', 'Breastfeeding', 'Trying to conceive', 'Not applicable'],
};
