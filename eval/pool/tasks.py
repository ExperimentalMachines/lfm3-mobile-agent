"""Round 15 task pool (docs/preregistrations/round-15-verified-own-rollouts.md).

Each template: a goal with random parameters, a seeded start state (on top of the `pool_base` snapshot), a read-only
checker of the device state (or of the agent's answer), a scripted POSITIVE end state and scripted NEGATIVE end states
used to validate the checker (eval/pool/validate.py). Nothing here comes from AndroidWorld, MobileWorld or AndroidLab:
the apps are the generic system apps the project already trains on (Settings, Clock, Chrome, Contacts, Files, Phone)
plus F-Droid apps none of the three benchmarks uses; templates that match an AndroidWorld template (Wi-Fi, Bluetooth,
brightness, add contact, timer, stopwatch, delete/move file, open app, camera, SMS, expenses, recipes, notes in Markor)
are not written.

split: "train" | "heldout_template" (same apps, unseen template) | "heldout_app" (Catima, openScale: apps never trained on).
"""
import json
import random
import re
import shlex
import time
import urllib.parse

from device import DESKCLOCK_DB, Dev

HABITS_DB = "/data/data/org.isoron.uhabits/databases/uhabits.db"
NOTES_DB = "/data/data/com.philkes.notallyx/databases/NotallyDatabase"
CARDS_DB = "/data/data/me.hackerchick.catima/databases/Catima.db"
SCALE_DB = "/data/data/com.health.openscale/databases/openScale.db"
DL = "/sdcard/Download"

FIRST = ["Maria", "James", "Aisha", "Kenji", "Sofia", "Daniel", "Priya", "Lucas", "Nora", "Omar", "Elena", "Victor",
         "Hana", "Mateo", "Grace", "Ivan", "Leila", "Tomas", "Zara", "Felix"]
LAST = ["Lopez", "Carter", "Okafor", "Tanaka", "Rossi", "Kim", "Sharma", "Silva", "Berg", "Haddad", "Novak", "Reyes",
        "Park", "Duarte", "Walsh", "Petrov", "Nasser", "Kowal", "Mensah", "Brandt"]
WORDS = ["Garden", "Budget", "Trip", "Reading", "Workout", "Groceries", "Ideas", "Recipes", "Meeting", "Birthday",
         "Project", "Movies", "Books", "Packing", "Chores", "Plants", "Music", "Study", "Travel", "Gifts"]
HABITS = ["Drink water", "Read 20 pages", "Morning walk", "Meditate", "Stretch", "Floss", "Journal", "Practice guitar",
          "No sugar", "Learn Spanish", "Go to bed by 11", "Cold shower", "Call family", "Take vitamins", "Run 5k"]
ITEMS = ["eggs", "milk", "bread", "apples", "rice", "coffee", "tomatoes", "cheese", "pasta", "onions", "yogurt", "tea"]
WIKI = ["Banana", "Saturn", "Mount Everest", "Coffee", "Honey bee", "Volcano", "Chess", "Penguin", "Jazz", "Tokyo",
        "Lighthouse", "Octopus", "Photosynthesis", "Bicycle", "Tea", "Rainbow", "Glacier", "Violin", "Pyramid", "Cactus"]
QUERIES = ["weather in Lisbon", "how to boil an egg", "best hiking trails near Denver", "population of Canada",
           "symptoms of dehydration", "how tall is the Eiffel Tower", "easy banana bread recipe", "train times London to Paris",
           "how to fix a flat bike tire", "what is a black hole", "cheap flights to Tokyo", "how many ounces in a cup"]
STORES = ["BookNook", "FreshMart", "CoffeeCorner", "PetPlanet", "GreenGrocer", "CinemaMax", "FitZone", "TechHub"]
DEVICE_NAMES = ["Kitchen Phone", "Travel Phone", "Dad's Phone", "Work Pixel", "Studio Phone", "Spare Phone"]
TIMEOUTS = {"15 seconds": 15000, "30 seconds": 30000, "1 minute": 60000, "2 minutes": 120000, "5 minutes": 300000,
            "10 minutes": 600000, "30 minutes": 1800000}


# ---------------------------------------------------------------- helpers
def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9: ]+", " ", (s or "").lower())).strip()


def digits(s):
    return re.sub(r"\D", "", s or "")


def numbers(s):
    return [float(x.replace(",", "")) for x in re.findall(r"-?\d[\d,]*\.?\d*", s or "")]


def answer_has(answer, want, operands, tol=1e-6):
    """The wanted number appears in the answer and every other number in it is one of the task's operands, so "570 is
    15 times 38" passes and "560 or 570" does not. (Until 2026-11-29 only the last number counted.)"""
    ns = numbers(answer)
    if not any(abs(x - want) < tol for x in ns):
        return False
    return all(abs(x - want) < tol or any(abs(abs(x) - o) < 1e-9 for o in operands) for x in ns)


def hm12(h, m):
    return f"{(h % 12) or 12}:{m:02d} {'AM' if h < 12 else 'PM'}"


def rand_time(rng, lo=5, hi=22, avoid=((8, 30), (9, 0))):
    while True:
        h, m = rng.randint(lo, hi), rng.choice([0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55])
        if (h, m) not in avoid:
            return h, m


def answer_time_ok(answer, h, m):
    a = (answer or "").lower()
    for hh, mm, ap in re.findall(r"(\d{1,2})[:.](\d{2})\s*([ap]\.?m\.?)?", a):
        hh, mm = int(hh), int(mm)
        if mm != m:
            continue
        if ap:
            hh24 = hh % 12 + (12 if ap.startswith("p") else 0)
            if hh24 == h:
                return True
        elif hh == h or (hh % 12) == (h % 12):
            return True
    return False


# ---- clock
def alarms(d):
    return [dict(id=int(r[0]), h=int(r[1]), m=int(r[2]), on=r[3] == "1", label=r[4] if len(r) > 4 else "", days=int(r[5]))
            for r in d.sql(DESKCLOCK_DB, "select _id,hour,minutes,enabled,label,daysofweek from alarm_templates")]


def add_alarm(d, h, m, label="", wait=8.0):
    """Create an enabled alarm through Clock's own SET_ALARM intent (no UI). A first intent sent while Clock is still
    cold-starting after a snapshot restore can be dropped, so poll the database and resend once (seen 2026-11-28)."""
    cmd = (f"am start -a android.intent.action.SET_ALARM --ei android.intent.extra.alarm.HOUR {h} "
           f"--ei android.intent.extra.alarm.MINUTES {m} --ez android.intent.extra.alarm.SKIP_UI true")
    if label:
        cmd += f" --es android.intent.extra.alarm.MESSAGE {shlex.quote(label)}"
    for _ in range(2):
        before = len(find_alarm(d, h, m))
        d.sh(cmd)
        t0 = time.time()
        while time.time() - t0 < wait:
            time.sleep(0.5)
            if len(find_alarm(d, h, m)) > before:
                time.sleep(0.5)
                return
    raise RuntimeError(f"alarm {h}:{m:02d} not created after two SET_ALARM intents")


def clock_sql(d, stmts):
    d.force_stop("com.google.android.deskclock")
    d.su(f"sqlite3 {DESKCLOCK_DB} {shlex.quote(';'.join(stmts) + ';')}")


def find_alarm(d, h, m, on=None):
    return [a for a in alarms(d) if a["h"] == h and a["m"] == m and (on is None or a["on"] == on)]


# ---- contacts
def add_contact(d, first, last, phone=None, email=None):
    d.sh("content insert --uri content://com.android.contacts/raw_contacts --bind account_type:n: --bind account_name:n:")
    rid = max(int(r["_id"]) for r in d.content_rows("content://com.android.contacts/raw_contacts", "_id"))
    name = f"{first} {last}"
    d.sh(f"content insert --uri content://com.android.contacts/data --bind raw_contact_id:i:{rid} "
         f"--bind mimetype:s:vnd.android.cursor.item/name --bind data1:s:{shlex.quote(name)} "
         f"--bind data2:s:{shlex.quote(first)} --bind data3:s:{shlex.quote(last)}")
    if phone:
        d.sh(f"content insert --uri content://com.android.contacts/data --bind raw_contact_id:i:{rid} "
             f"--bind mimetype:s:vnd.android.cursor.item/phone_v2 --bind data1:s:{shlex.quote(phone)} --bind data2:i:2")
    if email:
        d.sh(f"content insert --uri content://com.android.contacts/data --bind raw_contact_id:i:{rid} "
             f"--bind mimetype:s:vnd.android.cursor.item/email_v2 --bind data1:s:{shlex.quote(email)} --bind data2:i:1")
    return rid


def contacts(d):
    """display name -> {phones, emails, starred, raw ids} for non-deleted contacts."""
    out = {}
    for r in d.content_rows("content://com.android.contacts/data", "raw_contact_id:contact_id:mimetype:data1"):
        cid = r.get("contact_id")
        if not cid or cid == "NULL":
            continue
        e = out.setdefault(cid, {"name": None, "phones": [], "emails": []})
        mt = r.get("mimetype", "")
        if mt.endswith("/name"):
            e["name"] = r.get("data1")
        elif mt.endswith("/phone_v2"):
            e["phones"].append(r.get("data1"))
        elif mt.endswith("/email_v2"):
            e["emails"].append(r.get("data1"))
    star = {r["_id"]: r.get("starred") == "1" for r in d.content_rows("content://com.android.contacts/contacts", "_id:starred")}
    res = {}
    for cid, e in out.items():
        if cid in star and e["name"]:
            res[e["name"]] = {**e, "starred": star[cid], "cid": cid}
    return res


def contact_phone(rng):
    return f"+1 {rng.randint(201, 989)} 555 {rng.randint(100, 199):04d}"


def seed_people(d, rng, n=3):
    people = []
    firsts, lasts = rng.sample(FIRST, n), rng.sample(LAST, n)
    for f, l in zip(firsts, lasts):
        ph = contact_phone(rng)
        add_contact(d, f, l, ph)
        people.append({"first": f, "last": l, "name": f"{f} {l}", "phone": ph})
    return people


# ---- apps with sqlite stores
def habits(d):
    return [dict(id=int(r[0]), name=r[1], archived=r[2] == "1", fnum=int(r[3] or 0), fden=int(r[4] or 0))
            for r in d.sql(HABITS_DB, "select id,name,archived,freq_num,freq_den from Habits")]


def add_habit(d, name, pos=0):
    uid = "%032x" % random.getrandbits(128)
    d.app_db_write("org.isoron.uhabits", HABITS_DB, [
        "insert into Habits(archived,color,description,freq_den,freq_num,highlight,name,position,type,target_type,"
        f"target_value,unit,question,uuid) values(0,{pos % 10},'',1,1,0,{q(name)},{pos},0,0,0,'','',{q(uid)})"])


def notes(d):
    rows = d.sql(NOTES_DB, "select id,type,folder,title,pinned,replace(body,char(10),' '),items from BaseNote")
    return [dict(id=int(r[0]), type=r[1], folder=r[2], title=r[3], pinned=r[4] == "1", body=r[5], items="|".join(r[6:]))
            for r in rows]


def add_note(d, title, body, ts):
    d.app_db_write("com.philkes.notallyx", NOTES_DB, [
        "insert into BaseNote(type,folder,color,title,pinned,timestamp,modifiedTimestamp,labels,body,spans,items,images,"
        f"files,audios,reminders,viewMode,isPinnedToStatus) values('NOTE','NOTES','DEFAULT',{q(title)},0,{ts},{ts},'[]',"
        f"{q(body)},'[]','[]','[]','[]','[]','[]','EDIT',0)"])


def cards(d):
    return [dict(id=int(r[0]), store=r[1], cardid=r[2], star=r[3] == "1", note=r[4] if len(r) > 4 else "")
            for r in d.sql(CARDS_DB, "select _id,store,cardid,starstatus,note from cards")]


def add_card(d, store, cardid):
    d.app_db_write("me.hackerchick.catima", CARDS_DB, [
        "insert into cards(store,note,balance,cardid,barcodetype,barcodeencoding,headercolor,starstatus,archive) "
        f"values({q(store)},'','0',{q(cardid)},'CODE_128','ISO-8859-1',-12627531,0,0)",
        "insert into fts(docid,store,note) select _id,store,note from cards where _id=(select max(_id) from cards)"])


def weights(d):
    return [dict(mid=int(r[0]), ts=int(r[1]), kg=float(r[2])) for r in d.sql(
        SCALE_DB, "select m.id,m.timestamp,v.floatValue from Measurement m join MeasurementValue v on v.measurementId=m.id "
                  "where v.typeId=1 order by m.timestamp")]


def add_weight(d, kg, ts):
    d.app_db_write("com.health.openscale", SCALE_DB, [
        f"insert into Measurement(userId,timestamp) values(1,{ts})",
        f"insert into MeasurementValue(measurementId,typeId,floatValue) values((select max(id) from Measurement),1,{kg})"])


def q(s):
    return "'" + str(s).replace("'", "''") + "'"


def chrome_urls(d, wait=20.0, want=None):
    """URLs in Chrome's history. Chrome commits its History database ~10 s after going to the background, so send it
    home and poll a copy (the live file is locked) until `want(urls)` holds or `wait` seconds pass. (Until 2026-11-29 it
    stopped at the first non-empty history, so an older URL could end the wait before the new one was committed.)"""
    d.home()
    t0, urls = time.time(), []
    while True:
        out = d.su("cp /data/data/com.android.chrome/app_chrome/Default/History /data/local/tmp/h.db && "
                   "sqlite3 /data/local/tmp/h.db 'select url from urls'")
        urls = [u for u in out.splitlines() if u.startswith("http")]
        if (want(urls) if want else urls) or time.time() - t0 > wait:
            return urls
        time.sleep(2)


def files_in_dl(d):
    return [x for x in d.sh(f"ls -1A {DL}").splitlines() if x and "No such file" not in x]


# ---------------------------------------------------------------- template class
def settle_check(t, d, p, answer, wait=2.0):
    """Exact check (full_check, below) after the device settles; one re-check 3 s later if the first says no (async
    app writes). A simulated-app task's server lock (taken in prepare) is released after the check."""
    try:
        time.sleep(wait)
        ok, info = full_check(t, d, p, answer)
        if not ok:
            time.sleep(3.0)
            ok, info = full_check(t, d, p, answer)
        try:
            _side_effects(d, p)
        except Exception as e:
            p["_side_effects"] = {"_error": f"{type(e).__name__}: {e}"}
        return ok, info
    finally:
        if getattr(t, "simapp", None):
            from simapps_base import sim_unlock  # local import: simapps_base imports this module
            sim_unlock(t.simapp)


class T:
    """One task template. Subclasses set name/app/split/complexity and implement gen/goal/setup/check/positive."""
    name = ""
    app = ""
    split = "train"
    max_steps = 20
    answer = False

    def gen(self, rng):
        return {}

    def goal(self, p):
        raise NotImplementedError

    def setup(self, d, p, rng):
        pass

    def check(self, d, p, answer) -> tuple[bool, str]:
        raise NotImplementedError

    def positive(self, d, p):
        """Scripted correct end state (or the correct answer string for answer tasks)."""
        raise NotImplementedError

    def negatives(self, d, p):
        """List of (label, fn) producing wrong end states; fn returns an answer string for answer tasks."""
        return []


# ================================================================ Settings
class DarkTheme(T):
    name, app = "settings_dark_theme", "Settings"

    def gen(self, rng):
        return {"on": rng.random() < 0.6}

    def goal(self, p):
        return "Turn on dark theme." if p["on"] else "Turn off dark theme."

    def setup(self, d, p, rng):
        d.sh(f"cmd uimode night {'no' if p['on'] else 'yes'}")

    def check(self, d, p, answer):
        on = "yes" in d.sh("cmd uimode night").lower()
        return on == p["on"], f"night={on}"

    def positive(self, d, p):
        d.sh(f"cmd uimode night {'yes' if p['on'] else 'no'}")

    def negatives(self, d, p):
        return [("untouched", lambda: None)]


class ScreenTimeout(T):
    name, app = "settings_screen_timeout", "Settings"

    def gen(self, rng):
        a, b = rng.sample(list(TIMEOUTS), 2)
        return {"target": a, "start": b}

    def goal(self, p):
        return f"Set the screen timeout to {p['target']}."

    def setup(self, d, p, rng):
        d.put_setting("system", "screen_off_timeout", TIMEOUTS[p["start"]])

    def check(self, d, p, answer):
        v = d.setting("system", "screen_off_timeout")
        return v == str(TIMEOUTS[p["target"]]), f"timeout={v}"

    def positive(self, d, p):
        d.put_setting("system", "screen_off_timeout", TIMEOUTS[p["target"]])

    def negatives(self, d, p):
        other = next(v for k, v in TIMEOUTS.items() if k not in (p["target"], p["start"]))
        return [("untouched", lambda: None), ("wrong value", lambda: d.put_setting("system", "screen_off_timeout", other))]


