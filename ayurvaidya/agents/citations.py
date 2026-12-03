"""Citation guard + audit enforcement applied to every model-drafted dossier.

Prompts ask the model to behave; this module *guarantees* it:

* every citation is rebuilt from the retrieval registry (the model's own sthana /
  chapter / verse / shloka values are discarded);
* citation markers [S#]/[E#] that were never retrieved are deleted;
* any Devanagari text that does not appear verbatim in a retrieved passage is removed;
* herbs the deterministic audit withheld are stripped from the care protocol, and
  escalated herbs are labelled "pending clinician review".
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

from ayurvaidya.schemas import Citation, HealthDossier, SafetyAudit

_MARK = re.compile(r"\[\s*([SE]\d+)\s*\]")
_DEVANAGARI_RUN = re.compile(r"[ऀ-ॿ][ऀ-ॿ\s।॥‌‍]{5,}[ऀ-ॿ।॥]")


def _walk(obj: Any, fn) -> Any:
    """Apply ``fn`` to every string inside a nested dict/list structure."""
    if isinstance(obj, str):
        return fn(obj)
    if isinstance(obj, list):
        return [_walk(x, fn) for x in obj]
    if isinstance(obj, dict):
        return {k: _walk(v, fn) for k, v in obj.items()}
    return obj


def _norm_dev(s: str) -> str:
    return re.sub(r"[\s।॥‌‍]+", "", s)


def apply_guards(
    dossier: HealthDossier, registry: Dict[str, Dict[str, Any]], audit: SafetyAudit
) -> Tuple[HealthDossier, List[str]]:
    notes: List[str] = []
    data = dossier.model_dump()

    corpus_dev = _norm_dev(" ".join(v["content"] + " " + str(v["meta"].get("shloka", "")) for v in registry.values()))

    # 1. strip Devanagari that is not verbatim from retrieval (fabricated shlokas)
    def clean(s: str) -> str:
        def repl(m: re.Match) -> str:
            if _norm_dev(m.group(0)) in corpus_dev:
                return m.group(0)
            notes.append("Removed unverified Sanskrit text")
            return "[unverified Sanskrit removed]"

        return _DEVANAGARI_RUN.sub(repl, s)

    data["citations"] = []  # rebuilt below
    data = _walk(data, clean)

    # 2. drop markers that were never retrieved; collect the valid ones in order of appearance
    used: List[str] = []

    def markers(s: str) -> str:
        def repl(m: re.Match) -> str:
            rid = m.group(1)
            if rid not in registry:
                notes.append(f"Removed unretrieved citation marker [{rid}]")
                return ""
            if rid not in used:
                used.append(rid)
            return m.group(0)

        return _MARK.sub(repl, s)

    data = _walk(data, markers)

    # 3. enforce Gate-2 verdicts on the protocol
    keep, removed = [], []
    withheld = {h.lower() for h in audit.withheld_herbs}
    escalated = {h.lower() for h in audit.escalated_herbs}
    for h in data["care_protocol"]["herbs"]:
        name = h["herb"].lower()
        if any(w in name or name in w for w in withheld):
            removed.append(h["herb"])
            continue
        if any(e in name or name in e for e in escalated):
            h["rationale"] = "⚠ Pending clinician review (safety escalation). " + h["rationale"]
        keep.append(h)
    data["care_protocol"]["herbs"] = keep
    if removed:
        notes.append(f"Withheld by Gate 2 and removed from protocol: {', '.join(removed)}")

    # 4. rebuild citations from the registry only
    cites: List[Citation] = []
    for rid in used:
        meta = registry[rid]["meta"]
        cites.append(
            Citation(
                ref_id=rid,
                source=str(meta.get("text") or meta.get("source_title") or meta.get("source") or ""),
                sthana=str(meta.get("sthana") or ""),
                chapter=str(meta.get("chapter") or ""),
                verse=str(meta.get("verse") or meta.get("verse_refs") or ""),
                topic=str(meta.get("topic") or registry[rid]["name"]),
                shloka=str(meta.get("shloka") or ""),
                verified=True,
            )
        )
    data["citations"] = [c.model_dump() for c in cites]
    return HealthDossier.model_validate(data), notes
