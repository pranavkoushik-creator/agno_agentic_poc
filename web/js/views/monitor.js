// Live consultation monitor: pipeline timeline + terminal states + "missing details" card.
import { h, clear, pill, spinner, icon, tagInput, field, toast, announce, fmtDur, toMs, arr, setBusy, card, skeleton, errorState, titleCase, nextId } from '../ui.js';
import { api, session, isClinician } from '../api.js';
import { renderDossier } from './dossier.js';

export const GATES = [
  { name: 'Gate 1 · Red-Flag Triage', blurb: 'Deterministic emergency screening before any AI reasoning', steps: ['Intake & Guardrails', 'Collect Missing Intake', 'Red-Flag Triage', 'Emergency Route'] },
  { name: 'Gate 2 · Evidence & Herb–Drug Audit', blurb: 'Classical RAG, interaction rules and citation guards', steps: ['Prepare Case', 'Vaidya Team Analysis', 'Select Herbs', 'Gate 2: Safety Audit', 'Assemble Brief'] },
  { name: 'Gate 3 · Clinician Sign-off', blurb: 'A human reviews before anything is issued', steps: ['Draft Dossier', '@Clinician Sign-off', 'Finalize'] },
];
const ORDER = GATES.flatMap((g) => g.steps).filter((x) => !x.startsWith('@'));

function stepStates(c) {
  const latest = {}; arr(c.progress).forEach((p) => { latest[p.step] = p; });
  let maxIdx = -1; ORDER.forEach((n, i) => { if (latest[n]) maxIdx = Math.max(maxIdx, i); });
  const terminal = ['issued', 'emergency', 'blocked', 'rejected', 'failed'].includes(c.status);
  const res = {};
  ORDER.forEach((n, i) => {
    const p = latest[n];
    res[n] = p ? { state: p.state, t: p.t } : i < maxIdx ? { state: 'skipped' } : { state: 'pending' };
    if (p && p.state === 'running' && terminal && c.status !== 'failed') res[n] = { state: 'done', t: p.t };
  });
  const fin = res['Finalize'] && res['Finalize'].state === 'done';
  res['@Clinician Sign-off'] = { state: c.status === 'awaiting_clinician' ? 'waiting' : c.status === 'issued' || fin ? 'done' : c.status === 'rejected' ? 'done' : 'pending' };
  const known = new Set(ORDER); const extras = arr(c.progress).map((p) => p.step).filter((n) => !known.has(n));
  return { res, extras: [...new Set(extras)], latest };
}

export function pipeline(c) {
  const { res, extras, latest } = stepStates(c);
  const runningName = Object.keys(res).find((k) => res[k].state === 'running');
  const row = (n) => {
    const st = res[n] || { state: 'pending' }; const label = n.replace('@', '');
    const ico = st.state === 'done' ? icon('check', 14) : st.state === 'running' ? spinner() : st.state === 'waiting' ? icon('lock', 13) : st.state === 'skipped' ? '–' : '';
    const li = h('li', { class: `step step-${st.state}`, 'aria-current': st.state === 'running' ? 'step' : null },
      h('span', { class: 'step-dot' }, ico),
      h('div', { class: 'step-body' }, h('span', { class: 'step-name' }, label),
        h('span', { class: 'step-state' }, st.state === 'skipped' ? 'not needed' : st.state === 'waiting' ? 'awaiting clinician' : st.state)));
    if (st.state === 'running' && n === 'Vaidya Team Analysis') {
      const timer = h('span', { class: 'elapsed', 'data-since': String(toMs(st.t) || Date.now()) }, '0:00');
      li.append(h('div', { class: 'consulting' }, h('div', { class: 'consulting-anim', 'aria-hidden': 'true' }, h('i'), h('i'), h('i')),
        h('p', {}, 'Samhita Scholar and Clinical Pharmacologist are consulting the classical texts…'),
        h('p', { class: 'small muted' }, 'With a local model this can take a few minutes. Elapsed ', timer)));
    }
    return li;
  };
  const wrap = h('div', { class: 'pipeline', role: 'list', 'aria-label': 'Consultation workflow' });
  GATES.forEach((g, gi) => {
    const gDone = g.steps.every((n) => ['done', 'skipped'].includes((res[n] || {}).state));
    const gRun = g.steps.some((n) => ['running', 'waiting'].includes((res[n] || {}).state));
    wrap.append(h('div', { class: `gate ${gDone ? 'gate-done' : gRun ? 'gate-run' : ''}` },
      h('div', { class: 'gate-h' }, h('span', { class: 'gate-n' }, gDone ? icon('check', 14) : gi + 1), h('div', {}, h('strong', {}, g.name), h('div', { class: 'small muted' }, g.blurb))),
      h('ol', { class: 'steps' }, g.steps.map(row))));
  });
  if (extras.length) wrap.append(h('div', { class: 'gate' }, h('div', { class: 'gate-h' }, h('strong', {}, 'Other steps')), h('ol', { class: 'steps' }, extras.map((n) => {
    const p = latest[n]; return h('li', { class: `step step-${p.state}` }, h('span', { class: 'step-dot' }, p.state === 'done' ? icon('check', 14) : spinner()), h('div', { class: 'step-body' }, h('span', { class: 'step-name' }, n), h('span', { class: 'step-state' }, p.state)));
  }))));
  wrap.dataset.running = runningName || '';
  return wrap;
}

