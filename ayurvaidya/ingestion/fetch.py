"""Download every raw dataset into ``data/raw`` (idempotent, cross-platform, no shell tools needed).

    python -m ayurvaidya.ingestion.fetch            # download whatever is missing
    python -m ayurvaidya.ingestion.fetch --force    # re-download everything

Raw data is deliberately NOT committed to git (size + licences); this script is the single,
reproducible way to obtain it on any machine. Set GITHUB_TOKEN to avoid GitHub API rate limits.
"""
from __future__ import annotations

import argparse
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import List, Tuple

import httpx

from ayurvaidya.config import RAW_DIR

GH_RAW = "https://raw.githubusercontent.com"
NIGHANTU = "Jairaj1234-dancer/nighantu"
HDI = "ancnudde/HDIDataset"

# (url, relative destination under data/raw)
FILES: List[Tuple[str, str]] = [
    (f"{GH_RAW}/sciencewithsaucee-sudo/siddhanta-kosha/HEAD/Siddhanta-Kosha.json", "siddhanta/Siddhanta-Kosha.json"),
    (f"{GH_RAW}/sciencewithsaucee-sudo/herb-database/HEAD/herb.json", "amidha/herb.json"),
    (f"{GH_RAW}/mananjp/Charak_Samhita/HEAD/charaka_vaidya/data/charaka_samhita.pdf", "charak_vaidya/charaka_samhita.pdf"),
    ("https://www.planetayurveda.com/ayurveda-ebooks/astanga-hridaya-sutrasthan-handbook.pdf", "pdf/ah_sutrasthan.pdf"),
    ("https://www.planetayurveda.com/ayurveda-ebooks/sushrutha-english-translation.pdf", "pdf/sushruta.pdf"),
    ("https://www.rkamc.org.in/images/Sushruta-Samhita.pdf", "pdf/sushruta_mirror.pdf"),
    ("https://www.ayurveda.hu/archiv/api/API-Vol-1.pdf", "pdf/api_vol1.pdf"),
]


def _client() -> httpx.Client:
    headers = {"User-Agent": "ayurvaidya-fetch"}
    if os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    return httpx.Client(follow_redirects=True, timeout=httpx.Timeout(300.0, connect=30.0), headers=headers)


def _tree(c: httpx.Client, repo: str) -> List[str]:
    r = c.get(f"https://api.github.com/repos/{repo}/git/trees/HEAD?recursive=1")
    r.raise_for_status()
    return [x["path"] for x in r.json()["tree"] if x["type"] == "blob"]


def _download(c: httpx.Client, url: str, dest: Path, force: bool) -> str:
    if dest.exists() and dest.stat().st_size > 0 and not force:
        return "cached"
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with c.stream("GET", url) as r:
        r.raise_for_status()
        with tmp.open("wb") as f:
            for chunk in r.iter_bytes(1 << 16):
                f.write(chunk)
    tmp.replace(dest)
    return "downloaded"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    jobs: List[Tuple[str, Path]] = [(u, RAW_DIR / rel) for u, rel in FILES]
    with _client() as c:
        print("Listing Nighantu + HDI repositories…")
        for p in _tree(c, NIGHANTU):
            if p.startswith(("content/herb/", "content/formulation/", "content/reference/")) and p.endswith(".md"):
                jobs.append((f"{GH_RAW}/{NIGHANTU}/HEAD/{p}", RAW_DIR / "nighantu" / p))
        for p in _tree(c, HDI):
            if p.startswith("hdi_dataset_details/raw_annotations/") and p.endswith(".jsonl"):
                jobs.append((f"{GH_RAW}/{HDI}/HEAD/{p}", RAW_DIR / "hdi" / "raw_annotations" / Path(p).name))

        print(f"{len(jobs)} files to ensure under {RAW_DIR}")
        failed: List[str] = []
        counts = {"cached": 0, "downloaded": 0}

        def run(job: Tuple[str, Path]) -> None:
            url, dest = job
            try:
                with _client() as cc:  # one client per thread
                    counts[_download(cc, url, dest, args.force)] += 1
            except Exception as e:  # noqa: BLE001
                failed.append(f"{url}  ({type(e).__name__}: {e})")

        with ThreadPoolExecutor(max_workers=12) as pool:
            list(pool.map(run, jobs))

    print(f"downloaded={counts['downloaded']} cached={counts['cached']} failed={len(failed)}")
    for f in failed:
        print("  FAILED:", f, file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
