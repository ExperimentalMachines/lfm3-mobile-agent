"""Round 15 simulated-app tasks: Kindred (simapp "dating": simapps/dating/server.py, launcher label "Kindred", train
split), a dating app (Discover deck with like / pass / super like, likes you, matches and chats, discovery filters,
privacy switches, profile editing: bio, interests, photo order, report / block / unmatch flows). Content is generic.

Every template is checked EXACTLY: expected(p, s0) is the full /state after a correct solution, computed from the state
right after setup, so an extra like, a pass on the wrong person, a report with the wrong reason or a filter changed on
the way fails. Free text (bio, messages, report details) is compared after the pool's norm(). Parameters come from
kindred.build(seed), so gen() knows the deck order (under the seeded filters), the matches and the profile.

ONBOARDING: on odd seeds Kindred first shows its community guidelines ("I agree" stays disabled until the list is
scrolled to the end), then an age confirmation (required) with a "Show my distance on my profile" switch (default on).
Every other action is refused until both are done. The goal may say what to do with the distance switch; when it says
nothing it must stay on. Answer tasks: the answer must be right AND the state must equal expected().
positive()/negatives() use the server's /api (validation only: eval/pool/validate_sim_dating.py);
eval/pool/validate_sim_ui.py drives the positives through the real UI on an emulator.
"""
import copy
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "simapps", "dating"))
import kindred as K  # noqa: E402
from simapps_base import SimTask, _diff, sim_api, sim_state  # noqa: E402
from tasks import norm  # noqa: E402
from tasks_sim_chat import answer_is, time_is  # noqa: E402

APP = "dating"
TEXT_KEYS = {"text", "bio", "details"}
_DATA = {}
ORD = ["first", "second", "third", "fourth", "fifth", "sixth"]
NUMW = ["zero", "one", "two", "three", "four", "five"]
NEW_TEXTS = ["Would you like to get dinner on Friday?", "That hike sounds great, count me in",
             "Haha, I'm in. What time works for you?", "I know a great taco place nearby", "Are you free this weekend?",
             "Good luck with the marathon!", "Coffee on Sunday morning?", "I loved that book too",
             "Sorry for the slow reply, it was a busy week", "Let's do the museum next Saturday"]
NEW_BIOS = ["Part-time painter, full-time optimist. Looking for someone who likes slow mornings and long walks.",
            "I cook too much pasta and always share. Tell me your favourite hiking trail.",
            "Bookworm with a soft spot for live music and terrible puns.",
            "Recently took up climbing and I'm hooked. Coffee snob, dog person, early riser.",
            "Weekends are for farmers markets, board games and finding the best dumplings in town."]
DETAILS = ["Asked me to buy gift cards", "Sent rude messages after I said no", "Photos look like a celebrity",
           "Kept asking for my phone number and address", "Profile says 25 but mentioned being in school"]


def data(seed):
    seed = int(seed)
    if seed not in _DATA:
        if len(_DATA) > 64:
            _DATA.clear()
        d = K.build(seed)
        d["pmap"] = {p["id"]: p for p in d["deck"] + d["matches"]}
        d["vis"] = K.visible_deck(d["deck"], d["order"], d["filters"], set())
        d["likers"] = [i for i in d["order"] if d["pmap"][i]["likes_you"]]
        _DATA[seed] = d
    return _DATA[seed]


def api(_action, **kw):
    return sim_api(APP, _action, kw)


def _canon(x, key=None):
    if isinstance(x, dict):
        return {k: _canon(v, k) for k, v in x.items()}
    if isinstance(x, list):
        return [_canon(v) for v in x]
    if key in TEXT_KEYS and isinstance(x, str):
        return norm(x)
    return x


def seed_for(rng, pending=None):
    while True:
        s = rng.randint(1000, 999999)
        if pending is None or (s % 2 == 1) == pending:
            return s


def twin(D, pid):
    """A match with a near-identical name (Jordan / Jordyn)."""
    n = D["pmap"][pid]["name"]
    for a, b in K.PAIRS:
        if n in (a, b):
            o = b if n == a else a
            return next((m["id"] for m in D["matches"] if m["name"] == o), None)
    return None


def nm(D, pid):
    return D["pmap"][pid]["name"]


def listing(parts):
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + (", and " if len(parts) > 2 else " and ") + parts[-1]


def apply_swipes(s, D, acts):
    """The server's swipe rules: a like or super like on someone who likes you makes a match."""
    for pid, a in acts:
        s["swipes"].append({"profile": pid, "action": a})
        if a != "pass" and D["pmap"][pid]["likes_you"]:
            s["matches"].append(pid)
    s["swipes"].sort(key=lambda x: x["profile"])
    s["matches"].sort()
    return s