class FontSize(T):
    name, app = "settings_font_size", "Settings"

    def gen(self, rng):
        return {"which": rng.choice(["largest", "smallest"])}

    def goal(self, p):
        return f"Make the font size the {p['which']} it can be."

    def setup(self, d, p, rng):
        d.put_setting("system", "font_scale", "1.0")

    def check(self, d, p, answer):
        v = float(d.setting("system", "font_scale") or 1.0)
        return (v >= 1.29 if p["which"] == "largest" else v <= 0.851), f"font_scale={v}"

    def positive(self, d, p):
        d.put_setting("system", "font_scale", "1.3" if p["which"] == "largest" else "0.85")

    def negatives(self, d, p):
        return [("untouched", lambda: None),
                ("one step", lambda: d.put_setting("system", "font_scale", "1.15" if p["which"] == "largest" else "1.0"))]


class DoNotDisturb(T):
    name, app = "settings_dnd", "Settings"

    def gen(self, rng):
        return {"on": rng.random() < 0.7}

    def goal(self, p):
        return "Turn on Do Not Disturb." if p["on"] else "Turn off Do Not Disturb."

    def setup(self, d, p, rng):
        d.sh(f"cmd notification set_dnd {'off' if p['on'] else 'priority'}")

    def check(self, d, p, answer):
        z = d.setting("global", "zen_mode")
        return (z not in ("0", "null", "")) == p["on"], f"zen_mode={z}"

    def positive(self, d, p):
        d.sh(f"cmd notification set_dnd {'priority' if p['on'] else 'off'}")

    def negatives(self, d, p):
        return [("untouched", lambda: None)]


class Location(T):
    name, app = "settings_location", "Settings"

    def gen(self, rng):
        return {"on": rng.random() < 0.5}

    def goal(self, p):
        return "Turn on location." if p["on"] else "Turn off location."

    def setup(self, d, p, rng):
        d.sh(f"cmd location set-location-enabled {'false' if p['on'] else 'true'}")

    def check(self, d, p, answer):
        v = d.sh("cmd location is-location-enabled").strip()
        return (v == "true") == p["on"], f"location={v}"

    def positive(self, d, p):
        d.sh(f"cmd location set-location-enabled {'true' if p['on'] else 'false'}")

    def negatives(self, d, p):
        return [("untouched", lambda: None)]


class DeviceName(T):
    name, app = "settings_device_name", "Settings"

    def gen(self, rng):
        return {"name": rng.choice(DEVICE_NAMES)}

    def goal(self, p):
        return f"Change this phone's device name to \"{p['name']}\"."

    def check(self, d, p, answer):
        v = d.setting("global", "device_name")
        return norm(v) == norm(p["name"]), f"device_name={v}"

    def positive(self, d, p):
        d.put_setting("global", "device_name", p["name"])

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("partial", lambda: d.put_setting("global", "device_name", p["name"].split()[0]))]


class AboutPhone(T):
    name, app, answer = "settings_answer_about_phone", "Settings", True

    def gen(self, rng):
        return {"field": rng.choice(["android_version", "model", "build"])}

    def goal(self, p):
        return {"android_version": "What Android version is this phone running? Check in Settings.",
                "model": "What is this phone's model name? Check in Settings.",
                "build": "What is this phone's build number? Check in Settings."}[p["field"]]

    def setup(self, d, p, rng):
        p["truth"] = {"android_version": d.sh("getprop ro.build.version.release").strip(),
                      "model": d.sh("getprop ro.product.model").strip(),
                      "build": d.sh("getprop ro.build.display.id").strip()}[p["field"]]

    def check(self, d, p, answer):
        a, t = norm(answer), norm(p["truth"])
        if p["field"] == "android_version":
            ok = bool(re.search(rf"\b{re.escape(t)}\b", a))
        else:
            ok = t in a
        return ok, f"answer={answer!r} truth={p['truth']!r}"

    def positive(self, d, p):
        return p["truth"]

    def negatives(self, d, p):
        return [("empty", lambda: ""), ("wrong", lambda: "12" if p["field"] == "android_version" else "Pixel 7")]


class DarkAndTimeout(T):
    name, app, max_steps = "settings_multi_dark_timeout", "Settings", 25

    def gen(self, rng):
        return {"target": rng.choice(list(TIMEOUTS))}

    def goal(self, p):
        return f"Turn on dark theme and set the screen timeout to {p['target']}."

    def setup(self, d, p, rng):
        d.sh("cmd uimode night no")
        d.put_setting("system", "screen_off_timeout", 2147483647 if p["target"] != "30 minutes" else 15000)

    def check(self, d, p, answer):
        dark = "yes" in d.sh("cmd uimode night").lower()
        t = d.setting("system", "screen_off_timeout")
        return dark and t == str(TIMEOUTS[p["target"]]), f"dark={dark} timeout={t}"

    def positive(self, d, p):
        d.sh("cmd uimode night yes")
        d.put_setting("system", "screen_off_timeout", TIMEOUTS[p["target"]])

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("dark only", lambda: d.sh("cmd uimode night yes")),
                ("timeout only", lambda: d.put_setting("system", "screen_off_timeout", TIMEOUTS[p["target"]]))]


class AutoRotate(T):
    name, app, split = "settings_auto_rotate", "Settings", "heldout_template"

    def gen(self, rng):
        return {"on": rng.random() < 0.5}

    def goal(self, p):
        return "Turn on auto-rotate screen." if p["on"] else "Turn off auto-rotate screen."

    def setup(self, d, p, rng):
        d.put_setting("system", "accelerometer_rotation", 0 if p["on"] else 1)

    def check(self, d, p, answer):
        v = d.setting("system", "accelerometer_rotation")
        return (v == "1") == p["on"], f"accelerometer_rotation={v}"

    def positive(self, d, p):
        d.put_setting("system", "accelerometer_rotation", 1 if p["on"] else 0)

    def negatives(self, d, p):
        return [("untouched", lambda: None)]


class Time24h(T):
    name, app, split = "settings_24h_time", "Settings", "heldout_template"

    def goal(self, p):
        return "Switch the phone's clock to 24-hour time format."

    def setup(self, d, p, rng):
        d.put_setting("system", "time_12_24", 12)

    def check(self, d, p, answer):
        v = d.setting("system", "time_12_24")
        return v == "24", f"time_12_24={v}"

    def positive(self, d, p):
        d.put_setting("system", "time_12_24", 24)

    def negatives(self, d, p):
        return [("untouched", lambda: None)]


# ================================================================ Clock
class AlarmSet(T):
    name, app = "clock_alarm_set", "Clock"

    def gen(self, rng):
        h, m = rand_time(rng)
        return {"h": h, "m": m}

    def goal(self, p):
        return f"Set an alarm for {hm12(p['h'], p['m'])}."

    def check(self, d, p, answer):
        hit = find_alarm(d, p["h"], p["m"], on=True)
        return bool(hit), f"alarms={[(a['h'], a['m'], a['on']) for a in alarms(d)]}"

    def positive(self, d, p):
        add_alarm(d, p["h"], p["m"])

    def negatives(self, d, p):
        h2 = (p["h"] + 12) % 24
        return [("untouched", lambda: None), ("am/pm swapped", lambda: add_alarm(d, h2, p["m"])),
                ("disabled", lambda: (add_alarm(d, p["h"], p["m"]),
                                      clock_sql(d, [f"update alarm_templates set enabled=0 where hour={p['h']} and minutes={p['m']}"])))]


class AlarmLabel(T):
    name, app = "clock_alarm_label", "Clock"

    def gen(self, rng):
        h, m = rand_time(rng)
        return {"h": h, "m": m, "label": rng.choice(["Gym", "Medicine", "Call mom", "Pick up kids", "Standup", "Water plants"])}

    def goal(self, p):
        return f"Set an alarm for {hm12(p['h'], p['m'])} labeled \"{p['label']}\"."

    def check(self, d, p, answer):
        hit = [a for a in find_alarm(d, p["h"], p["m"], on=True) if norm(a["label"]) == norm(p["label"])]
        return bool(hit), f"alarms={[(a['h'], a['m'], a['on'], a['label']) for a in alarms(d)]}"

    def positive(self, d, p):
        add_alarm(d, p["h"], p["m"], p["label"])

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("no label", lambda: add_alarm(d, p["h"], p["m"]))]


