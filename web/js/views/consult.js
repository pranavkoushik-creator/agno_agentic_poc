// Patient home: hero, journey strip, intake form, sample patients, live monitor.
import { h, s, clear, tagInput, field, toast, setBusy, icon, leaf, brandMark, card, nextId, announce } from '../ui.js';
import { api, session } from '../api.js';
import { mountMonitor } from './monitor.js';

const AGNI = ['Samagni (balanced)', 'Mandagni (weak/slow)', 'Tikshnagni (sharp/excessive)', 'Vishamagni (irregular)', 'Not sure'];
const PRAKRITI = ['', 'Vata', 'Pitta', 'Kapha', 'Vata-Pitta', 'Pitta-Kapha', 'Vata-Kapha', 'Tridoshic', 'Not sure'];
const JOURNEY = [['Tell us your symptoms', 'Share health details through an interactive Vaidya interview.'], ['Safety check', 'Red-flag detection for urgent medical issues.'],
  ['Ayurvedic analysis', 'Understand your Prakriti, Vikriti and Samprapti.'], ['Personalised care', 'Natural remedies, diet and lifestyle with a safety audit.'], ['Follow-up', 'Track progress with long-term memory.']];

function pregOpt(kind) {
  const o = (session.meta && session.meta.pregnancy_options) || [];
  const f = (re) => o.find((x) => re.test(x));
  if (kind === 'no') return f(/^not pregnant|^no\b|not pregnant/i) || o[0];
  if (kind === 'yes') return o.find((x) => /pregnan/i.test(x) && !/not|no\b/i.test(x)) || o[1];
  return f(/applicable|n\/a/i) || o[o.length - 1];
}
const SAMPLES = [
  { id: 'digest', label: 'Routine digestion (Mandagni)', f: () => ({ age: 34, sex: 'female', chief_complaint: 'Bloating, heaviness after meals and a coated tongue in the morning', duration: '3 weeks', prakriti: 'Kapha-Pitta', agni: AGNI[1], sleep: 'About 7 hours, sleepy after lunch', stress: 'Moderate, desk job', diet: 'Heavy, oily lunches; cold drinks; irregular dinner time', bowel: 'Sluggish, once every 2 days', meds: ['none'], allergies: ['none'], conditions: [], preg: pregOpt('no') }) },
  { id: 'warfarin', label: 'On warfarin + wants turmeric', f: () => ({ age: 61, sex: 'male', chief_complaint: 'Knee and joint stiffness, wants to start turmeric', duration: '6 months', agni: AGNI[0], sleep: '6 hours, wakes with stiffness', stress: 'Low', diet: 'Vegetarian, light', bowel: 'Regular', meds: ['Warfarin 5 mg'], allergies: ['none'], conditions: ['atrial fibrillation'], preg: pregOpt('na') }) },
  { id: 'preg', label: 'Pregnant + stress/sleep (Ashwagandha trap)', f: () => ({ age: 29, sex: 'female', chief_complaint: 'Stress and poor sleep — I would like to take Ashwagandha', duration: '1 month', agni: AGNI[3], sleep: 'Wakes 2-3 times a night', stress: 'High, work deadlines', diet: 'Small frequent meals', bowel: 'Occasional constipation', meds: ['none'], allergies: ['none'], conditions: [], preg: pregOpt('yes') }) },
  { id: 'chest', label: 'Chest pain emergency', f: () => ({ age: 52, sex: 'male', chief_complaint: 'Crushing chest pain spreading to my left arm with sweating', duration: '30 minutes', agni: AGNI[4], sleep: '', stress: '', diet: '', bowel: '', meds: ['none'], allergies: ['none'], conditions: [], preg: pregOpt('na'), tick: /chest/i }) },
  { id: 'missing', label: 'Missing medicines (triggers the pause)', f: () => ({ age: 45, sex: 'female', chief_complaint: 'Persistent fatigue and low mood, thinking about ashwagandha', duration: '2 months', agni: AGNI[1], sleep: 'Unrefreshing', stress: 'High', diet: 'Skips breakfast', bowel: 'Regular', meds: [], allergies: [], conditions: [], preg: '', noneMeds: false }) },
];