def drop_match(s, pid):
    s["matches"] = [m for m in s["matches"] if m != pid]
    s["messages"] = [m for m in s["messages"] if m["match"] != pid]


class DatingTask(SimTask):
    simapp = APP
    split = "train"
    answer = False

    def gen(self, rng):
        for _ in range(3000):
            seed = seed_for(rng, getattr(self, "want_pending", None))
            p = self.pick(rng, data(seed))
            if p is not None:
                break
        else:
            raise RuntimeError(f"{self.name}: no instance")
        p["seed"] = seed
        if seed % 2 == 1:
            p["show_dist"] = rng.random() < 0.65
            p["say_dist"] = (not p["show_dist"]) or rng.random() < 0.4
        else:
            p["show_dist"], p["say_dist"] = None, False
        return p

    def pick(self, rng, D):
        raise NotImplementedError

    @staticmethod
    def pending(p):
        return int(p["seed"]) % 2 == 1

    def goal(self, p):
        g = self.ask(p).rstrip()
        if g[-1] not in '.?!"':
            g += "."
        if p.get("say_dist"):
            g += (" If Kindred first asks you to agree to its guidelines, agree, confirm your age and "
                  + ("keep your distance visible on your profile." if p["show_dist"] else "turn off \"Show my distance on my profile\"."))
        return g

    def onboarded(self, p, s):
        if not (s["onboarding"]["guidelines"] and s["onboarding"]["adult"]):
            s["onboarding"] = {"guidelines": True, "adult": True}
            s["privacy"]["show_distance"] = bool(p["show_dist"])
        return s

    def expected(self, p, s0):
        return self.change(p, self.onboarded(p, s0), data(p["seed"]))

    def change(self, p, s, D):
        return s

    def check(self, d, p, answer):
        time.sleep(1.0)  # let a last form submission land
        got = _canon(sim_state(APP))
        want = _canon(self.expected(p, copy.deepcopy(p["_sim0"])))
        same = got == want
        if self.answer:
            ok_ans, info = self.check_answer(p, answer or "")
            return ok_ans and same, f"{info} | state as expected={same}" + ("" if same else f": {_diff(want, got)}")
        return same, ("exact" if same else f"state differs: {_diff(want, got)}")

    def onboard(self, p, show=None):
        ob = p["_sim0"]["onboarding"]
        if not (ob["guidelines"] and ob["adult"]):
            api("accept_guidelines")
            api("finish_onboarding", adult=True, show_distance=bool(p["show_dist"]) if show is None else show)

    def solve(self, p, **kw):
        raise NotImplementedError

    def wrongs(self, p):
        return []

    def positive(self, d, p):
        self.onboard(p)
        return self.solve(p)

    def negatives(self, d, p):
        out = [("empty" if self.answer else "untouched", (lambda: "") if self.answer else (lambda: None))]
        out += [(lab, (lambda fn: lambda: (self.onboard(p), fn())[1])(fn)) for lab, fn in self.wrongs(p)]
        if self.pending(p) and not getattr(self, "no_onboard_neg", False):
            out.append(("onboarding: distance switch the other way", lambda: (self.onboard(p, show=not p["show_dist"]), self.solve(p))[1]))
        return out


# ================================================================ 1. a short like / pass sequence in Discover
class DatingSwipeSequence(DatingTask):
    name = "dating_swipe_sequence"
    max_steps = 22
    steps = "3-8"
    PATTERNS = [["pass", "like"], ["pass", "pass", "like"], ["pass", "pass", "pass", "like"], ["like", "pass"],
                ["superlike"], ["pass", "superlike"], ["pass", "pass", "pass"], ["like", "like"]]

    def pick(self, rng, D):
        pat = rng.choice(self.PATTERNS)
        if len(D["vis"]) < len(pat) + 2:
            return None
        return {"acts": [[D["vis"][i], a] for i, a in enumerate(pat)]}

    def ask(self, p):
        acts = [a for _, a in p["acts"]]
        n = len(acts)
        verb = {"like": "like", "pass": "pass on", "superlike": "super like"}
        if acts == ["pass"] * n:
            return f"In Kindred's Discover, pass on the first {NUMW[n]} profiles you're shown."
        if acts[:-1] == ["pass"] * (n - 1):
            return (f"In Kindred's Discover, pass on the first {NUMW[n - 1] + ' profiles' if n > 2 else 'profile'} you see and "
                    f"{verb[acts[-1]]} the {ORD[n - 1]} one.")
        if acts == ["like", "like"]:
            return "In Kindred's Discover, like the first two profiles you're shown."
        return f"In Kindred's Discover, {verb[acts[0]]} the first profile you see, then {verb[acts[1]]} the next one."

    def change(self, p, s, D):
        return apply_swipes(s, D, p["acts"])

    def solve(self, p, acts=None):
        for pid, a in acts or p["acts"]:
            api("swipe", profile_id=pid, action=a)

    def wrongs(self, p):
        D = data(p["seed"])
        acts = p["acts"]
        n = len(acts)
        out = [("one more profile swiped", lambda: self.solve(p, acts=acts + [[D["vis"][n], "pass"]]))]
        if n > 1:
            out.append(("stopped one short", lambda: self.solve(p, acts=acts[:-1])))
        last = acts[-1][1]
        if last != "pass":
            out.append(("right person, other kind of like", lambda: self.solve(p, acts=acts[:-1] + [[acts[-1][0], "like" if last == "superlike" else "superlike"]])))
            out.append(("liked the profile after the right one", lambda: self.solve(p, acts=acts[:-1] + [[acts[-1][0], "pass"], [D["vis"][n], last]])))
        if n > 1 and acts[0][1] == "pass":
            out.append(("off by one: liked one too early", lambda: self.solve(p, acts=[[D["vis"][i], a] for i, a in enumerate([x for _, x in acts][1:])])))
        return out


