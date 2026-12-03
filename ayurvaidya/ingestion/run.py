"""Ingestion CLI.

    python -m ayurvaidya.ingestion.run            # everything
    python -m ayurvaidya.ingestion.run --only siddhanta nighantu
    python -m ayurvaidya.ingestion.run --dry-run  # parse + report, no indexing
"""
from __future__ import annotations

import argparse
import json
import time
from collections import Counter

from ayurvaidya.config import COLLECTION_SAFETY, COLLECTION_SAMHITAS, PROCESSED_DIR
from ayurvaidya.ingestion import safety_filter as sf
from ayurvaidya.ingestion.common import Record, upsert_source
from ayurvaidya.ingestion.sources import REJECTED, SOURCES

STEPS = ["siddhanta", "amidha", "nighantu", "charaka", "sushruta", "ah", "api", "hdi", "curated"]


def _collect(step: str) -> list[tuple[str, str, list[Record]]]:
    """-> [(collection, source, records)]"""
    from ayurvaidya.ingestion import loaders_books as B
    from ayurvaidya.ingestion import loaders_structured as S

    if step == "siddhanta":
        return [(COLLECTION_SAMHITAS, "siddhanta_kosha", S.load_siddhanta())]
    if step == "amidha":
        return [(COLLECTION_SAMHITAS, "amidha_herb_db", S.load_amidha())]
    if step == "nighantu":
        sam, saf = S.load_nighantu()
        return [(COLLECTION_SAMHITAS, "nighantu", sam), (COLLECTION_SAFETY, "nighantu", saf)]
    if step == "charaka":
        return [(COLLECTION_SAMHITAS, "charaka_handbook", B.load_charaka())]
    if step == "sushruta":
        return [(COLLECTION_SAMHITAS, "sushruta_bhishagratna", B.load_sushruta())]
    if step == "ah":
        return [(COLLECTION_SAMHITAS, "ashtanga_hridaya_handbook", B.load_ashtanga_hridaya())]
    if step == "api":
        return [(COLLECTION_SAMHITAS, "api_vol1", B.load_api())]
    if step == "hdi":
        return [(COLLECTION_SAFETY, "hdi_corpus", S.load_hdi())]
    if step == "curated":
        return [(COLLECTION_SAFETY, "curated_hdi", S.load_curated_interactions())]
    raise SystemExit(f"unknown step {step}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", choices=STEPS)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    report: dict = {"steps": {}, "excluded_by_safety_filter": {}, "rejected_sources": REJECTED}
    t0 = time.time()
    for step in args.only or STEPS:
        t = time.time()
        for collection, source, records in _collect(step):
            if not args.dry_run:
                n = upsert_source(collection, source, records)
            else:
                n = len(records)
            report["steps"][f"{collection}:{source}"] = {
                "chunks": n,
                "license": SOURCES[source]["license"],
                "seconds": round(time.time() - t, 1),
            }
            if records:
                dt = Counter(r.meta.get("doc_type") for r in records)
                report["steps"][f"{collection}:{source}"]["doc_types"] = dict(dt)
            print(f"[{step:9s}] {collection:18s} <- {source:28s} {n:6d} chunks  ({time.time()-t:5.1f}s)")

    report["excluded_by_safety_filter"] = sf.audit.summary()
    if not args.only:
        sf.audit.flush()
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    (PROCESSED_DIR / "ingestion_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), "utf8")
    print(f"\nHeavy-metal filter exclusions: {report['excluded_by_safety_filter']}")
    if not args.dry_run:
        from ayurvaidya.knowledge.stores import collection_stats

        print("Collection sizes:", collection_stats())
    print(f"Done in {time.time()-t0:.0f}s. Report: {PROCESSED_DIR/'ingestion_report.json'}")


if __name__ == "__main__":
    main()
