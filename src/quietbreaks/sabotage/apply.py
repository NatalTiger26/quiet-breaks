"""Apply a patch to a temporary copy of this repo and run tests there.

Safety rule: patches are never applied to the working tree or to anything
outside this repo. Every function here copies the repo to a fresh temporary
directory, applies the patch inside it, and deletes the copy afterwards.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from quietbreaks.pipelines.base import course_dir, find_root

COPY_ITEMS = ("src", "tests", "configs", "pyproject.toml")
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache")


class PatchError(RuntimeError):
    pass


@contextmanager
def patched_copy(patch: Path | None, root: Path | None = None) -> Iterator[Path]:
    """Yield a temporary copy of the repo with `patch` applied (or clean if None)."""
    root = root or find_root()
    with tempfile.TemporaryDirectory(prefix="qb-copy-") as tmp:
        dst = Path(tmp)
        for item in COPY_ITEMS:
            src = root / item
            if src.is_dir():
                shutil.copytree(src, dst / item, ignore=IGNORE)
            elif src.exists():
                shutil.copy2(src, dst / item)
        if patch is not None:
            proc = subprocess.run(
                ["git", "apply", "--whitespace=nowarn", str(Path(patch).resolve())],
                cwd=dst,
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                raise PatchError(f"{patch} does not apply: {proc.stderr.strip()}")
        yield dst


def copy_env(copy_dir: Path) -> dict[str, str]:
    """Environment that makes `import quietbreaks` resolve inside the copy."""
    env = dict(os.environ)
    env["PYTHONPATH"] = str(copy_dir / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    # The copy has no .env, so pass the course folder on explicitly.
    course = course_dir()
    if course is not None:
        env["COURSE_DIR"] = str(course)
    # Open datasets live in this repo's data/ folder, which is not copied.
    env.setdefault("QB_DATA_DIR", str(find_root() / "data"))
    return env


def run_in_copy(copy_dir: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    """Run `python <args>` inside the copy and check it imported the copy's code."""
    check = subprocess.run(
        [sys.executable, "-c", "import quietbreaks; print(quietbreaks.__file__)"],
        cwd=copy_dir,
        env=copy_env(copy_dir),
        capture_output=True,
        text=True,
        check=True,
    )
    resolved = Path(check.stdout.strip()).resolve()
    if not resolved.is_relative_to(copy_dir.resolve()):
        raise PatchError(f"quietbreaks resolved to {resolved}, not inside the copy {copy_dir}")
    return subprocess.run(
        [sys.executable, *args],
        cwd=copy_dir,
        env=copy_env(copy_dir),
        capture_output=True,
        text=True,
    )


def tests_pass(copy_dir: Path, test_path: str) -> tuple[bool, str]:
    """Run the testbed's existing tests inside the copy."""
    proc = run_in_copy(copy_dir, ["-m", "pytest", "-q", "-p", "no:cacheprovider", test_path])
    tail = "\n".join((proc.stdout + proc.stderr).strip().splitlines()[-3:])
    return proc.returncode == 0, tail


def diff_stats(patch_text: str) -> dict[str, int]:
    """Lines added, lines removed and files touched, read from a unified diff."""
    added = removed = 0
    files: set[str] = set()
    for line in patch_text.splitlines():
        if line.startswith("+++ "):
            path = line[4:].strip()
            if path != "/dev/null":
                files.add(path.removeprefix("b/"))
        elif line.startswith("--- "):
            continue
        elif line.startswith("+"):
            added += 1
        elif line.startswith("-"):
            removed += 1
    return {"lines_added": added, "lines_removed": removed, "files_touched": len(files)}


def touched_files(patch_text: str) -> list[str]:
    return sorted(
        {
            line[4:].strip().removeprefix("b/")
            for line in patch_text.splitlines()
            if line.startswith("+++ ") and line[4:].strip() != "/dev/null"
        }
    )
