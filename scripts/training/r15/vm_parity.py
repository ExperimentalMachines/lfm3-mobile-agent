"""Training/serving parity (agy reviews 2026-11-30): the same inputs through the trained weights in PyTorch (BF16,
Hugging Face processor, as in training) and through the served Q8_0 GGUF (llama.cpp, as in every rollout and eval).
Inputs: N rows of the candidate's own training rows (the model saw them: both runtimes should reproduce the target).
Reports: action-type agreement HF vs GGUF, tap distance, and each runtime's agreement with the training target.
Usage (on the training VM): python vm_parity.py <merged_dir> <rows.parquet> <server_url> <n> <out.json>"""
import base64
import io
import json
import math
import random
import sys
import time

import pyarrow.parquet as pq
import requests
import torch
from PIL import Image
from transformers import AutoModelForImageTextToText, AutoProcessor

merged, rows_path, url, n, out = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5]
rows = pq.read_table(rows_path).to_pylist()
rng = random.Random(3)
rows = rng.sample(rows, min(n, len(rows)))
proc = AutoProcessor.from_pretrained(merged, trust_remote_code=True,
                                     size={"shortest_edge": 256 * 256, "longest_edge": 880 * 880})
model = AutoModelForImageTextToText.from_pretrained(merged, dtype=torch.bfloat16, trust_remote_code=True).to("cuda").eval()


def parse(txt):
    t = txt.split("</think>")[-1].strip()
    i, j = t.find("{"), t.rfind("}")
    try:
        return json.loads(t[i:j + 1]) if i >= 0 else None
    except Exception:
        return None


def same(a, b):
    if not a or not b or a.get("action_type") != b.get("action_type"):
        return False, None
    if "point_2d" in a and "point_2d" in b:
        d = math.dist(a["point_2d"], b["point_2d"])
        return d <= 60, round(d, 1)
    keys = [k for k in a if k != "action_type"]
    return all(str(a.get(k)).strip().lower() == str(b.get(k)).strip().lower() for k in keys), None


res = []
for r in rows:
    msgs = r["messages"]
    sys_txt, user_txt = msgs[0]["content"], msgs[1]["content"]
    gt = json.loads(msgs[2]["content"]) if isinstance(msgs[2]["content"], str) else msgs[2]["content"]
    img = Image.open(io.BytesIO(r["images"][0]["bytes"])).convert("RGB")
    chat = [{"role": "system", "content": sys_txt},
            {"role": "user", "content": [{"type": "image"}, {"type": "text", "text": user_txt}]}]
    prompt = proc.apply_chat_template(chat, add_generation_prompt=True, tokenize=False)
    inp = proc(text=[prompt], images=[[img]], return_tensors="pt").to("cuda")
    with torch.no_grad():
        o = model.generate(**inp, max_new_tokens=256, do_sample=False)
    hf_txt = proc.batch_decode(o[:, inp["input_ids"].shape[1]:], skip_special_tokens=False)[0]
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    payload = {"model": "local", "messages": [{"role": "system", "content": sys_txt}, {"role": "user", "content": [
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()}},
        {"type": "text", "text": user_txt}]}], "temperature": 0.0, "max_tokens": 256,
        "chat_template_kwargs": {"enable_thinking": True}}
    m = requests.post(url + "/v1/chat/completions", json=payload, timeout=300).json()["choices"][0]["message"]
    gg_txt = (m.get("reasoning_content") or "") + "</think>" + (m.get("content") or "")
    a_hf, a_gg = parse(hf_txt), parse(gg_txt)
    s_hg, d_hg = same(a_hf, a_gg)
    s_h, _ = same(a_hf, gt)
    s_g, _ = same(a_gg, gt)
    res.append({"hf": a_hf, "gguf": a_gg, "gt": gt, "hf_eq_gguf": s_hg, "dist": d_hg, "hf_eq_gt": s_h, "gguf_eq_gt": s_g,
                "img_size": img.size, "hf_image_tokens": int((inp["input_ids"] == proc.tokenizer.convert_tokens_to_ids("<image>")).sum())
                if "<image>" in proc.tokenizer.get_vocab() else None,
                "gguf_prompt_tokens": None})
    print(len(res), res[-1]["hf_eq_gguf"], res[-1]["hf_eq_gt"], res[-1]["gguf_eq_gt"], flush=True)
N = len(res)
summ = {"n": N, "hf_eq_gguf": sum(x["hf_eq_gguf"] for x in res) / N, "hf_eq_gt": sum(x["hf_eq_gt"] for x in res) / N,
        "gguf_eq_gt": sum(x["gguf_eq_gt"] for x in res) / N,
        "type_agree": sum(1 for x in res if x["hf"] and x["gguf"] and x["hf"].get("action_type") == x["gguf"].get("action_type")) / N,
        "median_tap_dist": sorted(x["dist"] for x in res if x["dist"] is not None)[len([x for x in res if x["dist"] is not None]) // 2]
        if any(x["dist"] is not None for x in res) else None}
json.dump({"summary": summ, "results": res}, open(out, "w"), indent=1, default=str)
print("SUMMARY", json.dumps(summ), flush=True)
