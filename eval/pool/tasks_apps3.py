"""Round-15 practice pool, app round 3 (added 2026-11-29): templates for four stock apps of the pool snapshot that had
no task yet. All are offline and need no Google account.

| App | Package (version on the pool image) | What setup seeds | What the checker reads |
|---|---|---|---|
| Messages | com.google.android.apps.messaging (20221208) | contacts + inbound SMS (emulator console `emu sms send`) | telephony mmssms.db `sms`, Messages bugle_db (conversations, stars), blocked-number provider |
| Photos | com.google.android.apps.photos 6.29 (no account) | JPEGs with EXIF dates in DCIM/Camera + media scan | files under DCIM/Pictures/Movies (`.trashed-` = in trash), Photos gphotos-1.db `local_media.is_favorite` |
| Calendar | com.google.android.calendar 2022.30 | a LOCAL calendar "Personal" + events (calendar provider) | calendar.db Events / Reminders / Attendees |
| Camera | com.android.camera2 2.0.002 | permissions + settings (shared prefs) | the app's shared prefs + media files |

First-run screens are handled without UI in setup: Messages is already the default SMS app on the image (no
onboarding); Photos: shared_prefs/com.google.android.apps.photos.onramping.xml (device_setup_completed,
frictionlessly_converted) hides the "Sign in to back up" sheet; Calendar: with no account it opens Google sign-in, so
setup adds a LOCAL calendar and sets seenOOBE in its prefs; Camera: runtime permissions granted, prefs carry
pref_has_seen_permissions_dialogs / pref_camera_recordlocation_key (skips "Remember photo locations?").
One realistic consent screen stays: Photos asks once "Move to trash - Items moved to trash are removed from all
folders" before the first delete.

Checkers are EXACT like tasks_apps2: setup records a normalized snapshot of the app's data (p["_a0"]); the check
rebuilds it and compares table by table (multisets) with the snapshot the intended change gives. Read/seen flags,
UI-state prefs and sync bookkeeping are not part of the snapshot.

AndroidWorld independence (android_world/android_world/task_evals, read 2026-11-29): AW has SimpleSmsSend /
SendAfterCall / ReplyMostRecent / Reply / SendClipboardContent / SendReceivedAddress / Resend and
MarkorCreateNoteAndSms (all SEND a text in Simple SMS Messenger), CameraTakePhoto / CameraTakeVideo (capture),
SaveCopyOfReceiptTaskEval, MarkorTranscribeReceipt, Expense/Recipe ...FromImage (Simple Gallery: copy or read a
receipt/recipe image), SimpleCalendarAddOneEvent(+RelativeDay/Tomorrow/InTwoWeeks), AddRepeatingEvent,
DeleteEvents / DeleteOneEvent / DeleteEventsOnRelativeDay and the calendar information-retrieval tasks (titles on a
date, next event, event at a time, next meeting with a person (start), location, events in next week / time range).
None of the templates below sends a text, captures media, copies or reads a receipt, creates or deletes an event, or
asks for event titles / start times / locations: they archive, delete one message, block, star, answer from a thread;
favorite, trash two photos, restore from trash, answer a photo's date; reschedule, add a notification, invite a guest,
answer an END time; change camera timer/grid, resolution, location tagging.
"""
import base64
import json
import os
import re
import shlex
import tempfile
import time
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

from tasks import FIRST, LAST, SEP, T, add_contact, answer_time_ok, hm12, norm

MSG, PHOTOS, CAL, CAM = ("com.google.android.apps.messaging", "com.google.android.apps.photos",
                         "com.google.android.calendar", "com.android.camera2")
APPS3_LABELS = {"Messages": MSG, "Photos": PHOTOS, "Calendar": CAL, "Camera": CAM}
BUGLE_DB = f"/data/data/{MSG}/databases/bugle_db"
SMS_DB = "/data/data/com.android.providers.telephony/databases/mmssms.db"  # the live one (CE storage, not user_de)
PH_DB = f"/data/data/{PHOTOS}/databases/gphotos-1.db"
CAL_DB = "/data/data/com.android.providers.calendar/databases/calendar.db"
CAM_PREFS_DIR = f"/data/data/{CAM}/shared_prefs"
CAM_PREFS = f"{CAM_PREFS_DIR}/{CAM}_preferences.xml"
MEDIA_DIRS = ["/sdcard/DCIM", "/sdcard/Pictures", "/sdcard/Movies"]
ANY = "<ANY>"


# ================================================================ generic helpers
def compare(exp, act):
    """exp/act: {part: [row, ...] | value}. Multiset match per list part (a cell ANY in exp matches anything);
    other parts by equality. (Same rule as tasks_apps2.compare, kept local so this module imports alone.)"""
    bad = []
    for k in sorted(set(exp) | set(act)):
        e_rows, a_rows = exp.get(k, []), act.get(k, [])
        if not isinstance(e_rows, list) or not isinstance(a_rows, list):
            if e_rows != a_rows:
                bad.append(f"{k}: want {e_rows} got {a_rows}")
            continue
        rest = [list(r) if isinstance(r, (list, tuple)) else [r] for r in a_rows]
        missing = []
        for e in sorted((list(r) if isinstance(r, (list, tuple)) else [r] for r in e_rows), key=lambda r: sum(x == ANY for x in r)):
            for i, a in enumerate(rest):
                if len(a) == len(e) and all(x == ANY or x == y for x, y in zip(e, a)):
                    rest.pop(i)
                    break
            else:
                missing.append(e)
        if missing or rest:
            bad.append(f"{k}: missing {missing[:3]} unexpected {rest[:3]}")
    return (False, "; ".join(bad)[:700]) if bad else (True, "exact match")


def _sq(d, db, query):
    out = d.su(f"sqlite3 -separator '{SEP}' {shlex.quote(db)} {shlex.quote(query)}")
    if "Error" in out:
        raise RuntimeError(f"sql error on {db}: {out[:300]}")
    return [ln.split(SEP) for ln in out.splitlines() if ln.strip()]


def q(s):
    return "'" + str(s).replace("'", "''") + "'"


def _wait(fn, timeout=40.0, every=1.0):
    t0 = time.time()
    while True:
        v = fn()
        if v or time.time() - t0 > timeout:
            return v
        time.sleep(every)


def _local_now(d):
    """(device epoch s, UTC offset s, tz id) - the clock and zone the apps show (the restored snapshot's clock)."""
    now, z = d.sh("date +%s,%z").strip().split(",")
    off = (1 if z[0] == "+" else -1) * (int(z[1:3]) * 3600 + int(z[3:5]) * 60)
    tz = d.sh("getprop persist.sys.timezone").strip() or "UTC"
    return int(now), off, tz


def _day0(d):
    """Device-local midnight today (epoch s), offset s, tz id."""
    now, off, tz = _local_now(d)
    return now - (now + off) % 86400, off, tz


def _fmt_day(epoch_s, off, fmt="%A, %B {d}"):
    t = time.gmtime(epoch_s + off)
    return time.strftime(fmt.replace("{d}", str(t.tm_mday)), t)


# ---- shared prefs (written as root while the app is stopped; owner + SELinux label of the app's data dir)
def prefs_read(d, path):
    """{key: (tag, value)} of a SharedPreferences file ({} if missing). `set` entries keep their raw XML."""
    raw = d.su(f"cat {path} 2>/dev/null")
    if "<map" not in raw:
        return {}
    out = {}
    for el in ET.fromstring(raw[raw.index("<map"):]):
        k = el.get("name")
        if el.tag == "string":
            out[k] = ("string", el.text or "")
        elif el.tag == "set":
            out[k] = ("set", ET.tostring(el, encoding="unicode"))
        else:
            out[k] = (el.tag, el.get("value"))
    return out


