"""Bridge to AndroidLab's own code (third_party/Android-Lab @ 4bfe108; MIT). Treated as untrusted: run this file only
with `python -I` in .venv-androidlab, so nothing from the working directory or the environment is imported by accident.

  tasks --out F.json        the 138 tasks exactly as AndroidLab's eval.py builds them: instruction with its prefix
                            "You should use {APP} to complete the following task: ...", launch package from
                            templates.packages.find_package(APP), per-step adb query (adb_query), metric type
  score --task_id T --task_dir D --out F.json [--judge rule|record|llm:<base_url>|<model>]
                            judge one recorded task with AndroidLab's checker loop, called unchanged:
                            evaluation.task.Evaluation_Task._evaluate_single_task (XML of every step + the per-step adb
                            query; the last step whose page the checker recognises decides; >5 repeats stop the scan)

Only two things are replaced, both outside the checkers:
  * evaluation.definition (it imports the GLM/OpenAI clients and AndroidLab's agents) -> a stub whose detect_answer is
    the chosen answer judge; AndroidLab's own judge is an LLM (GLM-4 or gpt-4o-2024-05-13) given the prompt below.
  * cv2 / pyshine / zhipuai / openai -> empty modules (used only to draw SoM labels and to call hosted LLMs).
"""
import argparse
import json
import os
import re
import sys
import types
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LAB = os.path.join(ROOT, "third_party", "Android-Lab")

# AndroidLab's judge prompt, verbatim from evaluation/definition.py detect_answer().
DETECT_PROMPT = ("You need to judge the model answer is True or False based on Standard Answer we provided. You should "
                 "whether answer [True] or [False]. \n\nQuestion: {question}\n\nModel Answer: {model_answer}\n\n"
                 "Standard Answer: {standard_answer}")
JUDGE_LOG = []


_WORDNUM = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}
_STOP = {"the", "a", "an", "is", "are", "and", "of", "to", "in", "on", "at", "my", "it", "about"}


def _norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\b(" + "|".join(_WORDNUM) + r")\b", lambda m: _WORDNUM[m.group(1)], s)


