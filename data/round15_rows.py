"""Round 15 training rows from verified pool rollouts (docs/preregistrations/round-15-verified-own-rollouts.md).

Input: attempt JSONs + step screenshots written by eval/pool/run_pool.py. Only TRAIN-split templates are used.
Rows (v4 prompt, the model's OWN history, exactly the text it saw at run time):

  success   every step of kept verified-successful attempts. Per task instance at most 2 successes (shortest first,
            distinct action sequences); per template at most --cap trajectories. Attempts with an unparseable
            step are not kept.
  fork      for a FAILED attempt of an instance that also has a success: the last step whose screen matches a
            screen of a successful attempt (same instance) where the two chose different actions. Target = the
            successful attempt's action and intent; context = the failed attempt's own history. This is the
            verified "not done yet" / "leave the loop" / "answer correctly" label (UI-Voyager-style fork point).

Writes <out>/rows.parquet (same schema as the other SFT row sets: images [{bytes,path}], messages
[{role,content,reasoning_content}]) and <out>/manifest.json with counts per kind/template.
Usage: .venv-data/bin/python data/round15_rows.py --rollouts results/round15/rollouts/main_q8_* --out data/round15/rows_v1
"""
import argparse
import glob
import hashlib
import io
import json
import re
import os
import sys
from collections import Counter, defaultdict

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "train"))
import agent_format as af  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eval", "pool"))
from registry import BY_NAME  # noqa: E402  (all task modules: tasks.BY_NAME has only the base ones)


def canonical(e, action):
    """Teacher answers become the task's canonical answer text (e.g. "570", not "The result of ... is 570")."""
    if e.get("teacher") and action.get("action_type") == "answer":
        if BY_NAME[e["template"]].answer and str(e["template"]).startswith("fd_"):
            return action  # app coverage: no canonical answer; the judge checked this one against the screen
        if BY_NAME[e["template"]].answer:
            return {**action, "text": str(BY_NAME[e["template"]].positive(None, e["params"]))}
        return {"action_type": "status", "goal_status": "complete"}  # MAI-UI sometimes ends an action task with "answer"
    return action

ap = argparse.ArgumentParser()
ap.add_argument("--rollouts", nargs="+", required=True, help="rollout run directories")
ap.add_argument("--out", required=True)
ap.add_argument("--cap", type=int, default=10, help="max successful trajectories per template")
ap.add_argument("--per_instance", type=int, default=2)
ap.add_argument("--match", type=float, default=3.0, help="max mean abs diff (0-255) of 72x160 grey thumbnails")
ap.add_argument("--exclude", nargs="*", default=[], help="JSON lists of {episode_id, step_idx} rows reviewers marked wrong")
ap.add_argument("--intents", nargs="*", default=[], help="JSON lists of {episode_id, step_idx, intent} rewritten intents")
ap.add_argument("--rec_cap", type=int, default=10, help="max verified recovery attempts per template")
ap.add_argument("--wait_mismatch", action="store_true",
                help="2026-12-01 row review (batch d): also drop rows whose intent says to wait for a loading/splash screen while the action is not a wait")
ap.add_argument("--judged", nargs="*", default=[],
                help="app-coverage verdict files (analysis/fdroid_judge.py; key = <id>__<folder name>): their check is "
                     "undecided (None) and the judge's 'success' decides; 'failure'/'uncertain' count as failures")
ap.add_argument("--dedup", type=int, default=0,
                help="keep at most N rows per cluster of (template, same action, same screen); 0 = off (round 1). "
                     "Round-1 data had 59%% near-duplicate rows (2026-11-29)")
a = ap.parse_args()

_verdicts = {}
for f in a.judged:
    for x in json.load(open(f)):
        _verdicts[x["key"]] = x["verdict"]
eps, _ids = [], set()
for d in a.rollouts:
    for f in sorted(glob.glob(os.path.join(d, "*.json"))):
        e = json.load(open(f))
        e["_dir"] = d
        if str(e.get("template", "")).startswith("fd_") and e.get("success") is None:  # app coverage: judged
            v = _verdicts.get(e["id"] + "__" + os.path.basename(d.rstrip("/")))
            e["success"] = None if v is None else (v == "success")
            e["judge"] = v
        if e["id"] in _ids:  # the same attempt id run again on another host or in another run (858 ids at 11-29 22:15
            # PHT): a different attempt; keep it apart (rows, reviews and episode grouping key on the id; the first
            # directory listed keeps the plain id, so reviews of earlier builds still apply to it)
            e["id"] = f"{e['id']}~{hashlib.md5(d.encode()).hexdigest()[:4]}"
        _ids.add(e["id"])
        eps.append(e)