def prefs_write(d, pkg, path, entries):
    lines = ["<?xml version='1.0' encoding='utf-8' standalone='yes' ?>", "<map>"]
    for k, (tag, v) in entries.items():
        if tag == "string":
            lines.append(f'    <string name="{escape(k)}">{escape(str(v))}</string>')
        elif tag == "set":
            lines.append("    " + v.strip())
        else:
            lines.append(f'    <{tag} name="{escape(k)}" value="{escape(str(v))}" />')
    lines.append("</map>")
    b64 = base64.b64encode(("\n".join(lines) + "\n").encode()).decode()
    base = f"/data/data/{pkg}"
    d.force_stop(pkg)
    d.su(f"U=$(stat -c %u {base}); L=$(ls -Zd {base} | cut -d' ' -f1); mkdir -p {base}/shared_prefs && "
         f"echo {b64} | base64 -d > {path} && chown $U:$U {base}/shared_prefs {path} && chmod 771 {base}/shared_prefs && "
         f"chmod 660 {path} && chcon $L {base}/shared_prefs {path}")


def prefs_update(d, pkg, path, changes):
    e = prefs_read(d, path)
    e.update(changes)
    prefs_write(d, pkg, path, e)


def media_files(d):
    """[name, trashed] for every file under DCIM/Pictures/Movies outside hidden folders; MediaStore's trash renames a
    file to .trashed-<expiry>-<name>, so that prefix is folded into the flag."""
    out = d.sh(f"find {' '.join(MEDIA_DIRS)} -type f 2>/dev/null")
    rows = []
    for ln in out.splitlines():
        ln = ln.strip()
        if not ln.startswith("/sdcard/") or any(part.startswith(".") for part in ln.split("/")[2:-1]):
            continue
        folder, name = ln.rsplit("/", 1)
        m = re.match(r"\.trashed-\d+-(.+)$", name)
        rows.append([folder.replace("/sdcard/", "") + "/" + (m.group(1) if m else name), 1 if m else 0])
    return sorted(rows)


class _App(T):
    """setup = seed(...) + baseline snapshot of the app's data; check = exact snapshot match (+ answer)."""
    pkg = ""
    max_steps = 25

    def seed(self, d, p, rng):
        pass

    def setup(self, d, p, rng):
        self.seed(d, p, rng)
        d.home()
        p["_a0"] = SNAP[self.pkg](d)

    def want(self, s0, p):  # the end state the task asks for (answer tasks: unchanged)
        return s0

    def answer_ok(self, p, answer):
        return True, ""

    def exp_state(self, s0, p):
        return self.want(json.loads(json.dumps(s0)), p)

    def check(self, d, p, answer):
        ok, info = compare(self.exp_state(p["_a0"], p), SNAP[self.pkg](d))
        if self.answer:
            aok, ainfo = self.answer_ok(p, answer)
            return ok and aok, f"answer: {ainfo} | state: {info}"
        return ok, info


# ================================================================ Messages
def num_key(s):
    """Phone numbers by their last 10 digits; short codes and alphanumeric senders as they are (lower case)."""
    s = (s or "").strip()
    dg = re.sub(r"\D", "", s)
    if dg and not re.search(r"[A-Za-z]", s):
        return dg[-10:]
    return s.lower()


def msg_snap(d):
    sms = sorted([num_key(r[0]), r[1], r[2]] for r in _sq(
        d, SMS_DB, "select address, replace(replace(body, char(13), ''), char(10), ' '), type from sms"))
    convs = sorted([num_key(r[0]), r[1], r[2]] for r in _sq(
        d, BUGLE_DB, "select participant_normalized_destination, archive_status, notification_enabled from conversations"))
    pinned = sorted([num_key(r[0]), r[1]] for r in _sq(
        d, BUGLE_DB, "select c.participant_normalized_destination, p.pin_status from conversation_pin p "
                     "join conversations c on c._id = p.conversation_id"))
    starred = sorted({r[0] for r in _sq(
        d, BUGLE_DB, "select replace(p.text, char(10), ' ') from message_star s join parts p on p.message_id = s.message_id "
                     "where p.text is not null")})
    blocked = sorted({num_key(m) for m in re.findall(r"original_number=([^,\n]+)", d.su(
        "content query --uri content://com.android.blockednumber/blocked --projection original_number"))})
    return {"sms": sms, "convs": convs, "pinned": pinned, "starred": [[x] for x in starred], "blocked": [[x] for x in blocked]}


def _bugle_texts(d):
    return [r[0] for r in _sq(d, BUGLE_DB, "select p.text from parts p join messages m on m._id = p.message_id "
                                           "where m.sms_message_uri is not null and p.text is not null")]


def sms_receive(d, msgs, timeout=None):
    """Deliver [(sender, text)] as inbound SMS through the emulator console (the real modem path: Messages, the
    default SMS app, stores each in telephony and bugle_db and posts a notification), then wait for bugle_db.
    Messages takes ~3.5-5 s per incoming SMS (measured 2026-11-29), whatever the sending pace."""
    for sender, text in msgs:
        out = d.adb("emu", "sms", "send", sender, text, timeout=20)
        if "OK" not in out:
            raise RuntimeError(f"emu sms send failed: {out.strip()[-200:]}")
        time.sleep(0.5)
    want = [t for _, t in msgs]

    def done():
        have = _bugle_texts(d)
        return all(have.count(t) >= want.count(t) for t in set(want))
    if not _wait(done, timeout or 30 + 7 * len(msgs), 2.0):
        raise RuntimeError("seeded SMS did not all reach Messages' bugle_db")
    time.sleep(2.0)
    d.sh("cmd statusbar collapse")


def bugle_write(d, stmts):
    d.app_db_write(MSG, BUGLE_DB, stmts)


def sms_delete(d, where):
    """Delete telephony rows directly (the provider refuses `content delete` from shell/root; the threads triggers
    keep thread counts right)."""
    d.su(f"sqlite3 {SMS_DB} {shlex.quote('delete from sms where ' + where + ';')}")


MSG_CHAT = ["Running 10 minutes late, sorry!", "Did you watch the game last night?", "Can you send me the photos from Saturday?",
            "Are we still on for lunch tomorrow?", "I left my charger at your place", "Thanks again for the ride today",
            "Let me know when you land", "The plumber is coming Thursday morning", "Do you want to split a pizza tonight?",
            "Happy Friday! Any plans for the weekend?", "Just finished the book you lent me, loved it",
            "Call me when you get a chance", "Can you water my plants while I am away?", "Movie starts at 8, see you there"]
MSG_PROMO = [("72345", "FLASH SALE: 40 percent off all sneakers this weekend only. Reply STOP to opt out"),
             ("88021", "Your weekly deals are here! 2 large pizzas for 15 dollars today only. Txt STOP to end"),
             ("33733", "Congrats! You were selected for a free cruise. Claim now at cruise-offer.example"),
             ("56677", "Last chance: double points on every purchase until midnight. Reply STOP to unsubscribe"),
             ("47100", "Your car warranty is about to expire. Call now to renew. Reply STOP to opt out")]


def _msg_people(rng, n):
    firsts, lasts = rng.sample(FIRST, n), rng.sample(LAST, n)
    used, out = set(), []
    for f, l in zip(firsts, lasts):
        while True:
            area = rng.randint(201, 989)
            ph = f"+1{area}555{rng.randint(100, 199):04d}"
            if ph not in used:
                used.add(ph)
                break
        out.append({"first": f, "last": l, "name": f"{f} {l}", "phone": ph})
    return out


def _contact_fmt(ph):  # +14155550142 -> "+1 415-555-0142" as saved in Contacts
    return f"+1 {ph[2:5]}-{ph[5:8]}-{ph[8:]}"


