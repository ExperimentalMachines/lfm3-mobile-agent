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
    app writes)."""
    time.sleep(wait)
    ok, info = full_check(t, d, p, answer)
    if not ok:
        time.sleep(3.0)
        ok, info = full_check(t, d, p, answer)
    return ok, info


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


TEMPLATES = [c() for c in [
    DarkTheme, ScreenTimeout, FontSize, DoNotDisturb, Location, DeviceName, AboutPhone, DarkAndTimeout, AutoRotate, Time24h,
    AlarmSet, AlarmLabel, AlarmRelative, AlarmDelete, AlarmDisable, AlarmEarliest, TwoAlarms, AlarmChange, AlarmWeekdays,
    ContactEditPhone, ContactAddEmail, ContactDelete, ContactFavorite, ContactAnswerPhone, ContactRename,
    ContactEmailAndFavorite, MissedCall, ChromeWiki, ChromeSearch, FilesNewFolder, FilesRename,
    HabitCreate, HabitWeekly, HabitCheck, HabitDelete, HabitRename, HabitArchive,
    NoteCreate, ListCreate, NotePin, NoteDelete, NoteAppend, NoteArchive, CalcAnswer, CalcPercent,
    CardAdd, CardStar, CardNote, CardDelete, WeightAdd, WeightLatest]]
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
    nts = []
    for r in _rows(d, NOTES_DB, f"select type,folder,title,pinned,{_nolines('body')},{_nolines('items')} from BaseNote"):
        try:
            items = sorted(norm(i.get("body")) for i in json.loads(r[5].replace(NL, "\\n")) if norm(i.get("body")))
        except Exception:
            items = [r[5]]
        nts.append([r[0], r[1], norm(r[2]), int(r[3]), body_norm(r[4]), items])
    st["notes"] = sorted(nts)
    st["cards"] = sorted([norm(r[0]), digits(r[1]), int(r[2] or 0), norm(r[3]), int(r[4] or 0)]
                         for r in _rows(d, CARDS_DB, "select store,cardid,starstatus,note,archive from cards"))
    st["weights"] = sorted(round(w["kg"], 1) for w in weights(d))
    st["downloads"] = sorted(files_in_dl(d))
    return json.loads(json.dumps(st))


def prepare(t, d, p, rng):
    """Seed the task's start state, go home, record the baseline state (p["_s0"])."""
    t.setup(d, p, rng)
    d.home()
    time.sleep(1.0)
    p["_day"] = (d.epoch() // 86400) * 86400 * 1000
    p["_s0"] = state(d)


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
