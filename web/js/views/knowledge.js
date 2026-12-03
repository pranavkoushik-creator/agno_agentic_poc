// Knowledge: Dual Hybrid RAG explorer + corpus dashboard.
import { h, clear, pill, chip, skeleton, emptyState, errorState, hbars, icon, card, arr, setBusy, titleCase, safeUrl, announce } from '../ui.js';
import { api } from '../api.js';

const EXAMPLES = ['ama and weak agni', 'Ecosprin turmeric bleeding', 'pitta aggravation causes', 'Thyronorm ashwagandha thyroid', 'madhura vipaka', 'ashwagandha pregnancy'];
const COLS = [
  { key: 'ayurveda_samhitas', title: 'Classical Ayurveda', sub: 'ayurveda_samhitas' },
  { key: 'herb_drug_safety', title: 'Herb–Drug Safety', sub: 'herb_drug_safety' },
];

function resultCard(r) {
  const m = r.meta || {}; const body = String(r.content || '');
  const long = body.length > 260;
  const txt = h('p', { class: `snippet ${long ? 'is-clamped' : ''}` }, body);
  const chips = [m.source && chip(m.source, 'chip-green'), m.sthana && chip(m.sthana), m.chapter && chip(`Ch. ${m.chapter}`), m.verse && chip(`v. ${m.verse}`),
    m.doc_type && chip(m.doc_type), m.severity && pill(m.severity, m.severity === 'major' ? 'danger' : m.severity === 'moderate' ? 'warn' : 'info'), m.herb && chip(m.herb), ...arr(m.drugs).slice(0, 3).map((d) => chip(d)),
    m.verse !== undefined || m.verse_verified !== undefined ? (m.verse_verified ? pill('✔ verse verified', 'ok') : pill('no verse #', 'neutral')) : null, m.license && chip(m.license, 'chip-muted')];
  return h('article', { class: 'res-card' }, h('h4', {}, r.name || m.source_title || 'Untitled passage'), txt,
    long && h('button', { class: 'link-btn', type: 'button', 'aria-expanded': 'false', onClick: (e) => { const c = txt.classList.toggle('is-clamped'); e.target.textContent = c ? 'Show more' : 'Show less'; e.target.setAttribute('aria-expanded', String(!c)); } }, 'Show more'),
    m.shloka && h('blockquote', { class: 'shloka', lang: 'sa' }, m.shloka), h('div', { class: 'chips' }, chips));
}

function explorer() {
  const q = h('input', { id: 'kq', type: 'search', placeholder: 'Ask the corpus — e.g. “ama and weak agni”', autocomplete: 'off' });
  const fSthana = h('input', { type: 'text', placeholder: 'sthana (e.g. Sutrasthana)', 'aria-label': 'Filter by sthana' });
  const fDoc = h('input', { type: 'text', placeholder: 'doc_type', 'aria-label': 'Filter by doc type' });
  const fSrc = h('input', { type: 'text', placeholder: 'source', 'aria-label': 'Filter by source' });
  const outs = COLS.map((c) => ({ ...c, lat: h('span', { class: 'chip chip-muted' }, '— ms'), body: h('div', { class: 'col-body' }, emptyState('Ready', 'Run a query to compare both collections.')) }));
  const btn = h('button', { class: 'btn btn-primary', type: 'submit' }, icon('search'), 'Search');
  async function run() {
    const query = q.value.trim(); if (!query) { q.focus(); return; }
    setBusy(btn, true); outs.forEach((o) => { clear(o.body); o.body.append(skeleton(4, true)); });
    const filters = {}; if (fSthana.value.trim()) filters.sthana = fSthana.value.trim(); if (fDoc.value.trim()) filters.doc_type = fDoc.value.trim(); if (fSrc.value.trim()) filters.source = fSrc.value.trim();
    await Promise.all(outs.map(async (o) => {
      try {
        const r = await api('/knowledge/search', { method: 'POST', body: { collection: o.key, query, k: 6, filters: o.key === 'ayurveda_samhitas' && Object.keys(filters).length ? filters : null } });
        clear(o.body); o.lat.textContent = `${Math.round(r.latency_ms)} ms`;
        if (!arr(r.results).length) o.body.append(emptyState('No matches', 'Try broader wording or remove filters.'));
        arr(r.results).forEach((x) => o.body.append(resultCard(x)));
      } catch (e) { clear(o.body); o.body.append(errorState(e.message)); }
    }));
    setBusy(btn, false); announce('Search complete');
  }
  const form = h('form', { class: 'kform', onSubmit: (e) => { e.preventDefault(); run(); } }, h('div', { class: 'ksearch' }, q, btn),
    h('div', { class: 'kfilters' }, h('span', { class: 'small muted' }, 'Classical filters:'), fSthana, fDoc, fSrc),
    h('div', { class: 'samples-row' }, EXAMPLES.map((x) => h('button', { type: 'button', class: 'btn btn-sample', onClick: () => { q.value = x; run(); } }, x))));
  return h('div', {}, form, h('div', { class: 'two-col' }, outs.map((o) => h('section', { class: 'card col' }, h('header', { class: 'col-h' }, h('div', {}, h('h3', {}, o.title), h('code', { class: 'small' }, o.sub)), o.lat), o.body))));
}

