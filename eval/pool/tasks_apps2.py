"""Round-15 practice pool, app round 2 (added 2026-11-29): templates for four complex F-Droid apps.

| App | Package | split |
|---|---|---|
| AnkiDroid 2.25.3 | com.ichi2.anki | train |
| Simple Time Tracker 1.61 | com.razeeman.util.simpletimetracker | train |
| MedTimer 1.26.5 | com.futsch1.medtimer | heldout_app |
| Cavity 1.11.1 | com.louis.app.cavity | heldout_app |

APKs: data/pool_apks_r2/ (F-Droid, sha256 checked; results/round15/pool/candidate_apps_trial.md). The base snapshot does
not hold these apps yet, so `install_apps2(d)` installs them and does the first-run handling after every restore.

Checkers are EXACT on each app's own tables: setup records a normalized snapshot of the app's data (`p["_a0"]`, foreign
keys resolved to names, row ids and app-written timestamps dropped); the check rebuilds that snapshot after the attempt
and compares it, table by table as multisets, with the snapshot the task's intended change would give (`want`; not named `expect`, which tasks.full_check would call with its own state). Any
extra, missing or altered row fails. A field the task does not fix (a new row's colour, buy date, ...) is `ANY`.
Names are compared exactly (case included); times to the minute; numbers exactly.

Nothing here mirrors an AndroidWorld / AndroidLab / MobileWorld task: none of the three uses these apps or domains
(flashcards, time tracking, medication reminders, wine cellar).

Data paths found on the device (emulator-5572, 2026-11-29):
- AnkiDroid: /storage/emulated/0/AnkiDroid/collection.anki2 (WAL, EXCLUSIVE locking: never opened while the app runs;
  every read and write force-stops the app and works on a pulled copy with a `unicase` collation, then pushes back).
- Simple Time Tracker, MedTimer, Cavity: Room databases under /data/data/<pkg>/databases (read live as root; seeded
  with tasks' app_db_write, which force-stops the app first).
"""
import base64
import hashlib
import json
import os
import random
import re
import shlex
import shutil
import sqlite3
import tempfile
import time

from tasks import SEP, T, count_answer_ok, norm, numbers, q, seconds_answer

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
APK_DIR = os.path.join(ROOT, "data", "pool_apks_r2")

ANKI, STT, MED, CAV = ("com.ichi2.anki", "com.razeeman.util.simpletimetracker", "com.futsch1.medtimer",
                       "com.louis.app.cavity")
APPS2_LABELS = {"AnkiDroid": ANKI, "Simple Time Tracker": STT, "MedTimer": MED, "Cavity": CAV}
APKS = {ANKI: "com.ichi2.anki_225033003.apk", STT: "com.razeeman.util.simpletimetracker_153.apk",
        MED: "com.futsch1.medtimer_192.apk", CAV: "com.louis.app.cavity_43.apk"}
ANKI_DIR = "/storage/emulated/0/AnkiDroid"
ANKI_COL = f"{ANKI_DIR}/collection.anki2"
STT_DB = f"/data/data/{STT}/databases/simpleTimeTrackerDB"
MED_DB = f"/data/data/{MED}/databases/medTimer"
CAV_DB = f"/data/data/{CAV}/databases/cavity.db"
ANY = "<ANY>"


# ================================================================ install + first run
def _write_prefs(d, pkg, fname, entries):
    """Write a SharedPreferences file as root (before the app's first launch): owner = the app uid, SELinux label =
    the app data dir's label (restorecon would drop the per-app categories)."""
    lines = ["<?xml version='1.0' encoding='utf-8' standalone='yes' ?>", "<map>"]
    for k, v in entries.items():
        lines.append(f'    <boolean name="{k}" value="{str(v).lower()}" />')
    lines.append("</map>")
    b64 = base64.b64encode(("\n".join(lines) + "\n").encode()).decode()
    base = f"/data/data/{pkg}"
    path = f"{base}/shared_prefs/{fname}"
    d.su(f"U=$(stat -c %u {base}); L=$(ls -Zd {base} | cut -d' ' -f1); mkdir -p {base}/shared_prefs && "
         f"echo {b64} | base64 -d > {path} && chown -R $U:$U {base}/shared_prefs && chmod 771 {base}/shared_prefs && "
         f"chmod 660 {path} && chcon -R $L {base}/shared_prefs")


def _wait_file(d, path, timeout=30):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if d.su(f"[ -s {path} ] && echo yes").strip() == "yes":
            return True
        time.sleep(1)
    return False


def _first_run(d, pkg):
    if pkg == ANKI:  # all-files access (Continue stays disabled without it) + intro slides seen
        d.sh(f"appops set --uid {ANKI} MANAGE_EXTERNAL_STORAGE allow")
        _write_prefs(d, ANKI, f"{ANKI}_preferences.xml", {"IntroductionSlidesShown": True})
        marker = ANKI_COL
    elif pkg == MED:  # notification permission (granted at install) + intro and two warning cards dismissed
        _write_prefs(d, MED, f"{MED}_preferences.xml", {"intro_shown": True, "battery_warning_dismissed": True,
                                                        "exact_reminders_warning_shown": True})
        marker = MED_DB
    else:  # Simple Time Tracker and Cavity have no first-run screens
        marker = STT_DB if pkg == STT else CAV_DB
    d.launch(pkg)  # creates the database / collection
    if not _wait_file(d, marker):
        raise RuntimeError(f"{pkg}: {marker} not created on first launch")
    time.sleep(3.0)
    d.force_stop(pkg)


def install_apps2(d, pkgs=None, force=False):
    """Install the four APKs (only those missing, unless force) and do each app's first-run handling without UI:
      1. adb install -r -g <apk>                     (-g grants runtime permissions, POST_NOTIFICATIONS included)
      2. AnkiDroid: appops set --uid com.ichi2.anki MANAGE_EXTERNAL_STORAGE allow; shared_prefs/
         com.ichi2.anki_preferences.xml with IntroductionSlidesShown=true
         MedTimer: shared_prefs/com.futsch1.medtimer_preferences.xml with intro_shown, battery_warning_dismissed,
         exact_reminders_warning_shown = true
         (prefs written as root, chown to the app uid, chcon to the label of /data/data/<pkg>)
      3. launch each app once (creates its database / collection.anki2), wait 3 s, force-stop, go home.
    Returns the packages it installed."""
    pkgs = list(pkgs or APKS)
    have = set(d.sh("pm list packages").split())
    done = []
    for pkg in pkgs:
        if f"package:{pkg}" in have and not force:
            continue
        out = d.adb("install", "-r", "-g", os.path.join(APK_DIR, APKS[pkg]), timeout=300)
        if "Success" not in out:
            raise RuntimeError(f"install {pkg} failed: {out[-300:]}")
        _first_run(d, pkg)
        done.append(pkg)
    d.home()
    return done


# ================================================================ exact comparison
def compare(exp, act):
    """exp/act: {table: [row, ...]}. Multiset match per table; a cell ANY in exp matches anything."""
    bad = []
    for k in sorted(set(exp) | set(act)):
        e_rows = exp.get(k, [])
        if not isinstance(e_rows, list) or not isinstance(act.get(k, []), list):  # counts / dicts: plain equality
            if e_rows != act.get(k):
                bad.append(f"{k}: want {e_rows} got {act.get(k)}")
            continue
        rest = [list(r) for r in act.get(k, [])]
        missing = []
        for e in sorted(e_rows, key=lambda r: sum(x == ANY for x in r)):
            for i, a in enumerate(rest):
                if len(a) == len(e) and all(x == ANY or x == y for x, y in zip(e, a)):
                    rest.pop(i)
                    break
            else:
                missing.append(e)
        if missing or rest:
            bad.append(f"{k}: missing {missing[:3]} unexpected {rest[:3]}")
    return (False, "; ".join(bad)[:700]) if bad else (True, "exact match")


def _replace_rows(rows, pred, fn):
    return [fn(list(r)) if pred(r) else list(r) for r in rows]


_RS = "<~RS~>"  # row separator: values may contain newlines


def _sq(d, db, query):
    """Rows of a query. Rows are split on a unique separator (until 2026-11-29 15:55 PHT on newlines, so a value with a
    newline, e.g. a multi-line comment, broke the row and the check crashed); a value's trailing newline is dropped,
    because our input_text always presses Enter after typing, which a multi-line field stores as a newline."""
    out = d.su(f"sqlite3 -separator '{SEP}' -newline '{_RS}' {shlex.quote(db)} {shlex.quote(query)}")
    if "Error" in out:
        raise RuntimeError(f"sql error on {db}: {out[:300]}")
    return [[c.rstrip("\r\n") for c in row.split(SEP)] for row in out.split(_RS) if row.strip()]


def _day0(d):
    """Device-local midnight today as epoch ms, plus the local UTC offset in seconds."""
    now, z = d.sh("date +%s,%z").strip().split(",")
    off = (1 if z[0] == "+" else -1) * (int(z[1:3]) * 3600 + int(z[3:5]) * 60)
    now = int(now)
    return (now - (now + off) % 86400) * 1000, off