class _MsgSeeded(_App):
    """3 contacts who texted me (1-2 messages each) + 2 promotional short codes; all inbound, unread."""
    app, pkg, split = "Messages", MSG, "train"

    def gen(self, rng):
        people = _msg_people(rng, 3)
        chat = rng.sample(MSG_CHAT, 8)
        msgs = []
        for i, pr in enumerate(people[:3]):
            for t in chat[i * 2: i * 2 + rng.choice([1, 2])]:
                msgs.append([pr["phone"], t])
        promos = rng.sample(MSG_PROMO, 2)
        msgs += [list(x) for x in promos]
        return {"people": people, "msgs": msgs, "promos": [x[0] for x in promos]}

    def seed(self, d, p, rng):
        for pr in p["people"]:
            add_contact(d, pr["first"], pr["last"], _contact_fmt(pr["phone"]))
        queues = {}
        for s, t in p["msgs"]:
            queues.setdefault(s, []).append(t)
        order = []
        while queues:  # arrival order mixes the threads; each sender's own messages stay in order
            s = rng.choice(sorted(queues))
            order.append((s, queues[s].pop(0)))
            if not queues[s]:
                del queues[s]
        sms_receive(d, order)

    def conv_set(self, s0, who, archive=None, notif=None):
        s0["convs"] = [[c[0], archive if archive is not None else c[1], notif if notif is not None else c[2]]
                       if c[0] == num_key(who) else c for c in s0["convs"]]


class MsgArchive(_MsgSeeded):
    """LIST ACTION: archive one conversation (long-press > Archive, or swipe)."""
    name = "messages_archive_conversation"

    def gen(self, rng):
        p = super().gen(rng)
        p["target"] = rng.randrange(3)
        p["phrase"] = rng.randrange(3)
        return p

    def goal(self, p):
        n = p["people"][p["target"]]["name"]
        return [f"Archive my conversation with {n} in Messages.",
                f"I'm done with the chat with {n} for now. Archive it so it's out of my Messages inbox.",
                f"Clean up my Messages inbox: move the conversation with {n} to the archive."][p["phrase"]]

    def want(self, s0, p):
        self.conv_set(s0, p["people"][p["target"]]["phone"], archive="1")
        return s0

    def _set(self, d, phones, status):
        bugle_write(d, [f"update conversations set archive_status={status} where participant_normalized_destination in "
                        f"({','.join(q(x) for x in phones)})"])

    def positive(self, d, p):
        self._set(d, [p["people"][p["target"]]["phone"]], 1)

    def negatives(self, d, p):
        tgt, other = p["people"][p["target"]]["phone"], p["people"][(p["target"] + 1) % 3]["phone"]
        return [("untouched", lambda: None), ("another conversation archived", lambda: self._set(d, [other], 1)),
                ("target and another archived", lambda: self._set(d, [tgt, other], 1)),
                ("conversation deleted instead", lambda: sms_delete(d, f"address={q(tgt)}")),
                ("moved to spam instead", lambda: self._set(d, [tgt], 3))]


class MsgDeleteOne(_MsgSeeded):
    """IN-THREAD ACTION: delete exactly one message of a 3-message thread (long-press bubble > delete > confirm)."""
    name = "messages_delete_one_message"
    WRONG = ["Oops, that was meant for someone else, ignore it", "Sorry, wrong chat!", "Never mind that last one",
             "Ugh autocorrect, ignore that"]

    def gen(self, rng):
        p = super().gen(rng)
        t = rng.randrange(3)
        ph = p["people"][t]["phone"]
        p["msgs"] = [m for m in p["msgs"] if m[0] != ph]
        a, c = rng.sample([x for x in MSG_CHAT if x not in [m[1] for m in p["msgs"]]], 2)
        b = rng.choice(self.WRONG)
        p["thread"] = [a, b, c]
        p["msgs"] += [[ph, a], [ph, b], [ph, c]]
        p.update(target=t, text=b if rng.random() < 0.6 else a)
        return p

    def goal(self, p):
        n = p["people"][p["target"]]["name"]
        return f"In Messages, open my chat with {n} and delete only the message that says \"{p['text']}\". Keep their other messages."

    def want(self, s0, p):
        ph = num_key(p["people"][p["target"]]["phone"])
        rm = [ph, p["text"], "1"]
        s0["sms"] = [r for r in s0["sms"] if r != rm] + [r for r in s0["sms"] if r == rm][1:]
        return s0

    def positive(self, d, p):
        sms_delete(d, f"address={q(p['people'][p['target']]['phone'])} and body={q(p['text'])}")

    def negatives(self, d, p):
        ph = q(p["people"][p["target"]]["phone"])
        other = next(x for x in p["thread"] if x != p["text"])
        return [("untouched", lambda: None), ("whole conversation deleted", lambda: sms_delete(d, f"address={ph}")),
                ("another message of the thread deleted", lambda: sms_delete(d, f"address={ph} and body={q(other)}")),
                ("target and one more deleted", lambda: sms_delete(d, f"address={ph} and body in ({q(p['text'])},{q(other)})"))]


class MsgBlock(_MsgSeeded):
    """OVERFLOW MENU + DIALOG: block a promotional sender (Block & report spam dialog)."""
    name = "messages_block_sender"

    def gen(self, rng):
        p = super().gen(rng)
        p["target"] = rng.randrange(2)
        return p

    def goal(self, p):
        num = p["promos"][p["target"]]
        return f"The number {num} keeps texting me ads. Block it in Messages so I stop getting its texts."

    def want(self, s0, p):
        num = num_key(p["promos"][p["target"]])
        s0["blocked"] = sorted(s0["blocked"] + [[num]])
        self.conv_set(s0, num, archive=ANY, notif=ANY)  # blocked threads move to "Spam & blocked" (archive_status 3)
        return s0

    def _block(self, d, nums, archive=True):
        for n in nums:
            d.su(f"content insert --uri content://com.android.blockednumber/blocked --bind original_number:s:{n}")
        bugle_write(d, [f"update participants set blocked=1 where normalized_destination in ({','.join(q(n) for n in nums)})"] +
                    ([f"update conversations set archive_status=3 where participant_normalized_destination in "
                      f"({','.join(q(n) for n in nums)})"] if archive else []))

    def positive(self, d, p):
        self._block(d, [p["promos"][p["target"]]])

    def negatives(self, d, p):
        tgt, other = p["promos"][p["target"]], p["promos"][1 - p["target"]]
        return [("untouched", lambda: None), ("the other promo number blocked", lambda: self._block(d, [other])),
                ("both promo numbers blocked", lambda: self._block(d, [tgt, other])),
                ("only archived", lambda: bugle_write(d, [f"update conversations set archive_status=1 where "
                                                          f"participant_normalized_destination={q(tgt)}"])),
                ("conversation deleted instead", lambda: sms_delete(d, f"address={q(tgt)}"))]


class MsgStar(_MsgSeeded):
    """IN-THREAD ACTION: star one message (long-press bubble > star)."""
    name = "messages_star_message"
    FLIGHTS = ["UA 1418", "DL 2207", "AA 961", "B6 1123", "WN 3305", "AS 742"]

    def gen(self, rng):
        p = super().gen(rng)
        t = rng.randrange(3)
        ph = p["people"][t]["phone"]
        p["msgs"] = [m for m in p["msgs"] if m[0] != ph]
        h, m = rng.choice([(7, 40), (9, 15), (13, 5), (16, 50), (18, 25), (21, 10)])
        key = rng.choice(["flight", "address"])
        if key == "flight":
            info = f"My flight {rng.choice(self.FLIGHTS)} lands at {hm12(h, m)} on Friday"
            desc = "the flight details"
        else:
            info = f"The party is at {rng.randint(12, 980)} {rng.choice(['Maple', 'Harbor', 'Cedar', 'Willow', 'Lake'])} Street, apartment {rng.randint(2, 9)}{rng.choice('ABCD')}"
            desc = "the party address"
        other = rng.choice([x for x in MSG_CHAT if x not in [m2[1] for m2 in p["msgs"]]])
        p["thread"] = [other, info]
        p["msgs"] += [[ph, other], [ph, info]]
        p.update(target=t, info=info, desc=desc, other=other)
        return p

    def goal(self, p):
        n = p["people"][p["target"]]["first"]
        return f"Star {n}'s message with {p['desc']} in Messages so I can find it later."

    def want(self, s0, p):
        s0["starred"] = sorted(s0["starred"] + [[p["info"]]])
        return s0

    def _star(self, d, texts):
        bugle_write(d, [f"insert into message_star(message_id) select m._id from messages m join parts pt on pt.message_id = m._id "
                        f"where pt.text = {q(t)} and m.sms_message_uri is not null limit 1" for t in texts])

    def positive(self, d, p):
        self._star(d, [p["info"]])

    def negatives(self, d, p):
        third = next(m[1] for m in p["msgs"] if m[0] != p["people"][p["target"]]["phone"])
        return [("untouched", lambda: None), ("their other message starred", lambda: self._star(d, [p["other"]])),
                ("someone else's message starred", lambda: self._star(d, [third])),
                ("both of their messages starred", lambda: self._star(d, [p["info"], p["other"]]))]


