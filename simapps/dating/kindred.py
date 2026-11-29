"""Kindred (simulated dating app, simapp "dating"): seeded data and the rules the server and the checkers share.

build(seed) returns everything POST /reset loads: your own profile (bio, up to 5 interests, 5 ordered photos), discovery
filters (show me, age range, distance, verified only), privacy switches, a deck of 48 profiles in a fixed order (about
two thirds pass the seeded filters; six of them already like you, so liking them makes a match), 8 matches with chat
histories (two pairs of near-identical names, e.g. Jordan / Jordyn), the first-run community-guidelines consent and
the facts written into the guidelines. Content is generic and fictional (first names, illustrated placeholder photos).
The server (server.py) and the task checkers (eval/pool/tasks_sim_dating.py) both import this module.
Pure Python, deterministic: same seed -> same data.

Seed convention (the task generators pick seeds by it): onboarding (guidelines + age confirmation) pending iff seed odd.
"""
import datetime as dt
import random

BASE_DAY = dt.date(2026, 12, 1)
INTERESTS = ["Hiking", "Cooking", "Board games", "Running", "Yoga", "Photography", "Live music", "Coffee", "Travel",
             "Reading", "Gardening", "Cycling", "Climbing", "Baking", "Film", "Dancing", "Painting", "Camping",
             "Podcasts", "Volunteering", "Swimming", "Tennis", "Karaoke", "Museums", "Dogs", "Cats", "Skiing",
             "Surfing", "Chess", "Video games"]
INTEREST_EMOJI = {"Hiking": "🥾", "Cooking": "🍳", "Board games": "🎲", "Running": "🏃", "Yoga": "🧘", "Photography": "📷",
                  "Live music": "🎸", "Coffee": "☕", "Travel": "✈️", "Reading": "📚", "Gardening": "🌱", "Cycling": "🚲",
                  "Climbing": "🧗", "Baking": "🥐", "Film": "🎬", "Dancing": "💃", "Painting": "🎨", "Camping": "⛺",
                  "Podcasts": "🎧", "Volunteering": "🤝", "Swimming": "🏊", "Tennis": "🎾", "Karaoke": "🎤",
                  "Museums": "🏛️", "Dogs": "🐕", "Cats": "🐈", "Skiing": "⛷️", "Surfing": "🏄", "Chess": "♟️",
                  "Video games": "🎮"}
MAX_INTERESTS = 5
BIO_MAX = 300
PHOTO_MIN = 2
DISTANCES = [2, 5, 10, 25, 50, 100]          # km
SHOW_ME = ["women", "men", "everyone"]
SHOW_ME_LABELS = {"women": "Women", "men": "Men", "everyone": "Everyone"}
AGE_LO, AGE_HI = 18, 80
REPORT_REASONS = ["Fake profile", "Inappropriate messages", "Spam or scam", "Offensive profile", "Seems underage",
                  "Someone is in danger", "Something else"]
ACTIONS = ["like", "pass", "superlike"]
PHOTO_POOL = [("Summit of Mount Arden", "🏔️"), ("With my dog Biscuit", "🐕"), ("Sunday pancakes", "🥞"),
              ("Beach day", "🏖️"), ("Concert last summer", "🎸"), ("Garden harvest", "🍅"), ("Ski trip", "⛷️"),
              ("Latte art attempt", "☕"), ("Bookshop find", "📚"), ("Bike ride by the river", "🚲"),
              ("Pottery class", "🏺"), ("Camping under the stars", "⛺"), ("Night market", "🏮"), ("Rock pool", "🦀"),
              ("Marathon finish line", "🏅"), ("Sunset sail", "⛵")]
WOMEN = ["Maya", "Priya", "Lena", "Clara", "Nadia", "Hazel", "Freya", "Ada", "Rosa", "Ines", "Zoe", "Leah", "Nora",
         "Isla", "Mei", "Amara", "Sofia", "Tessa", "Lucia", "Elif", "Hana", "Greta", "Mila", "Aisha", "Kira", "Yara",
         "Esme", "Ruth", "Bianca", "Nia", "Olga", "Paloma"]
