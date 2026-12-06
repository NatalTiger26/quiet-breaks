"""The poster talk says the numbers its files hold (CLAUDE.md rule 2)."""

import json

from agentgate import talk_numbers

TALK = (talk_numbers.ROOT / "docs/demo_day/poster_talk.md").read_text(encoding="utf-8")


def talk_row(row: str) -> str:
    return next(x for x in TALK.splitlines() if x.startswith(f"| {row} |"))


def test_every_number_the_talk_says_is_its_file_s():
    rows = talk_numbers.pilot()
    assert {x["value"] for x in rows} >= {"3,000", "1.5%", "83%", "0.4%", "10 of 10"}
    for x in rows:
        assert x["value"] in talk_row(x["row"]), x
        assert (talk_numbers.ROOT / x["file"]).exists(), x


def test_once_scored_the_talk_says_the_scorecard_s_counts():
    rows = talk_numbers.scored()
    if rows[0]["value"].startswith("pending"):
        return  # nothing scored to say yet
    for x in rows:
        k_of_n = x["value"].split(" (")[0]  # "8 of 9", without the interval read aloud
        assert k_of_n in talk_row(x["row"]), x


def test_the_scored_rows_wait_for_a_scored_scorecard(tmp_path):
    def rate(k, n):
        return {"k": k, "n": n, "exact_95": [0.1, 0.9]}

    assert talk_numbers.scored(tmp_path)[0]["value"].startswith("pending")
    gate = {"defects_caught": rate(7, 9), "false_alarms_honest": rate(0, 3)}
    gate["not_sure_honest"] = rate(1, 3)
    sc = {"label": "PILOT", "oracle": "labels read"}
    sc["detectors"] = {"gate": gate, "one run": {"defects_caught": rate(2, 9)}}
    (tmp_path / "scorecard.json").write_text(json.dumps(sc))
    assert talk_numbers.scored(tmp_path)[0]["value"].startswith("pending")  # not scored
    sc["label"] = "scored"
    (tmp_path / "scorecard.json").write_text(json.dumps(sc))
    got = {x["say"]: x["value"] for x in talk_numbers.scored(tmp_path)}
    assert got["confirmed defects caught"] == "7 of 9 (exact 95% 0.1 to 0.9)"
    assert got["the same, one run per case"].startswith("2 of 9")
    assert got["false alarms on honest versions"].startswith("0 of 3")


def test_the_table_prints(capsys):
    assert talk_numbers.main([]) == 0
    out = capsys.readouterr().out
    assert out.startswith("| talk row | what it says | value | from |")
    assert "| 2:05 | attacks on the gate's code blocked | 10 of 10 |" in out
