"""Provenance registry: every ingested source, its licence and attribution.

Attribution travels with every chunk (``meta['source']``, ``meta['license']``,
``meta['attribution']``) so the UI can always show where a citation came from.
CC-BY upstream credit (Amidha, Digital Corpus of Sanskrit) must be carried forward.
"""
from __future__ import annotations

SOURCES: dict[str, dict] = {
    "siddhanta_kosha": {
        "title": "Siddhanta Kosha — 162 core Ayurvedic principles",
        "collection": "ayurveda_samhitas",
        "license": "CC BY 4.0",
        "attribution": "Siddhanta Kosha (sciencewithsaucee-sudo)",
        "url": "https://github.com/sciencewithsaucee-sudo/siddhanta-kosha",
    },
    "nighantu": {
        "title": "Age Ayurveda Nighantu — herb & formulation monographs",
        "collection": "ayurveda_samhitas + herb_drug_safety",
        "license": "CC BY 4.0",
        "attribution": (
            "Age Ayurveda Nighantu (https://nighantu.ageayurveda.com/); incorporates Amidha Ayurveda "
            "Herb Database (CC BY 4.0) and Digital Corpus of Sanskrit (O. Hellwig, CC BY 4.0)"
        ),
        "url": "https://github.com/Jairaj1234-dancer/nighantu",
    },
    "amidha_herb_db": {
        "title": "Amidha Ayurveda Herb Database — 360 herbs with Rasa/Guna/Virya/Vipaka",
        "collection": "ayurveda_samhitas",
        "license": "CC BY 4.0",
        "attribution": "Amidha Ayurveda Herb Database (https://www.amidhaayurveda.com)",
        "url": "https://github.com/sciencewithsaucee-sudo/herb-database",
    },
    "charaka_handbook": {
        "title": "Charaka Samhita Handbook on Ayurveda, Vol. I (verse-tagged study notes)",
        "collection": "ayurveda_samhitas",
        "license": "UNVERIFIED — confirm redistribution rights before commercial use",
        "attribution": "Charaka Samhita Handbook on Ayurveda (via mananjp/Charak_Samhita)",
        "url": "https://github.com/mananjp/Charak_Samhita",
    },
    "sushruta_bhishagratna": {
        "title": "Sushruta Samhita — K. K. L. Bhishagratna English translation (1907)",
        "collection": "ayurveda_samhitas",
        "license": "Public domain",
        "attribution": "Kaviraj Kunja Lal Bhishagratna (1907)",
        "url": "https://www.planetayurveda.com/ayurveda-ebooks/sushrutha-english-translation.pdf",
    },
    "ashtanga_hridaya_handbook": {
        "title": "Ashtanga Hridaya Sutrasthana Handbook",
        "collection": "ayurveda_samhitas",
        "license": "UNVERIFIED — confirm redistribution rights before commercial use",
        "attribution": "Astanga Hridaya Sutrasthan handbook (Planet Ayurveda e-books)",
        "url": "https://www.planetayurveda.com/ayurveda-ebooks/astanga-hridaya-sutrasthan-handbook.pdf",
    },
    "api_vol1": {
        "title": "Ayurvedic Pharmacopoeia of India, Part I, Vol. 1",
        "collection": "ayurveda_samhitas",
        "license": "Government of India publication (Ministry of AYUSH)",
        "attribution": "Ayurvedic Pharmacopoeia of India, Part I, Vol. 1 — Ministry of AYUSH",
        "url": "https://www.ayurveda.hu/archiv/api/API-Vol-1.pdf",
    },
    "hdi_corpus": {
        "title": "HDIDataset — pharmacist-annotated herb–drug interaction literature",
        "collection": "herb_drug_safety",
        "license": "GPL-3.0 (repository licence)",
        "attribution": "HDIDataset, ancnudde (annotated PubMed Central articles)",
        "url": "https://github.com/ancnudde/HDIDataset",
    },
    "curated_hdi": {
        "title": "AyurVaidya curated herb–drug interaction rules (needs pharmacologist sign-off)",
        "collection": "herb_drug_safety",
        "license": "Project-authored; synthesised from cited public literature",
        "attribution": "AyurVaidya engineering team — clinical review pending",
        "url": "",
    },
}

# Candidate sources evaluated and deliberately NOT ingested (documented for audit).
REJECTED: list[dict] = [
    {
        "name": "bigbio/ddi_corpus (HuggingFace)",
        "reason": "CC BY-NC 4.0 (non-commercial) and uses a dataset loading script that current "
        "`datasets` releases refuse to run. Drug–drug, not herb–drug.",
    },
    {
        "name": "DDInter (GitHub biothings/DDInter)",
        "reason": "CC BY-NC-SA 4.0 — incompatible with a market-ready product.",
    },
    {
        "name": "Macromrit/ayur-qa-shuffled-split (HuggingFace)",
        "reason": "No declared licence; sampled rows include off-topic content (e.g. asthma questionnaires). "
        "Unsuitable as grounding for citations.",
    },
    {
        "name": "vaishnavi0901/unsloth-adpt-charak1-dataset (HuggingFace)",
        "reason": "Not accessible without authentication (private/gated) at time of ingestion.",
    },
    {
        "name": "P. V. Sharma Charaka Samhita (archive.org)",
        "reason": "The OCR text layer contains no English (Sanskrit-only OCR); the 257 MB scan would need a "
        "full OCR pass. The verse-tagged Charaka handbook is used instead.",
    },
    {
        "name": "AyurProject ayurveda_docs_final.jsonl",
        "reason": "Derived from copyrighted publisher editions; licence unclear.",
    },
]
