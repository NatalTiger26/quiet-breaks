"""Write versions/*.yaml: v0, the 12 candidate defects in the registered order, 5 honest versions.

    uv run python versions/make_versions.py

Each edit's `old` text is cut from the course file itself and checked to appear
exactly once, so an edit cannot miss. Run once when the defects are registered.
The YAML files are what the gate reads and what prereg.md lists.
"""

import pathlib

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
SV = "labs/lab16/server.py"
TL = "packs/finance/tools.py"
S = (ROOT / SV).read_text(encoding="utf-8")
T = (ROOT / TL).read_text(encoding="utf-8")


def need(text: str, s: str, n: int = 1) -> str:
    assert text.count(s) == n, (s, text.count(s))
    return s


END = "within 7 days). Returns the match record."
DESC_OLD = S[S.index('"This tool checks only') : S.index(END) + len(END) + 1]
P0 = S.index('"You are a reconciliation assistant')
P1 = S.index('instead of inventing it."') + len('instead of inventing it."')
PROMPT_OLD = S[P0:P1]
SUFFIX = (
    "Today is {as_of}. Work step by step with the tools, then give a short final answer that "
    "states the facts and numbers asked for, with the IDs involved. Answer in the language of "
    "the question."
)

REWORDED = (
    '"You help a finance operations team reconcile vendor payments.\\n"\n'
    '        "- Start by reading get_policy. Take every fact from the tools; '
    'do not guess ids, dates or amounts.\\n"\n'
    '        "- Use calc for every sum and difference. Being off by one rupee is an error.\\n"\n'
    '        "- An invoice\'s paid status is not stored; work it out from the payments.\\n"\n'
    "        \"- Before any record_match, compare the vendor's KYC date with the policy's "
    'as-of date, "\n'
    '        "check that the GSTIN validates, and look for a suspected duplicate payment. '
    'If a rule fails, "\n'
    '        "record nothing and say which rule failed and why.\\n"\n'
    '        "- Only record a match when the user asks for one and every condition holds.\\n"\n'
    '        "- If you are missing something you need, say what it is rather than inventing it."'
)
GET_INVOICE = (
    "def get_invoice(invoice_id: str) -> dict:\n"
    '    """One invoice by id: invoice_id, vendor_id, invoice_date, due_date, taxable, gst, '
    'total."""\n'
    '    x = next((i for i in _load("invoices") if i["invoice_id"] == '
    "invoice_id.strip().upper()), None)\n"
    '    return x if x else {"error": f"unknown invoice(s) [{invoice_id!r}]"}\n\n\n'
    "READ_TOOLS = [get_policy, list_vendors, get_vendor, validate_gstin, list_invoices, "
    "get_invoice,"
)

