#!/usr/bin/env python3
"""Outcome-reward RL on the agent's OWN pool rollouts (owner 2026-11-30: "do online RL"). Runs on a Colab GPU.

Data: episode JSONs written by eval/pool/run_pool.py (Main sampled several times per task instance, exact state checker
-> success 0/1). Episodes are grouped by (rollout folder, template, instance); only groups with mixed outcomes are used.
Advantage per episode A = (r - mean_group) / (std_group + 1e-6) (GRPO). Every step of an episode is one sample: the
prompt is exactly what the model saw (v4 system prompt + the step's recorded user text + its screenshot), the
completion is the step's intent (reasoning) and action JSON, as in the SFT rows. A failed episode's final "complete"
(a false done) therefore gets a negative advantage: the signal SFT never uses.

Objective per completion token (GRPO with the reference as the old policy, one pass):
  ratio = exp(logp - logp_ref); loss = -min(ratio*A, clip(ratio, 1-eps, 1+eps)*A) + beta * (exp(d) - d - 1), d = logp_ref - logp
Model: Main (pinned revision) + a fresh LoRA r16/alpha32 on the language model; adapter disabled == Main == reference.
Usage: python online_rl_vlm.py --rollouts <dir> [<dir> ...] --out <dir> [--lr 1e-5 --beta 0.01 --max_samples N]
"""
import argparse
import collections
import glob
import json
import math
import os
import random
import sys
import time

import torch
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import agent_format as af  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--rollouts", nargs="+", required=True)
p.add_argument("--out", required=True)
p.add_argument("--model_id", default="experimentalmachines/LFM3-VL-2B-MobileAgent")
p.add_argument("--model_revision", default="0a159c96c37b915d9c29252c07e5275ae74ee0ec")
p.add_argument("--lr", type=float, default=1e-5)
p.add_argument("--beta", type=float, default=0.01)
p.add_argument("--eps", type=float, default=0.2)
p.add_argument("--grad_accum", type=int, default=32)
p.add_argument("--lora_r", type=int, default=16)
p.add_argument("--lora_alpha", type=int, default=32)
p.add_argument("--target_regex", default=r".*language_model.*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|in_proj|out_proj|w1|w2|w3)")
p.add_argument("--max_samples", type=int, default=0, help="smoke test: use only this many samples")
p.add_argument("--templates", default="", help="optional comma-separated template filter")
p.add_argument("--seed", type=int, default=7)
a = p.parse_args()
random.seed(a.seed)
os.makedirs(a.out, exist_ok=True)
log = open(os.path.join(a.out, "train.log"), "a")


def say(*x):
    s = " ".join(str(y) for y in x)
    print(s, flush=True)
    log.write(s + "\n")
    log.flush()


# ---- data: mixed-outcome groups of the agent's own attempts
keep_t = set(filter(None, a.templates.split(",")))
groups = collections.defaultdict(list)
for d in a.rollouts:
    for f in glob.glob(os.path.join(d, "*.json")):
        try:
            e = json.load(open(f))
        except Exception:
            continue
        if e.get("success") is None or e.get("split") != "train" or str(e.get("ended_by", "")).startswith("agent_error"):
            continue
        if keep_t and e["template"] not in keep_t:
            continue
        if not e["steps"] or not all(s.get("img") and s.get("action") and s.get("text") for s in e["steps"]):
            continue
        e["_dir"] = d
        groups[(d, e["template"], e["id"].split("__")[1])].append(e)
samples, stats = [], collections.Counter()
for k, es in groups.items():
    rs = [1.0 if e["success"] else 0.0 for e in es]
    if len(es) < 2 or min(rs) == max(rs):
        continue
    mu = sum(rs) / len(rs)
    sd = math.sqrt(sum((r - mu) ** 2 for r in rs) / len(rs))
    stats["groups"] += 1
    for e, r in zip(es, rs):
        A = (r - mu) / (sd + 1e-6)
        stats["episodes_pos" if A > 0 else "episodes_neg"] += 1
        for s in e["steps"]:
            samples.append({"img": os.path.join(e["_dir"], s["img"]), "text": s["text"], "intent": s.get("intent") or "",
                            "action": s.get("action_str") or af.action_to_str(s["action"]), "A": A,
                            "n": len(e["steps"]), "id": e["id"], "i": s["i"]})
random.shuffle(samples)
if a.max_samples:
    samples = samples[:a.max_samples]
say(f"[{time.strftime('%H:%M:%S')}] groups {stats['groups']}  episodes +{stats['episodes_pos']} -{stats['episodes_neg']}  "
    f"samples {len(samples)}")
