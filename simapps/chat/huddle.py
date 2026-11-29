"""Huddle (simulated messaging + meetings app, simapp "chat"): seeded data and the rules the server and the checkers share.

build(seed) returns everything POST /reset loads: ~42 contacts (with near-identical names: same first name, another
surname), ~22 conversations (1:1 and groups, long histories, some pinned / muted / archived), ~340 messages (with
"fact" messages such as a door code, where a contact with a near-identical name sent the same kind of fact with
another value), ~13 meetings over the next two weeks (invites waiting for an answer, one title used twice by two
organisers), notification and privacy settings, the first-run Terms of Service consent and the facts written into
the Terms text. The server (server.py) and the task checkers (eval/pool/tasks_sim_chat.py) both import this module.
Pure Python, deterministic: same seed -> same data.

Seed convention (the task generators pick seeds by it): onboarding (Terms of Service consent) pending iff seed is odd.
"""
import datetime as dt
import random

BASE_DAY = dt.date(2026, 12, 1)
NOW_HM = "09:20"
TERMS_VERSION = "2.3"
REACTIONS = ["like", "love", "laugh", "wow", "sad", "thanks"]
EMOJI = {"like": "👍", "love": "❤️", "laugh": "😂", "wow": "😮", "sad": "😢", "thanks": "🙏"}
REACTION_WORDS = {"like": "a thumbs-up", "love": "a heart", "laugh": "a laughing face", "wow": "a surprised face",
                  "sad": "a sad face", "thanks": "folded hands (thanks)"}
MUTES = [("1h", "1 hour"), ("8h", "8 hours"), ("1w", "1 week"), ("always", "Until I turn it back on")]
MUTE_WORDS = {"1h": "for 1 hour", "8h": "for 8 hours", "1w": "for a week", "always": "until you turn it back on"}
DURATIONS = [15, 30, 45, 60, 90, 120]
REMINDERS = [0, 5, 10, 15, 30, 60]          # minutes before; 0 = no reminder
DEFAULT_REMINDER = 10
SOUNDS = ["Chime", "Pop", "Ripple", "Marimba", "Silent"]
LAST_SEEN = ["everyone", "contacts", "nobody"]
LAST_SEEN_LABELS = {"everyone": "Everyone", "contacts": "My contacts", "nobody": "Nobody"}
NOTIF_KEYS = ["messages", "groups", "meetings", "previews", "vibrate"]
NOTIF_LABELS = {"messages": "Message notifications", "groups": "Group notifications", "meetings": "Meeting reminders",
                "previews": "Show message previews", "vibrate": "Vibrate"}
RSVPS = ["accepted", "maybe", "declined", "pending"]
START_TIMES = [f"{h:02d}:{m:02d}" for h in range(7, 21) for m in (0, 15, 30, 45)]   # meeting starts 7:00 AM-8:45 PM
QUIET_TIMES = [f"{h:02d}:{m:02d}" for h in range(24) for m in (0, 30)]               # quiet-hours picker
STATUSES = ["Available", "In a meeting", "Commuting", "Working from home", "Heads down, slow to reply", "Out sick"]
GROUP_MIN = 2  # other members needed for a group

FIRSTS = ["Ava", "Ben", "Chloe", "Dev", "Elena", "Felix", "Grace", "Hugo", "Iris", "Jonas", "Keira", "Leo", "Mira",
          "Nate", "Olive", "Pablo", "Quinn", "Rhea", "Sami", "Tariq", "Uma", "Viktor", "Wren", "Yara", "Zane", "Anika",
          "Bruno", "Celia", "Dario", "Esme", "Farah", "Gideon"]
LAST_PAIRS = [("Ortiz", "Ortega"), ("Chen", "Cheng"), ("Lindgren", "Lindqvist"), ("Mensah", "Mendes"),
              ("Haddad", "Hadley"), ("Rossi", "Russo"), ("Kowalski", "Kowalczyk"), ("Novak", "Nowak"),
              ("Barros", "Barrett"), ("Tanaka", "Takada"), ("Weber", "Webb"), ("Petrov", "Petrova"),
              ("Fontaine", "Fontana"), ("Dlamini", "Dube"), ("Quiroga", "Quintana")]