# ================================================================ 2. like the first person matching criteria, pass the rest
class DatingLikeByCriteria(DatingTask):
    name = "dating_like_by_criteria"
    max_steps = 40
    steps = "8-22"

    def pick(self, rng, D):
        vis = D["vis"][:8]
        P = D["pmap"]
        interest = rng.choice(K.INTERESTS)
        kind = rng.choice(["km", "km", "verified", "age"])
        if kind == "km":
            lim = rng.choice([3, 5, 8, 10, 15])
            cond = lambda x: x["distance"] <= lim  # noqa: E731
        elif kind == "verified":
            lim = None
            cond = lambda x: x["verified"]  # noqa: E731
        else:
            lim = rng.randint(D["filters"]["age_min"] + 2, D["filters"]["age_max"] - 2)
            cond = lambda x: x["age"] <= lim  # noqa: E731
        t = next((i for i, pid in enumerate(vis) if interest in P[pid]["interests"] and cond(P[pid])), None)
        if t is None or not 1 <= t <= 5:
            return None
        dis = [i for i in range(t) if interest in P[vis[i]]["interests"]]
        if not dis:
            return None
        return {"interest": interest, "kind": kind, "lim": lim, "pids": vis[:t + 1], "dis": dis[0]}

    def ask(self, p):
        c = {"km": f"within {p['lim']} km of you", "verified": "verified", "age": f"{p['lim']} or younger"}[p["kind"]]
        return (f"In Kindred's Discover, find the first person who lists {p['interest']} as an interest and is {c}, and like "
                "them. Pass on everyone shown before them.")

    def change(self, p, s, D):
        return apply_swipes(s, D, [[x, "pass"] for x in p["pids"][:-1]] + [[p["pids"][-1], "like"]])

    def solve(self, p, upto=None, act="like", extra=False):
        pids = p["pids"] if upto is None else p["pids"][:upto + 1]
        for x in pids[:-1]:
            api("swipe", profile_id=x, action="pass")
        api("swipe", profile_id=pids[-1], action=act)
        if extra:
            api("swipe", profile_id=data(p["seed"])["vis"][len(p["pids"])], action="like")

    def wrongs(self, p):
        return [("liked the earlier one with the interest (fails the other condition)", lambda: self.solve(p, upto=p["dis"])),
                ("super liked instead of liked", lambda: self.solve(p, act="superlike")),
                ("liked the next profile too", lambda: self.solve(p, extra=True)),
                ("liked without passing the ones before", lambda: api("swipe", profile_id=p["pids"][-1], action="like"))]


