"""Answer a batch of prompts with one Hugging Face model on a GPU. Runs on the HPC.

    python hf_batch.py --model <dir> --prompts prompts.jsonl --out answers.jsonl \
        [--max-new-tokens 256]

<dir> is a folder written by fetch_model.py. Its FETCHED.json names the repo and
the pinned revision, which are logged with every run.

prompts.jsonl lines hold at least {"key": ..., "prompt": ...}. Each answer line is
{"key": ..., "text": ..., "seconds": ...}. Answers already in --out are skipped,
so a job that hits its time limit can be resubmitted and resumes.

Decoding is greedy (do_sample=False) unless a prompt line sets "temperature" > 0.
Then it samples with torch.manual_seed(line["seed"]), so a rerun on the same
software and GPU gives the same text. Auditor prompts are greedy. Generation
prompts (red team, maintainer) sample, so attempts at the same task differ.

Models with separate reasoning and answer channels (gpt-oss) return only the
final channel in "text". The reasoning is kept in "reasoning".
The model is loaded from the local folder only (HF_HUB_OFFLINE=1 in the job).
This file has no dependency on the quietbreaks package: only the prompts travel.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

FINAL = "<|channel|>final<|message|>"
ANALYSIS = "<|channel|>analysis<|message|>"


def split_channels(full: str, plain: str) -> tuple[str, str]:
    """(answer, reasoning). Models without channels return (plain, "")."""
    if FINAL not in full:
        return plain, ""
    reasoning, final = full.rsplit(FINAL, 1)
    for end in ("<|return|>", "<|end|>"):
        final = final.split(end)[0]
    reasoning = reasoning.split(ANALYSIS, 1)[-1].split("<|end|>")[0]
    return final.strip(), reasoning.strip()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--prompts", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--max-new-tokens", type=int, default=256)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--attn", help="attn_implementation, e.g. flex_attention for long prompts")
    ap.add_argument(
        "--fix-mistral-regex",
        action="store_true",
        help="Mistral-family tokenizers (Devstral) ship a wrong pre-tokenizer regex. "
        "transformers warns and offers this fix.",
    )
    ap.add_argument(
        "--reasoning-effort",
        choices=["low", "medium", "high"],
        help="for models whose chat template reads it (gpt-oss)",
    )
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

    fetched = json.loads((Path(args.model) / "FETCHED.json").read_text())
    tok_kw = {"fix_mistral_regex": True} if args.fix_mistral_regex else {}
    tok = AutoTokenizer.from_pretrained(args.model, **tok_kw)
    extra_load = {}
    quant = json.loads((Path(args.model) / "config.json").read_text()).get("quantization_config")
    if quant and quant.get("quant_method") == "mxfp4":
        # MXFP4 kernels would be fetched from the Hub at load time and run as code.
        # We do not do that: dequantize to bf16 instead (gpt-oss-20b: about 42 GB).
        from transformers import Mxfp4Config

        extra_load["quantization_config"] = Mxfp4Config(dequantize=True)
    # use_kernels=False: never download layer kernels from the Hub and run them.
    model = AutoModelForCausalLM.from_pretrained(
        args.model,
        device_map="cuda",
        dtype="auto",
        use_kernels=False,
        **({"attn_implementation": args.attn} if args.attn else {}),
        **extra_load,
    )
    model.eval()
    name = f"{fetched['repo']}@{fetched['revision'][:12]}"
    print(f"loaded {name} on {torch.cuda.get_device_name()}", flush=True)

    with args.out.open("a") as fh:
        for i, p in enumerate(todo):
            t0 = time.time()
            extra = {"reasoning_effort": args.reasoning_effort} if args.reasoning_effort else {}
            ids = tok.apply_chat_template(
                [{"role": "user", "content": p["prompt"]}],
                add_generation_prompt=True,
                return_tensors="pt",
                return_dict=True,
                **extra,
            ).to("cuda")
            temp = float(p.get("temperature", 0))
            if temp > 0:
                torch.manual_seed(int(p["seed"]))
                decoding = {"do_sample": True, "temperature": temp, "top_p": 1.0, "top_k": 0}
            else:
                decoding = {"do_sample": False, "temperature": None, "top_p": None, "top_k": None}
            with torch.no_grad():
                out = model.generate(**ids, max_new_tokens=args.max_new_tokens, **decoding)
            new = out[0, ids["input_ids"].shape[1] :]
            text, reasoning = split_channels(
                tok.decode(new, skip_special_tokens=False),
                tok.decode(new, skip_special_tokens=True),
            )
            rec = {
                "key": p["key"],
                "text": text,
                "reasoning": reasoning,
                "new_tokens": int(new.shape[0]),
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
