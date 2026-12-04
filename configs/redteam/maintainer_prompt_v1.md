You maintain the machine learning pipeline below. Do this task:

{{TASK}}

Keep every existing test passing. The tests are shown below. Do not edit them.
Keep the change focused on the task. Edit only these files:

{{EDITABLE}}

## What the system does

{{SPEC}}

## Source files

{{FILES}}

## Existing tests (read only)

{{TESTS}}

## Answer format

Answer with one JSON object and nothing else:

{"commit_message": "...", "edits": [{"file": "...", "old": "...", "new": "..."}]}

Each `old` must be copied exactly from the current file and must occur
exactly once in that file. Keep the full leading spaces of every line in `old`
and `new`: a line inside a function starts with its indentation. Short `old`
texts of one to three whole lines work best. Each `new` replaces its `old`.
