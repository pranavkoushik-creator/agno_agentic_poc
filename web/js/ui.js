// Shared UI helpers: safe DOM builder, toast, dialogs, tag input, charts.
const SVGNS = 'http://www.w3.org/2000/svg';

function appendKids(el, kids) {
  for (const k of kids.flat(Infinity)) {
    if (k === null || k === undefined || k === false || k === true) continue;
    el.append(k instanceof Node ? k : document.createTextNode(String(k)));
  }
}
function isAttrs(a) {
  return a && typeof a === 'object' && !(a instanceof Node) && !Array.isArray(a);
}
export function safeUrl(u) {
  try { const x = new URL(u, location.href); return /^https?:$/.test(x.protocol) ? x.href : null; } catch { return null; }
}

/** h('div', {class:'x', onClick}, 'text', child) — text is always escaped. */
export function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  if (!isAttrs(attrs)) { if (attrs !== undefined && attrs !== null) kids.unshift(attrs); attrs = {}; }
  applyAttrs(el, attrs);
  appendKids(el, kids);
  return el;
}
export function s(tag, attrs, ...kids) {
  const el = document.createElementNS(SVGNS, tag);
  if (!isAttrs(attrs)) { if (attrs !== undefined && attrs !== null) kids.unshift(attrs); attrs = {}; }
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') el.setAttribute('class', v);
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2).toLowerCase(), v);
    else el.setAttribute(k, v === true ? '' : v);
  }
  appendKids(el, kids);
  return el;
}
function applyAttrs(el, attrs) {
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'style' && typeof v === 'object') Object.assign(el.style, v);
    else if (k === 'dataset') Object.assign(el.dataset, v);
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (['value', 'checked', 'disabled', 'selected', 'hidden'].includes(k)) el[k] = v;
    else if (k === 'href') { const u = safeUrl(v) || (String(v).startsWith('#') ? v : null); if (u) el.setAttribute('href', u); }
    else el.setAttribute(k, v === true ? '' : v);
  }
}
export const clear = (el) => { while (el.firstChild) el.removeChild(el.firstChild); return el; };
export const $ = (sel, root = document) => root.querySelector(sel);

let uid = 0;
export const nextId = (p = 'id') => `${p}-${++uid}`;