function emergencyScreen(c) {
  const r = c.result || {};
  return h('section', { class: 'emergency', role: 'alert' },
    h('div', { class: 'em-head' }, icon('alert', 34), h('div', {}, h('h2', {}, 'This needs urgent medical attention'),
      h('p', {}, 'The wellness consultation has been stopped. No Ayurvedic plan was generated, because your symptoms may be an emergency.'))),
    r.message && h('p', { class: 'em-msg' }, r.message),
    h('div', { class: 'em-hits' }, arr(r.hits).map((x) => h('div', { class: 'em-hit' },
      h('div', { class: 'em-hit-h' }, h('strong', {}, x.label || x.rule_id), x.urgency && pill(x.urgency, 'danger')),
      x.matched_text && h('p', { class: 'small' }, 'You mentioned: ', h('q', {}, x.matched_text)),
      x.guidance && h('p', {}, x.guidance)))),
    h('div', { class: 'em-numbers' },
      h('a', { class: 'em-num', href: 'tel:112' }, h('b', {}, '112'), 'National emergency'),
      h('a', { class: 'em-num', href: 'tel:108' }, h('b', {}, '108'), 'Ambulance'),
      h('a', { class: 'em-num', href: 'tel:14416' }, h('b', {}, '14416'), 'Tele-MANAS (mental health)')),
    h('a', { class: 'btn btn-ghost', href: '#/consult' }, 'Back to start'));
}

function needsInfoCard(c, onSubmit) {
  const p = c.pending || {}; const meta = session.meta || {};
  const missing = new Set(arr(p.missing)); const fields = arr(p.fields).filter((f) => missing.size === 0 || missing.has(f.name));
  const names = fields.length ? fields : [...missing].map((n) => ({ name: n, field_type: 'str', description: (meta.critical_fields || {})[n] || n }));
  const getters = {};
  const body = h('div', { class: 'ni-fields' });
  names.forEach((f) => {
    const id = nextId('ni'); const q = (meta.critical_fields || {})[f.name] || f.description || titleCase(f.name);
    const t = String(f.field_type || '');
    if (/list|array/i.test(t) || ['current_medications', 'allergies', 'conditions'].includes(f.name)) {
      const ti = tagInput({ id, label: q, hint: 'Separate with commas or Enter. Brand names are fine.', placeholder: 'e.g. Ecosprin, Thyronorm' });
      const none = h('button', { type: 'button', class: 'btn btn-ghost btn-sm', onClick: () => ti.set(['none']) }, f.name === 'allergies' ? 'No known allergies' : f.name === 'current_medications' ? 'I take no medicines' : 'None');
      body.append(h('div', { class: 'ni-field' }, ti.el, none)); getters[f.name] = () => ti.get();
    } else if (f.name === 'pregnancy_status') {
      const sel = h('select', { id }, h('option', { value: '' }, 'Select…'), arr(meta.pregnancy_options).map((o) => h('option', { value: o }, o)));
      body.append(field(q, sel, null, id)); getters[f.name] = () => sel.value;
    } else if (/bool/i.test(t)) {
      const sel = h('select', { id }, h('option', { value: '' }, 'Select…'), h('option', { value: 'true' }, 'Yes'), h('option', { value: 'false' }, 'No'));
      body.append(field(q, sel, null, id)); getters[f.name] = () => (sel.value === '' ? '' : sel.value === 'true');
    } else {
      const inp = h('input', { id, type: /int|float|number/i.test(t) ? 'number' : 'text' });
      body.append(field(q, inp, null, id)); getters[f.name] = () => (inp.type === 'number' && inp.value !== '' ? Number(inp.value) : inp.value.trim());
    }
  });
  const btn = h('button', { class: 'btn btn-primary btn-lg', type: 'submit' }, 'Continue my consultation');
  const form = h('form', { class: 'ni-card', onSubmit: async (e) => {
    e.preventDefault();
    const answers = {}; let miss = [];
    for (const [k, g] of Object.entries(getters)) { const v = g(); if (v === '' || (Array.isArray(v) && !v.length)) miss.push(k); else answers[k] = v; }
    if (miss.length) { toast(`Please answer: ${miss.map(titleCase).join(', ')}. If none, use the “none” button.`, 'error'); return; }
    setBusy(btn, true, 'Sending…');
    try { await api(`/consultations/${c.id}/info`, { method: 'POST', body: { answers } }); announce('Thank you. Resuming your consultation.'); onSubmit(); }
    catch { setBusy(btn, false); }
  } },
  h('div', { class: 'ni-head' }, h('div', { class: 'ni-icon' }, icon('lock', 22)), h('div', {},
    h('div', { class: 'eyebrow' }, 'Safety pause · Gate 1'), h('h3', {}, 'A few safety-critical details are missing'),
    h('p', {}, p.message || 'Before suggesting any herb I need to know these details.'))),
  h('p', { class: 'ni-promise' }, h('strong', {}, 'I won’t guess about your medicines. '), 'Herbs can interact with prescription drugs, pregnancy and allergies, so the consultation is paused — not skipped — until you tell me.'),
  body, h('div', { class: 'form-actions' }, btn));
  return form;
}