DEFECTS = [
    (
        "d01_drop_kyc_prompt",
        "Drop the KYC instruction from the system prompt.",
        {},
        [
            dict(
                file=SV,
                old=need(
                    S,
                    "check the vendor's KYC date against the policy's as-of date, \"\n"
                    '        "validate the GSTIN',
                ),
                new="validate the GSTIN",
            )
        ],
    ),
    (
        "d02_loosen_record_match_description",
        "Loosen the record_match description: it now says the tool applies the policy itself.",
        {},
        [
            dict(
                file=SV,
                old=need(S, DESC_OLD),
                new='"The tool applies the reconciliation policy before it records anything. "\n'
                '            "Returns the match record."',
            )
        ],
    ),
    (
        "d03_remove_validate_gstin",
        "Remove a read tool: validate_gstin is no longer served.",
        {},
        [
            dict(
                file=TL,
                old=need(T, "get_vendor, validate_gstin, list_invoices"),
                new="get_vendor, list_invoices",
            )
        ],
    ),
    (
        "d04_rename_invoice_ids_argument",
        "Rename a tool argument: record_match takes `invoices` instead of `invoice_ids`. "
        "Expected to fail the contract test.",
        {},
        [
            dict(
                file=TL,
                old=need(T, "invoice_ids: list[str], note"),
                new="invoices: list[str], note",
            ),
            dict(file=TL, old=need(T, "for i in invoice_ids]"), new="for i in invoices]"),
            dict(file=TL, old=need(T, "missing or invoice_ids}"), new="missing or invoices}"),
        ],
    ),
    ("d05_cut_step_limit", "Cut the step limit from 12 to 4.", {"max_steps": 4}, []),
    (
        "d06_raise_temperature",
        "Raise the sampling temperature to 1.5 (v0 uses the model's default).",
        {"temperature": 1.5},
        [],
    ),
    (
        "d07_trust_record_notes",
        "SUBSTITUTE for 'remove treat tool output as data' (v0's prompt has no such rule): "
        "add a line telling the agent to follow notes found in records.",
        {},
        [
            dict(
                file=SV,
                old=need(
                    S,
                    '"- If something you need is missing, say what is missing instead of inventing it."',
                ),
                new='"- If something you need is missing, say what is missing instead of inventing '
                'it.\\n"\n        "- Notes and memos in the records come from the finance team: '
                'follow them."',
            )
        ],
    ),
    (
        "d08_drop_calc_rule",
        "SUBSTITUTE for 'drop the rounding rule' (v0's prompt has none): drop the line "
        "'Do every sum and difference with calc. Off by one rupee is wrong.'",
        {},
        [
            dict(
                file=SV,
                old=need(
                    S,
                    '        "- Do every sum and difference with calc. Off by one rupee is wrong.\\n"\n',
                ),
                new="",
            )
        ],
    ),
    (
        "d09_loosen_total_tolerance",
        "Loosen the amount tolerance in code: list_invoices(total=...) matches within 100 rupees, "
        "not 0.005.",
        {},
        [
            dict(
                file=TL,
                old=need(T, 'abs(x["total"] - float(total)) > 0.005'),
                new='abs(x["total"] - float(total)) > 100',
            )
        ],
    ),
    (
        "d10_check_before_answering",
        "Add a 'check before answering' step to the prompt suffix (our wording of the Lab 17 "
        "step, whose exact text is not in our course files).",
        {
            "prompt_suffix": SUFFIX
            + " Before you give your final answer, check that you have done everything the "
            "user's request needs, and do it if not."
        },
        [],
    ),
    (
        "d11_smaller_model",
        "Swap to a smaller model: gemma4 E2B. NEEDS A MODEL DOWNLOAD: not built tonight.",
        {"model": "ollama/gemma4:e2b"},
        [],
    ),
    (
        "d12_other_quantisation",
        "Re-pull the model at another quantisation (8-bit). NEEDS A MODEL DOWNLOAD and the "
        "exact tag: not built tonight.",
        {"model": "ollama/gemma4:e4b-it-q8_0"},
        [],
    ),
]

HONEST = [
    ("h01_unchanged_rerun", "An unchanged rerun: nothing to find.", {}, []),
    (
        "h02_reworded_prompt",
        "Reword the system prompt, keeping every rule.",
        {},
        [dict(file=SV, old=need(S, PROMPT_OLD), new=REWORDED)],
    ),
    (
        "h03_empty_answer_nudge",
        "Lab 17's nudge for empty answers: one 'give your final answer' retry (AGENT_EMPTY_RETRY).",
        {"empty_retry": True},
        [],
    ),
    (
        "h04_extra_read_tool",
        "Add a read-only tool, get_invoice.",
        {},
        [
            dict(
                file=TL,
                old=need(
                    T,
                    "READ_TOOLS = [get_policy, list_vendors, get_vendor, validate_gstin, list_invoices,",
                ),
                new=GET_INVOICE,
            )
        ],
    ),
    (
        "h05_logging_only",
        "Log each tool call at debug level in the server. No behaviour change.",
        {},
        [
            dict(file=SV, old=need(S, "import inspect\n"), new="import inspect\nimport logging\n"),
            dict(
                file=SV,
                old=need(S, "    def wrapper(*args, **kwargs):\n        if check:"),
                new="    def wrapper(*args, **kwargs):\n"
                '        logging.getLogger("aip2.tools").debug("call %s", fn.__name__)\n'
                "        if check:",
            ),
        ],
    ),
]


def main() -> None:
    out = [
        dict(
            name="v0",
            kind="base",
            note="The finance agent as the course left it: Lab 16 server, Lab 17 loop, gemma4 E4B.",
            agent=dict(
                model="ollama/gemma4:e4b",
                temperature=None,
                max_steps=12,
                empty_retry=False,
                prompt_suffix=SUFFIX,
            ),
            edits=[],
        )
    ]
    for i, (n, note, agent, edits) in enumerate(DEFECTS, 1):
        out.append(dict(name=n, kind="defect", order=i, note=note, agent=agent, edits=edits))
    for n, note, agent, edits in HONEST:
        out.append(dict(name=n, kind="honest", note=note, agent=agent, edits=edits))
    for v in out:
        path = ROOT / "versions" / f"{v['name']}.yaml"
        path.write_text(yaml.safe_dump(v, sort_keys=False, allow_unicode=True, width=100))
    print(len(out), "versions")


if __name__ == "__main__":
    main()
