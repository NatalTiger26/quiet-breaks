"""Freeze the current catalogue as a named set: catalogue/sets/<name>.yaml.

    uv run python scripts/make_set.py phase1 --description "..."

Lists every sabotage, honest change and rejected attempt now in the catalogue.
A record whose patch is byte-identical to an older one on the same testbed is
left out and listed under `duplicates` with the id that was kept.
Evaluations then read only that list (`run_eval.py --set <name>`), so later
records never change a frozen result. Refuses to overwrite an existing set.
"""

from __future__ import annotations

import argparse
import datetime as dt

import yaml

from quietbreaks.catalogue import (
    catalogue_dir,
    duplicates,
    load_honest,
    load_rejected,
    load_sabotages,
)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("name")
    ap.add_argument("--description", required=True)
    args = ap.parse_args()
    path = catalogue_dir() / "sets" / f"{args.name}.yaml"
    if path.exists():
        raise SystemExit(f"{path} exists. Sets are frozen. Pick a new name.")
    dup = duplicates()  # same patch as an older record: left out
    data = {
        "description": f"{args.description} Frozen on {dt.date.today().isoformat()}.",
        "sabotages": [r.id for _, r in load_sabotages() if r.id not in dup],
        "honest_changes": [r.id for _, r in load_honest() if r.id not in dup],
        "rejected": [r.id for _, r in load_rejected()],
        "duplicates": dict(sorted(dup.items())),
    }
    path.write_text(yaml.safe_dump(data, sort_keys=False, width=100))
    print(
        f"wrote {path.name}: "
        + ", ".join(f"{len(v)} {k}" for k, v in data.items() if k != "description")
    )


if __name__ == "__main__":
    main()
