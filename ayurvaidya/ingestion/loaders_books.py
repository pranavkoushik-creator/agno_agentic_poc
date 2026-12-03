"""Loaders for full-text classical books (PDF text layers).

Each book has its own structure, so each gets a purpose-built segmenter that
preserves *citation metadata* (sthana / chapter / verse) — this is what lets the
Samhita Scholar cite real passages instead of inventing shlokas.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import List

import pymupdf

from ayurvaidya.config import RAW_DIR
from ayurvaidya.ingestion import safety_filter as sf
from ayurvaidya.ingestion.common import (
    Record,
    ascii_clean,
    chunk_text,
    collapse_ws,
    looks_like_english,
    roman_to_int,
)

_cache: dict[str, List[str]] = {}


def read_pages(path: Path) -> List[str]:
    key = str(path)
    if key not in _cache:
        with pymupdf.open(path) as d:
            _cache[key] = [p.get_text() for p in d]
    return _cache[key]


def _emit(source: str, rec: Record, out: List[Record], min_stop: float = 0.10) -> None:
    """Quality + safety gate shared by all book loaders."""
    if not looks_like_english(rec.content, min_stop=min_stop):
        return
    dec = sf.check_text(rec.content)
    if dec.excluded:
        sf.audit.add(source, rec.name, dec, rec.content)
        return
    out.append(rec)


# ============================================================ Charaka handbook
_SU = {
    "Su": "Sutrasthana", "Ni": "Nidanasthana", "Vi": "Vimanasthana", "Sa": "Sharirasthana",
    "In": "Indriyasthana", "Ci": "Chikitsasthana", "Ka": "Kalpasthana", "Si": "Siddhisthana",
}
_TAG = re.compile(r"\b(Su|Ni|Vi|Sa|In|Ci|Ka|Si)\s?(\d{1,2})\s?#\s?(\d{1,3}(?:\s*[-–]\s*\d{1,3})?)")
_NOISE_LINE = re.compile(r"^\s*(\+|-+all this paragraph|\d{1,3}|[-–•]+)\s*$", re.I)


def load_charaka() -> List[Record]:
    path = RAW_DIR / "charak_vaidya" / "charaka_samhita.pdf"
    text = "\n".join(read_pages(path))
    text = re.sub(r"\[[^\]]{0,300}\]", " ", text)  # editorial brackets
    text = "\n".join(l for l in text.split("\n") if not _NOISE_LINE.match(l))
    blocks: List[tuple[str, list[str]]] = []
    prev = 0
    for m in _TAG.finditer(text):
        seg = collapse_ws(text[prev : m.start()])
        prev = m.end()
        if len(seg) < 25:
            continue
        # consecutive tags (e.g. "Su1#41  Su1#42") belong to the same segment
        blocks.append((seg, [f"{m.group(1)}{m.group(2)}#{re.sub(r'\s', '', m.group(3))}"]))
    out: List[Record] = []
    cur_text: List[str] = []
    cur_refs: List[str] = []
    cur_key = None

    def flush():
        nonlocal cur_text, cur_refs, cur_key
        if not cur_text:
            return
        refs = list(dict.fromkeys(cur_refs))
        first = refs[0]
        code, rest = first[:2], first[2:]
        chap, verse = rest.split("#")
        topic = collapse_ws(cur_text[0])[:70]
        rec = Record(
            key=f"{first}:{len(out)}",
            name=f"Charaka {_SU[code]} {chap}",
            content=f"Charaka Samhita, {_SU[code]} chapter {chap} (verse refs {', '.join(refs)}): " + " ".join(cur_text),
            meta={
                "doc_type": "samhita_passage",
                "text": "Charaka Samhita",
                "sthana": _SU[code],
                "chapter": chap,
                "verse": verse,
                "verse_refs": ", ".join(refs),
                "topic": topic,
                "verse_verified": True,
            },
        )
        _emit("charaka_handbook", rec, out, min_stop=0.04)
        cur_text, cur_refs = [], []

    for seg, refs in blocks:
        key = (refs[0][:2], re.match(r"\w\w(\d+)", refs[0]).group(1))
        if cur_key and key != cur_key:
            flush()
        cur_key = key
        if sum(len(t) for t in cur_text) + len(seg) > 1000:
            flush()
        cur_text.append(seg)
        cur_refs += refs
    flush()
    return out


# ==================================================================== Sushruta
_ORDER = ["Sutrasthana", "Nidanasthana", "Sharirasthana", "Chikitsasthana", "Kalpasthana", "Uttaratantra"]
_STH_RX = re.compile(r"^(SUTRA|NIDANA|S?.?ARIRA|CHIKITSA|CHIKIT\w*|CIIIK\w*|KALPA|UTTARA)\W{0,3}(?:STH|STII|STM|TANT)\w*", re.I)
_CH_RX = re.compile(r"^CHAPTER\s*([IVXLCivxlc]{0,8}|\d{1,2})\.?\s*$")


def _sthana_key(line: str) -> str | None:
    m = _STH_RX.match(line.strip())
    if not m or len(line) > 40:
        return None
    w = m.group(1).upper()
    if w.startswith("SUTRA"):
        return "Sutrasthana"
    if w.startswith("NIDANA"):
        return "Nidanasthana"
    if "ARIRA" in w:
        return "Sharirasthana"
    if w.startswith(("CHIK", "CIII")):
        return "Chikitsasthana"
    if w.startswith("KALPA"):
        return "Kalpasthana"
    if w.startswith("UTTARA"):
        return "Uttaratantra"
    return None


_MAX_CH = {"Sutrasthana": 46, "Nidanasthana": 16, "Sharirasthana": 10, "Chikitsasthana": 40,
           "Kalpasthana": 8, "Uttaratantra": 66}
_OCR_ROMAN = str.maketrans({"t": "I", "l": "I", "1": "I", "i": "I", "v": "V", "x": "X", "|": "I"})
_PAGE_CHAP = re.compile(r"^\W{0,3}[CcDd]h[aeo]p\W{0,3}\s*([A-Za-z0-9|]{1,8})\W{0,3}\]?\s*$")


def _page_roman(tok: str) -> int | None:
    t = tok.translate(_OCR_ROMAN).upper()
    return roman_to_int(t) if t and all(c in "IVXLC" for c in t) else None


def load_sushruta() -> List[Record]:
    """Segment by the running page header (``[Chap. IV.]`` + ``CHIKITSA STHANAM.``).

    The in-text ``CHAPTER`` headings are OCR-noisy; the per-page running header is
    far more reliable, and pages without a readable header inherit the previous one.
    """
    pages = read_pages(RAW_DIR / "pdf" / "sushruta.pdf")
    mirror = RAW_DIR / "pdf" / "sushruta_mirror.pdf"  # holds the Uttara-Tantra volume
    if mirror.exists():
        pages = pages + read_pages(mirror)
    groups: list[tuple[str, int, list[str]]] = []
    sthana, chap = None, 0
    for page in pages:
        lines = [l.strip() for l in page.split("\n") if l.strip()]
        head, body_start = lines[:4], 0
        for i, l in enumerate(head):
            sk = _sthana_key(l)
            m = _PAGE_CHAP.match(l)
            if sk:
                if sk != sthana:
                    chap = 0
                sthana, body_start = sk, max(body_start, i + 1)
            if m:
                n = _page_roman(m.group(1))
                if n and n <= _MAX_CH.get(sthana or "", 0):  # ignore OCR-misread numbers
                    chap = n
                body_start = max(body_start, i + 1)
        if sthana is None:
            continue  # front matter / contents before the first sthana header
        body = [l for l in lines[body_start:] if not re.fullmatch(r"[\d\W]{1,6}", l)]
        if groups and groups[-1][0] == sthana and groups[-1][1] == chap:
            groups[-1][2].extend(body)
        else:
            groups.append((sthana, chap, list(body)))

    out: List[Record] = []
    for sth, ch, body_lines in groups:
        body = collapse_ws(ascii_clean(" ".join(body_lines)))
        if len(body) < 300:
            continue
        m = re.search(r"Now we shall (?:discourse|treat|describe|deal|discuss)\s+(?:on|of|about|with)?\s*(?:the\s+)?([^.;]{5,110})", body)
        topic = collapse_ws(m.group(1)) if m else f"{sth} chapter {ch}"
        for ci, chunk in enumerate(chunk_text(body, max_chars=1150)):
            rec = Record(
                key=f"{sth}/{ch}/{ci}/{len(out)}",
                name=f"Sushruta {sth} ch.{ch}",
                content=f"Sushruta Samhita, {sth}, chapter {ch} - {topic}. {chunk}",
                meta={
                    "doc_type": "samhita_passage", "text": "Sushruta Samhita", "sthana": sth,
                    "chapter": str(ch) if ch else "Unspecified", "topic": topic, "verse_verified": False,
                    "note": "English translation passage; no verse numbers",
                },
            )
            _emit("sushruta_bhishagratna", rec, out)
    return out


# ======================================================== Ashtanga Hridaya
def load_ashtanga_hridaya() -> List[Record]:
    text = "\n".join(read_pages(RAW_DIR / "pdf" / "ah_sutrasthan.pdf"))
    lines = []
    for raw in text.split("\n"):
        l = raw.strip()
        if re.match(r"^(Astanga Hridaya Sutrasthan|Page No\.?\s*\d+)\s*$", l, re.I):
            continue
        lines.append(l)
    heads = [(i, m) for i, l in enumerate(lines) if (m := re.match(r"^Chapter\s+(\d{1,2})\s*[:.\-]?\s*(.*)$", l))]
    # a chapter number appears in the contents list and again at the real heading: keep the longest span
    spans: dict[int, tuple[str, str]] = {}
    for k, (i, m) in enumerate(heads):
        j = heads[k + 1][0] if k + 1 < len(heads) else len(lines)
        n = int(m.group(1))
        body = "\n".join(lines[i + 1 : j])
        title = collapse_ws(ascii_clean(m.group(2)))
        if n not in spans or len(body) > len(spans[n][1]):
            spans[n] = (title, body)
    out: List[Record] = []
    for n in sorted(spans):
        title, body = spans[n]
        clean_lines = []
        for l in body.split("\n"):
            toks = [t for t in ascii_clean(l).split() if re.search(r"[A-Za-z]{2,}", t) and not re.search(r"[%&^~{}]", t)]
            if toks:
                clean_lines.append(" ".join(toks))
        clean = collapse_ws(" ".join(clean_lines))
        title = re.sub(r"\b(adhyaya|%|&)\b", "", title, flags=re.I).strip(" -–:,") or f"Chapter {n}"
        for ci, ch in enumerate(chunk_text(clean, max_chars=1150)):
            rec = Record(
                key=f"{n}/{ci}",
                name=f"Ashtanga Hridaya Sutrasthana ch.{n}",
                content=f"Ashtanga Hridaya, Sutrasthana, chapter {n} ({title}): {ch}",
                meta={
                    "doc_type": "samhita_passage", "text": "Ashtanga Hridaya", "sthana": "Sutrasthana",
                    "chapter": str(n), "topic": title, "verse_verified": False,
                    "note": "handbook paraphrase; verse numbers not preserved",
                },
            )
            _emit("ashtanga_hridaya_handbook", rec, out)
    return out


# ============================================================ API (Pharmacopoeia)
_API_HEAD = re.compile(r"^\s*(\d{1,3})\.\s+([A-Z][^\n(]{2,40})\(([A-Za-z]{2,5})\.?\)", re.M)
_LANG = {"Assamese", "Bengali", "English", "Gujrati", "Gujarati", "Hindi", "Kannada", "Kashmiri", "Malayalam",
         "Marathi", "Oriya", "Punjabi", "Tamil", "Telugu", "Urdu", "Arab", "Persian", "Sanskrit", ":"}
_PARTS = {"rt": "Root", "lf": "Leaf", "frt": "Fruit", "sd": "Seed", "bk": "Bark", "st": "Stem", "fl": "Flower",
          "rz": "Rhizome", "root": "Root", "gall": "Gall"}


def load_api() -> List[Record]:
    text = "\n".join(read_pages(RAW_DIR / "pdf" / "api_vol1.pdf"))
    heads = list(_API_HEAD.finditer(text))
    out: List[Record] = []
    for k, m in enumerate(heads):
        end = heads[k + 1].start() if k + 1 < len(heads) else len(text)
        body = text[m.end() : end]
        herb = collapse_ws(ascii_clean(m.group(2))).title()
        part = _PARTS.get(m.group(3).lower().rstrip("."), m.group(3))
        lines = [l for l in body.split("\n") if l.strip() not in _LANG and l.strip()]
        clean = collapse_ws(ascii_clean(" ".join(lines)))
        for ci, ch in enumerate(chunk_text(clean, max_chars=1300, min_chars=300)):
            rec = Record(
                key=f"{m.group(1)}/{ci}",
                name=f"API monograph: {herb} ({part})",
                content=f"Ayurvedic Pharmacopoeia of India, Part I Vol.1, monograph no. {m.group(1)} — {herb} ({part}): {ch}",
                meta={
                    "doc_type": "pharmacopoeia_monograph", "text": "Ayurvedic Pharmacopoeia of India",
                    "sthana": "Pharmacopoeia (API)", "chapter": f"Part I Vol.1 No.{m.group(1)}",
                    "topic": herb, "herb": herb, "part_used": part, "verse_verified": False,
                },
            )
            _emit("api_vol1", rec, out, min_stop=0.05)
    return out