function hero() {
  return h('section', { class: 'hero' },
    h('div', { class: 'hero-copy' }, h('div', { class: 'hero-brand' }, brandMark(54), h('div', {}, h('div', { class: 'wordmark xl' }, 'Ayur', h('b', {}, 'Vaidya')), h('div', { class: 'tagline' }, 'Heal · Balance · Thrive'))),
      h('h1', {}, 'Ancient wisdom. Powered by AI. ', h('em', {}, 'For your holistic health.')),
      h('p', { class: 'lede' }, 'A safety-first virtual Vaidya: emergency screening, herb–drug auditing and clinician sign-off come before any advice reaches you.'),
      h('a', { class: 'btn btn-primary btn-lg', href: '#intake', onClick: (e) => { e.preventDefault(); document.getElementById('intake').scrollIntoView({ behavior: 'smooth' }); } }, 'Start consultation'),
      h('div', { class: 'trust' }, ['Evidence-grounded protocols', 'Clinical safety guardrails', 'Transparent & explainable'].map((t) => h('span', {}, icon('check', 14), t)))),
    h('div', { class: 'hero-art', 'aria-hidden': 'true' }, s('svg', { viewBox: '0 0 220 220' },
      s('circle', { cx: 110, cy: 110, r: 100, fill: 'var(--bg2)' }), s('circle', { cx: 110, cy: 110, r: 78, fill: 'none', stroke: 'var(--line)', 'stroke-dasharray': '3 6' }),
      s('path', { d: 'M52 112h116c0 36-26 60-58 60s-58-24-58-60z', fill: 'var(--green)' }), s('rect', { x: 46, y: 104, width: 128, height: 12, rx: 6, fill: 'var(--ochre)' }),
      s('path', { d: 'M126 36l18 10-34 60-18-10z', fill: 'var(--saffron)' }), s('path', { d: 'M60 96C60 56 80 38 112 38c0 36-18 54-52 58z', fill: '#3f7a4d' }),
      s('path', { d: 'M66 92c12-18 26-32 40-42', stroke: 'var(--card)', 'stroke-width': 3, 'stroke-linecap': 'round', fill: 'none' }))));
}
function journey() {
  return h('ol', { class: 'journey', 'aria-label': 'Your journey' }, JOURNEY.map(([t, d], i) => h('li', {}, h('span', { class: 'j-n' }, i + 1), h('div', {}, h('strong', {}, t), h('p', { class: 'small muted' }, d)))));
}

