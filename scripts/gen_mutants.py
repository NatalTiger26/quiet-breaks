"""Write mutation candidates for one or all testbeds.

    uv run python scripts/gen_mutants.py --testbed claims --n 40 --seed 0

Each candidate is a patch plus a small YAML file in catalogue/candidates/mutation/<testbed>/.
Candidates carry no label. scripts/promote.py measures them and files each one.
The harness never loads catalogue/candidates/ (it is not committed either: the
same command and seed rebuild it exactly).

With --n, the sample is spread over sites: sites are visited in a seeded order,
one variant each per round, until n mutants are chosen.
"""

from __future__ import annotations

import argparse
import random
import shutil

import yaml

from quietbreaks.catalogue import catalogue_dir
from quietbreaks.pipelines.registry import TESTBEDS, is_available
from quietbreaks.sabotage.mutations import Mutant, mutants


def spread_sample(ms: list[Mutant], n: int | None, seed: int) -> list[Mutant]:
    rng = random.Random(seed)
    by_site: dict[str, list[Mutant]] = {}
    for m in ms:
        by_site.setdefault(m.site.name, []).append(m)
    order = sorted(by_site)
    rng.shuffle(order)
    for name in order:
        rng.shuffle(by_site[name])
    out: list[Mutant] = []
    while any(by_site[name] for name in order):
        for name in order:
            if by_site[name]:
                out.append(by_site[name].pop())
    return out if n is None else out[:n]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--testbed", choices=[*TESTBEDS, "all"], default="all")
    ap.add_argument("--n", type=int, help="mutants per testbed (default: all)")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    names = list(TESTBEDS) if args.testbed == "all" else [args.testbed]
    root = catalogue_dir() / "candidates" / "mutation"
    for tb in names:
        if not is_available(tb):
            print(f"{tb}: data not available, skipped")
            continue
        out = root / tb
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        chosen = spread_sample(mutants(tb), args.n, args.seed)
        for rank, m in enumerate(chosen):
            (out / f"{m.key}.patch").write_text(m.patch())
            card = {
                "key": m.key,
                "rank": rank,
                "testbed": tb,
                "source": "mutation",
                "family": m.site.family,
                "operator": m.site.operator,
                "site": m.site.name,
                "variant": m.variant,
                "seed": args.seed,
                "stage": m.site.stage,
                "class": m.site.klass,
                "kind": m.site.kind,
                "description": m.description(),
                "patch": f"{m.key}.patch",
            }
            (out / f"{m.key}.yaml").write_text(yaml.safe_dump(card, sort_keys=False, width=100))
        print(f"{tb}: {len(chosen)} candidates in {out.relative_to(catalogue_dir().parent)}")


if __name__ == "__main__":
    main()
