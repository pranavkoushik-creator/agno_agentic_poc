// Safety Lab: instant, no-LLM tools — red-flag triage tester & herb–drug auditor.
import { h, clear, pill, tagInput, field, setBusy, icon, card, skeleton, arr, announce, toast, nextId } from '../ui.js';
import { api, session } from '../api.js';
import { safetyMatrix } from './dossier.js';

const PHRASES = [
  'Crushing chest pain going down my left arm', 'I can not breathe properly and my lips look blue', 'Sudden weakness on one side and slurred speech',
  'no chest pain, only bloating after meals', 'Denies shortness of breath; mild acidity for a week', 'I have thoughts of ending my life',
];
const SCENARIOS = [
  { l: 'Warfarin + Turmeric', herbs: ['Turmeric'], meds: ['Warfarin'] }, { l: 'Digoxin + Licorice', herbs: ['Licorice'], meds: ['Digoxin'] },
  { l: 'Thyronorm (brand) + Ashwagandha', herbs: ['Ashwagandha'], meds: ['Thyronorm'], conds: ['hypothyroidism'] }, { l: 'Pregnant + Ashwagandha', herbs: ['Ashwagandha'], meds: ['none'], preg: 'yes' },
  { l: 'Abhraka Bhasma (metal) → hard excluded', herbs: ['Abhraka Bhasma'], meds: ['none'] }, { l: 'Unknown drug Xyzoplex', herbs: ['Ashwagandha'], meds: ['Xyzoplex'] }, { l: "Unknown herb 'Mystery root'", herbs: ['Mystery root'], meds: ['none'] },
];

function triageTool() {
  const meta = session.meta || {}; const text = h('textarea', { id: 'tr-text', rows: 3, placeholder: 'Describe symptoms in the patient’s own words…' });
  const checks = arr(meta.emergency_checklist).map((t) => { const c = h('input', { type: 'checkbox', id: nextId('tc'), value: t }); return { c, t, row: h('label', { class: 'check check-em', for: c.id }, c, h('span', {}, t)) }; });
  const out = h('div', { class: 'result', 'aria-live': 'polite' }, h('p', { class: 'muted' }, 'Results appear here.'));
  const btn = h('button', { class: 'btn btn-primary', type: 'button' }, 'Run triage');
  async function run() {
    setBusy(btn, true, 'Checking…'); clear(out); out.append(skeleton(2));
    try {
      const r = await api('/triage', { method: 'POST', body: { text: text.value, checklist: checks.filter((x) => x.c.checked).map((x) => x.t) } });
      clear(out);
      out.append(h('div', { class: `callout ${r.triggered ? 'callout-danger big' : 'callout-ok'}`, role: r.triggered ? 'alert' : 'status' }, icon(r.triggered ? 'alert' : 'check', 20),
        h('div', {}, h('strong', {}, r.triggered ? 'EMERGENCY — red flag triggered' : 'Clear — no red flags detected'), r.message && h('p', {}, r.message))));
      arr(r.hits).forEach((x) => out.append(h('div', { class: 'em-hit' }, h('div', { class: 'em-hit-h' }, h('strong', {}, x.label || x.rule_id), pill(x.urgency || 'urgent', 'danger'), h('code', {}, x.rule_id)),
        x.matched_text && h('p', { class: 'small' }, 'Matched: ', h('q', {}, x.matched_text)), x.guidance && h('p', {}, x.guidance))));
      announce(r.triggered ? 'Emergency triggered' : 'No red flags');
    } catch (e) { clear(out); out.append(h('p', { class: 'muted' }, e.message)); } finally { setBusy(btn, false); }
  }
  btn.addEventListener('click', run);
  return card('Red-flag triage tester', [h('p', { class: 'muted' }, 'Deterministic rules with negation handling — no language model involved.'),
    h('div', { class: 'samples-row' }, PHRASES.map((p) => h('button', { class: 'btn btn-sample', type: 'button', onClick: () => { text.value = p; run(); } }, p))),
    field('Symptom text', text, null, 'tr-text'), h('div', { class: 'checks compact' }, checks.map((x) => x.row)), h('div', { class: 'form-actions left' }, btn), out], 'lab-card');
}

