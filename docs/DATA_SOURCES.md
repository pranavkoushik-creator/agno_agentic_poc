# Data sources, licences and what was rejected

> **Reproducible:** GitHub sources are pinned to exact commits and the PDFs are checksum-verified in `ayurvaidya/ingestion/fetch.py`; `python -m ayurvaidya.bootstrap` rebuilds identical data and index on any machine. Counts below are for those pinned revisions.

Every chunk stores `source`, `source_title`, `license`, `attribution` in Qdrant metadata; the UI (Knowledge → Corpus dashboard) shows this live. Machine-readable registry: [`ayurvaidya/ingestion/sources.py`](../ayurvaidya/ingestion/sources.py).

## Ingested

### `ayurveda_samhitas` — 8,293 chunks (mandatory metadata on every chunk: `source, sthana, chapter, topic`)
| Source | Chunks | Licence | Notes |
|---|---|---|---|
| Siddhanta Kosha (GitHub) | 162 | CC BY 4.0 | One chunk per principle. Real Devanagari shloka + `shloka_ref` parsed to text/sthana/chapter/verse. **Entries whose reference is only "(Classical Interpretation)" are flagged `verse_verified=false` and carry no shloka**, so the Scholar can never present them as a verse. |
| Amidha Herb Database (GitHub) | 360 | CC BY 4.0 | Rasa/Guna/Virya/Vipaka/Prabhava, Dosha effects per herb. |
| Age Ayurveda Nighantu (GitHub) | 3,343 (+409 safety) | CC BY 4.0 (carries Amidha + Digital Corpus of Sanskrit credit forward) | Herb + formulation monographs, split by section. "Safety / contraindication" sections are routed to the safety KB. Page URL kept in metadata. |
| Charaka Samhita Handbook Vol. I (via `mananjp/Charak_Samhita`) | 1,076 | **Unverified** — confirm before commercial use | Study notes tagged `Su1#41`-style; parsed into real `sthana / chapter / verse` metadata. |
| Sushruta Samhita, Bhishagratna 1907 (PDF) | 2,493 | Public domain | Segmented by the running page header (`Chap. IV / CHIKITSA STHANAM`), chapter numbers clamped per sthana. Covers Nidana, Sharira, Chikitsa, Kalpa and Uttara-Tantra. **The supplied PDFs contain no Sutrasthana volume.** |
| Ashtanga Hridaya Sutrasthana handbook (PDF) | 552 | Unverified | 30 chapters; Devanagari font-garbage stripped, English kept. |
| Ayurvedic Pharmacopoeia of India, Part I Vol. 1 (PDF) | 307 | Govt. of India publication | 54 herb monographs. |

### `herb_drug_safety` — 2,604 chunks
| Source | Chunks | Licence |
|---|---|---|
| HDIDataset annotated corpus (GitHub, `hdi_dataset_details/raw_annotations`) | 2,116 | GPL-3.0 (repo licence) — 94 PMC articles; sentence windows that contain a herb **and** a drug annotation. |
| Nighantu safety sections | 414 | CC BY 4.0 (metal-preparation notes flagged `heavy_metal=true`) |
| Curated rules (this project) | 74 | Project-authored — **engineering draft, needs Clinical Pharmacologist review** |

> The HDIDataset README's "11,131 sentences" refers to the full annotation effort; the repo's `ddi_ner.json` is a **drug–drug** (DDI) corpus. The herb–drug annotations live in `raw_annotations/*.jsonl` (12,055 sentences, 94 articles), which is what is ingested.

## Heavy-metal / Rasa-Shastra exclusion
Two layers ([`safety_filter.py`](../ayurvaidya/ingestion/safety_filter.py)): Nighantu taxonomy (`Mineral-Metal-Preparations`, `Rasa-Shastra…`, `Bhasmas`, `Lohas`, `Pishtis`) and a lexical filter (bhasma, kajjali, parada/mercury, hartala, manahshila, arsenic, tamra, lauha …) applied to every chunk of every source. **175 chunks excluded** (Nighantu 136, Sushruta 26, Charaka 5, AH 4, API 4); the audit file `data/processed/excluded_audit.jsonl` lists each with the matched term. The filter is deliberately conservative (some benign passages that merely mention e.g. realgar in a plaster are lost). It applies only to the *recommendation* KB; safety notes about these preparations stay in `herb_drug_safety` so the Pharmacologist can warn a patient who already takes one.

## Evaluated and deliberately NOT ingested
| Candidate | Why |
|---|---|
| `bigbio/ddi_corpus` (HF) | CC BY-NC 4.0 (non-commercial); uses a loader script modern `datasets` refuses; drug–drug not herb–drug. |
| DDInter | CC BY-NC-SA 4.0 — incompatible with a market-ready product. |
| `Macromrit/ayur-qa-shuffled-split` (HF) | No declared licence; sampled rows include off-topic content. Poor grounding material. |
| `vaishnavi0901/unsloth-adpt-charak1-dataset` (HF) | Private/gated — not accessible. |
| P. V. Sharma Charaka (archive.org) | OCR text layer is Sanskrit-only (zero English words); full OCR of a 257 MB scan out of scope. |
| AyurProject `ayurveda_docs_final.jsonl` | Derived from copyrighted publisher editions; licence unclear. |
| Kaggle | No suitable, openly licensed Ayurveda herb/interaction dataset found in the searches done; none ingested. Worth a manual look with a Kaggle login. |

## Known gaps to close before any pilot
* Sushruta Sutrasthana and the full Charaka/AH texts (only a handbook and a Sutrasthana handbook are present).
* A licensed, clinically curated herb–drug interaction source (e.g. via a pharmacology partner) to replace the engineering-draft rules.
* Licence confirmation for the two "unverified" books.