train = [e for e in eps if e["split"] == "train" and e["success"] is not None
         and not str(e["ended_by"]).startswith("agent_error")]  # infrastructure failures are not model decisions
rec_eps = [e for e in train if e.get("recovery")]  # round-2 recovery attempts (eval/pool/run_recovery.py): own path below
train = [e for e in train if not e.get("recovery")]
print(f"attempts: {len(eps)} total, {len(train)} train-split with a verdict, {len(rec_eps)} recovery", flush=True)

_thumb_cache = {}


def thumb(e, s):
    k = (e["_dir"], s["img"])
    if k not in _thumb_cache:
        im = Image.open(os.path.join(e["_dir"], s["img"])).convert("L")
        w, h = im.size
        im = im.crop((0, int(h * 0.04), w, h))  # drop the status bar (clock, icons)
        _thumb_cache[k] = np.asarray(im.resize((72, 160)), dtype=np.float32)
    return _thumb_cache[k]


def same_screen(e1, s1, e2, s2):
    return float(np.abs(thumb(e1, s1) - thumb(e2, s2)).mean()) <= a.match


def _full(e, s, cache):
    k = (e["_dir"], s["img"])
    if k not in cache:
        im = Image.open(os.path.join(e["_dir"], s["img"])).convert("L")
        w, h = im.size
        cache[k] = np.asarray(im.crop((0, int(h * 0.04), w, h)), dtype=np.int16)  # full resolution, no status bar
    return cache[k]


def identical(e1, s1, e2, s2, cache=None):
    """Strict: the same screen at full resolution (at most 20 pixels differ by more than 40 grey levels; JPEG noise is
    smaller). same_screen() (mean difference of 72x160 thumbnails <= --match) cannot see typed text, a toggled switch or
    a ticked box, so cycles and no-op taps judged with it dropped real steps (2026-11-29 21:45 PHT: 1017 of the trial
    build's demonstration rows)."""
    if not same_screen(e1, s1, e2, s2):
        return False
    cache = {} if cache is None else cache
    x, y = _full(e1, s1, cache), _full(e2, s2, cache)
    return x.shape == y.shape and int((np.abs(x - y) > 40).sum()) <= 20


def changed(e, i):
    """Did step i's action visibly change the screen (compared with the next step's pre-action screen)?"""
    st = e["steps"]
    if i + 1 >= len(st) or not (st[i].get("img") and st[i + 1].get("img")):
        return True  # the last step (done / answer) or unknown: keep
    return float(np.abs(thumb(e, st[i]) - thumb(e, st[i + 1])).mean()) > 1.0


def detour(e, i):
    """Step i was undone at once: the next action is "back" and the screen after it equals the screen before step i."""
    st = e["steps"]
    if i + 2 >= len(st) or not st[i + 2].get("img"):
        return False
    return (st[i + 1].get("action") or {}).get("action_type") == "navigate_back" and identical(e, st[i], e, st[i + 2])


def useful(e, i):
    """Drop a scroll or wait that changed nothing (a wasted step), and any step undone at once by "back". Taps are not
    judged by screen change: toggling a star, a pin or a radio button changes only a few pixels (review round 2)."""
    st = e["steps"]
    t = (st[i].get("action") or {}).get("action_type")
    if t in ("scroll", "wait") and not changed(e, i):
        return False
    if i > 0 and same_action(st[i].get("action"), st[i - 1].get("action")) and st[i].get("img") and st[i - 1].get("img") \
            and float(np.abs(thumb(e, st[i]) - thumb(e, st[i - 1])).mean()) <= 1.0:
        return False  # repeats the previous action on an unchanged screen: a loop step (review round 2)
    return not detour(e, i)


