"""Course files must stay byte for byte what PROVENANCE.md records."""

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROW = re.compile(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \|$")


def rows():
    text = (ROOT / "PROVENANCE.md").read_text(encoding="utf-8")
    return [m.groups() for line in text.splitlines() if (m := ROW.match(line))]


def test_every_course_file_matches_its_hash():
    found = rows()
    assert len(found) >= 20
    for path, digest in found:
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest, path


def test_no_unlisted_files_under_course_paths():
    listed = {p for p, _ in rows()}
    on_disk = {
        str(p.relative_to(ROOT))
        for d in ("packs", "labs")
        for p in (ROOT / d).rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    }
    assert on_disk <= listed, sorted(on_disk - listed)
