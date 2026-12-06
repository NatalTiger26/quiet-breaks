"""The scorecard as one figure: the gate against its baselines, with intervals.

    uv run python -m agentgate.chart     # or: make chart. Writes reports/scorecard.svg

Two panels on one 0 to 100% scale each: the confirmed defects each detector caught,
and the false alarms it raised on honest versions. A bar is the share, the line across
it is the exact 95% interval, and the label is the count, all read from
`reports/scorecard.json`. The gate is the accent hue, the baselines one gray (the
emphasis form). A scorecard that is not scored carries its label across the top. With
no oracle labels there is nothing to draw, so it writes nothing and exits 1.

Colors: checked with the dataviz skill's `validate_palette.js`. Light: `#2a78d6` and
`#94938c` on `#fcfcfb`, CVD delta E 16.8, normal vision 19.3, both at least 3:1. Dark:
`#3987e5` and `#6d6c66` on `#1a1a19`, CVD delta E 19.0, normal vision 19.3, both at
least 3:1. Its chroma check flags the gray as reading gray, which is the point of the
emphasis form. Each bar also carries its detector's name and count, so no bar is told
apart by color alone.
"""

from __future__ import annotations

import argparse
import json
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ORDER = ("gate", "gate without check 1", "one run", "mean drop", "trajectory")
PANELS = (
    ("defects_caught", "Confirmed defects caught", "higher is better"),
    ("false_alarms_honest", "False alarms on honest versions", "lower is better"),
)
W, LEFT, BAR_W, BAR_T, ROW = 720, 176, 400, 16, 30

STYLE = """
.viz { --surface:#fcfcfb; --ink:#0b0b0b; --ink2:#52514e; --muted:#898781;
  --grid:#e1e0d9; --axis:#c3c2b7; --accent:#2a78d6; --rest:#94938c; }
@media (prefers-color-scheme: dark) {
  .viz { --surface:#1a1a19; --ink:#f0efec; --ink2:#c3c2b7; --muted:#898781;
    --grid:#2c2c2a; --axis:#383835; --accent:#3987e5; --rest:#6d6c66; } }
.viz text { font-family: system-ui, -apple-system, "Segoe UI", sans-serif; }
.bg { fill: var(--surface); } .t { fill: var(--ink); font-size: 16px; font-weight: 600; }
.s { fill: var(--ink2); font-size: 12px; } .h { fill: var(--ink); font-size: 13px;
  font-weight: 600; } .n { fill: var(--ink2); font-size: 12px; }
.v { fill: var(--ink); font-size: 12px; font-variant-numeric: tabular-nums; }
.tick { fill: var(--muted); font-size: 11px; font-variant-numeric: tabular-nums; }
.stamp { fill: var(--ink); font-size: 13px; font-weight: 700; }
.grid { stroke: var(--grid); stroke-width: 1; } .base { stroke: var(--axis); stroke-width: 1; }
.ci { stroke: var(--ink2); stroke-width: 2; stroke-linecap: round; }
.halo { stroke: var(--surface); stroke-width: 4; stroke-linecap: round; }
.gate { fill: var(--accent); } .rest { fill: var(--rest); }
"""


def _bar(x: float, y: float, w: float, t: float) -> str:
    """A bar square at the baseline with a 4px rounded data end."""
    if w <= 4:
        return f"M{x:.1f},{y:.1f}h{w:.1f}v{t:.1f}h{-w:.1f}z"
    return f"M{x:.1f},{y:.1f}h{w - 4:.1f}a4,4 0 0 1 4,4v{t - 8:.1f}a4,4 0 0 1 -4,4h{-(w - 4):.1f}z"


def svg(s: dict, source: str) -> str:
    # The fixed order first. A detector it does not name is drawn after it, not dropped.
    dets = [d for d in ORDER if d in s["detectors"]]
    dets += sorted(d for d in s["detectors"] if d not in ORDER)
    top = 74 if s["label"] == "scored" else 96
    panel_h = 44 + ROW * len(dets) + 26
    h = top + panel_h * len(PANELS) + 8
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" class="viz" width="{W}" height="{h}"'
        f' viewBox="0 0 {W} {h}" role="img" aria-labelledby="title">',
        f"<style>{STYLE}</style>",
        f'<rect class="bg" width="{W}" height="{h}"/>',
        '<text id="title" class="t" x="16" y="28">The gate against its baselines</text>',
        f'<text class="s" x="16" y="48">Bar: the share. Line: exact 95% interval.'
        f" From {escape(source)}, label {escape(s['label'])}.</text>",
    ]
    if s["label"] != "scored":
        out.append(
            f'<text class="stamp" x="16" y="72">NOT A SCORED RESULT: {escape(s["label"])}</text>'
        )
    y0 = top
    for key, head, sense in PANELS:
        out.append(
            f'<text class="h" x="16" y="{y0 + 18}">{head} <tspan class="s">({sense})</tspan></text>'
        )
        plot_top, plot_bot = y0 + 32, y0 + 32 + ROW * len(dets)
        for f in (0, 0.5, 1):
            x = LEFT + BAR_W * f
            cls = "base" if f == 0 else "grid"
            out.append(f'<line class="{cls}" x1="{x}" y1="{plot_top}" x2="{x}" y2="{plot_bot}"/>')
            out.append(
                f'<text class="tick" x="{x}" y="{plot_bot + 16}" text-anchor="middle">'
                f"{round(100 * f)}%</text>"
            )
        for i, d in enumerate(dets):
            r = s["detectors"][d].get(key) or {}
            k, n = r.get("k", 0), r.get("n", 0)
            yb = plot_top + i * ROW + (ROW - BAR_T) / 2
            mid = yb + BAR_T / 2
            e = escape(d)
            name = f'<text class="n" x="{LEFT - 10}" y="{mid + 4}" text-anchor="end">{e}</text>'
            if not n:
                out += [
                    f"<g><title>{e}: none to score</title>{name}",
                    f'<text class="tick" x="{LEFT + 8}" y="{mid + 4}">none to score</text></g>',
                ]
                continue
            lo, hi = r["exact_95"]
            w = BAR_W * k / n
            cls = "gate" if d == "gate" else "rest"
            tip = f"{d}: {k} of {n} (exact 95% {lo} to {hi})"
            span = (
                f'x1="{LEFT + BAR_W * lo:.1f}" y1="{mid}" x2="{LEFT + BAR_W * hi:.1f}" y2="{mid}"'
            )
            label_x = LEFT + BAR_W * max(k / n, hi) + 8
            out += [
                f"<g><title>{escape(tip)}</title>{name}",
                f'<path class="{cls}" data-detector="{e}" data-k="{k}" data-n="{n}"'
                f' d="{_bar(LEFT, yb, w, BAR_T)}"/>',
                # A surface-colored halo first, so the interval reads where it crosses a bar.
                f'<line class="halo" {span}/>',
                f'<line class="ci" {span}/>',
                f'<text class="v" x="{label_x:.1f}" y="{mid + 4}">{k} of {n}</text></g>',
            ]
        y0 += panel_h
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--scorecard", default=str(ROOT / "reports/scorecard.json"))
    ap.add_argument("--out", default=str(ROOT / "reports/scorecard.svg"))
    a = ap.parse_args(argv)
    p = Path(a.scorecard)
    s = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    if not s.get("detectors"):
        print(f"chart: no detector rates in {p} (the oracle's labels first). Nothing written.")
        return 1
    try:
        source = str(p.resolve().relative_to(ROOT))
    except ValueError:
        source = p.name
    Path(a.out).write_text(svg(s, source), encoding="utf-8")
    print(f"chart: wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
