// Clinician Console: queue + review panel + sign-off.
import { h, clear, pill, skeleton, emptyState, errorState, fmtTime, shortId, toast, confirmDialog, setBusy, icon, card, arr, announce } from '../ui.js';
import { api, session } from '../api.js';
import { renderDossier, safetyMatrix, citationCards, downloadBar } from './dossier.js';
import { pipeline } from './monitor.js';

const BADGE = { awaiting_clinician: ['Needs review', 'warn'], issued: ['Issued', 'ok'], emergency: ['Emergency', 'danger'], blocked: ['Blocked', 'danger'], rejected: ['Rejected', 'neutral'], failed: ['Failed', 'danger'], running: ['Running', 'info'], created: ['Queued', 'info'], needs_info: ['Needs info', 'warn'] };

function sortQ(list) {
  return [...list].sort((a, b) => (b.status === 'awaiting_clinician') - (a.status === 'awaiting_clinician') || String(b.updated_at).localeCompare(String(a.updated_at)));
}

function reviewPanel(c, refresh) {
  const box = h('div', { class: 'review' });
  const sum = c.intake_summary || {};
  box.append(h('div', { class: 'mon-head' }, h('div', {}, h('div', { class: 'eyebrow' }, `Consultation ${shortId(c.id)} · patient ${c.user_id || '—'}`), h('h2', {}, sum.chief_complaint || 'Consultation'),
    h('div', { class: 'small muted' }, [sum.age && `${sum.age}y`, sum.sex, sum.duration].filter(Boolean).join(' · '))), pill((BADGE[c.status] || [c.status])[0], (BADGE[c.status] || [0, 'neutral'])[1])));

  if (c.status === 'awaiting_clinician') {
    let final = null; let parseErr = null;
    const p = c.pending || {};
    try { final = typeof p.dossier === 'string' ? JSON.parse(p.dossier) : p.dossier; } catch (e) { parseErr = e; }
    if (!final) { box.append(errorState(parseErr ? 'The draft dossier could not be parsed.' : (p.message || 'No dossier attached yet.'))); return box; }
    const audit = final.safety_audit || (final.dossier && final.dossier.safety_audit);
    box.append(h('section', { class: 'card gate2' }, h('header', { class: 'card-h' }, h('h3', {}, 'Gate-2 safety matrix'), h('p', { class: 'muted small' }, 'Deterministic herb–drug audit — independent of the language model.')), safetyMatrix(audit)));
    const notes = arr(p.guard_notes);
    box.append(card('Citation guard notes', notes.length ? h('ul', { class: 'bullets' }, notes.map((n) => h('li', {}, n))) : h('p', { class: 'muted' }, 'No guard notes — every citation passed verification.'), 'guard'));
    box.append(card('Verified citations', citationCards(final.dossier && final.dossier.citations)));
    box.append(h('details', { class: 'preview', open: true }, h('summary', {}, 'Full dossier preview'), renderDossier(final, { showDownloads: false })));
    box.append(signoff(c, refresh));
  } else if (c.status === 'issued' && c.result) {
    box.append(renderDossier(c.result, { consultId: c.id }));
  } else if (c.status === 'emergency') {
    box.append(h('div', { class: 'callout callout-danger big' }, icon('alert', 22), h('div', {}, h('strong', {}, 'Emergency route — wellness consultation stopped'), h('p', {}, (c.result && c.result.message) || ''),
      arr(c.result && c.result.hits).map((x) => h('p', {}, h('strong', {}, x.label || x.rule_id), ' — ', x.guidance || '')))));
  } else {
    const msg = (c.result && c.result.message) || c.error;
    if (msg) box.append(h('div', { class: 'card calm' }, msg));
    box.append(card('Workflow', pipeline(c)));
  }
  box.append(h('div', { class: 'small muted' }, h('a', { href: `#/governance?consult=${c.id}` }, 'View audit trail for this consultation →')));
  return box;
}

