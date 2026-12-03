"""Dual Hybrid RAG stores on a local, embedded Qdrant.

Two strictly isolated collections (never queried together by one tool):

* ``ayurveda_samhitas`` – classical principles, Samprapti, Dosha/Agni, herb monographs
* ``herb_drug_safety``  – herb–drug interactions, contraindications, safety evidence

Built on Agno's ``Knowledge`` + ``Qdrant`` vector DB with ``SearchType.hybrid``
(dense FastEmbed vectors + BM25 sparse vectors fused with RRF).

Two engineering notes that matter in production:

1. Local (embedded) Qdrant takes an exclusive lock on its directory, so both
   collections share ONE ``QdrantClient``.
2. Agno's stock hybrid query applies metadata filters only to the *fusion*
   stage, which local Qdrant ignores (we verified: filters silently returned
   everything). ``FilteredHybridQdrant`` pushes the filter into each prefetch
   branch so domain/safety filters are real guarantees, not hints.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Dict, List, Optional

from agno.knowledge.embedder.fastembed import FastEmbedEmbedder
from agno.knowledge.knowledge import Knowledge
from agno.vectordb.qdrant import Qdrant
from agno.vectordb.search import SearchType
from qdrant_client import QdrantClient
from qdrant_client.http import models

from ayurvaidya.config import COLLECTION_SAFETY, COLLECTION_SAMHITAS, get_settings

_client_lock = threading.Lock()
_shared_client: Optional[QdrantClient] = None


def shared_client() -> QdrantClient:
    global _shared_client
    with _client_lock:
        if _shared_client is None:
            path = get_settings().qdrant_dir
            path.mkdir(parents=True, exist_ok=True)
            _shared_client = QdrantClient(path=str(path))
        return _shared_client


class FilteredHybridQdrant(Qdrant):
    """Qdrant whose hybrid search applies metadata filters inside both prefetch branches."""

    def _run_hybrid_search_sync(self, query, limit, formatted_filters):  # type: ignore[override]
        dense = self.embedder.get_embedding(query)
        sparse = next(iter(self.sparse_encoder.embed([query]))).as_object()
        # over-fetch inside each branch so RRF has candidates after filtering
        branch_limit = max(limit * 3, 20)
        return self.client.query_points(
            collection_name=self.collection,
            prefetch=[
                models.Prefetch(
                    query=models.SparseVector(**sparse),  # type: ignore[arg-type]
                    limit=branch_limit,
                    using=self.sparse_vector_name,
                    filter=formatted_filters,
                ),
                models.Prefetch(
                    query=dense,
                    limit=branch_limit,
                    using=self.dense_vector_name,
                    filter=formatted_filters,
                ),
            ],
            query=models.FusionQuery(fusion=self.hybrid_fusion_strategy),
            with_vectors=True,
            with_payload=True,
            limit=limit,
            query_filter=formatted_filters,
        ).points

    async def _run_hybrid_search_async(self, query, limit, formatted_filters):  # type: ignore[override]
        # Embedded Qdrant has no true async I/O; reuse the sync path.
        return self._run_hybrid_search_sync(query, limit, formatted_filters)


@dataclass
class PrimableFastEmbed(FastEmbedEmbedder):
    """FastEmbed with an optional batch-primed cache.

    Agno's ``insert`` embeds one document at a time. During ingestion we call
    ``prime(texts)`` first (one batched ONNX pass, ~10x faster) and Agno's own
    insert path then hits the cache. At query time the cache is empty and this
    behaves exactly like the stock embedder.
    """

    _cache: Dict[str, List[float]] = field(default_factory=dict, repr=False)

    def prime(self, texts: List[str], batch_size: int = 64) -> None:
        todo = [t for t in dict.fromkeys(texts) if t not in self._cache]
        for i in range(0, len(todo), batch_size):
            chunk = todo[i : i + batch_size]
            for t, v in zip(chunk, self.client.embed(chunk, batch_size=batch_size)):
                self._cache[t] = [float(x) for x in v]

    def clear_cache(self) -> None:
        self._cache.clear()

    def get_embedding(self, text: str) -> List[float]:  # type: ignore[override]
        hit = self._cache.get(text)
        return hit if hit is not None else super().get_embedding(text)


@lru_cache(maxsize=1)
def _embedder() -> PrimableFastEmbed:
    s = get_settings()
    return PrimableFastEmbed(id=s.embed_model, dimensions=s.embed_dims)


def get_embedder() -> PrimableFastEmbed:
    return _embedder()


def _vector_db(collection: str) -> FilteredHybridQdrant:
    vdb = FilteredHybridQdrant(
        collection=collection,
        embedder=_embedder(),
        search_type=SearchType.hybrid,
    )
    vdb._client = shared_client()  # share the embedded client (see module docstring)
    return vdb


@lru_cache(maxsize=None)
def get_knowledge(collection: str) -> Knowledge:
    s = get_settings()
    return Knowledge(
        name=collection,
        description=(
            "Classical Ayurvedic texts and monographs"
            if collection == COLLECTION_SAMHITAS
            else "Herb-drug interaction and clinical safety evidence"
        ),
        vector_db=_vector_db(collection),
        max_results=s.retrieval_top_k,
    )


def samhitas_kb() -> Knowledge:
    return get_knowledge(COLLECTION_SAMHITAS)


def safety_kb() -> Knowledge:
    return get_knowledge(COLLECTION_SAFETY)


def collection_stats() -> dict:
    out = {}
    c = shared_client()
    for name in (COLLECTION_SAMHITAS, COLLECTION_SAFETY):
        out[name] = c.count(name, exact=True).count if c.collection_exists(name) else 0
    return out


def facet_counts(collection: str, key: str, limit: int = 20000) -> dict[str, int]:
    """Count payload values for ``meta_data.<key>`` (used for ingestion reports and the UI)."""
    c = shared_client()
    counts: dict[str, int] = {}
    if not c.collection_exists(collection):
        return counts
    offset = None
    while True:
        pts, offset = c.scroll(collection, limit=1000, offset=offset, with_payload=["meta_data"], with_vectors=False)
        for p in pts:
            v = (p.payload or {}).get("meta_data", {}).get(key)
            if v is not None:
                counts[str(v)] = counts.get(str(v), 0) + 1
        if offset is None:
            break
    return counts


def search_docs(collection: str, query: str, k: int = 6, filters: Optional[dict] = None) -> List[dict]:
    """Thin helper returning plain dicts (name, content, meta) for API/UI/evals."""
    kb = get_knowledge(collection)
    docs = kb.search(query, max_results=k, filters=filters)
    return [{"name": d.name, "content": d.content, "meta": d.meta_data} for d in docs]