// ---------- formatting ----------
export function fmtTime(v) {
  if (!v) return '—';
  const d = typeof v === 'number' ? new Date(v < 1e11 ? v * 1000 : v) : new Date(v);
  if (isNaN(d)) return String(v);
  return d.toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
}
export function toMs(v) {
  if (v === null || v === undefined) return null;
  if (typeof v === 'number') return v < 1e11 ? v * 1000 : v;
  const d = Date.parse(v); return isNaN(d) ? null : d;
}
export const shortId = (id) => (id ? String(id).slice(0, 8) : '—');
export const arr = (x) => (Array.isArray(x) ? x : x === null || x === undefined || x === '' ? [] : [x]);
export const titleCase = (k) => String(k).replace(/[_-]+/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
export function fmtDur(ms) {
  const t = Math.max(0, Math.floor(ms / 1000)); const m = Math.floor(t / 60);
  return `${m}:${String(t % 60).padStart(2, '0')}`;
}

// ---------- icons / brand ----------
export function leaf(size = 18, color = 'currentColor') {
  return s('svg', { viewBox: '0 0 24 24', width: size, height: size, 'aria-hidden': 'true', fill: 'none' },
    s('path', { d: 'M5 19C5 10 10 4 20 4c0 10-5 15-13 15', fill: color, opacity: '.9' }),
    s('path', { d: 'M5 19c3-5 6-8 10-10', stroke: 'var(--card)', 'stroke-width': '1.4', 'stroke-linecap': 'round' }));
}
export function brandMark(size = 40) {
  return s('svg', { viewBox: '0 0 48 48', width: size, height: size, 'aria-hidden': 'true' },
    s('path', { d: 'M8 24h32c0 9-6.5 15-16 15S8 33 8 24z', fill: 'var(--green)' }),
    s('rect', { x: '6', y: '22', width: '36', height: '4', rx: '2', fill: 'var(--ochre)' }),
    s('path', { d: 'M30 6l5 3-10 17-5-3z', fill: 'var(--saffron)' }),
    s('path', { d: 'M14 20C14 11 19 7 26 7c0 8-4 12-12 13z', fill: 'var(--green2, #3f7a4d)' }),
    s('path', { d: 'M15 19c3-4 6-7 9-9', stroke: 'var(--card)', 'stroke-width': '1.2', 'stroke-linecap': 'round', fill: 'none' }));
}
const ICONS = {
  check: 'M5 12.5l4.5 4.5L19 7.5', x: 'M6 6l12 12M18 6L6 18', alert: 'M12 4l9 16H3zM12 10v4M12 17v.5',
  chevron: 'M9 6l6 6-6 6', download: 'M12 4v11m-5-4l5 5 5-5M5 20h14', print: 'M7 9V4h10v5M7 17H5v-6h14v6h-2M8 14h8v6H8z',
  search: 'M11 4a7 7 0 100 14 7 7 0 000-14zM20 20l-4-4', lock: 'M7 11V8a5 5 0 0110 0v3M5 11h14v9H5z', info: 'M12 8v.5M12 11v6M12 3a9 9 0 100 18 9 9 0 000-18z',
};
export function icon(name, size = 16) {
  return s('svg', { viewBox: '0 0 24 24', width: size, height: size, fill: 'none', stroke: 'currentColor', 'stroke-width': '2', 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true', class: 'ico' },
    s('path', { d: ICONS[name] || ICONS.info }));
}

// ---------- feedback ----------
let toastHost, liveHost;
function ensureHosts() {
  if (!toastHost) {
    toastHost = h('div', { class: 'toasts', role: 'region', 'aria-label': 'Notifications' });
    liveHost = h('div', { class: 'sr-only', 'aria-live': 'polite', 'aria-atomic': 'true', id: 'live-status' });
    document.body.append(toastHost, liveHost);
  }
}
export function announce(msg) { ensureHosts(); liveHost.textContent = ''; setTimeout(() => (liveHost.textContent = msg), 30); }
export function toast(msg, kind = 'info', ms = 5200) {
  ensureHosts();
  const t = h('div', { class: `toast toast-${kind}`, role: kind === 'error' ? 'alert' : 'status' },
    h('span', {}, msg), h('button', { class: 'toast-x', 'aria-label': 'Dismiss', onClick: () => t.remove() }, '×'));
  toastHost.append(t);
  setTimeout(() => t.remove(), ms);
}
export function confirmDialog({ title, body, confirmText = 'Confirm', danger = false, cancelText = 'Cancel' }) {
  return new Promise((resolve) => {
    const dlg = h('dialog', { class: 'dialog', 'aria-labelledby': 'dlg-t' },
      h('h3', { id: 'dlg-t' }, title), h('div', { class: 'dialog-body' }, body),
      h('div', { class: 'dialog-actions' },
        h('button', { class: 'btn btn-ghost', onClick: () => dlg.close('no') }, cancelText),
        h('button', { class: `btn ${danger ? 'btn-danger' : 'btn-primary'}`, onClick: () => dlg.close('yes') }, confirmText)));
    dlg.addEventListener('close', () => { resolve(dlg.returnValue === 'yes'); dlg.remove(); });
    document.body.append(dlg);
    if (dlg.showModal) dlg.showModal(); else dlg.setAttribute('open', '');
  });
}

// ---------- small components ----------
export const pill = (text, kind = 'neutral', title) => h('span', { class: `pill pill-${kind}`, title }, text);
export const chip = (text, kind = '') => h('span', { class: `chip ${kind}` }, text);
export function skeleton(lines = 3, tall = false) {
  return h('div', { class: 'skel-wrap', 'aria-busy': 'true', 'aria-label': 'Loading' },
    Array.from({ length: lines }, (_, i) => h('div', { class: `skel ${tall && i === 0 ? 'skel-tall' : ''}`, style: { width: `${100 - (i * 13) % 40}%` } })));
}
export const emptyState = (title, body, extra) => h('div', { class: 'empty' }, h('div', { class: 'empty-leaf' }, leaf(30, 'var(--saffron)')), h('h4', {}, title), body && h('p', { class: 'muted' }, body), extra);
export const errorState = (msg, retry) => h('div', { class: 'empty empty-error', role: 'alert' }, h('h4', {}, 'Something went wrong'), h('p', { class: 'muted' }, msg), retry && h('button', { class: 'btn btn-ghost', onClick: retry }, 'Try again'));
export const card = (title, kids, cls = '', sub) => h('section', { class: `card ${cls}` }, title && h('header', { class: 'card-h' }, h('h3', {}, title), sub && h('p', { class: 'muted small' }, sub)), kids);
export function spinner() { return h('span', { class: 'spinner', 'aria-hidden': 'true' }); }
export function field(label, control, hint, id) {
  return h('div', { class: 'field' }, h('label', { for: id }, label), control, hint && h('div', { class: 'hint', id: id ? `${id}-hint` : null }, hint));
}
export function kvTable(obj) {
  const rows = Object.entries(obj || {}).map(([k, v]) => h('tr', {}, h('th', {}, titleCase(k)),
    h('td', {}, v !== null && typeof v === 'object' ? h('code', {}, JSON.stringify(v)) : String(v))));
  return h('table', { class: 'kv' }, h('tbody', {}, rows));
}
export function setBusy(btn, busy, label) {
  btn.disabled = busy; btn.classList.toggle('is-busy', busy);
  if (label !== undefined) btn.dataset.label = btn.dataset.label || btn.textContent;
  if (label !== undefined) btn.textContent = busy ? label : btn.dataset.label;
}

// ---------- tag input ----------
export function tagInput({ id = nextId('tags'), label, hint, placeholder = 'Type and press Enter', suggestions = [], value = [], onChange }) {
  let tags = [...value];
  let disabled = false;
  const input = h('input', { id, type: 'text', placeholder, autocomplete: 'off', 'aria-describedby': hint ? `${id}-hint` : null });
  const wrap = h('div', { class: 'tags' });
  const dl = suggestions.length ? h('datalist', { id: `${id}-dl` }, suggestions.map((x) => h('option', { value: x }))) : null;
  if (dl) input.setAttribute('list', `${id}-dl`);
  function paint() {
    clear(wrap);
    tags.forEach((t, i) => wrap.append(h('span', { class: 'tag' }, t,
      h('button', { type: 'button', 'aria-label': `Remove ${t}`, disabled, onClick: () => { tags.splice(i, 1); paint(); onChange && onChange(tags); } }, '×'))));
    wrap.append(input);
  }
  function commit() {
    const parts = input.value.split(',').map((x) => x.trim()).filter(Boolean);
    if (!parts.length) return;
    for (const p of parts) if (!tags.some((t) => t.toLowerCase() === p.toLowerCase())) tags.push(p);
    input.value = ''; paint(); onChange && onChange(tags);
  }
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); commit(); input.focus(); }
    else if (e.key === 'Backspace' && !input.value && tags.length) { tags.pop(); paint(); onChange && onChange(tags); input.focus(); }
  });
  input.addEventListener('change', commit);
  input.addEventListener('blur', commit);
  wrap.addEventListener('click', () => input.focus());
  paint();
  const el = h('div', { class: 'field' }, label && h('label', { for: id }, label), wrap, dl, hint && h('div', { class: 'hint', id: `${id}-hint` }, hint));
  return {
    el, input,
    get: () => { commit(); return [...tags]; },
    set: (a) => { tags = [...a]; paint(); onChange && onChange(tags); },
    setDisabled: (d) => { disabled = d; input.disabled = d; wrap.classList.toggle('is-disabled', d); paint(); },
  };
}