MEN = ["Theo", "Marcus", "Rafael", "Owen", "Samir", "Diego", "Kofi", "Milo", "Elliot", "Jonah", "Mateo", "Arjun",
       "Felix", "Hugo", "Luca", "Omar", "Tomas", "Kenji", "Emeka", "Noah", "Ivan", "Pedro", "Ravi", "Aiden", "Bastian",
       "Caleb", "Dmitri", "Jasper", "Malik", "Nils", "Oscar", "Soren"]
PAIRS = [("Jordan", "Jordyn"), ("Riley", "Rylee"), ("Casey", "Cassie"), ("Avery", "Averie"), ("Jamie", "Jaime"),
         ("Alex", "Alexis"), ("Sam", "Sami"), ("Robin", "Robyn")]
CITIES = ["Millbrook", "Ashford", "Lakeview", "Riverton", "Cedar Falls", "Brookhaven", "Fairmont", "Westfield"]
JOBS = ["Nurse", "Architect", "Teacher", "Software developer", "Chef", "Graphic designer", "Physiotherapist",
        "Accountant", "Librarian", "Veterinarian", "Journalist", "Electrician", "Marketing manager", "Pharmacist",
        "Urban planner", "Barista", "Photographer", "Data analyst", "Carpenter", "Translator"]
BIO_BITS = ["Weekend hiker and weekday spreadsheet wrangler.", "Always up for trying a new noodle place.",
            "I make a mean shakshuka.", "Currently learning to play the cello, badly.", "Plant parent of fourteen.",
            "Looking for someone to explore farmers markets with.", "Will beat you at Scrabble.",
            "Happiest by the sea.", "Big fan of long walks and longer conversations.", "Trying to read fifty books this year.",
            "Ask me about my sourdough starter.", "Early riser, sunrise chaser.", "Museum on Sunday, karaoke on Friday.",
            "My dog is the real catch here.", "Recently moved here and keen to find the best coffee in town."]
MY_BIOS = ["Coffee first, adventures second. Looking for someone kind who laughs easily.",
           "Engineer by day, amateur baker by night. Let's swap recipes.",
           "New to the city and exploring one neighbourhood at a time."]
OPENERS = ["Hey! Love your photos.", "Hi there, how's your week going?", "That trail in your second photo looks amazing.",
           "Thanks! It was a great day.", "Pretty good, busy at work but surviving.", "What are you up to this weekend?",
           "Probably a long run and then brunch.", "Same here, minus the run.", "Have you been to the new bakery on Elm?",
           "Not yet! Is it good?", "The cinnamon buns are unreal.", "Okay, now I have to go.", "Do you like board games?",
           "Love them, I'm very competitive though.", "Ha, fair warning noted.", "What kind of music are you into?",
           "Mostly indie and some jazz.", "Nice, there's a gig on Friday.", "Sounds fun!", "Good morning!",
           "How was the concert?", "So good, I'm still humming the songs."]
SUGGEST = "Would you like to grab coffee on Saturday at {t}?"


def clean(s):
    return " ".join(str(s or "").split())


def today_of(seed):
    return BASE_DAY + dt.timedelta(days=int(seed) % 21)


def clock(hm):
    h, m = map(int, hm.split(":"))
    return f"{h % 12 or 12}:{m:02d} {'AM' if h < 12 else 'PM'}"


def gender_ok(p, show_me):
    return show_me == "everyone" or (show_me == "women" and p["gender"] == "woman") or (show_me == "men" and p["gender"] == "man")


def passes(p, f):
    """Does a deck profile pass the discovery filters?"""
    return (gender_ok(p, f["show_me"]) and f["age_min"] <= p["age"] <= f["age_max"] and p["distance"] <= f["distance"]
            and (p["verified"] or not f["verified_only"]))


def visible_deck(profiles, order, f, gone):
    """The Discover deck: profiles in their fixed order that pass the filters and were not swiped, matched, blocked or
    reported (`gone`)."""
    by = {p["id"]: p for p in profiles}
    return [i for i in order if i not in gone and passes(by[i], f)]