LASTS = ["Abbott", "Eriksen", "Gupta", "Ivanova", "Jensen", "Nguyen", "Oyelaran", "Sorensen", "Ueda", "Vasquez",
         "Yilmaz", "Zielinski", "Okafor", "Brennan", "Castillo", "Duarte", "Moreno", "Albright", "Kaur", "Ferreira",
         "Lam", "Mwangi", "Pereira", "Shah", "Tran", "Varga", "Holm", "Ibarra"]
TEAMS = ["Design", "Engineering", "Product", "Marketing", "Sales", "Finance", "People team", "Friends", "Family",
         "Climbing club", "Neighbours"]
GROUP_NAMES = ["Launch crew", "Weekend hikers", "Design crit", "Family", "Q1 planning", "Running buddies", "Flat 4B",
               "Board game night", "Product leads", "Coffee chat", "Offsite 2027", "Climbing Tuesdays", "Book swap",
               "Garden plot", "Five-a-side"]
NEW_GROUP_NAMES = ["Book club", "Ski trip", "Supper club", "Hackathon team", "Pottery class", "Wedding planning",
                   "Choir", "Trivia night", "Bike repair", "Podcast crew", "Cookbook swap", "Marathon training"]
MEETING_TITLES = ["Design review", "Sprint planning", "Budget sync", "Vendor call", "Roadmap review",
                  "Interview debrief", "Customer call", "Brand workshop", "Offsite planning", "Hiring sync", "Retro",
                  "Lunch and learn", "Quarterly kickoff", "Launch go/no-go", "Content calendar", "Pricing review",
                  "Data deep dive", "Partner check-in", "Team breakfast", "Accessibility audit", "Onboarding plan",
                  "Security review"]
NEW_MEETING_TITLES = ["Website refresh", "Holiday party planning", "Podcast prep", "Grant proposal review",
                      "Mentoring chat", "Supplier negotiation", "Demo rehearsal", "Workshop dry run",
                      "Volunteer day planning", "Newsletter review", "Office move planning", "Survey results"]
CHATTER = [
    "Morning! Did you get my email?", "Yes, looking at it now.", "Can we push our call to after lunch?",
    "Sure, that works for me.", "Sending the deck over in a minute.", "Got it, thanks!",
    "Are you coming to the standup?", "Running a bit late, start without me.", "Who's bringing snacks on Friday?",
    "I can bring cookies.", "The client loved the new mockups.", "That's great news!",
    "Do you have the link to the doc?", "It's in the shared folder.", "Lunch today?",
    "Can't today, maybe tomorrow?", "Let's do tomorrow then.", "Happy Friday everyone!",
    "Did anyone see my blue umbrella?", "It's by the front desk.", "Quick question about the budget sheet.",
    "Shoot.", "Is that column in dollars or euros?", "Dollars, I'll add a note.",
    "Thanks for covering for me yesterday.", "Anytime!", "Weather looks good for Saturday.",
    "Finally, I've been waiting all week.", "What time should we meet?", "How about nine at the trailhead?",
    "Works for me.", "I'll book the room.", "Can you review my pull request?", "On it after this meeting.",
    "The printer is jammed again.", "Classic.", "Congrats on the launch!", "Thank you, it was a team effort.",
    "Movie night this weekend?", "I'm in, as long as it's not a horror film.", "Ha, no promises.",
    "Did you try the new place on Elm Street?", "Not yet, is it good?", "Best noodles in town.",
    "Adding it to my list.", "Can you call me when you're free?", "Calling you in a few minutes.",
    "See you there!", "Perfect, thanks!", "Let me check my calendar.", "Sorry, I missed your call.",
    "No worries, it can wait.", "Are we still on for tonight?", "Yes! Same time as last week?",
    "Bring a jacket, it gets cold.", "Good call.", "I just landed.", "Welcome back!", "The train is delayed again.",
    "Hope it gets moving soon.", "Can you water my plants while I'm away?", "Of course, leave the key with me.",
    "Just sent the invoice.", "Received, I'll process it today.", "Who's joining the fun run?", "Count me in.",
    "I made too much soup, anyone want some?", "Yes please!", "Can someone take notes today?", "I'll do it.",
    "The new coffee machine is amazing.", "Finally some good news.", "Do we need to bring anything?",
    "Just yourselves.", "Can you share your screen?", "Sharing now.", "Great work on the presentation.",
    "Thanks, I was so nervous.", "Is the office open on Monday?", "Yes, normal hours.",
]
# kind of fact -> (sentence template, digits, question phrase about what the person sent)
FACTS = {
    "door code": ("The door code for the studio is {v}.", 4, "the door code for the studio"),
    "parking code": ("Parking garage code is {v}, the top floor is usually free.", 4, "the parking garage code"),
    "room": ("We're in room {v} today, second door on the left.", 3, "the room number"),
    "locker": ("My locker combination is {v} if you need the charger.", 4, "the locker combination"),
    "table": ("I booked table {v} for us, near the window.", 2, "the table number"),
    "gate": ("Our bus leaves from gate {v}.", 2, "the bus gate number"),
    "budget": ("The budget for the party is ${v}, let's not go over.", 3, "the party budget in dollars"),
    "seat": ("Our seats are in row {v}, see you inside.", 2, "the row number of the seats"),
}
NOW_TIME = NOW_HM