// ---------- charts (inline SVG) ----------
export function hbars(data, { color = 'var(--green)', labelW = 210, w = 620, barH = 18, gap = 9 } = {}) {
  const rows = data.filter((d) => d[1] !== undefined);
  const max = Math.max(1, ...rows.map((d) => d[1]));
  const H = rows.length * (barH + gap) + 4;
  const svg = s('svg', { viewBox: `0 0 ${w} ${H}`, class: 'chart', role: 'img', 'aria-label': 'Bar chart' });
  rows.forEach(([label, val, c], i) => {
    const y = i * (barH + gap) + 2; const bw = Math.max(2, ((w - labelW - 50) * val) / max);
    const l = String(label); const lab = l.length > 30 ? l.slice(0, 29) + '…' : l;
    svg.append(s('text', { x: labelW - 8, y: y + barH * 0.72, 'text-anchor': 'end', class: 'chart-t' }, s('title', {}, l), lab),
      s('rect', { x: labelW, y, width: bw, height: barH, rx: 5, fill: c || color, class: 'bar' }),
      s('text', { x: labelW + bw + 7, y: y + barH * 0.72, class: 'chart-v' }, String(val)));
  });
  return svg;
}
export function ring(pct, { size = 84, label = '', color } = {}) {
  const r = size / 2 - 8; const c = 2 * Math.PI * r; const p = Math.max(0, Math.min(1, pct || 0));
  const col = color || (p >= 0.9 ? 'var(--ok)' : p >= 0.6 ? 'var(--saffron)' : 'var(--danger)');
  return s('svg', { viewBox: `0 0 ${size} ${size}`, width: size, height: size, role: 'img', 'aria-label': `${Math.round(p * 100)} percent ${label}`, class: 'ring' },
    s('circle', { cx: size / 2, cy: size / 2, r, fill: 'none', stroke: 'var(--line)', 'stroke-width': 8 }),
    s('circle', { cx: size / 2, cy: size / 2, r, fill: 'none', stroke: col, 'stroke-width': 8, 'stroke-linecap': 'round', 'stroke-dasharray': `${c * p} ${c}`, transform: `rotate(-90 ${size / 2} ${size / 2})` }),
    s('text', { x: '50%', y: '54%', 'text-anchor': 'middle', 'dominant-baseline': 'middle', class: 'ring-t' }, `${Math.round(p * 100)}%`));
}

// ---------- inline citation chips ----------
export function citeText(text, className) {
  const out = h('span', { class: className || '' });
  const str = String(text ?? '');
  const re = /\[([A-Za-z]{1,3}\d{1,3})\]/g; let last = 0; let m;
  while ((m = re.exec(str))) {
    if (m.index > last) out.append(str.slice(last, m.index));
    const ref = m[1];
    out.append(h('sup', {}, h('button', { type: 'button', class: 'cite', title: `Jump to citation ${ref}`, onClick: () => jumpCite(ref) }, ref)));
    last = re.lastIndex;
  }
  if (last < str.length) out.append(str.slice(last));
  return out;
}
export function jumpCite(ref) {
  const el = document.getElementById(`cite-${ref}`);
  if (!el) { toast(`Citation ${ref} is not listed in this dossier.`, 'info', 2500); return; }
  el.scrollIntoView({ behavior: 'smooth', block: 'center' });
  el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash');
}
