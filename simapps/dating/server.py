"""Kindred: a simulated dating web app for the round-15 pool (contract: eval/pool/simapps_base.py).

    python simapps/dating/server.py --port 18505 --db /tmp/simapps/dating.db

POST /reset {"seed": n}   rebuild the database from the seed (kindred.build)
GET  /state               canonical JSON of all mutable user-visible data (onboarding, your bio / interests / photo
                          order, discovery filters, privacy switches, likes and passes, matches, messages, blocked
                          profiles, reports); no wall-clock values
GET  /                    the mobile UI (static/index.html + app.js + app.css)
GET  /data/boot, /data/me what the UI reads (profiles, guidelines text, constants; the mutable data)
POST /api/<action>        every change the UI makes (the UI calls exactly these)
Until the community guidelines are accepted and the age confirmed, every other action is refused (the UI blocks too).
Rules: liking (or super-liking) someone who already likes you makes a match; blocking removes a match and its chat;
unmatching removes the chat; Super Likes per day are capped by the number in the guidelines.
"""
import argparse
import json
import os
import sqlite3
import sys
import threading

from flask import Flask, jsonify, request, send_from_directory

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kindred as K  # noqa: E402

app = Flask(__name__, static_folder=None)
LOCK = threading.RLock()
G = {"db": None, "data": None, "token": "", "resets": 0}

SCHEMA = """
create table meta(k text primary key, v text);
create table kv(k text primary key, v text);
create table swipes(profile integer primary key, action text);
create table matches(profile integer primary key);
create table messages(id integer primary key, match integer, sender text, text text, time text);
create table blocked(profile integer primary key);
create table reports(profile integer primary key, reason text, details text);
"""
TABLES = {"meta", "kv", "swipes", "matches", "messages", "blocked", "reports"}


class Bad(Exception):
    def __init__(self, msg, fields=None, code=400):
        super().__init__(msg)
        self.msg, self.fields, self.code = msg, fields or {}, code


def db():
    return G["db"]


def q(sql, args=()):
    return db().execute(sql, args).fetchall()


def kv(k):
    return json.loads(q("select v from kv where k=?", (k,))[0][0])


def put(k, v):
    db().execute("insert or replace into kv values(?,?)", (k, json.dumps(v, sort_keys=True)))


def load(seed):
    data = K.build(seed)
    c = db()
    for (name,) in c.execute("select name from sqlite_master where type='table'").fetchall():
        c.execute(f"drop table {name}")
    c.executescript(SCHEMA)
    c.execute("insert into meta values('seed', ?)", (str(seed),))
    put("onboarding", data["onboarding"])
    put("me", {k: data["me"][k] for k in ("bio", "interests", "photos")})
    put("filters", data["filters"])
    put("privacy", data["privacy"])
    for m in data["matches"]:
        c.execute("insert into matches values(?)", (m["id"],))
    for m in data["messages"]:
        c.execute("insert into messages values(?,?,?,?,?)", (m["id"], m["match"], str(m["from"]), m["text"], m["time"]))
    c.commit()
    set_data(data)
    G["resets"] += 1
    G["token"] = f"{seed}.{G['resets']}"


def set_data(data):
    data["pmap"] = {p["id"]: p for p in data["deck"] + data["matches"]}
    G["data"] = data


# ---------------------------------------------------------------- reading
def who(s):
    return s if s == "me" else int(s)


def messages(full=False):
    out = []
    for r in q("select id, match, sender, text, time from messages order by id"):
        m = {"id": r[0], "match": r[1], "from": who(r[2]), "text": r[3]}
        if full:
            m["time"] = r[4]
        out.append(m)
    return out


def state():
    return {"onboarding": kv("onboarding"), "me": kv("me"), "filters": kv("filters"), "privacy": kv("privacy"),
            "swipes": [{"profile": r[0], "action": r[1]} for r in q("select profile, action from swipes order by profile")],
            "matches": [r[0] for r in q("select profile from matches order by profile")],
            "messages": messages(),
            "blocked": [r[0] for r in q("select profile from blocked order by profile")],
            "reports": [{"profile": r[0], "reason": r[1], "details": r[2]}
                        for r in q("select profile, reason, details from reports order by profile")]}


def me():
    s = state()
    s["messages"] = messages(full=True)
    s["token"] = G["token"]
    return s


# ---------------------------------------------------------------- actions
def need_onboarded():
    ob = kv("onboarding")
    if not (ob["guidelines"] and ob["adult"]):
        raise Bad("Agree to Kindred's community guidelines and confirm your age first.", code=403)


def profile(pid):
    p = G["data"]["pmap"].get(int(pid or 0))
    if not p:
        raise Bad("No such profile")
    return p


def is_match(pid):
    return bool(q("select 1 from matches where profile=?", (pid,)))


def drop_match(pid):
    db().execute("delete from matches where profile=?", (pid,))
    db().execute("delete from messages where match=?", (pid,))