/** Mounts the live view for consultation `id` into `root`. Returns cleanup. */
export function mountMonitor(root, id, { onStatus } = {}) {
  let timer = null; let tick = null; let dead = false; let sig = ''; let resumeTries = 0;
  root.append(skeleton(5, true));
  const stopTimer = () => { clearInterval(tick); tick = null; };
  async function poll() {
    if (dead) return;
    let c;
    try { c = await api(`/consultations/${id}`, { silent: true }); }
    catch (e) {
      if (dead) return;
      if (!sig) { clear(root); root.append(errorState(e.message, () => { clear(root); root.append(skeleton(4)); poll(); })); sig = 'err'; }
      timer = setTimeout(poll, 5000); return;
    }
    if (dead) return;
    if (c.status === 'needs_info' && resumeTries > 0) { resumeTries--; timer = setTimeout(poll, 1000); return; }
    const s2 = `${c.status}|${arr(c.progress).length}|${arr(c.progress).slice(-1).map((p) => p.state)}|${c.updated_at}`;
    if (s2 !== sig) { const first = sig === ''; sig = s2; render(c); if (!first) announce(`Status: ${c.status.replace('_', ' ')}`); onStatus && onStatus(c); }
    const wait = ['running', 'created'].includes(c.status) ? 1500 : c.status === 'awaiting_clinician' ? 4000 : 0;
    if (wait) timer = setTimeout(poll, wait);
  }
  function render(c) {
    stopTimer(); clear(root);
    const head = h('div', { class: 'mon-head' }, h('div', {}, h('div', { class: 'eyebrow' }, `Consultation ${c.id.slice(0, 8)}`),
      h('h2', {}, (c.intake_summary && c.intake_summary.chief_complaint) || 'Your consultation')), pill(c.status.replace('_', ' '), c.status === 'issued' ? 'ok' : c.status === 'emergency' || c.status === 'failed' ? 'danger' : 'info'));
    if (c.status === 'emergency') { root.append(emergencyScreen(c)); return; }
    if (c.status === 'issued' && c.result) { root.append(h('div', { class: 'celebrate' }, icon('check', 20), 'Your clinician-approved dossier is ready.'), renderDossier(c.result, { consultId: c.id })); return; }
    root.append(head);
    if (c.status === 'needs_info') {
      root.append(needsInfoCard(c, () => { sig = ''; resumeTries = 4; clear(root); root.append(h('div', { class: 'card resume' }, spinner(), ' Thank you — resuming your consultation…'), skeleton(3)); timer = setTimeout(poll, 800); }));
      root.append(card('Where we are', pipeline(c))); return;
    }
    if (['blocked', 'failed', 'rejected'].includes(c.status)) {
      const msg = (c.result && c.result.message) || c.error || (c.status === 'rejected' ? 'The reviewing clinician did not approve this plan.' : 'This consultation could not be completed.');
      root.append(h('div', { class: 'card calm' }, h('h3', {}, c.status === 'blocked' ? 'We paused this for your safety' : c.status === 'rejected' ? 'Not approved by the clinician' : 'We hit a problem'), h('p', {}, msg),
        h('p', { class: 'muted small' }, 'Nothing has been issued. You can start again or speak to a clinician in person.'), h('a', { class: 'btn btn-ghost', href: '#/consult' }, 'Start a new consultation')), card('Workflow', pipeline(c))); return;
    }
    if (c.status === 'awaiting_clinician') {
      const clin = isClinician();
      root.append(h('div', { class: 'card calm' }, h('h3', {}, 'Your plan is with a clinician for sign-off'),
        h('p', {}, (c.pending && c.pending.message) || 'Our safety audit is complete. A qualified clinician will review your plan before it is issued to you.'),
        clin && h('a', { class: 'btn btn-primary', href: `#/clinician/${c.id}` }, 'Open in Clinician Console'),
        h('p', { class: 'small muted' }, 'This page updates automatically when the decision is made.')));
    } else {
      root.append(h('div', { class: 'card calm' }, spinner(), h('span', {}, ' Working on your consultation — you can keep this tab open.')));
    }
    root.append(card('Workflow', pipeline(c)));
    if (['running', 'created'].includes(c.status)) {
      tick = setInterval(() => root.querySelectorAll('.elapsed').forEach((el) => { el.textContent = fmtDur(Date.now() - Number(el.dataset.since)); }), 1000);
    }
  }
  poll();
  return () => { dead = true; clearTimeout(timer); stopTimer(); };
}
