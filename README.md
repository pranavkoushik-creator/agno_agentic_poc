# AyurVaidya — Virtual Vaidya & Integrative Health Report OS

Safety-first Ayurvedic decision support, built **exclusively on Agno v3 / AgentOS** with a **local Qdrant** Dual Hybrid RAG.
Wellness education and clinician-supervised decision support — **not** a diagnosis, and not validated for real patients.

```
Patient intake ─▶ Guardrails ─▶ Gate 1 red-flag triage ─▶ Vaidya Team (coordinate) ─▶ Gate 2 herb–drug audit ─▶ Gate 3 clinician sign-off ─▶ Health Dossier
  (HITL pause           PII + injection   deterministic,         Samhita Scholar +              deterministic,                 HumanReview, audit        PDF / MD,
   for missing info)                      no LLM                 Clinical Pharmacologist        rule-cited                     chain, auto re-draft      follow-ups
                                                                 over 2 isolated Qdrant KBs
```

## Quick start (identical on any machine)

Requires **Python 3.11+** and git. Nothing machine-specific is committed: raw datasets and the vector index are
rebuilt from public sources by one command.

```bash
git clone https://github.com/pranavkoushik-creator/agno_agentic_poc.git && cd agno_agentic_poc
./setup.sh                 # macOS / Linux / Git-Bash       (Windows PowerShell: .\setup.ps1)
# edit .env  → choose the LLM (see below)
source .venv/bin/activate  # Windows: .venv\Scripts\Activate.ps1
python -m ayurvaidya.app   # AgentOS on http://127.0.0.1:7777/ui
```

`setup` creates a venv, installs pinned dependencies, creates `.env`, **downloads the datasets**
(`python -m ayurvaidya.ingestion.fetch`) and **builds the local Qdrant index** (one-off, ~20–30 min on CPU; embeddings run
locally, no key needed). Useful flags: `--skip-ingest` (build the index later), `--reindex`, `--model qwen2.5:3b` (also `ollama pull`).
Everything is idempotent — re-running only does the missing work.

**Choosing the LLM** (`.env`): `AYURVAIDYA_LLM_PROVIDER=openai|anthropic|gemini|ollama`, `AYURVAIDYA_LLM_MODEL=…`, plus the
provider's key (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY`). The default is a tiny local Ollama model so it runs
with no key; **use a hosted/frontier model for real dossiers and speed.**

* Web app **/ui** · REST docs `/api/docs` · AgentOS native API / Control Plane `/docs`
* Only **one process** may open the embedded Qdrant folder at a time (stop the server before re-ingesting or running evals).
* Tests: `python -m pytest tests -q` · Evals: `python -m ayurvaidya.evals.run [--llm --n 3]` · or `make test|eval|serve`
* Containers: `docker compose up` (mount the built `data/qdrant`; see `docker-compose.yml`).

## What is Agno-native here

| Agno v3 primitive | Where / why |
|---|---|
| `Knowledge` + `Qdrant` vector DB, `SearchType.hybrid` | [knowledge/stores.py](ayurvaidya/knowledge/stores.py): two isolated collections, dense (FastEmbed bge-small) + BM25 sparse, RRF fusion |
| `Agent` ×5, structured `output_schema` | Samhita Scholar, Clinical Pharmacologist, Herb Selector (`HerbProposal`), Dossier Drafter (`HealthDossier`), Follow-up Vaidya |
| `Team(mode="coordinate")` + `ReasoningTools` | Vaidya Team leader delegates to Scholar then Pharmacologist and reconciles in favour of safety |
| `Workflow` + `Condition` + `Step` | [workflows/consultation.py](ayurvaidya/workflows/consultation.py): 11-step deterministic pipeline; emergency `Condition` stops the wellness path |
| `HumanReview` (`requires_user_input`, `requires_output_review`, `OnReject.retry`) + `continue_run` | missing-info pause/resume; Gate 3 clinician sign-off; "revise" feeds clinician feedback into an automatic re-draft |
| Guardrails (`PIIDetectionGuardrail`, `PromptInjectionGuardrail`, `BaseGuardrail`) + `pre_hooks`/`post_hooks` | India-specific PII masking, injection defence, output policy (never stop meds, no cure claims) |
| `LearningMachine` (custom `UserProfile` schema, session context, decision log) | consent-governed longitudinal memory for the follow-up agent |
| `agno.eval`: `AccuracyEval`, `ReliabilityEval`, `AgentAsJudgeEval`, `PerformanceEval` | [evals/run.py](ayurvaidya/evals/run.py) |
| `AgentOS` (`base_app`, `Authorization`+RBAC roles, `user_isolation`, `tracing`, `scheduler`) + `ScheduleManager` | [app.py](ayurvaidya/app.py), weekly follow-up schedules |
| `SqliteDb` (swap for `PostgresDb`) | sessions, runs, memory, learnings, traces, schedules |
| Fallback-friendly provider-agnostic models | [llm.py](ayurvaidya/llm.py) |

