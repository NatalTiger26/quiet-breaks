"""agentgate.chart: the scorecard's figure, read back from the SVG it writes."""

import json
import xml.etree.ElementTree as ET

from agentgate import chart
from agentgate import scorecard as S

SVG = "{http://www.w3.org/2000/svg}"


def card(label="TEST") -> dict:
    return {
        "label": label,
        "detectors": {
            "one run": {
                "defects_caught": S.rate([True] * 3 + [False] * 7),
                "false_alarms_honest": S.rate([False] * 4),
            },
            "gate": {
                "defects_caught": S.rate([True] * 9 + [False]),
                "false_alarms_honest": S.rate([True] + [False] * 3),
            },
            "new baseline": {
                "defects_caught": S.rate([]),
                "false_alarms_honest": S.rate([False] * 4),
            },
        },
    }


def bars(root) -> list[dict]:
    return [p.attrib for p in root.iter(f"{SVG}path")]


def test_each_bar_carries_its_count_and_the_gate_alone_is_the_accent():
    root = ET.fromstring(chart.svg(card(), "reports/scorecard.json"))
    got = {(p["data-detector"], p["data-k"], p["data-n"], p["class"]) for p in bars(root)}
    assert ("gate", "9", "10", "gate") in got  # defects caught
    assert ("gate", "1", "4", "gate") in got  # false alarms on honest versions
    assert ("one run", "3", "10", "rest") in got
    assert ("one run", "0", "4", "rest") in got
    assert sum(p["class"] == "gate" for p in bars(root)) == 2  # one bar per panel
    text = "".join(root.itertext())
    assert "9 of 10" in text and "NOT A SCORED RESULT: TEST" in text
    # A detector the fixed order does not name is drawn after it, not dropped.
    assert text.index("new baseline") > text.index("one run")
    assert "none to score" in text  # its defects panel has n = 0


def test_the_interval_line_spans_the_exact_interval():
    root = ET.fromstring(chart.svg(card(), "x"))
    lo, hi = card()["detectors"]["gate"]["defects_caught"]["exact_95"]
    ci = [x.attrib for x in root.iter(f"{SVG}line") if x.attrib.get("class") == "ci"]
    spans = {(float(x["x1"]), float(x["x2"])) for x in ci}
    assert (
        round(chart.LEFT + chart.BAR_W * lo, 1),
        round(chart.LEFT + chart.BAR_W * hi, 1),
    ) in spans


def test_every_detector_of_a_real_scorecard_is_drawn():
    from test_scorecard import DEFECTS, HONEST, fake_eval

    labels = {d: {"main": "regressed"} for d in DEFECTS} | {
        h: {"main": "not regressed"} for h in HONEST
    }
    ev = fake_eval({d: "regressed" for d in DEFECTS} | {h: "held" for h in HONEST})
    s = S.scorecard(ev, S.read_oracle_dict(labels))
    root = ET.fromstring(chart.svg(s, "x"))
    assert {p["data-detector"] for p in bars(root)} == set(s["detectors"])


def test_a_scored_card_has_no_stamp_and_main_writes_the_file(tmp_path):
    p = tmp_path / "scorecard.json"
    p.write_text(json.dumps(card("scored")))
    out = tmp_path / "scorecard.svg"
    assert chart.main(["--scorecard", str(p), "--out", str(out)]) == 0
    text = out.read_text()
    assert "NOT A SCORED RESULT" not in text and "label scored" in text
    ET.fromstring(text)


def test_no_oracle_labels_writes_nothing(tmp_path):
    p = tmp_path / "scorecard.json"
    p.write_text(json.dumps({"label": "scored", "oracle": "not run yet (no reports/oracle.json)"}))
    out = tmp_path / "scorecard.svg"
    assert chart.main(["--scorecard", str(p), "--out", str(out)]) == 1
    assert chart.main(["--scorecard", str(tmp_path / "missing.json"), "--out", str(out)]) == 1
    assert not out.exists()
