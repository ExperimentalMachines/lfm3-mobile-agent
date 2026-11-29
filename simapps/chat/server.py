"""Huddle: a simulated messaging + meetings web app for the round-15 pool (contract: eval/pool/simapps_base.py).

    python simapps/chat/server.py --port 18504 --db /tmp/simapps/chat.db

POST /reset {"seed": n}   rebuild the database from the seed (huddle.build)
GET  /state               canonical JSON of all mutable user-visible data (onboarding, profile + privacy, notification
                          settings, contacts' favourite/blocked flags, conversations, messages with your reactions,
                          meetings with your answers); no wall-clock values
GET  /                    the mobile UI (static/index.html + app.js + app.css)
GET  /data/boot, /data/me what the UI reads (contacts' details, Terms text, constants; the mutable data)
POST /api/<action>        every change the UI makes (the UI calls exactly these)
Until the Terms of Service are accepted every action except accept_terms is refused, as the UI also blocks every screen.
Unread badges are view state kept in the browser (opening a chat must not change /state).
"""
import argparse
import os
import sqlite3
import sys
import threading

from flask import Flask, jsonify, request, send_from_directory

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import huddle as H  # noqa: E402

app = Flask(__name__, static_folder=None)
LOCK = threading.RLock()
G = {"db": None, "data": None, "token": "", "resets": 0}

SCHEMA = """
create table meta(k text primary key, v text);
create table onboarding(id integer primary key check (id = 1), accepted integer, diagnostics integer);
create table profile(id integer primary key check (id = 1), status text, read_receipts integer, last_seen text);
create table notif(k text primary key, v text);
create table contacts(id integer primary key, name text, favorite integer, blocked integer);
create table convs(id integer primary key, kind text, title text, contact integer, pinned integer, muted text,
  archived integer);
create table members(conv integer, contact integer, primary key(conv, contact));
create table messages(id integer primary key, conv integer, sender text, text text, time text, reaction text);
create table meetings(id integer primary key, title text, organizer text, date text, start text, duration integer,
  reminder integer, rsvp text);
create table guests(meeting integer, contact integer, primary key(meeting, contact));
"""
TABLES = {"meta", "onboarding", "profile", "notif", "contacts", "convs", "members", "messages", "meetings", "guests"}


class Bad(Exception):
    def __init__(self, msg, fields=None, code=400):
        super().__init__(msg)
        self.msg, self.fields, self.code = msg, fields or {}, code


def db():
    return G["db"]


def q(sql, args=()):
    return db().execute(sql, args).fetchall()


def load(seed):
    data = H.build(seed)
    c = db()
    for (name,) in c.execute("select name from sqlite_master where type='table'").fetchall():
        c.execute(f"drop table {name}")
    c.executescript(SCHEMA)
    c.execute("insert into meta values('seed', ?)", (str(seed),))
    ob, pr, nt = data["onboarding"], data["profile"], data["notifications"]
    c.execute("insert into onboarding values(1,?,?)", (int(ob["accepted"]), int(ob["diagnostics"])))
    c.execute("insert into profile values(1,?,?,?)", (pr["status"], int(pr["read_receipts"]), pr["last_seen"]))
    for k in H.NOTIF_KEYS:
        c.execute("insert into notif values(?,?)", (k, "1" if nt[k] else "0"))
    c.execute("insert into notif values('sound', ?)", (nt["sound"],))
    c.execute("insert into notif values('quiet_enabled', ?)", ("1" if nt["quiet"]["enabled"] else "0",))
    c.execute("insert into notif values('quiet_start', ?)", (nt["quiet"]["start"],))
    c.execute("insert into notif values('quiet_end', ?)", (nt["quiet"]["end"],))
    for x in data["contacts"]:
        c.execute("insert into contacts values(?,?,?,?)", (x["id"], x["name"], int(x["favorite"]), int(x["blocked"])))
    for cv in data["conversations"]:
        c.execute("insert into convs values(?,?,?,?,?,?,?)", (cv["id"], cv["kind"], cv["title"], cv["contact"],
                                                            int(cv["pinned"]), cv["muted"], int(cv["archived"])))
        for m in cv["members"]:
            c.execute("insert into members values(?,?)", (cv["id"], m))
    for m in data["messages"]:
        c.execute("insert into messages values(?,?,?,?,?,?)", (m["id"], m["conv"], str(m["from"]), m["text"], m["time"],
                                                             m["reaction"]))
    for m in data["meetings"]:
        c.execute("insert into meetings values(?,?,?,?,?,?,?,?)", (m["id"], m["title"], str(m["organizer"]), m["date"],
                                                                 m["start"], m["duration"], m["reminder"], m["rsvp"]))
        for g in m["participants"]:
            c.execute("insert into guests values(?,?)", (m["id"], g))
    c.commit()
    set_data(data)
    G["resets"] += 1
    G["token"] = f"{seed}.{G['resets']}"