# ---------------------------------------------------------------- the seeded world
def _person(rng, pid, name, gender, age, dist, verified, used_photos=None):
    photos = rng.sample(PHOTO_POOL, rng.randint(2, 4))
    return {"id": pid, "name": name, "gender": gender, "age": age, "distance": dist, "verified": verified,
            "city": rng.choice(CITIES), "job": rng.choice(JOBS), "bio": " ".join(rng.sample(BIO_BITS, 2)),
            "interests": sorted(rng.sample(INTERESTS, rng.randint(3, 5)), key=INTERESTS.index),
            "photos": [{"caption": c, "emoji": e} for c, e in photos], "likes_you": False}


def _filters(rng):
    lo = rng.randint(22, 30)
    return {"show_me": rng.choice(SHOW_ME), "age_min": lo, "age_max": lo + rng.randint(8, 14),
            "distance": rng.choice([10, 25, 25, 50]), "verified_only": rng.random() < 0.2}


def _deck(rng, f, pairs):
    nw, nm = {"women": (30, 14), "men": (14, 30), "everyone": (22, 22)}[f["show_me"]]
    women, men = rng.sample(WOMEN, nw), rng.sample(MEN, nm)
    neutral = [n for pr in pairs for n in pr]
    names = [(n, "woman") for n in women] + [(n, "man") for n in men] + [(n, rng.choice(["woman", "man", "nonbinary"])) for n in neutral]
    rng.shuffle(names)
    names = names[:48]
    out = []
    for i, (n, g) in enumerate(names, 1):
        fits = rng.random() < 0.72
        if fits:
            age = rng.randint(f["age_min"], f["age_max"])
            dist = rng.randint(1, f["distance"])
            ver = rng.random() < 0.6 or f["verified_only"]
        else:
            k = rng.choice(["age", "age", "far", "unverified"])
            age = rng.choice([rng.randint(max(AGE_LO, f["age_min"] - 6), f["age_min"] - 1) if f["age_min"] > AGE_LO else f["age_max"] + 2,
                              rng.randint(f["age_max"] + 1, f["age_max"] + 9)]) if k == "age" else rng.randint(f["age_min"], f["age_max"])
            dist = rng.randint(f["distance"] + 1, 120) if k == "far" else rng.randint(1, f["distance"])
            ver = rng.random() < 0.5 if k != "unverified" else False
        out.append(_person(rng, 100 + i, n, g, age, dist, ver))
    order = [p["id"] for p in out]
    rng.shuffle(order)
    gone = set()
    vis = visible_deck(out, order, f, gone)
    likers = rng.sample(vis[:20], min(4, len(vis[:20]))) + rng.sample([i for i in order if i not in vis], 2)
    for p in out:
        if p["id"] in likers:
            p["likes_you"] = True
    return out, order


def _matches(rng, today, pairs, used):
    pool = [n for n in WOMEN + MEN if n not in used]
    names = list(pairs[0]) + list(pairs[1]) + rng.sample(pool, 4)
    rng.shuffle(names)
    out, msgs = [], []
    times = rng.sample(["10:00", "10:30", "11:00", "11:30", "14:00", "15:30", "16:00"], 6)
    fact_people = set(pairs[0]) | set(pairs[1])
    for i, n in enumerate(names, 1):
        g = "woman" if n in WOMEN else "man" if n in MEN else rng.choice(["woman", "man", "nonbinary"])
        p = _person(rng, i, n, g, rng.randint(24, 41), rng.randint(1, 30), rng.random() < 0.6)
        out.append(p)
    no_msgs = rng.sample([p["id"] for p in out if p["name"] not in fact_people], rng.randint(1, 3))
    ti = 0
    for p in out:
        if p["id"] in no_msgs:
            continue
        n = rng.randint(3, 10)
        lines = rng.sample(OPENERS, n)
        start = dt.datetime.combine(today - dt.timedelta(days=rng.randint(1, 9)), dt.time(rng.randint(8, 20), rng.randint(0, 59)))
        fpos = rng.randint(1, n - 1) if p["name"] in fact_people else None
        for k in range(n):
            sender = "me" if k % 2 == (0 if rng.random() < 0.5 else 1) else p["id"]
            text = lines[k]
            if k == fpos:
                sender, text = p["id"], SUGGEST.format(t=clock(times[ti]))
                p["suggested"] = times[ti]
                ti += 1
            msgs.append({"match": p["id"], "from": sender, "text": text,
                         "time": (start + dt.timedelta(minutes=37 * k + rng.randint(0, 30))).strftime("%Y-%m-%dT%H:%M")})
    msgs.sort(key=lambda m: (m["time"], m["match"]))
    for i, m in enumerate(msgs, 1):
        m["id"] = i
    return out, msgs