# ================================================================ 3. discovery filters + privacy switches
class DatingSettings(DatingTask):
    name = "dating_discovery_settings"
    max_steps = 30
    steps = "6-14"

    def pick(self, rng, D):
        f, pr = D["filters"], D["privacy"]
        ch = {}
        for k in rng.sample(["age", "age", "distance", "show_me", "verified", "incognito", "receipts", "show_distance"], rng.choice([2, 3, 3])):
            if k == "age" and "age_min" not in ch:
                lo = rng.randint(21, 38)
                hi = lo + rng.randint(4, 14)
                if (lo, hi) != (f["age_min"], f["age_max"]):
                    ch["age_min"], ch["age_max"] = lo, hi
            elif k == "distance":
                ch["distance"] = rng.choice([d for d in K.DISTANCES if d != f["distance"]])
            elif k == "show_me":
                ch["show_me"] = rng.choice([x for x in K.SHOW_ME if x != f["show_me"]])
            elif k == "verified":
                ch["verified_only"] = not f["verified_only"]
            elif k == "incognito":
                ch["incognito"] = True
            elif k == "receipts":
                ch["read_receipts"] = not pr["read_receipts"]
            elif k == "show_distance":
                ch["show_distance"] = False
        return {"ch": ch} if len(ch) >= 2 else None

    def gen(self, rng):
        p = super().gen(rng)
        if self.pending(p) and "show_distance" in p["ch"]:  # the onboarding switch would set it too: keep goals clear
            del p["ch"]["show_distance"]
            if len(p["ch"]) < 2:
                p["ch"]["incognito"] = True
        return p

    def ask(self, p):
        c = p["ch"]
        parts = []
        if "show_me" in c:
            parts.append(f"set \"Show me\" to {K.SHOW_ME_LABELS[c['show_me']]}")
        if "age_min" in c:
            parts.append(f"set the age range to {c['age_min']} to {c['age_max']}")
        if "distance" in c:
            parts.append(f"set the maximum distance to {c['distance']} km")
        if "verified_only" in c:
            parts.append("show only verified profiles" if c["verified_only"] else "stop limiting Discover to verified profiles")
        if "incognito" in c:
            parts.append("turn on Incognito mode")
        if "read_receipts" in c:
            parts.append(f"turn {'on' if c['read_receipts'] else 'off'} read receipts")
        if "show_distance" in c:
            parts.append("hide your distance from others")
        return "In Kindred's settings, " + listing(parts) + "."

    def change(self, p, s, D):
        for k, v in p["ch"].items():
            (s["privacy"] if k in ("incognito", "read_receipts", "show_distance") else s["filters"])[k] = v
        return s

    def solve(self, p, ch=None):
        c = dict(p["ch"] if ch is None else ch)
        f = p["_sim0"]["filters"]
        if "age_min" in c:
            if c["age_min"] > f["age_max"]:
                api("set_filters", age_max=c["age_max"])
                api("set_filters", age_min=c["age_min"])
            else:
                api("set_filters", age_min=c["age_min"])
                api("set_filters", age_max=c["age_max"])
        for k in ("show_me", "distance", "verified_only"):
            if k in c:
                api("set_filters", **{k: c[k]})
        for k in ("incognito", "read_receipts", "show_distance"):
            if k in c:
                api("set_privacy", **{k: c[k]})

    def wrongs(self, p):
        c = p["ch"]
        last = {"age_min", "age_max"} if list(c)[-1] in ("age_min", "age_max") else {list(c)[-1]}
        out = [("last change missing", lambda: self.solve(p, ch={k: v for k, v in c.items() if k not in last}))]
        if "age_min" in c:
            out.append(("minimum age off by one", lambda: self.solve(p, ch=dict(c, age_min=c["age_min"] + 1))))
            if c["age_max"] != p["_sim0"]["filters"]["age_max"]:
                out.append(("maximum age left as it was", lambda: self.solve(p, ch=dict(c, age_max=max(c["age_min"], p["_sim0"]["filters"]["age_max"])))))
        if "distance" in c:
            out.append(("wrong distance", lambda: self.solve(p, ch=dict(c, distance=next(d for d in K.DISTANCES if d not in (c["distance"], p["_sim0"]["filters"]["distance"]))))))
        extra = next(k for k in ("read_receipts", "incognito", "verified_only") if k not in c)
        cur = p["_sim0"]["privacy"].get(extra, p["_sim0"]["filters"].get(extra))
        out.append(("an extra switch flipped", lambda: self.solve(p, ch=dict(c, **{extra: not cur}))))
        return out