def a_accept_guidelines(b):
    ob = kv("onboarding")
    ob["guidelines"] = True
    put("onboarding", ob)
    return {}


def a_finish_onboarding(b):
    ob = kv("onboarding")
    if not ob["guidelines"]:
        raise Bad("Agree to the community guidelines first", code=403)
    if not b.get("adult"):
        raise Bad("Confirm that you are 18 or older", {"adult": "Required"})
    ob["adult"] = True
    put("onboarding", ob)
    pr = kv("privacy")
    pr["show_distance"] = bool(b.get("show_distance", True))
    put("privacy", pr)
    return {}


def a_swipe(b):
    p = profile(b.get("profile_id"))
    pid = p["id"]
    act = b.get("action")
    if act not in K.ACTIONS:
        raise Bad("Unknown action")
    if pid not in {x["id"] for x in G["data"]["deck"]}:
        raise Bad("This profile is not in Discover")
    if q("select 1 from swipes where profile=?", (pid,)) or q("select 1 from blocked where profile=?", (pid,)) \
            or q("select 1 from reports where profile=?", (pid,)):
        raise Bad("You already decided on this profile")
    if act == "superlike":
        n = q("select count(*) from swipes where action='superlike'")[0][0]
        if n >= G["data"]["facts"]["superlikes"]:
            raise Bad(f"You have used all {G['data']['facts']['superlikes']} Super Likes for today")
    db().execute("insert into swipes values(?,?)", (pid, act))
    match = act != "pass" and p["likes_you"]
    if match:
        db().execute("insert into matches values(?)", (pid,))
    return {"match": bool(match)}


def a_send(b):
    pid = profile(b.get("profile_id"))["id"]
    if not is_match(pid):
        raise Bad("You can only message your matches")
    text = K.clean(b.get("text"))
    if not text:
        raise Bad("Type a message first")
    if len(text) > 1000:
        raise Bad("Messages can be up to 1000 characters")
    mid = (q("select max(id) from messages")[0][0] or 0) + 1
    db().execute("insert into messages values(?,?,?,?,?)", (mid, pid, "me", text, G["data"]["today"] + "T12:00"))
    return {"message_id": mid}


def a_unmatch(b):
    pid = profile(b.get("profile_id"))["id"]
    if not is_match(pid):
        raise Bad("Not a match")
    drop_match(pid)
    return {}


def a_block(b):
    pid = profile(b.get("profile_id"))["id"]
    db().execute("insert or ignore into blocked values(?)", (pid,))
    drop_match(pid)
    return {}


def a_unblock(b):
    db().execute("delete from blocked where profile=?", (int(b.get("profile_id") or 0),))
    return {}


def a_report(b):
    pid = profile(b.get("profile_id"))["id"]
    if b.get("reason") not in K.REPORT_REASONS:
        raise Bad("Choose a reason", {"reason": "Choose a reason"})
    details = K.clean(b.get("details"))
    if len(details) > 500:
        raise Bad("Up to 500 characters", {"details": "Up to 500 characters"})
    if q("select 1 from reports where profile=?", (pid,)):
        raise Bad("You already reported this profile")
    db().execute("insert into reports values(?,?,?)", (pid, b["reason"], details))
    if b.get("block"):
        a_block({"profile_id": pid})
    return {}


def a_set_filters(b):
    f = kv("filters")
    for k in ("show_me", "age_min", "age_max", "distance", "verified_only"):
        if k in b:
            f[k] = b[k]
    if f["show_me"] not in K.SHOW_ME:
        raise Bad("Unknown choice")
    try:
        f["age_min"], f["age_max"], f["distance"] = int(f["age_min"]), int(f["age_max"]), int(f["distance"])
    except (TypeError, ValueError):
        raise Bad("Ages and distance must be numbers")
    if not (K.AGE_LO <= f["age_min"] <= f["age_max"] <= K.AGE_HI):
        raise Bad(f"Ages must be between {K.AGE_LO} and {K.AGE_HI}, minimum not above maximum")
    if f["distance"] not in K.DISTANCES:
        raise Bad("Choose a distance")
    f["verified_only"] = bool(f["verified_only"])
    put("filters", f)
    return {}


def a_set_privacy(b):
    pr = kv("privacy")
    for k in ("show_distance", "read_receipts", "incognito"):
        if k in b:
            pr[k] = bool(b[k])
    put("privacy", pr)
    return {}


def a_save_bio(b):
    bio = K.clean(b.get("bio"))
    if len(bio) > K.BIO_MAX:
        raise Bad(f"Bios can be up to {K.BIO_MAX} characters", {"bio": f"Up to {K.BIO_MAX} characters"})
    m = kv("me")
    m["bio"] = bio
    put("me", m)
    return {}


def a_save_interests(b):
    ints = b.get("interests") or []
    if any(i not in K.INTERESTS for i in ints) or len(set(ints)) != len(ints):
        raise Bad("Unknown interest")
    if not 1 <= len(ints) <= K.MAX_INTERESTS:
        raise Bad(f"Pick 1 to {K.MAX_INTERESTS} interests")
    m = kv("me")
    m["interests"] = sorted(ints, key=K.INTERESTS.index)
    put("me", m)
    return {}


