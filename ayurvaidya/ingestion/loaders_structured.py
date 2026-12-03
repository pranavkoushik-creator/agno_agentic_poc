"""Loaders for structured / semi-structured datasets (no OCR needed)."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Tuple

import yaml

from ayurvaidya.config import CURATED_DIR, RAW_DIR
from ayurvaidya.ingestion import safety_filter as sf
from ayurvaidya.ingestion.common import Record, chunk_text, collapse_ws, strip_md

# ============================================================== Siddhanta Kosha
_REF_RX = re.compile(r"\(([^,()]+?),\s*([A-Za-z\-]+?(?:sthana|khanda|tantra))\s*(\d+)?(?:/([\d\-–, ]+))?\)", re.I)

_TEXT_CANON = {
    "ashtanga hrudayam": "Ashtanga Hridaya",
    "ashtanga hridaya": "Ashtanga Hridaya",
    "charaka samhita": "Charaka Samhita",
    "sushruta samhita": "Sushruta Samhita",
    "sharngadhara samhita": "Sharngadhara Samhita",
}


def load_siddhanta() -> List[Record]:
    data = json.loads((RAW_DIR / "siddhanta" / "Siddhanta-Kosha.json").read_text(encoding="utf8"))
    out: List[Record] = []
    for i, d in enumerate(data):
        ref = d.get("shloka_ref", "")
        m = _REF_RX.search(ref)
        text_name = _TEXT_CANON.get(m.group(1).strip().lower(), m.group(1).strip()) if m else None
        sthana = m.group(2).capitalize() if m else "Unspecified"
        chapter = m.group(3) if m and m.group(3) else "Unspecified"
        verse = (m.group(4) or "").strip() if m else ""
        verified = bool(m)  # only a parsable text+sthana reference counts as a verifiable citation
        name = d["name"]
        parts = [
            f"{name} — {d['category']}.",
            d.get("explanation", ""),
            f"Clinical importance: {d.get('clinical_importance', '')}",
            f"Classical reference: {ref}." if verified else "Classical reference: general doctrine (no single verse cited).",
        ]
        if verified and d.get("shloka"):
            parts.append(f"Shloka: {d['shloka']}")
        out.append(
            Record(
                key=f"{i}:{name}",
                name=name,
                content=collapse_ws(" ".join(p for p in parts if p)),
                meta={
                    "doc_type": "principle",
                    "text": text_name or "Classical Interpretation",
                    "sthana": sthana,
                    "chapter": chapter,
                    "verse": verse,
                    "topic": name,
                    "category": d["category"],
                    "shloka_ref": ref,
                    "shloka": d.get("shloka", "") if verified else "",
                    "verse_verified": verified,
                },
            )
        )
    return out


# ==================================================================== Nighantu
_FM_RX = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.S)
_SAFETY_SECTIONS = ("recent safety updates", "safety, contraindications and cautions", "safety")


def _parse_md(path: Path) -> Tuple[dict, str]:
    raw = path.read_text(encoding="utf8", errors="replace")
    m = _FM_RX.match(raw)
    if not m:
        return {}, raw
    try:
        fm = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError:
        fm = {}
    return fm, m.group(2)


def _split_sections(body: str) -> List[Tuple[str, str]]:
    parts = re.split(r"^##\s+(.+?)\s*$", body, flags=re.M)
    out = []
    # parts = [preamble, h1, t1, h2, t2, ...]
    for i in range(1, len(parts), 2):
        out.append((parts[i].strip(), parts[i + 1].strip()))
    return out


def load_nighantu() -> Tuple[List[Record], List[Record]]:
    """Returns (samhita_records, safety_records)."""
    root = RAW_DIR / "nighantu" / "content"
    sam: List[Record] = []
    saf: List[Record] = []
    for kind_dir in ("herb", "formulation", "reference"):
        for p in sorted((root / kind_dir).glob("*.md")):
            fm, body = _parse_md(p)
            title = str(fm.get("title") or p.stem)
            kind = str(fm.get("kind") or kind_dir)
            sub, grp = str(fm.get("subcategory", "")), str(fm.get("group", ""))
            tags = list(fm.get("tags") or [])
            tax = sf.check_taxonomy(sub, grp, tags)
            sections = _split_sections(body)
            head = f"{kind.capitalize()}: {title}"
            if fm.get("botanical"):
                head += f" ({fm['botanical']})"
            if fm.get("sanskrit"):
                head += f" — Sanskrit: {fm['sanskrit']}"
            base_meta = {
                "kind": kind,
                "herb": title,
                "botanical": str(fm.get("botanical") or ""),
                "family": str(fm.get("family") or ""),
                "category": str(fm.get("category") or ""),
                "subcategory": sub,
                "group": grp,
                "ayurvedic_category": str(fm.get("ayurvedicCategory") or ""),
                "page": f"https://nighantu.ageayurveda.com/{kind}/{p.stem}/",
            }

            if tax.excluded:
                sf.audit.add("nighantu", title, tax)
                # keep only safety narrative, flagged, for the Pharmacologist
                for sec, text in sections:
                    if sec.lower() in _SAFETY_SECTIONS:
                        txt = collapse_ws(strip_md(text))
                        if len(txt) > 60:
                            saf.append(
                                Record(
                                    key=f"{kind}/{p.stem}/{sec}",
                                    name=f"{title} — safety",
                                    content=f"{head}. SAFETY NOTE (heavy-metal / Rasa Shastra preparation): {txt}"[:2500],
                                    meta={**base_meta, "doc_type": "safety_note", "section": sec, "heavy_metal": True},
                                )
                            )
                continue

            answer = collapse_ws(str(fm.get("answer") or ""))
            if answer and not sf.check_text(answer).excluded:
                sam.append(
                    Record(
                        key=f"{kind}/{p.stem}/summary",
                        name=f"{title} — summary",
                        content=f"{head}. {answer}",
                        meta={**base_meta, "doc_type": "monograph_summary", "sthana": "Dravyaguna (Materia Medica)",
                              "chapter": grp or sub or kind, "topic": title, "section": "summary"},
                    )
                )
            for sec, text in sections:
                clean = collapse_ws(strip_md(text))
                if len(clean) < 80 or sec.lower().startswith("names and identification"):
                    continue
                is_safety = sec.lower() in _SAFETY_SECTIONS
                for ci, chunk in enumerate(chunk_text(clean, max_chars=1200)):
                    dec = sf.check_text(chunk)
                    if dec.excluded and not is_safety:
                        sf.audit.add("nighantu", f"{title}/{sec}", dec, chunk)
                        continue
                    rec_meta = {**base_meta, "section": sec, "topic": title}
                    if is_safety:
                        saf.append(
                            Record(
                                key=f"{kind}/{p.stem}/{sec}/{ci}",
                                name=f"{title} — {sec}",
                                content=f"{head}. {sec}: {chunk}",
                                meta={**rec_meta, "doc_type": "safety_note", "heavy_metal": bool(dec.excluded)},
                            )
                        )
                    else:
                        sam.append(
                            Record(
                                key=f"{kind}/{p.stem}/{sec}/{ci}",
                                name=f"{title} — {sec}",
                                content=f"{head}. {sec}: {chunk}",
                                meta={**rec_meta, "doc_type": f"{kind}_monograph",
                                      "sthana": "Dravyaguna (Materia Medica)" if kind != "reference" else "Reference",
                                      "chapter": grp or sub or kind},
                            )
                        )
    return sam, saf


# ====================================================================== Amidha
def load_amidha() -> List[Record]:
    data = json.loads((RAW_DIR / "amidha" / "herb.json").read_text(encoding="utf8"))
    out: List[Record] = []
    for d in data:
        name = d["name"]
        j = lambda k: ", ".join(d.get(k) or [])  # noqa: E731
        content = (
            f"Herb: {name} ({d.get('botanical_name','')}), family {d.get('family','')}; English: {d.get('english_name','')}. "
            f"Sanskrit synonyms: {j('sanskrit_synonyms')}. Parts used: {j('part_used')}. "
            f"Main indications: {j('main_indications')}. "
            f"Rasa: {j('rasa')}. Guna: {j('guna')}. Virya: {d.get('virya','')}. Vipaka: {d.get('vipaka','')}. "
            f"Prabhava/actions: {j('prabhav')}. Pacifies: {j('pacify')}. Aggravates: {j('aggravate')}. "
            f"Tridoshic: {'yes' if d.get('tridosha') else 'no'}. {d.get('preview','')}"
        )
        if (dec := sf.check_text(content)).excluded:
            sf.audit.add("amidha_herb_db", name, dec, content)
            continue
        out.append(
            Record(
                key=name,
                name=f"{name} ({d.get('botanical_name','')})",
                content=collapse_ws(content),
                meta={
                    "doc_type": "herb_profile",
                    "sthana": "Dravyaguna (Materia Medica)",
                    "chapter": d.get("family") or "Herbs",
                    "topic": name,
                    "herb": name,
                    "botanical": d.get("botanical_name", ""),
                    "rasa": j("rasa"),
                    "virya": d.get("virya", ""),
                    "vipaka": d.get("vipaka", ""),
                    "pacifies": j("pacify"),
                    "aggravates": j("aggravate"),
                    "page": d.get("link", ""),
                },
            )
        )
    return out


# ========================================================================== HDI
def load_hdi(window: int = 3, stride: int = 2) -> List[Record]:
    """Window consecutive annotated sentences per article; keep windows with a herb AND a drug."""
    files = sorted((RAW_DIR / "hdi" / "raw_annotations").glob("*.jsonl"))
    out: List[Record] = []
    for f in files:
        pmc = f.stem.split("_")[0]
        rows = []
        for line in f.read_text(encoding="utf8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
        rows.sort(key=lambda r: r["id"])
        for start in range(0, max(1, len(rows) - window + 1), stride):
            win = rows[start : start + window]
            herbs: Dict[str, int] = defaultdict(int)
            drugs: Dict[str, int] = defaultdict(int)
            pathologies: Dict[str, int] = defaultdict(int)
            for r in win:
                for s, e, lab in r.get("label", []):
                    span = r["text"][s:e].strip().lower()
                    if not span or len(span) > 60:
                        continue
                    if lab == "Herb name":
                        herbs[span] += 1
                    elif lab == "Drug":
                        drugs[span] += 1
                    elif lab == "Pathology":
                        pathologies[span] += 1
            if not herbs or not drugs:
                continue
            text = collapse_ws(" ".join(r["text"] for r in win))
            if len(text) < 120:
                continue
            first = win[0]["id"]
            out.append(
                Record(
                    key=f"{pmc}:{first}",
                    name=f"HDI evidence {pmc}",
                    content=f"Herb–drug interaction evidence (PMC article {pmc}): {text}",
                    meta={
                        "doc_type": "interaction_evidence",
                        "pmcid": pmc,
                        "pubmed_url": f"https://www.ncbi.nlm.nih.gov/pmc/articles/{pmc}/",
                        "herbs": ", ".join(sorted(herbs)),
                        "drugs": ", ".join(sorted(drugs)),
                        "pathologies": ", ".join(sorted(pathologies)),
                        "evidence_level": "annotated_literature",
                    },
                )
            )
    return out


# ================================================================== Curated HDI
def load_curated_interactions() -> List[Record]:
    path = CURATED_DIR / "herb_drug_interactions.yaml"
    if not path.exists():
        return []
    items = yaml.safe_load(path.read_text(encoding="utf8"))["interactions"]
    out: List[Record] = []
    for it in items:
        herbs = it["herbs"]
        classes = it.get("drug_classes", [])
        drugs = it.get("drugs", [])
        content = (
            f"Herb–drug interaction: {', '.join(herbs)} with {', '.join(classes + drugs) or 'n/a'}. "
            f"Severity: {it['severity']}. Evidence: {it['evidence']}. Mechanism/effect: {it['effect']} "
            f"Advice: {it['advice']}"
        )
        out.append(
            Record(
                key=it["id"],
                name=f"{herbs[0]} × {(classes + drugs or ['n/a'])[0]}",
                content=content,
                meta={
                    "doc_type": "curated_interaction",
                    "herbs": ", ".join(h.lower() for h in herbs),
                    "drugs": ", ".join(d.lower() for d in drugs),
                    "drug_classes": ", ".join(classes),
                    "severity": it["severity"],
                    "evidence_level": it["evidence"],
                    "rule_id": it["id"],
                },
            )
        )
    for it in yaml.safe_load(path.read_text(encoding="utf8")).get("conditions", []):
        out.append(
            Record(
                key=it["id"],
                name=f"{it['herb']} — {it['condition']}",
                content=f"Herb contraindication: {it['herb']} in {it['condition']}. Severity: {it['severity']}. {it['advice']}",
                meta={
                    "doc_type": "curated_contraindication",
                    "herbs": it["herb"].lower(),
                    "condition": it["condition"],
                    "severity": it["severity"],
                    "evidence_level": it["evidence"],
                    "rule_id": it["id"],
                },
            )
        )
    return out
