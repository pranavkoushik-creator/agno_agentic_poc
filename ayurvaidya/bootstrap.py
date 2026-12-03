"""One-command, device-independent setup (run after `pip install -r requirements.txt`).

    python -m ayurvaidya.bootstrap                 # create .env, fetch data, build index, self-check
    python -m ayurvaidya.bootstrap --skip-ingest   # everything except the (slow) index build
    python -m ayurvaidya.bootstrap --model qwen2.5:3b   # also `ollama pull` a local model

Idempotent: re-running skips what already exists (downloads are cached, the index is rebuilt only
if empty or --reindex is given).
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys

from ayurvaidya.config import PROJECT_ROOT, get_settings


def step(msg: str) -> None:
    print(f"\n=== {msg}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-ingest", action="store_true")
    ap.add_argument("--reindex", action="store_true", help="rebuild the vector index even if it exists")
    ap.add_argument("--model", help="Ollama model to pull, e.g. qwen2.5:3b (optional; not needed with a hosted LLM)")
    args = ap.parse_args()

    step("1/4  .env")
    env, example = PROJECT_ROOT / ".env", PROJECT_ROOT / ".env.example"
    if not env.exists() and example.exists():
        shutil.copy(example, env)
        print("created .env from .env.example — edit it to choose your LLM provider/model and API key")
    else:
        print(".env already present")

    step("2/4  raw datasets")
    from ayurvaidya.ingestion import fetch

    sys.argv = ["fetch"]
    if fetch.main() != 0:
        print("Some downloads failed; re-run the bootstrap (completed files are cached).")
        return 1

    step("3/4  vector index (local Qdrant)")
    if args.skip_ingest:
        print("skipped (--skip-ingest)")
    else:
        from ayurvaidya.knowledge.stores import collection_stats

        stats = collection_stats()
        if all(v > 0 for v in stats.values()) and not args.reindex:
            print(f"index already built: {stats}")
        else:
            print("building index — one-off, ~20-30 min on CPU (embeddings run locally, no API key needed)")
            from ayurvaidya.knowledge import stores

            stores.shared_client().close()
            stores._shared_client = None
            rc = subprocess.call([sys.executable, "-m", "ayurvaidya.ingestion.run"], cwd=PROJECT_ROOT)
            if rc != 0:
                return rc

    step("4/4  LLM")
    s = get_settings()
    if args.model:
        if shutil.which("ollama"):
            subprocess.call(["ollama", "pull", args.model])
        else:
            print("ollama not found on PATH — install from https://ollama.com or use a hosted provider")
    print(f"configured provider: {s.llm_provider}:{s.llm_model}")
    if s.llm_provider == "ollama":
        print("  (local) make sure the model is pulled:  ollama pull", s.llm_model)
    print("\nDone. Start the app:  python -m ayurvaidya.app   →  http://127.0.0.1:7777/ui")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