function signoff(c, refresh) {
  const note = h('textarea', { id: 'so-note', rows: 3, placeholder: 'Optional note for the record — or, for a revision, what should change.' });
  const decide = async (decision, btn) => {
    const n = note.value.trim();
    if (decision === 'revise' && !n) { toast('Please write feedback — it is used to re-draft the plan automatically.', 'error'); note.focus(); return; }
    const copy = { approve: ['Approve and issue this dossier?', 'The patient will see it immediately and PDF/Markdown copies are generated. Your name is recorded on the audit chain.', 'Approve'],
      revise: ['Request a revision?', 'Your feedback triggers an automatic re-draft. The new draft will return to this queue for review.', 'Request revision'],
      reject: ['Reject this dossier?', 'Nothing will be issued to the patient. This decision is recorded on the audit chain.', 'Reject'] }[decision];
    if (!(await confirmDialog({ title: copy[0], body: copy[1], confirmText: copy[2], danger: decision === 'reject' }))) return;
    setBusy(btn, true, 'Submitting…');
    try { await api(`/consultations/${c.id}/decision`, { method: 'POST', body: { decision, note: n } }); toast(`Decision recorded: ${decision}.`, 'success'); announce(`Decision recorded: ${decision}`); refresh(true); }
    catch { setBusy(btn, false); }
  };
  const mk = (cls, label, d) => { const b = h('button', { class: `btn ${cls}`, type: 'button' }, label); b.addEventListener('click', () => decide(d, b)); return b; };
  return h('section', { class: 'signoff card' }, h('h3', {}, 'Clinician sign-off — Gate 3'), h('label', { for: 'so-note' }, 'Note'), note,
    h('div', { class: 'signoff-actions' }, mk('btn-ok', '✔ Approve', 'approve'), mk('btn-warn', '↻ Request revision', 'revise'), mk('btn-danger', '✖ Reject', 'reject')),
    h('p', { class: 'small muted' }, `Signing as ${session.user} (${session.role}). “Request revision” requires feedback and triggers an automatic re-draft.`));
}

export default function view(root, ctx) {
  clear(root);
  let selected = ctx.args[0] || null; let dead = false; let timer = null; let queueSig = ''; let shownSig = '';
  const list = h('div', { class: 'queue-list', role: 'listbox', 'aria-label': 'Consultation queue' }, skeleton(4));
  const panel = h('div', { class: 'review-wrap' }, emptyState('Select a consultation', 'Cases awaiting clinician sign-off are pinned to the top of the queue.'));
  const filter = h('select', { 'aria-label': 'Filter by status', onChange: () => load(true) }, [['', 'All statuses'], ['awaiting_clinician', 'Awaiting clinician'], ['issued', 'Issued'], ['emergency', 'Emergency'], ['blocked', 'Blocked'], ['rejected', 'Rejected']].map(([v, t]) => h('option', { value: v }, t)));
  root.append(h('div', { class: 'container wide' }, h('div', { class: 'page-h' }, h('h1', {}, 'Clinician Console'), h('p', { class: 'muted' }, 'Review, amend or sign off AI-drafted dossiers. Nothing reaches a patient without your decision.')),
    h('div', { class: 'split' }, h('aside', { class: 'queue card' }, h('div', { class: 'queue-h' }, h('strong', {}, 'Queue'), filter), list), panel)));

  async function openCase(id, force) {
    selected = id;
    try {
      const c = await api(`/consultations/${id}`, { silent: !force });
      const sig = `${id}|${c.status}|${c.updated_at}`;
      if (!force && sig === shownSig) return; shownSig = sig;
      clear(panel); panel.append(reviewPanel(c, (f) => { shownSig = ''; load(true); openCase(id, f); }));
    } catch (e) { clear(panel); panel.append(errorState(e.message, () => openCase(id, true))); }
  }
  async function load(force) {
    if (dead) return;
    try {
      const q = await api('/consultations', { query: { status: filter.value }, silent: !force });
      const sig = JSON.stringify(q.map((x) => [x.id, x.status, x.updated_at])) + selected;
      if (sig !== queueSig) {
        queueSig = sig; clear(list);
        const items = sortQ(q);
        if (!items.length) list.append(emptyState('Queue is empty', 'Submit a consultation as a patient to see it here.'));
        items.forEach((x) => { const b = BADGE[x.status] || [x.status, 'neutral'];
          list.append(h('button', { class: `q-item ${x.id === selected ? 'is-sel' : ''} ${x.status === 'awaiting_clinician' ? 'is-pinned' : ''}`, role: 'option', 'aria-selected': String(x.id === selected), onClick: () => { location.hash = `#/clinician/${x.id}`; } },
            h('div', { class: 'q-top' }, pill(b[0], b[1]), h('span', { class: 'small muted' }, fmtTime(x.updated_at))),
            h('div', { class: 'q-title' }, (x.intake_summary && x.intake_summary.chief_complaint) || 'Consultation'),
            h('div', { class: 'small muted' }, `#${shortId(x.id)} · ${x.user_id || ''}${x.intake_summary && x.intake_summary.age ? ` · ${x.intake_summary.age}y` : ''}`))); });
      }
      if (selected) openCase(selected, false);
    } catch (e) { clear(list); list.append(errorState(e.message, () => load(true))); }
    if (!dead) timer = setTimeout(load, 4000);
  }
  load(true);
  if (selected) openCase(selected, true);
  return () => { dead = true; clearTimeout(timer); };
}