def set_data(data):
    data["cmap"] = {x["id"]: x for x in data["contacts"]}
    data["others"] = {m["id"]: m["others"] for m in data["messages"] if m["others"]}
    G["data"] = data


# ---------------------------------------------------------------- reading
def who(s):
    return s if s == "me" else int(s)


def onboarding():
    r = q("select accepted, diagnostics from onboarding")[0]
    return {"accepted": bool(r[0]), "diagnostics": bool(r[1])}


def profile():
    r = q("select status, read_receipts, last_seen from profile")[0]
    return {"status": r[0], "read_receipts": bool(r[1]), "last_seen": r[2]}


def notifications():
    v = dict(q("select k, v from notif"))
    out = {k: v[k] == "1" for k in H.NOTIF_KEYS}
    out["sound"] = v["sound"]
    out["quiet"] = {"enabled": v["quiet_enabled"] == "1", "start": v["quiet_start"], "end": v["quiet_end"]}
    return out


def contacts():
    return [{"id": r[0], "name": r[1], "favorite": bool(r[2]), "blocked": bool(r[3])}
            for r in q("select id, name, favorite, blocked from contacts order by id")]


def conversations():
    out = []
    for r in q("select id, kind, title, pinned, muted, archived from convs order by id"):
        mem = [x[0] for x in q("select contact from members where conv=? order by contact", (r[0],))]
        out.append({"id": r[0], "kind": r[1], "title": r[2], "members": mem, "pinned": bool(r[3]), "muted": r[4],
                    "archived": bool(r[5])})
    return out


def messages(full=False):
    out = []
    for r in q("select id, conv, sender, text, time, reaction from messages order by id"):
        m = {"id": r[0], "conv": r[1], "from": who(r[2]), "text": r[3], "reaction": r[5]}
        if full:
            m["time"] = r[4]
            m["others"] = G["data"]["others"].get(r[0], {})
        out.append(m)
    return out


def meetings():
    out = []
    for r in q("select id, title, organizer, date, start, duration, reminder, rsvp from meetings order by id"):
        g = [x[0] for x in q("select contact from guests where meeting=? order by contact", (r[0],))]
        out.append({"id": r[0], "title": r[1], "organizer": who(r[2]), "participants": g, "date": r[3], "start": r[4],
                    "duration": r[5], "reminder": r[6], "rsvp": r[7]})
    return out


def state():
    return {"onboarding": onboarding(), "profile": profile(), "notifications": notifications(), "contacts": contacts(),
            "conversations": conversations(), "messages": messages(), "meetings": meetings()}


def me():
    return {"token": G["token"], "onboarding": onboarding(), "profile": profile(), "notifications": notifications(),
            "contacts": contacts(), "conversations": conversations(), "messages": messages(full=True),
            "meetings": meetings()}


# ---------------------------------------------------------------- actions
def need_onboarded():
    if not onboarding()["accepted"]:
        raise Bad("Accept Huddle's Terms of Service first.", code=403)