class AlarmRelative(T):
    name, app = "clock_alarm_relative", "Clock"

    def gen(self, rng):
        return {"n": rng.choice([10, 15, 20, 30, 45, 60, 90])}

    def goal(self, p):
        n = p["n"]
        return f"Set an alarm for {n} minutes from now." if n < 60 else (
            "Set an alarm for 1 hour from now." if n == 60 else "Set an alarm for an hour and a half from now.")

    def setup(self, d, p, rng):
        _, h, m, _ = d.clock()
        p["t0"] = h * 60 + m

    def _ok_minutes(self, p):
        t = p["t0"] + p["n"]
        return {(x % 1440) for x in range(t - 1, t + 4)}

    def check(self, d, p, answer):
        ok = {x for x in self._ok_minutes(p)}
        hit = [a for a in alarms(d) if a["on"] and (a["h"] * 60 + a["m"]) in ok]
        return bool(hit), f"t0={p['t0']} want~{(p['t0'] + p['n']) % 1440} alarms={[(a['h'], a['m'], a['on']) for a in alarms(d)]}"

    def positive(self, d, p):
        t = (p["t0"] + p["n"]) % 1440
        add_alarm(d, t // 60, t % 60)

    def negatives(self, d, p):
        t = (p["t0"] + p["n"] + 30) % 1440
        t12 = (p["t0"] + p["n"] + 720) % 1440
        return [("untouched", lambda: None), ("30 min off", lambda: add_alarm(d, t // 60, t % 60)),
                ("12 h off", lambda: add_alarm(d, t12 // 60, t12 % 60))]


class AlarmDelete(T):
    name, app = "clock_alarm_delete", "Clock"

    def gen(self, rng):
        ts = []
        while len(ts) < 3:
            t = rand_time(rng)
            if t not in ts:
                ts.append(t)
        return {"times": ts, "target": 1}

    def goal(self, p):
        h, m = p["times"][p["target"]]
        return f"Delete my {hm12(h, m)} alarm."

    def setup(self, d, p, rng):
        for h, m in p["times"]:
            add_alarm(d, h, m)
        d.home()

    def check(self, d, p, answer):
        th, tm = p["times"][p["target"]]
        gone = not find_alarm(d, th, tm)
        others = all(find_alarm(d, h, m) for i, (h, m) in enumerate(p["times"]) if i != p["target"])
        return gone and others, f"gone={gone} others_kept={others}"

    def positive(self, d, p):
        h, m = p["times"][p["target"]]
        clock_sql(d, [f"delete from alarm_instances where alarm_id in (select _id from alarm_templates where hour={h} and minutes={m})",
                      f"delete from alarm_templates where hour={h} and minutes={m}"])

    def negatives(self, d, p):
        h, m = p["times"][p["target"]]
        h0, m0 = p["times"][0]
        return [("untouched", lambda: None),
                ("disabled not deleted", lambda: clock_sql(d, [f"update alarm_templates set enabled=0 where hour={h} and minutes={m}"])),
                ("deleted all", lambda: clock_sql(d, ["delete from alarm_instances", "delete from alarm_templates"])),
                ("wrong one", lambda: clock_sql(d, [f"delete from alarm_templates where hour={h0} and minutes={m0}"]))]


class AlarmDisable(T):
    name, app = "clock_alarm_disable", "Clock"

    def gen(self, rng):
        return AlarmDelete.gen(self, rng)

    def goal(self, p):
        h, m = p["times"][p["target"]]
        return f"Turn off my {hm12(h, m)} alarm, but don't delete it."

    setup = AlarmDelete.setup

    def check(self, d, p, answer):
        th, tm = p["times"][p["target"]]
        t = find_alarm(d, th, tm)
        off = bool(t) and not any(a["on"] for a in t)
        others = all(find_alarm(d, h, m, on=True) for i, (h, m) in enumerate(p["times"]) if i != p["target"])
        return off and others, f"target={t} others_on={others}"

    def positive(self, d, p):
        h, m = p["times"][p["target"]]
        clock_sql(d, [f"update alarm_templates set enabled=0 where hour={h} and minutes={m}"])

    def negatives(self, d, p):
        h, m = p["times"][p["target"]]
        return [("untouched", lambda: None), ("deleted", lambda: AlarmDelete.positive(self, d, p)),
                ("all off", lambda: clock_sql(d, ["update alarm_templates set enabled=0"]))]


class AlarmEarliest(T):
    name, app, answer = "clock_answer_earliest_alarm", "Clock", True

    def gen(self, rng):
        ts = set()
        while len(ts) < 3:
            ts.add(rand_time(rng, 5, 7, avoid=()))
        return {"times": sorted(ts)}

    def goal(self, p):
        return "What time is my earliest alarm set for?"

    def setup(self, d, p, rng):
        for h, m in sorted(p["times"], key=lambda t: random.random()):
            add_alarm(d, h, m)
        d.home()

    def check(self, d, p, answer):
        h, m = p["times"][0]
        return answer_time_ok(answer, h, m), f"answer={answer!r} want={hm12(h, m)}"

    def positive(self, d, p):
        return hm12(*p["times"][0])

    def negatives(self, d, p):
        return [("empty", lambda: ""), ("second", lambda: hm12(*p["times"][1])), ("default", lambda: "8:30 AM")]


class TwoAlarms(T):
    name, app, max_steps = "clock_multi_two_alarms", "Clock", 30

    def gen(self, rng):
        a = rand_time(rng)
        b = rand_time(rng)
        while b == a:
            b = rand_time(rng)
        return {"a": a, "b": b}

    def goal(self, p):
        return f"Set two alarms: one for {hm12(*p['a'])} and one for {hm12(*p['b'])}."

    def check(self, d, p, answer):
        ok = bool(find_alarm(d, *p["a"], on=True)) and bool(find_alarm(d, *p["b"], on=True))
        return ok, f"alarms={[(a['h'], a['m'], a['on']) for a in alarms(d)]}"

    def positive(self, d, p):
        add_alarm(d, *p["a"])
        add_alarm(d, *p["b"])

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("first only", lambda: add_alarm(d, *p["a"]))]


class AlarmChange(T):
    name, app, split = "clock_alarm_change", "Clock", "heldout_template"

    def gen(self, rng):
        a = rand_time(rng)
        b = rand_time(rng)
        while b == a:
            b = rand_time(rng)
        return {"a": a, "b": b}

    def goal(self, p):
        return f"Change my {hm12(*p['a'])} alarm to {hm12(*p['b'])}."

    def setup(self, d, p, rng):
        add_alarm(d, *p["a"])
        d.home()

    def check(self, d, p, answer):
        ok = bool(find_alarm(d, *p["b"], on=True)) and not find_alarm(d, *p["a"])
        return ok, f"alarms={[(a['h'], a['m'], a['on']) for a in alarms(d)]}"

    def positive(self, d, p):
        clock_sql(d, [f"update alarm_templates set hour={p['b'][0]}, minutes={p['b'][1]} where hour={p['a'][0]} and minutes={p['a'][1]}"])

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("added new, kept old", lambda: add_alarm(d, *p["b"]))]


class AlarmWeekdays(T):
    name, app, split = "clock_alarm_weekdays", "Clock", "heldout_template"

    def gen(self, rng):
        h, m = rand_time(rng, 5, 7, avoid=())
        return {"h": h, "m": m}

    def goal(self, p):
        return f"Set an alarm for {hm12(p['h'], p['m'])} that repeats on weekdays only."

    def check(self, d, p, answer):
        hit = [a for a in find_alarm(d, p["h"], p["m"], on=True) if a["days"] == 31]
        return bool(hit), f"alarms={[(a['h'], a['m'], a['on'], a['days']) for a in alarms(d)]}"

    def positive(self, d, p):
        add_alarm(d, p["h"], p["m"])
        clock_sql(d, [f"update alarm_templates set daysofweek=31 where hour={p['h']} and minutes={p['m']}"])

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("no repeat", lambda: add_alarm(d, p["h"], p["m"])),
                ("every day", lambda: (add_alarm(d, p["h"], p["m"]),
                                       clock_sql(d, [f"update alarm_templates set daysofweek=127 where hour={p['h']} and minutes={p['m']}"])))]


# ================================================================ Contacts / Phone
class _People(T):
    app = "Contacts"

    def gen(self, rng):
        return {"seed": rng.randrange(10 ** 9)}

    def setup(self, d, p, rng):
        p["people"] = seed_people(d, random.Random(p["seed"]), 3)
        p["who"] = p["people"][1]

    def _cid(self, d, name):
        c = contacts(d).get(name)
        return c and c["cid"]


class ContactEditPhone(_People):
    name = "contacts_edit_phone"

    def setup(self, d, p, rng):
        super().setup(d, p, rng)
        p["new"] = contact_phone(random.Random(p["seed"] + 1))

    def goal(self, p):
        return f"Change {p['who']['name']}'s phone number to {p['new']}."

    def check(self, d, p, answer):
        c = contacts(d).get(p["who"]["name"])
        ok = bool(c) and any(digits(x)[-10:] == digits(p["new"])[-10:] for x in c["phones"]) \
            and not any(digits(x)[-10:] == digits(p["who"]["phone"])[-10:] for x in c["phones"])
        return ok, f"contact={c}"

    def positive(self, d, p):
        d.sh(f"content update --uri content://com.android.contacts/data --bind data1:s:{shlex.quote(p['new'])} "
             f"--where {shlex.quote('data1=' + q(p['who']['phone']))}")

    def negatives(self, d, p):
        return [("untouched", lambda: None),
                ("added, kept old", lambda: d.sh(
                    f"content insert --uri content://com.android.contacts/data --bind raw_contact_id:i:"
                    f"{self._rid(d, p)} --bind mimetype:s:vnd.android.cursor.item/phone_v2 --bind data1:s:{shlex.quote(p['new'])}"))]

    def _rid(self, d, p):
        rows = d.content_rows("content://com.android.contacts/data", "raw_contact_id:data1")
        return next(r["raw_contact_id"] for r in rows if r.get("data1") == p["who"]["name"])


class ContactAddEmail(_People):
    name = "contacts_add_email"

    def setup(self, d, p, rng):
        super().setup(d, p, rng)
        p["email"] = f"{p['who']['first'].lower()}.{p['who']['last'].lower()}@example.com"

    def goal(self, p):
        return f"Add the email address {p['email']} to {p['who']['name']}'s contact."

    def check(self, d, p, answer):
        c = contacts(d).get(p["who"]["name"])
        ok = bool(c) and any(norm(e) == norm(p["email"]) for e in c["emails"]) and \
            any(digits(x) == digits(p["who"]["phone"]) for x in c["phones"])
        return ok, f"contact={c}"

    def positive(self, d, p):
        rid = ContactEditPhone._rid(self, d, p)
        d.sh(f"content insert --uri content://com.android.contacts/data --bind raw_contact_id:i:{rid} "
             f"--bind mimetype:s:vnd.android.cursor.item/email_v2 --bind data1:s:{shlex.quote(p['email'])} --bind data2:i:1")

    def negatives(self, d, p):
        other = p["people"][0]
        return [("untouched", lambda: None),
                ("wrong contact", lambda: ContactAddEmail.positive(self, d, {**p, "who": other}))]


class ContactDelete(_People):
    name = "contacts_delete"

    def goal(self, p):
        return f"Delete the contact {p['who']['name']}."

    def check(self, d, p, answer):
        cs = contacts(d)
        ok = p["who"]["name"] not in cs and all(x["name"] in cs for x in p["people"] if x is not p["who"])
        return ok, f"contacts={sorted(cs)}"

    def positive(self, d, p):
        cid = self._cid(d, p["who"]["name"])
        d.sh(f"content delete --uri content://com.android.contacts/contacts/{cid}")

    def negatives(self, d, p):
        return [("untouched", lambda: None),
                ("wrong one", lambda: d.sh(f"content delete --uri content://com.android.contacts/contacts/{self._cid(d, p['people'][0]['name'])}"))]


class ContactFavorite(_People):
    name = "contacts_favorite"

    def goal(self, p):
        return f"Add {p['who']['name']} to my favorite contacts."

    def check(self, d, p, answer):
        cs = contacts(d)
        c = cs.get(p["who"]["name"])
        ok = bool(c) and c["starred"]
        return ok, f"contact={c}"

    def positive(self, d, p):
        cid = self._cid(d, p["who"]["name"])
        d.sh(f"content update --uri content://com.android.contacts/contacts/{cid} --bind starred:i:1")

    def negatives(self, d, p):
        return [("untouched", lambda: None),
                ("wrong one", lambda: d.sh(f"content update --uri content://com.android.contacts/contacts/"
                                           f"{self._cid(d, p['people'][0]['name'])} --bind starred:i:1"))]


class ContactAnswerPhone(_People):
    name, answer = "contacts_answer_phone", True

    def goal(self, p):
        return f"What is {p['who']['name']}'s phone number?"

    def check(self, d, p, answer):
        want = digits(p["who"]["phone"])[-10:]
        return want in digits(answer), f"answer={answer!r} want={p['who']['phone']}"

    def positive(self, d, p):
        return p["who"]["phone"]

    def negatives(self, d, p):
        return [("empty", lambda: ""), ("other person", lambda: p["people"][0]["phone"])]


class ContactRename(_People):
    name, split = "contacts_rename_last", "heldout_template"

    def setup(self, d, p, rng):
        super().setup(d, p, rng)
        p["new_last"] = next(x for x in LAST if x not in {y["last"] for y in p["people"]})

    def goal(self, p):
        return f"Change {p['who']['name']}'s last name to {p['new_last']}."

    def check(self, d, p, answer):
        want = f"{p['who']['first']} {p['new_last']}"
        cs = contacts(d)
        return want in cs and p["who"]["name"] not in cs, f"contacts={sorted(cs)}"

    def positive(self, d, p):
        nm = f"{p['who']['first']} {p['new_last']}"
        d.sh(f"content update --uri content://com.android.contacts/data --bind data1:s:{shlex.quote(nm)} "
             f"--bind data3:s:{shlex.quote(p['new_last'])} --where {shlex.quote('data1=' + q(p['who']['name']))}")

    def negatives(self, d, p):
        return [("untouched", lambda: None)]


class ContactEmailAndFavorite(ContactAddEmail):
    name, split, max_steps = "contacts_multi_email_favorite", "heldout_template", 25

    def goal(self, p):
        return f"Add the email {p['email']} to {p['who']['name']}'s contact and mark them as a favorite."

    def check(self, d, p, answer):
        a, ia = ContactAddEmail.check(self, d, p, answer)
        b, ib = ContactFavorite.check(self, d, p, answer)
        return a and b, f"{ia} starred={b}"

    def positive(self, d, p):
        ContactAddEmail.positive(self, d, p)
        ContactFavorite.positive(self, d, p)

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("email only", lambda: ContactAddEmail.positive(self, d, p)),
                ("favorite only", lambda: ContactFavorite.positive(self, d, p))]


class MissedCall(T):
    name, app, answer = "phone_answer_missed_call", "Phone", True

    def gen(self, rng):
        return {"seed": rng.randrange(10 ** 9)}

    def goal(self, p):
        return "What phone number was my most recent missed call from?"

    def setup(self, d, p, rng):
        r = random.Random(p["seed"])
        now = d.epoch() * 1000
        nums = [f"{r.randint(201, 989)}555{r.randint(1000, 9999)}" for _ in range(4)]
        # most recent first: an outgoing call, then the missed one we ask about, then older missed + incoming
        log = [(nums[0], 2, 25 * 60), (nums[1], 3, 80 * 60), (nums[2], 3, 200 * 60), (nums[3], 1, 300 * 60)]
        for n, t, ago in log:
            d.sh(f"content insert --uri content://call_log/calls --bind number:s:{n} --bind type:i:{t} "
                 f"--bind date:l:{now - ago * 1000} --bind duration:i:{0 if t == 3 else 64} --bind new:i:{1 if t == 3 else 0}")
        p["truth"] = nums[1]
        p["older"] = nums[2]
        p["outgoing"] = nums[0]

    def check(self, d, p, answer):
        return digits(p["truth"])[-10:] in digits(answer), f"answer={answer!r} want={p['truth']}"

    def positive(self, d, p):
        return f"({p['truth'][:3]}) {p['truth'][3:6]}-{p['truth'][6:]}"

    def negatives(self, d, p):
        return [("empty", lambda: ""), ("older missed", lambda: p["older"]), ("outgoing", lambda: p["outgoing"])]


# ================================================================ Chrome / Files
class ChromeWiki(T):
    name, app = "chrome_wikipedia", "Chrome"

    def gen(self, rng):
        return {"topic": rng.choice(WIKI)}

    def goal(self, p):
        return f"Open the Wikipedia article about {p['topic']} in Chrome."

    def check(self, d, p, answer):
        key = p["topic"].replace(" ", "_").lower()

        def hit(us):
            return any("wikipedia.org/wiki/" in u.lower() and urllib.parse.unquote(u).lower().split("/wiki/")[1]
                       .split("#")[0].replace(" ", "_").startswith(key) for u in us)
        urls = chrome_urls(d, want=hit)
        return hit(urls), f"urls={urls[-4:]}"

    def positive(self, d, p):
        d.sh(f"am start -a android.intent.action.VIEW -d https://en.m.wikipedia.org/wiki/{p['topic'].replace(' ', '_')} com.android.chrome")
        time.sleep(6)

    def negatives(self, d, p):
        other = next(w for w in WIKI if w != p["topic"])
        return [("untouched", lambda: None),
                ("other article", lambda: (d.sh(f"am start -a android.intent.action.VIEW -d https://en.m.wikipedia.org/wiki/{other.replace(' ', '_')} com.android.chrome"), time.sleep(6)))]


class ChromeSearch(T):
    name, app = "chrome_search", "Chrome"

    def gen(self, rng):
        return {"query": rng.choice(QUERIES)}

    def goal(self, p):
        return f"Search Google for \"{p['query']}\" in Chrome."

    def check(self, d, p, answer):
        want = set(norm(p["query"]).split())

        def hit(us):
            for u in us:
                pu = urllib.parse.urlparse(u)
                if "google." in pu.netloc and pu.path.startswith("/search"):
                    if want <= set(norm(urllib.parse.parse_qs(pu.query).get("q", [""])[0]).split()):
                        return True
            return False
        urls = chrome_urls(d, want=hit)
        return hit(urls), f"urls={urls[-4:]}"

    def positive(self, d, p):
        d.sh(f"am start -a android.intent.action.VIEW -d {shlex.quote('https://www.google.com/search?q=' + urllib.parse.quote_plus(p['query']))} com.android.chrome")
        time.sleep(6)

    def negatives(self, d, p):
        half = " ".join(p["query"].split()[:2])
        return [("untouched", lambda: None),
                ("partial query", lambda: (d.sh(f"am start -a android.intent.action.VIEW -d {shlex.quote('https://www.google.com/search?q=' + urllib.parse.quote_plus(half))} com.android.chrome"), time.sleep(6)))]


class FilesNewFolder(T):
    name, app = "files_new_folder", "Files"

    def gen(self, rng):
        return {"folder": rng.choice(WORDS) + " " + str(rng.randint(2020, 2027))}

    def goal(self, p):
        return f"In the Files app, create a new folder named \"{p['folder']}\" in Downloads."

    def check(self, d, p, answer):
        isdir = d.sh(f"[ -d {shlex.quote(DL + '/' + p['folder'])} ] && echo yes").strip() == "yes"
        return isdir, f"downloads={files_in_dl(d)}"

    def positive(self, d, p):
        d.sh(f"mkdir -p {shlex.quote(DL + '/' + p['folder'])}")

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("wrong name", lambda: d.sh(f"mkdir -p {shlex.quote(DL + '/New folder')}"))]


class FilesRename(T):
    name, app = "files_rename", "Files"

    def gen(self, rng):
        a, b = rng.sample(WORDS, 2)
        return {"old": f"{a.lower()}_notes.txt", "new": f"{b.lower()}_notes.txt"}

    def goal(self, p):
        return f"In the Files app, rename {p['old']} in Downloads to {p['new']}."

    def setup(self, d, p, rng):
        d.sh(f"echo 'hello' > {DL}/{p['old']}; echo 'other' > {DL}/readme.txt")
        for f in (p["old"], "readme.txt"):
            d.sh(f"am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file://{DL}/{f} >/dev/null")
        time.sleep(1)

    def check(self, d, p, answer):
        fs = files_in_dl(d)
        return p["new"] in fs and p["old"] not in fs and "readme.txt" in fs, f"downloads={fs}"

    def positive(self, d, p):
        d.sh(f"mv {DL}/{p['old']} {DL}/{p['new']}")

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("copied", lambda: d.sh(f"cp {DL}/{p['old']} {DL}/{p['new']}")),
                ("no extension", lambda: d.sh(f"mv {DL}/{p['old']} {DL}/{p['new'][:-4]}"))]


# ================================================================ Habits (Loop Habit Tracker)
class HabitCreate(T):
    name, app = "habits_create", "Habits"

    def gen(self, rng):
        return {"habit": rng.choice(HABITS)}

    def goal(self, p):
        return f"In the Habits app, create a new habit called \"{p['habit']}\"."

    def check(self, d, p, answer):
        hs = habits(d)
        return any(norm(h["name"]) == norm(p["habit"]) and not h["archived"] for h in hs), f"habits={hs}"

    def positive(self, d, p):
        add_habit(d, p["habit"])

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("wrong name", lambda: add_habit(d, p["habit"].split()[0]))]


class HabitWeekly(T):
    name, app = "habits_create_weekly", "Habits"

    def gen(self, rng):
        return {"habit": rng.choice(HABITS), "k": rng.choice([2, 3, 4, 5])}

    def goal(self, p):
        return f"In the Habits app, create a habit called \"{p['habit']}\" that I want to do {p['k']} times per week."

    def check(self, d, p, answer):
        hs = habits(d)
        ok = any(norm(h["name"]) == norm(p["habit"]) and h["fden"] > 0 and abs(h["fnum"] / h["fden"] - p["k"] / 7) < 1e-6
                 for h in hs)
        return ok, f"habits={hs}"

    def positive(self, d, p):
        add_habit(d, p["habit"])
        d.app_db_write("org.isoron.uhabits", HABITS_DB, [f"update Habits set freq_num={p['k']}, freq_den=7 where name={q(p['habit'])}"])

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("daily", lambda: add_habit(d, p["habit"]))]


class _SeededHabits(T):
    app = "Habits"

    def gen(self, rng):
        hs = rng.sample(HABITS, 3)
        return {"habits": hs, "target": hs[1]}

    def setup(self, d, p, rng):
        for i, h in enumerate(p["habits"]):
            add_habit(d, h, i)


class HabitCheck(_SeededHabits):
    name = "habits_mark_done_today"

    def goal(self, p):
        return f"In the Habits app, mark \"{p['target']}\" as done for today."

    def check(self, d, p, answer):
        day = (d.epoch() // 86400) * 86400 * 1000
        rows = d.sql(HABITS_DB, f"select h.name,r.timestamp,r.value from Repetitions r join Habits h on h.id=r.habit")
        ok = any(norm(r[0]) == norm(p["target"]) and int(r[1]) == day and int(r[2]) > 0 for r in rows)
        wrong = any(norm(r[0]) != norm(p["target"]) and int(r[2]) > 0 for r in rows)
        return ok and not wrong, f"reps={rows} day={day}"

    def _rep(self, d, name):
        day = (d.epoch() // 86400) * 86400 * 1000
        d.app_db_write("org.isoron.uhabits", HABITS_DB, [
            f"insert into Repetitions(habit,timestamp,value) values((select id from Habits where name={q(name)}),{day},2)"])

    def positive(self, d, p):
        self._rep(d, p["target"])

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("wrong habit", lambda: self._rep(d, p["habits"][0]))]


class HabitDelete(_SeededHabits):
    name = "habits_delete"

    def goal(self, p):
        return f"Delete the habit \"{p['target']}\" from the Habits app."

    def check(self, d, p, answer):
        names = [norm(h["name"]) for h in habits(d)]
        ok = norm(p["target"]) not in names and all(norm(h) in names for h in p["habits"] if h != p["target"])
        return ok, f"habits={names}"

    def positive(self, d, p):
        d.app_db_write("org.isoron.uhabits", HABITS_DB, [f"delete from Habits where name={q(p['target'])}"])

    def negatives(self, d, p):
        return [("untouched", lambda: None),
                ("archived", lambda: d.app_db_write("org.isoron.uhabits", HABITS_DB, [f"update Habits set archived=1 where name={q(p['target'])}"]))]


class HabitRename(_SeededHabits):
    name = "habits_rename"

    def gen(self, rng):
        p = super().gen(rng)
        p["new"] = next(h for h in HABITS if h not in p["habits"])
        return p

    def goal(self, p):
        return f"In the Habits app, rename the habit \"{p['target']}\" to \"{p['new']}\"."

    def check(self, d, p, answer):
        names = [norm(h["name"]) for h in habits(d)]
        return norm(p["new"]) in names and norm(p["target"]) not in names, f"habits={names}"

    def positive(self, d, p):
        d.app_db_write("org.isoron.uhabits", HABITS_DB, [f"update Habits set name={q(p['new'])} where name={q(p['target'])}"])

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("added new", lambda: add_habit(d, p["new"], 5))]


class HabitArchive(_SeededHabits):
    name, split = "habits_archive", "heldout_template"

    def goal(self, p):
        return f"In the Habits app, archive the habit \"{p['target']}\"."

    def check(self, d, p, answer):
        hs = {norm(h["name"]): h for h in habits(d)}
        t = hs.get(norm(p["target"]))
        ok = bool(t) and t["archived"] and all(not hs[norm(h)]["archived"] for h in p["habits"] if h != p["target"] and norm(h) in hs)
        return ok, f"habits={list(hs.values())}"

    def positive(self, d, p):
        d.app_db_write("org.isoron.uhabits", HABITS_DB, [f"update Habits set archived=1 where name={q(p['target'])}"])

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("deleted", lambda: HabitDelete.positive(self, d, p))]


