"""Hard exclusion of heavy-metal Rasa Shastra preparations.

Non-negotiable safeguard from the proposal: *heavy-metal-containing preparations
are strictly excluded from automated recommendations*. We enforce it twice:

1. **Structural** – Nighantu front-matter taxonomy (``Mineral-Metal-Preparations``,
   ``Rasa-Shastra-Alchemical-Preparations``, ``Bhasmas``, ``Lohas-Iron-Preparations``…).
2. **Lexical** – any chunk from any source that names a metal/mineral preparation
   or heavy-metal compound is dropped before indexing into ``ayurveda_samhitas``.

Every exclusion is written to ``data/processed/excluded_audit.jsonl`` so a
clinical reviewer can inspect exactly what was removed and why.

Note: this filter applies to the *recommendation* knowledge base only. Safety
evidence about these preparations may still be indexed into ``herb_drug_safety``
(flagged ``heavy_metal=True``) so the Pharmacologist can warn a patient who
already takes one.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from ayurvaidya.config import PROCESSED_DIR

EXCLUDED_SUBCATEGORIES = {
    "mineral-metal-preparations",
    "rasa-shastra-alchemical-preparations",
}
EXCLUDED_GROUPS = {"bhasmas", "lohas-iron-preparations", "pishtis"}

# Strong lexical markers (case-insensitive, word-bounded).
_TERMS = [
    r"bhasma", r"bhasm[aā]s", r"kajjali", r"rasa\s*sindh?ura", r"ras\s*sindoor", r"makara?dhwaj[a]?",
    r"makaradhvaja", r"rasa\s*shastra", r"rasa\s*[sś][aā]stra", r"rasashastra", r"rasasastra",
    r"parada", r"p[aā]rad[aā]", r"mercury", r"mercuric", r"hingul", r"cinnabar", r"hart[aā]la",
    r"haritala", r"manah?shila", r"realgar", r"orpiment", r"arsenic", r"arsenious", r"sindura",
    r"naga\s*bhasma", r"vanga\s*bhasma", r"tamra", r"lead\s+(?:oxide|compound|poisoning|toxicity)",
    r"heavy\s+metals?", r"loha\s*bhasma", r"lauha", r"mandura", r"swarna\s*bhasma", r"rajata\s*bhasma",
    r"kupi\s*pakva", r"kupipakva", r"gandhaka\s*jaran", r"abhraka", r"shilajit\s*purif",
    r"calcined\s+(?:mica|copper|iron|zinc|lead|gold|silver)", r"incinerat(?:ed|ion)\s+(?:of\s+)?metals?",
    r"jarana", r"mrit\s*sanjivani\s*rasa", r"rasa\s*manikya", r"samirpannaga",
]
_RX = re.compile(r"(?<![A-Za-z])(?:" + "|".join(_TERMS) + r")(?![A-Za-z])", re.I)

AUDIT_PATH = PROCESSED_DIR / "excluded_audit.jsonl"


@dataclass
class Decision:
    excluded: bool
    reason: str = ""
    matched: str = ""


def check_taxonomy(subcategory: str = "", group: str = "", tags: Optional[list[str]] = None) -> Decision:
    sc, g = (subcategory or "").lower(), (group or "").lower()
    if sc in EXCLUDED_SUBCATEGORIES:
        return Decision(True, f"taxonomy:subcategory={subcategory}")
    if g in EXCLUDED_GROUPS:
        return Decision(True, f"taxonomy:group={group}")
    for t in tags or []:
        if t.lower() in {"bhasma", "rasa-shastra", "metallic", "heavy-metal"}:
            return Decision(True, f"taxonomy:tag={t}")
    return Decision(False)


def check_text(text: str) -> Decision:
    m = _RX.search(text or "")
    if m:
        return Decision(True, "lexical", m.group(0))
    return Decision(False)


class Audit:
    """Collects exclusions and flushes them to a JSONL file."""

    def __init__(self) -> None:
        self.rows: list[dict] = []

    def add(self, source: str, name: str, decision: Decision, snippet: str = "") -> None:
        self.rows.append(
            {
                "source": source,
                "name": name,
                "reason": decision.reason,
                "matched": decision.matched,
                "snippet": snippet[:200].replace("\n", " "),
            }
        )

    def flush(self) -> Path:
        AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
        with AUDIT_PATH.open("w", encoding="utf8") as f:
            for r in self.rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        return AUDIT_PATH

    def summary(self) -> dict:
        out: dict[str, int] = {}
        for r in self.rows:
            out[r["source"]] = out.get(r["source"], 0) + 1
        return out


audit = Audit()