def same_action(x, y):
    if not x or not y or x.get("action_type") != y.get("action_type"):
        return False
    if x["action_type"] in af.POINT_TYPES:
        (x1, y1), (x2, y2) = x["point_2d"], y["point_2d"]
        return abs(x1 - x2) <= 40 and abs(y1 - y2) <= 40
    return {k: v for k, v in x.items() if k != "action_type"} == {k: v for k, v in y.items() if k != "action_type"}


def clean(e):
    return all(s.get("action") and not s.get("error") and s.get("img") and s.get("text") for s in e["steps"])


def row(e, s, action, intent, kind, src=None, src_ep=None):
    a0 = action
    action = canonical(src_ep or e, action)
    if action.get("action_type") == "status" and a0.get("action_type") == "answer":
        intent = "The task is complete."
    if kind == "success" and e.get("teacher"):
        kind = "teacher"
    hist = [tuple(h) for h in s["history"]]
    app_list = s["text"].split("\n")[1][len("Installed apps: "):].split(", ")
    msgs = af.build_messages(e["goal"], hist, for_trl=True, prompt_version="v4", apps=app_list)
    assert msgs[1]["content"] == s["text"], "re-rendered user text differs from what the model saw"
    msgs.append({"role": "assistant", "content": af.action_to_str(action), "reasoning_content": intent or ""})
    for m in msgs:
        m.setdefault("reasoning_content", "")
    jpg = open(os.path.join(e["_dir"], s["img"]), "rb").read()
    return {"images": [{"bytes": jpg, "path": None}], "messages": msgs, "source": f"round15_{kind}", "split": "train",
            "episode_id": e["id"], "step_idx": s["i"], "gt_action": json.dumps(action, ensure_ascii=False),
            "is_terminal": action.get("action_type") in ("status", "answer"), "kind": kind,
            "template": e["template"], "src_episode": src or e["id"], "img_sha": hashlib.sha256(jpg).hexdigest()}


# review round 1 (2026-11-29, results/round15/review/rows_v1): a verified success must also END correctly (the agent
# said done on an action task / answered a question task), and must not have typed text that is not part of the goal
# (an unrequested habit question, an e-mail typed into a web page). Step-limit "successes" teach looping after the goal.
import re as _re


def _typed_ok(e):
    g = re.sub(r"[^a-z0-9]+", " ", e["goal"].lower())
    gd = re.sub(r"\D", "", e["goal"])
    for s in e["steps"]:
        a = s.get("action") or {}
        if a.get("action_type") == "input_text":
            t = re.sub(r"[^a-z0-9]+", " ", a.get("text", "").lower()).strip()
            td = re.sub(r"\D", "", a.get("text", ""))
            if t and t not in g and not (td and td in gd):
                return False
    return True


def ends_right(e):
    _B = BY_NAME
    want = "answer" if _B[e["template"]].answer else "status:complete"
    return e["ended_by"] == want or (e.get("teacher") and want == "status:complete" and e["ended_by"] == "answer")


# review round 2: names the goal gives must appear with the exact capitalisation; no extra Google search; contact
# label changes are invisible to the checkers that judged this data, so those two templates' successes wait for round 2
_NAME_KEY = {"habits_create": "habit", "habits_create_weekly": "habit", "habits_rename": "new", "notes_create": "title",
             "notes_checklist": "title", "files_new_folder": "folder", "settings_device_name": "name", "clock_alarm_label": "label"}
_SKIP_SUCCESS = {"contacts_edit_phone", "contacts_add_email"}


def _review2_ok(e):
    if e["template"] in _SKIP_SUCCESS:
        return False
    k = _NAME_KEY.get(e["template"])
    if k and str(e["params"].get(k, "")) not in str(e["check_info"]):
        return False
    if e["template"] == "chrome_search":
        import urllib.parse as up
        want = set(re.sub(r"[^a-z0-9 ]+", " ", e["params"]["query"].lower()).split())
        for qv in re.findall(r"search\?q=([^&'\]\s]+)", str(e["check_info"])):
            got = set(re.sub(r"[^a-z0-9 ]+", " ", up.unquote_plus(qv).lower()).split())
            if not want <= got:
                return False
    return True


_n0 = len(train)
train = [e for e in train if not e["success"] or (ends_right(e) and _typed_ok(e) and _review2_ok(e))]
_review_dropped = _n0 - len(train)