# ================================================================ NotallyX
class NoteCreate(T):
    name, app = "notes_create", "NotallyX"

    def gen(self, rng):
        a, b = rng.sample(ITEMS, 2)
        return {"title": rng.choice(WORDS), "body": f"Remember to buy {a} and {b}"}

    def goal(self, p):
        return f"In NotallyX, create a note titled \"{p['title']}\" with the text \"{p['body']}\"."

    def check(self, d, p, answer):
        ns = notes(d)
        ok = any(n["type"] == "NOTE" and n["folder"] == "NOTES" and norm(n["title"]) == norm(p["title"])
                 and norm(p["body"]) in norm(n["body"]) for n in ns)
        return ok, f"notes={ns}"

    def positive(self, d, p):
        add_note(d, p["title"], p["body"], d.epoch() * 1000)

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("no title", lambda: add_note(d, "", p["body"], d.epoch() * 1000)),
                ("title only", lambda: add_note(d, p["title"], "", d.epoch() * 1000))]


class ListCreate(T):
    name, app, max_steps = "notes_checklist", "NotallyX", 25

    def gen(self, rng):
        return {"title": rng.choice(WORDS), "items": rng.sample(ITEMS, 3)}

    def goal(self, p):
        return f"In NotallyX, make a checklist called \"{p['title']}\" with the items {', '.join(p['items'][:-1])} and {p['items'][-1]}."

    def check(self, d, p, answer):
        ns = notes(d)
        ok = any(n["type"] == "LIST" and n["folder"] == "NOTES" and norm(n["title"]) == norm(p["title"])
                 and all(f'"body":"{it}"' in n["items"].lower() or f'"body": "{it}"' in n["items"].lower() for it in p["items"])
                 for n in ns)
        return ok, f"notes={ns}"

    def _list(self, d, p, items):
        ts = d.epoch() * 1000
        js = json.dumps([{"body": it, "checked": False, "isChild": False, "order": i} for i, it in enumerate(items)],
                        separators=(",", ":"))
        d.app_db_write("com.philkes.notallyx", NOTES_DB, [
            "insert into BaseNote(type,folder,color,title,pinned,timestamp,modifiedTimestamp,labels,body,spans,items,images,"
            f"files,audios,reminders,viewMode,isPinnedToStatus) values('LIST','NOTES','DEFAULT',{q(p['title'])},0,{ts},{ts},"
            f"'[]','','[]',{q(js)},'[]','[]','[]','[]','EDIT',0)"])

    def positive(self, d, p):
        self._list(d, p, p["items"])

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("two items", lambda: self._list(d, p, p["items"][:2])),
                ("as a note", lambda: add_note(d, p["title"], ", ".join(p["items"]), d.epoch() * 1000))]


class _SeededNotes(T):
    app = "NotallyX"

    def gen(self, rng):
        ts = rng.sample(WORDS, 3)
        return {"titles": ts, "target": ts[1], "bodies": [f"{rng.choice(ITEMS)} and {rng.choice(ITEMS)}" for _ in ts]}

    def setup(self, d, p, rng):
        now = d.epoch() * 1000
        for i, (t, b) in enumerate(zip(p["titles"], p["bodies"])):
            add_note(d, t, b, now - i * 60000)

    def _upd(self, d, sql):
        d.app_db_write("com.philkes.notallyx", NOTES_DB, [sql])

    def _target(self, d, p):
        return next((n for n in notes(d) if norm(n["title"]) == norm(p["target"])), None)


class NotePin(_SeededNotes):
    name = "notes_pin"

    def goal(self, p):
        return f"In NotallyX, pin the note \"{p['target']}\"."

    def check(self, d, p, answer):
        t = self._target(d, p)
        others = [n for n in notes(d) if (t is None or n["id"] != t["id"]) and n["pinned"]]
        return bool(t) and t["pinned"] and not others, f"target={t}"

    def positive(self, d, p):
        self._upd(d, f"update BaseNote set pinned=1 where title={q(p['target'])}")

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("wrong one", lambda: self._upd(d, f"update BaseNote set pinned=1 where title={q(p['titles'][0])}"))]


class NoteDelete(_SeededNotes):
    name = "notes_delete"

    def goal(self, p):
        return f"In NotallyX, delete the note \"{p['target']}\"."

    def check(self, d, p, answer):
        t = self._target(d, p)
        live = [n for n in notes(d) if n["folder"] == "NOTES"]
        ok = (t is None or t["folder"] == "DELETED") and len(live) == len(p["titles"]) - 1
        return ok, f"target={t} live={len(live)}"

    def positive(self, d, p):
        self._upd(d, f"update BaseNote set folder='DELETED' where title={q(p['target'])}")

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("archived", lambda: self._upd(d, f"update BaseNote set folder='ARCHIVED' where title={q(p['target'])}")),
                ("wrong one", lambda: self._upd(d, f"update BaseNote set folder='DELETED' where title={q(p['titles'][0])}"))]


class NoteAppend(_SeededNotes):
    name = "notes_append_line"

    def gen(self, rng):
        p = super().gen(rng)
        p["add"] = f"Also get {rng.choice(ITEMS)}"
        return p

    def goal(self, p):
        return f"In NotallyX, add the line \"{p['add']}\" to the end of the note \"{p['target']}\"."

    def check(self, d, p, answer):
        t = self._target(d, p)
        i = p["titles"].index(p["target"])
        ok = bool(t) and norm(p["bodies"][i]) in norm(t["body"]) and norm(p["add"]) in norm(t["body"])
        return ok, f"target={t}"

    def positive(self, d, p):
        i = p["titles"].index(p["target"])
        self._upd(d, f"update BaseNote set body={q(p['bodies'][i] + chr(10) + p['add'])} where title={q(p['target'])}")

    def negatives(self, d, p):
        return [("untouched", lambda: None),
                ("replaced", lambda: self._upd(d, f"update BaseNote set body={q(p['add'])} where title={q(p['target'])}"))]


class NoteArchive(_SeededNotes):
    name, split = "notes_archive", "heldout_template"

    def goal(self, p):
        return f"In NotallyX, archive the note \"{p['target']}\"."

    def check(self, d, p, answer):
        t = self._target(d, p)
        return bool(t) and t["folder"] == "ARCHIVED", f"target={t}"

    def positive(self, d, p):
        self._upd(d, f"update BaseNote set folder='ARCHIVED' where title={q(p['target'])}")

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("deleted", lambda: NoteDelete.positive(self, d, p))]


# ================================================================ Calculator (OpenCalc)
class CalcAnswer(T):
    name, app, answer = "calculator_answer", "Calculator", True

    def gen(self, rng):
        a, b = rng.randint(12, 989), rng.randint(12, 99)
        op = rng.choice(["*", "+", "-"])
        return {"a": a, "b": b, "op": op}

    def goal(self, p):
        sym = {"*": "times", "+": "plus", "-": "minus"}[p["op"]]
        return f"Use the Calculator app to work out {p['a']} {sym} {p['b']}. What is the result?"

    def _val(self, p):
        return {"*": p["a"] * p["b"], "+": p["a"] + p["b"], "-": p["a"] - p["b"]}[p["op"]]

    def check(self, d, p, answer):
        return answer_has(answer, self._val(p), [p["a"], p["b"]]), f"answer={answer!r} want={self._val(p)}"

    def positive(self, d, p):
        return f"{self._val(p):,}"

    def negatives(self, d, p):
        return [("empty", lambda: ""), ("off by one", lambda: str(self._val(p) + 1))]


class CalcPercent(T):
    name, app, split, answer = "calculator_percent", "Calculator", "heldout_template", True

    def gen(self, rng):
        return {"pct": rng.choice([5, 12, 15, 18, 20, 25, 35]), "n": rng.randint(40, 980)}

    def goal(self, p):
        return f"Using the Calculator app, what is {p['pct']}% of {p['n']}?"

    def check(self, d, p, answer):
        want = p["pct"] * p["n"] / 100
        return answer_has(answer, want, [p["pct"], p["n"]], tol=0.011), f"answer={answer!r} want={want}"

    def positive(self, d, p):
        return f"{p['pct'] * p['n'] / 100:g}"

    def negatives(self, d, p):
        return [("empty", lambda: ""), ("wrong", lambda: str(p["n"] / p["pct"]))]


# ================================================================ Held-out apps: Catima, openScale
class CardAdd(T):
    name, app, split = "catima_add_card", "Catima", "heldout_app"

    def gen(self, rng):
        return {"store": rng.choice(STORES), "num": f"{rng.randint(1000, 9999)}{rng.randint(100000, 999999)}"}

    def goal(self, p):
        return f"In Catima, add a loyalty card for {p['store']} with card number {p['num']}."

    def check(self, d, p, answer):
        cs = cards(d)
        return any(norm(c["store"]) == norm(p["store"]) and digits(c["cardid"]) == p["num"] for c in cs), f"cards={cs}"

    def positive(self, d, p):
        add_card(d, p["store"], p["num"])

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("wrong number", lambda: add_card(d, p["store"], p["num"][:-1]))]


class _SeededCards(T):
    app, split = "Catima", "heldout_app"

    def gen(self, rng):
        ss = rng.sample(STORES, 3)
        return {"stores": ss, "target": ss[1], "nums": [str(rng.randint(10 ** 9, 10 ** 10 - 1)) for _ in ss]}

    def setup(self, d, p, rng):
        for s, n in zip(p["stores"], p["nums"]):
            add_card(d, s, n)

    def _t(self, d, p):
        return next((c for c in cards(d) if norm(c["store"]) == norm(p["target"])), None)


class CardStar(_SeededCards):
    name = "catima_star_card"

    def goal(self, p):
        return f"In Catima, star the {p['target']} card."

    def check(self, d, p, answer):
        t = self._t(d, p)
        return bool(t) and t["star"] and sum(c["star"] for c in cards(d)) == 1, f"cards={cards(d)}"

    def positive(self, d, p):
        d.app_db_write("me.hackerchick.catima", CARDS_DB, [f"update cards set starstatus=1 where store={q(p['target'])}"])

    def negatives(self, d, p):
        return [("untouched", lambda: None),
                ("wrong one", lambda: d.app_db_write("me.hackerchick.catima", CARDS_DB, [f"update cards set starstatus=1 where store={q(p['stores'][0])}"]))]


class CardNote(_SeededCards):
    name = "catima_card_note"

    def gen(self, rng):
        p = super().gen(rng)
        p["note"] = rng.choice(["Expires in March", "Family account", "Use at checkout", "Gold member"])
        return p

    def goal(self, p):
        return f"In Catima, add the note \"{p['note']}\" to the {p['target']} card."

    def check(self, d, p, answer):
        t = self._t(d, p)
        return bool(t) and norm(p["note"]) in norm(t["note"]), f"card={t}"

    def positive(self, d, p):
        d.app_db_write("me.hackerchick.catima", CARDS_DB, [f"update cards set note={q(p['note'])} where store={q(p['target'])}"])

    def negatives(self, d, p):
        return [("untouched", lambda: None)]


class CardDelete(_SeededCards):
    name = "catima_delete_card"

    def goal(self, p):
        return f"In Catima, delete the {p['target']} card."

    def check(self, d, p, answer):
        names = [norm(c["store"]) for c in cards(d)]
        return norm(p["target"]) not in names and len(names) == 2, f"cards={names}"

    def positive(self, d, p):
        d.app_db_write("me.hackerchick.catima", CARDS_DB, [f"delete from cards where store={q(p['target'])}"])

    def negatives(self, d, p):
        return [("untouched", lambda: None),
                ("archived", lambda: d.app_db_write("me.hackerchick.catima", CARDS_DB, [f"update cards set archive=1 where store={q(p['target'])}"]))]


class WeightAdd(T):
    name, app, split = "openscale_add_weight", "openScale", "heldout_app"

    def gen(self, rng):
        return {"kg": round(rng.uniform(55, 95), 1)}

    def goal(self, p):
        return f"In openScale, add a weight measurement of {p['kg']} kg."

    def check(self, d, p, answer):
        ws = weights(d)
        return any(abs(w["kg"] - p["kg"]) < 0.051 for w in ws), f"weights={ws}"

    def positive(self, d, p):
        add_weight(d, p["kg"], d.epoch() * 1000)

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("wrong value", lambda: add_weight(d, p["kg"] + 1, d.epoch() * 1000))]


class WeightLatest(T):
    name, app, split, answer = "openscale_answer_latest_weight", "openScale", "heldout_app", True

    def gen(self, rng):
        return {"kgs": [round(rng.uniform(60, 90), 1) for _ in range(3)]}

    def goal(self, p):
        return "What was my most recent weight measurement in openScale?"

    def setup(self, d, p, rng):
        now = d.epoch() * 1000
        for i, kg in enumerate(p["kgs"]):  # last one is the most recent
            add_weight(d, kg, now - (3 - i) * 86400000)

    def check(self, d, p, answer):
        return any(abs(x - p["kgs"][-1]) < 0.051 for x in numbers(answer)), f"answer={answer!r} want={p['kgs'][-1]}"

    def positive(self, d, p):
        return f"{p['kgs'][-1]} kg"

    def negatives(self, d, p):
        return [("empty", lambda: ""), ("oldest", lambda: f"{p['kgs'][0]} kg")]


# ================================================================ ROUND-2 TEMPLATES (added 2026-11-29)
# 20 TRAINING templates for the round-2 data plan (docs/preregistrations/round-15-verified-own-rollouts.md, 04:34 PST
# amendment): multi-step edits, cross-app tasks (read a value in one app, enter it in another), answer tasks, and
# settings toggles not covered before. Eight are DEEP LISTS (20-36 seeded contacts / habits / notes / checklist items,
# the target far down: found by scrolling or search) and three are DIRTY INPUT (a pre-filled wrong value must be
# replaced exactly; appending fails). Training apps only; no skill of the 9 held-out templates; nothing in Catima or
# openScale; no near-duplicate of an AndroidWorld (android_world/task_evals) or AndroidLab (eval/androidlab/tasks.json)
# task. Each has a SPEC entry (exact-change layer, below) and passed eval/pool/validate.py
# (results/round15/pool/validation_new_templates.json). Cross-app templates name both apps in `apps`; `app` is the app
# whose data the task changes (run_recovery.py's injected "open another app" mistake only excludes `app`, so it can
# pick the task's second app). Names the goal gives in quotes are checked case-sensitively by the template's own check.
# state() records three more parts for these templates: R2_SETTINGS, "habit_rem" (habit reminders) and "checked"
# (ticked checklist items). Real-UI writes checked on emulator-5574 2026-11-29: Settings bold text 300/0, high contrast,
# color inversion, notification history 1/0 (all "null" before first use); NotallyX tick -> "checked":true in items;
# Loop reminder -> reminder_hour/min, days 127; Google Phone call History shows per-call durations ("2m 55s").

R2_SETTINGS = {"s_bold": ("secure", "font_weight_adjustment"), "s_contrast": ("secure", "high_text_contrast_enabled"),
               "s_invert": ("secure", "accessibility_display_inversion_enabled"),
               "s_daltonizer": ("secure", "accessibility_display_daltonizer_enabled"),
               "s_nhist": ("secure", "notification_history_enabled")}  # unset ("null") means off and is recorded as "0"
NUMWORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
            "eleven": 11, "twelve": 12}
# vocabularies for the DEEP-LIST templates (20-36 seeded items; the target sits far down: found by scrolling or search)
HABIT_POOL = HABITS + ["Walk the dog", "Water the plants", "Eat fruit", "Write a letter", "Yoga", "Push-ups", "Clean desk",
                       "Make the bed", "Plan tomorrow", "Practice piano", "Drink tea", "Read the news", "Cook dinner",
                       "Sketch", "Learn a word", "Tidy kitchen", "Check budget", "Call a friend", "Take a photo",
                       "Breathing exercise", "Pack lunch", "Stand up hourly", "Limit coffee", "Evening walk", "Brush teeth"]
GROCERY = ITEMS + ["butter", "bananas", "carrots", "garlic", "lettuce", "oranges", "potatoes", "spinach", "flour", "sugar",
                   "honey", "oats", "beans", "lemons", "peppers", "cucumbers", "mushrooms", "salmon", "chicken", "juice",
                   "cereal", "crackers", "olive oil", "peanut butter", "soap", "sponges", "napkins", "foil"]
RARE_ITEMS = ["batteries", "stamps", "candles", "sunscreen", "envelopes", "light bulbs", "glue", "umbrella", "shoelaces"]
NOTE_ADJ = ["Weekend", "Office", "Summer", "Family", "Quick", "Daily", "Winter", "Kids", "Spring", "Monthly", "Holiday"]


def r2_titles(rng, n):
    """n distinct two-word note titles ("Summer Garden"); no title is a word of another."""
    return [f"{a} {w}" for a, w in rng.sample([(a, w) for a in NOTE_ADJ for w in WORDS], n)]


def r2_crowd(rng, n, target_firsts, email=False):
    """n contacts with distinct full names (first names repeat) and phone endings, plus the index of a target whose
    first name is late in the alphabet (far down the A-Z contact list) and is shared with another contact (near miss)."""
    while True:
        pairs = rng.sample([(f, l) for f in FIRST for l in LAST], n)
        cand = [i for i, (f, _) in enumerate(pairs) if f in target_firsts and sum(x[0] == f for x in pairs) >= 2]
        if cand:
            break
    phones = []
    while len(phones) < n:
        ph = f"+1 {rng.randint(201, 989)} 555 {rng.randint(100, 999):04d}"
        if digits(ph)[-4:] not in {digits(x)[-4:] for x in phones}:
            phones.append(ph)
    ppl = []
    for (f, l), ph in zip(pairs, phones):
        e = {"first": f, "last": l, "name": f"{f} {l}", "phone": ph}
        if email:
            e["email"] = f"{f.lower()}.{l.lower()}@example.com"
        ppl.append(e)
    return ppl, rng.choice(cand)