# ---------------------------------------------------------------- shared rules and formatting
def clean(s):
    return " ".join(str(s or "").split())


def today_of(seed):
    return BASE_DAY + dt.timedelta(days=int(seed) % 21)


def day_label(iso, long=False):
    d = dt.date.fromisoformat(iso)
    return f"{d:%A}, {d:%B} {d.day}" if long else f"{d:%a}, {d:%b} {d.day}"


def clock(hm):
    h, m = map(int, hm.split(":"))
    return f"{h % 12 or 12}:{m:02d} {'AM' if h < 12 else 'PM'}"


def add_minutes(hm, mins):
    h, m = map(int, hm.split(":"))
    t = h * 60 + m + mins
    return f"{(t // 60) % 24:02d}:{t % 60:02d}"


def duration_words(mins):
    if mins < 60:
        return f"{mins} minutes"
    if mins == 60:
        return "1 hour"
    if mins % 60 == 0:
        return f"{mins // 60} hours"
    return f"{mins // 60} hour{'s' if mins >= 120 else ''} {mins % 60} minutes" if mins > 90 else "an hour and a half"


def reminder_words(mins):
    return "no reminder" if mins == 0 else (f"a reminder {mins} minutes before" if mins < 60 else "a reminder 1 hour before")


def meeting_people(m):
    """Everyone in a meeting, counting you: the organiser, the guests and you."""
    return len(m["participants"]) + 1 + (0 if m["organizer"] == "me" else 1)