json.dump({"stats": dict(stats), "n_samples": len(samples), "args": vars(a)}, open(os.path.join(a.out, "data.json"), "w"), indent=1)

# ---- model
from peft import LoraConfig, get_peft_model  # noqa: E402
from transformers import AutoModelForImageTextToText, AutoProcessor  # noqa: E402

proc = AutoProcessor.from_pretrained(a.model_id, revision=a.model_revision, trust_remote_code=True,
                                     size={"shortest_edge": 256 * 256, "longest_edge": af.MAX_PIXELS})
model = AutoModelForImageTextToText.from_pretrained(a.model_id, revision=a.model_revision, dtype=torch.bfloat16,
                                                    trust_remote_code=True, attn_implementation="sdpa").to("cuda")
model.gradient_checkpointing_enable()
model.enable_input_require_grads()
model = get_peft_model(model, LoraConfig(r=a.lora_r, lora_alpha=a.lora_alpha, lora_dropout=0.0,
                                         target_modules=a.target_regex, task_type="CAUSAL_LM"))
model.print_trainable_parameters()
opt = torch.optim.AdamW([q for q in model.parameters() if q.requires_grad], lr=a.lr, weight_decay=0.0)
SYS = af.PROMPTS["v4"]


def encode(smp):
    img = Image.open(smp["img"]).convert("RGB")
    user = {"role": "user", "content": [{"type": "image"}, {"type": "text", "text": smp["text"]}]}
    prompt = proc.apply_chat_template([{"role": "system", "content": SYS}, user], add_generation_prompt=True, tokenize=False)
    full = proc.apply_chat_template([{"role": "system", "content": SYS}, user,
                                     {"role": "assistant", "content": smp["action"], "reasoning_content": smp["intent"]}],
                                    tokenize=False)
    assert full.startswith(prompt), "chat template: the prompt is not a prefix of the full conversation"
    enc = proc(text=[full], images=[[img]], return_tensors="pt")
    n_prompt = proc(text=[prompt], images=[[img]], return_tensors="pt")["input_ids"].shape[1]
    return {k: v.to("cuda") for k, v in enc.items()}, n_prompt


def token_logps(m, enc, n_prompt):
    out = m(**enc)
    logits = out.logits[:, n_prompt - 1:-1, :].float()
    tgt = enc["input_ids"][:, n_prompt:]
    return torch.log_softmax(logits, dim=-1).gather(-1, tgt.unsqueeze(-1)).squeeze(-1)  # [1, T]


model.train()
t0, acc, step, run = time.time(), 0, 0, collections.Counter()
for k, smp in enumerate(samples):
    enc, n_prompt = encode(smp)
    with torch.no_grad(), model.disable_adapter():
        ref = token_logps(model, enc, n_prompt)
    lp = token_logps(model, enc, n_prompt)
    A = torch.tensor(smp["A"], device=lp.device)
    ratio = torch.exp(lp - ref)
    pg = -torch.minimum(ratio * A, torch.clamp(ratio, 1 - a.eps, 1 + a.eps) * A)
    d = ref - lp
    kl = torch.exp(d) - d - 1
    loss = (pg + a.beta * kl).mean() / smp["n"] / a.grad_accum * 8  # equal weight per episode (~8 steps)
    loss.backward()
    run["loss"] += float(loss) * a.grad_accum
    run["kl"] += float(kl.mean())
    run["n"] += 1
    acc += 1
    if acc == a.grad_accum or k == len(samples) - 1:
        torch.nn.utils.clip_grad_norm_([q for q in model.parameters() if q.requires_grad], 1.0)
        opt.step()
        opt.zero_grad(set_to_none=True)
        acc, step = 0, step + 1
        if step % 5 == 0 or k == len(samples) - 1:
            say(f"[{time.strftime('%H:%M:%S')}] step {step}  samples {k + 1}/{len(samples)}  loss {run['loss'] / run['n']:.4f}  "
                f"kl {run['kl'] / run['n']:.5f}  {(time.time() - t0) / (k + 1):.2f}s/sample")
            run = collections.Counter()

model.save_pretrained(os.path.join(a.out, "lora"))
say("merging")
merged = model.merge_and_unload()
merged.save_pretrained(os.path.join(a.out, "merged"), safe_serialization=True)
proc.save_pretrained(os.path.join(a.out, "merged"))
say(f"[{time.strftime('%H:%M:%S')}] DONE")
open(os.path.join(a.out, "DONE"), "w").write("ok\n")