def contact(cid, allow_blocked=True):
    c = q("select id, name, blocked from contacts where id=?", (int(cid or 0),))
    if not c:
        raise Bad("No such contact")
    if c[0][2] and not allow_blocked:
        raise Bad(f"{c[0][1]} is blocked. Unblock them first.")
    return c[0]


def conv(cid):
    r = q("select id, kind, title, contact from convs where id=?", (int(cid or 0),))
    if not r:
        raise Bad("No such chat")
    return r[0]


def people(ids, label):
    try:
        ids = sorted({int(x) for x in (ids or [])})
    except (TypeError, ValueError):
        raise Bad(f"Choose {label}")
    for x in ids:
        contact(x, allow_blocked=False)
    return ids


def a_accept_terms(b):
    db().execute("update onboarding set accepted=1, diagnostics=?", (int(bool(b.get("diagnostics"))),))
    return {}


def a_set_diagnostics(b):
    db().execute("update onboarding set diagnostics=?", (int(bool(b.get("on"))),))
    return {}


def a_send(b):
    text = H.clean(b.get("text"))
    if not text:
        raise Bad("Type a message first")
    if len(text) > 1000:
        raise Bad("Messages can be up to 1000 characters")
    if b.get("conv_id"):
        cv = conv(b["conv_id"])
        cid = cv[0]
        if cv[1] == "dm":
            contact(cv[3], allow_blocked=False)
    else:
        c = contact(b.get("contact_id"), allow_blocked=False)
        row = q("select id from convs where kind='dm' and contact=?", (c[0],))
        if row:
            cid = row[0][0]
        else:
            cid = (q("select max(id) from convs")[0][0] or 0) + 1
            db().execute("insert into convs values(?,?,?,?,0,NULL,0)", (cid, "dm", c[1], c[0]))
            db().execute("insert into members values(?,?)", (cid, c[0]))
    mid = (q("select max(id) from messages")[0][0] or 0) + 1
    db().execute("insert into messages values(?,?,?,?,?,NULL)", (mid, cid, "me", text, G["data"]["now"]))
    db().execute("update convs set archived=0 where id=?", (cid,))  # sending to an archived chat brings it back
    return {"conv_id": cid, "message_id": mid}


def a_react(b):
    mid = int(b.get("message_id") or 0)
    if not q("select 1 from messages where id=?", (mid,)):
        raise Bad("No such message")
    r = b.get("reaction")
    if r is not None and r not in H.REACTIONS:
        raise Bad("Unknown reaction")
    db().execute("update messages set reaction=? where id=?", (r, mid))
    return {}


def a_conv_pin(b):
    cid = conv(b.get("conv_id"))[0]
    db().execute("update convs set pinned=? where id=?", (int(bool(b.get("on"))), cid))
    return {}


def a_conv_mute(b):
    cid = conv(b.get("conv_id"))[0]
    m = b.get("mute")
    if m is not None and m not in dict(H.MUTES):
        raise Bad("Choose how long to mute")
    db().execute("update convs set muted=? where id=?", (m, cid))
    return {}


def a_conv_archive(b):
    cid = conv(b.get("conv_id"))[0]
    on = int(bool(b.get("on")))
    db().execute("update convs set archived=?, pinned=case when ? then 0 else pinned end where id=?", (on, on, cid))
    return {}


def group_title(b):
    t = H.clean(b.get("title"))
    if not t:
        raise Bad("Give the group a name", {"title": "Give the group a name"})
    if len(t) > 40:
        raise Bad("Group names can be up to 40 characters", {"title": "Up to 40 characters"})
    return t


def a_group_create(b):
    t = group_title(b)
    mem = people(b.get("members"), "members")
    if len(mem) < H.GROUP_MIN:
        raise Bad(f"Pick at least {H.GROUP_MIN} people for a group")
    cid = (q("select max(id) from convs")[0][0] or 0) + 1
    db().execute("insert into convs values(?,?,?,NULL,0,NULL,0)", (cid, "group", t))
    for m in mem:
        db().execute("insert into members values(?,?)", (cid, m))
    return {"conv_id": cid}


