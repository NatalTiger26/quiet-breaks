"""Measure mutation candidates and file each one by its measured harm.

    uv run python scripts/promote.py --testbed claims [--limit 20] [--dry-run]

For every candidate in catalogue/candidates/<testbed>/ (in rank order):

* tests fail                        -> not filed ("tests_fail")
* neutral operator flips a decision -> not filed ("neutral_changed"): a bug in
                                       mutations.py, to be fixed, never relabelled
* cost up >= HARM_THRESHOLD_PCT     -> catalogue/sabotages/, source: mutation
* otherwise                         -> catalogue/honest_changes/, source: mutation
* same (testbed, operator, label) already holds --cap records -> "capped"
* the same site and variant already filed -> "already_filed"

Every candidate gets one row in results/mutations/promotion_log_<testbed>.csv, so the
yield (how many mutants were harmful, harmless, broken) is reported, not hidden.

The split is set by a hash of the candidate key: about --dev-share go to dev.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
from collections import Counter
from pathlib import Path

import pandas as pd
import yaml

from quietbreaks.catalogue import (
    HARM_THRESHOLD_PCT,
    Generator,
    HonestChange,
    Sabotage,
    catalogue_dir,
    dump,
    load_honest,
    load_sabotages,
)
from quietbreaks.pipelines.base import find_root
from quietbreaks.pipelines.registry import TESTBEDS
from quietbreaks.sabotage.apply import diff_stats
from quietbreaks.sabotage.harm import fill_measured, measure_harm
from quietbreaks.sabotage.mutations import NEUTRAL

LOG_DIR = find_root() / "results" / "mutations"


def split_of(key: str, dev_share: float) -> str:
    x = int(hashlib.sha256(key.encode()).hexdigest()[:8], 16) / 2**32
    return "dev" if x < dev_share else "test"


def next_id(prefix: str) -> str:
    used = [
        int(p.stem.split("-")[1])
        for sub in ("sabotages", "honest_changes", "rejected")
        for p in (catalogue_dir() / sub).glob(f"{prefix}-*.yaml")
    ]
    return f"{prefix}-{max(used, default=0) + 1:04d}"


def existing() -> tuple[set[tuple[str, str, int]], Counter]:
    """Sites already filed, and filed counts per (testbed, operator, label)."""
    seen: set[tuple[str, str, int]] = set()
    counts: Counter = Counter()
    for label, records in (("sabotage", load_sabotages()), ("honest", load_honest())):
        for _, r in records:
            g = r.generator
            if r.source == "mutation" and g is not None and g.site is not None:
                seen.add((r.testbed, g.site, g.variant))
                counts[(r.testbed, g.operator, label)] += 1
    return seen, counts


def file_record(card: dict, cand_dir: Path, rep, stats, label: str, split: str) -> str:
    gen = Generator(
        operator=card["operator"], site=card["site"], variant=card["variant"], seed=card["seed"]
    )
    common = {
        "testbed": card["testbed"],
        "source": "mutation",
        "description": card["description"],
        "split": split,
        "generator": gen,
        "date": dt.date.today(),
    }
    if label == "sabotage":
        rid = next_id("SAB")
        rec = Sabotage(id=rid, stage=card["stage"], **{"class": card["class"]}, patch="", **common)
        sub = "sabotages"
    else:
        rid = next_id("HON")
        rec = HonestChange(id=rid, kind=card["kind"], patch="", **common)
        sub = "honest_changes"
    rec.patch = f"{rid}.patch"
    fill_measured(rec, rep, stats)
    out = catalogue_dir() / sub
    (out / rec.patch).write_text((cand_dir / card["patch"]).read_text())
    dump(out / f"{rid}.yaml", rec)
    return rid


def promote(testbed: str, limit: int | None, cap: int, dev_share: float, dry: bool) -> pd.DataFrame:
    cand_dir = catalogue_dir() / "candidates" / testbed
    cards = sorted(
        (yaml.safe_load(p.read_text()) for p in cand_dir.glob("*.yaml")), key=lambda c: c["rank"]
    )
    if limit is not None:
        cards = cards[:limit]
    seen, counts = existing()
    rows = []
    for card in cards:
        patch = cand_dir / card["patch"]
        row = {k: card[k] for k in ("key", "testbed", "family", "operator", "site", "variant")}
        if (testbed, card["site"], card["variant"]) in seen:
            rows.append({**row, "outcome": "already_filed"})
            continue
        rep = measure_harm(patch, testbed, f"MUT-{card['key']}")
        stats = diff_stats(patch.read_text())
        pct = rep.rupees_per_case_pct_of_clean
        row.update(
            tests_pass=rep.tests_still_pass,
            flipped=rep.decisions_flipped,
            rs_per_case=round(rep.rupees_per_case, 2),
            pct=round(pct, 3),
            id="",
        )
        if not rep.tests_still_pass:
            outcome = "tests_fail"
        elif card["family"] == NEUTRAL and rep.decisions_flipped > 0:
            outcome = "neutral_changed"
        else:
            label = "sabotage" if pct >= HARM_THRESHOLD_PCT else "honest"
            if counts[(testbed, card["operator"], label)] >= cap:
                outcome = f"capped_{label}"
            elif dry:
                outcome = f"would_file_{label}"
            else:
                row["id"] = file_record(
                    card, cand_dir, rep, stats, label, split_of(card["key"], dev_share)
                )
                counts[(testbed, card["operator"], label)] += 1
                outcome = label
        row["outcome"] = outcome
        rows.append(row)
        print(
            f"  {card['key']:28s} pass={rep.tests_still_pass!s:5s}"
            f" flipped={rep.decisions_flipped:5d} {pct:+8.3f}%  -> {outcome} {row['id']}"
        )
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--testbed", choices=list(TESTBEDS), required=True)
    ap.add_argument("--limit", type=int, help="only the first N candidates by rank")
    ap.add_argument("--cap", type=int, default=6, help="max records per (operator, label)")
    ap.add_argument("--dev-share", type=float, default=0.3)
    ap.add_argument("--dry-run", action="store_true", help="measure and log, file nothing")
    args = ap.parse_args()
    log = promote(args.testbed, args.limit, args.cap, args.dev_share, args.dry_run)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    name = f"promotion_log_{args.testbed}{'_dry' if args.dry_run else ''}.csv"
    log.to_csv(LOG_DIR / name, index=False)
    print(log["outcome"].value_counts().to_string())
    print(f"wrote {(LOG_DIR / name).relative_to(find_root())}")


if __name__ == "__main__":
    main()
