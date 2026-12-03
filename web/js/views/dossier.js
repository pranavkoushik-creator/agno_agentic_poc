// Shared Dossier component + Gate-2 safety matrix + citation list.
import { h, s, pill, chip, citeText, arr, fmtTime, card, icon, titleCase } from '../ui.js';
import { download } from '../api.js';

const ACTION = { withhold: ['WITHHOLD', 'danger'], escalate: ['ESCALATE', 'warn'], monitor: ['MONITOR', 'info'], clear: ['CLEAR', 'ok'] };
const SEV = { major: 'danger', moderate: 'warn', minor: 'info', unresolved: 'danger', none: 'ok' };

export const verdictPill = (action) => { const [t, k] = ACTION[action] || [String(action || '—').toUpperCase(), 'neutral']; return pill(t, k); };

export function safetyMatrix(audit, { empty = 'No audit rows.' } = {}) {
  const rows = arr(audit && audit.rows);
  const wrap = h('div', { class: 'matrix-wrap' });
  if (audit) {
    const sum = h('div', { class: 'matrix-sum' },
      ...[['Allowed', audit.allowed_herbs, 'ok'], ['Escalated', audit.escalated_herbs, 'warn'], ['Withheld', audit.withheld_herbs, 'danger']]
        .map(([l, a, k]) => h('div', { class: 'sum-box' }, h('div', { class: 'sum-label' }, l), h('div', { class: 'sum-items' }, arr(a).length ? arr(a).map((x) => pill(x, k)) : h('span', { class: 'muted small' }, 'none')))));
    wrap.append(sum);
    if (audit.needs_clinician_attention) wrap.append(h('div', { class: 'callout callout-warn' }, icon('alert'), h('span', {}, 'This case needs clinician attention before anything is issued.')));
    if (arr(audit.unresolved_medications).length) wrap.append(unresolvedCallout(audit.unresolved_medications));
    const rm = Object.entries(audit.resolved_medications || {});
    if (rm.length) wrap.append(h('div', { class: 'resolved' }, h('span', { class: 'small muted' }, 'Medicines resolved: '),
      rm.map(([k, v]) => h('span', { class: 'chip chip-green' }, k, arr(v).length ? ` · ${arr(v).join(', ')}` : ''))));
  }
  if (!rows.length) { wrap.append(h('p', { class: 'muted' }, empty)); return wrap; }
  wrap.append(h('div', { class: 'table-scroll' }, h('table', { class: 'tbl matrix' },
    h('thead', {}, h('tr', {}, ['Herb', 'Check', 'Verdict', 'Severity', 'Rule', 'Finding'].map((c) => h('th', {}, c)))),
    h('tbody', {}, rows.map((r) => h('tr', { class: `row-${r.action || 'none'}` },
      h('td', {}, h('strong', {}, r.herb || '—')),
      h('td', {}, titleCase(r.check || '')),
      h('td', {}, verdictPill(r.action)),
      h('td', {}, pill(r.severity || 'none', SEV[r.severity] || 'neutral')),
      h('td', {}, h('code', {}, r.rule_id || '—')),
      h('td', { class: 'finding' }, r.finding || '', r.evidence ? h('div', { class: 'small muted' }, `Evidence: ${r.evidence}`) : null)))))));
  return wrap;
}
export function unresolvedCallout(list) {
  return h('div', { class: 'callout callout-danger big', role: 'alert' }, icon('alert', 22),
    h('div', {}, h('strong', {}, 'UNRESOLVED medication — treated as unsafe, escalated'),
      h('p', {}, 'We could not map: ', arr(list).map((m) => h('span', { class: 'chip chip-red' }, m)),
        ' to a known drug. Rather than guess, every herb is escalated to a clinician until this is clarified.')));
}

export function downloadBar(id, { printable = true } = {}) {
  return h('div', { class: 'dl-bar no-print' },
    h('button', { class: 'btn btn-primary', onClick: () => download(id, 'pdf') }, icon('download'), 'PDF'),
    h('button', { class: 'btn btn-ghost', onClick: () => download(id, 'md') }, icon('download'), 'Markdown'),
    printable && h('button', { class: 'btn btn-ghost', onClick: () => window.print() }, icon('print'), 'Print'));
}