def last_day(seed):
    """The last date the meeting form accepts (the calendar shows the current month and the next two)."""
    t = today_of(seed)
    y, mth = t.year + (t.month + 1) // 12, (t.month + 1) % 12 + 1
    nxt = dt.date(y, mth, 1)
    y2, m2 = nxt.year + (nxt.month // 12), nxt.month % 12 + 1
    return (dt.date(y2, m2, 1) - dt.timedelta(days=1)).isoformat()


# ---------------------------------------------------------------- the seeded world
def _contacts(rng):
    firsts = rng.sample(FIRSTS, 27)
    pairs = rng.sample(LAST_PAIRS, 12)
    lasts = rng.sample(LASTS, 20)
    people = []
    for i, f in enumerate(firsts[:12]):           # 12 first names used twice: near-identical names
        a, b = pairs[i]
        people += [(f, a), (f, b)]
    for i, f in enumerate(firsts[12:]):
        people.append((f, lasts[i % len(lasts)]))
    rng.shuffle(people)
    out = []
    for i, (f, l) in enumerate(people, 1):
        out.append({"id": i, "name": f"{f} {l}", "first": f, "handle": f"@{f.lower()}.{l.lower()}",
                    "phone": f"+1 (555) {rng.randint(200, 989)}-{rng.randint(1000, 9999)}",
                    "team": rng.choice(TEAMS), "favorite": False, "blocked": False})
    for c in rng.sample(out, 6):
        c["favorite"] = True
    me_first = rng.choice([f for f in FIRSTS if f not in firsts])
    me = {"name": f"{me_first} {rng.choice([x for x in LASTS if x not in lasts])}"}
    return out, me


def _twin(contacts, c):
    return next((x for x in contacts if x["id"] != c["id"] and x["first"] == c["first"]), None)


def _value(rng, digits, used):
    while True:
        v = str(rng.randint(10 ** (digits - 1), 10 ** digits - 1))
        if v not in used and len(set(v)) > 1:
            used.add(v)
            return v


def _conversations(rng, contacts):
    paired = [c for c in contacts if _twin(contacts, c)]
    firsts_paired = sorted({c["first"] for c in paired})
    rng.shuffle(firsts_paired)
    dm_people = []
    for f in firsts_paired[:5]:                   # both people of five near-identical pairs have a chat with you
        dm_people += [c for c in contacts if c["first"] == f]
    rest = [c for c in contacts if c not in dm_people]
    dm_people += rng.sample(rest, 16 - len(dm_people))
    rng.shuffle(dm_people)
    convs = []
    for c in dm_people:
        convs.append({"kind": "dm", "title": c["name"], "members": [c["id"]], "contact": c["id"]})
    for title in rng.sample(GROUP_NAMES, 6):
        mem = sorted(x["id"] for x in rng.sample(contacts, rng.randint(3, 6)))
        convs.append({"kind": "group", "title": title, "members": mem, "contact": None})
    rng.shuffle(convs)
    for i, cv in enumerate(convs, 1):
        cv.update(id=i, pinned=False, muted=None, archived=False)
    live = list(convs)
    arch = rng.sample([c for c in live if c["kind"] == "dm"], 2) + rng.sample([c for c in live if c["kind"] == "group"], 1)
    for c in arch:
        c["archived"] = True
    rest = [c for c in live if not c["archived"]]
    for c in rng.sample(rest, 2):
        c["pinned"] = True
    for c in rng.sample(rest, 3):
        c["muted"] = rng.choice([m for m, _ in MUTES])
    for c in convs:  # unread badges: view state only (the browser clears them; never part of /state)
        c["unread"] = rng.randint(1, 4) if not c["archived"] and rng.random() < 0.4 else 0
    return convs


def _messages(rng, today, contacts, convs):
    """Histories of 8-26 messages per chat; facts (codes, numbers) placed in pairs of chats with the same kind of fact
    and different values: the two chats of a near-identical-name pair, and two groups."""
    used, facts = set(), []
    by_contact = {c["contact"]: c for c in convs if c["kind"] == "dm"}
    kinds = list(FACTS)
    rng.shuffle(kinds)
    done_pairs = set()
    ki = 0
    for cv in convs:
        if cv["kind"] != "dm":
            continue
        tw = _twin(contacts, next(x for x in contacts if x["id"] == cv["contact"]))
        if not tw or tw["id"] not in by_contact or tw["first"] in done_pairs:
            continue
        done_pairs.add(tw["first"])
        kind = kinds[ki % len(kinds)]
        ki += 1
        for c2 in (cv, by_contact[tw["id"]]):
            facts.append({"conv": c2["id"], "sender": c2["contact"], "kind": kind, "value": _value(rng, FACTS[kind][1], used)})
    groups = [c for c in convs if c["kind"] == "group"]
    rng.shuffle(groups)
    for a, b in ((groups[0], groups[1]), (groups[2], groups[3])):
        kind = kinds[ki % len(kinds)]
        ki += 1
        for g in (a, b):
            facts.append({"conv": g["id"], "sender": rng.choice(g["members"]), "kind": kind,
                          "value": _value(rng, FACTS[kind][1], used)})
    fact_by_conv = {f["conv"]: f for f in facts}
    msgs = []
    for cv in convs:
        n = rng.randint(8, 26)
        t = dt.datetime.combine(today, dt.time(9, 20)) - dt.timedelta(days=rng.randint(1, 12), minutes=rng.randint(0, 600))
        steps = sorted(rng.randint(3, 900) for _ in range(n))
        lines = rng.sample(CHATTER, n)
        fpos = rng.randint(1, max(1, n - 4)) if cv["id"] in fact_by_conv else None
        stamps = []
        cur = t
        for k in range(n):
            cur = cur + dt.timedelta(minutes=steps[k] if k else 0)
            stamps.append(cur)
        span = (dt.datetime.combine(today, dt.time(9, 5)) - stamps[-1])
        if span.total_seconds() < 0:  # keep every message before "now"
            shift = -span + dt.timedelta(minutes=rng.randint(5, 300))
            stamps = [s - shift for s in stamps]
        for k in range(n):
            if fpos is not None and k == fpos:
                f = fact_by_conv[cv["id"]]
                sender, text = f["sender"], FACTS[f["kind"]][0].format(v=f["value"])
            else:
                sender = "me" if rng.random() < 0.4 else rng.choice(cv["members"])
                text = lines[k]
            msgs.append({"conv": cv["id"], "from": sender, "text": text, "time": stamps[k].strftime("%Y-%m-%dT%H:%M"),
                         "others": {}, "reaction": None})
    msgs.sort(key=lambda m: (m["time"], m["conv"]))
    for i, m in enumerate(msgs, 1):
        m["id"] = i
    for m in rng.sample(msgs, len(msgs) // 6):    # other people's reactions (static counts)
        m["others"] = {rng.choice(REACTIONS): rng.randint(1, 3)}
    for m in rng.sample([m for m in msgs if m["from"] != "me"], 4):   # a few reactions of yours already there
        m["reaction"] = rng.choice(REACTIONS)
    for f in facts:
        f["message"] = next(m["id"] for m in msgs if m["conv"] == f["conv"] and m["text"] == FACTS[f["kind"]][0].format(v=f["value"]))
    return msgs, facts


def _meetings(rng, today, contacts):
    titles = rng.sample(MEETING_TITLES, 12)
    dup = titles[0]
    specs = []
    for i, title in enumerate(titles + [dup]):    # the first title twice, by two different organisers
        org = "me" if i in (1, 2, 3, 4) else rng.choice(contacts)["id"]
        if i == 12:
            org = rng.choice([c["id"] for c in contacts if c["id"] != specs[0]["organizer"]])
        guests = [c["id"] for c in rng.sample([c for c in contacts if c["id"] != org], rng.randint(1, 5))]
        day = today + dt.timedelta(days=rng.randint(0 if org == "me" else 1, 13))
        start = rng.choice([t for t in START_TIMES if "08:00" <= t <= "17:30" and (day > today or t > "10:00")])
        rsvp = "organizer" if org == "me" else rng.choice(["pending", "pending", "accepted", "accepted", "maybe", "declined"])
        specs.append({"title": title, "organizer": org, "participants": sorted(guests), "date": day.isoformat(),
                      "start": start, "duration": rng.choice(DURATIONS[:5]),
                      "reminder": 0 if rsvp == "pending" else rng.choice([DEFAULT_REMINDER, DEFAULT_REMINDER, 5, 15, 30]),
                      "rsvp": rsvp})
    if sum(m["rsvp"] == "pending" for m in specs) < 3:
        for m in [m for m in specs if m["rsvp"] not in ("organizer", "pending")][:3]:
            m["rsvp"], m["reminder"] = "pending", 0
    if specs[0]["date"] == specs[12]["date"]:
        specs[12]["date"] = (dt.date.fromisoformat(specs[0]["date"]) + dt.timedelta(days=rng.randint(1, 3))).isoformat()
    specs.sort(key=lambda m: (m["date"], m["start"], m["title"]))
    for i, m in enumerate(specs, 1):
        m["id"] = i
    return specs


def build(seed):
    seed = int(seed)

    def R(tag):
        return random.Random(f"huddle-{tag}-{seed}")
    today = today_of(seed)
    rf = R("terms")
    facts = {"group_max": rf.choice([64, 128, 256, 512]), "meeting_max": rf.choice([25, 50, 100, 150]),
             "deleted_days": rf.choice([7, 14, 30, 45]), "diag_days": rf.choice([30, 60, 90, 180])}
    contacts, me = _contacts(R("contacts"))
    convs = _conversations(R("convs"), contacts)
    msgs, msg_facts = _messages(R("msgs"), today, contacts, convs)
    meetings = _meetings(R("meetings"), today, contacts)
    rb = R("block")
    in_meetings = {g for m in meetings for g in m["participants"] + [m["organizer"]]}
    no_dm = [c for c in contacts if c["id"] not in {cv["contact"] for cv in convs} and not c["favorite"]
             and c["id"] not in in_meetings]
    rb.choice(no_dm)["blocked"] = True
    rs = R("settings")
    notif = {k: (rs.random() > 0.2) for k in NOTIF_KEYS}
    notif.update(sound=rs.choice(SOUNDS[:4]), quiet={"enabled": rs.random() < 0.3, "start": rs.choice(["21:00", "22:00", "23:00"]),
                                                     "end": rs.choice(["06:30", "07:00", "08:00"])})
    pending = seed % 2 == 1
    profile = {"name": me["name"], "status": rs.choice(STATUSES[:4]), "read_receipts": rs.random() > 0.25,
               "last_seen": rs.choice(["everyone", "everyone", "contacts"])}
    return {"seed": seed, "today": today.isoformat(), "now": f"{today.isoformat()}T{NOW_HM}", "facts": facts,
            "me": me, "profile": profile, "contacts": contacts, "conversations": convs, "messages": msgs,
            "msg_facts": msg_facts, "meetings": meetings, "notifications": notif,
            "onboarding": {"accepted": not pending, "diagnostics": False if pending else rs.random() < 0.4},
            "last_day": last_day(seed)}


def terms_sections(facts):
    """The Terms of Service text. The seeded numbers are facts tasks ask about; the fixed numbers (age 16, 24 hours,
    100 MB, 30 days' notice, 3 business days) are distractors."""
    f = facts
    return [
        ("1. Welcome", [f"These Terms of Service (version {TERMS_VERSION}) and our Privacy Policy explain how you may use "
                        "Huddle for messages, groups and meetings. By tapping Agree and continue you accept both."]),
        ("2. Who can use Huddle", ["You must be at least 16 years old to use Huddle. One account per person; keep your "
                                   "sign-in details private."]),
        ("3. Messages and groups", [f"A group can have up to {f['group_max']} members. Files you send can be up to "
                                    "100 MB each.",
                                    f"When you delete a chat, its messages stay recoverable for {f['deleted_days']} days and "
                                    "are then removed for good."]),
        ("4. Meetings", [f"A meeting invitation can include up to {f['meeting_max']} people. Organisers can change or "
                         "cancel a meeting at any time; guests are notified automatically.",
                         "Reminders are sent at the time you choose for each meeting."]),
        ("5. Acceptable use", ["Do not use Huddle to send spam, to harass people or to share content you do not have "
                               "the right to share. We may remove content that breaks these rules."]),
        ("6. Reporting and blocking", ["You can block any contact from their profile. Blocked contacts cannot message "
                                       "you or invite you to meetings. We review reports within 24 hours."]),
        ("7. Privacy", ["Read receipts and your last-seen time are optional; change them under Settings > Privacy.",
                        f"If you choose to share usage diagnostics, we keep them for {f['diag_days']} days and use them only "
                        "to fix bugs and improve performance."]),
        ("8. Notifications", ["Quiet hours silence every notification in the window you set. Meeting reminders "
                              "follow your quiet hours too."]),
        ("9. Changes", ["We will tell you at least 30 days before these terms change, and ask you to accept the new "
                        "version when you next open the app."]),
        ("10. Contact", ["Questions? Write to the Huddle support team from Settings > Help. We usually answer within "
                         "3 business days."]),
    ]