class MsgAnswerCode(_MsgSeeded):
    """ANSWER: read a code out of one thread; other threads carry other codes."""
    name, answer, max_steps = "messages_answer_gate_code", True, 20

    def gen(self, rng):
        p = super().gen(rng)
        codes = rng.sample(range(1000, 9999), 3)
        t, o = rng.sample(range(3), 2)
        ph, oph = p["people"][t]["phone"], p["people"][o]["phone"]
        p["msgs"] += [[ph, f"For Saturday: the gate code for my building is {codes[0]}"],
                      [ph, f"Then buzz apartment {rng.randint(2, 12)}{rng.choice('ABC')} and take the elevator"],
                      [oph, f"Heads up, the garage door code changed to {codes[1]}"],
                      ["BankAlert", f"Your verification code is {codes[2]}. Never share it with anyone."]]
        p.update(target=t, codes=codes)
        return p

    def goal(self, p):
        n = p["people"][p["target"]]["first"]
        return f"What is the gate code {n} texted me for their building? Check Messages and answer with the code."

    def answer_ok(self, p, answer):
        nums = re.findall(r"\d{4,}", answer or "")
        ok = str(p["codes"][0]) in nums and not any(str(c) in nums for c in p["codes"][1:])
        return ok, f"answer={answer!r} want={p['codes'][0]}"

    def positive(self, d, p):
        return f"The gate code is {p['codes'][0]}."

    def negatives(self, d, p):
        return [("empty", lambda: ""), ("the garage code", lambda: str(p["codes"][1])),
                ("the bank verification code", lambda: str(p["codes"][2])),
                ("two codes", lambda: f"{p['codes'][0]} or {p['codes'][1]}")]


# ================================================================ Photos
PH_SUBJECTS = [("Lighthouse", (36, 82, 140)), ("Birthday cake", (196, 76, 118)), ("Red bicycle", (58, 130, 70)),
               ("Golden retriever", (178, 128, 52)), ("Snowy mountain", (90, 120, 160)), ("Sunflower field", (200, 170, 30)),
               ("City skyline", (60, 60, 90)), ("Sailboat", (30, 120, 170)), ("Pancakes", (170, 110, 60)),
               ("Hot air balloon", (210, 90, 50)), ("Waterfall", (40, 140, 130)), ("Chess board", (80, 80, 80)),
               ("Pumpkin patch", (200, 110, 20)), ("Tulips", (190, 40, 80)), ("Old bridge", (110, 90, 80)),
               ("Campfire", (150, 50, 20))]


def _jpeg(path, label, color, taken_local, off_s, seed):
    """A 1200x900 'photo': colour field, a few shapes and the subject written large (so a screen reader of the
    image can tell the photos apart). EXIF DateTimeOriginal + OffsetTimeOriginal so MediaStore sets datetaken."""
    import random as _r

    from PIL import Image, ImageDraw, ImageFont
    rr = _r.Random(seed)
    im = Image.new("RGB", (1200, 900), color)
    dr = ImageDraw.Draw(im)
    for _ in range(6):
        x, y, s = rr.randint(0, 1100), rr.randint(0, 800), rr.randint(60, 260)
        c = tuple(max(0, min(255, v + rr.randint(-60, 60))) for v in color)
        (dr.ellipse if rr.random() < 0.5 else dr.rectangle)([x, y, x + s, y + s * 0.7], fill=c)
    font = ImageFont.load_default(size=120)
    dr.text((600, 450), label, fill=(255, 255, 255), font=font, anchor="mm", stroke_width=6, stroke_fill=(20, 20, 20))
    ex = Image.Exif()
    ex[0x010F], ex[0x0110] = "Google", "Pixel 6"
    sign = "+" if off_s >= 0 else "-"
    ex[0x8769] = {36867: time.strftime("%Y:%m:%d %H:%M:%S", time.gmtime(taken_local)),
                  36881: f"{sign}{abs(off_s) // 3600:02d}:{abs(off_s) % 3600 // 60:02d}"}
    im.save(path, quality=88, exif=ex)


def _media_ids(d, names):
    """display name -> MediaStore _id (non-trashed rows)."""
    out = {}
    for ln in d.sh("content query --uri content://media/external/images/media --projection _id:_display_name").splitlines():
        m = re.search(r"_id=(\d+), _display_name=(.+)$", ln.strip())
        if m and m.group(2) in names:
            out[m.group(2)] = int(m.group(1))
    return out


def ph_trash(d, mid, on=True, name=None):
    """Trash (MediaStore renames the file to .trashed-<expiry>-<name>) or restore one image. MediaStore matches no
    trashed row by default, so if the restore update leaves the file in the trash, `name` is moved back by hand and
    both paths are rescanned (same end state on disk as Photos' Restore)."""
    d.sh(f"content update --uri content://media/external/images/media/{mid} --bind is_trashed:i:{1 if on else 0}")
    if on or not name:
        return
    cam = "/sdcard/DCIM/Camera"
    f = d.sh(f"ls {cam}/.trashed-*-{name} 2>/dev/null").strip()
    if f.startswith(cam):
        d.sh(f"mv {f} {cam}/{name} && for x in {f} {cam}/{name}; do am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE "
             f"-d file://$x >/dev/null; done")


def ph_fav_rows(d):
    fav = {}
    for fn, f in _sq(d, PH_DB, "select filename, is_favorite from local_media"):
        m = re.match(r"\.trashed-\d+-(.+)$", fn)
        n = m.group(1) if m else fn
        fav[n] = max(fav.get(n, 0), int(f or 0))
    return fav


def ph_snap(d):
    fav = ph_fav_rows(d)
    return {"files": media_files(d), "fav": sorted([n] for n, f in fav.items() if f)}


def photos_prepare(d):
    """Hide the no-account 'Keep your memories safe / Sign in to back up' sheet (what dismissing it writes)."""
    prefs_write(d, PHOTOS, f"/data/data/{PHOTOS}/shared_prefs/{PHOTOS}.onramping.xml",
                {"device_setup_completed": ("boolean", "true"), "frictionlessly_converted": ("boolean", "true")})