export function citationCards(cites) {
  const list = arr(cites);
  if (!list.length) return h('p', { class: 'muted' }, 'No citations attached.');
  return h('div', { class: 'cites' }, list.map((c) => {
    const where = [c.sthana, c.chapter ? `Ch. ${c.chapter}` : null, c.verse ? `v. ${c.verse}` : null].filter(Boolean).join(' · ');
    return h('article', { class: 'cite-card', id: `cite-${c.ref_id}` },
      h('div', { class: 'cite-head' }, h('span', { class: 'cite-ref' }, c.ref_id),
        h('strong', {}, c.source || 'Source'),
        c.verified ? pill('✔ verified', 'ok', 'Verse number verified against the corpus') : pill('unverified verse', 'neutral')),
      where && h('div', { class: 'small muted' }, where),
      c.topic && h('div', { class: 'small' }, c.topic),
      c.shloka && h('blockquote', { class: 'shloka', lang: 'sa' }, c.shloka));
  }));
}

function bar(label, bal) {
  const keys = ['vata', 'pitta', 'kapha']; const cols = { vata: 'var(--vata)', pitta: 'var(--pitta)', kapha: 'var(--kapha)' };
  if (!bal) return h('div', { class: 'dosha-row' }, h('span', { class: 'dosha-label' }, label), h('span', { class: 'muted small' }, 'Not assessed'));
  const vals = keys.map((k) => Math.max(0, Number(bal[k]) || 0)); const tot = vals.reduce((a, b) => a + b, 0) || 1;
  let x = 0;
  const svg = s('svg', { viewBox: '0 0 400 26', class: 'dosha-svg', role: 'img', 'aria-label': `${label}: ` + keys.map((k, i) => `${k} ${Math.round((vals[i] / tot) * 100)}%`).join(', ') });
  keys.forEach((k, i) => {
    const w = (vals[i] / tot) * 400; if (w <= 0) return;
    svg.append(s('rect', { x, y: 0, width: w, height: 26, fill: cols[k] }), w > 44 ? s('text', { x: x + w / 2, y: 17, 'text-anchor': 'middle', class: 'dosha-t' }, `${k[0].toUpperCase()} ${Math.round((vals[i] / tot) * 100)}%`) : null);
    x += w;
  });
  return h('div', { class: 'dosha-row' }, h('span', { class: 'dosha-label' }, label), h('div', { class: 'dosha-bar' }, svg));
}
const list = (items, cls = '') => h('ul', { class: `bullets ${cls}` }, arr(items).map((i) => h('li', {}, citeText(i))));
const sec = (n, title, ...kids) => h('section', { class: 'dsec' }, h('h3', { class: 'dsec-h' }, h('span', { class: 'dsec-n' }, n), title), ...kids);
const kv = (label, val) => (val === undefined || val === null || (Array.isArray(val) && !val.length) || val === '' ? null
  : h('div', { class: 'kv-row' }, h('dt', {}, label), h('dd', {}, Array.isArray(val) ? val.map((v) => chip(v)) : citeText(val))));