def a_group_rename(b):
    cv = conv(b.get("conv_id"))
    if cv[1] != "group":
        raise Bad("Only groups can be renamed")
    db().execute("update convs set title=? where id=?", (group_title(b), cv[0]))
    return {}


def a_group_add(b):
    cv = conv(b.get("conv_id"))
    if cv[1] != "group":
        raise Bad("Only groups have members")
    for m in people(b.get("members"), "people to add"):
        db().execute("insert or ignore into members values(?,?)", (cv[0], m))
    return {}


def a_contact_favorite(b):
    c = contact(b.get("contact_id"))
    db().execute("update contacts set favorite=? where id=?", (int(bool(b.get("on"))), c[0]))
    return {}


def a_contact_block(b):
    c = contact(b.get("contact_id"))
    db().execute("update contacts set blocked=? where id=?", (int(bool(b.get("on"))), c[0]))
    return {}


def meeting_values(b):
    d = G["data"]
    errs = {}
    title = H.clean(b.get("title"))
    if not title:
        errs["title"] = "Add a title"
    elif len(title) > 60:
        errs["title"] = "Up to 60 characters"
    try:
        guests = people(b.get("participants"), "people")
    except Bad as e:
        errs["participants"] = e.msg
        guests = []
    if not guests and "participants" not in errs:
        errs["participants"] = "Invite at least one person"
    date, start = b.get("date") or "", b.get("start") or ""
    if not (d["today"] <= date <= d["last_day"]):
        errs["date"] = "Choose a date from today on"
    if start not in H.START_TIMES:
        errs["start"] = "Choose a start time"
    elif date == d["today"] and start <= H.NOW_HM:
        errs["start"] = "That time has already passed"
    try:
        dur, rem = int(b.get("duration")), int(b.get("reminder"))
    except (TypeError, ValueError):
        dur, rem = None, None
    if dur not in H.DURATIONS:
        errs["duration"] = "Choose a duration"
    if rem not in H.REMINDERS:
        errs["reminder"] = "Choose a reminder"
    if errs:
        raise Bad("Please fix the highlighted fields", errs)
    return title, guests, date, start, dur, rem


def a_meeting_save(b):
    title, guests, date, start, dur, rem = meeting_values(b)
    mid = int(b.get("id") or 0)
    if mid:
        r = q("select organizer from meetings where id=?", (mid,))
        if not r:
            raise Bad("No such meeting")
        if r[0][0] != "me":
            raise Bad("Only the organiser can change this meeting")
        db().execute("update meetings set title=?, date=?, start=?, duration=?, reminder=? where id=?",
                     (title, date, start, dur, rem, mid))
        db().execute("delete from guests where meeting=?", (mid,))
    else:
        mid = (q("select max(id) from meetings")[0][0] or 0) + 1
        db().execute("insert into meetings values(?,?,?,?,?,?,?,?)", (mid, title, "me", date, start, dur, rem, "organizer"))
    for g in guests:
        db().execute("insert into guests values(?,?)", (mid, g))
    return {"id": mid}


def a_meeting_cancel(b):
    mid = int(b.get("id") or 0)
    r = q("select organizer from meetings where id=?", (mid,))
    if not r:
        raise Bad("No such meeting")
    if r[0][0] != "me":
        raise Bad("Only the organiser can cancel a meeting; decline it instead")
    db().execute("delete from meetings where id=?", (mid,))
    db().execute("delete from guests where meeting=?", (mid,))
    return {}


def a_meeting_rsvp(b):
    mid = int(b.get("id") or 0)
    r = q("select organizer from meetings where id=?", (mid,))
    if not r:
        raise Bad("No such meeting")
    if r[0][0] == "me":
        raise Bad("You organise this meeting")
    if b.get("rsvp") not in ("accepted", "maybe", "declined"):
        raise Bad("Choose an answer")
    db().execute("update meetings set rsvp=? where id=?", (b["rsvp"], mid))
    return {}