function sum(o) { return Object.values(o || {}).reduce((a, b) => a + (Number(b) || 0), 0); }

function dashboard(st) {
  const out = h('div', { class: 'dash' });
  const cols = Object.entries(st.collections || {});
  out.append(h('div', { class: 'stat-row' }, cols.map(([k, v]) => h('div', { class: 'stat' }, h('div', { class: 'stat-n' }, Number(v).toLocaleString()), h('div', { class: 'small muted' }, `chunks · ${k}`))),
    h('div', { class: 'stat' }, h('div', { class: 'stat-n' }, Object.keys(st.sources || {}).length), h('div', { class: 'small muted' }, 'licensed sources')),
    h('div', { class: 'stat' }, h('div', { class: 'stat-n' }, sum(st.excluded_by_safety_filter)), h('div', { class: 'small muted' }, 'excluded by safety filter'))));
  const bySrc = Object.values(st.by_source || {}).reduce((a, o) => { for (const [k, v] of Object.entries(o)) a[k] = (a[k] || 0) + v; return a; }, {});
  out.append(h('div', { class: 'two-col' },
    card('Chunks by source', Object.keys(bySrc).length ? hbars(Object.entries(bySrc).sort((a, b) => b[1] - a[1]).map(([k, v]) => [(st.sources[k] && st.sources[k].title) || k, v])) : h('p', { class: 'muted' }, 'No data.')),
    card('Chunks by sthana', Object.keys(st.by_sthana || {}).length ? hbars(Object.entries(st.by_sthana).sort((a, b) => b[1] - a[1]), { color: 'var(--saffron)' }) : h('p', { class: 'muted' }, 'No data.'))));
  const srcRows = Object.entries(st.sources || {});
  out.append(card('Sources & licences', h('div', { class: 'table-scroll' }, h('table', { class: 'tbl' }, h('thead', {}, h('tr', {}, ['Source', 'Collection', 'Licence', 'Attribution', 'Link'].map((t) => h('th', {}, t)))),
    h('tbody', {}, srcRows.map(([k, v]) => h('tr', {}, h('td', {}, h('strong', {}, v.title || k)), h('td', {}, v.collection), h('td', {}, chip(v.license || '—', 'chip-green')), h('td', { class: 'small' }, v.attribution || ''),
      h('td', {}, safeUrl(v.url) ? h('a', { href: v.url, target: '_blank', rel: 'noopener noreferrer' }, 'open ↗') : '—'))))))));
  out.append(card('Evaluated but NOT ingested', arr(st.rejected_sources).length ? h('ul', { class: 'bullets' }, arr(st.rejected_sources).map((r) => h('li', {}, h('strong', {}, r.name), ' — ', r.reason))) : h('p', { class: 'muted' }, 'None.'), '', 'Rigour: sources we turned away, and why.'));
  const ex = arr(st.excluded_examples);
  out.append(card('Heavy-metal (Rasa Shastra) exclusion audit', [
    h('div', { class: 'chips' }, Object.entries(st.excluded_by_safety_filter || {}).map(([k, v]) => chip(`${k}: ${v}`, 'chip-red'))),
    ex.length ? h('div', { class: 'table-scroll' }, h('table', { class: 'tbl' }, h('thead', {}, h('tr', {}, ['Source', 'Passage', 'Reason', 'Matched term'].map((t) => h('th', {}, t)))),
      h('tbody', {}, ex.map((e) => h('tr', {}, h('td', {}, e.source), h('td', {}, h('strong', {}, e.name), e.snippet && h('div', { class: 'small muted' }, e.snippet)), h('td', {}, e.reason), h('td', {}, chip(e.matched || '—', 'chip-red'))))))) : h('p', { class: 'muted' }, 'No exclusion examples recorded.')],
  '', 'Passages mentioning mercury, lead, arsenic or other metallic preparations are kept out of the retrievable corpus.'));
  return out;
}

export default function view(root) {
  clear(root);
  const dash = h('div', {}, skeleton(5, true));
  root.append(h('div', { class: 'container wide' }, h('div', { class: 'page-h' }, h('h1', {}, 'Knowledge'), h('p', { class: 'muted' }, 'Dual Hybrid RAG — classical Samhita text and the herb–drug safety base, searched side-by-side (dense + keyword).')),
    explorer(), h('h2', { class: 'section-h' }, 'Corpus dashboard'), dash));
  api('/knowledge/stats', { silent: true }).then((st) => { clear(dash); dash.append(dashboard(st)); }).catch((e) => { clear(dash); dash.append(errorState(e.message)); });
}