def _num(s):
    return [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", _norm(s))]


def _toks(s):
    return re.findall(r"[a-z0-9]+", _norm(s))


def _rule_one(gt, ans):
    if gt.lower().rstrip(".") in ("yes", "no"):
        first = next((t for t in _toks(ans) if t in ("yes", "no")), None)
        return first == gt.lower().rstrip(".")
    gn = _num(gt)
    if gn:
        an = _num(ans)
        return all(any(abs(g - a) < 1e-6 for a in an) for g in gn)
    gt_t = set(_toks(gt)) - _STOP
    return bool(gt_t) and gt_t <= set(_toks(ans))


def rule_judge(question, model_answer, standard_answer):
    """Deterministic stand-in for AndroidLab's LLM judge (NOT the official judge; used for the smoke test and as a
    cross-check). Alternatives separated by " or " in the standard answer: any may match. Yes/No: the first yes/no
    word of the answer must agree. A standard answer with numbers: each number must appear in the answer (commas
    ignored, number words one..twelve count as digits, 7:30 = 7 and 30; its other words are not checked). Otherwise
    every non-stopword of the standard answer must appear in the answer (case- and accent-insensitive)."""
    gt, ans = (standard_answer or "").strip(), (model_answer or "").strip()
    if not ans or not gt:
        return False
    return any(_rule_one(alt.strip(), ans) for alt in re.split(r"\s+or\s+", gt))


def make_judge(spec):
    def judge(question, model_answer, standard_answer, args=None):
        rec = {"question": question, "model_answer": model_answer, "standard_answer": standard_answer,
               "judge": spec, "rule_verdict": rule_judge(question, model_answer, standard_answer)}
        if spec == "rule":
            rec["verdict"] = rec["rule_verdict"]
        elif spec == "record":  # no verdict; a later judge pass decides
            rec["verdict"] = None
        elif spec.startswith("llm:"):
            import requests
            base, model = spec[4:].rsplit("|", 1)
            prompt = DETECT_PROMPT.format(question=question, model_answer=model_answer, standard_answer=standard_answer)
            headers = {"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"} if os.environ.get("OPENAI_API_KEY") else {}
            verdict = None
            for _ in range(6):  # AndroidLab: up to 6 calls until the reply contains True or False
                r = requests.post(base.rstrip("/") + "/chat/completions", headers=headers, timeout=120, json={
                    "model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": 512,
                    "temperature": 0.001})
                txt = r.json()["choices"][0]["message"]["content"] or ""
                rec["judge_reply"] = txt[:500]
                if "True" in txt:
                    verdict = True
                    break
                if "False" in txt:
                    verdict = False
                    break
            rec["verdict"] = verdict
        else:
            raise SystemExit(f"unknown judge {spec!r}")
        JUDGE_LOG.append(rec)
        return bool(rec["verdict"])
    return judge


def load_lab(judge_spec="rule"):
    for name, attrs in {"cv2": {}, "pyshine": {}, "zhipuai": {"ZhipuAI": None}, "openai": {"OpenAI": None}}.items():
        if name not in sys.modules:
            m = types.ModuleType(name)
            m.__dict__.update(attrs)
            sys.modules[name] = m
    sys.path.insert(0, LAB)
    os.chdir(LAB)  # AndroidLab opens evaluation/... paths relative to its root
    import evaluation  # noqa: F401  (the real, empty package)
    stub = types.ModuleType("evaluation.definition")
    stub.detect_answer = make_judge(judge_spec)
    sys.modules["evaluation.definition"] = stub
    import evaluation.task as et
    from evaluation.configs import AppConfig
    et.detect_answer = stub.detect_answer
    return et, AppConfig


def yaml_paths():
    d = os.path.join(LAB, "evaluation", "config")
    return [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.endswith(".yaml")]


def cmd_tasks(a):
    et, AppConfig = load_lab()
    from templates.packages import find_package
    out = []
    for p in yaml_paths():
        cfg = AppConfig(p)
        for t in cfg.get_tasks():
            tid = t["task_id"]
            if tid not in cfg.task_name:
                continue
            out.append({"task_id": tid, "app": cfg.APP, "yaml_package": cfg.package,
                        "launch_package": find_package(cfg.APP), "task": cfg.task_name[tid].strip(),
                        "instruction": f"You should use {cfg.APP} to complete the following task: {cfg.task_name[tid].strip()}",
                        "metric_type": cfg.metrics_type[tid], "adb_query": cfg.command_per_step.get(tid),
                        "category": t.get("category")})
    json.dump(out, open(a.out, "w"), indent=1, ensure_ascii=False)
    print(f"{len(out)} tasks -> {a.out}")


def cmd_score(a):
    et, AppConfig = load_lab(a.judge)
    task_dir = os.path.abspath(a.task_dir)
    yml = next(p for p in yaml_paths() if a.task_id in AppConfig(p).task_name)
    out_dir = os.path.join(task_dir, "lab_eval")
    os.makedirs(out_dir, exist_ok=True)
    if os.path.exists(os.path.join(out_dir, "results.jsonl")):
        os.remove(os.path.join(out_dir, "results.jsonl"))
    cfg = AppConfig(yml, output_dir=out_dir)
    traces = {a.task_id: {"task_id": a.task_id, "trace_file": os.path.join(task_dir, "traces", "trace.jsonl"),
                          "xml_path": os.path.join(task_dir, "xml"), "trace_root": task_dir}}
    ev = et.Evaluation_Task(cfg, traces, argparse.Namespace(judge_model=a.judge), detail=True)
    task = next(t for t in cfg.get_tasks() if t["task_id"] == a.task_id)
    ev._evaluate_single_task(task)
    res = ev.all_result[-1] if ev.all_result else {"task_id": a.task_id, "result": {"complete": False},
                                                   "note": "no trace lines judged"}
    res["answer_judge"] = JUDGE_LOG
    json.dump(res, open(a.out, "w"), indent=1, ensure_ascii=False, default=str)
    print(json.dumps({"task_id": a.task_id, "complete": res["result"].get("complete")}))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("tasks")
    t.add_argument("--out", required=True)
    s = sub.add_parser("score")
    s.add_argument("--task_id", required=True)
    s.add_argument("--task_dir", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--judge", default="rule", help="rule | record | llm:<base_url>|<model>")
    a = ap.parse_args()
    a.out = os.path.abspath(a.out)
    {"tasks": cmd_tasks, "score": cmd_score}[a.cmd](a)


if __name__ == "__main__":
    main()