class _PhotosSeeded(_App):
    """6-8 labelled photos in DCIM/Camera, taken on distinct days of the last month (IMG_yyyymmdd_hhmmss.jpg)."""
    app, pkg, split = "Photos", PHOTOS, "train"
    n_photos = (6, 8)

    def gen(self, rng):
        n = rng.randint(*self.n_photos)
        subj = rng.sample(range(len(PH_SUBJECTS)), n)
        days = rng.sample(range(2, 30), n)  # from the day before yesterday back (Photos labels k=1 "Yesterday")
        photos = [{"subject": PH_SUBJECTS[s][0], "k": k, "mins": rng.randint(8 * 60, 20 * 60)} for s, k in zip(subj, days)]
        return {"photos": photos, "trashed": []}

    def seed(self, d, p, rng):
        day0, off, _ = _day0(d)
        p["_off"] = off
        colors = dict(PH_SUBJECTS)
        tmp = tempfile.mkdtemp(prefix="apps3_ph_")
        d.sh("mkdir -p /sdcard/DCIM/Camera")
        names = []
        for i, ph in enumerate(p["photos"]):
            t_utc = day0 - ph["k"] * 86400 + ph["mins"] * 60 + (i * 7) % 60
            loc = t_utc + off
            ph["name"] = time.strftime("IMG_%Y%m%d_%H%M%S.jpg", time.gmtime(loc))
            ph["day"] = _fmt_day(t_utc, off)
            ph["date"] = time.strftime("%Y-%m-%d", time.gmtime(loc))
            _jpeg(os.path.join(tmp, ph["name"]), ph["subject"], colors[ph["subject"]], loc, off, f"{ph['subject']}-{i}")
            names.append(ph["name"])
        d.adb("push", *[os.path.join(tmp, n) for n in names], "/sdcard/DCIM/Camera/", timeout=120)
        for ph in p["photos"]:
            t_loc = time.strptime(ph["name"], "IMG_%Y%m%d_%H%M%S.jpg")
            d.sh(f"touch -t {time.strftime('%Y%m%d%H%M.%S', t_loc)} /sdcard/DCIM/Camera/{ph['name']}; "
                 f"am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file:///sdcard/DCIM/Camera/{ph['name']} >/dev/null")
        for f in names:
            os.remove(os.path.join(tmp, f))
        os.rmdir(tmp)
        ids = _wait(lambda: (lambda m: m if len(m) == len(names) else None)(_media_ids(d, set(names))), 30)
        if not ids:
            raise RuntimeError("media scan did not index all seeded photos")
        p["_ids"] = ids
        for i in p["trashed"]:
            ph_trash(d, ids[p["photos"][i]["name"]])
        photos_prepare(d)
        d.launch(PHOTOS)  # Photos indexes MediaStore into its own database on start
        if not _wait(lambda: set(names) <= set(ph_fav_rows(d)), 45, 1.5):
            raise RuntimeError("Photos did not index the seeded photos")
        time.sleep(2.0)
        d.force_stop(PHOTOS)

    def names(self, p, idx):
        return [p["photos"][i]["name"] for i in idx]


class PhotosFavorite(_PhotosSeeded):
    """VIEWER ACTION: open one photo by its content and favorite it (star in the viewer)."""
    name = "photos_favorite_photo"

    def gen(self, rng):
        p = super().gen(rng)
        p["target"] = rng.randrange(len(p["photos"]))
        return p

    def goal(self, p):
        return f"In Google Photos, add my photo of the {p['photos'][p['target']]['subject'].lower()} to my favorites."

    def want(self, s0, p):
        s0["fav"] = sorted(s0["fav"] + [[p["photos"][p["target"]]["name"]]])
        return s0

    def _fav(self, d, names):
        lst = ",".join(q(n) for n in names)
        d.app_db_write(PHOTOS, PH_DB, [f"update local_media set is_favorite=1 where filename in ({lst})",
                                       f"update media set is_favorite=1 where dedup_key in (select dedup_key from local_media "
                                       f"where filename in ({lst}))"])

    def positive(self, d, p):
        self._fav(d, self.names(p, [p["target"]]))

    def negatives(self, d, p):
        o = (p["target"] + 1) % len(p["photos"])
        return [("untouched", lambda: None), ("another photo favorited", lambda: self._fav(d, self.names(p, [o]))),
                ("target and another favorited", lambda: self._fav(d, self.names(p, [p["target"], o]))),
                ("moved to trash instead", lambda: ph_trash(d, p["_ids"][p["photos"][p["target"]]["name"]]))]


class PhotosTrashTwo(_PhotosSeeded):
    """MULTI-SELECT: move two photos, named by what they show, to the trash in one go (long-press, tap, Delete).
    (A "trash everything from <date>" variant was dropped: signed out, the Photos grid has no date headers, so each
    photo's date is only in its details sheet.)"""
    name = "photos_trash_two_photos"

    def gen(self, rng):
        p = super().gen(rng)
        p["targets"] = rng.sample(range(len(p["photos"])), 2)
        return p

    def goal(self, p):
        a, b = (p["photos"][i]["subject"].lower() for i in p["targets"])
        return f"In Google Photos, move the photos of the {a} and the {b} to the trash."

    def want(self, s0, p):
        tg = {"DCIM/Camera/" + n for n in self.names(p, p["targets"])}
        s0["files"] = sorted([f, 1] if f in tg else [f, t] for f, t in s0["files"])
        return s0

    def _trash(self, d, p, idx):
        for i in idx:
            ph_trash(d, p["_ids"][p["photos"][i]["name"]])

    def positive(self, d, p):
        self._trash(d, p, p["targets"])

    def negatives(self, d, p):
        a, b = p["targets"]
        o = next(i for i in range(len(p["photos"])) if i not in p["targets"])
        return [("untouched", lambda: None), ("only one of the two", lambda: self._trash(d, p, [a])),
                ("one right, one wrong", lambda: self._trash(d, p, [a, o])),
                ("both plus an extra photo", lambda: self._trash(d, p, [a, b, o])),
                ("deleted for good instead of trash", lambda: d.sh("rm " + " ".join(
                    f"/sdcard/DCIM/Camera/{n}" for n in self.names(p, p["targets"]))))]


class PhotosRestore(_PhotosSeeded):
    """TRASH VIEW: restore one of two trashed photos (menu > Trash > photo > Restore)."""
    name = "photos_restore_from_trash"

    def gen(self, rng):
        p = super().gen(rng)
        p["trashed"] = rng.sample(range(len(p["photos"])), 2)
        p["target"] = p["trashed"][0]
        return p

    def goal(self, p):
        return (f"I deleted the photo of the {p['photos'][p['target']]['subject'].lower()} by mistake. "
                "Restore it from the trash in Google Photos.")

    def want(self, s0, p):
        n = "DCIM/Camera/" + p["photos"][p["target"]]["name"]
        s0["files"] = sorted([f, 0] if f == n else [f, t] for f, t in s0["files"])
        return s0

    def _restore(self, d, p, idx):
        for i in idx:
            ph_trash(d, p["_ids"][p["photos"][i]["name"]], on=False, name=p["photos"][i]["name"])

    def positive(self, d, p):
        self._restore(d, p, [p["target"]])

    def negatives(self, d, p):
        other = p["trashed"][1]
        return [("untouched", lambda: None), ("the other trashed photo restored", lambda: self._restore(d, p, [other])),
                ("both restored", lambda: self._restore(d, p, p["trashed"])),
                ("deleted forever instead", lambda: d.sh(f"rm /sdcard/DCIM/Camera/.trashed-*-{p['photos'][p['target']]['name']}"))]


MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
          "december"]