def _daylabel(day0_ms, off, k):
    """'Friday, November 27' for k days before the device's today."""
    t = time.gmtime(day0_ms // 1000 + off - k * 86400 + 43200)
    return time.strftime("%A, %B ", t) + str(t.tm_mday)


def hm(m):
    return f"{m // 60:02d}:{m % 60:02d}"


class _App(T):
    """A template on one of the four apps: setup = seed(...) + baseline snapshot; check = exact snapshot match."""
    pkg = ""
    max_steps = 30

    def seed(self, d, p, rng):
        pass

    def setup(self, d, p, rng):
        # The pool snapshot does not hold these apps and the runners restore it before every attempt; until 2026-11-29
        # 14:00 PHT only validate_apps2.py installed them. No-op when the app is already installed.
        install_apps2(d, [self.pkg])
        self.seed(d, p, rng)
        p["_a0"] = SNAP[self.pkg](d)

    def want(self, s0, p):  # the end state the task asks for (answer tasks: unchanged)
        return s0

    def answer_ok(self, p, answer):
        return True, ""

    def check(self, d, p, answer):
        s1 = SNAP[self.pkg](d)
        ok, info = compare(self.exp_state(p["_a0"], p), s1)
        if self.answer:
            aok, ainfo = self.answer_ok(p, answer)
            return ok and aok, f"answer: {ainfo} | state: {info}"
        return ok, info

    def exp_state(self, s0, p):
        return self.want(json.loads(json.dumps(s0)), p)


# ================================================================ AnkiDroid
def _unicase(a, b):
    a, b = a.casefold(), b.casefold()
    return (a > b) - (a < b)


def anki_open(d):
    """Force-stop AnkiDroid, pull collection.anki2 (+ -wal) and open the copy (exclusive-locking WAL: the live file
    must never be opened while the app runs; the trial saw disk I/O errors after one such read)."""
    d.force_stop(ANKI)
    time.sleep(0.5)
    tmp = tempfile.mkdtemp(prefix="anki_")
    main = d.adb_bytes("exec-out", f"su 0 sh -c 'cat {ANKI_COL}'", timeout=60)
    if len(main) < 4096 or not main.startswith(b"SQLite format 3"):
        shutil.rmtree(tmp, ignore_errors=True)
        raise RuntimeError(f"AnkiDroid collection not readable ({len(main)} bytes)")
    open(f"{tmp}/collection.anki2", "wb").write(main)
    wal = d.adb_bytes("exec-out", f"su 0 sh -c 'cat {ANKI_COL}-wal 2>/dev/null'", timeout=60)
    if wal:
        open(f"{tmp}/collection.anki2-wal", "wb").write(wal)
    c = sqlite3.connect(f"{tmp}/collection.anki2")
    c.create_collation("unicase", _unicase)
    return c, tmp


def anki_close(c, tmp):
    c.close()
    shutil.rmtree(tmp, ignore_errors=True)


def anki_edit(d, fn):
    """Apply fn(conn) to the collection with the app stopped and push the result back (main file rewritten in place,
    stale -wal removed)."""
    c, tmp = anki_open(d)
    try:
        fn(c)
        c.commit()
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        c.close()
        if os.path.exists(f"{tmp}/collection.anki2-wal") and os.path.getsize(f"{tmp}/collection.anki2-wal"):
            raise RuntimeError("anki_edit: WAL not checkpointed")
        d.adb("push", f"{tmp}/collection.anki2", "/data/local/tmp/anki_push.db", timeout=120)
        d.su(f"cat /data/local/tmp/anki_push.db > {ANKI_COL} && rm -f {ANKI_COL}-wal {ANKI_COL}-shm "
             f"/data/local/tmp/anki_push.db")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _a_deck(c, name):
    """Id of deck `name` ('A::B'), creating it (and its parents) like the app does (blobs copied from Default)."""
    raw = name.replace("::", "\x1f")
    r = c.execute("select id from decks where name = ? collate binary", (raw,)).fetchone()
    if r:
        return r[0]
    if "::" in name:
        _a_deck(c, name.rsplit("::", 1)[0])
    common, kind = c.execute("select common, kind from decks where id=1").fetchone()
    did = max(int(time.time() * 1000), c.execute("select max(id) from decks").fetchone()[0] + 1)
    c.execute("insert into decks(id,name,mtime_secs,usn,common,kind) values(?,?,?,?,?,?)",
              (did, raw, int(time.time()), -1, common, kind))
    return did


def _a_basic(c):
    for i, cfg in c.execute("select id, name from notetypes"):
        if cfg == "Basic":
            return i
    raise RuntimeError("no Basic notetype")


def _a_add(c, deck, front, back, tags=""):
    """Add a Basic note and its card, as the note editor does (due = the collection's nextPos)."""
    did, mid = _a_deck(c, deck), _a_basic(c)
    nid = max(int(time.time() * 1000), (c.execute("select max(id) from notes").fetchone()[0] or 0) + 1,
              (c.execute("select max(id) from cards").fetchone()[0] or 0) + 1)
    guid = "".join(random.choice("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!#$%&()*+,-./:;<=>?@[]^_`{|}~")
                   for _ in range(10))
    csum = int(hashlib.sha1(front.encode()).hexdigest()[:8], 16)
    tg = f" {' '.join(sorted(tags.split()))} " if tags.split() else ""
    r = c.execute("select val from config where KEY='nextPos'").fetchone()
    pos = int(r[0]) if r else 1
    c.execute("insert into notes(id,guid,mid,mod,usn,tags,flds,sfld,csum,flags,data) values(?,?,?,?,?,?,?,?,?,?,?)",
              (nid, guid, mid, int(time.time()), -1, tg, f"{front}\x1f{back}", front, csum, 0, ""))
    c.execute("insert into cards(id,nid,did,ord,mod,usn,type,queue,due,ivl,factor,reps,lapses,left,odue,odid,flags,"
              "data) values(?,?,?,0,?,-1,0,0,?,0,0,0,0,0,0,0,0,'{}')", (nid, nid, did, int(time.time()), pos))
    c.execute("insert or replace into config(KEY,usn,mtime_secs,val) values('nextPos',-1,?,?)",
              (int(time.time()), str(pos + 1).encode()))
    for t in tags.split():
        c.execute("insert or ignore into tags(tag,usn,collapsed,config) values(?,-1,0,NULL)", (t,))
    return nid


def _a_nid(c, front):
    r = c.execute("select id from notes where sfld = ? collate binary", (front,)).fetchone()
    if not r:
        raise RuntimeError(f"no note {front!r}")
    return r[0]


def anki_snap(d):
    c, tmp = anki_open(d)
    try:
        decks = {i: n.replace("\x1f", "::") for i, n in c.execute("select id, name from decks")}
        nts = {i: n for i, n in c.execute("select id, name from notetypes")}
        front = {}
        notes = []
        for nid, mid, tags, flds in c.execute("select id, mid, tags, flds from notes"):
            front[nid] = flds.split("\x1f")[0]
            notes.append([nts.get(mid, str(mid)), flds, " ".join(sorted(tags.split()))])
        cards = [[front.get(nid, str(nid)), str(o), decks.get(did, str(did)), str(qu), str(ty), str(fl), str(iv),
                  str(rp), str(lp)] for nid, o, did, qu, ty, fl, iv, rp, lp in
                 c.execute("select nid, ord, did, queue, type, flags, ivl, reps, lapses from cards")]
        return {"decks": sorted([n] for n in decks.values()), "notes": sorted(notes), "cards": sorted(cards),
                "notetypes": sorted([n] for n in nts.values()),
                "n_revlog": c.execute("select count(*) from revlog").fetchone()[0],
                "n_deck_config": c.execute("select count(*) from deck_config").fetchone()[0]}
    finally:
        anki_close(c, tmp)


ANKI_VOCAB = {  # deck -> [(front, back)]; fronts are unique across decks, backs too
    "Spanish": [("hablar", "to speak"), ("comer", "to eat"), ("vivir", "to live"), ("correr", "to run"),
                ("escribir", "to write"), ("leer", "to read"), ("dormir", "to sleep"), ("cantar", "to sing"),
                ("bailar", "to dance"), ("abrir", "to open"), ("cerrar", "to close"), ("nadar", "to swim")],
    "French": [("maison", "house"), ("chien", "dog"), ("pomme", "apple"), ("livre", "book"), ("voiture", "car"),
               ("fromage", "cheese"), ("soleil", "sun"), ("arbre", "tree"), ("porte", "door"), ("lune", "moon"),
               ("fleur", "flower"), ("chaise", "chair")],
    "Biology": [("mitochondria", "powerhouse of the cell"), ("ribosome", "makes proteins"), ("nucleus", "holds the DNA"),
                ("chloroplast", "site of photosynthesis"), ("enzyme", "biological catalyst"), ("neuron", "nerve cell"),
                ("osmosis", "diffusion of water"), ("allele", "variant of a gene"), ("mitosis", "cell division"),
                ("plasma", "liquid part of blood"), ("cytoplasm", "fluid inside the cell"), ("antibody", "binds an antigen")],
    "Geography": [("Canada", "Ottawa"), ("Kenya", "Nairobi"), ("Peru", "Lima"), ("Norway", "Oslo"), ("Egypt", "Cairo"),
                  ("Chile", "Santiago"), ("Vietnam", "Hanoi"), ("Poland", "Warsaw"), ("Ghana", "Accra"),
                  ("Nepal", "Kathmandu"), ("Morocco", "Rabat"), ("Uruguay", "Montevideo")],
}
ANKI_NEW = {  # fresh notes for the add-note task (not seeded)
    "Spanish": [("viajar", "to travel"), ("aprender", "to learn"), ("jugar", "to play"), ("cocinar", "to cook")],
    "French": [("fenetre", "window"), ("oiseau", "bird"), ("plage", "beach"), ("montagne", "mountain")],
    "Biology": [("golgi apparatus", "packages proteins"), ("lysosome", "digests waste"), ("vacuole", "stores water"),
                ("synapse", "gap between neurons")],
    "Geography": [("Austria", "Vienna"), ("Portugal", "Lisbon"), ("Finland", "Helsinki"), ("Jordan", "Amman")],
}
ANKI_CHILD = {"Spanish": ["Verbs", "Travel", "Kitchen"], "French": ["Nouns", "Outdoors", "Home"],
              "Biology": ["Cells", "Genetics", "Organelles"], "Geography": ["Capitals", "Europe", "Asia"]}
ANKI_OLD_TAGS = ["week1", "week2", "verbs", "core"]


class _AnkiSeeded(_App):
    app, pkg, split = "AnkiDroid", ANKI, "train"

    def gen(self, rng):
        notes = []
        for deck, pairs in ANKI_VOCAB.items():
            for f, b in rng.sample(pairs, rng.randint(5, 7)):
                tags = " ".join(sorted(rng.sample(ANKI_OLD_TAGS, rng.choice([0, 0, 1, 2]))))
                notes.append([deck, f, b, tags])
        rng.shuffle(notes)  # insertion order = browser order (by creation): mixed decks
        return {"notes": notes}

    def seed(self, d, p, rng):
        def fn(c):
            for deck in ANKI_VOCAB:
                _a_deck(c, deck)
            for deck, f, b, tags in p["notes"]:
                _a_add(c, deck, f, b, tags)
        anki_edit(d, fn)


def _anki_note_rows(s0, front, fn):
    return _replace_rows(s0["notes"], lambda r: r[1].split("\x1f")[0] == front, fn)


def _anki_card_rows(s0, front, fn):
    return _replace_rows(s0["cards"], lambda r: r[0] == front, fn)


class AnkiSubdeckNote(_AnkiSeeded):
    """FORM + NESTED: create a sub-deck under a seeded deck, then a Basic note in it (deck picker in the editor)."""
    name = "anki_subdeck_note"

    def gen(self, rng):
        p = super().gen(rng)
        parent = rng.choice(list(ANKI_VOCAB))
        f, b = rng.choice(ANKI_NEW[parent])
        p.update(parent=parent, child=rng.choice(ANKI_CHILD[parent]), front=f, back=b)
        return p

    def goal(self, p):
        return (f"In AnkiDroid, create a new deck \"{p['parent']}::{p['child']}\" (a sub-deck of {p['parent']}) and add "
                f"a Basic note to it with front \"{p['front']}\" and back \"{p['back']}\".")

    def want(self, s0, p):
        deck = f"{p['parent']}::{p['child']}"
        s0["decks"].append([deck])
        s0["notes"].append(["Basic", f"{p['front']}\x1f{p['back']}", ""])
        s0["cards"].append([p["front"], "0", deck, "0", "0", "0", "0", "0", "0"])
        return s0

    def _add(self, d, deck, front, back, extra=None):
        def fn(c):
            _a_deck(c, deck)
            _a_add(c, deck, front, back)
            if extra:
                extra(c)
        anki_edit(d, fn)

    def positive(self, d, p):
        self._add(d, f"{p['parent']}::{p['child']}", p["front"], p["back"])

    def negatives(self, d, p):
        sub = f"{p['parent']}::{p['child']}"
        return [("untouched", lambda: None),
                ("note in the parent deck", lambda: self._add(d, p["parent"], p["front"], p["back"], lambda c: _a_deck(c, sub))),
                ("top-level deck instead of a sub-deck", lambda: self._add(d, p["child"], p["front"], p["back"])),
                ("back has a typo", lambda: self._add(d, sub, p["front"], p["back"][:-1])),
                ("front and back swapped", lambda: self._add(d, sub, p["back"], p["front"]))]


class AnkiTagDeck(_AnkiSeeded):
    """BULK EDIT: tag every note of one seeded deck (card browser: filter by deck, select all, edit tags)."""
    name = "anki_tag_deck"

    def gen(self, rng):
        p = super().gen(rng)
        p.update(deck=rng.choice(list(ANKI_VOCAB)), tag=rng.choice(["exam", "priority", "review", "midterm", "tricky"]))
        return p

    def goal(self, p):
        return f"In AnkiDroid, add the tag \"{p['tag']}\" to every note in the \"{p['deck']}\" deck."

    def _fronts(self, p, deck=None):
        return [f for dk, f, _, _ in p["notes"] if dk == (deck or p["deck"])]

    def want(self, s0, p):
        fr = set(self._fronts(p))
        s0["notes"] = _replace_rows(s0["notes"], lambda r: r[1].split("\x1f")[0] in fr,
                                    lambda r: r[:2] + [" ".join(sorted(set(r[2].split()) | {p["tag"]}))])
        return s0

    def _tag(self, d, fronts, tag):
        def fn(c):
            for f in fronts:
                nid = _a_nid(c, f)
                old = c.execute("select tags from notes where id=?", (nid,)).fetchone()[0].split()
                c.execute("update notes set tags=? where id=?", (f" {' '.join(sorted(set(old) | {tag}))} ", nid))
            c.execute("insert or ignore into tags(tag,usn,collapsed,config) values(?,-1,0,NULL)", (tag,))
        anki_edit(d, fn)

    def positive(self, d, p):
        self._tag(d, self._fronts(p), p["tag"])

    def negatives(self, d, p):
        fr = self._fronts(p)
        other = next(dk for dk in ANKI_VOCAB if dk != p["deck"])
        return [("untouched", lambda: None),
                ("one note missed", lambda: self._tag(d, fr[:-1], p["tag"])),
                ("also a note of another deck", lambda: self._tag(d, fr + self._fronts(p, other)[:1], p["tag"])),
                ("misspelled tag", lambda: self._tag(d, fr, p["tag"] + "s"))]


class AnkiSuspendCard(_AnkiSeeded):
    """SEEDED LIST (~24 cards, 4 decks): find one card by its front (browser search) and suspend it."""
    name = "anki_suspend_card"

    def gen(self, rng):
        p = super().gen(rng)
        p["target"] = rng.choice(p["notes"])[1]
        return p

    def goal(self, p):
        return f"In AnkiDroid, suspend the card whose front is \"{p['target']}\"."

    def want(self, s0, p):
        s0["cards"] = _anki_card_rows(s0, p["target"], lambda r: r[:3] + ["-1"] + r[4:])
        return s0

    def _set(self, d, fronts, col, val):
        anki_edit(d, lambda c: [c.execute(f"update cards set {col}=? where nid=?", (val, _a_nid(c, f))) for f in fronts])

    def positive(self, d, p):
        self._set(d, [p["target"]], "queue", -1)

    def negatives(self, d, p):
        other = next(n[1] for n in p["notes"] if n[1] != p["target"])
        return [("untouched", lambda: None),
                ("another card suspended", lambda: self._set(d, [other], "queue", -1)),
                ("buried instead of suspended", lambda: self._set(d, [p["target"]], "queue", -3)),
                ("flagged instead of suspended", lambda: self._set(d, [p["target"]], "flags", 1)),
                ("target plus another suspended", lambda: self._set(d, [p["target"], other], "queue", -1))]


class AnkiFixBack(_AnkiSeeded):
    """DIRTY INPUT: one seeded note carries another note's back; replace it exactly (note editor via browser)."""
    name = "anki_fix_back"

    def gen(self, rng):
        p = super().gen(rng)
        i = rng.randrange(len(p["notes"]))
        deck, f, b, _ = p["notes"][i]
        wrong = rng.choice([x[1] for x in ANKI_VOCAB[deck] if x[1] != b])
        p.update(target=f, right=b, wrong=wrong)
        p["notes"][i][2] = wrong
        return p

    def goal(self, p):
        return (f"In AnkiDroid, the note whose front is \"{p['target']}\" has the wrong back. "
                f"Change its back to \"{p['right']}\".")

    def want(self, s0, p):
        s0["notes"] = _anki_note_rows(s0, p["target"], lambda r: [r[0], f"{p['target']}\x1f{p['right']}", r[2]])
        return s0

    def _flds(self, d, front, flds):
        anki_edit(d, lambda c: c.execute("update notes set flds=?, sfld=? where id=?",
                                         (flds, flds.split("\x1f")[0], _a_nid(c, front))))

    def positive(self, d, p):
        self._flds(d, p["target"], f"{p['target']}\x1f{p['right']}")

    def negatives(self, d, p):
        other = next(n[1] for n in p["notes"] if n[1] != p["target"])
        return [("untouched", lambda: None),
                ("new back appended to the old", lambda: self._flds(d, p["target"], f"{p['target']}\x1f{p['wrong']} {p['right']}")),
                ("front changed instead", lambda: self._flds(d, p["target"], f"{p['right']}\x1f{p['wrong']}")),
                ("another note's back changed", lambda: self._flds(d, other, f"{other}\x1f{p['right']}"))]


class AnkiAnswerBack(_AnkiSeeded):
    """ANSWER: read the back of one card (browser search or deck study preview)."""
    name, answer, max_steps = "anki_answer_back", True, 20

    def gen(self, rng):
        p = super().gen(rng)
        deck, f, b, _ = rng.choice(p["notes"])
        p.update(deck=deck, target=f, back=b)
        return p

    def goal(self, p):
        return (f"In AnkiDroid, what is written on the back of the card \"{p['target']}\" in the \"{p['deck']}\" deck? "
                "Answer with the back text.")

    def answer_ok(self, p, answer):
        a, want = norm(answer), norm(p["back"])
        others = [norm(b) for _, f, b, _ in p["notes"] if f != p["target"] and norm(b) not in want]
        ok = bool(want) and want in a and not any(re.search(rf"\b{re.escape(o)}\b", a) for o in others)
        return ok, f"answer={answer!r} want={p['back']!r}"

    def positive(self, d, p):
        return p["back"]

    def negatives(self, d, p):
        other = next(b for _, f, b, _ in p["notes"] if f != p["target"] and norm(b) not in norm(p["back"]))
        return [("empty", lambda: ""), ("another card's back", lambda: other),
                ("the front instead", lambda: p["target"])]


# ================================================================ Simple Time Tracker
STT_ACTS = ["Work", "Reading", "Cooking", "Gaming", "Running", "Yoga", "Studying", "Commute", "Cleaning",
            "Music practice", "Meetings", "Email", "Gardening", "Drawing", "Dog walk"]
STT_CATS = {"Office": ["Work", "Meetings", "Email", "Commute"], "Health": ["Running", "Yoga", "Dog walk"],
            "Home": ["Cooking", "Cleaning", "Gardening"], "Hobbies": ["Reading", "Gaming", "Music practice", "Drawing"]}
STT_NEW_ACTS = ["Podcast", "Knitting", "Swimming", "Language lessons", "Photography", "Meditation", "Baking",
                "Volunteering", "Chess club", "Woodworking"]
STT_NEW_CATS = ["Leisure", "Learning", "Fitness", "Creative", "Family", "Errands"]
STT_COMMENTS = ["", "", "", "focus block", "chapter 4", "long session", "with Sam", "evening", "quick one"]


def stt_snap(d):
    types = {r[0]: r[1] for r in _sq(d, STT_DB, "select id, name from recordTypes")}
    cats = {r[0]: r[1] for r in _sq(d, STT_DB, "select id, name from categories")}

    def owner(i, kind):
        return (types if kind == "0" else cats).get(i, f"#{i}")
    s = {
        "types": sorted([r[0], r[1], r[2], r[3], r[4], r[5], r[6]] for r in _sq(
            d, STT_DB, "select name, color, icon, hidden, note, instant, instantDuration from recordTypes")),
        "categories": sorted([r[0], r[1], r[2]] for r in _sq(d, STT_DB, "select name, color, note from categories")),
        "type_cat": sorted([types.get(r[0], r[0]), cats.get(r[1], r[1])] for r in _sq(
            d, STT_DB, "select record_type_id, category_id from recordTypeCategory")),
        "records": sorted([types.get(r[0], r[0]), str(int(r[1]) // 60000), str(int(r[2]) // 60000), r[3] if len(r) > 3 else "",
                           r[4] if len(r) > 4 else ""] for r in _sq(
            d, STT_DB, "select type_id, time_started, time_ended, comment, tag_id from records")),
        "running": sorted([types.get(r[0], r[0]), str(int(r[1]) // 60000)] for r in _sq(
            d, STT_DB, "select id, time_started from runningRecords")),
        "goals": sorted([owner(r[0], r[1]), r[1], r[2], r[3], r[4], r[5], r[6] if r[2] == "1" else ""] for r in _sq(
            d, STT_DB, "select owner_id, owner_type, range, type, goalType, value, days_of_week from recordTypeGoals")),
    }
    other = ["recordTags", "recordToRecordTag", "recordTypeToTag", "recordTypeToDefaultTag", "activityFilters",
             "favouriteComments", "recordTypeToFavouriteComment", "complexRules", "recordShortcuts",
             "scheduledReminders", "activityReminderRules", "favouriteRecordFilters"]
    cnt = _sq(d, STT_DB, "select " + ", ".join(f"(select count(*) from {t})" for t in other))
    s["other_counts"] = dict(zip(other, cnt[0])) if cnt else {}
    return s


def _stt_type(name, color):
    return (f"insert into recordTypes(name,icon,color,color_int,end_color,end_color_int,gradient_angle,hidden,instant,"
            f"instantDuration,note) values({q(name)},'',{color},'',0,'',NULL,0,0,0,'')")


def _stt_rec(act, start_ms, end_ms, comment=""):
    return (f"insert into records(type_id,time_started,time_ended,comment,tag_id) values((select id from recordTypes "
            f"where name={q(act)}),{start_ms},{end_ms},{q(comment)},0)")


def _stt_tid(act):
    return f"(select id from recordTypes where name={q(act)})"


class _SttSeeded(_App):
    """15 activities in 4 categories, ~25 records over the last 6 days (none today)."""
    app, pkg, split = "Simple Time Tracker", STT, "train"

    def gen(self, rng):
        recs, used = [], set()
        for k in range(1, 7):  # k days ago
            t = 7 * 60 + rng.choice([0, 15, 30])
            for _ in range(rng.randint(3, 5)):
                act = rng.choice(STT_ACTS)
                dur = rng.choice([30, 45, 60, 75, 90, 120])
                if t + dur > 22 * 60:
                    break
                recs.append([act, k, t, t + dur, rng.choice(STT_COMMENTS)])
                t += dur + rng.choice([15, 30, 45, 60])
        return {"recs": recs}

    def seed_stmts(self, d, p):
        day0, off = _day0(d)
        p["_day0"], p["_off"] = day0, off
        st = [_stt_type(a, i % 16) for i, a in enumerate(STT_ACTS)]
        for i, (c, acts) in enumerate(STT_CATS.items()):
            st.append(f"insert into categories(name,color,color_int,note) values({q(c)},{(i * 4 + 2) % 16},'','')")
            st += [f"insert into recordTypeCategory(record_type_id,category_id) values({_stt_tid(a)},"
                   f"(select id from categories where name={q(c)}))" for a in acts]
        st += [_stt_rec(a, day0 - k * 86400000 + s * 60000, day0 - k * 86400000 + e * 60000, cm)
               for a, k, s, e, cm in p["recs"]]
        return st

    def seed(self, d, p, rng):
        d.app_db_write(STT, STT_DB, self.seed_stmts(d, p))

    def mins(self, p, k, m):  # epoch minute of "k days ago at m minutes after midnight"
        return str((p["_day0"] - k * 86400000) // 60000 + m)

    def write(self, d, stmts):
        d.app_db_write(STT, STT_DB, stmts)


class SttActivityCategory(_SttSeeded):
    """FORM + NESTED: new activity, and inside its editor a new category (own form) that it is then assigned to."""
    name = "stt_activity_category"

    def gen(self, rng):
        p = super().gen(rng)
        p.update(act=rng.choice(STT_NEW_ACTS), cat=rng.choice(STT_NEW_CATS))
        return p

    def goal(self, p):
        return (f"In Simple Time Tracker, create a new activity \"{p['act']}\" and put it in a new category "
                f"\"{p['cat']}\".")

    def want(self, s0, p):
        s0["types"].append([p["act"], ANY, ANY, "0", "", "0", "0"])
        s0["categories"].append([p["cat"], ANY, ""])
        s0["type_cat"].append([p["act"], p["cat"]])
        return s0

    def _make(self, d, act, cat, link_to=None):
        st = [_stt_type(act, 5)]
        if cat:
            st.append(f"insert into categories(name,color,color_int,note) values({q(cat)},9,'','')")
        if link_to:
            st.append(f"insert into recordTypeCategory(record_type_id,category_id) values({_stt_tid(act)},"
                      f"(select id from categories where name={q(link_to)}))")
        self.write(d, st)

    def positive(self, d, p):
        self._make(d, p["act"], p["cat"], p["cat"])

    def negatives(self, d, p):
        return [("untouched", lambda: None),
                ("category created but not assigned", lambda: self._make(d, p["act"], p["cat"])),
                ("put in an existing category", lambda: self._make(d, p["act"], None, "Hobbies")),
                ("activity name in lower case", lambda: self._make(d, p["act"].lower(), p["cat"], p["cat"]))]


class SttManualRecord(_SttSeeded):
    """FORM + PICKERS: a past record with date, start and end time pickers, activity picker and a comment."""
    name = "stt_manual_record"

    def gen(self, rng):
        p = super().gen(rng)
        s = rng.choice(range(8 * 60, 18 * 60, 15))
        p.update(act=rng.choice(STT_ACTS), k=rng.choice([1, 2]), s=s, e=s + rng.choice([45, 60, 90, 105, 150]),
                 comment=rng.choice(["report", "budget review", "lesson 7", "deep work", "planning", "client call"]))
        return p

    def seed(self, d, p, rng):
        super().seed(d, p, rng)
        p["day"] = _daylabel(p["_day0"], p["_off"], p["k"])

    def goal(self, p):
        when = "yesterday" if p["k"] == 1 else "the day before yesterday"
        return (f"In Simple Time Tracker, add a record for \"{p['act']}\" {when} ({p['day']}) from {hm(p['s'])} to "
                f"{hm(p['e'])} with the comment \"{p['comment']}\".")

    def want(self, s0, p):
        s0["records"].append([p["act"], self.mins(p, p["k"], p["s"]), self.mins(p, p["k"], p["e"]), p["comment"], "0"])
        return s0

    def _add(self, d, p, act=None, k=None, s=None, e=None, comment=None):
        k = p["k"] if k is None else k
        base = p["_day0"] - k * 86400000
        self.write(d, [_stt_rec(act or p["act"], base + (s or p["s"]) * 60000 + 27000, base + (e or p["e"]) * 60000 + 42000,
                                p["comment"] if comment is None else comment)])

    def positive(self, d, p):
        self._add(d, p)  # seconds kept from "now", as the app does: checked to the minute

    def negatives(self, d, p):
        other = next(a for a in STT_ACTS if a != p["act"])
        return [("untouched", lambda: None), ("today instead", lambda: self._add(d, p, k=0)),
                ("end time 30 min late", lambda: self._add(d, p, e=p["e"] + 30)),
                ("no comment", lambda: self._add(d, p, comment="")),
                ("wrong activity", lambda: self._add(d, p, act=other))]


class SttGoal(_SttSeeded):
    """NESTED + PICKERS: activity editor > More > Goal > Add > range list + duration keypad."""
    name = "stt_goal"

    def gen(self, rng):
        p = super().gen(rng)
        p.update(act=rng.choice(STT_ACTS), daily=rng.random() < 0.5, mins=rng.choice([30, 45, 60, 90, 120, 150, 180]))
        if not p["daily"]:
            p["mins"] *= rng.choice([2, 3])
        return p

    def _dur(self, m):
        return " ".join(x for x in [f"{m // 60} h" if m // 60 else "", f"{m % 60} min" if m % 60 else ""] if x)

    def goal(self, p):
        return (f"In Simple Time Tracker, give the activity \"{p['act']}\" a {'daily' if p['daily'] else 'weekly'} "
                f"duration goal of {self._dur(p['mins'])}.")

    def want(self, s0, p):  # owner_type 0 = activity; range 1 = day, 2 = week; type 0 = duration; goalType 0 = goal
        s0["goals"].append([p["act"], "0", "1" if p["daily"] else "2", "0", "0", str(p["mins"] * 60),
                            "1111111" if p["daily"] else ""])
        return s0

    def _goal(self, d, act, rng_, typ, val, days=None):
        days = days or ("1111111" if rng_ == 1 else "0000000")
        self.write(d, [f"insert into recordTypeGoals(owner_id,owner_type,range,type,goalType,value,days_of_week) "
                       f"values({_stt_tid(act)},0,{rng_},{typ},0,{val},'{days}')"])

    def positive(self, d, p):
        self._goal(d, p["act"], 1 if p["daily"] else 2, 0, p["mins"] * 60)

    def negatives(self, d, p):
        other = next(a for a in STT_ACTS if a != p["act"])
        r = 1 if p["daily"] else 2
        return [("untouched", lambda: None), ("wrong range", lambda: self._goal(d, p["act"], 3 - r, 0, p["mins"] * 60)),
                ("count goal instead of duration", lambda: self._goal(d, p["act"], r, 1, p["mins"])),
                ("wrong duration", lambda: self._goal(d, p["act"], r, 0, p["mins"] * 60 + 1800)),
                ("goal on another activity", lambda: self._goal(d, other, r, 0, p["mins"] * 60))]


class SttFixRecord(_SttSeeded):
    """SEEDED LIST (~25 records over 6 days): go to the right day, open the right record, change end time + comment.
    The same activity has records on other days (near misses)."""
    name = "stt_fix_record"

    def gen(self, rng):
        p = super().gen(rng)
        while True:
            i = rng.randrange(len(p["recs"]))
            act, k, s, e, _ = p["recs"][i]
            if k >= 2 and sum(r[0] == act for r in p["recs"]) >= 2:
                break
        p["recs"].append([act, 1 if k != 1 else 3, 20 * 60 + 30, 21 * 60 + 30, ""])  # same activity, another day
        new_e = e + rng.choice([15, 20, 25, 35, 40])
        p.update(target=i, new_e=new_e, comment=rng.choice(["client call", "first draft", "sprint review", "tidy up"]))
        return p

    def seed(self, d, p, rng):
        super().seed(d, p, rng)
        p["day"] = _daylabel(p["_day0"], p["_off"], p["recs"][p["target"]][1])

    def goal(self, p):
        act, k, s, e, _ = p["recs"][p["target"]]
        return (f"In Simple Time Tracker, the \"{act}\" record on {p['day']} that starts at {hm(s)} actually ended at "
                f"{hm(p['new_e'])}. Change its end time to {hm(p['new_e'])} and set its comment to \"{p['comment']}\".")

    def _row(self, p, i=None):
        act, k, s, e, cm = p["recs"][p["target"] if i is None else i]
        return [act, self.mins(p, k, s), self.mins(p, k, e), cm, "0"]

    def want(self, s0, p):
        old, done = self._row(p), []
        out = []
        for r in s0["records"]:
            if r == old and not done:
                done.append(1)
                out.append(r[:2] + [self.mins(p, p["recs"][p["target"]][1], p["new_e"]), p["comment"], "0"])
            else:
                out.append(r)
        s0["records"] = out
        return s0

    def _upd(self, d, p, i=None, s=None, e=None, comment=None):
        act, k, s0, e0, cm = p["recs"][p["target"] if i is None else i]
        base = p["_day0"] - k * 86400000
        sets = []
        if s is not None:
            sets.append(f"time_started={base + s * 60000}")
        if e is not None:
            sets.append(f"time_ended={base + e * 60000}")
        if comment is not None:
            sets.append(f"comment={q(comment)}")
        self.write(d, [f"update records set {', '.join(sets)} where id=(select id from records where type_id="
                       f"{_stt_tid(act)} and time_started={base + s0 * 60000} limit 1)"])

    def positive(self, d, p):
        self._upd(d, p, e=p["new_e"], comment=p["comment"])

    def negatives(self, d, p):
        act, k, s, e, _ = p["recs"][p["target"]]
        twin = len(p["recs"]) - 1  # the same activity on another day
        return [("untouched", lambda: None), ("comment only", lambda: self._upd(d, p, comment=p["comment"])),
                ("start moved instead of end", lambda: self._upd(d, p, s=s + p["new_e"] - e, e=p["new_e"], comment=p["comment"])),
                ("same activity, other day", lambda: self._upd(d, p, i=twin, e=21 * 60 + 30 + p["new_e"] - e, comment=p["comment"]))]


class SttAnswerTotal(_SttSeeded):
    """ANSWER: total tracked time of one activity on one past day (records list or statistics)."""
    name, answer, max_steps = "stt_answer_total", True, 20

    def gen(self, rng):
        p = super().gen(rng)
        act = rng.choice(STT_ACTS)
        p["recs"] = [r for r in p["recs"] if not (r[0] == act and r[1] in (1, 2))]
        durs = rng.sample([25, 35, 40, 50, 55, 65, 70, 80], 3)
        p["recs"] += [[act, 1, 6 * 60, 6 * 60 + durs[0], ""], [act, 1, 22 * 60, 22 * 60 + durs[1], "late"],
                      [act, 2, 6 * 60, 6 * 60 + durs[2], ""]]
        p.update(act=act, total=durs[0] + durs[1], other_day=durs[2])
        return p

    def seed(self, d, p, rng):
        super().seed(d, p, rng)
        p["day"] = _daylabel(p["_day0"], p["_off"], 1)

    def goal(self, p):
        return (f"In Simple Time Tracker, how much time in total did I track for \"{p['act']}\" yesterday "
                f"({p['day']})?")

    def answer_ok(self, p, answer):
        s = seconds_answer(answer)
        return s == p["total"] * 60, f"answer={answer!r} -> {s}s want {p['total'] * 60}s"

    def _fmt(self, m):
        return " ".join(x for x in [f"{m // 60} h" if m >= 60 else "", f"{m % 60} min" if m % 60 else ""] if x)

    def positive(self, d, p):
        return self._fmt(p["total"])

    def negatives(self, d, p):
        first = p["recs"][-3][3] - p["recs"][-3][2]
        return [("empty", lambda: ""), ("only the first record", lambda: self._fmt(first)),
                ("the day before instead", lambda: self._fmt(p["other_day"]))]


# ================================================================ MedTimer
MEDS = ["Ibuprofen", "Paracetamol", "Metformin", "Lisinopril", "Atorvastatin", "Omeprazole", "Amoxicillin",
        "Cetirizine", "Levothyroxine", "Vitamin D", "Magnesium", "Iron", "Folic acid", "Melatonin", "Probiotic",
        "Fish oil", "Zinc", "Loratadine"]
MED_NEW = ["Prednisone", "Simvastatin", "Losartan", "Gabapentin", "Sertraline", "Montelukast", "Allopurinol",
           "Furosemide"]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MED_REM_COLS = ("timeInMinutes, amount, days, consecutiveDays, pauseDays, active, instructions, cycleStartDay, "
                "periodStart, periodEnd, activeDaysOfMonth, linkedReminderId, intervalStart, variableAmount, "
                "automaticallyTaken, windowedInterval, outOfStockReminderType, expirationReminderType, "
                "notificationImportance, printf('%.2f', outOfStockThreshold)")


def _med_days(s):
    try:
        v = [bool(x) for x in json.loads(s)]
    except Exception:
        return s
    return "every" if len(v) == 7 and (all(v) or not any(v)) else "".join("1" if x else "0" for x in v)


def _med_refill(s):
    try:
        return ",".join(f"{float(x):g}" for x in json.loads(s or "[]"))
    except Exception:
        return s


def med_snap(d):
    meds = {r[0]: r[1] for r in _sq(d, MED_DB, "select medicineId, medicineName from Medicine")}
    s = {"meds": sorted([r[0], r[1], _med_refill(r[2]), r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10], r[11], r[12],
                         r[13], r[14]] for r in _sq(
        d, MED_DB, "select medicineName, printf('%.2f', amount), refillSizes, unit, notes, color, useColor, iconId, "
                   "notificationImportance, showNotificationAsAlarm, productionDate, expirationDate, cannotBeSkipped, "
                   "printf('%.2f', halfLifeHours), printf('%.2f', timeToPeakHours) from Medicine"))}
    rems = []
    for r in _sq(d, MED_DB, f"select medicineRelId, {MED_REM_COLS} from Reminder"):
        r = [meds.get(r[0], f"#{r[0]}")] + r[1:]
        r[3] = _med_days(r[3])
        r[11] = "all" if r[11] in ("0", "4294967295", "-1") else r[11]  # activeDaysOfMonth: 0 / all bits = every day
        rems.append(r)
    s["reminders"] = sorted(rems)
    # a reminder that fires during an attempt adds a RAISED event by itself; what the user does with it (taken,
    # skipped) is recorded
    s["events"] = sorted(_sq(d, MED_DB, "select medicineName, amount, status from ReminderEvent where status != 'RAISED'"))
    s["tags"] = sorted(_sq(d, MED_DB, "select name from Tag"))
    s["med_tags"] = sorted(_sq(d, MED_DB, "select m.medicineName, t.name from MedicineToTag x join Medicine m on "
                                          "m.medicineId=x.medicineId join Tag t on t.tagId=x.tagId"))
    return s


def _med_ins(name, amount=0.0, refill="[]", order=0):
    return ("insert into Medicine(medicineName,color,useColor,notificationImportance,iconId,amount,refillSizes,unit,"
            "sortOrder,notes,showNotificationAsAlarm,productionDate,expirationDate,cannotBeSkipped,halfLifeHours,"
            f"timeToPeakHours) values({q(name)},-12303292,0,3,0,{amount},{q(refill)},'',{order},'',0,0,0,0,0,0)")


def _med_rem(name, minutes, amount="1", day=20786, days="[false,false,false,false,false,false,false]", cons=1, pause=0):
    return ("insert into Reminder(medicineRelId,timeInMinutes,createdTimestamp,consecutiveDays,pauseDays,instructions,"
            "cycleStartDay,amount,days,active,periodStart,periodEnd,activeDaysOfMonth,linkedReminderId,intervalStart,"
            "intervalStartsFromProcessed,variableAmount,automaticallyTaken,intervalStartTimeOfDay,intervalEndTimeOfDay,"
            "windowedInterval,outOfStockThreshold,outOfStockReminderType,expirationReminderType,notificationImportance) "
            f"values((select medicineId from Medicine where medicineName={q(name)}),{minutes},1795800000,{cons},{pause},"
            f"'',{day},{q(amount)},{q(days)},1,0,0,0,0,0,0,0,0,480,1380,0,0.0,'OFF','OFF','SAME_AS_MEDICINE')")


def _med_new_rem_row(name, minutes, amount, days="every", cons="1", pause="0"):
    """A reminder as the app's 'Time based reminder' dialog creates it (cycleStartDay = creation day + 1: ANY)."""
    return [name, str(minutes), amount, days, cons, pause, "1", "", ANY, "0", "0", "all", "0", "0", "0", "0", "0", "OFF",
            "OFF", "SAME_AS_MEDICINE", "0.00"]


class _MedSeeded(_App):
    """15 medicines (stock 0-90, some with a refill size), most with one time-based reminder, a few with two."""
    app, pkg, split = "MedTimer", MED, "heldout_app"

    def gen(self, rng):
        names = rng.sample(MEDS, 15)
        meds = []
        for i, n in enumerate(names):
            rems = [[t, rng.choice(["1", "1", "2", "0.5"])] for t in sorted(rng.sample(
                [7 * 60, 7 * 60 + 30, 8 * 60, 12 * 60, 13 * 60, 18 * 60, 19 * 60 + 30, 21 * 60, 22 * 60], rng.choice([0, 1, 1, 1, 2])))]
            meds.append({"name": n, "stock": rng.choice([0, 12, 20, 28, 30, 45, 56, 60, 84, 90]),
                         "refill": rng.choice([0, 0, 30, 60, 90]), "rems": rems})
        return {"meds": meds}

    def seed_stmts(self, d, p):
        day0, off = _day0(d)
        day = day0 // 86400000
        p["_day"] = day
        now_min = (int(d.sh("date +%s").strip()) + off) % 86400 // 60
        for m in p["meds"]:  # no seeded reminder fires in the next 2.5 h (a notification mid-attempt)
            for r in m["rems"]:
                while (r[0] - now_min) % 1440 < 150:
                    r[0] = (r[0] + 30) % 1440
            if len(m["rems"]) == 2 and m["rems"][0][0] == m["rems"][1][0]:
                m["rems"] = m["rems"][:1]
            m["rems"].sort()
        st = []
        for i, m in enumerate(p["meds"]):
            st.append(_med_ins(m["name"], float(m["stock"]), f"[{float(m['refill'])}]" if m["refill"] else "[]", float(i)))
            st += [_med_rem(m["name"], t, a, day - 10) for t, a in m["rems"]]
        return st

    def seed(self, d, p, rng):
        d.app_db_write(MED, MED_DB, self.seed_stmts(d, p))

    def write(self, d, stmts):
        d.app_db_write(MED, MED_DB, stmts)

    def _pick(self, rng, p, with_rem):
        cands = [m for m in p["meds"] if (len(m["rems"]) == 1) == with_rem]
        if not cands:  # (almost never) make one
            m = p["meds"][0]
            m["rems"] = [[8 * 60, "1"]] if with_rem else []
            cands = [m]
        return rng.choice(cands)


class MedNewMedicine(_MedSeeded):
    """FORM + NESTED: name dialog, then the medicine's stock screen with two pre-filled number dialogs."""
    name = "med_new_medicine"

    def gen(self, rng):
        p = super().gen(rng)
        p.update(new=rng.choice(MED_NEW), stock=rng.choice([20, 28, 30, 45, 56, 60, 90, 100]),
                 refill=rng.choice([10, 14, 28, 30, 60]))
        return p

    def goal(self, p):
        return (f"In MedTimer, add a new medicine \"{p['new']}\" with {p['stock']} in stock and a refill amount of "
                f"{p['refill']}. Do not add a reminder.")

    def _row(self, name, stock, refill):
        return [name, f"{stock:.2f}", f"{float(refill):g}" if refill else "", "", "", ANY, "0", "0", "3", "0", "0", "0",
                "0", "0.00", "0.00"]

    def want(self, s0, p):
        s0["meds"].append(self._row(p["new"], p["stock"], p["refill"]))
        return s0

    def _add(self, d, name, stock, refill, rem=False):
        st = [_med_ins(name, float(stock), f"[{float(refill)}]" if refill else "[]", 0.0)]
        if rem:
            st.append(_med_rem(name, 8 * 60))
        self.write(d, st)

    def positive(self, d, p):
        self._add(d, p["new"], p["stock"], p["refill"])

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("no refill amount", lambda: self._add(d, p["new"], p["stock"], 0)),
                ("stock and refill swapped", lambda: self._add(d, p["new"], p["refill"], p["stock"])),
                ("name in lower case", lambda: self._add(d, p["new"].lower(), p["stock"], p["refill"])),
                ("with an unrequested reminder", lambda: self._add(d, p["new"], p["stock"], p["refill"], rem=True))]


class MedAddReminder(_MedSeeded):
    """SEEDED LIST (15 medicines, scroll) + PICKERS: dosage dialog and a clock-face time picker."""
    name = "med_add_reminder"

    def gen(self, rng):
        p = super().gen(rng)
        m = self._pick(rng, p, with_rem=False)
        p.update(target=m["name"], t=rng.choice([h * 60 + mm for h in range(13, 23) for mm in (0, 15, 30, 45)]),
                 dose=rng.choice(["2", "3", "0.5", "1.5"]))
        return p

    def goal(self, p):
        return (f"In MedTimer, add a daily time-based reminder for \"{p['target']}\" at {hm(p['t'])} with a dosage of "
                f"{p['dose']}.")

    def want(self, s0, p):
        s0["reminders"].append(_med_new_rem_row(p["target"], p["t"], p["dose"]))
        return s0

    def _add(self, d, p, name=None, t=None, dose=None, twice=False):
        st = [_med_rem(name or p["target"], p["t"] if t is None else t, dose or p["dose"], p["_day"] + 1)]
        self.write(d, st * (2 if twice else 1))

    def positive(self, d, p):
        self._add(d, p)

    def negatives(self, d, p):
        other = next(m["name"] for m in p["meds"] if m["name"] != p["target"])
        return [("untouched", lambda: None), ("12 hours off", lambda: self._add(d, p, t=p["t"] - 12 * 60)),
                ("wrong dosage", lambda: self._add(d, p, dose="1")),
                ("on another medicine", lambda: self._add(d, p, name=other)),
                ("added twice", lambda: self._add(d, p, twice=True))]


class _MedEditReminder(_MedSeeded):
    def gen(self, rng):
        p = super().gen(rng)
        m = self._pick(rng, p, with_rem=True)
        p.update(target=m["name"], t=m["rems"][0][0])
        return p

    def seed(self, d, p, rng):
        super().seed(d, p, rng)  # (seeding may move reminder times away from the device clock)
        p["t"] = next(m for m in p["meds"] if m["name"] == p["target"])["rems"][0][0]

    def _upd(self, d, p, sets, name=None):
        self.write(d, [f"update Reminder set {sets} where medicineRelId=(select medicineId from Medicine where "
                       f"medicineName={q(name or p['target'])})"])

    def _edit_target(self, s0, p, fn):
        s0["reminders"] = _replace_rows(s0["reminders"], lambda r: r[0] == p["target"], fn)
        return s0


class MedWeekdays(_MedEditReminder):
    """SEEDED LIST + NESTED: medicine > reminder > Advanced settings > Remind on weekdays (multi-choice list)."""
    name = "med_reminder_weekdays"

    def gen(self, rng):
        p = super().gen(rng)
        p["days"] = sorted(rng.sample(range(7), rng.choice([2, 3, 4, 5])))
        return p

    def goal(self, p):
        names = [WEEKDAYS[i] for i in p["days"]]
        return (f"In MedTimer, change the {hm(p['t'])} reminder of \"{p['target']}\" so that it only reminds on "
                f"{', '.join(names[:-1])} and {names[-1]}.")

    def _bits(self, days):
        return "".join("1" if i in days else "0" for i in range(7))

    def _json(self, days):
        return "[" + ",".join("true" if i in days else "false" for i in range(7)) + "]"

    def want(self, s0, p):
        return self._edit_target(s0, p, lambda r: r[:3] + [self._bits(p["days"])] + r[4:])

    def positive(self, d, p):
        self._upd(d, p, f"days={q(self._json(p['days']))}")

    def negatives(self, d, p):
        other = next(m["name"] for m in p["meds"] if m["name"] != p["target"] and m["rems"])
        return [("untouched", lambda: None), ("one day missing", lambda: self._upd(d, p, f"days={q(self._json(p['days'][:-1]))}")),
                ("one extra day", lambda: self._upd(d, p, f"days={q(self._json(p['days'] + [next(i for i in range(7) if i not in p['days'])]))}")),
                ("another medicine's reminder", lambda: self._upd(d, p, f"days={q(self._json(p['days']))}", other))]


class MedCyclic(_MedEditReminder):
    """SEEDED LIST + NESTED: medicine > reminder > Advanced settings > Cyclic reminder > two number dialogs."""
    name = "med_reminder_cyclic"

    def gen(self, rng):
        p = super().gen(rng)
        p.update(on=rng.choice([5, 7, 14, 21, 24, 28]), off=rng.choice([2, 3, 4, 7]))
        return p

    def goal(self, p):
        return (f"In MedTimer, make the reminder of \"{p['target']}\" cyclic: {p['on']} active days followed by "
                f"{p['off']} pause days.")

    def want(self, s0, p):  # the cycle start date is not part of the task: ANY
        return self._edit_target(s0, p, lambda r: r[:4] + [str(p["on"]), str(p["off"])] + r[6:8] + [ANY] + r[9:])

    def positive(self, d, p):
        self._upd(d, p, f"consecutiveDays={p['on']}, pauseDays={p['off']}")

    def negatives(self, d, p):
        other = next(m["name"] for m in p["meds"] if m["name"] != p["target"] and m["rems"])
        return [("untouched", lambda: None), ("on and off swapped", lambda: self._upd(d, p, f"consecutiveDays={p['off']}, pauseDays={p['on']}")),
                ("pause days not set", lambda: self._upd(d, p, f"consecutiveDays={p['on']}")),
                ("another medicine's reminder", lambda: self._upd(d, p, f"consecutiveDays={p['on']}, pauseDays={p['off']}", other)),
                ("reminder disabled too", lambda: self._upd(d, p, f"consecutiveDays={p['on']}, pauseDays={p['off']}, active=0"))]


class MedAnswerStock(_MedSeeded):
    """ANSWER: the remaining stock of one medicine (medicine > stock screen)."""
    name, answer, max_steps = "med_answer_stock", True, 20

    def gen(self, rng):
        p = super().gen(rng)
        stocks = rng.sample([14, 17, 23, 26, 31, 37, 42, 48, 53, 64, 71, 79, 86, 93, 99], 15)
        for m, s in zip(p["meds"], stocks):
            m["stock"] = s
        m = rng.choice(p["meds"])
        if not m["refill"]:
            m["refill"] = 30
        p["target"] = m["name"]
        return p

    def _m(self, p):
        return next(m for m in p["meds"] if m["name"] == p["target"])

    def goal(self, p):
        return f"In MedTimer, how much \"{p['target']}\" is left in stock?"

    def answer_ok(self, p, answer):
        return count_answer_ok(answer, self._m(p)["stock"]), f"answer={answer!r} want={self._m(p)['stock']}"

    def positive(self, d, p):
        return f"{self._m(p)['stock']} left"

    def negatives(self, d, p):
        other = next(m for m in p["meds"] if m["name"] != p["target"])
        return [("empty", lambda: ""), ("another medicine's stock", lambda: str(other["stock"])),
                ("the refill amount", lambda: str(self._m(p)["refill"]))]


# ================================================================ Cavity
CAV_WINES = [  # (region, name, appellation, color); ROSE avoided (enum name not checked)
    ("Bordeaux", "Les Fiefs", "Pauillac", "RED"), ("Bordeaux", "Clos du Marquis", "Saint-Julien", "RED"),
    ("Bordeaux", "Chateau Coutet", "Barsac", "SWEET"), ("Bordeaux", "Le Petit Haut", "Pessac-Leognan", "WHITE"),
    ("Burgundy", "Les Charmes", "Meursault", "WHITE"), ("Burgundy", "Clos Vougeot", "Vougeot", "RED"),
    ("Burgundy", "Les Preuses", "Chablis", "WHITE"), ("Burgundy", "Aux Malconsorts", "Vosne-Romanee", "RED"),
    ("Rioja", "Vina Tondonia", "Rioja Alta", "RED"), ("Rioja", "Monte Real", "Rioja", "RED"),
    ("Rioja", "Gran Bohedal", "Rioja Alavesa", "WHITE"), ("Tuscany", "Tignanello", "Toscana", "RED"),
    ("Tuscany", "Le Pergole", "Chianti Classico", "RED"), ("Tuscany", "Vernaccia Fiore", "San Gimignano", "WHITE"),
    ("Mosel", "Wehlener Sonnenuhr", "Mosel", "WHITE"), ("Mosel", "Bernkasteler Doctor", "Mosel", "SWEET"),
]
CAV_NEW = [("Douro", "Quinta do Vale", "Porto", "RED"), ("Alsace", "Clos Sainte Hune", "Alsace Grand Cru", "WHITE"),
           ("Loire", "Clos Rougeard", "Saumur-Champigny", "RED"), ("Piedmont", "Monprivato", "Barolo", "RED"),
           ("Sauternes", "Clos Haut-Peyraguey", "Sauternes", "SWEET"), ("Napa Valley", "Stags Leap", "Napa Valley", "RED"),
           ("Wachau", "Achleiten", "Wachau", "WHITE"), ("Mendoza", "Alta Vista", "Lujan de Cuyo", "RED")]
CAV_CUVEES = ["Grand Vin", "Vieilles Vignes", "Reserva", "Cuvee Prestige", "Selection", "Tradition"]
CAV_FRIENDS = ["Alice", "Bruno", "Chloe", "Daniel", "Emma", "Farid", "Grace", "Hugo"]
CAV_GRAPES = ["Merlot", "Cabernet Sauvignon", "Cabernet Franc", "Pinot Noir", "Chardonnay", "Tempranillo",
              "Sangiovese", "Riesling", "Syrah", "Grenache"]
CAV_SHOPS = ["Wine Shop", "La Cave", "Duty Free", "Supermarket", "Auction", "Online"]
CAV_SIZES = {"37.5 cl": "SLIM", "50 cl": "SMALL", "75 cl": "NORMAL", "1.5 L": "MAGNUM"}
COLOR_WORD = {"RED": "red", "WHITE": "white", "SWEET": "sweet"}


def cav_snap(d):
    grapes, hist, tags = {}, {}, {}
    for b, g, pc in _sq(d, CAV_DB, "select q.bottle_id, g.name, q.percentage from q_grape q join grape g on g.id=q.grape_id"):
        grapes.setdefault(b, []).append(f"{g}={pc}")
    fr = {}
    for h, f in _sq(d, CAV_DB, "select x.history_entry_id, f.name from friend_history_entry_xref x join friend f on "
                               "f.id=x.friend_id"):
        fr.setdefault(h, []).append(f)
    for r in _sq(d, CAV_DB, "select id, bottle_id, type, comment, ifnull(tasting_id,''), favorite from history_entry"):
        hist.setdefault(r[1], []).append(f"{r[2]}:{','.join(sorted(fr.get(r[0], [])))}:{r[3]}:{r[4]}:{r[5]}")
    for b, t in _sq(d, CAV_DB, "select x.bottle_id, t.name from tag_bottle_xref x join tag t on t.id=x.tag_id"):
        tags.setdefault(b, []).append(t)
    bottles = []
    for r in _sq(d, CAV_DB, "select b.id, w.name, b.vintage, ifnull(b.apogee,''), b.is_favorite, printf('%.2f', b.price), "
                            "b.currency, b.other_info, b.buy_location, b.buy_date/86400000, b.tasting_taste_comment, "
                            "b.bottle_size, b.pdf_path, b.storage_location, case when b.alcohol is null then '' else "
                            "printf('%.1f', b.alcohol) end, b.consumed, ifnull(b.tasting_id,'') from bottle b join wine w on "
                            "w.id=b.wine_id"):
        bid = r[0]
        bottles.append(r[1:] + ["|".join(sorted(grapes.get(bid, []))), "|".join(sorted(hist.get(bid, []))),
                                "|".join(sorted(tags.get(bid, [])))])
    return {
        "county": sorted(_sq(d, CAV_DB, "select name from county")),
        "wine": sorted(_sq(d, CAV_DB, "select w.name, w.naming, w.color, w.cuvee, w.is_organic, c.name, w.hidden, "
                                      "w.img_path from wine w join county c on c.id=w.county_id")),
        "bottle": sorted(bottles),
        "grape": sorted(_sq(d, CAV_DB, "select name from grape")),
        "friend": sorted(_sq(d, CAV_DB, "select name from friend")),
        "tag": sorted(_sq(d, CAV_DB, "select name from tag")),
        "counts": dict(zip(["review", "f_review", "tasting", "tasting_action", "orphan_history"], (_sq(
            d, CAV_DB, "select (select count(*) from review), (select count(*) from f_review), (select count(*) from "
                       "tasting), (select count(*) from tasting_action), (select count(*) from history_entry where "
                       "bottle_id not in (select id from bottle))") or [[]])[0])),
    }


def _cav_wid(name):
    return f"(select id from wine where name={q(name)})"


def _cav_bottle(wine, vintage, price, shop="", size="NORMAL", apogee=None, day_ms=0, consumed=0, grapes=(), hist=True):
    """SQL for one bottle as the add-bottle pager stores it: bottle row, q_grape rows, a type-1 ('added') history row."""
    st = [("insert into bottle(wine_id,vintage,apogee,is_favorite,price,currency,other_info,buy_location,buy_date,"
           "tasting_taste_comment,bottle_size,pdf_path,storage_location,alcohol,consumed,tasting_id) values("
           f"{_cav_wid(wine)},{vintage},{apogee if apogee else vintage + 10},0,{price},'€','',{q(shop)},{day_ms},'',"
           f"{q(size)},'','',NULL,{consumed},NULL)")]
    st += [f"insert into q_grape(bottle_id,grape_id,percentage) values((select max(id) from bottle),(select id from grape "
           f"where name={q(g)}),{pc})" for g, pc in grapes]
    if hist:
        st.append(f"insert into history_entry(date,bottle_id,tasting_id,comment,type,favorite) values({day_ms},"
                  "(select max(id) from bottle),NULL,'',1,0)")
    return st


def _cav_bottle_row(wine, vintage, price, shop="", size="NORMAL", apogee=ANY, buy_day=ANY, grapes="", consumed="0",
                    hist="1::::0"):
    return [wine, str(vintage), apogee if apogee == ANY else str(apogee), "0", f"{price:.2f}", "€", "", shop, buy_day,
            "", size, "", "", "", consumed, "", grapes, hist, ""]


class _CavSeeded(_App):
    """16 wines in 5 regions, 1-3 bottles each (distinct vintages per wine), 8 grapes, 6 friends."""
    app, pkg, split = "Cavity", CAV, "heldout_app"

    def gen(self, rng):
        bottles = []
        for _, w, _, _ in CAV_WINES:
            for v in sorted(rng.sample(range(2008, 2021), rng.choice([1, 1, 2, 2, 3]))):
                bottles.append([w, v, rng.choice([12, 15.5, 18, 22, 24.9, 29, 35, 42, 55, 68]), rng.choice(CAV_SHOPS)])
        return {"bottles": bottles, "friends": rng.sample(CAV_FRIENDS, 6)}

    def seed_stmts(self, d, p):
        day = _day0(d)[0] - 40 * 86400000
        p["_buy"] = str(day // 86400000)
        st = [f"insert into county(name,pref_order) values({q(r)},{i})"
              for i, r in enumerate(dict.fromkeys(w[0] for w in CAV_WINES))]
        st += [f"insert into wine(name,naming,color,cuvee,is_organic,img_path,county_id,hidden) values({q(n)},{q(a)},"
               f"{q(c)},'',0,'',(select id from county where name={q(r)}),0)" for r, n, a, c in CAV_WINES]
        st += [f"insert into grape(name) values({q(g)})" for g in CAV_GRAPES[:8]]
        st += [f"insert into friend(name,img_path) values({q(f)},'')" for f in p["friends"]]
        for w, v, pr, shop in p["bottles"]:
            st += _cav_bottle(w, v, pr, shop, day_ms=day)
        return st

    def seed(self, d, p, rng):
        d.app_db_write(CAV, CAV_DB, self.seed_stmts(d, p))

    def write(self, d, stmts):
        d.app_db_write(CAV, CAV_DB, stmts)


class CavityAddWine(_CavSeeded):
    """FORM: new region dialog + wine form (name, appellation, cuvée, colour radio, organic checkbox)."""
    name = "cavity_add_wine"

    def gen(self, rng):
        p = super().gen(rng)
        r, n, a, c = rng.choice(CAV_NEW)
        p.update(region=r, wine=n, naming=a, color=c, cuvee=rng.choice(CAV_CUVEES), organic=rng.random() < 0.5)
        return p

    def goal(self, p):
        org = " Mark it as organic." if p["organic"] else ""
        return (f"In Cavity, add a {COLOR_WORD[p['color']]} wine \"{p['wine']}\" with appellation \"{p['naming']}\" and "
                f"cuvée \"{p['cuvee']}\", in a new region \"{p['region']}\".{org}")

    def want(self, s0, p):
        s0["county"].append([p["region"]])
        s0["wine"].append([p["wine"], p["naming"], p["color"], p["cuvee"], "1" if p["organic"] else "0", p["region"], "0", ""])
        return s0

    def _add(self, d, p, region=None, color=None, organic=None, cuvee=None, new_region=True):
        region = region or p["region"]
        st = [f"insert into county(name,pref_order) values({q(region)},9)"] if new_region else []
        st.append(f"insert into wine(name,naming,color,cuvee,is_organic,img_path,county_id,hidden) values({q(p['wine'])},"
                  f"{q(p['naming'])},{q(color or p['color'])},{q(p['cuvee'] if cuvee is None else cuvee)},"
                  f"{int(p['organic'] if organic is None else organic)},'',(select id from county where name={q(region)}),0)")
        self.write(d, st)

    def positive(self, d, p):
        self._add(d, p)

    def negatives(self, d, p):
        wrong_color = "WHITE" if p["color"] == "RED" else "RED"
        return [("untouched", lambda: None), ("put in an existing region", lambda: self._add(d, p, "Rioja", new_region=False)),
                ("wrong colour", lambda: self._add(d, p, color=wrong_color)),
                ("organic flag wrong", lambda: self._add(d, p, organic=not p["organic"])),
                ("cuvée missing", lambda: self._add(d, p, cuvee=""))]


class CavityAddBottles(_CavSeeded):
    """SEEDED LIST (16 wines, region tabs) + 4-PAGE PAGER: vintage number picker, count, price, shop, bottle size."""
    name = "cavity_add_bottles"

    def gen(self, rng):
        p = super().gen(rng)
        w = rng.choice(CAV_WINES)[1]
        have = {b[1] for b in p["bottles"] if b[0] == w}
        p.update(wine=w, vintage=rng.choice([v for v in range(2016, 2021) if v not in have]), n=rng.choice([2, 3, 4]),
                 price=rng.choice([14.5, 19.9, 26, 31.5, 38, 45]), shop=rng.choice(CAV_SHOPS),
                 size=rng.choice(["37.5 cl", "50 cl", "1.5 L"]))
        return p

    def goal(self, p):
        return (f"In Cavity, add {p['n']} bottles of \"{p['wine']}\", vintage {p['vintage']}, size {p['size']}, bought at "
                f"\"{p['shop']}\" for {p['price']:g} € each.")

    def want(self, s0, p):
        s0["bottle"] += [_cav_bottle_row(p["wine"], p["vintage"], p["price"], p["shop"], CAV_SIZES[p["size"]])] * p["n"]
        return s0

    def _add(self, d, p, n=None, vintage=None, price=None, size=None):
        st = []
        for _ in range(p["n"] if n is None else n):
            st += _cav_bottle(p["wine"], vintage or p["vintage"], price or p["price"], p["shop"],
                              CAV_SIZES[size or p["size"]], day_ms=int(d.epoch()) * 1000)
        self.write(d, st)

    def positive(self, d, p):
        self._add(d, p)

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("one bottle too few", lambda: self._add(d, p, n=p["n"] - 1)),
                ("wrong vintage", lambda: self._add(d, p, vintage=p["vintage"] - 1)),
                ("default size left", lambda: self._add(d, p, size="75 cl")),
                ("wrong price", lambda: self._add(d, p, price=p["price"] + 1))]


class CavityGiveBottle(_CavSeeded):
    """SEEDED LIST + NESTED: wine > vintage chip > GIVE > friend picker (search) > submit."""
    name = "cavity_give_bottle"

    def gen(self, rng):
        p = super().gen(rng)
        multi = [w for w in {b[0] for b in p["bottles"]} if sum(b[0] == w for b in p["bottles"]) >= 2]
        w = rng.choice(sorted(multi))
        v = rng.choice([b[1] for b in p["bottles"] if b[0] == w])
        p.update(wine=w, vintage=v, friend=rng.choice(p["friends"]))
        return p

    def goal(self, p):
        return f"In Cavity, give my {p['vintage']} bottle of \"{p['wine']}\" to my friend \"{p['friend']}\"."

    def want(self, s0, p):
        s0["bottle"] = _replace_rows(s0["bottle"], lambda r: r[0] == p["wine"] and r[1] == str(p["vintage"]),
                                     lambda r: r[:14] + ["1"] + r[15:17] + [
                                         "|".join(sorted(r[17].split("|") + [f"2:{p['friend']}:::0"]))] + r[18:])
        return s0

    def _give(self, d, p, vintage=None, friend=None, typ=2):
        vintage = vintage or p["vintage"]
        bid = f"(select id from bottle where wine_id={_cav_wid(p['wine'])} and vintage={vintage})"
        self.write(d, [f"update bottle set consumed=1 where id={bid}",
                       f"insert into history_entry(date,bottle_id,tasting_id,comment,type,favorite) values("
                       f"{int(d.epoch()) * 1000},{bid},NULL,'',{typ},0)",
                       "insert into friend_history_entry_xref(history_entry_id,friend_id) values((select max(id) from "
                       f"history_entry),(select id from friend where name={q(friend or p['friend'])}))"])

    def positive(self, d, p):
        self._give(d, p)

    def negatives(self, d, p):
        other_v = next(b[1] for b in p["bottles"] if b[0] == p["wine"] and b[1] != p["vintage"])
        other_f = next(f for f in p["friends"] if f != p["friend"])
        return [("untouched", lambda: None), ("other vintage given", lambda: self._give(d, p, vintage=other_v)),
                ("given to another friend", lambda: self._give(d, p, friend=other_f)),
                ("drunk with the friend instead of given", lambda: self._give(d, p, typ=0))]


class CavityAnswerPrice(_CavSeeded):
    """ANSWER: price of one bottle (region tab > wine > vintage chip > details)."""
    name, answer, max_steps = "cavity_answer_price", True, 20

    def gen(self, rng):
        p = super().gen(rng)
        multi = sorted({b[0] for b in p["bottles"] if sum(x[0] == b[0] for x in p["bottles"]) >= 2})
        w = rng.choice(multi)
        own = [b for b in p["bottles"] if b[0] == w]
        prices = rng.sample([16.5, 19, 23.9, 27, 33.5, 39, 47.5, 58], len(own))
        for b, pr in zip(own, prices):
            b[2] = pr
        t = rng.choice(own)
        p.update(wine=w, vintage=t[1], price=t[2], others=[b[2] for b in own if b is not t])
        return p

    def goal(self, p):
        return f"In Cavity, how much did I pay for my {p['vintage']} bottle of \"{p['wine']}\"?"

    def answer_ok(self, p, answer):
        ns = numbers(answer)
        ok = any(abs(x - p["price"]) < 0.005 for x in ns) and all(
            abs(x - p["price"]) < 0.005 or abs(x - p["vintage"]) < 0.5 for x in ns)
        return ok, f"answer={answer!r} want={p['price']}"

    def positive(self, d, p):
        return f"{p['price']:g} €"

    def negatives(self, d, p):
        return [("empty", lambda: ""), ("another vintage's price", lambda: f"{p['others'][0]:g} €"),
                ("two prices", lambda: f"{p['price']:g} or {p['others'][0]:g} €")]


class CavityBottleGrapes(_CavSeeded):
    """PAGER + SLIDERS: one bottle with two seeded grape varieties at given percentages (the sliders share 100 %)."""
    name = "cavity_bottle_grapes"

    def gen(self, rng):
        p = super().gen(rng)
        w = rng.choice([x for x in CAV_WINES if x[3] == "RED"])[1]
        have = {b[1] for b in p["bottles"] if b[0] == w}
        g1, g2 = rng.sample(["Merlot", "Cabernet Sauvignon", "Cabernet Franc", "Syrah", "Tempranillo", "Sangiovese"], 2)
        a = rng.choice([55, 60, 65, 70, 75, 80, 85])
        p.update(wine=w, vintage=rng.choice([v for v in range(2017, 2022) if v not in have]), g1=g1, g2=g2, a=a,
                 price=rng.choice([18, 21, 27, 32]))
        return p

    def goal(self, p):
        return (f"In Cavity, add one bottle of \"{p['wine']}\", vintage {p['vintage']}, price {p['price']} €, made of "
                f"{p['a']}% {p['g1']} and {100 - p['a']}% {p['g2']}.")

    def seed_stmts(self, d, p):
        st = super().seed_stmts(d, p)
        return st + [f"insert or ignore into grape(name) values({q(g)})" for g in (p["g1"], p["g2"])]

    def want(self, s0, p):
        g = "|".join(sorted([f"{p['g1']}={p['a']}", f"{p['g2']}={100 - p['a']}"]))
        s0["bottle"].append(_cav_bottle_row(p["wine"], p["vintage"], p["price"], grapes=g))
        return s0

    def _add(self, d, p, grapes):
        self.write(d, _cav_bottle(p["wine"], p["vintage"], p["price"], "", day_ms=int(d.epoch()) * 1000, grapes=grapes))

    def positive(self, d, p):
        self._add(d, p, [(p["g1"], p["a"]), (p["g2"], 100 - p["a"])])

    def negatives(self, d, p):
        return [("untouched", lambda: None), ("percentages swapped", lambda: self._add(d, p, [(p["g1"], 100 - p["a"]), (p["g2"], p["a"])])),
                ("second grape missing", lambda: self._add(d, p, [(p["g1"], 100)])),
                ("off by one slider step", lambda: self._add(d, p, [(p["g1"], p["a"] - 5), (p["g2"], 105 - p["a"])]))]


# ================================================================ registry
SNAP = {ANKI: anki_snap, STT: stt_snap, MED: med_snap, CAV: cav_snap}

APPS2_TEMPLATES = [c() for c in [
    AnkiSubdeckNote, AnkiTagDeck, AnkiSuspendCard, AnkiFixBack, AnkiAnswerBack,
    SttActivityCategory, SttManualRecord, SttGoal, SttFixRecord, SttAnswerTotal,
    MedNewMedicine, MedAddReminder, MedWeekdays, MedCyclic, MedAnswerStock,
    CavityAddWine, CavityAddBottles, CavityGiveBottle, CavityAnswerPrice, CavityBottleGrapes]]
APPS2_BY_NAME = {t.name: t for t in APPS2_TEMPLATES}

# tasks.SPEC format {name: (touches, expect)}: these templates change nothing that tasks.state() records (settings,
# alarms, contacts, call log, Habits, NotallyX, Catima, openScale, Downloads), so every touch set is empty and
# full_check's exact layer requires all of that to stay unchanged. The apps' own tables are checked exactly by each
# template's check (snapshot in p["_a0"] vs. want).
APPS2_SPEC = {t.name: (set(), None) for t in APPS2_TEMPLATES}
for _t in APPS2_TEMPLATES:
    _t.touches = set(APPS2_SPEC[_t.name][0])
