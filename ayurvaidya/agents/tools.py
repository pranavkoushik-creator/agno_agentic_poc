"""Agno tools: isolated retrieval over the two knowledge bases + the deterministic safety audit.

Every retrieval registers its results in ``session_state['retrieved']`` under a short
reference id (``S1``… for classical texts, ``E1``… for safety evidence). The drafting
agent may cite *only* those ids, and the citation guard (``agents/citations.py``) later
verifies every citation and every Sanskrit shloka against this registry — that is how
"zero fabricated shlokas" is enforced mechanically rather than by prompt alone.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from agno.run import RunContext
from agno.tools import tool

from ayurvaidya.case import case_for
from ayurvaidya.knowledge.stores import safety_kb, samhitas_kb
from ayurvaidya.safety.audit import audit_herbs
from ayurvaidya.schemas import PatientIntake

MAX_SNIPPET = 900


def _registry(rc: RunContext) -> Dict[str, Dict[str, Any]]:
    return case_for(rc).setdefault("retrieved", {})


def _register(rc: RunContext, prefix: str, doc: Any) -> str:
    reg = _registry(rc)
    # re-use the id if the same chunk was already retrieved in this consultation
    for rid, entry in reg.items():
        if rid.startswith(prefix) and entry["name"] == doc.name and entry["content"] == doc.content:
            return rid
    n = sum(1 for k in reg if k.startswith(prefix)) + 1
    rid = f"{prefix}{n}"
    reg[rid] = {"name": doc.name, "content": doc.content, "meta": dict(doc.meta_data or {})}
    return rid


def _fmt_samhita(rid: str, d: Any) -> str:
    m = d.meta_data or {}
    loc = " · ".join(x for x in [m.get("text") or m.get("source_title"), m.get("sthana"), f"ch. {m['chapter']}" if m.get("chapter") not in (None, "Unspecified") else "", f"verse {m['verse']}" if m.get("verse") else ""] if x)
    flag = "verse-verified" if m.get("verse_verified") else "passage (no verse number)"
    out = f"[{rid}] {loc} | topic: {m.get('topic','')} | {flag}\n{d.content[:MAX_SNIPPET]}"
    if m.get("shloka"):
        out += f"\nSHLOKA (verbatim, quote only this): {m['shloka']}"
    return out


@tool(
    name="search_classical_texts",
    description=(
        "Hybrid search (semantic + keyword) over the CLASSICAL AYURVEDA knowledge base: Charaka, Sushruta, "
        "Ashtanga Hridaya, API monographs, Siddhanta Kosha principles, herb profiles (Rasa/Guna/Virya/Vipaka). "
        "Use for Dosha, Agni, Ama, Samprapti, Nidana, Dhatu, Srotas, Pathya-Apathya, herb properties. "
        "Returns passages tagged [S#]; cite ONLY these ids. Optional filter by sthana (e.g. 'Sutrasthana') "
        "or doc_type ('principle', 'herb_profile', 'samhita_passage', 'pharmacopoeia_monograph')."
    ),
)
def search_classical_texts(run_context: RunContext, query: str, sthana: str = "", doc_type: str = "") -> str:
    filters: Dict[str, Any] = {}
    if sthana:
        filters["sthana"] = sthana
    if doc_type:
        filters["doc_type"] = doc_type
    docs = samhitas_kb().search(query, max_results=6, filters=filters or None)
    if not docs:
        return "No matching classical passages found. Do NOT invent a citation; say the knowledge base has no support."
    return "\n\n".join(_fmt_samhita(_register(run_context, "S", d), d) for d in docs)


@tool(
    name="search_safety_evidence",
    description=(
        "Hybrid search over the HERB-DRUG SAFETY knowledge base: curated interaction rules, contraindications, "
        "published herb-drug interaction literature, herb safety notes. Brand names resolve via keyword match. "
        "Returns evidence tagged [E#]; cite ONLY these ids. Use the drug's generic AND brand name in the query."
    ),
)
def search_safety_evidence(run_context: RunContext, query: str, herb: str = "") -> str:
    q = f"{herb} {query}".strip()
    docs = safety_kb().search(q, max_results=6)
    if not docs:
        return "No evidence found in the safety knowledge base. Treat any interaction as UNRESOLVED and escalate."
    out = []
    for d in docs:
        rid = _register(run_context, "E", d)
        m = d.meta_data or {}
        tag = m.get("doc_type", "")
        sev = f" | severity: {m['severity']}" if m.get("severity") else ""
        out.append(f"[{rid}] {tag}{sev} | herbs: {m.get('herbs') or m.get('herb','')} | drugs: {m.get('drugs') or m.get('drug_classes','')}\n{d.content[:MAX_SNIPPET]}")
    return "\n\n".join(out)


@tool(
    name="check_herb_safety",
    description=(
        "Run the DETERMINISTIC Gate-2 safety audit for the current patient against a list of candidate herbs. "
        "It checks active medications (brand names resolved), allergies, pregnancy, conditions and the "
        "heavy-metal exclusion. Returns a verdict per herb (withhold / escalate / monitor / clear). "
        "You MUST call this before commenting on herb safety, and you may NOT override its verdicts."
    ),
)
def check_herb_safety(run_context: RunContext, herbs: List[str]) -> str:
    state = case_for(run_context)
    raw = state.get("intake")
    if not raw:
        return "ERROR: no patient intake in session; cannot audit. Escalate to clinician."
    audit = audit_herbs(herbs, PatientIntake.model_validate(raw))
    state["safety_audit"] = audit.model_dump()
    lines = [f"withheld={audit.withheld_herbs} escalated={audit.escalated_herbs} allowed={audit.allowed_herbs} unresolved_meds={audit.unresolved_medications}"]
    for r in audit.rows:
        lines.append(f"- {r.herb} | {r.action.upper()} | {r.severity} | {r.check} | {r.rule_id}: {r.finding}")
    return "\n".join(lines)


def dump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, default=str)