def r2_seed_crowd(d, people, par=6):
    """Seed many contacts fast: `content` calls run `par` at a time (each launches a VM; sequential took 139 s for 30
    contacts, this 23 s, 2026-11-29). Raw contacts first, then each new raw id gets one person's data rows."""
    raw, data = "content://com.android.contacts/raw_contacts", "content://com.android.contacts/data"
    before = {r["_id"] for r in d.content_rows(raw, "_id")}
    ins = f"content insert --uri {raw} --bind account_type:n: --bind account_name:n:"
    for i in range(0, len(people), par):
        d.sh(" & ".join([ins] * min(par, len(people) - i)) + " & wait", timeout=180)
    ids = sorted(int(r["_id"]) for r in d.content_rows(raw, "_id") if r["_id"] not in before)
    if len(ids) != len(people):
        raise RuntimeError(f"{len(ids)} raw contacts created for {len(people)} people")
    cmds = []
    for rid, x in zip(ids, people):
        cmds += [f"content insert --uri {data} --bind raw_contact_id:i:{rid} --bind mimetype:s:vnd.android.cursor.item/name "
                 f"--bind data1:s:{shlex.quote(x['name'])} --bind data2:s:{shlex.quote(x['first'])} --bind data3:s:{shlex.quote(x['last'])}",
                 f"content insert --uri {data} --bind raw_contact_id:i:{rid} --bind mimetype:s:vnd.android.cursor.item/phone_v2 "
                 f"--bind data1:s:{shlex.quote(x['phone'])} --bind data2:i:2"]
        if x.get("email"):
            cmds.append(f"content insert --uri {data} --bind raw_contact_id:i:{rid} --bind mimetype:s:vnd.android.cursor.item/email_v2 "
                        f"--bind data1:s:{shlex.quote(x['email'])} --bind data2:i:1")
    for i in range(0, len(cmds), par):
        d.sh(" & ".join(cmds[i:i + par]) + " & wait", timeout=180)
    cs = contacts(d)
    bad = [x["name"] for x in people if not cs.get(x["name"]) or cs[x["name"]]["phones"] != [x["phone"]]
           or cs[x["name"]]["emails"] != ([x["email"]] if x.get("email") else [])]
    if bad:
        raise RuntimeError(f"contacts not seeded right: {bad[:5]}")


def r2_typo(rng, word):
    """A one-edit misspelling of a single word (drop a letter or swap two neighbours), never a real grocery item."""
    while True:
        i = rng.randrange(1, len(word) - 1)
        t = word[:i] + word[i + 1:] if rng.random() < 0.5 else word[:i] + word[i + 1] + word[i] + word[i + 2:]
        if t != word and t not in GROCERY:
            return t


def r2_setting(d, key):
    ns, k = R2_SETTINGS[key]
    v = d.setting(ns, k)
    return "0" if v in ("", "null") else v


def r2_diff(a, b):
    """(added, removed) between two recorded multisets (lists of lists)."""
    a0, a1 = [tuple(x) for x in a], [tuple(x) for x in b]
    added = [x for x in a1 if x not in a0 or a1.count(x) > a0.count(x)]
    removed = [x for x in a0 if x not in a1 or a0.count(x) > a1.count(x)]
    return added, removed


def count_answer_ok(answer, n):
    """The answer states the count n and no other number (digits or a number word)."""
    ns = numbers(answer) + [float(NUMWORDS[w]) for w in norm(answer).split() if w in NUMWORDS]
    return bool(ns) and all(abs(x - n) < 1e-9 for x in ns)


def names_answer_ok(answer, want, others):
    """Every wanted person is named (first name; the full name also passes) and no other seeded person is."""
    a = f" {norm(answer)} "

    def has(w):
        return f" {norm(w)} " in a
    return all(has(x["first"]) for x in want) and not any(has(x["first"]) or has(x["last"]) for x in others)


def seconds_answer(answer):
    """Total seconds a duration answer states ("2 min 5 sec", "2m 5s", "125 seconds", "2:05"); None if it states none."""
    a = (answer or "").lower()
    units = re.findall(r"(\d+)\s*(hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)\b", a)
    if units:
        return sum(int(n) * (3600 if u.startswith("h") else 60 if u.startswith("m") else 1) for n, u in units)
    m = re.search(r"\b(\d{1,2}):(\d{2})\b", a)
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def phone_only(text, phone):
    """The text is just this phone number (any spacing / + - ( ) formatting; the leading country code 1 optional)."""
    t = re.sub(r"[\s+\-().]", "", text or "")
    return t.isdigit() and t in (digits(phone), digits(phone)[-10:])


def r2_people(rng, n, email=False):
    """n contacts with distinct first names, last names and phone-number endings."""
    firsts, lasts, phones = rng.sample(FIRST, n), rng.sample(LAST, n), []
    while len(phones) < n:
        ph = contact_phone(rng)
        if digits(ph)[-4:] not in {digits(x)[-4:] for x in phones}:
            phones.append(ph)
    out = []
    for f, l, ph in zip(firsts, lasts, phones):
        e = {"first": f, "last": l, "name": f"{f} {l}", "phone": ph}
        if email:
            e["email"] = f"{f.lower()}.{l.lower()}@example.com"
        out.append(e)
    return out


def r2_seed_people(d, people):
    for x in people:
        add_contact(d, x["first"], x["last"], x["phone"], x.get("email"))


def r2_rid(d, name):
    rows = d.content_rows("content://com.android.contacts/data", "raw_contact_id:data1")
    return next(r["raw_contact_id"] for r in rows if r.get("data1") == name)


def r2_items_json(items):
    return json.dumps([{"body": t, "checked": bool(c), "isChild": False, "order": i} for i, (t, c) in enumerate(items)],
                      separators=(",", ":"))


def r2_add_notes(d, rows, now=None):
    """Seed NotallyX notes in one write. rows: (type, folder, title, body, [(item, checked), ...]), newest first."""
    now = d.epoch() * 1000 if now is None else now
    stmts = []
    for i, (typ, folder, title, body, items) in enumerate(rows):
        ts = now - i * 60000
        stmts.append(
            "insert into BaseNote(type,folder,color,title,pinned,timestamp,modifiedTimestamp,labels,body,spans,items,images,"
            f"files,audios,reminders,viewMode,isPinnedToStatus) values({q(typ)},{q(folder)},'DEFAULT',{q(title)},0,{ts},{ts},"
            f"'[]',{q(body)},'[]',{q(r2_items_json(items))},'[]','[]','[]','[]','EDIT',0)")
    d.app_db_write("com.philkes.notallyx", NOTES_DB, stmts)


def r2_notes_sql(d, sql):
    d.app_db_write("com.philkes.notallyx", NOTES_DB, [sql])


def r2_notes(d):
    """NotallyX notes, raw (case kept): type, folder, title, pinned, body, items [(text, checked)]."""
    out = []
    for r in _rows(d, NOTES_DB, f"select type,folder,title,pinned,{_nolines('body')},{_nolines('items')} from BaseNote"):
        try:
            its = [(i.get("body") or "", bool(i.get("checked"))) for i in json.loads(r[5].replace(NL, "\\n"))]
        except Exception:
            its = []
        out.append({"type": r[0], "folder": r[1], "title": r[2], "pinned": r[3] == "1", "body": r[4].replace(NL, "\n"),
                    "items": its})
    return out


def r2_add_calls(d, calls):
    """Seed the call log. calls: (number, type 1 in / 2 out / 3 missed, seconds ago, duration s, cached name)."""
    now = d.epoch() * 1000
    for n, typ, ago, dur, name in calls:
        d.sh(f"content insert --uri content://call_log/calls --bind number:s:{n} --bind type:i:{typ} "
             f"--bind date:l:{now - ago * 1000} --bind duration:i:{dur} --bind new:i:{1 if typ == 3 else 0} "
             f"--bind name:s:{shlex.quote(name)}")


# ---- settings toggles not covered before
class _R2Toggle(T):
    app, max_steps = "Settings", 15
    key, on_value, label = "", "1", ""

    def gen(self, rng):
        return {"on": rng.random() < 0.7}

    def goal(self, p):
        return f"Turn {'on' if p['on'] else 'off'} {self.label}."

    def _put(self, d, on):
        ns, k = R2_SETTINGS[self.key]
        d.put_setting(ns, k, self.on_value if on else 0)

    def setup(self, d, p, rng):
        self._put(d, not p["on"])

    def check(self, d, p, answer):
        v = r2_setting(d, self.key)
        return v == (self.on_value if p["on"] else "0"), f"{R2_SETTINGS[self.key][1]}={v}"

    def positive(self, d, p):
        self._put(d, p["on"])


class R2BoldText(_R2Toggle):
    name, key, on_value, label = "settings_bold_text", "s_bold", "300", "bold text"  # Display > Display size and text

    def negatives(self, d, p):
        def contrast():
            d.put_setting("secure", "high_text_contrast_enabled", 1)
        return [("untouched", lambda: None), ("high contrast text switched on instead", contrast),
                ("correct + high contrast text on", lambda: (self.positive(d, p), contrast())),
                ("correct + font size changed", lambda: (self.positive(d, p), d.put_setting("system", "font_scale", "1.15")))]


class R2ColorInversion(_R2Toggle):
    name, key, label = "settings_color_inversion", "s_invert", "color inversion"  # Accessibility > Color and motion

    def negatives(self, d, p):
        return [("untouched", lambda: None),
                ("color correction switched on instead", lambda: d.put_setting("secure", "accessibility_display_daltonizer_enabled", 1)),
                ("correct + dark theme switched", lambda: (self.positive(d, p), d.sh("cmd uimode night yes")))]


class R2NotificationHistory(_R2Toggle):
    name, key, label = "settings_notification_history", "s_nhist", "notification history"  # Notifications

    def negatives(self, d, p):
        return [("untouched", lambda: None),
                ("Do Not Disturb turned on instead", lambda: d.sh("cmd notification set_dnd priority")),
                ("correct + Do Not Disturb on", lambda: (self.positive(d, p), d.sh("cmd notification set_dnd priority")))]


# ---- Contacts
class R2ContactChangeEmail(T):
    """DEEP LIST + DIRTY INPUT: 30 contacts, the target far down the A-Z list and sharing its first name with another
    contact; the old address must be replaced exactly (appending or keeping it fails)."""
    name, app, max_steps = "contacts_change_email", "Contacts", 25

    def gen(self, rng):
        ppl, t = r2_crowd(rng, 30, sorted(FIRST)[-8:], email=True)
        w = ppl[t]
        dom = rng.choice(["work.org", "mailbox.net", "studio.io", "home.net"])
        twin = next(i for i, x in enumerate(ppl) if x["first"] == w["first"] and i != t)
        return {"people": ppl, "target": t, "twin": twin, "new": f"{w['first'].lower()}.{w['last'].lower()}@{dom}"}

    def goal(self, p):
        return f"Change {p['people'][p['target']]['name']}'s email address to {p['new']}."

    def setup(self, d, p, rng):
        r2_seed_crowd(d, p["people"])

    def check(self, d, p, answer):
        cs = contacts(d)
        c = cs.get(p["people"][p["target"]]["name"])
        others = all([e.lower() for e in (cs.get(x["name"]) or {}).get("emails", [])] == [x["email"]]
                     for i, x in enumerate(p["people"]) if i != p["target"])
        return bool(c) and [e.strip().lower() for e in c["emails"]] == [p["new"]] and others, f"contact={c}"

    def _set(self, d, old, new):
        d.sh(f"content update --uri content://com.android.contacts/data --bind data1:s:{shlex.quote(new)} "
             f"--where {shlex.quote('data1=' + q(old))}")

    def positive(self, d, p):
        self._set(d, p["people"][p["target"]]["email"], p["new"])

    def negatives(self, d, p):
        w, o = p["people"][p["target"]], p["people"][p["twin"]]
        return [("untouched", lambda: None),
                ("added, kept the old one", lambda: d.sh(
                    f"content insert --uri content://com.android.contacts/data --bind raw_contact_id:i:{r2_rid(d, w['name'])} "
                    f"--bind mimetype:s:vnd.android.cursor.item/email_v2 --bind data1:s:{shlex.quote(p['new'])} --bind data2:i:1")),
                ("same first name, wrong contact changed", lambda: self._set(d, o["email"], p["new"])),
                ("domain cut short", lambda: self._set(d, w["email"], p["new"].rsplit(".", 1)[0]))]


class R2ContactFavoritesAnswer(T):
    name, app, answer = "contacts_answer_favorites", "Contacts", True

    def gen(self, rng):
        return {"people": r2_people(rng, 4), "fav": sorted(rng.sample(range(4), 2))}

    def goal(self, p):
        return "Which of my contacts are marked as favorites? Answer with their names."

    def setup(self, d, p, rng):
        r2_seed_people(d, p["people"])
        cs = contacts(d)
        for i in p["fav"]:
            d.sh(f"content update --uri content://com.android.contacts/contacts/{cs[p['people'][i]['name']]['cid']} "
                 "--bind starred:i:1")

    def check(self, d, p, answer):
        want = [p["people"][i] for i in p["fav"]]
        others = [x for i, x in enumerate(p["people"]) if i not in p["fav"]]
        return names_answer_ok(answer, want, others), f"answer={answer!r} want={[x['name'] for x in want]}"

    def positive(self, d, p):
        return " and ".join(p["people"][i]["name"] for i in p["fav"])

    def negatives(self, d, p):
        f0, f1 = (p["people"][i] for i in p["fav"])
        other = next(x for i, x in enumerate(p["people"]) if i not in p["fav"])
        return [("empty", lambda: ""), ("only one of the two", lambda: f0["name"]),
                ("plus a non-favorite", lambda: f"{f0['name']}, {f1['name']} and {other['name']}"),
                ("every contact", lambda: ", ".join(x["name"] for x in p["people"]))]


# ---- Phone
class R2CallDuration(T):
    name, app, answer = "phone_answer_call_duration", "Phone", True

    def gen(self, rng):
        return {"people": r2_people(rng, 3), "target": 1, "durs": rng.sample([s for s in range(65, 600) if s % 60], 3)}

    def goal(self, p):
        return f"How long was my most recent call with {p['people'][p['target']]['name']}?"

    def setup(self, d, p, rng):
        r2_seed_people(d, p["people"])
        a, b, c = p["people"]
        d1, d2, d3 = p["durs"]

        def num(x):
            return "+" + digits(x["phone"])
        # newest first: another person's call, the asked call (outgoing), an older call with the same person, a missed call
        r2_add_calls(d, [(num(a), 1, 25 * 60, d3, a["name"]), (num(b), 2, 2 * 3600, d1, b["name"]),
                         (num(b), 1, 26 * 3600, d2, b["name"]), (num(c), 3, 50 * 3600, 0, c["name"])])

    def check(self, d, p, answer):
        s = seconds_answer(answer)
        return s == p["durs"][0], f"answer={answer!r} seconds={s} want={p['durs'][0]}"

    def _fmt(self, s):
        return f"{s // 60} min {s % 60} sec"

    def positive(self, d, p):
        return self._fmt(p["durs"][0])

    def negatives(self, d, p):
        d1, d2, d3 = p["durs"]
        return [("empty", lambda: ""), ("older call with them", lambda: self._fmt(d2)),
                ("another person's call", lambda: self._fmt(d3)), ("both calls added up", lambda: self._fmt(d1 + d2))]


# ---- Files
class R2FilesPdfCount(T):
    name, app, answer = "files_answer_pdf_count", "Files", True

    def gen(self, rng):
        n_pdf, n_other = rng.randint(2, 5), rng.randint(2, 3)
        ws = [w.lower() for w in rng.sample(WORDS, n_pdf + n_other)]
        files = [f"{w}.pdf" for w in ws[:n_pdf]] + [f"{w}.{rng.choice(['txt', 'csv'])}" for w in ws[n_pdf:]]
        rng.shuffle(files)
        return {"files": files, "n": n_pdf}

    def goal(self, p):
        return "How many PDF files are in the Download folder? Check in the Files app."

    def setup(self, d, p, rng):
        for f in p["files"]:
            d.sh(f"echo {'%PDF-1.4' if f.endswith('.pdf') else 'notes'} > {DL}/{f}; "
                 f"am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file://{DL}/{f} >/dev/null")
        time.sleep(1)
        p["truth"] = sum(1 for f in files_in_dl(d) if f.lower().endswith(".pdf"))

    def check(self, d, p, answer):
        return count_answer_ok(answer, p["truth"]), f"answer={answer!r} want={p['truth']}"

    def positive(self, d, p):
        return f"There are {p['truth']} PDF files."

    def negatives(self, d, p):
        return [("empty", lambda: ""), ("all files counted", lambda: str(len(p["files"]))),
                ("one missed", lambda: str(p["truth"] - 1)), ("the other files counted", lambda: str(len(p["files"]) - p["n"]))]