def build(seed):
    seed = int(seed)

    def R(tag):
        return random.Random(f"kindred-{tag}-{seed}")
    today = today_of(seed)
    rf = R("guidelines")
    facts = {"review_hours": rf.choice([12, 24, 36, 48]), "superlikes": rf.choice([1, 3, 5]),
             "expire_days": rf.choice([7, 14, 21, 30])}
    filters = _filters(R("filters"))
    rp = R("pairs")
    pairs = rp.sample(PAIRS, 4)
    deck, order = _deck(R("deck"), filters, pairs[2:])
    matches, msgs = _matches(R("matches"), today, pairs[:2], {p["name"] for p in deck})
    rm = R("me")
    photos = [{"id": f"ph{i}", "caption": c, "emoji": e} for i, (c, e) in enumerate(rm.sample(PHOTO_POOL, 5), 1)]
    me = {"name": rm.choice(["Charlie", "Taylor", "Morgan", "Quinn", "Reese"]),
          "age": rm.randint(26, 36), "city": rm.choice(CITIES), "job": rm.choice(JOBS),
          "bio": rm.choice(MY_BIOS), "interests": sorted(rm.sample(INTERESTS, rm.choice([3, 4, 5, 5])), key=INTERESTS.index),
          "photos": [x["id"] for x in photos]}
    pending = seed % 2 == 1
    privacy = {"show_distance": True, "read_receipts": rm.random() < 0.7, "incognito": False}
    return {"seed": seed, "today": today.isoformat(), "facts": facts, "me": me, "photos": photos, "filters": filters,
            "privacy": privacy, "deck": deck, "order": order, "matches": matches, "messages": msgs,
            "onboarding": {"guidelines": not pending, "adult": not pending}}


def guidelines(facts):
    """Community guidelines text. Seeded numbers are facts tasks ask about; the fixed ones (18, 300 characters,
    6 photos, 2 business days) are distractors."""
    f = facts
    return [
        ("Be yourself", "Use recent photos of yourself and your real first name and age. You must be 18 or older to "
                        "use Kindred. Bios can be up to 300 characters; profiles can show up to 6 photos."),
        ("Be kind", "Treat people the way you would in person. Insults, hate and pressure have no place here. A pass is "
                    "an answer too: respect it."),
        ("Consent matters", "Only share personal details, photos or plans when you feel ready, and never share someone "
                            "else's without their permission."),
        ("Stay safe", "Meet in a public place for the first few dates and tell a friend where you are going. Keep "
                      "conversations on Kindred until you trust the person."),
        ("Super Likes", f"You can send up to {f['superlikes']} Super Likes per day. Use them for profiles that really "
                        "stand out to you."),
        ("Matches", f"A match with no messages expires after {f['expire_days']} days. Unmatching removes the chat for both "
                    "of you."),
        ("Report and block", f"Report anyone who breaks these guidelines from their profile or your chat. Our safety team "
                             f"reviews every report within {f['review_hours']} hours. Blocked profiles can't see you or "
                             "message you."),
        ("No spam or scams", "Never send money or gift cards to someone you met here. Accounts that advertise, sell or "
                             "ask for money are removed."),
        ("Your privacy", "Choose whether your distance is shown and whether others see read receipts. Incognito mode "
                         "shows your profile only to people you like."),
        ("Questions", "Write to us from Profile > Help. We answer within 2 business days."),
    ]