def photo_ix(m, b):
    ph = b.get("photo_id")
    if ph not in m["photos"]:
        raise Bad("No such photo")
    return m["photos"].index(ph)


def a_photo_main(b):
    m = kv("me")
    i = photo_ix(m, b)
    m["photos"].insert(0, m["photos"].pop(i))
    put("me", m)
    return {}


def a_photo_move(b):
    m = kv("me")
    i = photo_ix(m, b)
    j = i + (1 if int(b.get("dir") or 0) > 0 else -1)
    if not 0 <= j < len(m["photos"]):
        raise Bad("Can't move further")
    m["photos"][i], m["photos"][j] = m["photos"][j], m["photos"][i]
    put("me", m)
    return {}


def a_photo_delete(b):
    m = kv("me")
    i = photo_ix(m, b)
    if len(m["photos"]) <= K.PHOTO_MIN:
        raise Bad(f"Keep at least {K.PHOTO_MIN} photos")
    m["photos"].pop(i)
    put("me", m)
    return {}


ACTIONS = {k[2:]: v for k, v in globals().items() if k.startswith("a_") and callable(v)}
OPEN_ACTIONS = {"accept_guidelines", "finish_onboarding"}


# ---------------------------------------------------------------- routes
def nocache(resp):
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.post("/reset")
def http_reset():
    seed = int((request.get_json(silent=True) or {}).get("seed", 0))
    with LOCK:
        load(seed)
    return nocache(jsonify({"ok": True, "seed": seed}))


@app.get("/state")
def http_state():
    with LOCK:
        return nocache(jsonify(state()))


@app.get("/data/boot")
def http_boot():
    with LOCK:
        d = G["data"]
        body = {k: d[k] for k in ("today", "photos", "deck", "order", "matches")}
        body["profile"] = {k: d["me"][k] for k in ("name", "age", "city", "job")}
        body.update(token=G["token"], me_data=me(), guidelines=K.guidelines(d["facts"]), interests=K.INTERESTS,
                    interest_emoji=K.INTEREST_EMOJI, max_interests=K.MAX_INTERESTS, bio_max=K.BIO_MAX,
                    photo_min=K.PHOTO_MIN, distances=K.DISTANCES, show_me=K.SHOW_ME_LABELS, age_lo=K.AGE_LO,
                    age_hi=K.AGE_HI, reasons=K.REPORT_REASONS, superlikes=d["facts"]["superlikes"])
    return nocache(jsonify(body))


@app.get("/data/me")
def http_me():
    with LOCK:
        return nocache(jsonify(me()))


@app.post("/api/<action>")
def http_api(action):
    fn = ACTIONS.get(action)
    if not fn:
        return nocache(jsonify({"error": f"unknown action {action}"})), 404
    b = request.get_json(silent=True) or {}
    with LOCK:
        try:
            if action not in OPEN_ACTIONS:
                need_onboarded()
            out = fn(b)
            db().commit()
        except Bad as e:
            db().rollback()
            return nocache(jsonify({"error": e.msg, "fields": e.fields})), e.code
        except (TypeError, ValueError, KeyError) as e:
            db().rollback()
            return nocache(jsonify({"error": f"bad request: {e}"})), 400
    return nocache(jsonify(dict(out or {}, ok=True)))


@app.get("/")
def http_index():
    return nocache(send_from_directory(os.path.join(HERE, "static"), "index.html"))


@app.get("/static/<path:name>")
def http_static(name):
    return nocache(send_from_directory(os.path.join(HERE, "static"), name))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18505)
    ap.add_argument("--db", default="/tmp/simapps/dating.db")
    ap.add_argument("--host", default="127.0.0.1", help="the emulator reaches the host's 127.0.0.1 as 10.0.2.2")
    ap.add_argument("--seed", type=int, default=0, help="seed for a fresh database (an existing one keeps its seed)")
    a = ap.parse_args()
    os.makedirs(os.path.dirname(os.path.abspath(a.db)), exist_ok=True)
    G["db"] = sqlite3.connect(a.db, check_same_thread=False)
    with LOCK:
        tables = {r[0] for r in q("select name from sqlite_master where type='table'")}
        if tables and not TABLES <= tables:
            sys.exit(f"{a.db} is not a Kindred database (tables: {sorted(tables)}); refusing to touch it")
        try:
            seed = int(q("select v from meta where k='seed'")[0][0])
        except (sqlite3.Error, IndexError):
            seed = None
        if seed is None:
            load(a.seed)
        else:  # keep the user's data, rebuild the static parts from the stored seed
            set_data(K.build(seed))
            G["token"] = f"{seed}.0"
    app.run(host=a.host, port=a.port, threaded=True, use_reloader=False)


if __name__ == "__main__":
    main()