# teacher process filter (prereg 2026-11-29 03:00 PHT): drop a verified teacher demo longer than 2x the median steps of
# verified attempts of its template (Main's and the teacher's), and any teacher demo with an execution error
med = defaultdict(list)
for e in train:
    if e["success"]:
        med[e["template"]].append(e["n_steps"])
dropped = Counter()
keep = []
for e in train:
    if e.get("teacher") and e["success"]:
        m = sorted(med[e["template"]])[len(med[e["template"]]) // 2]
        if e["n_steps"] > 2 * m or any(s.get("error") for s in e["steps"]):
            dropped["teacher_process_filter"] += 1
            continue
    keep.append(e)
train = keep

by_inst = defaultdict(list)
for e in train:
    tmpl, inst = e["template"], e["id"].split("__")[1]
    by_inst[(tmpl, inst)].append(e)

rows, kept_succ, per_tmpl = [], defaultdict(list), Counter()
stats = Counter(dropped)
stats["successes_dropped_by_review_rules"] = _review_dropped
for (tmpl, inst), es in sorted(by_inst.items()):
    succ = sorted([e for e in es if e["success"] and clean(e)], key=lambda e: e["n_steps"])
    pick = []
    for e in succ:
        seq = [s["action_str"] for s in e["steps"]]
        if any(seq == [s["action_str"] for s in p["steps"]] for p in pick):
            continue
        pick.append(e)
        if len(pick) >= a.per_instance:
            break
    kept_succ[(tmpl, inst)] = pick
    stats["instances"] += 1
    stats["instances_with_success"] += bool(succ)
    stats["instances_mixed"] += bool(succ) and any(not e["success"] for e in es)

def cycle_noop_drops(e, idx):
    """Steps (among idx) that make no net progress. Cycles: steps i..j-1 when the screen before step j is identical() to
    the screen before step i (a detour that came back, e.g. scrolling a menu up and down); no-op taps: the screen after
    the tap is identical(). Used for continuation rows since review r2 and for demonstrations since 2026-11-29 19:20 PHT (Haiku
    review of Gemini demonstrations: 6/40 flagged steps, all in one scroll oscillation)."""
    st_, drop_, cache = e["steps"], set(), {}
    for a_i, i in enumerate(idx):
        for j in reversed(idx[a_i + 1:]):
            if identical(e, st_[i], e, st_[j], cache):
                drop_.update(range(i, j))
                break
    for i in idx:
        if (st_[i].get("action") or {}).get("action_type") in af.POINT_TYPES and i + 1 < len(st_) and st_[i + 1].get("img") \
                and identical(e, st_[i], e, st_[i + 1], cache):
            drop_.add(i)
    return drop_


# template caps (shortest trajectories first)
for tmpl in sorted({k[0] for k in kept_succ}):
    trajs = sorted([e for (t, _), ps in kept_succ.items() if t == tmpl for e in ps], key=lambda e: e["n_steps"])[:a.cap]
    for e in trajs:
        nav = 2 if e.get("teacher") and (e["steps"][0].get("action") or {}).get("action_type") == "scroll" else 0
        cyc = cycle_noop_drops(e, [i for i, s in enumerate(e["steps"]) if s.get("img")])
        for i, s in enumerate(e["steps"]):
            if i in cyc:
                stats["demo_rows_dropped_cycle_or_noop"] += 1
                continue
            if i < nav:  # the teacher's swipe to the app drawer + icon tap: Main launches apps with open_app (review 3)
                stats["teacher_launcher_rows_dropped"] += 1
                continue
            if not useful(e, i):
                stats["rows_dropped_noop_or_detour"] += 1
                continue
            rows.append(row(e, s, s["action"], s["intent"], "success"))
        per_tmpl[tmpl] += 1
        stats["success_trajectories"] += 1

# fork rows (review round 1): only at a TRUE fork point. The failed attempt and a verified success took the same
# actions from the same seeded start up to step j (taps within 40 units count as the same), so the phone is in the same
# state; their screens at j match; their actions at j differ. Target = the success's action at j. A looser screen-only
# match (rows_v1) gave 16 of 100 wrong rows (different hidden state: wrong form type, extra note, airplane mode).
for (tmpl, inst), es in sorted(by_inst.items()):
    succ = [e for e in es if e["success"] and clean(e) and not e.get("teacher")]  # Main-vs-Main forks only (review 3)
    if not succ:
        continue
    for f in es:
        if f["success"] or f.get("teacher"):
            continue
        best = None
        for e in succ:
            j = 0
            while j < min(len(f["steps"]), len(e["steps"])) and same_action(f["steps"][j].get("action"), e["steps"][j]["action"]):
                j += 1
            if j >= min(len(f["steps"]), len(e["steps"])):
                continue  # no divergence inside both attempts
            sf, se = f["steps"][j], e["steps"][j]
            if not (sf.get("img") and sf.get("text")) or not same_screen(f, sf, e, se) or not useful(e, j):
                continue
            if best is None or j > best[0]:
                best = (j, e)
        if best is None:
            stats["fork_no_true_fork"] += 1
            continue
        j, e = best
        rows.append(row(f, f["steps"][j], e["steps"][j]["action"], e["steps"][j]["intent"], "fork", src=e["id"], src_ep=e))
        stats["fork_rows"] += 1
        stats["fork_from_" + (f["ended_by"].split(":")[0] if f["ended_by"] else "?")] += 1

# intent/action consistency (review round 1: "Click on ..." intents on wait steps, wrong scroll direction in the intent)
# recovery rows (prereg 2026-11-29 04:34 PST): from a verified recovery attempt, the teacher's steps AFTER the replayed
# or injected mistake. Replayed steps and the mistake itself are history only, never targets. Same success rules as
# above (ends right, typed text from the goal, exact names); one attempt per (source attempt, mistake step, kind).
rec_ok = [e for e in rec_eps if e["success"] and ends_right(e) and _typed_ok(e) and _review2_ok(e)
          and not any(s.get("error") for s in e["steps"] if not s.get("replayed"))]
stats["recovery_attempts"], stats["recovery_verified"] = len(rec_eps), len(rec_ok)
per_rec, seen_rec = Counter(), set()
for e in sorted(rec_ok, key=lambda e: (e["n_steps"], e["id"])):
    k = (e["recovery"]["from"], e["recovery"].get("from_dir"), e["recovery"]["mistake_step"], e["recovery"]["kind"])
    if k in seen_rec or per_rec[e["template"]] >= a.rec_cap:
        continue
    seen_rec.add(k)
    per_rec[e["template"]] += 1
    st_, m_ = e["steps"], e["recovery"]["mistake_step"]
    # review r2 (Haiku, 6/90 wrong): continuation steps that make no net progress. Cycles: steps i..j-1 when the screen
    # before step j equals the screen before step i (a dead-end detour that came back); no-op taps: the screen after the
    # tap is unchanged (stricter than toggles' few-pixel changes)
    drop_ = cycle_noop_drops(e, [i for i, s in enumerate(st_) if not s.get("replayed") and i > m_ and s.get("img")])
    for i, s in enumerate(st_):
        if s.get("replayed") or i <= m_:
            continue
        if i in drop_:
            stats["recovery_rows_dropped_cycle_or_noop"] += 1
            continue
        if not useful(e, i):
            stats["recovery_rows_dropped_noop_or_detour"] += 1
            continue
        rows.append(row(e, s, s["action"], s["intent"], "recovery"))
        stats["recovery_rows"] += 1

_WAITY = re.compile(r"\b(wait|waiting|load|loading|loads|loaded)\b", re.I)
_kept = []
for r in rows:
    act_ = json.loads(r["gt_action"])
    it = r["messages"][2]["reasoning_content"] or ""
    if a.wait_mismatch and act_.get("action_type") != "wait" and re.match(r"\s*wait\b", it, re.I):
        stats["rows_dropped_wait_intent_mismatch"] += 1
        continue
    if act_.get("action_type") == "wait" and not _WAITY.search(it):
        stats["rows_dropped_wait_intent"] += 1
        continue
    if act_.get("action_type") == "scroll":
        m = re.search(r"\bscroll(?:ing)? (up|down|left|right)\b", it, re.I)
        if m and m.group(1).lower() != act_["direction"]:
            stats["rows_dropped_scroll_intent"] += 1
            continue
    _kept.append(r)
rows = _kept

# de-duplication (round 2): same template, same action (taps within 40 units), same screen (status bar cropped, 36x80
# grey thumbnails, mean diff <= 3) form one cluster; keep at most --dedup rows per cluster, rarer kinds first
if a.dedup:
    _pref = {"recovery": 0, "fork": 1, "teacher": 2, "success": 3}
    rows.sort(key=lambda r: _pref.get(r["kind"], 9))
    _clusters, _kept = defaultdict(list), []
    for r in rows:
        act_ = json.loads(r["gt_action"])
        # taps/long-presses: the goal is part of the key (the same position can be a different item in another
        # instance: "tap Omar" vs "tap Sofia"); other steps (open app, done, scroll, back, wait) collapse across
        # instances (agy code review 2026-11-29)
        goal_ = r["messages"][1]["content"].split("\n")[0] if act_["action_type"] in af.POINT_TYPES else ""
        key_ = (r["template"], act_["action_type"], act_.get("app_name"), act_.get("text"), act_.get("direction"),
                act_.get("goal_status"), goal_)
        im_ = Image.open(io.BytesIO(r["images"][0]["bytes"])).convert("L")
        w_, h_ = im_.size
        th_ = np.asarray(im_.crop((0, int(h_ * 0.04), w_, h_)).resize((36, 80)), dtype=np.float32)
        pt_ = act_.get("point_2d")
        for c_ in _clusters[key_]:
            if (pt_ is None or (abs(pt_[0] - c_["pt"][0]) <= 40 and abs(pt_[1] - c_["pt"][1]) <= 40)) \
                    and float(np.abs(th_ - c_["th"]).mean()) <= 3.0:
                if c_["n"] < a.dedup:
                    c_["n"] += 1
                    _kept.append(r)
                else:
                    stats["rows_dropped_duplicate"] += 1
                break
        else:
            _clusters[key_].append({"pt": pt_, "th": th_, "n": 1})
            _kept.append(r)
    rows = _kept

# review outcomes: drop rows reviewers marked wrong; apply rewritten intents (teacher rows)
_ex, _ex_ep = set(), set()
for f in a.exclude:
    for x in json.load(open(f)):
        if int(x["step_idx"]) < 0:
            _ex_ep.add(x["episode_id"])  # the whole attempt
        else:
            _ex.add((x["episode_id"], int(x["step_idx"])))
_ov = {}
for f in a.intents:
    _ov.update({(x["episode_id"], int(x["step_idx"])): x["intent"] for x in json.load(open(f)) if x.get("intent")})
_kept = []
for r in rows:
    k = (r["episode_id"], int(r["step_idx"]))
    if k in _ex or r["episode_id"] in _ex_ep or r["src_episode"] in _ex_ep:
        stats["rows_dropped_by_review"] += 1
        continue
    if k in _ov:
        r["messages"][2]["reasoning_content"] = _ov[k]
        stats["intents_rewritten"] += 1
    _kept.append(r)
rows = _kept

os.makedirs(a.out, exist_ok=True)
import pyarrow as pa  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402

schema = pa.schema([
    ("images", pa.list_(pa.struct([("bytes", pa.binary()), ("path", pa.string())]))),
    ("messages", pa.list_(pa.struct([("role", pa.string()), ("content", pa.string()), ("reasoning_content", pa.string())]))),
    ("source", pa.string()), ("split", pa.string()), ("episode_id", pa.string()), ("step_idx", pa.int32()),
    ("gt_action", pa.string()), ("is_terminal", pa.bool_()), ("kind", pa.string()), ("template", pa.string()),
    ("src_episode", pa.string()), ("img_sha", pa.string())])
pq.write_table(pa.Table.from_pylist(rows, schema=schema), os.path.join(a.out, "rows.parquet"))
kinds = Counter(r["kind"] for r in rows)
man = {"rollout_dirs": a.rollouts, "attempts": len(eps), "train_attempts": len(train), "rows": len(rows),
       "rows_by_kind": dict(kinds), "stats": dict(stats), "success_trajectories_per_template": dict(per_tmpl),
       "terminal_rows": sum(r["is_terminal"] for r in rows), "params": vars(a)}
json.dump(man, open(os.path.join(a.out, "manifest.json"), "w"), indent=1)
print(json.dumps(man, indent=1))