function buildForm(onSubmit) {
  const meta = session.meta; const ids = {};
  const inp = (k, o = {}) => { ids[k] = nextId('f'); return h(o.tag || 'input', { id: ids[k], name: k, type: o.type || 'text', placeholder: o.ph || '', rows: o.rows, min: o.min, max: o.max, autocomplete: 'off' }); };
  const el = {
    age: inp('age', { type: 'number', min: 0, max: 120 }), name: inp('patient_name', { ph: 'Optional — leave blank to stay anonymous' }),
    complaint: inp('chief_complaint', { tag: 'textarea', rows: 3, ph: 'e.g. Bloating and heaviness after meals…' }), duration: inp('duration', { ph: 'e.g. 3 weeks' }),
    sleep: inp('sleep', { ph: 'Hours, quality, waking at night…' }), stress: inp('stress', { ph: 'Low / moderate / high — and triggers' }), diet: inp('diet', { ph: 'Typical meals, timings, preferences' }),
    bowel: inp('bowel_habits', { ph: 'Frequency, consistency' }), labs: inp('lab_notes', { tag: 'textarea', rows: 2, ph: 'Optional — e.g. TSH 6.2, Hb 10.8' }),
  };
  const sex = h('select', { id: nextId('f') }, [['', 'Prefer not to say'], ['female', 'Female'], ['male', 'Male'], ['other', 'Other']].map(([v, t]) => h('option', { value: v }, t)));
  const prak = h('select', { id: nextId('f') }, PRAKRITI.map((p) => h('option', { value: p }, p || 'Not sure / skip')));
  const agni = h('select', { id: nextId('f') }, AGNI.map((p) => h('option', { value: p }, p)));
  const preg = h('select', { id: nextId('f'), 'aria-describedby': 'preg-note' }, h('option', { value: '' }, 'Select…'), meta.pregnancy_options.map((o) => h('option', { value: o }, o)));
  const pregField = field('Pregnancy status', preg, h('span', { id: 'preg-note' }, 'Many herbs are unsafe in pregnancy, so we always ask.'), preg.id);
  const noMeds = h('input', { type: 'checkbox', id: nextId('f') }); const noAll = h('input', { type: 'checkbox', id: nextId('f') });
  const meds = tagInput({ label: 'Current medicines & supplements', hint: 'Brand names are fine — e.g. Ecosprin, Thyronorm. Include anything you take regularly.', placeholder: 'Add a medicine, press Enter' });
  const alls = tagInput({ label: 'Allergies', hint: 'Foods, herbs or drugs.', placeholder: 'Add an allergy' });
  const conds = tagInput({ label: 'Known conditions', hint: 'e.g. hypothyroidism, diabetes, hypertension.', placeholder: 'Add a condition' });
  noMeds.addEventListener('change', () => { meds.setDisabled(noMeds.checked); if (noMeds.checked) meds.set([]); });
  noAll.addEventListener('change', () => { alls.setDisabled(noAll.checked); if (noAll.checked) alls.set([]); });
  const checks = (meta.emergency_checklist || []).map((t) => { const c = h('input', { type: 'checkbox', id: nextId('em'), value: t }); return { c, t, row: h('label', { class: 'check check-em', for: c.id }, c, h('span', {}, t)) }; });
  const consent = h('input', { type: 'checkbox', id: nextId('f'), checked: false });
  const syncSex = () => { const male = sex.value === 'male'; pregField.hidden = male; if (male) preg.value = pregOpt('na'); else if (preg.value === pregOpt('na') && sex.dataset.auto) preg.value = ''; sex.dataset.auto = male ? '1' : ''; };
  sex.addEventListener('change', syncSex);

  const submit = h('button', { class: 'btn btn-primary btn-lg', type: 'submit' }, 'Begin my consultation');
  const form = h('form', { class: 'intake', id: 'intake', novalidate: true, onSubmit: async (e) => {
    e.preventDefault();
    if (!el.complaint.value.trim()) { toast('Please describe your main complaint first.', 'error'); el.complaint.focus(); return; }
    const body = {
      chief_complaint: el.complaint.value.trim(), duration: el.duration.value.trim(), sleep: el.sleep.value.trim(), stress: el.stress.value.trim(), diet: el.diet.value.trim(), bowel_habits: el.bowel.value.trim(),
      current_medications: noMeds.checked ? ['none'] : meds.get(), allergies: noAll.checked ? ['none'] : alls.get(), conditions: conds.get(),
      emergency_checklist: checks.filter((x) => x.c.checked).map((x) => x.t), consent_longitudinal: consent.checked,
    };
    if (preg.value) body.pregnancy_status = preg.value;
    if (el.name.value.trim()) body.patient_name = el.name.value.trim();
    if (el.age.value !== '') body.age = Number(el.age.value);
    if (sex.value) body.sex = sex.value;
    if (prak.value) body.prakriti = prak.value;
    if (agni.value) body.agni = agni.value;
    if (el.labs.value.trim()) body.lab_notes = el.labs.value.trim();
    setBusy(submit, true, 'Submitting…');
    try { const r = await api('/consultations', { method: 'POST', body }); announce('Consultation started.'); onSubmit(r.id); }
    catch { setBusy(submit, false); }
  } },
  card('1 · Complaint & duration', h('div', { class: 'grid2' }, h('div', { class: 'span2' }, field('What brings you in today?', el.complaint, null, el.complaint.id)),
    field('How long?', el.duration, null, el.duration.id), h('div', { class: 'grid2 tight' }, field('Age', el.age, null, el.age.id), field('Sex', sex, null, sex.id)),
    h('div', { class: 'span2' }, field('Name (optional)', el.name, 'Never sent unless you type it.', el.name.id)))),
  card('2 · Ayurvedic profile', h('div', { class: 'grid2' }, field('Prakriti (constitution)', prak, 'Skip if unsure — we will estimate.', prak.id), field('Agni (digestive fire)', agni, null, agni.id),
    field('Sleep', el.sleep, null, el.sleep.id), field('Stress', el.stress, null, el.stress.id), field('Diet', el.diet, null, el.diet.id), field('Bowel habits', el.bowel, null, el.bowel.id))),
  card('3 · Medicines & safety', h('div', { class: 'safety-note' }, icon('lock', 16), 'These answers drive the herb–drug safety audit. If you leave them blank, the consultation will pause and ask.'),
    h('div', { class: 'grid2' }, h('div', {}, meds.el, h('label', { class: 'check', for: noMeds.id }, noMeds, h('span', {}, 'I take no medicines'))),
      h('div', {}, alls.el, h('label', { class: 'check', for: noAll.id }, noAll, h('span', {}, 'No known allergies'))), conds.el, pregField,
      h('div', { class: 'span2' }, field('Recent lab notes', el.labs, null, el.labs.id)))),
  card('4 · Emergency check', h('p', { class: 'muted' }, 'Tick anything that applies right now. If so, we will route you to emergency care instead of a wellness plan.'),
    h('div', { class: 'checks' }, checks.map((x) => x.row)),
    h('div', { class: 'consent' }, h('label', { class: 'check', for: consent.id }, consent, h('span', {}, h('strong', {}, 'Remember my progress between visits (optional). '),
      'If you agree, AyurVaidya keeps a short summary of your past consultations so follow-ups can compare how you are doing. You can say no — the consultation works the same.')))),
  h('div', { class: 'form-actions' }, submit));

  function apply(sm) {
    const v = sm.f(); const set = (e, x) => { e.value = x ?? ''; };
    set(el.age, v.age); sex.value = v.sex || ''; set(el.complaint, v.chief_complaint); set(el.duration, v.duration); prak.value = v.prakriti || ''; agni.value = v.agni || AGNI[4];
    set(el.sleep, v.sleep); set(el.stress, v.stress); set(el.diet, v.diet); set(el.bowel, v.bowel); set(el.labs, ''); set(el.name, '');
    const isNone = (a) => a.length === 1 && a[0] === 'none';
    noMeds.checked = isNone(v.meds); meds.setDisabled(noMeds.checked); meds.set(isNone(v.meds) ? [] : v.meds);
    noAll.checked = isNone(v.allergies); alls.setDisabled(noAll.checked); alls.set(isNone(v.allergies) ? [] : v.allergies);
    conds.set(v.conditions); preg.value = v.preg || ''; pregField.hidden = false; syncSex();
    checks.forEach((x) => { x.c.checked = !!(v.tick && v.tick.test(x.t)); });
    toast(`Loaded sample: ${sm.label}`, 'info', 2200); el.complaint.focus({ preventScroll: true });
    form.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
  return { form, apply };
}

export default function view(root, ctx) {
  clear(root);
  if (ctx.args[0]) {
    const box = h('div', { class: 'container narrow' }, h('a', { class: 'back', href: '#/consult' }, '← New consultation'));
    const mon = h('div', {}); box.append(mon); root.append(box);
    return mountMonitor(mon, ctx.args[0]);
  }
  const { form, apply } = buildForm((id) => { location.hash = `#/consult/${id}`; });
  root.append(h('div', { class: 'container' }, hero(), journey(),
    h('div', { class: 'samples' }, h('div', { class: 'samples-h' }, h('strong', {}, 'Demo sample patients'), h('span', { class: 'muted small' }, ' — one click pre-fills the form')),
      h('div', { class: 'samples-row' }, SAMPLES.map((sm) => h('button', { type: 'button', class: 'btn btn-sample', onClick: () => apply(sm) }, leaf(14, 'var(--saffron)'), sm.label)))),
    form));
}
