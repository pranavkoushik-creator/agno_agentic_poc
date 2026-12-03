"""Shared ingestion utilities: records, chunking, text cleaning, upsert."""
from __future__ import annotations

import re
import unicodedata
import uuid
from dataclasses import dataclass, field
from typing import Iterable, List

from agno.knowledge.document import Document

from ayurvaidya.config import COLLECTION_SAMHITAS
from ayurvaidya.ingestion.sources import SOURCES
from ayurvaidya.knowledge.stores import get_embedder, get_knowledge

_NS = uuid.UUID("6f1d2b1e-3c77-4c54-9a53-5a5d0f2f0a11")

REQUIRED_SAMHITA_META = ("source", "sthana", "chapter", "topic")


@dataclass
class Record:
    key: str  # stable identity within a source
    name: str
    content: str
    meta: dict = field(default_factory=dict)


# ---------------------------------------------------------------- text helpers
_STOP = set("the of and to in is are a an with for by as be that this which or from on it at".split())


def ascii_clean(text: str) -> str:
    """Strip control chars and non-Latin garbage, keep IAST-ish diacritics folded to ASCII."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if c == "\n" or c == "\t" or (c.isascii() and (c.isprintable())))
    return text


def collapse_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def strip_md(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)  # [t](url) -> t
    text = re.sub(r"[*_`]{1,3}", "", text)
    text = re.sub(r"^\s*\|?[-: |]+\|?\s*$", "", text, flags=re.M)  # table rules
    text = re.sub(r"\|", " | ", text)
    return text


def english_ratio(text: str) -> float:
    words = re.findall(r"[A-Za-z]+", text.lower())
    if len(words) < 8:
        return 0.0
    return sum(w in _STOP for w in words) / len(words)


def looks_like_english(text: str, min_stop: float = 0.12, min_alpha: float = 0.72) -> bool:
    body = re.sub(r"\s", "", text)
    if not body:
        return False
    alpha = sum(c.isalpha() for c in body) / len(body)
    return alpha >= min_alpha and english_ratio(text) >= min_stop


def sentences(text: str) -> List[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])", collapse_ws(text))
    return [p for p in parts if p]


def chunk_text(text: str, max_chars: int = 1100, min_chars: int = 250, overlap: int = 1) -> List[str]:
    """Sentence-aware chunking with a small sentence overlap for context continuity."""
    sents = sentences(text)
    chunks: List[str] = []
    cur: List[str] = []
    size = 0
    for s in sents:
        if size + len(s) > max_chars and cur:
            chunks.append(" ".join(cur))
            cur = cur[-overlap:] if overlap else []
            size = sum(len(x) for x in cur)
        cur.append(s)
        size += len(s) + 1
    if cur:
        tail = " ".join(cur)
        if chunks and len(tail) < min_chars:
            chunks[-1] = chunks[-1] + " " + tail
        else:
            chunks.append(tail)
    return chunks


def roman_to_int(s: str) -> int | None:
    s = s.upper().strip(". ")
    vals = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
    if not s or any(c not in vals for c in s):
        return None
    total = 0
    for i, c in enumerate(s):
        v = vals[c]
        total += -v if i + 1 < len(s) and vals[s[i + 1]] > v else v
    return total


# ---------------------------------------------------------------- upsert
def _with_provenance(source: str, meta: dict) -> dict:
    info = SOURCES[source]
    out = {
        "source": source,
        "source_title": info["title"],
        "license": info["license"],
        "attribution": info["attribution"],
    }
    out.update({k: v for k, v in meta.items() if v is not None})
    return out


def to_documents(source: str, records: Iterable[Record], collection: str) -> List[Document]:
    docs: List[Document] = []
    for r in records:
        meta = _with_provenance(source, r.meta)
        if collection == COLLECTION_SAMHITAS:
            meta.setdefault("sthana", "Unspecified")
            meta.setdefault("chapter", "Unspecified")
            meta.setdefault("topic", r.name)
            missing = [k for k in REQUIRED_SAMHITA_META if not meta.get(k)]
            if missing:
                raise ValueError(f"{source}/{r.key}: missing mandatory metadata {missing}")
        docs.append(
            Document(
                id=str(uuid.uuid5(_NS, f"{collection}|{source}|{r.key}")),
                name=r.name,
                content=r.content,
                meta_data=meta,
            )
        )
    return docs


def upsert_source(collection: str, source: str, records: List[Record], batch: int = 256) -> int:
    """Replace everything previously ingested for ``source`` in ``collection`` (idempotent)."""
    if not records:
        return 0
    kb = get_knowledge(collection)
    vdb = kb.vector_db
    if not vdb.exists():
        vdb.create()
    docs = to_documents(source, records, collection)
    emb = get_embedder()
    # one batched ONNX pass; Agno's own insert path then hits the cache
    emb.prime([d.content for d in docs])
    vdb.upsert(content_hash=f"{collection}::{source}", documents=docs)
    emb.clear_cache()
    return len(docs)
