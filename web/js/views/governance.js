// Governance: tamper-evident audit trail + evals.
import { h, clear, pill, skeleton, emptyState, errorState, fmtTime, shortId, card, arr, ring, icon, kvTable, titleCase } from '../ui.js';
import { api, isClinician } from '../api.js';

function auditPanel(initialFilter) {
  const body = h('div', {}, skeleton(5)); const badge = h('div', { class: 'chain-badge' }, '…');
  const filter = h('input', { type: 'search', placeholder: 'Filter by consultation id', 'aria-label': 'Filter by consultation id', value: initialFilter || '' });
  let events = [];
  function paint() {
    clear(body);
    const f = filter.value.trim().toLowerCase();
    const rows = events.filter((e) => !f || String(e.consult_id || '').toLowerCase().includes(f)).sort((a, b) => b.seq - a.seq);
    if (!rows.length) { body.append(emptyState('No audit events', f ? 'No events match this filter.' : 'Events appear as consultations run.')); return; }
    body.append(h('div', { class: 'table-scroll' }, h('table', { class: 'tbl audit' }, h('thead', {}, h('tr', {}, ['#', 'Event', 'Actor', 'Consultation', 'Time', 'Hash', ''].map((t) => h('th', {}, t)))),
      h('tbody', {}, rows.flatMap((e) => {
        const det = h('tr', { class: 'payload-row', hidden: true }, h('td', { colspan: 7 }, h('pre', { class: 'json' }, JSON.stringify(e.payload, null, 2)), h('div', { class: 'small muted' }, 'prev ', h('code', {}, shortId(e.prev_hash)), ' → hash ', h('code', {}, e.hash))));
        const btn = h('button', { class: 'link-btn', 'aria-expanded': 'false', onClick: () => { det.hidden = !det.hidden; btn.setAttribute('aria-expanded', String(!det.hidden)); btn.textContent = det.hidden ? 'payload' : 'hide'; } }, 'payload');
        return [h('tr', {}, h('td', {}, e.seq), h('td', {}, pill(e.event, 'info')), h('td', {}, e.actor), h('td', {}, h('code', {}, shortId(e.consult_id))), h('td', { class: 'small' }, fmtTime(e.ts)), h('td', {}, h('code', {}, String(e.hash || '').slice(0, 10))), h('td', {}, btn)), det];
      })))));
  }
  filter.addEventListener('input', paint);
  async function load() {
    try {
      const r = await api('/audit', { query: { limit: 300 } }); events = arr(r.events);
      const ch = r.chain || {};
      clear(badge); badge.className = `chain-badge ${ch.ok ? 'ok' : 'bad'}`;
      badge.append(h('span', { class: 'chain-ico' }, ch.ok ? '✔' : '✖'), h('div', {}, h('strong', {}, ch.ok ? 'Hash chain intact' : 'Hash chain BROKEN'), h('div', { class: 'small' }, ch.ok ? `${ch.events} events · head ${String(ch.head || '').slice(0, 12)}` : `Broken at seq ${ch.broken_at_seq}`)));
      paint();
    } catch (e) { clear(body); body.append(errorState(e.message, load)); clear(badge); }
  }
  load();
  return card('Audit trail', [h('p', { class: 'muted' }, 'Every decision is appended to a SHA-256 hash chain. Editing any past row breaks every hash after it.'), h('div', { class: 'audit-bar' }, badge, filter), body]);
}

function passInfo(o, cases) {
  if (!o || typeof o !== 'object') return null;
  if (typeof o.pass_rate === 'number') return o.pass_rate > 1 ? o.pass_rate / 100 : o.pass_rate;
  if (typeof o.passed === 'number' && typeof o.total === 'number' && o.total) return o.passed / o.total;
  if (typeof o.accuracy === 'number') return o.accuracy > 1 ? o.accuracy / 100 : o.accuracy;
  if (cases && cases.length) return cases.filter((c) => c.passed).length / cases.length;
  return null;
}
function evalsPanel() {
  const body = h('div', {}, skeleton(4));
  api('/evals/latest', { silent: true }).then((r) => {
    clear(body);
    if (!r || !r.available) { body.append(emptyState('No evaluation run yet', 'Generate results from the command line, then refresh.', h('code', { class: 'cmd' }, 'python -m ayurvaidya.evals.run'))); return; }
    body.append(h('p', { class: 'small muted' }, `Generated ${fmtTime(r.generated_at)} · model ${r.model || '—'}`));
    const cases = arr(r.cases);
    const NAMES = { accuracy: 'Accuracy', reliability: 'Reliability', judge: 'Agent-as-judge', performance: 'Performance' };
    const grid = h('div', { class: 'suite-grid' });
    Object.entries(r.suites || {}).forEach(([k, v]) => {
      const mine = cases.filter((c) => String(c.category || '').toLowerCase().includes(k.toLowerCase()));
      const p = passInfo(v, mine); const rest = Object.fromEntries(Object.entries(v || {}).filter(([, x]) => x === null || typeof x !== 'object'));
      grid.append(h('div', { class: 'suite card' }, h('h4', {}, NAMES[k] || titleCase(k)), p !== null ? ring(p, { label: k }) : h('div', { class: 'muted small' }, 'n/a'), Object.keys(rest).length ? kvTable(rest) : null));
    });
    body.append(grid);
    if (r.summary && Object.keys(r.summary).length) body.append(h('h4', {}, 'Summary'), kvTable(r.summary));
    if (cases.length) {
      body.append(h('h4', {}, `Cases (${cases.filter((c) => c.passed).length}/${cases.length} passed)`), h('div', { class: 'table-scroll' }, h('table', { class: 'tbl' }, h('thead', {}, h('tr', {}, ['', 'Case', 'Category', 'Details'].map((t) => h('th', {}, t)))),
        h('tbody', {}, cases.map((c) => { const { id, name, category, passed, ...d } = c;
          return h('tr', {}, h('td', {}, c.passed ? h('span', { class: 'ok-ico', 'aria-label': 'passed' }, '✔') : h('span', { class: 'bad-ico', 'aria-label': 'failed' }, '✖')), h('td', {}, h('strong', {}, name || id), h('div', { class: 'small muted' }, id)), h('td', {}, category && pill(category, 'neutral')),
            h('td', { class: 'small' }, Object.keys(d).length ? h('code', {}, JSON.stringify(d).slice(0, 220)) : '')); })))));
    }
  }).catch((e) => { clear(body); body.append(errorState(e.message)); });
  return card('Evals', body);
}

export default function view(root, ctx) {
  clear(root);
  if (!isClinician()) { root.append(h('div', { class: 'container narrow' }, emptyState('Clinician or admin access required', 'Switch persona in the top-right to view governance data.'))); return; }
  root.append(h('div', { class: 'container wide' }, h('div', { class: 'page-h' }, h('h1', {}, 'Governance'), h('p', { class: 'muted' }, 'Tamper-evident audit trail and continuous evaluation.')),
    auditPanel(ctx.query.get('consult')), evalsPanel()));
}
