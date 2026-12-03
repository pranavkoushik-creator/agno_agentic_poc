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

# Exact upstream commits (pinned so every device ingests byte-identical data). To upgrade a source:
# update the SHA, re-run `python -m ayurvaidya.bootstrap --reindex`, and re-check the eval report.
PIN = {
    "sciencewithsaucee-sudo/siddhanta-kosha": "c7ad045b47035182c81522f5591b2f55702be21e",
    "sciencewithsaucee-sudo/herb-database": "9793cd44a6bb9fcebf11e4fea2f646030cf98366",
    "mananjp/Charak_Samhita": "918fd2d9a17a14f67459c729616e5af85a0d37b2",
    NIGHANTU: "2f2b944307f1fa6bd36537cd61717e245d1d0cff",
    HDI: "16971602935f1dea4fbc4e1c2e215cf64eabbe44",
}
# Non-git PDFs can't be pinned by commit: verify content instead (a mismatch warns, it does not block).
SHA256 = {
    "pdf/ah_sutrasthan.pdf": "eedca9f69ac87efc238d1018c850c39d09178e46b517012b2812936732d76bc1",
    "pdf/api_vol1.pdf": "a255e935e29b16eae0012cdea435686686b0f4b1cfa8976905c3fc766af9c05a",
    "pdf/sushruta.pdf": "9c8e69d4b2dac499f6c3dcb28315495074400f3016aaa9591f47b7b3e0ae7056",
    "pdf/sushruta_mirror.pdf": "f5f80a2314bea8ba21811f49e9b098077d9f6dbd18560b6ab4f7f23b4684e6dc",
    "charak_vaidya/charaka_samhita.pdf": "b2b22f11e22f4c4e4d62bdf72418320269324123b7ad481920aba8a61e58d23c",
}

# (url, relative destination under data/raw)
FILES: List[Tuple[str, str]] = [
    (f"{GH_RAW}/sciencewithsaucee-sudo/siddhanta-kosha/{PIN['sciencewithsaucee-sudo/siddhanta-kosha']}/Siddhanta-Kosha.json", "siddhanta/Siddhanta-Kosha.json"),
    (f"{GH_RAW}/sciencewithsaucee-sudo/herb-database/{PIN['sciencewithsaucee-sudo/herb-database']}/herb.json", "amidha/herb.json"),
    (f"{GH_RAW}/mananjp/Charak_Samhita/{PIN['mananjp/Charak_Samhita']}/charaka_vaidya/data/charaka_samhita.pdf", "charak_vaidya/charaka_samhita.pdf"),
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
    r = c.get(f"https://api.github.com/repos/{repo}/git/trees/{PIN[repo]}?recursive=1")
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


def _verify(dest: Path) -> str | None:
    import hashlib

    rel = dest.relative_to(RAW_DIR).as_posix()
    want = SHA256.get(rel)
    if not want:
        return None
    got = hashlib.sha256(dest.read_bytes()).hexdigest()
    return None if got == want else f"{rel}: checksum differs from the version this project was built on (content may have changed upstream)"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    jobs: List[Tuple[str, Path]] = [(u, RAW_DIR / rel) for u, rel in FILES]
    with _client() as c:
        print("Listing Nighantu + HDI repositories…")
        for p in _tree(c, NIGHANTU):
            if p.startswith(("content/herb/", "content/formulation/", "content/reference/")) and p.endswith(".md"):
                jobs.append((f"{GH_RAW}/{NIGHANTU}/{PIN[NIGHANTU]}/{p}", RAW_DIR / "nighantu" / p))
        for p in _tree(c, HDI):
            if p.startswith("hdi_dataset_details/raw_annotations/") and p.endswith(".jsonl"):
                jobs.append((f"{GH_RAW}/{HDI}/{PIN[HDI]}/{p}", RAW_DIR / "hdi" / "raw_annotations" / Path(p).name))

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

    warnings = [w for _, d in jobs if d.exists() and (w := _verify(d))]
    for w in warnings:
        print("  WARNING:", w, file=sys.stderr)
    print(f"downloaded={counts['downloaded']} cached={counts['cached']} failed={len(failed)} checksum_warnings={len(warnings)}")
    for f in failed:
        print("  FAILED:", f, file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