/** final = FinalDossier {dossier_id, created_at, dossier, safety_audit, approval} */
export function renderDossier(final, { consultId, showDownloads = true } = {}) {
  const d = (final && final.dossier) || {}; const snap = d.snapshot || {}; const sam = d.samprapti || {}; const care = d.care_protocol || {};
  const mon = d.monitoring || {}; const ap = final && final.approval;
  const root = h('article', { class: 'dossier' });
  root.append(h('header', { class: 'dossier-head' },
    h('div', {}, h('div', { class: 'eyebrow' }, 'Integrative Health Report'), h('h2', {}, d.title || 'Your Ayurvedic wellness dossier'),
      h('div', { class: 'small muted' }, `Dossier ${String((final && final.dossier_id) || '').slice(0, 8)} · ${fmtTime(final && final.created_at)}`)),
    ap && h('div', { class: `stamp stamp-${ap.status || 'pending'}` }, ap.status === 'approved' ? '✔ ' : '', ap.status === 'approved' ? `Approved by ${ap.clinician_name || 'clinician'}`
      : ap.status === 'revised' ? 'Revised by clinician' : ap.status === 'rejected' ? 'Rejected' : 'Pending clinician sign-off',
    ap.decided_at && h('small', {}, fmtTime(ap.decided_at))),
    showDownloads && consultId && downloadBar(consultId)));
  if (ap && ap.clinician_note) root.append(h('blockquote', { class: 'clin-note' }, h('strong', {}, 'Clinician note: '), ap.clinician_note));

  root.append(sec('01', 'Patient Snapshot', h('dl', { class: 'kvgrid' },
    kv('Chief complaint', snap.chief_complaint), kv('Duration', snap.duration), kv('Agni', snap.agni_status), kv('Ama indicators', snap.ama_indicators),
    kv('Sleep & stress', snap.sleep_stress), kv('Medications', arr(snap.medications)), kv('Allergies', arr(snap.allergies)), kv('Pregnancy', snap.pregnancy_status))));

  root.append(sec('02', 'Samprapti — how the imbalance arose',
    h('div', { class: 'dosha-card' }, h('div', { class: 'dosha-head' }, h('span', {}, 'Prakriti: ', h('strong', {}, sam.prakriti || '—')), h('span', {}, 'Vikriti: ', h('strong', {}, sam.vikriti || '—'))),
      bar('Prakriti', sam.prakriti_balance), bar('Vikriti', sam.vikriti_balance),
      h('div', { class: 'dosha-legend' }, ['vata', 'pitta', 'kapha'].map((k) => h('span', {}, h('i', { class: `dot dot-${k}` }), titleCase(k))))),
    sam.explanation && h('p', { class: 'prose' }, citeText(sam.explanation)),
    h('div', { class: 'three' },
      arr(sam.nidana).length ? h('div', {}, h('h4', {}, 'Nidana (causes)'), list(sam.nidana)) : null,
      arr(sam.dhatus_involved).length ? h('div', {}, h('h4', {}, 'Dhatus involved'), h('div', {}, arr(sam.dhatus_involved).map((x) => chip(x)))) : null,
      arr(sam.srotas_involved).length ? h('div', {}, h('h4', {}, 'Srotas involved'), h('div', {}, arr(sam.srotas_involved).map((x) => chip(x)))) : null)));

  const herbs = arr(care.herbs);
  root.append(sec('03', 'Care Protocol',
    herbs.length ? h('div', { class: 'herbs' }, herbs.map((x) => h('div', { class: 'herb-card' }, h('h4', {}, x.herb),
      h('dl', { class: 'herb-dl' }, kv('Form', x.form), kv('Dose', x.dose_guidance), kv('Anupana', x.anupana)),
      x.rationale && h('p', {}, citeText(x.rationale)), x.classical_basis && h('p', { class: 'small muted' }, 'Classical basis: ', citeText(x.classical_basis)))))
      : h('p', { class: 'muted' }, 'No herbs are recommended in this protocol — lifestyle guidance only.'),
    h('div', { class: 'two' }, h('div', { class: 'pathya' }, h('h4', {}, '✔ Pathya — favour'), list(care.pathya)), h('div', { class: 'apathya' }, h('h4', {}, '✖ Apathya — avoid'), list(care.apathya))),
    h('div', { class: 'two' }, arr(care.dinacharya).length ? h('div', {}, h('h4', {}, 'Dinacharya — daily rhythm'), list(care.dinacharya)) : null,
      arr(care.gentle_yoga).length ? h('div', {}, h('h4', {}, 'Gentle yoga'), list(care.gentle_yoga)) : null),
    care.meal_timing && h('p', {}, h('strong', {}, 'Meal timing: '), citeText(care.meal_timing))));

  root.append(sec('04', 'Safety & Monitoring',
    d.safety_summary && h('p', { class: 'prose' }, citeText(d.safety_summary)),
    safetyMatrix(final && final.safety_audit),
    h('div', { class: 'stopbox', role: 'note' }, h('h4', {}, icon('alert'), 'Stop and consult a doctor if'), list(mon.stop_and_consult_if)),
    mon.follow_up && h('p', {}, h('strong', {}, 'Follow-up: '), citeText(mon.follow_up)),
    mon.do_not_stop_prescribed_medication && h('p', { class: 'callout callout-warn' }, icon('lock'), h('span', {}, typeof mon.do_not_stop_prescribed_medication === 'string' ? mon.do_not_stop_prescribed_medication : 'Do not stop any prescribed medication without your doctor’s advice.'))));

  if (arr(d.citations).length) root.append(sec('05', 'Citations', citationCards(d.citations)));
  root.append(h('footer', { class: 'disclaimer' }, d.disclaimer || 'Wellness education and clinician-supervised decision support — not a diagnosis. In an emergency call 112 / 108.'));
  return root;
}
export { card };
