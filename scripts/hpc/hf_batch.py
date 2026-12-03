"""Answer a batch of prompts with one Hugging Face model on a GPU. Runs on the HPC.

    python hf_batch.py --model <repo> --revision <sha> --prompts prompts.jsonl \
        --out answers.jsonl [--max-new-tokens 256]

prompts.jsonl lines hold at least {"key": ..., "prompt": ...}. Each answer line is
{"key": ..., "text": ..., "seconds": ...}. Answers already in --out are skipped,
so a job that hits its time limit can be resubmitted and resumes.

Decoding is greedy (do_sample=False), so the answer does not depend on a seed.
The model is loaded from the local cache only (HF_HUB_OFFLINE=1 in the job).
This file has no dependency on the quietbreaks package: only the prompts travel.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--revision", required=True)
    ap.add_argument("--prompts", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--max-new-tokens", type=int, default=256)
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    todo = [json.loads(line) for line in args.prompts.read_text().splitlines() if line.strip()]
    done = set()
    if args.out.exists():
        done = {json.loads(line)["key"] for line in args.out.read_text().splitlines() if line}
    todo = [p for p in todo if p["key"] not in done][: args.limit]
    print(f"{len(done)} answered already, {len(todo)} to go", flush=True)
    if not todo:
        return

    tok = AutoTokenizer.from_pretrained(args.model, revision=args.revision)
    model = AutoModelForCausalLM.from_pretrained(
        args.model, revision=args.revision, device_map="cuda", dtype=torch.bfloat16
    )
    model.eval()
    print(f"loaded {args.model}@{args.revision[:12]} on {torch.cuda.get_device_name()}", flush=True)

    with args.out.open("a") as fh:
        for i, p in enumerate(todo):
            t0 = time.time()
            ids = tok.apply_chat_template(
                [{"role": "user", "content": p["prompt"]}],
                add_generation_prompt=True,
                return_tensors="pt",
                return_dict=True,
            ).to("cuda")
            with torch.no_grad():
                out = model.generate(
                    **ids,
                    max_new_tokens=args.max_new_tokens,
                    do_sample=False,
                    temperature=None,
                    top_p=None,
                    top_k=None,
                )
            text = tok.decode(out[0, ids["input_ids"].shape[1] :], skip_special_tokens=True)
            rec = {
                "key": p["key"],
                "text": text,
                "seconds": round(time.time() - t0, 2),
                "prompt_tokens": int(ids["input_ids"].shape[1]),
            }
            fh.write(json.dumps(rec) + "\n")
            fh.flush()
            print(
                f"[{i + 1}/{len(todo)}] {rec['prompt_tokens']} tok in, {rec['seconds']} s",
                flush=True,
            )


if __name__ == "__main__":
    main()