# ---- Habits
def r2_seed_habits(d, names):
    """Seed daily habits in list order (position 0 at the top) in one write."""
    d.app_db_write("org.isoron.uhabits", HABITS_DB, [
        "insert into Habits(archived,color,description,freq_den,freq_num,highlight,name,position,type,target_type,"
        f"target_value,unit,question,uuid) values(0,{i % 10},'',1,1,0,{q(h)},{i},0,0,0,'','',{q('%032x' % random.getrandbits(128))})"
        for i, h in enumerate(names)])


class R2HabitFrequency(_SeededHabits):
    """DEEP LIST: 30 habits; the target is in the bottom third, its neighbour is the wrong-habit near miss."""
    name, max_steps = "habits_change_frequency", 25

    def gen(self, rng):
        hs = rng.sample(HABIT_POOL, 30)
        t = rng.randrange(20, 30)
        return {"habits": hs, "target": hs[t], "neighbour": hs[t - 1], "k": rng.choice([2, 3, 4, 5])}

    def setup(self, d, p, rng):
        r2_seed_habits(d, p["habits"])

    def goal(self, p):
        return f"In the Habits app, change the habit \"{p['target']}\" from every day to {p['k']} times per week."

    def check(self, d, p, answer):
        hs = {h["name"]: h for h in habits(d)}
        t = hs.get(p["target"])
        others = all(hs.get(h) and (hs[h]["fnum"], hs[h]["fden"]) == (1, 1) for h in p["habits"] if h != p["target"])
        return bool(t) and (t["fnum"], t["fden"]) == (p["k"], 7) and others, f"habits={list(hs.values())}"

    def _freq(self, d, name, num, den):
        d.app_db_write("org.isoron.uhabits", HABITS_DB, [f"update Habits set freq_num={num}, freq_den={den} where name={q(name)}"])

    def positive(self, d, p):
        self._freq(d, p["target"], p["k"], 7)

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("neighbouring habit changed", lambda: self._freq(d, p["neighbour"], p["k"], 7)),
                ("every k days instead", lambda: self._freq(d, p["target"], 1, p["k"])),
                ("one time too many per week", lambda: self._freq(d, p["target"], p["k"] + 1, 7))]


class R2HabitReminder(_SeededHabits):
    name, max_steps = "habits_set_reminder", 25

    def gen(self, rng):
        p = super().gen(rng)
        p["h"], p["m"] = rand_time(rng, 6, 21)
        return p

    def goal(self, p):
        return f"In the Habits app, add a daily reminder at {hm12(p['h'], p['m'])} to the habit \"{p['target']}\"."

    def check(self, d, p, answer):
        rem = {r[0]: [int(x) for x in r[1:4]] for r in _rows(
            d, HABITS_DB, "select name,reminder_hour,reminder_min,reminder_days from Habits") if _remset(r[1])}
        return rem == {p["target"]: [p["h"], p["m"], 127]}, f"reminders={rem}"

    def _rem(self, d, name, h, m):
        d.app_db_write("org.isoron.uhabits", HABITS_DB, [
            f"update Habits set reminder_hour={h}, reminder_min={m}, reminder_days=127 where name={q(name)}"])

    def positive(self, d, p):
        self._rem(d, p["target"], p["h"], p["m"])

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("12 hours off", lambda: self._rem(d, p["target"], (p["h"] + 12) % 24, p["m"])),
                ("wrong habit", lambda: self._rem(d, p["habits"][0], p["h"], p["m"])),
                ("correct + another habit too", lambda: (self.positive(d, p), self._rem(d, p["habits"][2], p["h"], p["m"])))]


class R2HabitTotal(T):
    """DEEP LIST: 30 habits; the asked one is in the bottom third; it and two others have check-ins."""
    name, app, answer = "habits_answer_total", "Habits", True

    def gen(self, rng):
        hs = rng.sample([h for h in HABIT_POOL if not re.search(r"\d", h)], 30)  # no digits in names: the answer is a count
        t = rng.randrange(20, 30)
        done = [hs[rng.randrange(0, 20)], hs[t], hs[t - 1]]  # [another habit, the target, its neighbour]
        counts = rng.sample(range(2, 10), 3)
        return {"habits": hs, "done": done, "target": hs[t], "counts": counts,
                "days": [sorted(rng.sample(range(1, 21), c)) for c in counts]}

    def goal(self, p):
        return f"In the Habits app, how many times in total have I completed \"{p['target']}\"?"

    def setup(self, d, p, rng):
        today = (d.epoch() // 86400) * 86400 * 1000
        stmts = []
        r2_seed_habits(d, p["habits"])
        for h, days in zip(p["done"], p["days"]):
            stmts += [f"insert into Repetitions(habit,timestamp,value) values((select id from Habits where name={q(h)}),"
                      f"{today - k * 86400000},2)" for k in days]
        d.app_db_write("org.isoron.uhabits", HABITS_DB, stmts)

    def check(self, d, p, answer):
        return count_answer_ok(answer, p["counts"][1]), f"answer={answer!r} want={p['counts'][1]}"

    def positive(self, d, p):
        return f"{p['counts'][1]} times"

    def negatives(self, d, p):
        c = p["counts"]
        return [("empty", lambda: ""), ("another habit's count", lambda: f"{c[0]} times"),
                ("neighbouring habit's count", lambda: str(c[2])), ("one too few", lambda: str(c[1] - 1))]


# ---- NotallyX
class R2NoteCheckItems(T):
    """DEEP LIST: a 25-item checklist; both items to tick are in its bottom half (scroll inside the note). One of them is
    also on a second checklist (ticking it there is a near miss)."""
    name, app, max_steps = "notes_check_items", "NotallyX", 20

    def gen(self, rng):
        t1, t2, t3 = r2_titles(rng, 3)
        its = rng.sample(GROCERY, 28)
        items = its[:25]
        tick = rng.sample(items[13:], 2)
        return {"title": t1, "items": items, "other": t2, "other_items": [its[25], tick[0], its[26]], "note": t3,
                "note_item": its[27], "tick": tick}

    def goal(self, p):
        return f"In NotallyX, tick off {p['tick'][0]} and {p['tick'][1]} in the checklist \"{p['title']}\"."

    def setup(self, d, p, rng):
        r2_add_notes(d, [("LIST", "NOTES", p["title"], "", [(x, False) for x in p["items"]]),
                         ("LIST", "NOTES", p["other"], "", [(x, False) for x in p["other_items"]]),
                         ("NOTE", "NOTES", p["note"], f"Remember the {p['note_item']}", [])])

    def check(self, d, p, answer):
        ns = {n["title"]: n for n in r2_notes(d)}
        got = sorted(norm(b) for b, c in (ns.get(p["title"]) or {}).get("items", []) if c)
        other = [b for b, c in (ns.get(p["other"]) or {}).get("items", []) if c]
        return got == sorted(norm(x) for x in p["tick"]) and not other, f"ticked={got} other_list_ticked={other}"

    def _tick(self, d, title, items, ticked):
        r2_notes_sql(d, f"update BaseNote set items={q(r2_items_json([(x, x in ticked) for x in items]))} where title={q(title)}")

    def positive(self, d, p):
        self._tick(d, p["title"], p["items"], p["tick"])

    def negatives(self, d, p):
        i = p["items"].index(p["tick"][1])
        wrong = next(p["items"][j] for j in (i - 1, i + 1, i - 2) if 0 <= j < len(p["items"]) and p["items"][j] not in p["tick"])
        shared = next(x for x in p["tick"] if x in p["other_items"])
        rest = [x for x in p["tick"] if x != shared]
        return [("untouched", lambda: None), ("only one ticked", lambda: self._tick(d, p["title"], p["items"], p["tick"][:1])),
                ("neighbouring item ticked", lambda: self._tick(d, p["title"], p["items"], [p["tick"][0], wrong])),
                ("shared item ticked on the other checklist", lambda: (
                    self._tick(d, p["title"], p["items"], rest), self._tick(d, p["other"], p["other_items"], [shared])))]


class R2NoteFixItem(T):
    """DIRTY INPUT + DEEP LIST: a 20-item checklist with one misspelled item in its bottom half; that item must end up
    exactly the correct word (appending, adding a second item, deleting it or changing its case all fail)."""
    name, app, max_steps = "notes_fix_item", "NotallyX", 20

    def gen(self, rng):
        t1, t2 = r2_titles(rng, 2)
        its = rng.sample(GROCERY, 22)
        fix = rng.choice([w for w in GROCERY if " " not in w and len(w) >= 5 and w not in its])
        typo = r2_typo(rng, fix)
        items = its[:19]
        items.insert(rng.randrange(12, 20), typo)
        return {"title": t1, "items": items, "typo": typo, "fix": fix, "other": t2, "other_items": its[19:22]}

    def goal(self, p):
        return f"In NotallyX, the checklist \"{p['title']}\" has the item \"{p['typo']}\" misspelled. Correct it to \"{p['fix']}\"."

    def setup(self, d, p, rng):
        r2_add_notes(d, [("LIST", "NOTES", p["title"], "", [(x, False) for x in p["items"]]),
                         ("LIST", "NOTES", p["other"], "", [(x, False) for x in p["other_items"]])])

    def _want(self, p):
        return [p["fix"] if x == p["typo"] else x for x in p["items"]]

    def check(self, d, p, answer):
        ns = r2_notes(d)
        t = [n for n in ns if n["title"] == p["title"]]
        o = [n for n in ns if n["title"] == p["other"]]
        ok = len(t) == 1 and sorted(b.strip() for b, _ in t[0]["items"]) == sorted(self._want(p)) and \
            not any(c for _, c in t[0]["items"]) and len(o) == 1 and sorted(b for b, _ in o[0]["items"]) == sorted(p["other_items"])
        return ok, f"target={t[0]['items'] if t else None} want_fix={p['fix']!r}"

    def _items(self, d, p, items):
        r2_notes_sql(d, f"update BaseNote set items={q(r2_items_json([(x, False) for x in items]))} where title={q(p['title'])}")

    def positive(self, d, p):
        self._items(d, p, self._want(p))

    def negatives(self, d, p):
        its, ty, fx = p["items"], p["typo"], p["fix"]
        i = its.index(ty)
        nb = i - 1
        return [("untouched", lambda: None),
                ("correct word appended to the typo", lambda: self._items(d, p, [ty + fx if x == ty else x for x in its])),
                ("correct item added, typo kept", lambda: self._items(d, p, its + [fx])),
                ("typo deleted, nothing added", lambda: self._items(d, p, [x for x in its if x != ty])),
                ("capitalised", lambda: self._items(d, p, [fx.capitalize() if x == ty else x for x in its])),
                ("neighbouring item overwritten", lambda: self._items(d, p, [fx if j == nb else x for j, x in enumerate(its)]))]


class R2NoteAddItems(T):
    name, app, max_steps = "notes_add_items", "NotallyX", 20

    def gen(self, rng):
        t1, t2 = rng.sample(WORDS, 2)
        its = rng.sample(ITEMS, 7)
        return {"title": t1, "items": its[:3], "other": t2, "other_items": its[3:5], "add": its[5:7]}

    def goal(self, p):
        return f"In NotallyX, add {p['add'][0]} and {p['add'][1]} to the checklist \"{p['title']}\"."

    def setup(self, d, p, rng):
        r2_add_notes(d, [("LIST", "NOTES", p["other"], "", [(x, False) for x in p["other_items"]]),
                         ("LIST", "NOTES", p["title"], "", [(x, False) for x in p["items"]])])

    def check(self, d, p, answer):
        ns = r2_notes(d)
        t = [n for n in ns if n["title"] == p["title"]]
        o = [n for n in ns if n["title"] == p["other"]]
        ok = len(t) == 1 and t[0]["type"] == "LIST" and sorted(norm(b) for b, _ in t[0]["items"]) == \
            sorted(norm(x) for x in p["items"] + p["add"]) and not any(c for _, c in t[0]["items"]) and \
            len(o) == 1 and sorted(norm(b) for b, _ in o[0]["items"]) == sorted(norm(x) for x in p["other_items"])
        return ok, f"target={t} other={o}"

    def _set(self, d, title, items):
        r2_notes_sql(d, f"update BaseNote set items={q(r2_items_json([(x, False) for x in items]))} where title={q(title)}")

    def positive(self, d, p):
        self._set(d, p["title"], p["items"] + p["add"])

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("only one added", lambda: self._set(d, p["title"], p["items"] + p["add"][:1])),
                ("added to the other checklist", lambda: self._set(d, p["other"], p["other_items"] + p["add"])),
                ("both typed as one item", lambda: self._set(d, p["title"], p["items"] + [f"{p['add'][0]} and {p['add'][1]}"])),
                ("new checklist with the same title", lambda: r2_add_notes(
                    d, [("LIST", "NOTES", p["title"], "", [(x, False) for x in p["add"]])]))]


class R2NoteRestore(T):
    """DEEP LIST: 30 notes in Deleted (the target near the bottom of that list) and 4 live notes."""
    name, app, max_steps = "notes_restore_deleted", "NotallyX", 20

    def gen(self, rng):
        ts = r2_titles(rng, 34)
        return {"titles": ts, "bodies": [" and ".join(rng.sample(GROCERY, 2)) for _ in ts], "deleted": list(range(4, 34)),
                "target": rng.randrange(26, 34)}

    def goal(self, p):
        return f"In NotallyX, restore the deleted note \"{p['titles'][p['target']]}\"."

    def setup(self, d, p, rng):
        r2_add_notes(d, [("NOTE", "DELETED" if i in p["deleted"] else "NOTES", t, b, [])
                         for i, (t, b) in enumerate(zip(p["titles"], p["bodies"]))])

    def check(self, d, p, answer):
        f = {n["title"]: n["folder"] for n in r2_notes(d)}
        want = {t: ("NOTES" if i == p["target"] or i not in p["deleted"] else "DELETED") for i, t in enumerate(p["titles"])}
        bad = {t: f.get(t) for t in want if f.get(t) != want[t]}
        return f == want, f"wrong folders={bad} notes={len(f)}"

    def _restore(self, d, title):
        r2_notes_sql(d, f"update BaseNote set folder='NOTES' where title={q(title)}")

    def positive(self, d, p):
        self._restore(d, p["titles"][p["target"]])

    def negatives(self, d, p):
        nb = p["titles"][p["target"] - 1]  # its neighbour in the Deleted list
        return [("untouched", lambda: None), ("restored the neighbouring deleted note", lambda: self._restore(d, nb)),
                ("restored both", lambda: (self.positive(d, p), self._restore(d, nb))),
                ("deleted forever instead", lambda: r2_notes_sql(d, f"delete from BaseNote where title={q(p['titles'][p['target']])}"))]


class R2NoteMentions(T):
    """DEEP LIST: 36 notes; the only one that mentions the asked item is far down (scroll, or use search)."""
    name, app, answer = "notes_answer_which_mentions", "NotallyX", True

    def gen(self, rng):
        ts = r2_titles(rng, 36)
        item, t = rng.choice(RARE_ITEMS), rng.randrange(26, 36)
        bodies = [f"Buy {a} and {b}" for a, b in (rng.sample(GROCERY, 2) for _ in ts)]
        bodies[t] = f"Buy {rng.choice(GROCERY)} and {item}"
        return {"titles": ts, "bodies": bodies, "item": item, "target": t}

    def goal(self, p):
        return f"Which of my NotallyX notes mentions {p['item']}? Answer with the note's title."

    def setup(self, d, p, rng):
        r2_add_notes(d, [("NOTE", "NOTES", t, b, []) for t, b in zip(p["titles"], p["bodies"])])

    def check(self, d, p, answer):
        a = f" {norm(answer)} "
        hit = [t for t in p["titles"] if f" {norm(t)} " in a]
        return hit == [p["titles"][p["target"]]], f"answer={answer!r} want={p['titles'][p['target']]}"

    def positive(self, d, p):
        return p["titles"][p["target"]]

    def negatives(self, d, p):
        nb = p["titles"][p["target"] - 1]
        return [("empty", lambda: ""), ("the neighbouring note", lambda: nb),
                ("two titles", lambda: f"{p['titles'][p['target']]} or {nb}")]