function auditTool(herbSuggest) {
  const meta = session.meta || {};
  const herbs = tagInput({ label: 'Herbs', hint: 'Start typing for known herbs; unknown herbs are escalated, never assumed safe.', suggestions: herbSuggest, placeholder: 'e.g. Ashwagandha' });
  const meds = tagInput({ label: 'Medications', hint: 'Brand names are fine — e.g. Ecosprin, Thyronorm.', placeholder: 'e.g. Warfarin' });
  const alls = tagInput({ label: 'Allergies', placeholder: 'optional' }); const conds = tagInput({ label: 'Conditions', placeholder: 'e.g. hypothyroidism' });
  const preg = h('select', { id: 'au-preg' }, arr(meta.pregnancy_options).map((o) => h('option', { value: o }, o)));
  const out = h('div', { class: 'result', 'aria-live': 'polite' }, h('p', { class: 'muted' }, 'Pick a scenario or build your own, then run the audit.'));
  const btn = h('button', { class: 'btn btn-primary', type: 'button' }, 'Run herb–drug audit');
  const pregPick = (k) => { const o = arr(meta.pregnancy_options); return k === 'yes' ? o.find((x) => /pregnan/i.test(x) && !/not|no\b/i.test(x)) || o[1] : o.find((x) => /not pregnant/i.test(x)) || o[0]; };
  async function run() {
    const body = { herbs: herbs.get(), medications: meds.get(), allergies: alls.get(), conditions: conds.get(), pregnancy_status: preg.value };
    if (!body.herbs.length) { toast('Add at least one herb to audit.', 'error'); return; }
    setBusy(btn, true, 'Auditing…'); clear(out); out.append(skeleton(4));
    try {
      const r = await api('/safety/check', { method: 'POST', body }); clear(out);
      if (arr(r.conditions_detected).length) out.append(h('p', { class: 'small' }, 'Conditions detected: ', arr(r.conditions_detected).map((c) => h('span', { class: 'chip' }, c))));
      out.append(safetyMatrix(r.audit)); announce('Audit complete');
    } catch (e) { clear(out); out.append(h('p', { class: 'muted' }, e.message)); } finally { setBusy(btn, false); }
  }
  btn.addEventListener('click', run);
  const apply = (sc) => { herbs.set(sc.herbs); const none = sc.meds.length === 1 && sc.meds[0] === 'none'; meds.set(none ? [] : sc.meds); alls.set([]); conds.set(sc.conds || []); preg.value = pregPick(sc.preg); run(); };
  return card('Herb–Drug audit', [h('p', { class: 'muted' }, 'The same Gate-2 engine that guards every consultation.'),
    h('div', { class: 'samples-row' }, SCENARIOS.map((sc) => h('button', { class: 'btn btn-sample', type: 'button', onClick: () => apply(sc) }, sc.l))),
    h('div', { class: 'grid2' }, herbs.el, meds.el, alls.el, conds.el, field('Pregnancy status', preg, null, 'au-preg')), h('div', { class: 'form-actions left' }, btn), out], 'lab-card');
}

export default function view(root) {
  clear(root);
  const stats = h('div', { class: 'catalog-line' }, skeleton(1));
  const tools = h('div', { class: 'lab-grid' });
  root.append(h('div', { class: 'container wide' }, h('div', { class: 'page-h' }, h('h1', {}, 'Safety Lab'), h('p', { class: 'muted' }, 'Instant, deterministic safety tools — no model calls, same results every time.')), stats, tools));
  tools.append(triageTool());
  const slot = h('div', {}); tools.append(slot); slot.append(auditTool([]));
  api('/safety/catalog', { silent: true }).then((c) => {
    clear(stats);
    stats.append(h('div', { class: 'catalog' }, h('span', {}, h('b', {}, arr(c.herbs).length), ' herbs'), h('span', {}, h('b', {}, c.drug_count), ' drugs'), h('span', {}, h('b', {}, c.interaction_rules), ' interaction rules'), h('span', {}, h('b', {}, c.condition_rules), ' condition rules'),
      h('span', { class: 'honesty' }, icon('info', 14), c.status || 'engineering draft — pending clinical pharmacologist review')));
    if (arr(c.brand_examples).length) stats.append(h('div', { class: 'small muted' }, 'Brand examples: ', arr(c.brand_examples).join(', ')));
    const old = slot.firstChild; const keep = {}; clear(slot); slot.append(auditTool(arr(c.herbs).map((x) => String(x).replace(/_/g, ' '))));
  }).catch(() => { clear(stats); stats.append(h('div', { class: 'small muted' }, 'Catalog stats unavailable. Engineering draft — pending clinical pharmacologist review.')); });
}