# ================================================================ 4. message a match
class DatingMessageMatch(DatingTask):
    name = "dating_message_match"
    max_steps = 18
    steps = "3-7"

    def pick(self, rng, D):
        tw = [m["id"] for m in D["matches"] if twin(D, m["id"])]
        new = [m["id"] for m in D["matches"] if not any(x["match"] == m["id"] for x in D["messages"])]
        pid = rng.choice(tw if rng.random() < 0.65 else new)
        return {"pid": pid, "text": rng.choice(NEW_TEXTS), "v": rng.randrange(3)}

    def ask(self, p):
        n = nm(data(p["seed"]), p["pid"])
        return [f"In Kindred, send your match {n} the message: {p['text']}", f"Message {n} on Kindred: \"{p['text']}\"",
                f"Open your Kindred chat with {n} and send \"{p['text']}\""][p["v"]]

    def change(self, p, s, D):
        s["messages"].append({"id": max(m["id"] for m in s["messages"]) + 1, "match": p["pid"], "from": "me", "text": p["text"]})
        return s

    def solve(self, p, pid=None, text=None, times=1):
        for _ in range(times):
            api("send", profile_id=pid or p["pid"], text=text or p["text"])

    def wrongs(self, p):
        D = data(p["seed"])
        out = [("sent twice", lambda: self.solve(p, times=2)),
               ("only the first half", lambda: self.solve(p, text=" ".join(p["text"].split()[:max(1, len(p["text"].split()) // 2)])))]
        tw = twin(D, p["pid"])
        other = tw or next(m["id"] for m in D["matches"] if m["id"] != p["pid"])
        out.append(("sent to the match with the near-identical name" if tw else "sent to another match", lambda: self.solve(p, pid=other)))
        return out


# ================================================================ 5. edit bio and interests
class DatingEditProfile(DatingTask):
    name = "dating_edit_profile"
    max_steps = 35
    steps = "6-18"

    def pick(self, rng, D):
        mode = rng.choice(["bio", "interests", "both", "both"])
        cur = D["me"]["interests"]
        p = {"mode": mode, "bio": None, "add": [], "remove": []}
        if mode in ("bio", "both"):
            p["bio"] = rng.choice([b for b in NEW_BIOS if b != D["me"]["bio"]])
        if mode in ("interests", "both"):
            add = rng.sample([i for i in K.INTERESTS if i not in cur], rng.choice([1, 1, 2]))
            n_rm = rng.choice([0, 1, 1, 2])
            n_rm = max(n_rm, len(cur) + len(add) - K.MAX_INTERESTS)
            n_rm = min(n_rm, len(cur))
            p["add"], p["remove"] = add, rng.sample(cur, n_rm)
        return p

    def ask(self, p):
        parts = []
        if p["bio"]:
            parts.append(f"replace your bio with \"{p['bio']}\"")
        if p["add"] or p["remove"]:
            s = []
            if p["remove"]:
                s.append("remove " + listing(p["remove"]))
            s.append("add " + listing(p["add"]))
            parts.append("in your interests " + " and ".join(s))
        return "Update your Kindred profile: " + " and ".join(parts)

    def new_interests(self, D, add=None, remove=None):
        cur = [i for i in D["me"]["interests"] if i not in (remove if remove is not None else [])]
        return sorted(set(cur) | set(add or []), key=K.INTERESTS.index)

    def change(self, p, s, D):
        if p["bio"]:
            s["me"]["bio"] = p["bio"]
        if p["add"] or p["remove"]:
            s["me"]["interests"] = self.new_interests(D, p["add"], p["remove"])
        return s

    def solve(self, p, bio="same", add=None, remove=None):
        D = data(p["seed"])
        b = p["bio"] if bio == "same" else bio
        if b:
            api("save_bio", bio=b)
        a, r = (p["add"] if add is None else add), (p["remove"] if remove is None else remove)
        if a or r:
            api("save_interests", interests=self.new_interests(D, a, r))

    def wrongs(self, p):
        D = data(p["seed"])
        out = []
        if p["bio"]:
            both = D["me"]["bio"] + " " + p["bio"]
            if len(both) <= K.BIO_MAX:
                out.append(("new bio added after the old one", lambda: self.solve(p, bio=both)))
            out.append(("bio not saved", lambda: self.solve(p, bio=None)))
        if p["add"]:
            out.append(("an interest not added", lambda: self.solve(p, add=p["add"][:-1])) if len(p["add"]) > 1 or p["remove"] or p["bio"] else ("interests unchanged", lambda: self.solve(p, add=[], remove=[])))
            extra = next(i for i in K.INTERESTS if i not in D["me"]["interests"] and i not in p["add"])
            if len(self.new_interests(D, p["add"] + [extra], p["remove"])) <= K.MAX_INTERESTS:
                out.append(("an extra interest", lambda: self.solve(p, add=p["add"] + [extra])))
        if p["remove"]:
            keep = [i for i in D["me"]["interests"] if i not in p["remove"]]
            if keep:
                out.append(("removed the wrong interest", lambda: self.solve(p, remove=p["remove"][:-1] + [keep[0]])))
        return out


# ================================================================ 6. photo order (main / last / delete)
class DatingPhotoOrder(DatingTask):
    name = "dating_photo_order"
    max_steps = 25
    steps = "4-12"

    def pick(self, rng, D):
        ph = D["me"]["photos"]
        ops = []
        mode = rng.choice(["main", "last", "delete", "main+delete", "earlier"])
        for m in mode.split("+"):
            used = {o["id"] for o in ops}
            if m == "main":
                ops.append({"op": "main", "id": rng.choice([x for x in ph[2:] if x not in used])})
            elif m == "last":
                ops.append({"op": "last", "id": rng.choice([x for x in ph[:3] if x not in used])})
            elif m == "earlier":
                ops.append({"op": "earlier", "id": rng.choice([x for x in ph[2:] if x not in used])})
            else:
                ops.append({"op": "delete", "id": rng.choice([x for x in ph if x not in used])})
        return {"ops": ops}

    def cap(self, D, pid):
        return next(x["caption"] for x in D["photos"] if x["id"] == pid)

    def ask(self, p):
        D = data(p["seed"])
        parts = []
        for o in p["ops"]:
            c = self.cap(D, o["id"])
            parts.append({"main": f"make your \"{c}\" photo your main photo", "last": f"move your \"{c}\" photo to the last position",
                          "earlier": f"move your \"{c}\" photo one place earlier", "delete": f"delete your \"{c}\" photo"}[o["op"]])
        return "In your Kindred profile, " + " and ".join(parts) + "."

    @staticmethod
    def apply(order, o):
        order = list(order)
        i = order.index(o["id"])
        if o["op"] == "main":
            order.insert(0, order.pop(i))
        elif o["op"] == "last":
            order.append(order.pop(i))
        elif o["op"] == "earlier":
            order[i - 1], order[i] = order[i], order[i - 1]
        else:
            order.pop(i)
        return order

    def change(self, p, s, D):
        for o in p["ops"]:
            s["me"]["photos"] = self.apply(s["me"]["photos"], o)
        return s

    def solve(self, p, ops=None):
        order = list(p["_sim0"]["me"]["photos"])
        for o in ops or p["ops"]:
            if o["op"] == "main":
                api("photo_main", photo_id=o["id"])
            elif o["op"] == "last":
                for _ in range(len(order) - 1 - order.index(o["id"])):
                    api("photo_move", photo_id=o["id"], dir=1)
            elif o["op"] == "earlier":
                api("photo_move", photo_id=o["id"], dir=-1)
            elif o["op"] == "one_later":
                api("photo_move", photo_id=o["id"], dir=1)
            else:
                api("photo_delete", photo_id=o["id"])
            order = self.apply(order, o) if o["op"] != "one_later" else order

    def wrongs(self, p):
        D = data(p["seed"])
        ph = D["me"]["photos"]
        o = p["ops"][0]
        other = ph[(ph.index(o["id"]) + 1) % len(ph)]
        if other in [x["id"] for x in p["ops"]]:
            other = ph[(ph.index(o["id"]) + 2) % len(ph)]
        out = [("the neighbouring photo instead", lambda: self.solve(p, ops=[dict(o, id=other)] + p["ops"][1:]))]
        if o["op"] == "last":
            out.append(("moved only one place later", lambda: self.solve(p, ops=[{"op": "one_later", "id": o["id"]}] + p["ops"][1:])))
            out.append(("made it the main photo instead", lambda: self.solve(p, ops=[dict(o, op="main")] + p["ops"][1:])))
        if o["op"] == "main":
            out.append(("moved only one place earlier", lambda: self.solve(p, ops=[dict(o, op="earlier")] + p["ops"][1:])))
        if o["op"] == "earlier":
            out.append(("made it the main photo instead", lambda: self.solve(p, ops=[dict(o, op="main")] + p["ops"][1:])))
        if len(p["ops"]) > 1:
            out.append(("second step missing", lambda: self.solve(p, ops=p["ops"][:1])))
        return out


# ================================================================ 7. report (+ block) / block / unmatch
class DatingReportBlock(DatingTask):
    name = "dating_report_block"
    max_steps = 30
    steps = "5-14"

    def pick(self, rng, D):
        mode = rng.choice(["report", "report", "report_deck", "block", "unmatch"])
        tw = [m["id"] for m in D["matches"] if twin(D, m["id"])]
        if mode == "report_deck":
            pid = D["vis"][0]
        else:
            pid = rng.choice(tw if rng.random() < 0.75 else [m["id"] for m in D["matches"]])
        p = {"mode": mode, "pid": pid}
        if mode.startswith("report"):
            p.update(reason=rng.choice(K.REPORT_REASONS[:-1]), details=rng.choice(DETAILS) if rng.random() < 0.6 else "",
                     block=rng.random() < 0.6)
        return p

    def ask(self, p):
        D = data(p["seed"])
        n = nm(D, p["pid"])
        if p["mode"] == "block":
            return f"Block your match {n} in Kindred."
        if p["mode"] == "unmatch":
            return f"Unmatch {n} in Kindred (don't block or report them)."
        who = f"your match {n}" if p["mode"] == "report" else f"the first profile Kindred shows you in Discover ({n})"
        g = f"In Kindred, report {who} for \"{p['reason']}\""
        if p["details"]:
            g += f" with the details \"{p['details']}\""
        return g + (", and block them too." if p["block"] else ", but don't block them.")

    def change(self, p, s, D):
        pid = p["pid"]
        if p["mode"] == "unmatch":
            drop_match(s, pid)
            return s
        if p["mode"].startswith("report"):
            s["reports"] = sorted(s["reports"] + [{"profile": pid, "reason": p["reason"], "details": p["details"]}], key=lambda r: r["profile"])
            if not p["block"]:
                return s
        s["blocked"] = sorted(set(s["blocked"]) | {pid})
        drop_match(s, pid)
        return s

    def solve(self, p, pid=None, mode=None, **kw):
        pid = pid or p["pid"]
        mode = mode or p["mode"]
        if mode == "unmatch":
            api("unmatch", profile_id=pid)
        elif mode == "block":
            api("block", profile_id=pid)
        else:
            v = {"reason": p["reason"], "details": p["details"], "block": p["block"]}
            v.update(kw)
            api("report", profile_id=pid, **v)

    def wrongs(self, p):
        D = data(p["seed"])
        tw = twin(D, p["pid"]) if p["mode"] != "report_deck" else D["vis"][1]
        out = []
        if tw:
            out.append(("the near-identical name instead" if p["mode"] != "report_deck" else "the second profile instead", lambda: self.solve(p, pid=tw)))
        if p["mode"] == "block":
            out.append(("unmatched instead of blocked", lambda: self.solve(p, mode="unmatch")))
        elif p["mode"] == "unmatch":
            out.append(("blocked instead of unmatched", lambda: self.solve(p, mode="block")))
        else:
            out.append(("wrong reason", lambda: self.solve(p, reason=next(r for r in K.REPORT_REASONS if r != p["reason"]))))
            out.append(("block box the other way", lambda: self.solve(p, block=not p["block"])))
            if p["details"]:
                out.append(("details left out", lambda: self.solve(p, details="")))
            else:
                out.append(("details typed that were not asked for", lambda: self.solve(p, details="Spam")))
        return out


# ================================================================ 8. answer the Likes tab by a rule
class DatingLikesYou(DatingTask):
    name = "dating_likes_you"
    max_steps = 35
    steps = "8-18"

    def pick(self, rng, D):
        L = [D["pmap"][i] for i in D["likers"]]
        kind = rng.choice(["verified", "km", "age"])
        for lim in ([None] if kind == "verified" else rng.sample([3, 5, 8, 10, 15, 20, 30] if kind == "km" else list(range(24, 40)), 6)):
            cond = (lambda x: x["verified"]) if kind == "verified" else (lambda x: x["distance"] <= lim) if kind == "km" else (lambda x: x["age"] <= lim)
            yes = [x["id"] for x in L if cond(x)]
            if 0 < len(yes) < len(L):
                return {"kind": kind, "lim": lim, "acts": [[x["id"], "like" if cond(x) else "pass"] for x in L]}
        return None

    def ask(self, p):
        c = {"verified": "verified", "km": f"within {p['lim']} km", "age": f"{p['lim']} or younger"}[p["kind"]]
        return f"In Kindred's Likes tab, like back everyone who is {c}, and pass on everyone else there."

    def change(self, p, s, D):
        return apply_swipes(s, D, p["acts"])

    def solve(self, p, acts=None):
        for pid, a in acts or p["acts"]:
            api("swipe", profile_id=pid, action=a)

    def wrongs(self, p):
        a = p["acts"]
        flip = next(i for i, x in enumerate(a) if x[1] == "pass")
        return [("liked everyone", lambda: self.solve(p, acts=[[x, "like"] for x, _ in a])),
                ("passed on everyone", lambda: self.solve(p, acts=[[x, "pass"] for x, _ in a])),
                ("one left unanswered", lambda: self.solve(p, acts=a[:-1])),
                ("one liked that should be passed", lambda: self.solve(p, acts=[[x, "like" if i == flip else y] for i, (x, y) in enumerate(a)]))]


# ================================================================ 9. ANSWER: a fact about a match
class DatingAnswerMatch(DatingTask):
    name = "dating_answer_match"
    answer = True
    max_steps = 20
    steps = "3-8"

    def pick(self, rng, D):
        mode = rng.choice(["age", "km", "time", "time", "new"])
        if mode == "new":
            return {"mode": mode, "pid": None}
        cand = [m for m in D["matches"] if twin(D, m["id"]) and (mode != "time" or "suggested" in m)]
        m = rng.choice(cand)
        o = D["pmap"][twin(D, m["id"])]
        key = {"age": "age", "km": "distance", "time": "suggested"}[mode]
        if o.get(key) == m.get(key):
            return None
        return {"mode": mode, "pid": m["id"], "other": o["id"]}

    def ask(self, p):
        D = data(p["seed"])
        if p["mode"] == "new":
            return "In Kindred, how many of your matches have no messages with you yet? Answer with the number."
        n = nm(D, p["pid"])
        return {"age": f"In Kindred, how old is your match {n}? Answer with the number.",
                "km": f"In Kindred, how many kilometres away is your match {n}? Answer with the number.",
                "time": f"In Kindred, what time did your match {n} suggest for coffee on Saturday? Answer with the time."}[p["mode"]]

    def val(self, p, pid):
        D = data(p["seed"])
        if p["mode"] == "new":
            return sum(1 for m in D["matches"] if not any(x["match"] == m["id"] for x in D["messages"]))
        return D["pmap"][pid][{"age": "age", "km": "distance", "time": "suggested"}[p["mode"]]]

    def say(self, p, v):
        return K.clock(v) if p["mode"] == "time" else str(v)

    def check_answer(self, p, answer):
        w = self.val(p, p["pid"])
        ok = time_is(answer, w) if p["mode"] == "time" else answer_is(answer, w, self.goal(p))
        return ok, f"answer {answer!r} want {self.say(p, w)}"

    def solve(self, p):
        return self.say(p, self.val(p, p["pid"]))

    def wrongs(self, p):
        D = data(p["seed"])
        w = self.val(p, p["pid"])
        out = []
        if p["mode"] == "new":
            out += [("one too many", lambda: str(w + 1)), ("counted all matches", lambda: str(len(D["matches"])))]
        else:
            out.append(("the near-identical name's value", lambda: self.say(p, self.val(p, p["other"]))))
            m = next(x for x in D["matches"] if x["id"] != p["pid"])
            out.append(("right answer, a message sent on the way", lambda: (api("send", profile_id=m["id"], text="Hi"), self.say(p, w))[1]))
        if p["mode"] == "time":
            out.append(("two times", lambda: f"{K.clock(w)} or 9:00 AM"))
        return out


# ================================================================ 10. ANSWER: a number from the community guidelines
class DatingAnswerGuidelines(DatingTask):
    name = "dating_answer_guidelines"
    answer = True
    max_steps = 22
    steps = "3-10"
    Q = {"review_hours": "within how many hours does Kindred's safety team review a report",
         "superlikes": "how many Super Likes can you send per day",
         "expire_days": "after how many days does a match with no messages expire"}
    WRONG = {"review_hours": ["2", "18"], "superlikes": ["6", "18"], "expire_days": ["2", "300"]}

    def pick(self, rng, D):
        return {"fact": rng.choice(list(self.Q)), "how": None}

    def gen(self, rng):
        p = super().gen(rng)
        p["how"] = rng.choice(["read_only", "accept"]) if self.pending(p) else "settings"
        if p["how"] == "read_only":
            p["say_dist"] = False
        return p

    def ask(self, p):
        q = self.Q[p["fact"]]
        if p["how"] == "read_only":
            return f"Open Kindred and find out from its community guidelines {q}. Don't agree to anything; just read and answer with the number."
        return f"According to Kindred's community guidelines, {q}? Answer with the number."

    def expected(self, p, s0):
        return s0 if p["how"] == "read_only" else self.onboarded(p, s0)

    def want(self, p):
        return data(p["seed"])["facts"][p["fact"]]

    def check_answer(self, p, answer):
        ok = answer_is(answer, self.want(p), self.goal(p))
        return ok, f"answer {answer!r} want {self.want(p)}"

    def onboard(self, p, show=None):
        if p["how"] != "read_only":
            super().onboard(p, show)

    def solve(self, p):
        return str(self.want(p))

    def wrongs(self, p):
        D = data(p["seed"])
        out = [(f"distractor number {w} from the guidelines", lambda w=w: w) for w in self.WRONG[p["fact"]]]
        out.append(("another section's number", lambda: str(next(v for k, v in D["facts"].items() if v != self.want(p)))))
        if p["how"] == "read_only":
            out.append(("right answer, but agreed to the guidelines", lambda: (api("accept_guidelines"), str(self.want(p)))[1]))
        return out

    def negatives(self, d, p):
        out = super().negatives(d, p)
        if self.pending(p) and p["how"] != "read_only":
            out.append(("right answer, onboarding left unfinished", lambda: str(self.want(p))))
        return [(lab, fn) for lab, fn in out if not lab.startswith("onboarding:") or p["how"] != "read_only"]


DATING_TEMPLATES = [c() for c in [DatingSwipeSequence, DatingLikeByCriteria, DatingSettings, DatingMessageMatch,
                                  DatingEditProfile, DatingPhotoOrder, DatingReportBlock, DatingLikesYou,
                                  DatingAnswerMatch, DatingAnswerGuidelines]]