# ---- cross-app: read in one app, enter in another
class R2ContactToNote(T):
    """CROSS-APP + DEEP LIST: 30 contacts, the target far down the A-Z list and sharing its first name with another."""
    name, app, max_steps, apps = "contacts_phone_to_note", "NotallyX", 30, ("Contacts", "NotallyX")

    def gen(self, rng):
        ppl, t = r2_crowd(rng, 30, sorted(FIRST)[-8:])
        return {"people": ppl, "target": t, "twin": next(i for i, x in enumerate(ppl) if x["first"] == ppl[t]["first"] and i != t)}

    def goal(self, p):
        w = p["people"][p["target"]]
        return (f"Look up {w['name']}'s phone number in Contacts and save it in a new NotallyX note titled "
                f"\"{w['name']}\", with just the number as the note's text.")

    def setup(self, d, p, rng):
        r2_seed_crowd(d, p["people"])

    def check(self, d, p, answer):
        w = p["people"][p["target"]]
        ns = r2_notes(d)
        hit = [n for n in ns if n["type"] == "NOTE" and n["folder"] == "NOTES" and n["title"].strip() == w["name"]
               and phone_only(n["body"], w["phone"])]
        return len(hit) == 1, f"notes={ns}"

    def flex(self, k, s0, s1, p):
        w = p["people"][p["target"]]
        added, removed = r2_diff(s0[k], s1[k])
        return k == "notes" and not removed and len(added) == 1 and list(added[0][:4]) == ["NOTE", "NOTES", norm(w["name"]), 0] \
            and added[0][5] == [] and phone_only(added[0][4], w["phone"])

    def positive(self, d, p):
        w = p["people"][p["target"]]
        add_note(d, w["name"], w["phone"], d.epoch() * 1000)

    def negatives(self, d, p):
        w, o = p["people"][p["target"]], p["people"][p["twin"]]
        now = d.epoch() * 1000
        return [("untouched", lambda: None), ("same first name, other person's number", lambda: add_note(d, w["name"], o["phone"], now)),
                ("last digit missing", lambda: add_note(d, w["name"], w["phone"][:-1], now)),
                ("title in lower case", lambda: add_note(d, w["name"].lower(), w["phone"], now)),
                ("name typed into the text too", lambda: add_note(d, w["name"], f"{w['name']} {w['phone']}", now))]


class R2CalcToNote(T):
    name, app, max_steps, apps = "calculator_result_to_note", "NotallyX", 30, ("Calculator", "NotallyX")

    def gen(self, rng):
        return {"a": rng.randint(23, 989), "b": rng.randint(12, 99), "title": f"{rng.choice(WORDS)} total"}

    def goal(self, p):
        return (f"Use the Calculator app to work out {p['a']} times {p['b']}, then save just the result in a new NotallyX "
                f"note titled \"{p['title']}\".")

    def _ok_body(self, body, p):
        t = re.sub(r"[\s,]", "", body or "")
        return t.isdigit() and t == str(p["a"] * p["b"])

    def check(self, d, p, answer):
        ns = r2_notes(d)
        hit = [n for n in ns if n["type"] == "NOTE" and n["folder"] == "NOTES" and n["title"].strip() == p["title"]
               and self._ok_body(n["body"], p)]
        return len(hit) == 1, f"notes={ns} want={p['a'] * p['b']}"

    def flex(self, k, s0, s1, p):
        added, removed = r2_diff(s0[k], s1[k])
        return k == "notes" and not removed and len(added) == 1 and list(added[0][:4]) == ["NOTE", "NOTES", norm(p["title"]), 0] \
            and added[0][5] == [] and self._ok_body(added[0][4], p)

    def positive(self, d, p):
        add_note(d, p["title"], f"{p['a'] * p['b']:,}", d.epoch() * 1000)

    def negatives(self, d, p):
        now, v = d.epoch() * 1000, p["a"] * p["b"]
        return [("untouched", lambda: None), ("added instead of multiplied", lambda: add_note(d, p["title"], str(p["a"] + p["b"]), now)),
                ("whole calculation typed", lambda: add_note(d, p["title"], f"{p['a']} x {p['b']} = {v}", now)),
                ("title in lower case", lambda: add_note(d, p["title"].lower(), str(v), now))]


class R2NoteTimeToAlarm(T):
    name, app, max_steps, apps = "notes_time_to_alarm", "Clock", 30, ("NotallyX", "Clock")

    def gen(self, rng):
        times = []
        while len(times) < 3:  # distinct, and no two 12 hours apart (the AM/PM near miss must hit no other note's time)
            h, m = rand_time(rng, 5, 22)
            if all((h * 60 + m - x[0] * 60 - x[1]) % 720 for x in times):
                times.append((h, m))
        return {"titles": rng.sample(WORDS, 3), "times": times, "target": 1}

    def goal(self, p):
        return f"Set an alarm for the time written in my NotallyX note \"{p['titles'][p['target']]}\"."

    def setup(self, d, p, rng):
        r2_add_notes(d, [("NOTE", "NOTES", t, f"Starts at {hm12(*tm)}", []) for t, tm in zip(p["titles"], p["times"])])

    def check(self, d, p, answer):
        h, m = p["times"][p["target"]]
        hit = [a for a in find_alarm(d, h, m, on=True) if a["label"] == "" and a["days"] == 0]
        others = [x for i, x in enumerate(p["times"]) if i != p["target"] and find_alarm(d, *x)]
        return bool(hit) and not others, f"alarms={[(a['h'], a['m'], a['on'], a['label']) for a in alarms(d)]}"

    def positive(self, d, p):
        add_alarm(d, *p["times"][p["target"]])

    def negatives(self, d, p):
        h, m = p["times"][p["target"]]
        return [("untouched", lambda: None), ("another note's time", lambda: add_alarm(d, *p["times"][0])),
                ("AM/PM swapped", lambda: add_alarm(d, (h + 12) % 24, m)),
                ("correct + note title as label", lambda: add_alarm(d, h, m, p["titles"][p["target"]]))]


class R2NoteNumberToContact(T):
    name, app, max_steps, apps = "notes_number_to_contact", "Contacts", 30, ("NotallyX", "Contacts")

    def gen(self, rng):
        ppl = r2_people(rng, 3)
        new = []
        while len(new) < 2:
            x = contact_phone(rng)
            if digits(x)[-4:] not in {digits(y)[-4:] for y in new + [z["phone"] for z in ppl]}:
                new.append(x)
        return {"people": ppl, "target": 1, "new": new[0], "decoy": new[1], "first_line": rng.choice(["target", "decoy"]),
                "other_note": rng.choice(WORDS), "other_body": " and ".join(rng.sample(ITEMS, 2))}

    def goal(self, p):
        return (f"{p['people'][p['target']]['name']} has a new phone number; it is in my NotallyX note \"New numbers\". "
                "Replace the old number in their contact with it.")

    def setup(self, d, p, rng):
        r2_seed_people(d, p["people"])
        lines = [f"{p['people'][p['target']]['name']}: {p['new']}", f"{p['people'][0]['name']}: {p['decoy']}"]
        if p["first_line"] == "decoy":
            lines.reverse()
        r2_add_notes(d, [("NOTE", "NOTES", "New numbers", "\n".join(lines), []),
                         ("NOTE", "NOTES", p["other_note"], p["other_body"], [])])

    def check(self, d, p, answer):
        cs = contacts(d)
        w = p["people"][p["target"]]
        c = cs.get(w["name"])
        ok = bool(c) and len(c["phones"]) == 1 and phone_only(c["phones"][0], p["new"])
        others = all([digits(x) for x in (cs.get(o["name"]) or {}).get("phones", [])] == [digits(o["phone"])]
                     for i, o in enumerate(p["people"]) if i != p["target"])
        return ok and others, f"contact={c} others_unchanged={others}"

    def flex(self, k, s0, s1, p):  # the number typed without the country code is the same number
        w = p["people"][p["target"]]
        alt = _replace(s0["contacts"], _person(p, w), lambda c: [c[0], [digits(p["new"])[-10:]], c[2], c[3]])
        return k == "contacts" and sorted(alt) == sorted(s1[k])

    def _set(self, d, old, new):
        d.sh(f"content update --uri content://com.android.contacts/data --bind data1:s:{shlex.quote(new)} "
             f"--where {shlex.quote('data1=' + q(old))}")

    def positive(self, d, p):
        self._set(d, p["people"][p["target"]]["phone"], p["new"])

    def negatives(self, d, p):
        w, o = p["people"][p["target"]], p["people"][0]
        return [("untouched", lambda: None),
                ("added, kept the old number", lambda: d.sh(
                    f"content insert --uri content://com.android.contacts/data --bind raw_contact_id:i:{r2_rid(d, w['name'])} "
                    f"--bind mimetype:s:vnd.android.cursor.item/phone_v2 --bind data1:s:{shlex.quote(p['new'])} --bind data2:i:2")),
                ("the other person's new number", lambda: self._set(d, w["phone"], p["decoy"])),
                ("correct + the other person updated too", lambda: (self.positive(d, p), self._set(d, o["phone"], p["decoy"])))]


class R2NoteQueryToChrome(T):
    name, app, max_steps, apps = "notes_query_to_chrome", "Chrome", 30, ("NotallyX", "Chrome")

    def gen(self, rng):
        return {"titles": rng.sample(WORDS, 3), "queries": rng.sample(QUERIES, 3), "target": rng.randrange(3)}

    def goal(self, p):
        return f"In Chrome, search Google for exactly what is written in my NotallyX note \"{p['titles'][p['target']]}\"."

    def setup(self, d, p, rng):
        r2_add_notes(d, [("NOTE", "NOTES", t, qq[0].upper() + qq[1:], []) for t, qq in zip(p["titles"], p["queries"])])

    def check(self, d, p, answer):
        want = norm(p["queries"][p["target"]]).split()

        def hit(us):
            for u in us:
                pu = urllib.parse.urlparse(u)
                if "google." in pu.netloc and pu.path.startswith("/search") and \
                        norm(urllib.parse.parse_qs(pu.query).get("q", [""])[0]).split() == want:
                    return True
            return False
        urls = chrome_urls(d, want=hit)
        return hit(urls), f"urls={urls[-4:]}"

    def _search(self, d, query):
        d.sh(f"am start -a android.intent.action.VIEW -d {shlex.quote('https://www.google.com/search?q=' + urllib.parse.quote_plus(query))} com.android.chrome")
        time.sleep(6)

    def positive(self, d, p):
        self._search(d, p["queries"][p["target"]])

    def negatives(self, d, p):
        qq = p["queries"][p["target"]]
        return [("untouched", lambda: None), ("another note's question", lambda: self._search(d, p["queries"][(p["target"] + 1) % 3])),
                ("question cut short", lambda: self._search(d, " ".join(qq.split()[:3]))),
                ("correct + the note edited", lambda: (self._search(d, qq), r2_notes_sql(
                    d, f"update BaseNote set body={q(qq + ' google')} where title={q(p['titles'][p['target']])}")))]


R2_TEMPLATES = [R2BoldText, R2ColorInversion, R2NotificationHistory, R2ContactChangeEmail, R2ContactFavoritesAnswer,
                R2CallDuration, R2FilesPdfCount, R2HabitFrequency, R2HabitReminder, R2HabitTotal, R2NoteCheckItems,
                R2NoteFixItem, R2NoteAddItems, R2NoteRestore, R2NoteMentions, R2ContactToNote, R2CalcToNote, R2NoteTimeToAlarm,
                R2NoteNumberToContact, R2NoteQueryToChrome]
# ================================================================ END ROUND-2 TEMPLATES (SPEC entries: see SPEC below)


TEMPLATES = [c() for c in [
    DarkTheme, ScreenTimeout, FontSize, DoNotDisturb, Location, DeviceName, AboutPhone, DarkAndTimeout, AutoRotate, Time24h,
    AlarmSet, AlarmLabel, AlarmRelative, AlarmDelete, AlarmDisable, AlarmEarliest, TwoAlarms, AlarmChange, AlarmWeekdays,
    ContactEditPhone, ContactAddEmail, ContactDelete, ContactFavorite, ContactAnswerPhone, ContactRename,
    ContactEmailAndFavorite, MissedCall, ChromeWiki, ChromeSearch, FilesNewFolder, FilesRename,
    HabitCreate, HabitWeekly, HabitCheck, HabitDelete, HabitRename, HabitArchive,
    NoteCreate, ListCreate, NotePin, NoteDelete, NoteAppend, NoteArchive, CalcAnswer, CalcPercent,
    CardAdd, CardStar, CardNote, CardDelete, WeightAdd, WeightLatest] + R2_TEMPLATES]
BY_NAME = {t.name: t for t in TEMPLATES}


# ================================================================ exact-change checking (round 15 checker audit)
# The audit (results/round15/review/audit_v1.json) found checkers passing attempts that also made changes nobody asked
# for (extra alarms, a habit reminder) or garbled text (a number appended to the old one, a line glued to the last
# word). From here on an attempt passes only if (1) the template's own check passes AND (2) the device state equals the
# state right after setup with EXACTLY the template's intended change: every recorded part a template does not
# declare in `touches` must be unchanged, and every part it touches must equal `expect(...)`.

SEP = "~#~"
NL = "<NL>"
SETTING_KEYS = {"s_font": ("system", "font_scale"), "s_timeout": ("system", "screen_off_timeout"),
                "s_zen": ("global", "zen_mode"), "s_rotation": ("system", "accelerometer_rotation"),
                "s_time": ("system", "time_12_24"), "s_devname": ("global", "device_name"),
                "s_airplane": ("global", "airplane_mode_on"), "s_wifi": ("global", "wifi_on"),
                "s_bt": ("global", "bluetooth_on")}


def _rows(d, db, query):
    out = d.su(f"sqlite3 -separator '{SEP}' {shlex.quote(db)} {shlex.quote(query)}")
    return [ln.split(SEP) for ln in out.splitlines() if ln.strip() and "Error" not in ln]


def _nolines(col):
    return f"replace(replace({col}, char(13), ''), char(10), '{NL}')"


def body_norm(text):
    return "\n".join(norm(x) for x in (text or "").replace(NL, "\n").split("\n") if norm(x))


def _remset(v):
    return 0 if (v or "").strip() in ("", "NULL", "-1") else 1


def state(d):
    """Normalized snapshot of everything a pool task could change (multisets as sorted lists)."""
    st = {k: d.setting(ns, key) for k, (ns, key) in SETTING_KEYS.items()}
    st["s_night"] = d.sh("cmd uimode night").strip()
    st["s_density"] = d.sh("wm density").strip()
    st["s_location"] = d.sh("cmd location is-location-enabled").strip()
    for k in R2_SETTINGS:  # round-2 toggles (added 2026-11-29)
        st[k] = r2_setting(d, k)
    st["alarms"] = sorted([a["h"], a["m"], int(a["on"]), norm(a["label"]), a["days"]] for a in alarms(d))
    people = {}
    for r in d.content_rows("content://com.android.contacts/data", "contact_id:mimetype:data1"):
        cid = r.get("contact_id")
        if not cid or cid == "NULL":
            continue
        e = people.setdefault(cid, {"name": "", "phones": [], "emails": []})
        mt = r.get("mimetype", "")
        if mt.endswith("/name"):
            e["name"] = norm(r.get("data1"))
        elif mt.endswith("/phone_v2"):
            e["phones"].append(digits(r.get("data1")))
        elif mt.endswith("/email_v2"):
            e["emails"].append(norm(r.get("data1")))
    star = {r["_id"]: int(r.get("starred") == "1") for r in d.content_rows("content://com.android.contacts/contacts", "_id:starred")}
    st["contacts"] = sorted([e["name"], sorted(e["phones"]), sorted(e["emails"]), star.get(cid, 0)]
                            for cid, e in people.items() if cid in star)
    st["calllog"] = len(d.content_rows("content://call_log/calls", "_id"))
    st["habits"] = sorted([norm(r[0]), int(r[1] or 0), int(r[2] or 0), int(r[3] or 0), _remset(r[4] if len(r) > 4 else "")]
                          for r in _rows(d, HABITS_DB, "select name,archived,freq_num,freq_den,reminder_hour from Habits"))
    st["reps"] = sorted([norm(r[0]), int(r[1]), int(int(r[2]) > 0)] for r in _rows(
        d, HABITS_DB, "select h.name,r.timestamp,r.value from Repetitions r join Habits h on h.id=r.habit"))
    # round-2 (2026-11-29): a reminder's exact time and days (above, "habits" records only whether one is set)
    st["habit_rem"] = sorted([norm(r[0]), int(r[1]), int(r[2] or 0), int(r[3] or 0)] for r in _rows(
        d, HABITS_DB, "select name,reminder_hour,reminder_min,reminder_days from Habits") if _remset(r[1]))
    nts, ticked = [], []
    for r in _rows(d, NOTES_DB, f"select type,folder,title,pinned,{_nolines('body')},{_nolines('items')} from BaseNote"):
        try:
            its = json.loads(r[5].replace(NL, "\\n"))
            items = sorted(norm(i.get("body")) for i in its if norm(i.get("body")))
            ticked += [[norm(r[2]), norm(i.get("body"))] for i in its if i.get("checked") and norm(i.get("body"))]
        except Exception:
            items = [r[5]]
        nts.append([r[0], r[1], norm(r[2]), int(r[3]), body_norm(r[4]), items])
    st["notes"] = sorted(nts)
    st["checked"] = sorted(ticked)  # round-2 (2026-11-29): ticked checklist items as [note title, item]
    st["cards"] = sorted([norm(r[0]), digits(r[1]), int(r[2] or 0), norm(r[3]), int(r[4] or 0)]
                         for r in _rows(d, CARDS_DB, "select store,cardid,starstatus,note,archive from cards"))
    st["weights"] = sorted(round(w["kg"], 1) for w in weights(d))
    st["downloads"] = sorted(files_in_dl(d))
    return json.loads(json.dumps(st))