def a_meeting_reminder(b):
    mid = int(b.get("id") or 0)
    if not q("select 1 from meetings where id=?", (mid,)):
        raise Bad("No such meeting")
    try:
        rem = int(b.get("reminder"))
    except (TypeError, ValueError):
        rem = None
    if rem not in H.REMINDERS:
        raise Bad("Choose a reminder")
    db().execute("update meetings set reminder=? where id=?", (rem, mid))
    return {}


def a_notif_set(b):
    k, v = b.get("key"), b.get("value")
    if k in H.NOTIF_KEYS or k == "quiet_enabled":
        v = "1" if v else "0"
    elif k == "sound":
        if v not in H.SOUNDS:
            raise Bad("Unknown sound")
    elif k in ("quiet_start", "quiet_end"):
        if v not in H.QUIET_TIMES:
            raise Bad("Choose a time")
        if q("select v from notif where k='quiet_enabled'")[0][0] != "1":
            raise Bad("Turn on quiet hours first")
    else:
        raise Bad("Unknown setting")
    db().execute("update notif set v=? where k=?", (v, k))
    return {}


def a_profile_set(b):
    st = H.clean(b.get("status"))
    if len(st) > 60:
        raise Bad("Status can be up to 60 characters", {"status": "Up to 60 characters"})
    db().execute("update profile set status=?", (st,))
    return {}


def a_privacy_set(b):
    if "read_receipts" in b:
        db().execute("update profile set read_receipts=?", (int(bool(b["read_receipts"])),))
    if "last_seen" in b:
        if b["last_seen"] not in H.LAST_SEEN:
            raise Bad("Unknown choice")
        db().execute("update profile set last_seen=?", (b["last_seen"],))
    return {}


ACTIONS = {k[2:]: v for k, v in globals().items() if k.startswith("a_") and callable(v)}
OPEN_ACTIONS = {"accept_terms"}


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
        body = {k: d[k] for k in ("today", "now", "last_day", "me")}
        body["unread"] = {str(c["id"]): c["unread"] for c in d["conversations"] if c["unread"]}
        body["people"] = [{k: c[k] for k in ("id", "name", "first", "handle", "phone", "team")} for c in d["contacts"]]
        body.update(token=G["token"], me_data=me(), terms=H.terms_sections(d["facts"]), terms_version=H.TERMS_VERSION,
                    reactions=H.REACTIONS, emoji=H.EMOJI, mutes=H.MUTES, durations=H.DURATIONS, reminders=H.REMINDERS,
                    sounds=H.SOUNDS, last_seen=H.LAST_SEEN_LABELS, notif_keys=H.NOTIF_KEYS, notif_labels=H.NOTIF_LABELS,
                    start_times=H.START_TIMES, quiet_times=H.QUIET_TIMES, statuses=H.STATUSES, group_min=H.GROUP_MIN)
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
    ap.add_argument("--port", type=int, default=18504)
    ap.add_argument("--db", default="/tmp/simapps/chat.db")
    ap.add_argument("--host", default="127.0.0.1", help="the emulator reaches the host's 127.0.0.1 as 10.0.2.2")
    ap.add_argument("--seed", type=int, default=0, help="seed for a fresh database (an existing one keeps its seed)")
    a = ap.parse_args()
    os.makedirs(os.path.dirname(os.path.abspath(a.db)), exist_ok=True)
    G["db"] = sqlite3.connect(a.db, check_same_thread=False)
    with LOCK:
        tables = {r[0] for r in q("select name from sqlite_master where type='table'")}
        if tables and not TABLES <= tables:
            sys.exit(f"{a.db} is not a Huddle database (tables: {sorted(tables)}); refusing to touch it")
        try:
            seed = int(q("select v from meta where k='seed'")[0][0])
        except (sqlite3.Error, IndexError):
            seed = None
        if seed is None:
            load(a.seed)
        else:  # keep the user's data, rebuild the static parts from the stored seed
            set_data(H.build(seed))
            G["token"] = f"{seed}.0"
    app.run(host=a.host, port=a.port, threaded=True, use_reloader=False)


if __name__ == "__main__":
    main()
