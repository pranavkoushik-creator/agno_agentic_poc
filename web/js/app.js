// Shell: header, persona switcher, router, footer.
import { h, clear, brandMark, chip, toast, announce, skeleton } from './ui.js';
import { api, session, setPersona, loadMeta, FALLBACK_META } from './api.js';

const ROUTES = {
  consult: { label: 'Consult', roles: ['patient', 'clinician', 'admin'], load: () => import('./views/consult.js') },
  clinician: { label: 'Clinician Console', roles: ['clinician', 'admin'], load: () => import('./views/clinician.js') },
  safety: { label: 'Safety Lab', roles: ['patient', 'clinician', 'admin'], load: () => import('./views/safety.js') },
  knowledge: { label: 'Knowledge', roles: ['patient', 'clinician', 'admin'], load: () => import('./views/knowledge.js') },
  governance: { label: 'Governance', roles: ['clinician', 'admin'], load: () => import('./views/governance.js') },
  architecture: { label: 'Architecture', roles: ['patient', 'clinician', 'admin'], load: () => import('./views/architecture.js') },
};
const VERSION = 'v0.1 demo';
let cleanup = null; let token = 0;
const els = {};

function parseHash() {
  const raw = location.hash.replace(/^#\/?/, ''); const [path, qs] = raw.split('?');
  const [name, ...args] = path.split('/').filter(Boolean);
  return { name: name || 'consult', args, query: new URLSearchParams(qs || '') };
}

function buildShell() {
  const root = document.getElementById('app');
  els.nav = h('nav', { class: 'nav', 'aria-label': 'Main' });
  els.chip = h('span', { class: 'model-chip', title: 'LLM provider' }, '…');
  els.role = h('select', { id: 'persona-role', 'aria-label': 'Role' }, ['patient', 'clinician', 'admin'].map((r) => h('option', { value: r }, r[0].toUpperCase() + r.slice(1))));
  els.user = h('input', { id: 'persona-user', type: 'text', 'aria-label': 'User name', maxlength: 40 });
  els.role.value = session.role; els.user.value = session.user;
  const apply = () => { setPersona(els.role.value, els.user.value); els.user.value = session.user; renderNav(); announce(`Now acting as ${session.role} ${session.user}`); route(); };
  els.role.addEventListener('change', apply); els.user.addEventListener('change', apply);
  els.main = h('main', { id: 'main', tabindex: '-1' });
  root.append(
    h('a', { class: 'skip', href: '#main', onClick: (e) => { e.preventDefault(); els.main.focus(); } }, 'Skip to content'),
    h('div', { class: 'banner', role: 'note' }, 'Wellness education & clinician-supervised decision support — not a diagnosis. ', h('strong', {}, 'Emergency? Call 112 / 108.')),
    h('header', { class: 'topbar' }, h('a', { class: 'brand', href: '#/consult', 'aria-label': 'AyurVaidya home' }, brandMark(38), h('span', {}, h('span', { class: 'wordmark' }, 'Ayur', h('b', {}, 'Vaidya')), h('span', { class: 'tagline' }, 'Heal · Balance · Thrive'))),
      els.nav, h('div', { class: 'persona' }, els.chip, h('label', { class: 'sr-only', for: 'persona-role' }, 'Role'), els.role, h('label', { class: 'sr-only', for: 'persona-user' }, 'Name'), els.user)),
    els.main,
    h('footer', { class: 'footer' }, h('span', {}, `AyurVaidya ${VERSION}`), h('span', {}, 'Built on Agno v3 · AgentOS'), h('span', { class: 'muted' }, 'Not medical advice. Emergency: 112 / 108 · Tele-MANAS 14416')));
}
function renderNav() {
  clear(els.nav);
  const cur = parseHash().name;
  Object.entries(ROUTES).filter(([, r]) => r.roles.includes(session.role)).forEach(([k, r]) => els.nav.append(h('a', { href: `#/${k}`, class: k === cur ? 'is-active' : '', 'aria-current': k === cur ? 'page' : null }, r.label)));
}
function renderChip() {
  const m = session.meta || {}; const off = !m.model || m.model === 'offline';
  els.chip.textContent = off ? 'backend offline' : `${m.model} · ${m.provider}`;
  els.chip.classList.toggle('is-off', off);
}

async function route() {
  const { name, args, query } = parseHash();
  const def = ROUTES[name];
  if (!def) { location.hash = '#/consult'; return; }
  if (!def.roles.includes(session.role)) { location.hash = '#/consult'; toast(`${def.label} is available to clinicians and admins.`, 'info'); return; }
  renderNav();
  const my = ++token;
  if (cleanup) { try { cleanup(); } catch { /* ignore */ } cleanup = null; }
  clear(els.main); els.main.append(h('div', { class: 'container' }, skeleton(4, true)));
  try {
    const mod = await def.load(); if (my !== token) return;
    clear(els.main); els.main.classList.remove('fade'); void els.main.offsetWidth; els.main.classList.add('fade');
    cleanup = (await mod.default(els.main, { args, query, meta: session.meta })) || null;
    if (my !== token && cleanup) { cleanup(); cleanup = null; }
    document.title = `${def.label} · AyurVaidya`;
    window.scrollTo({ top: 0 });
  } catch (e) {
    console.error(e); clear(els.main); els.main.append(h('div', { class: 'container narrow' }, h('div', { class: 'empty empty-error', role: 'alert' }, h('h4', {}, 'This page failed to load'), h('p', { class: 'muted' }, String(e.message || e)))));
  }
}

async function boot() {
  buildShell();
  const meta = await loadMeta();
  if (!meta) { session.meta = FALLBACK_META; toast('Could not reach the backend — showing offline defaults.', 'error', 7000); }
  renderChip();
  window.addEventListener('hashchange', route);
  route();
}
boot();
