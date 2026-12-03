// Architecture: 5-layer diagram, three gates, Agno feature grid.
import { h, s, clear, card, arr, leaf } from '../ui.js';
import { session } from '../api.js';

const LAYERS = [
  ['1 · Frontend', ['Patient intake', 'Clinician console', 'Safety Lab', 'Knowledge explorer']],
  ['2 · AgentOS runtime', ['FastAPI + REST', 'RBAC / JWT', 'Tracing', 'Scheduler']],
  ['3 · Workflow & safety', ['Guardrails', 'Red-flag triage', 'Herb–drug audit', 'Human review']],
  ['4 · Vaidya Team + RAG', ['Samhita Scholar', 'Clinical Pharmacologist', 'Classical RAG', 'Safety RAG']],
  ['5 · Persistence & output', ['Sessions & memory', 'Approval record', 'Hash-chained audit', 'PDF / Markdown']],
];
const GATES = [['Gate 1', 'Red-Flag Triage', 'Deterministic emergency rules run before any model reasoning.'], ['Gate 2', 'Evidence & Herb–Drug Audit', 'Cited classical evidence plus interaction rules; unknowns escalate.'], ['Gate 3', 'Clinician Sign-off', 'Nothing is issued until a clinician approves, revises or rejects.']];

const BLURBS = [
  [/reasoning/i, 'ReasoningTools give the Samhita Scholar a think/analyse scratchpad so Samprapti reasoning is stepwise and inspectable.'],
  [/team/i, 'A coordinate-mode Team: Samhita Scholar and Clinical Pharmacologist work in parallel and a lead synthesises one brief.'],
  [/workflow|condition/i, 'Workflow with Condition steps routes emergencies away from the herb pipeline and pauses for missing intake.'],
  [/human|review|hitl|approval/i, 'HumanReview pauses the run at Gate 3 until a clinician approves, requests revision or rejects.'],
  [/knowledge|hybrid|rag/i, 'Hybrid knowledge (dense + keyword) over Samhita text and a herb–drug safety base, with licence metadata.'],
  [/guardrail/i, 'Guardrails block prompt-injection and unsafe asks at intake, before any agent sees the text.'],
  [/structured|output|schema/i, 'Structured output: the dossier is a typed schema, so every section and citation is machine-checkable.'],
  [/learning|memory/i, 'LearningMachine keeps consented longitudinal memory so follow-ups compare against previous visits.'],
  [/eval/i, 'Evals (accuracy, reliability, agent-as-judge, performance) run from the CLI and surface under Governance.'],
  [/agentos|rbac|trac|sched/i, 'AgentOS provides the runtime: RBAC roles, tracing of every run, and a scheduler for follow-up reminders.'],
  [/agent/i, 'Agents are single-purpose specialists (intake interviewer, drafter) with tight instructions and typed tools.'],
];
const blurb = (f) => (BLURBS.find(([re]) => re.test(f)) || [0, 'Used across the AyurVaidya pipeline.'])[1];

function diagram() {
  const W = 960; const rowH = 92; const H = LAYERS.length * rowH + 20;
  const svg = s('svg', { viewBox: `0 0 ${W} ${H}`, class: 'arch-svg', role: 'img', 'aria-label': 'Five-layer architecture: Frontend, AgentOS runtime, Workflow and safety, Vaidya Team with dual hybrid RAG, Persistence approval and output' });
  svg.append(s('defs', {}, s('marker', { id: 'arr', viewBox: '0 0 10 10', refX: 5, refY: 5, markerWidth: 7, markerHeight: 7, orient: 'auto' }, s('path', { d: 'M0 0L10 5L0 10z', fill: 'var(--ochre)' }))));
  LAYERS.forEach(([t, items], i) => {
    const y = 10 + i * rowH;
    svg.append(s('rect', { x: 6, y, width: W - 12, height: rowH - 16, rx: 16, class: `layer l${i}` }), s('text', { x: 28, y: y + 30, class: 'layer-t' }, t));
    items.forEach((it, j) => {
      const bw = 168; const x = 250 + j * (bw + 12);
      svg.append(s('rect', { x, y: y + 14, width: bw, height: 44, rx: 10, class: 'node' }), s('text', { x: x + bw / 2, y: y + 41, 'text-anchor': 'middle', class: 'node-t' }, it));
    });
    if (i < LAYERS.length - 1) svg.append(s('line', { x1: W / 2, y1: y + rowH - 16, x2: W / 2, y2: y + rowH - 1, stroke: 'var(--ochre)', 'stroke-width': 2.5, 'marker-end': 'url(#arr)' }));
  });
  return svg;
}

export default function view(root) {
  clear(root);
  const feats = arr(session.meta && session.meta.agno_features);
  root.append(h('div', { class: 'container wide' }, h('div', { class: 'page-h' }, h('h1', {}, 'Architecture'), h('p', { class: 'muted' }, 'Five layers, three safety gates, one rule: the model never has the last word.')),
    card('System layers', h('div', { class: 'arch-wrap' }, diagram())),
    h('div', { class: 'gates-row' }, GATES.map(([g, t, d], i) => h('div', { class: 'gate-card' }, h('span', { class: 'gate-n big' }, i + 1), h('div', {}, h('div', { class: 'eyebrow' }, g), h('h4', {}, t), h('p', { class: 'small muted' }, d))))),
    h('h2', { class: 'section-h' }, 'Agno features used'),
    feats.length ? h('div', { class: 'feat-grid' }, feats.map((f) => h('div', { class: 'feat' }, h('div', { class: 'feat-ico' }, leaf(18, 'var(--green)')), h('h4', {}, f), h('p', { class: 'small muted' }, blurb(f)))))
      : h('p', { class: 'muted' }, 'Feature list unavailable — /meta did not respond.')));
}
