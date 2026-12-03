"""Download one pinned Hugging Face model with parallel range requests. HPC login node.

    python fetch_model.py <repo> <revision> <out_dir> [--exclude original/ metal/] [--threads 16]

Compute nodes have no internet, and the login node gets about 0.4 MB/s per
connection, so large files are fetched in 64 MB ranges over many connections.
Every LFS file is checked against the SHA-256 that the Hub lists for that
revision. A file that fails the check is deleted. Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CHUNK = 64 * 2**20
HUB = "https://huggingface.co"


def get(url: str, headers: dict | None = None, tries: int = 5) -> bytes:
    for attempt in range(tries):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "fetch_model", **(headers or {})}
            )
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except Exception as e:  # network errors: retry with backoff
            if attempt == tries - 1:
                raise
            print(f"retry {attempt + 1} {url[-60:]}: {e}", file=sys.stderr, flush=True)
            time.sleep(2 * (attempt + 1))
    raise AssertionError


def listing(repo: str, rev: str) -> list[dict]:
    data = json.loads(get(f"{HUB}/api/models/{repo}/tree/{rev}?recursive=1"))
    return [e for e in data if e["type"] == "file"]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(8 * 2**20):
            h.update(block)
    return h.hexdigest()


def fetch(repo: str, rev: str, entry: dict, out: Path, pool: ThreadPoolExecutor) -> None:
    path = out / entry["path"]
    path.parent.mkdir(parents=True, exist_ok=True)
    lfs = entry.get("lfs")
    size = lfs["size"] if lfs else entry["size"]
    if lfs and path.exists() and path.stat().st_size == size and sha256(path) == lfs["oid"]:
        print(f"ok (cached) {entry['path']}", flush=True)
        return
    url = f"{HUB}/{repo}/resolve/{rev}/{entry['path']}"
    t0 = time.time()
    if size <= CHUNK:
        path.write_bytes(get(url))
    else:
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_TRUNC, 0o644)
        try:
            os.ftruncate(fd, size)

            def part(start: int) -> None:
                end = min(start + CHUNK, size) - 1
                data = get(url, {"Range": f"bytes={start}-{end}"})
                if len(data) != end - start + 1:
                    raise OSError(f"short read at {start}")
                os.pwrite(fd, data, start)

            list(pool.map(part, range(0, size, CHUNK)))
        finally:
            os.close(fd)
    if lfs and sha256(path) != lfs["oid"]:
        path.unlink()
        raise SystemExit(f"sha256 mismatch: {entry['path']}")
    mb = size / 2**20
    print(f"ok {entry['path']} {mb:.0f} MB in {time.time() - t0:.0f} s", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("revision")
    ap.add_argument("out", type=Path)
    ap.add_argument("--exclude", nargs="*", default=[])
    ap.add_argument("--threads", type=int, default=16)
    args = ap.parse_args()
    entries = [
        e
        for e in listing(args.repo, args.revision)
        if not any(e["path"].startswith(x) for x in args.exclude)
    ]
    total = sum((e.get("lfs") or e)["size"] for e in entries)
    print(
        f"{args.repo}@{args.revision[:12]}: {len(entries)} files, {total / 1e9:.1f} GB", flush=True
    )
    args.out.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(args.threads) as pool:
        for e in sorted(entries, key=lambda e: (e.get("lfs") or e)["size"]):
            fetch(args.repo, args.revision, e, args.out, pool)
    (args.out / "FETCHED.json").write_text(
        json.dumps(
            {"repo": args.repo, "revision": args.revision, "files": len(entries), "bytes": total}
        )
    )
    print("done", flush=True)


if __name__ == "__main__":
    main()