## The three safety gates (non-negotiables from the proposal)

1. **Gate 1 – deterministic red-flag triage** ([safety/redflags.py](ayurvaidya/safety/redflags.py)): 15 clinician-editable rule families, negation-aware, India emergency numbers, crisis line. No LLM involved.
2. **Gate 2 – evidence & herb–drug audit** ([safety/audit.py](ayurvaidya/safety/audit.py)): Indian brand → generic → class resolution (with typo tolerance), interaction + condition + pregnancy + allergy rules, hard heavy-metal exclusion. *Unknown medication → unresolved → escalate. Herb without reviewed coverage → withheld. Never "assumed safe".* The Pharmacologist agent explains verdicts; it cannot override them.
3. **Gate 3 – clinician sign-off**: nothing reaches a patient until a clinician approves; every decision is written to a **hash-chained audit log** ([store.py](ayurvaidya/store.py)) whose tampering is detectable.

**Anti-hallucination by construction** ([agents/citations.py](ayurvaidya/agents/citations.py)): every retrieval registers `[S#]/[E#]` ids; after drafting, citations are rebuilt from that registry, un-retrieved markers are deleted, and any Devanagari text not found verbatim in a retrieved passage is removed. Withheld herbs are stripped from the protocol regardless of what the model wrote.

## Data (Phase 1) — see [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md)

`ayurveda_samhitas` **8,293 chunks** — Siddhanta Kosha (162), Amidha herb DB (360), Nighantu monographs (3,343), Charaka handbook with verse tags (1,076), Sushruta Bhishagratna (2,493, five sthanas), Ashtanga Hridaya (552), API vol. 1 (307).
`herb_drug_safety` **2,604 chunks** — HDI literature corpus (2,116 windows from 94 PMC articles), Nighantu safety sections (414), curated interaction/contraindication rules (74).
Every chunk carries `source, sthana, chapter, topic, license, attribution` (+ `verse`, `verse_verified`, `shloka` where real). **175 metal/Rasa-Shastra chunks were excluded** (audit: `data/processed/excluded_audit.jsonl`). Evaluated-and-rejected sources (licence or quality) are listed in the docs and the UI.

## Evaluation (Phase 5)

45 synthetic vignettes → 89 checks, all passing: Gate 1 emergency recall 9/9 with 0 false alarms; pause logic; Gate 2 (0 missed required verdicts); guardrails; citation guard; retrieval hit@5 100 %, MRR 0.975 (20 gold queries, ~220 ms). Agno LLM evals run with `--llm`.
**Honest caveat:** the same team wrote the rules and the vignettes, so these prove the implementation matches the *specified policy*, not clinical truth. The curated interaction rules are an **engineering draft that needs a Clinical Pharmacologist's review** before any pilot.

## Verification status (what was actually run)

| Verified | How |
|---|---|
| Ingestion of all 9 sources into local Qdrant; hybrid search with real filters | ran; 8,293 + 2,604 chunks; filter fix for local Qdrant hybrid (see `knowledge/stores.py`) |
| Gates 1–3, pause/resume, emergency stop, injection block, audit chain, RBAC 401/403/404 | 48 pytest tests on the **real Agno workflow** + HTTP flows against the running server |
| AgentOS: agents/team/workflow endpoints, tracing to DB, scheduler, JWT/RBAC on native routes | ran the server in both auth modes |
| Full live consultation (Team → selector → Gate 2 → draft → clinician approve → PDF/MD) | ran end-to-end with **qwen2.5:3b** via local Ollama |
| `LearningMachine` writes a structured longitudinal profile | ran; profile fields extracted correctly |
| Web UI loads and renders; Safety Lab / Knowledge call live endpoints | headless-browser screenshots + API calls |

| **Not** verified — please do before relying on it |
|---|
| **Dossier quality with a capable model.** Only a 3B local model was available (the pre-installed `llama3.1`/`qwen2.5-coder` Ollama models have missing weight files on this machine). With it the dossier was thin (no herbs/citations) and the draft took ~21 min. The pipeline flags such cases to the clinician (`QUALITY:` notes). Run one consultation with a hosted model and review the output. |
| LLM-based evals (`--llm`): the code runs, but scores from a 3B judge are meaningless (reliability/accuracy numbers from that run are model variance, not product quality). |
| Interactive browser flows (clinician approve/revise buttons, print, downloads) — the API calls behind them were tested, the click paths were not. |
| Docker image/compose (not built here). |
| Clinical correctness of the curated rules; licences of two source books (see docs/DATA_SOURCES.md). |

## Production notes

`Dockerfile` / `docker-compose.yml` (untested here), JWT + RBAC (`AYURVAIDYA_AUTH_ENABLED=true`; roles patient / clinician / admin; per-user isolation), tracing to the DB, scheduler. For scale: Qdrant server instead of embedded, PostgreSQL instead of SQLite, WORM storage for the audit log, real IdP instead of the demo-token route, remove `/api/v1/auth/demo-token`.