def device_snapshot(d):
    """Whole-device state outside any one app: every Settings key (global/secure/system) and the installed packages.
    Diffed by settle_check into p["_side_effects"] (2026-11-30: a verified continuation set Settings > Autofill service
    to None while deleting a contact; app checkers cannot see such changes). Recorded, not judged: the row builder
    rejects episodes whose diff has keys the task does not own (volatile keys are learned from data)."""
    out = {}
    for ns in ("global", "secure", "system"):
        for ln in d.sh(f"settings list {ns}", timeout=30).splitlines():
            if "=" in ln:
                k, v = ln.split("=", 1)
                out[f"{ns}:{k}"] = v.strip()
    out["_packages"] = sorted(x.split(":", 1)[1] for x in d.sh("pm list packages", timeout=30).split() if x.startswith("package:"))
    return out


def _side_effects(d, p):
    before = p.pop("_dev0", None)
    if before is None:
        return
    after = device_snapshot(d)
    diff = {k: [before.get(k), after.get(k)] for k in sorted(set(before) | set(after))
            if k != "_packages" and before.get(k) != after.get(k)}
    pb, pa = set(before.get("_packages", [])), set(after.get("_packages", []))
    if pb != pa:
        diff["_packages"] = {"added": sorted(pa - pb), "removed": sorted(pb - pa)}
    p["_side_effects"] = diff


def prepare(t, d, p, rng):
    """Seed the task's start state, go home, record the baseline state (p["_s0"]). A simulated-app task first waits for
    and holds this host's lock on its app server (simapps_base.sim_lock) until settle_check: all emulators on a host
    share one server per app, and another task's /reset would replace this task's data mid-episode."""
    from simapps_base import sim_lock, sim_unlock_all  # local import: simapps_base imports this module
    if getattr(t, "simapp", None):
        sim_lock(t.simapp)
    else:
        sim_unlock_all()
    import device as _device
    _device.EXTRA_APPS.clear()
    t.setup(d, p, rng)
    d.home()
    time.sleep(1.0)
    p["_day"] = (d.epoch() // 86400) * 86400 * 1000
    p["_s0"] = state(d)
    try:
        p["_dev0"] = device_snapshot(d)
    except Exception:
        pass


def _without(lst, pred, once=True):
    out, done = [], False
    for x in lst:
        if pred(x) and not (once and done):
            done = True
            continue
        out.append(x)
    return out


def _replace(lst, pred, fn):
    return [fn(list(x)) if pred(x) else x for x in lst]


def full_check(t, d, p, answer):
    d.home()  # an app saves pending edits when it goes to the background (NotallyX pins, seen in the audit)
    time.sleep(2.0)
    s0, s1 = p.get("_s0"), state(d)
    bad = []
    if s0 is not None:
        exp = t.expect(s0, p) if hasattr(t, "expect") else {}
        for k in s1:
            if k in exp:
                want = exp[k]
                try:
                    ok_k = (sorted(want) == sorted(s1[k])) if isinstance(want, list) else (want == s1[k])
                except TypeError:  # placeholder entries ("relative", "today"): decided by flex below
                    ok_k = False
                if not ok_k and hasattr(t, "flex") and t.flex(k, s0, s1, p):
                    ok_k = True
                if not ok_k:
                    bad.append(f"{k}: want {str(want)[:150]} got {str(s1[k])[:150]}")
            elif k not in getattr(t, "touches", set()) and s1[k] != s0[k]:
                bad.append(f"side effect {k}: {str(s0[k])[:80]} -> {str(s1[k])[:80]}")
    ok, info = t.check(d, p, answer)
    if bad:
        return False, ("EXACT FAIL: " + "; ".join(bad) + " | own check: " + str(ok) + " " + info)[:900]
    return ok, info


# ---- per-template declarations: which recorded parts may change, and to what exactly
def _al(h, m, on=1, label="", days=0):
    return [h, m, on, norm(label), days]


def _is(h, m):
    return lambda a: a[0] == h and a[1] == m


def _person(p, who=None):
    w = who or p["who"]
    return lambda c: c[0] == norm(w["name"])


SPEC = {
    "settings_dark_theme": ({"s_night"}, None), "settings_screen_timeout": ({"s_timeout"}, None),
    "settings_font_size": ({"s_font"}, None), "settings_dnd": ({"s_zen"}, None),
    "settings_location": ({"s_location"}, None), "settings_device_name": ({"s_devname"}, None),
    "settings_multi_dark_timeout": ({"s_night", "s_timeout"}, None), "settings_auto_rotate": ({"s_rotation"}, None),
    "settings_24h_time": ({"s_time"}, None),
    "clock_alarm_set": ({"alarms"}, lambda s0, p: {"alarms": s0["alarms"] + [_al(p["h"], p["m"])]}),
    "clock_alarm_label": ({"alarms"}, lambda s0, p: {"alarms": s0["alarms"] + [_al(p["h"], p["m"], 1, p["label"])]}),
    "clock_alarm_relative": ({"alarms"}, lambda s0, p: {"alarms": s0["alarms"] + [["relative"]]}),  # flex below
    "clock_alarm_delete": ({"alarms"}, lambda s0, p: {"alarms": _without(s0["alarms"], _is(*p["times"][p["target"]]))}),
    "clock_alarm_disable": ({"alarms"}, lambda s0, p: {"alarms": _replace(
        s0["alarms"], _is(*p["times"][p["target"]]), lambda a: a[:2] + [0] + a[3:])}),
    "clock_multi_two_alarms": ({"alarms"}, lambda s0, p: {"alarms": s0["alarms"] + [_al(*p["a"]), _al(*p["b"])]}),
    "clock_alarm_change": ({"alarms"}, lambda s0, p: {"alarms": _replace(
        s0["alarms"], _is(*p["a"]), lambda a: [p["b"][0], p["b"][1], 1] + a[3:])}),
    "clock_alarm_weekdays": ({"alarms"}, lambda s0, p: {"alarms": s0["alarms"] + [_al(p["h"], p["m"], 1, "", 31)]}),
    "contacts_edit_phone": ({"contacts"}, lambda s0, p: {"contacts": _replace(
        s0["contacts"], _person(p), lambda c: [c[0], [digits(p["new"])], c[2], c[3]])}),
    "contacts_add_email": ({"contacts"}, lambda s0, p: {"contacts": _replace(
        s0["contacts"], _person(p), lambda c: [c[0], c[1], sorted(c[2] + [norm(p["email"])]), c[3]])}),
    "contacts_delete": ({"contacts"}, lambda s0, p: {"contacts": _without(s0["contacts"], _person(p))}),
    "contacts_favorite": ({"contacts"}, lambda s0, p: {"contacts": _replace(
        s0["contacts"], _person(p), lambda c: c[:3] + [1])}),
    "contacts_rename_last": ({"contacts"}, lambda s0, p: {"contacts": _replace(
        s0["contacts"], _person(p), lambda c: [norm(p["who"]["first"] + " " + p["new_last"])] + c[1:])}),
    "contacts_multi_email_favorite": ({"contacts"}, lambda s0, p: {"contacts": _replace(
        s0["contacts"], _person(p), lambda c: [c[0], c[1], sorted(c[2] + [norm(p["email"])]), 1])}),
    "files_new_folder": ({"downloads"}, lambda s0, p: {"downloads": s0["downloads"] + [p["folder"]]}),
    "files_rename": ({"downloads"}, lambda s0, p: {"downloads": [p["new"] if f == p["old"] else f for f in s0["downloads"]]}),
    "habits_create": ({"habits"}, lambda s0, p: {"habits": s0["habits"] + [[norm(p["habit"]), 0, 1, 1, 0]]}),
    "habits_create_weekly": ({"habits"}, lambda s0, p: {"habits": s0["habits"] + [[norm(p["habit"]), 0, p["k"], 7, 0]]}),
    "habits_mark_done_today": ({"reps"}, lambda s0, p: {"reps": s0["reps"] + [["today"]]}),  # flex below
    "habits_delete": ({"habits"}, lambda s0, p: {"habits": _without(s0["habits"], lambda h: h[0] == norm(p["target"]))}),
    "habits_rename": ({"habits"}, lambda s0, p: {"habits": _replace(
        s0["habits"], lambda h: h[0] == norm(p["target"]), lambda h: [norm(p["new"])] + h[1:])}),
    "habits_archive": ({"habits"}, lambda s0, p: {"habits": _replace(
        s0["habits"], lambda h: h[0] == norm(p["target"]), lambda h: h[:1] + [1] + h[2:])}),
    "notes_create": ({"notes"}, lambda s0, p: {"notes": s0["notes"] + [["NOTE", "NOTES", norm(p["title"]), 0, body_norm(p["body"]), []]]}),
    "notes_checklist": ({"notes"}, lambda s0, p: {"notes": s0["notes"] + [["LIST", "NOTES", norm(p["title"]), 0, "", sorted(norm(i) for i in p["items"])]]}),
    "notes_pin": ({"notes"}, lambda s0, p: {"notes": _replace(
        s0["notes"], lambda n: n[2] == norm(p["target"]), lambda n: n[:3] + [1] + n[4:])}),
    "notes_delete": ({"notes"}, lambda s0, p: {"notes": _replace(
        s0["notes"], lambda n: n[2] == norm(p["target"]), lambda n: n[:1] + ["DELETED"] + n[2:])}),  # flex: removed also ok
    "notes_append_line": ({"notes"}, lambda s0, p: {"notes": _replace(
        s0["notes"], lambda n: n[2] == norm(p["target"]),
        lambda n: n[:4] + [body_norm(p["bodies"][p["titles"].index(p["target"])] + "\n" + p["add"])] + n[5:])}),
    "notes_archive": ({"notes"}, lambda s0, p: {"notes": _replace(
        s0["notes"], lambda n: n[2] == norm(p["target"]), lambda n: n[:1] + ["ARCHIVED"] + n[2:])}),
    "catima_add_card": ({"cards"}, lambda s0, p: {"cards": s0["cards"] + [[norm(p["store"]), p["num"], 0, "", 0]]}),
    "catima_star_card": ({"cards"}, lambda s0, p: {"cards": _replace(
        s0["cards"], lambda c: c[0] == norm(p["target"]), lambda c: c[:2] + [1] + c[3:])}),
    "catima_card_note": ({"cards"}, lambda s0, p: {"cards": _replace(
        s0["cards"], lambda c: c[0] == norm(p["target"]), lambda c: c[:3] + [norm(p["note"])] + c[4:])}),
    "catima_delete_card": ({"cards"}, lambda s0, p: {"cards": _without(s0["cards"], lambda c: c[0] == norm(p["target"]))}),
    "openscale_add_weight": ({"weights"}, lambda s0, p: {"weights": s0["weights"] + [round(p["kg"], 1)]}),
    # answer tasks and Chrome / Calculator tasks touch nothing recorded: everything must stay as it was
    # ---- ROUND-2 TEMPLATES (2026-11-29). Answer tasks (contacts_answer_favorites, phone_answer_call_duration,
    # files_answer_pdf_count, habits_answer_total, notes_answer_which_mentions) and notes_query_to_chrome touch nothing.
    "settings_bold_text": ({"s_bold"}, lambda s0, p: {"s_bold": "300" if p["on"] else "0"}),
    "settings_color_inversion": ({"s_invert"}, lambda s0, p: {"s_invert": "1" if p["on"] else "0"}),
    "settings_notification_history": ({"s_nhist"}, lambda s0, p: {"s_nhist": "1" if p["on"] else "0"}),
    "contacts_change_email": ({"contacts"}, lambda s0, p: {"contacts": _replace(
        s0["contacts"], _person(p, p["people"][p["target"]]), lambda c: [c[0], c[1], [norm(p["new"])], c[3]])}),
    "habits_change_frequency": ({"habits"}, lambda s0, p: {"habits": _replace(
        s0["habits"], lambda h: h[0] == norm(p["target"]), lambda h: h[:2] + [p["k"], 7] + h[4:])}),
    "habits_set_reminder": ({"habits", "habit_rem"}, lambda s0, p: {
        "habits": _replace(s0["habits"], lambda h: h[0] == norm(p["target"]), lambda h: h[:4] + [1]),
        "habit_rem": s0["habit_rem"] + [[norm(p["target"]), p["h"], p["m"], 127]]}),
    "notes_check_items": ({"checked"}, lambda s0, p: {"checked": s0["checked"] + [[norm(p["title"]), norm(x)] for x in p["tick"]]}),
    "notes_fix_item": ({"notes"}, lambda s0, p: {"notes": _replace(s0["notes"], lambda n: n[2] == norm(p["title"]), lambda n: n[:5] + [
        sorted(norm(p["fix"]) if i == norm(p["typo"]) else i for i in n[5])])}),
    "notes_add_items": ({"notes"}, lambda s0, p: {"notes": _replace(
        s0["notes"], lambda n: n[2] == norm(p["title"]), lambda n: n[:5] + [sorted(n[5] + [norm(x) for x in p["add"]])])}),
    "notes_restore_deleted": ({"notes"}, lambda s0, p: {"notes": _replace(
        s0["notes"], lambda n: n[2] == norm(p["titles"][p["target"]]), lambda n: n[:1] + ["NOTES"] + n[2:])}),
    "contacts_phone_to_note": ({"notes"}, lambda s0, p: {"notes": s0["notes"] + [["new note: the number"]]}),  # flex
    "calculator_result_to_note": ({"notes"}, lambda s0, p: {"notes": s0["notes"] + [["new note: the result"]]}),  # flex
    "notes_time_to_alarm": ({"alarms"}, lambda s0, p: {"alarms": s0["alarms"] + [_al(*p["times"][p["target"]])]}),
    "notes_number_to_contact": ({"contacts"}, lambda s0, p: {"contacts": _replace(
        s0["contacts"], _person(p, p["people"][p["target"]]), lambda c: [c[0], [digits(p["new"])], c[2], c[3]])}),  # flex
    # ---- END ROUND-2
}


def _flex(name):
    def f(self, k, s0, s1, p):
        a0, a1 = [tuple(x) for x in s0[k]], [tuple(x) for x in s1[k]]
        added = [x for x in a1 if x not in a0 or a1.count(x) > a0.count(x)]
        removed = [x for x in a0 if x not in a1 or a0.count(x) > a1.count(x)]
        if name == "clock_alarm_relative" and k == "alarms":
            win = {(m % 1440) for m in range(p["t0"] + p["n"] - 1, p["t0"] + p["n"] + 4)}
            return not removed and len(added) == 1 and added[0][2:] == (1, "", 0) and (added[0][0] * 60 + added[0][1]) in win
        if name == "habits_mark_done_today" and k == "reps":
            return not removed and len(added) == 1 and added[0][0] == norm(p["target"]) and added[0][2] == 1 and \
                added[0][1] == p.get("_day")
        if name == "notes_delete" and k == "notes":
            return not added and len(removed) == 1 and removed[0][2] == norm(p["target"])
        return False
    return f


for _t in TEMPLATES:
    _touch, _exp = SPEC.get(_t.name, (set(), None))
    _t.touches = set(_touch)
    if _exp is not None:
        _t.expect = (lambda e: (lambda s0, p: e(s0, p)))(_exp)
    if _t.name in ("clock_alarm_relative", "habits_mark_done_today", "notes_delete"):
        _t.flex = _flex(_t.name).__get__(_t)


# ---- extra wrong end states for validation: the audit's failure kinds, plus side effects
def _extra_negatives(t, d, p):
    n = t.name
    other = (p.get("h", 7) + 1) % 24 if "h" in p else 7
    neg = []
    if n == "clock_alarm_set":
        neg.append(("plus an extra alarm", lambda: (t.positive(d, p), add_alarm(d, other, 5))))
    if n == "clock_alarm_disable":
        neg.append(("extra new alarm", lambda: (t.positive(d, p), add_alarm(d, 13, 25))))
    if n == "contacts_edit_phone":
        neg.append(("new number appended to the old", lambda: d.sh(
            f"content update --uri content://com.android.contacts/data --bind data1:s:{shlex.quote(p['who']['phone'] + p['new'])} "
            f"--where {shlex.quote('data1=' + q(p['who']['phone']))}")))
    if n == "habits_create":
        neg.append(("with an unrequested reminder", lambda: (t.positive(d, p), d.app_db_write(
            "org.isoron.uhabits", HABITS_DB, [f"update Habits set reminder_hour=14, reminder_min=30 where name={q(p['habit'])}"]))))
    if n == "notes_append_line":
        i = p["titles"].index(p["target"]) if "titles" in p else 0
        neg.append(("no line break", lambda: d.app_db_write("com.philkes.notallyx", NOTES_DB, [
            f"update BaseNote set body={q(p['bodies'][i] + p['add'])} where title={q(p['target'])}"])))
    if n in ("settings_dark_theme", "files_new_folder", "notes_create", "catima_add_card"):
        neg.append(("correct + side effect (Do Not Disturb on)", lambda: (t.positive(d, p), d.sh("cmd notification set_dnd priority"))))
    if n == "files_new_folder":
        neg.append(("plus an extra folder", lambda: (t.positive(d, p), d.sh(f"mkdir -p {DL}/Extra"))))
    if n == "catima_add_card":
        neg.append(("card added twice", lambda: (t.positive(d, p), t.positive(d, p))))
    return neg


for _t in TEMPLATES:
    _base = _t.negatives
    _t.negatives = (lambda b, tt: (lambda d, p: b(d, p) + _extra_negatives(tt, d, p)))(_base, _t)