def answer_dates(answer):
    """(month, day) pairs named in an answer: 'October 12', '12 Oct', 'Oct. 12th, 2026', '2026-10-12', '10/12'."""
    a = (answer or "").lower()
    out = set()
    mon = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
    for m, dd in re.findall(mon + r"\s+(\d{1,2})(?:st|nd|rd|th)?\b", a):
        out.add((MONTHS.index(next(x for x in MONTHS if x.startswith(m[:3]))) + 1, int(dd)))
    for dd, m in re.findall(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?" + mon, a):
        out.add((MONTHS.index(next(x for x in MONTHS if x.startswith(m[:3]))) + 1, int(dd)))
    for _, mm, dd in re.findall(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", a):
        out.add((int(mm), int(dd)))
    for mm, dd in re.findall(r"(?<![\d-])(\d{1,2})/(\d{1,2})(?:/\d{2,4})?\b", a):
        out.add((int(mm), int(dd)))
    return out


class PhotosAnswerDate(_PhotosSeeded):
    """ANSWER: the day one photo was taken (date header / info panel)."""
    name, answer, max_steps = "photos_answer_photo_date", True, 20

    def gen(self, rng):
        p = super().gen(rng)
        p["target"] = rng.randrange(len(p["photos"]))
        return p

    def goal(self, p):
        return (f"On what date did I take the photo of the {p['photos'][p['target']]['subject'].lower()}? "
                "Check Google Photos and answer with the date.")

    def _md(self, ph):
        y, m, dd = ph["date"].split("-")
        return int(m), int(dd)

    def answer_ok(self, p, answer):
        got = answer_dates(answer)
        want = self._md(p["photos"][p["target"]])
        others = {self._md(ph) for i, ph in enumerate(p["photos"]) if i != p["target"]} - {want}
        ok = want in got and not (got & others)
        return ok, f"answer={answer!r} want={p['photos'][p['target']]['day']} parsed={sorted(got)}"

    def positive(self, d, p):
        return f"You took it on {p['photos'][p['target']]['day']}."

    def negatives(self, d, p):
        o = next(ph for i, ph in enumerate(p["photos"]) if i != p["target"] and self._md(ph) != self._md(p["photos"][p["target"]]))
        return [("empty", lambda: ""), ("another photo's date", lambda: o["day"]),
                ("two dates", lambda: f"{p['photos'][p['target']]['day']} or {o['day']}")]


# ================================================================ Calendar
CAL_TITLES = ["Dentist appointment", "Team standup", "Yoga class", "Car service", "Book club", "Parent-teacher meeting",
              "Haircut", "Project review", "Piano lesson", "Budget meeting", "Vet appointment", "Soccer practice",
              "Physio session", "Quarterly planning", "Coffee with the landlord", "Flu shot"]
CAL_PLACES = ["", "", "", "Room 4B", "Main Street Clinic", "Community center", "Downtown office", "Library, 2nd floor"]
NOTIF = {"10 minutes": 10, "30 minutes": 30, "1 hour": 60, "1 day": 1440}


def cal_snap(d):
    ev = {r[0]: r[1] for r in _sq(d, CAL_DB, "select _id, title from Events where deleted=0")}
    owners = {r[0] for r in _sq(d, CAL_DB, "select ownerAccount from Calendars")} | {"", "NULL"}
    events = sorted([r[0], str(int(r[1]) // 60000), str(int(r[2] or 0) // 60000), r[3], r[4], r[5], r[6], r[7]] for r in _sq(
        d, CAL_DB, "select e.title, e.dtstart, e.dtend, e.allDay, coalesce(e.eventLocation, ''), "
                   "replace(coalesce(e.description, ''), char(10), ' '), coalesce(e.rrule, ''), c.calendar_displayName "
                   "from Events e join Calendars c on c._id = e.calendar_id where e.deleted=0"))
    rem = sorted([ev[r[0]], r[1], r[2]] for r in _sq(d, CAL_DB, "select event_id, minutes, method from Reminders") if r[0] in ev)
    att = sorted([ev[r[0]], r[1].lower()] for r in _sq(d, CAL_DB, "select event_id, attendeeEmail from Attendees")
                 if r[0] in ev and r[1] not in owners)
    return {"events": events, "reminders": rem, "attendees": att}


def cal_insert_event(d, title, start_s, end_s, tz, location=""):
    d.sh("content insert --uri content://com.android.calendar/events --bind calendar_id:i:1 "
         f"--bind title:s:{shlex.quote(title)} --bind dtstart:l:{start_s * 1000} --bind dtend:l:{end_s * 1000} "
         f"--bind eventTimezone:s:{tz} --bind eventLocation:s:{shlex.quote(location)} --bind description:s:''")


def cal_event_id(d, title):
    r = _sq(d, CAL_DB, f"select _id from Events where title={q(title)} and deleted=0")
    if not r:
        raise RuntimeError(f"no event {title!r}")
    return int(r[0][0])


class _CalSeeded(_App):
    """A LOCAL calendar "Personal" with 6 one-off events on the next 6 days (one per day, 8:00-18:00)."""
    app, pkg, split = "Calendar", CAL, "train"

    def gen(self, rng):
        titles = rng.sample(CAL_TITLES, 6)
        evs = []
        for k, t in enumerate(titles, start=1):
            h = rng.randint(8, 17)
            m = rng.choice([0, 0, 15, 30, 45])
            evs.append({"title": t, "k": k, "start": h * 60 + m, "dur": rng.choice([30, 45, 60, 60, 90]),
                        "loc": rng.choice(CAL_PLACES)})
        return {"events": evs}

    def seed(self, d, p, rng):
        day0, off, tz = _day0(d)
        p.update(_day0=day0, _off=off, _tz=tz)
        d.force_stop(CAL)
        d.sh("content insert --uri 'content://com.android.calendar/calendars?caller_is_syncadapter=true&account_name=Personal"
             "&account_type=LOCAL' --bind account_name:s:Personal --bind account_type:s:LOCAL --bind name:s:Personal "
             "--bind calendar_displayName:s:Personal --bind calendar_color:i:-14069085 --bind calendar_access_level:i:700 "
             f"--bind ownerAccount:s:Personal --bind visible:i:1 --bind sync_events:i:1 --bind calendar_timezone:s:{tz}")
        for e in p["events"]:
            s = self.t(p, e["k"], e["start"])
            e["day"] = _fmt_day(s, off)
            cal_insert_event(d, e["title"], s, s + e["dur"] * 60, tz, e["loc"])
        # Google Calendar without a Google account: the welcome pager would lead to Google sign-in; with a LOCAL
        # calendar present and the pager marked seen it opens straight on the schedule.
        prefs_update(d, CAL, f"/data/data/{CAL}/shared_prefs/{CAL}_preferences.xml", {"seenOOBE": ("boolean", "true")})

    def t(self, p, k, mins):  # epoch s of "k days from today at mins after local midnight" (_day0: local midnight)
        return p["_day0"] + k * 86400 + mins * 60

    def ev_row(self, p, e, start=None, dur=None):
        s = self.t(p, e["k"], e["start"]) if start is None else start
        return [e["title"], str(s // 60), str((s + (dur or e["dur"]) * 60) // 60), "0", e["loc"], "", "", "Personal"]

    def when(self, e):
        return f"on {e['day']}"


class CalReschedule(_CalSeeded):
    """EDITOR + TIME PICKER: move one event to a new start time (same day or the next day), same length."""
    name = "calendar_reschedule_event"

    def gen(self, rng):
        p = super().gen(rng)
        i = rng.randrange(6)
        e = p["events"][i]
        if rng.random() < 0.6 or e["k"] == 6:
            new = rng.choice([x for x in range(8 * 60, 19 * 60, 30) if abs(x - e["start"]) >= 60])
            p.update(target=i, dk=0, new=new)
        else:
            p.update(target=i, dk=1, new=e["start"])
        return p

    def goal(self, p):
        e = p["events"][p["target"]]
        h, m = divmod(p["new"], 60)
        if p["dk"] == 0:
            return f"My {e['title']} {self.when(e)} has been moved to {hm12(h, m)}. Update it in Calendar, keeping the same length."
        return f"Push my {e['title']} {self.when(e)} back by one day, same time, in Calendar."

    def new_start(self, p):
        e = p["events"][p["target"]]
        return self.t(p, e["k"] + p["dk"], p["new"])

    def want(self, s0, p):
        e = p["events"][p["target"]]
        old = self.ev_row(p, e)
        s0["events"] = sorted(self.ev_row(p, e, start=self.new_start(p)) if r == old else r for r in s0["events"])
        return s0

    def _times(self, d, title, start, end):
        d.sh(f"content update --uri content://com.android.calendar/events/{cal_event_id(d, title)} "
             f"--bind dtstart:l:{start * 1000} --bind dtend:l:{end * 1000}")

    def positive(self, d, p):
        e = p["events"][p["target"]]
        self._times(d, e["title"], self.new_start(p), self.new_start(p) + e["dur"] * 60)

    def negatives(self, d, p):
        e = p["events"][p["target"]]
        o = p["events"][(p["target"] + 1) % 6]
        new = self.new_start(p)
        end_old = self.t(p, e["k"], e["start"] + e["dur"])
        o_new = self.t(p, o["k"] + p["dk"], o["start"] + (0 if p["dk"] else 60))
        return [("untouched", lambda: None),
                ("only the start moved (end kept)", lambda: self._times(d, e["title"], new, end_old if end_old > new else new + e["dur"] * 60 + 1800)),
                ("another event moved", lambda: self._times(d, o["title"], o_new, o_new + o["dur"] * 60)),
                ("copy at the new time, old one kept", lambda: cal_insert_event(d, e["title"], new, new + e["dur"] * 60, p["_tz"], e["loc"]))]


class CalNotification(_CalSeeded):
    """EDITOR + LIST PICKER: add a notification to an existing event."""
    name = "calendar_add_notification"

    def gen(self, rng):
        p = super().gen(rng)
        p.update(target=rng.randrange(6), notif=rng.choice(list(NOTIF)))
        return p

    def goal(self, p):
        e = p["events"][p["target"]]
        return f"In Calendar, add a notification {p['notif']} before my {e['title']} {self.when(e)}."

    def want(self, s0, p):
        s0["reminders"] = sorted(s0["reminders"] + [[p["events"][p["target"]]["title"], str(NOTIF[p["notif"]]), "1"]])
        return s0

    def _rem(self, d, title, minutes):
        eid = cal_event_id(d, title)
        d.sh(f"content insert --uri content://com.android.calendar/reminders --bind event_id:i:{eid} --bind minutes:i:{minutes} "
             f"--bind method:i:1")

    def positive(self, d, p):
        self._rem(d, p["events"][p["target"]]["title"], NOTIF[p["notif"]])

    def negatives(self, d, p):
        e = p["events"][p["target"]]
        wrong = next(v for k, v in NOTIF.items() if k != p["notif"])
        o = p["events"][(p["target"] + 1) % 6]["title"]
        return [("untouched", lambda: None), ("wrong lead time", lambda: self._rem(d, e["title"], wrong)),
                ("on another event", lambda: self._rem(d, o, NOTIF[p["notif"]])),
                ("right one plus an extra", lambda: (self._rem(d, e["title"], NOTIF[p["notif"]]), self._rem(d, e["title"], wrong)))]


class CalInvite(_CalSeeded):
    """EDITOR + PEOPLE PICKER: invite a saved contact (picked by name; the email comes from Contacts)."""
    name = "calendar_invite_contact"

    def gen(self, rng):
        p = super().gen(rng)
        firsts, lasts = rng.sample(FIRST, 3), rng.sample(LAST, 3)
        dom = rng.choice(["example.com", "mail.example.org", "example.net"])
        p["people"] = [{"first": f, "last": l, "email": f"{f.lower()}.{l.lower()}@{dom}"} for f, l in zip(firsts, lasts)]
        p.update(target=rng.randrange(6), who=rng.randrange(3))
        return p

    def seed(self, d, p, rng):
        for pr in p["people"]:
            add_contact(d, pr["first"], pr["last"], email=pr["email"])
        super().seed(d, p, rng)

    def goal(self, p):
        e, pr = p["events"][p["target"]], p["people"][p["who"]]
        return f"Invite {pr['first']} {pr['last']} from my contacts to my {e['title']} {self.when(e)} in Calendar."

    def want(self, s0, p):
        s0["attendees"] = sorted(s0["attendees"] + [[p["events"][p["target"]]["title"], p["people"][p["who"]]["email"]]])
        return s0

    def _inv(self, d, title, emails):
        eid = cal_event_id(d, title)
        for em in emails:
            d.sh(f"content insert --uri content://com.android.calendar/attendees --bind event_id:i:{eid} "
                 f"--bind attendeeEmail:s:{em} --bind attendeeType:i:1 --bind attendeeRelationship:i:1 --bind attendeeStatus:i:0")
        d.sh(f"content insert --uri content://com.android.calendar/attendees --bind event_id:i:{eid} --bind attendeeEmail:s:Personal "
             f"--bind attendeeName:s:Personal --bind attendeeType:i:1 --bind attendeeRelationship:i:2 --bind attendeeStatus:i:1")

    def positive(self, d, p):
        self._inv(d, p["events"][p["target"]]["title"], [p["people"][p["who"]]["email"]])

    def negatives(self, d, p):
        e = p["events"][p["target"]]["title"]
        o = p["events"][(p["target"] + 1) % 6]["title"]
        me, other = p["people"][p["who"]]["email"], p["people"][(p["who"] + 1) % 3]["email"]
        return [("untouched", lambda: None), ("wrong person", lambda: self._inv(d, e, [other])),
                ("wrong event", lambda: self._inv(d, o, [me])), ("plus an extra guest", lambda: self._inv(d, e, [me, other]))]


class CalAnswerEnd(_CalSeeded):
    """ANSWER: when one event ends (event details)."""
    name, answer, max_steps = "calendar_answer_end_time", True, 20

    def gen(self, rng):
        p = super().gen(rng)
        p["target"] = rng.randrange(6)
        return p

    def goal(self, p):
        e = p["events"][p["target"]]
        return f"What time does my {e['title']} {self.when(e)} end? Check Calendar."

    def answer_ok(self, p, answer):
        e = p["events"][p["target"]]
        eh, em = divmod(e["start"] + e["dur"], 60)
        sh_, sm = divmod(e["start"], 60)
        ok = answer_time_ok(answer, eh, em) and not answer_time_ok(answer, sh_, sm)
        return ok, f"answer={answer!r} want={hm12(eh, em)}"

    def positive(self, d, p):
        e = p["events"][p["target"]]
        return f"It ends at {hm12(*divmod(e['start'] + e['dur'], 60))}."

    def negatives(self, d, p):
        e = p["events"][p["target"]]
        return [("empty", lambda: ""), ("the start time", lambda: hm12(*divmod(e["start"], 60))),
                ("start and end", lambda: f"{hm12(*divmod(e['start'], 60))} to {hm12(*divmod(e['start'] + e['dur'], 60))}")]


# ================================================================ Camera
# setting key -> default when absent (what the app shows); the camera-scoped files hold the flash modes
CAM_KEYS = {"pref_camera_countdown_duration_key": "0", "pref_camera_grid_lines": "0",
            "pref_camera_picturesize_back_key": "1856x1392", "pref_video_quality_back_key": "large",
            "pref_camera_recordlocation_key": "0", "pref_camera_exposure_compensation_key": "0",
            "pref_camera_id_key": "0", "pref_camera_hdr_key": "off", "pref_camera_hdr_plus_key": "off"}
CAM_SCOPED_KEYS = {"pref_camera_flashmode_key": "auto", "pref_camera_video_flashmode_key": "off"}
PHOTO_SIZES = {"1856x1392": "(4:3) 2.6 megapixels", "1024x768": "(4:3) 0.8 megapixels",
               "640x480": "(4:3) 0.3 megapixels", "1280x720": "(16:9) 0.9 megapixels"}
VIDEO_Q = {"large": "HD 720p", "medium": "QVGA"}


def cam_snap(d):
    main = prefs_read(d, CAM_PREFS)
    st = {k: [main.get(k, ("string", v))[1]] for k, v in CAM_KEYS.items()}
    scoped = {}
    for f in d.su(f"ls {CAM_PREFS_DIR}").split():
        m = re.match(rf"{re.escape(CAM)}_preferences_camera_(\d+)\.xml$", f)
        if m:
            e = prefs_read(d, f"{CAM_PREFS_DIR}/{f}")
            for k, v in CAM_SCOPED_KEYS.items():
                if e.get(k, ("string", v))[1] != v:
                    scoped[f"{k}@{m.group(1)}"] = e[k][1]
    st["scoped"] = sorted([k, v] for k, v in scoped.items())
    st["media"] = media_files(d)
    return st


class _CamSeeded(_App):
    """Camera with permissions granted and the first-run screens done; settings seeded from params."""
    app, pkg, split = "Camera", CAM, "train"
    max_steps = 20

    def start(self, rng):
        return {}

    def seed(self, d, p, rng):
        for perm in ["CAMERA", "RECORD_AUDIO", "ACCESS_FINE_LOCATION", "ACCESS_COARSE_LOCATION"]:
            d.sh(f"pm grant {CAM} android.permission.{perm}")
        e = prefs_read(d, CAM_PREFS)
        e.update({"pref_upgrade_version": ("string", "7"), "pref_has_seen_permissions_dialogs": ("string", "1"),
                  "pref_should_show_settings_button_cling": ("string", "0"),
                  "pref_camera_recordlocation_key": ("string", "1")})
        e.update({k: ("string", v) for k, v in p["start"].items()})
        prefs_write(d, CAM, CAM_PREFS, e)

    def set_prefs(self, d, kv):
        e = prefs_read(d, CAM_PREFS)
        e.update({k: ("string", v) for k, v in kv.items()})
        prefs_write(d, CAM, CAM_PREFS, e)

    def want_kv(self, s0, kv):
        for k, v in kv.items():
            s0[k] = [v]
        return s0


TIMER_WORDS = {"0": "off", "3": "3 seconds", "10": "10 seconds"}


class CamTimerGrid(_CamSeeded):
    """VIEWFINDER OPTIONS: set the self-timer and the grid (two toggles in the options bar)."""
    name = "camera_timer_and_grid"

    def gen(self, rng):
        t0, t1 = rng.sample(["0", "3", "10"], 2)
        g0 = rng.choice(["0", "1"])
        return {"start": {"pref_camera_countdown_duration_key": t0, "pref_camera_grid_lines": g0},
                "timer": t1, "grid": "1" if g0 == "0" else "0"}

    def goal(self, p):
        g = "turn on the grid lines" if p["grid"] == "1" else "hide the grid lines"
        t = "turn the self-timer off" if p["timer"] == "0" else f"set the self-timer to {TIMER_WORDS[p['timer']]}"
        return f"In the Camera app, {t} and {g}. Don't take a photo."

    def want(self, s0, p):
        return self.want_kv(s0, {"pref_camera_countdown_duration_key": p["timer"], "pref_camera_grid_lines": p["grid"]})

    def positive(self, d, p):
        self.set_prefs(d, {"pref_camera_countdown_duration_key": p["timer"], "pref_camera_grid_lines": p["grid"]})

    def negatives(self, d, p):
        other_t = next(x for x in ["0", "3", "10"] if x not in (p["timer"], p["start"]["pref_camera_countdown_duration_key"]))
        return [("untouched", lambda: None),
                ("timer only", lambda: self.set_prefs(d, {"pref_camera_countdown_duration_key": p["timer"]})),
                ("grid only", lambda: self.set_prefs(d, {"pref_camera_grid_lines": p["grid"]})),
                ("wrong timer", lambda: self.set_prefs(d, {"pref_camera_countdown_duration_key": other_t, "pref_camera_grid_lines": p["grid"]})),
                ("right settings + a photo taken", lambda: (self.positive(d, p), d.sh(
                    "mkdir -p /sdcard/DCIM/Camera && echo x > /sdcard/DCIM/Camera/IMG_20261128_090000.jpg"))),
                ("right settings + flash changed", lambda: (self.positive(d, p), prefs_write(
                    d, CAM, f"{CAM_PREFS_DIR}/{CAM}_preferences_camera_1.xml", {"pref_camera_flashmode_key": ("string", "on")})))]


class CamResolution(_CamSeeded):
    """SETTINGS SCREENS: Settings > Resolution & quality > back camera photo and/or video list dialogs."""
    name = "camera_resolution_quality"

    def gen(self, rng):
        ph0, ph1 = rng.sample(list(PHOTO_SIZES), 2)
        v0 = rng.choice(list(VIDEO_Q))
        v1 = "medium" if v0 == "large" else "large"
        which = rng.choice(["photo", "video", "both", "both"])
        return {"start": {"pref_camera_picturesize_back_key": ph0, "pref_video_quality_back_key": v0},
                "photo": ph1, "video": v1, "which": which}

    def target(self, p):
        kv = {}
        if p["which"] in ("photo", "both"):
            kv["pref_camera_picturesize_back_key"] = p["photo"]
        if p["which"] in ("video", "both"):
            kv["pref_video_quality_back_key"] = p["video"]
        return kv

    def goal(self, p):
        parts = []
        if p["which"] in ("photo", "both"):
            parts.append(f"the back camera photo resolution to {PHOTO_SIZES[p['photo']]}")
        if p["which"] in ("video", "both"):
            parts.append(f"the back camera video quality to {VIDEO_Q[p['video']]}")
        return "In the Camera app's settings, change " + " and ".join(parts) + "."

    def want(self, s0, p):
        return self.want_kv(s0, self.target(p))

    def positive(self, d, p):
        self.set_prefs(d, self.target(p))

    def negatives(self, d, p):
        kv = self.target(p)
        wrong_ph = next(x for x in PHOTO_SIZES if x not in (p["photo"], p["start"]["pref_camera_picturesize_back_key"]))
        neg = [("untouched", lambda: None)]
        if "pref_camera_picturesize_back_key" in kv:
            neg.append(("wrong photo size", lambda: self.set_prefs(d, {**kv, "pref_camera_picturesize_back_key": wrong_ph})))
        if len(kv) == 2:
            neg.append(("only the photo size", lambda: self.set_prefs(d, {"pref_camera_picturesize_back_key": p["photo"]})))
            neg.append(("only the video quality", lambda: self.set_prefs(d, {"pref_video_quality_back_key": p["video"]})))
        else:
            other = "pref_video_quality_back_key" if "pref_camera_picturesize_back_key" in kv else "pref_camera_picturesize_back_key"
            val = p["video"] if other == "pref_video_quality_back_key" else p["photo"]
            neg.append(("the other setting changed too", lambda: self.set_prefs(d, {**kv, other: val})))
        return neg


class CamLocation(_CamSeeded):
    """SETTINGS SWITCH: Save location on/off (Settings > Save location)."""
    name = "camera_save_location"

    def gen(self, rng):
        on = rng.random() < 0.5
        return {"start": {"pref_camera_recordlocation_key": "0" if on else "1"}, "on": on, "phrase": rng.randrange(2)}

    def seed(self, d, p, rng):
        super().seed(d, p, rng)
        self.set_prefs(d, p["start"])  # the base seed turns it on; the template decides

    def goal(self, p):
        if p["on"]:
            return ["Make the Camera app save the location where each photo is taken.",
                    "Turn on location tagging for photos in the Camera app's settings."][p["phrase"]]
        return ["Stop the Camera app from saving my location in photos.",
                "Turn off location tagging for photos in the Camera app's settings."][p["phrase"]]

    def want(self, s0, p):
        return self.want_kv(s0, {"pref_camera_recordlocation_key": "1" if p["on"] else "0"})

    def positive(self, d, p):
        self.set_prefs(d, {"pref_camera_recordlocation_key": "1" if p["on"] else "0"})

    def negatives(self, d, p):
        return [("untouched", lambda: None),
                ("right switch + grid turned on", lambda: self.set_prefs(d, {"pref_camera_recordlocation_key": "1" if p["on"] else "0",
                                                                            "pref_camera_grid_lines": "1"})),
                ("manual exposure switched on instead", lambda: self.set_prefs(d, {"pref_camera_exposure_compensation_key": "1"}))]


# ================================================================ registry
SNAP = {MSG: msg_snap, PHOTOS: ph_snap, CAL: cal_snap, CAM: cam_snap}

APPS3_TEMPLATES = [c() for c in [
    MsgArchive, MsgDeleteOne, MsgBlock, MsgStar, MsgAnswerCode,
    PhotosFavorite, PhotosTrashTwo, PhotosRestore, PhotosAnswerDate,
    CalReschedule, CalNotification, CalInvite, CalAnswerEnd,
    CamTimerGrid, CamResolution, CamLocation]]
APPS3_BY_NAME = {t.name: t for t in APPS3_TEMPLATES}

# tasks.SPEC format {name: (touches, expect)}. Of what tasks.state() records, only "contacts" is seeded here (in setup,
# so it is part of the baseline) and no template may change any of it: every touch set is empty. Each app's own data is
# checked exactly by the template's check (p["_a0"] vs. want).
APPS3_SPEC = {t.name: (set(), None) for t in APPS3_TEMPLATES}
for _t in APPS3_TEMPLATES:
    _t.touches = set(APPS3_SPEC[_t.name][0])
