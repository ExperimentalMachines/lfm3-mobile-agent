"""Round 15 simulated-app tasks: Huddle (simapp "chat": simapps/chat/server.py, launcher label "Huddle", train split),
a messaging + meetings app (chats, groups, reactions, pin/mute/archive, contacts, blocking, meetings with invitations,
notification and privacy settings).

Every template is checked EXACTLY: expected(p, s0) is the full /state after a correct solution, computed from the state
right after setup, so an extra message, a reaction on the wrong message, a meeting at the wrong time or a toggle flipped
on the way fails. Free text (message text, group / meeting titles, status) is compared after the pool's norm() (case,
punctuation and spacing ignored), everything else exactly. Parameters come from huddle.build(seed) (the module the
server loads), so gen() knows the seeded chats, contacts and meetings without a server.

ONBOARDING: on odd seeds Huddle first shows its Terms of Service; "Agree and continue" stays disabled until "I have read
and agree" (at the end of the text) is ticked, and an optional "Share usage diagnostics" switch sits next to it. Every
action is refused until the terms are accepted. On those seeds the goal may say what to do with diagnostics; when it
says nothing, the switch must stay off (its default). Answer tasks: the answer must be right AND the state must equal
expected() (unchanged, plus the accepted terms when the data sits behind them). positive()/negatives() use the server's
/api (validation only: eval/pool/validate_sim_chat.py); eval/pool/validate_sim_ui.py drives the positives through the
real UI on an emulator.
"""
import copy
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "simapps", "chat"))
import huddle as H  # noqa: E402
from simapps_base import SimTask, _diff, sim_api, sim_state  # noqa: E402
from tasks import norm  # noqa: E402

APP = "chat"
TEXT_KEYS = {"text", "title", "status"}
_DATA = {}
NEW_TEXTS = ["Running ten minutes late, start without me", "Can we move our chat to Thursday?",
             "Thanks for the notes, they were really helpful", "I'll bring the projector",
             "Happy birthday! Hope you have a great day", "The report is ready for review",
             "Can you send me the address?", "Leaving now, see you soon", "Great job on the demo today",
             "Are you free for a quick call this afternoon?", "I left the keys at the front desk",
             "Let's grab coffee next week", "Welcome aboard, everyone!", "First meeting is on Thursday evening",
             "Please share your availability for next week", "Don't forget to bring your boots"]
REACTION_NAMES = {"like": "thumbs-up", "love": "heart", "laugh": "laughing", "wow": "surprised", "sad": "sad",
                  "thanks": "folded-hands"}
NOTIF_WORDS = {"messages": "message notifications", "groups": "group notifications", "meetings": "meeting reminders",
               "previews": "message previews", "vibrate": "vibration"}
NEW_STATUSES = ["Back on Monday", "On vacation until the 4th", "At the dentist, back at noon", "Focus time, no calls",
                "Travelling this week", "Working from the Lisbon office"]


def data(seed):
    seed = int(seed)
    if seed not in _DATA:
        if len(_DATA) > 64:
            _DATA.clear()
        d = H.build(seed)
        d["cmap"] = {c["id"]: c for c in d["contacts"]}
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


def nums(s):
    return [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", s or "")]


def answer_is(answer, want, goal):
    """The wanted number is in the answer and every other number in it also appears in the goal."""
    ns, allowed = nums(answer), nums(goal)
    if not any(abs(x - want) < 0.005 for x in ns):
        return False
    return all(abs(x - want) < 0.005 or any(abs(x - a) < 1e-9 for a in allowed) for x in ns)


_TIME = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*([ap])\.?\s*m\b\.?|\b(\d{1,2}):(\d{2})\b", re.I)


def times_in(s):
    """[(set of possible minutes-after-midnight)] for each clock time written in s ("2:30 PM", "14:30", "2pm")."""
    out = []
    for m in _TIME.finditer(s or ""):
        if m.group(3):
            h, mi = int(m.group(1)), int(m.group(2) or 0)
            if 1 <= h <= 12 and mi < 60:
                out.append({(h % 12 + (12 if m.group(3).lower() == "p" else 0)) * 60 + mi})
        else:
            h, mi = int(m.group(4)), int(m.group(5))
            if h < 24 and mi < 60:
                out.append({h * 60 + mi, (h + 12) * 60 + mi} if 1 <= h < 12 else {h * 60 + mi})
    return out


def time_is(answer, hm):
    want = int(hm[:2]) * 60 + int(hm[3:])
    ts = times_in(answer)
    return bool(ts) and all(want in t for t in ts)


def seed_for(rng, pending=None):
    while True:
        s = rng.randint(1000, 999999)
        if pending is None or (s % 2 == 1) == pending:
            return s


# ---------------------------------------------------------------- world helpers (from the seeded data)
def cname(D, cid):
    return D["cmap"][cid]["name"]


def twin(D, cid):
    c = D["cmap"][cid]
    return next((x["id"] for x in D["contacts"] if x["id"] != cid and x["first"] == c["first"]), None)


def dm_of(D, cid):
    return next((cv for cv in D["conversations"] if cv["kind"] == "dm" and cv["contact"] == cid), None)


def conv_of(D, conv_id):
    return next(cv for cv in D["conversations"] if cv["id"] == conv_id)


def where(D, cv):
    """How a goal names a chat."""
    if cv["kind"] == "dm":
        return f"your chat with {cname(D, cv['contact'])}"
    return f"the \"{cv['title']}\" group"


def msgs_of(D, conv_id):
    return [m for m in D["messages"] if m["conv"] == conv_id]


def meeting(D, mid):
    return next(m for m in D["meetings"] if m["id"] == mid)


def meeting_ref(D, m, noun=""):
    """'"Customer call"' (+ noun), plus the organiser when the title is used twice: '"Customer call" meeting from Ben'."""
    dup = sum(x["title"] == m["title"] for x in D["meetings"]) > 1
    t = f"\"{m['title']}\"" + (f" {noun}" if noun else "")
    if not dup:
        return t
    return f"{t} {'that you organise' if m['organizer'] == 'me' else 'from ' + cname(D, m['organizer'])}"


def quote_end(text):
    """A quoted message at the end of a sentence: no second full stop after "...?" or "...!"."""
    return f"\"{text}\"" + ("" if text[-1] in ".?!" else ".")


def say_names(D, ids):
    names = [cname(D, i) for i in ids]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def ok_contacts(D):
    return [c for c in D["contacts"] if not c["blocked"]]


def new_msg(s, conv_id, text):
    s["messages"].append({"id": max(m["id"] for m in s["messages"]) + 1, "conv": conv_id, "from": "me", "text": text,
                          "reaction": None})


def apply_send(s, D, conv_id=None, contact_id=None, text=""):
    """The server's send rules: a new 1:1 chat on the first message, an archived chat comes back to the list."""
    if conv_id is None:
        cv = next((c for c in s["conversations"] if c["kind"] == "dm" and c["members"] == [contact_id]), None)
        if cv is None:
            cv = {"id": max(c["id"] for c in s["conversations"]) + 1, "kind": "dm", "title": cname(D, contact_id),
                  "members": [contact_id], "pinned": False, "muted": None, "archived": False}
            s["conversations"].append(cv)
        conv_id = cv["id"]
    new_msg(s, conv_id, text)
    next(c for c in s["conversations"] if c["id"] == conv_id)["archived"] = False
    return s


def sconv(s, conv_id):
    return next(c for c in s["conversations"] if c["id"] == conv_id)


def smeet(s, mid):
    return next(m for m in s["meetings"] if m["id"] == mid)


def scontact(s, cid):
    return next(c for c in s["contacts"] if c["id"] == cid)


class ChatTask(SimTask):
    simapp = APP
    split = "train"
    answer = False

    # ---- parameters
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
            p["diag"] = rng.random() < 0.35
            p["say_diag"] = p["diag"] or rng.random() < 0.5
        else:
            p["diag"], p["say_diag"] = None, rng.random() < 0.2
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
        if p.get("say_diag"):
            g += (" If Huddle asks you to accept its terms first, accept them and turn on sharing of usage diagnostics."
                  if p.get("diag") else " If Huddle asks you to accept its terms first, accept them without sharing usage diagnostics.")
        return g

    # ---- expected end state
    def onboarded(self, p, s):
        if not s["onboarding"]["accepted"]:
            s["onboarding"] = {"accepted": True, "diagnostics": bool(p.get("diag"))}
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

    # ---- scripted end states (validation only)
    def onboard(self, p, diag=None):
        if not p["_sim0"]["onboarding"]["accepted"]:
            api("accept_terms", diagnostics=bool(p.get("diag")) if diag is None else diag)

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
            out.append(("onboarding: diagnostics switch the other way",
                        lambda: (self.onboard(p, diag=not p.get("diag")), self.solve(p))[1]))
        return out


# ================================================================ 1. send a message (existing / archived / new chat, group)
class ChatSendMessage(ChatTask):
    name = "chat_send_message"
    max_steps = 18
    steps = "3-7"

    def pick(self, rng, D):
        mode = rng.choice(["dm", "dm", "archived", "new", "group"])
        convs = [c for c in D["conversations"] if not D["cmap"].get(c["contact"], {}).get("blocked")]
        if mode == "dm":
            cand = [c for c in convs if c["kind"] == "dm" and not c["archived"] and twin(D, c["contact"])]
        elif mode == "archived":
            cand = [c for c in convs if c["kind"] == "dm" and c["archived"]]
        elif mode == "group":
            cand = [c for c in convs if c["kind"] == "group" and not c["archived"]]
        else:
            cand = [{"contact": c["id"], "kind": "dm", "id": None} for c in ok_contacts(D) if not dm_of(D, c["id"])]
        if not cand:
            return None
        c = rng.choice(cand)
        return {"mode": mode, "conv": c["id"], "contact": c.get("contact"), "text": rng.choice(NEW_TEXTS), "v": rng.randrange(3)}

    def ask(self, p):
        D = data(p["seed"])
        t = p["text"]
        if p["mode"] == "group":
            cv = conv_of(D, p["conv"])
            return [f"In the Huddle group \"{cv['title']}\", post this message: {t}",
                    f"Send \"{t}\" to the \"{cv['title']}\" group in Huddle.",
                    f"Open Huddle and write \"{t}\" in the group chat \"{cv['title']}\"."][p["v"]]
        n = cname(D, p["contact"])
        return [f"In Huddle, send {n} a message saying: {t}", f"Message {n} on Huddle: \"{t}\"",
                f"Use Huddle to text {n} \"{t}\"."][p["v"]]

    def change(self, p, s, D):
        return apply_send(s, D, p["conv"], p["contact"], p["text"])

    def solve(self, p, conv=None, contact=None, text=None, times=1):
        for _ in range(times):
            if (conv or p["conv"]) and contact is None:
                api("send", conv_id=conv or p["conv"], text=text or p["text"])
            else:
                api("send", contact_id=contact or p["contact"], text=text or p["text"])

    def wrongs(self, p):
        D = data(p["seed"])
        out = [("only the first half of the text", lambda: self.solve(p, text=" ".join(p["text"].split()[:len(p["text"].split()) // 2]))),
               ("sent twice", lambda: self.solve(p, times=2))]
        if p["contact"]:
            tw = twin(D, p["contact"])
            if tw and not D["cmap"][tw]["blocked"]:
                out.append(("sent to the contact with the same first name", lambda: self.solve(p, contact=tw)))
        else:
            g = next(c for c in D["conversations"] if c["kind"] == "group" and c["id"] != p["conv"] and not c["archived"])
            out.append(("posted in another group", lambda: self.solve(p, conv=g["id"])))
        return out


# ================================================================ 2. react to (or un-react) a specific message
class ChatReact(ChatTask):
    name = "chat_react_message"
    max_steps = 20
    steps = "4-9"

    def pick(self, rng, D):
        mode = rng.choice(["react", "react", "react", "change", "remove"])
        cv = rng.choice(D["conversations"])
        ms = msgs_of(D, cv["id"])
        texts = [m["text"] for m in ms]
        fact_ids = {f["message"] for f in D["msg_facts"]}
        cand = [(i, m) for i, m in enumerate(ms) if m["from"] != "me" and texts.count(m["text"]) == 1 and m["id"] not in fact_ids
                and i > 0 and ((m["reaction"] is None) == (mode == "react"))]
        if not cand:
            return None
        deep = [x for x in cand if x[0] < len(ms) - 4]
        i, m = rng.choice(deep if deep and rng.random() < 0.65 else cand)
        r = rng.choice([x for x in H.REACTIONS if x != m["reaction"]])
        return {"mode": mode, "conv": cv["id"], "msg": m["id"], "prev": ms[i - 1]["id"], "r": None if mode == "remove" else r}

    def ask(self, p):
        D = data(p["seed"])
        cv = conv_of(D, p["conv"])
        m = next(x for x in D["messages"] if x["id"] == p["msg"])
        who = D["cmap"][m["from"]]["first"] if cv["kind"] == "dm" else cname(D, m["from"])
        if p["mode"] == "remove":
            return f"In Huddle, find {who}'s message \"{m['text']}\" in {where(D, cv)} and remove your reaction from it."
        if p["mode"] == "change":
            return (f"In Huddle, {who}'s message \"{m['text']}\" in {where(D, cv)} has your "
                    f"{REACTION_NAMES[m['reaction']]} reaction. Change it to {H.REACTION_WORDS[p['r']]}.")
        return f"In {where(D, cv)} in Huddle, react with {H.REACTION_WORDS[p['r']]} to {who}'s message {quote_end(m['text'])}"

    def change(self, p, s, D):
        next(m for m in s["messages"] if m["id"] == p["msg"])["reaction"] = p["r"]
        return s

    def solve(self, p, ids=None, r="same"):
        for mid in ids or [p["msg"]]:
            api("react", message_id=mid, reaction=p["r"] if r == "same" else r)

    def wrongs(self, p):
        D = data(p["seed"])
        m = next(x for x in D["messages"] if x["id"] == p["msg"])
        prev = next(x for x in D["messages"] if x["id"] == p["prev"])
        out = [("reacted to the message before it", lambda: self.solve(p, ids=[p["prev"]]))]
        if prev["reaction"] != p["r"]:  # otherwise touching the previous message changes nothing
            out.append(("the right message and the one before it", lambda: self.solve(p, ids=[p["msg"], p["prev"]])))
        if p["mode"] != "remove":
            out.append(("wrong reaction", lambda: self.solve(p, r=next(x for x in H.REACTIONS if x not in (p["r"], m["reaction"])))))
            if p["mode"] == "change":
                out.append(("removed instead of changed", lambda: self.solve(p, r=None)))
        else:
            out.append(("swapped for another reaction", lambda: self.solve(p, r=next(x for x in H.REACTIONS if x != m["reaction"]))))
        return out


# ================================================================ 3. pin / mute / archive / unarchive several chats
class ChatOrganize(ChatTask):
    name = "chat_organize_chats"
    max_steps = 30
    steps = "7-15"
    OPS = ["pin", "unpin", "mute", "unmute", "archive", "unarchive"]

    def pick(self, rng, D):
        ops, used = [], set()
        k = rng.choice([2, 2, 3])
        for op in rng.sample(self.OPS, len(self.OPS)):
            ok = {"pin": lambda c: not c["pinned"] and not c["archived"], "unpin": lambda c: c["pinned"],
                  "mute": lambda c: not c["muted"] and not c["archived"], "unmute": lambda c: bool(c["muted"]),
                  "archive": lambda c: not c["archived"], "unarchive": lambda c: c["archived"]}[op]
            cand = [c for c in D["conversations"] if ok(c) and c["id"] not in used]
            twins = [c for c in cand if c["kind"] == "dm" and twin(D, c["contact"]) and dm_of(D, twin(D, c["contact"]))]
            if not cand:
                continue
            c = rng.choice(twins if twins and rng.random() < 0.6 else cand)
            used.add(c["id"])
            ops.append({"op": op, "conv": c["id"], "mute": rng.choice([m for m, _ in H.MUTES]) if op == "mute" else None})
            if len(ops) == k:
                break
        return {"ops": ops} if len(ops) >= 2 else None

    def phrase(self, D, o):
        cv = conv_of(D, o["conv"])
        w = where(D, cv)
        return {"pin": f"pin {w}", "unpin": f"unpin {w}", "mute": f"mute {w} {H.MUTE_WORDS.get(o['mute'], '')}",
                "unmute": f"unmute {w}", "archive": f"archive {w}", "unarchive": f"move {w} out of the archive"}[o["op"]]

    def ask(self, p):
        D = data(p["seed"])
        parts = [self.phrase(D, o) for o in p["ops"]]
        return "In Huddle, " + (", ".join(parts[:-1]) + ", and " + parts[-1] if len(parts) > 2 else " and ".join(parts)) + "."

    def change(self, p, s, D):
        for o in p["ops"]:
            c = sconv(s, o["conv"])
            if o["op"] in ("pin", "unpin"):
                c["pinned"] = o["op"] == "pin"
            elif o["op"] in ("mute", "unmute"):
                c["muted"] = o["mute"]
            else:
                c["archived"] = o["op"] == "archive"
                if c["archived"]:
                    c["pinned"] = False
        return s

    def do(self, o, conv=None, mute=None):
        cid = conv or o["conv"]
        if o["op"] in ("pin", "unpin"):
            api("conv_pin", conv_id=cid, on=o["op"] == "pin")
        elif o["op"] == "mute":
            api("conv_mute", conv_id=cid, mute=mute or o["mute"])
        elif o["op"] == "unmute":
            api("conv_mute", conv_id=cid, mute=None)
        else:
            api("conv_archive", conv_id=cid, on=o["op"] == "archive")

    def solve(self, p, skip=None, alt=None):
        for i, o in enumerate(p["ops"]):
            if i == skip:
                continue
            self.do(o, **(alt or {}).get(i, {}))

    def wrongs(self, p):
        D = data(p["seed"])
        out = [("last change missing", lambda: self.solve(p, skip=len(p["ops"]) - 1))]
        for i, o in enumerate(p["ops"]):
            if o["op"] == "mute":
                out.append(("wrong mute duration", lambda i=i, o=o: self.solve(p, alt={i: {"mute": next(m for m, _ in H.MUTES if m != o["mute"])}})))
            cv = conv_of(D, o["conv"])
            if cv["kind"] == "dm":
                tw = twin(D, cv["contact"])
                tc = dm_of(D, tw) if tw else None
                if tc and tc["id"] not in [x["conv"] for x in p["ops"]]:
                    out.append((f"{o['op']} applied to the near-identical name", lambda i=i, tc=tc: self.solve(p, alt={i: {"conv": tc["id"]}})))
        extra = next((c for c in D["conversations"] if not c["pinned"] and not c["archived"] and c["id"] not in [x["conv"] for x in p["ops"]]), None)
        if extra:
            out.append(("an extra chat pinned", lambda: (self.solve(p), api("conv_pin", conv_id=extra["id"], on=True))))
        return out


# ================================================================ 4. create a group (+ first message)
class ChatCreateGroup(ChatTask):
    name = "chat_create_group"
    max_steps = 35
    steps = "12-20"

    def pick(self, rng, D):
        ok = ok_contacts(D)
        with_twin = [c for c in ok if twin(D, c["id"])]
        k = rng.choice([2, 3, 3, 4])
        mem = [rng.choice(with_twin)["id"]]
        mem += [c["id"] for c in rng.sample([c for c in ok if c["id"] not in mem and c["id"] != twin(D, mem[0])], k - 1)]
        title = rng.choice([t for t in H.NEW_GROUP_NAMES if t not in {c["title"] for c in D["conversations"]}])
        return {"title": title, "members": sorted(mem), "order": mem, "text": rng.choice(NEW_TEXTS) if rng.random() < 0.7 else None}

    def ask(self, p):
        D = data(p["seed"])
        g = f"Create a Huddle group called \"{p['title']}\" with {say_names(D, p['order'])}"
        return g + (f", then send \"{p['text']}\" in it." if p["text"] else ".")

    def change(self, p, s, D):
        cid = max(c["id"] for c in s["conversations"]) + 1
        s["conversations"].append({"id": cid, "kind": "group", "title": p["title"], "members": p["members"], "pinned": False,
                                   "muted": None, "archived": False})
        if p["text"]:
            new_msg(s, cid, p["text"])
        return s

    def solve(self, p, members=None, title=None, text="same"):
        cid = api("group_create", title=title or p["title"], members=members or p["members"])["conv_id"]
        t = p["text"] if text == "same" else text
        if t:
            api("send", conv_id=cid, text=t)

    def wrongs(self, p):
        D = data(p["seed"])
        m0 = p["order"][0]
        tw = twin(D, m0)
        others = [c["id"] for c in ok_contacts(D) if c["id"] not in p["members"] and c["id"] != tw]
        out = [("a member left out", lambda: self.solve(p, members=p["members"][:-1]))] if len(p["members"]) > 2 else []
        out += [("an extra member", lambda: self.solve(p, members=p["members"] + [others[0]])),
               ("wrong group name", lambda: self.solve(p, title=next(t for t in H.NEW_GROUP_NAMES if t != p["title"])))]
        if tw and not D["cmap"][tw]["blocked"]:
            out.append(("member with the same first name instead", lambda: self.solve(p, members=sorted([tw] + [m for m in p["members"] if m != m0]))))
        if p["text"]:
            out.append(("group created, message not sent", lambda: self.solve(p, text=None)))
        return out


# ================================================================ 5. schedule a meeting (form: people, calendar, time list)
class ChatScheduleMeeting(ChatTask):
    name = "chat_schedule_meeting"
    max_steps = 40
    steps = "14-24"

    def pick(self, rng, D):
        ok = ok_contacts(D)
        with_twin = [c for c in ok if twin(D, c["id"])]
        k = rng.choice([1, 2, 2, 3])
        ppl = [rng.choice(with_twin)["id"]]
        ppl += [c["id"] for c in rng.sample([c for c in ok if c["id"] not in ppl and c["id"] != twin(D, ppl[0])], k - 1)]
        today = H.dt.date.fromisoformat(D["today"])
        day = today + H.dt.timedelta(days=rng.randint(1, 20))
        if day.isoformat() > D["last_day"]:
            return None
        start = rng.choice([t for t in H.START_TIMES if "08:00" <= t <= "18:00" and (t.endswith("00") or t.endswith("30") or rng.random() < 0.3)])
        rem = rng.choice([None, None, 0, 5, 15, 30, 60])
        title = rng.choice([t for t in H.NEW_MEETING_TITLES if t not in {m["title"] for m in D["meetings"]}])
        return {"title": title, "people": sorted(ppl), "order": ppl, "date": day.isoformat(), "start": start,
                "duration": rng.choice(H.DURATIONS), "reminder": rem, "v": rng.randrange(2)}

    def ask(self, p):
        D = data(p["seed"])
        rem = "" if p["reminder"] is None else (" with no reminder" if p["reminder"] == 0 else f" with a reminder {p['reminder']} minutes before" if p["reminder"] < 60 else " with a reminder 1 hour before")
        when = f"on {H.day_label(p['date'], long=True)} at {H.clock(p['start'])}"
        if p["v"]:
            return (f"In Huddle, set up a meeting called \"{p['title']}\" {when}. It should last {H.duration_words(p['duration'])}"
                    f" and include {say_names(D, p['order'])}{rem}.")
        dur = {60: "one-hour", 120: "two-hour"}.get(p["duration"], f"{p['duration']}-minute")
        return f"Schedule a {dur} Huddle meeting \"{p['title']}\" with {say_names(D, p['order'])} {when}{rem}."

    def change(self, p, s, D):
        s["meetings"].append({"id": max(m["id"] for m in s["meetings"]) + 1, "title": p["title"], "organizer": "me",
                              "participants": p["people"], "date": p["date"], "start": p["start"], "duration": p["duration"],
                              "reminder": H.DEFAULT_REMINDER if p["reminder"] is None else p["reminder"], "rsvp": "organizer"})
        return s

    def solve(self, p, times=1, **kw):
        v = {"title": p["title"], "participants": p["people"], "date": p["date"], "start": p["start"], "duration": p["duration"],
             "reminder": H.DEFAULT_REMINDER if p["reminder"] is None else p["reminder"]}
        v.update(kw)
        for _ in range(times):
            api("meeting_save", id=None, **v)

    def wrongs(self, p):
        D = data(p["seed"])
        d7 = (H.dt.date.fromisoformat(p["date"]) + H.dt.timedelta(days=7)).isoformat()
        out = [("a week later", lambda: self.solve(p, date=d7) if d7 <= D["last_day"] else self.solve(p, date=(H.dt.date.fromisoformat(p["date"]) - H.dt.timedelta(days=1)).isoformat())),
               ("half an hour later", lambda: self.solve(p, start=H.add_minutes(p["start"], 30))),
               ("wrong duration", lambda: self.solve(p, duration=next(d for d in H.DURATIONS if d != p["duration"]))),
               ("scheduled twice", lambda: self.solve(p, times=2))]
        h = int(p["start"][:2])
        alt = f"{(h + 12) % 24:02d}{p['start'][2:]}"
        if alt in H.START_TIMES:
            out.append(("AM/PM mixed up", lambda: self.solve(p, start=alt)))
        if len(p["people"]) > 1:
            out.append(("a person left out", lambda: self.solve(p, participants=p["people"][1:])))
        tw = twin(D, p["order"][0])
        if tw and not D["cmap"][tw]["blocked"]:
            out.append(("person with the same first name invited", lambda: self.solve(p, participants=sorted([tw] + [x for x in p["people"] if x != p["order"][0]]))))
        if p["reminder"] is not None and p["reminder"] != H.DEFAULT_REMINDER:
            out.append(("default reminder kept", lambda: self.solve(p, reminder=H.DEFAULT_REMINDER)))
        return out


# ================================================================ 6. answer meeting invitations
class ChatRSVP(ChatTask):
    name = "chat_rsvp_invites"
    max_steps = 25
    steps = "5-12"

    def pick(self, rng, D):
        pend = [m for m in D["meetings"] if m["rsvp"] == "pending"]
        if len(pend) < 2:
            return None
        k = min(len(pend), rng.choice([2, 2, 3]))
        ms = rng.sample(pend, k)
        acts = [rng.choice(["accepted", "accepted", "maybe", "declined", "declined"]) for _ in ms]
        if len(set(acts)) == 1:
            acts[-1] = "declined" if acts[0] != "declined" else "accepted"
        return {"ans": [[m["id"], a] for m, a in zip(ms, acts)]}

    def ask(self, p):
        D = data(p["seed"])
        word = {"accepted": "accept", "maybe": "answer maybe to", "declined": "decline"}
        parts = [f"{word[a]} {meeting_ref(D, meeting(D, mid))}" for mid, a in p["ans"]]
        return "In Huddle's meeting invitations, " + (", ".join(parts[:-1]) + ", and " + parts[-1] if len(parts) > 2 else " and ".join(parts)) + "."

    def change(self, p, s, D):
        for mid, a in p["ans"]:
            smeet(s, mid)["rsvp"] = a
        return s

    def solve(self, p, ans=None):
        for mid, a in ans or p["ans"]:
            api("meeting_rsvp", id=mid, rsvp=a)

    def wrongs(self, p):
        D = data(p["seed"])
        ans = p["ans"]
        out = [("last invitation left unanswered", lambda: self.solve(p, ans=ans[:-1])),
               ("answers swapped", lambda: self.solve(p, ans=[[ans[0][0], ans[1][1]], [ans[1][0], ans[0][1]]] + ans[2:]) if ans[0][1] != ans[1][1] else self.solve(p, ans=[[ans[0][0], "maybe" if ans[0][1] != "maybe" else "accepted"]] + ans[1:])),
               ("accepted everything pending", lambda: self.solve(p, ans=[[m["id"], "accepted"] for m in D["meetings"] if m["rsvp"] == "pending"]))]
        for mid, a in ans:
            m = meeting(D, mid)
            other = next((x for x in D["meetings"] if x["title"] == m["title"] and x["id"] != mid and x["organizer"] != "me"), None)
            if other:
                out.append(("answered the other meeting with the same title", lambda other=other, a=a: self.solve(p, ans=[[other["id"], a if a != other["rsvp"] else ("maybe" if a != "maybe" else "accepted")]] + [x for x in ans if x[0] != mid])))
        return out


# ================================================================ 7. change one of your meetings (move / invite / cancel / reminder)
class ChatEditMeeting(ChatTask):
    name = "chat_edit_meeting"
    max_steps = 30
    steps = "5-16"

    def pick(self, rng, D):
        mine = [m for m in D["meetings"] if m["organizer"] == "me"]
        mode = rng.choice(["move", "move", "invite", "cancel", "reminder"])
        if mode == "reminder":
            cand = [m for m in D["meetings"] if m["organizer"] != "me" and m["rsvp"] in ("accepted", "maybe")]
            if not cand:
                return None
            m = rng.choice(cand)
            return {"mode": mode, "mid": m["id"], "reminder": rng.choice([r for r in H.REMINDERS if r != m["reminder"]])}
        m = rng.choice(mine)
        if mode == "cancel":
            return {"mode": mode, "mid": m["id"]}
        if mode == "invite":
            ok = [c for c in ok_contacts(D) if c["id"] not in m["participants"] and twin(D, c["id"]) not in (None,)]
            if not ok:
                return None
            return {"mode": mode, "mid": m["id"], "add": rng.choice(ok)["id"]}
        today = H.dt.date.fromisoformat(D["today"])
        day = (today + H.dt.timedelta(days=rng.randint(1, 15))).isoformat()
        start = rng.choice([t for t in H.START_TIMES if "08:00" <= t <= "18:00" and t[3:] in ("00", "30")])
        new = {"date": day if rng.random() < 0.75 else m["date"], "start": start if rng.random() < 0.85 else m["start"],
               "duration": rng.choice(H.DURATIONS) if rng.random() < 0.5 else m["duration"]}
        if (new["date"], new["start"], new["duration"]) == (m["date"], m["start"], m["duration"]) or new["date"] > D["last_day"] \
                or (new["date"] == D["today"] and new["start"] <= H.NOW_HM):
            return None
        return {"mode": mode, "mid": m["id"], "new": new}

    def ask(self, p):
        D = data(p["seed"])
        m = meeting(D, p["mid"])
        ref = meeting_ref(D, m, "meeting")
        if p["mode"] == "cancel":
            return f"Cancel your {ref} in Huddle."
        if p["mode"] == "invite":
            return f"In Huddle, add {cname(D, p['add'])} to your {ref}. Keep everything else about it the same."
        if p["mode"] == "reminder":
            r = p["reminder"]
            return (f"In Huddle, set the reminder for the {ref} to "
                    f"{'none' if r == 0 else (str(r) + ' minutes before' if r < 60 else '1 hour before')}.")
        n = p["new"]
        parts = []
        if n["date"] != m["date"] or n["start"] != m["start"]:
            parts.append(f"move it to {H.day_label(n['date'], long=True)} at {H.clock(n['start'])}" if n["date"] != m["date"]
                         else f"move it to {H.clock(n['start'])} on the same day")
        if n["duration"] != m["duration"]:
            parts.append(f"make it {H.duration_words(n['duration'])} long")
        return f"In Huddle, change your {ref}: {' and '.join(parts)}."

    def change(self, p, s, D):
        if p["mode"] == "cancel":
            s["meetings"] = [m for m in s["meetings"] if m["id"] != p["mid"]]
        elif p["mode"] == "invite":
            m = smeet(s, p["mid"])
            m["participants"] = sorted(m["participants"] + [p["add"]])
        elif p["mode"] == "reminder":
            smeet(s, p["mid"])["reminder"] = p["reminder"]
        else:
            smeet(s, p["mid"]).update(p["new"])
        return s

    def save(self, p, mid, **kw):
        m = meeting(data(p["seed"]), mid)
        v = {k: m[k] for k in ("title", "participants", "date", "start", "duration", "reminder")}
        v.update(kw)
        api("meeting_save", id=mid, **v)

    def solve(self, p, mid=None, **kw):
        mid = mid or p["mid"]
        if p["mode"] == "cancel":
            api("meeting_cancel", id=mid)
        elif p["mode"] == "invite":
            self.save(p, mid, participants=sorted(meeting(data(p["seed"]), mid)["participants"] + [kw.get("add", p["add"])]))
        elif p["mode"] == "reminder":
            api("meeting_reminder", id=mid, reminder=kw.get("reminder", p["reminder"]))
        else:
            v = dict(p["new"])
            v.update(kw)
            self.save(p, mid, **v)

    def wrongs(self, p):
        D = data(p["seed"])
        mine = [m for m in D["meetings"] if m["organizer"] == "me" and m["id"] != p["mid"]]
        out = []
        if p["mode"] == "cancel":
            out.append(("cancelled another of your meetings", lambda: self.solve(p, mid=mine[0]["id"])))
        elif p["mode"] == "invite":
            tw = twin(D, p["add"])
            if tw and not D["cmap"][tw]["blocked"] and tw not in meeting(D, p["mid"])["participants"]:
                out.append(("invited the person with the same first name", lambda: self.solve(p, add=tw)))
            out.append(("added to another meeting", lambda: self.solve(p, mid=mine[0]["id"])))
        elif p["mode"] == "reminder":
            out.append(("wrong reminder", lambda: self.solve(p, reminder=next(r for r in H.REMINDERS if r not in (p["reminder"], meeting(D, p["mid"])["reminder"])))))
        else:
            n = p["new"]
            out.append(("half an hour off", lambda: self.solve(p, start=H.add_minutes(n["start"], 30))))
            m = meeting(D, p["mid"])
            if n["duration"] != m["duration"]:
                out.append(("duration unchanged", lambda: self.solve(p, duration=m["duration"])))
            if n["date"] != m["date"]:
                out.append(("date unchanged", lambda: self.solve(p, date=m["date"])))
            out.append(("cancelled instead of moved", lambda: api("meeting_cancel", id=p["mid"])))
        return out


# ================================================================ 8. notification settings + quiet hours
class ChatNotifications(ChatTask):
    name = "chat_notification_settings"
    max_steps = 30
    steps = "7-16"

    def pick(self, rng, D):
        n = D["notifications"]
        ch = []
        for k in rng.sample(H.NOTIF_KEYS, rng.choice([1, 1, 2])):
            ch.append({"k": k, "v": not n[k]})
        if rng.random() < 0.55:
            ch.append({"k": "sound", "v": rng.choice([x for x in H.SOUNDS if x != n["sound"]])})
        q = n["quiet"]
        if not q["enabled"] or rng.random() < 0.7:
            st = rng.choice([t for t in H.QUIET_TIMES if "20:00" <= t <= "23:30" and t != q["start"]])
            en = rng.choice([t for t in H.QUIET_TIMES if "05:30" <= t <= "09:00" and t != q["end"]])
            ch.append({"k": "quiet", "v": {"enabled": True, "start": st, "end": en if rng.random() < 0.8 else q["end"]}})
        else:
            ch.append({"k": "quiet", "v": {"enabled": False, "start": q["start"], "end": q["end"]}})
        rng.shuffle(ch)
        return {"ch": ch}

    def phrase(self, D, c):
        if c["k"] == "sound":
            return f"change the notification sound to {c['v']}"
        if c["k"] == "quiet":
            q0 = D["notifications"]["quiet"]
            if not c["v"]["enabled"]:
                return "turn off quiet hours"
            on = "turn on quiet hours" if not q0["enabled"] else "set quiet hours"
            if c["v"]["end"] == q0["end"]:
                return f"{on} starting at {H.clock(c['v']['start'])} (keep the end time)"
            return f"{on} from {H.clock(c['v']['start'])} to {H.clock(c['v']['end'])}"
        return f"turn {'on' if c['v'] else 'off'} {NOTIF_WORDS[c['k']]}"

    def ask(self, p):
        D = data(p["seed"])
        parts = [self.phrase(D, c) for c in p["ch"]]
        return "In Huddle's notification settings, " + (", ".join(parts[:-1]) + ", and " + parts[-1] if len(parts) > 2 else " and ".join(parts)) + "."

    def change(self, p, s, D):
        for c in p["ch"]:
            if c["k"] == "quiet":
                s["notifications"]["quiet"] = dict(c["v"])
            else:
                s["notifications"][c["k"]] = c["v"]
        return s

    def solve(self, p, skip=None, alt=None):
        q0 = p["_sim0"]["notifications"]["quiet"]
        for i, c in enumerate(p["ch"]):
            if i == skip:
                continue
            v = (alt or {}).get(i, c["v"])
            if c["k"] == "quiet":
                if v["enabled"] and not q0["enabled"]:
                    api("notif_set", key="quiet_enabled", value=True)
                if v["enabled"]:
                    if v["start"] != q0["start"]:
                        api("notif_set", key="quiet_start", value=v["start"])
                    if v["end"] != q0["end"]:
                        api("notif_set", key="quiet_end", value=v["end"])
                elif q0["enabled"]:
                    api("notif_set", key="quiet_enabled", value=False)
            else:
                api("notif_set", key=c["k"], value=v)

    def wrongs(self, p):
        out = [("first change missing", lambda: self.solve(p, skip=0))]
        for i, c in enumerate(p["ch"]):
            if c["k"] == "quiet" and c["v"]["enabled"]:
                out.append(("quiet hours start 30 minutes off", lambda i=i, c=c: self.solve(p, alt={i: dict(c["v"], start=H.add_minutes(c["v"]["start"], 30))})))
                out.append(("quiet hours start AM/PM mixed up", lambda i=i, c=c: self.solve(p, alt={i: dict(c["v"], start=f"{(int(c['v']['start'][:2]) + 12) % 24:02d}{c['v']['start'][2:]}")})))
            if c["k"] == "sound":
                out.append(("wrong sound", lambda i=i, c=c: self.solve(p, alt={i: next(x for x in H.SOUNDS if x not in (c["v"], data(p["seed"])["notifications"]["sound"]))})))
        other = next(k for k in H.NOTIF_KEYS if k not in [c["k"] for c in p["ch"]])
        out.append(("an extra switch flipped", lambda: (self.solve(p), api("notif_set", key=other, value=not p["_sim0"]["notifications"][other]))))
        return out


# ================================================================ 9. status, privacy, blocking
class ChatPrivacyBlock(ChatTask):
    name = "chat_privacy_block"
    max_steps = 30
    steps = "6-14"

    def pick(self, rng, D):
        pr = D["profile"]
        ch = []
        pool = ["status", "receipts", "lastseen", "block", "block", "unblock", "fav"]
        for k in rng.sample(pool, rng.choice([2, 3])):
            if any(c["k"] == k for c in ch) or (k in ("block", "unblock") and any(c["k"] in ("block", "unblock") for c in ch)):
                continue
            if k == "status":
                ch.append({"k": k, "v": rng.choice(NEW_STATUSES)})
            elif k == "receipts":
                ch.append({"k": k, "v": not pr["read_receipts"]})
            elif k == "lastseen":
                ch.append({"k": k, "v": rng.choice([x for x in H.LAST_SEEN if x != pr["last_seen"]])})
            elif k == "block":
                cand = [c for c in ok_contacts(D) if twin(D, c["id"]) and not D["cmap"][twin(D, c["id"])]["blocked"]]
                ch.append({"k": k, "v": rng.choice(cand)["id"]})
            elif k == "unblock":
                ch.append({"k": k, "v": next(c["id"] for c in D["contacts"] if c["blocked"])})
            else:
                c = rng.choice(ok_contacts(D))
                ch.append({"k": k, "v": c["id"], "on": not c["favorite"]})
        return {"ch": ch} if len(ch) >= 2 else None

    def phrase(self, D, c):
        if c["k"] == "status":
            return f"set your status to \"{c['v']}\""
        if c["k"] == "receipts":
            return f"turn {'on' if c['v'] else 'off'} read receipts"
        if c["k"] == "lastseen":
            return f"let {'everyone' if c['v'] == 'everyone' else 'only your contacts' if c['v'] == 'contacts' else 'nobody'} see your last seen time"
        if c["k"] == "block":
            return f"block {cname(D, c['v'])}"
        if c["k"] == "unblock":
            return f"unblock {cname(D, c['v'])}"
        return f"{'add' if c['on'] else 'remove'} {cname(D, c['v'])} {'to' if c['on'] else 'from'} your favourites"

    def ask(self, p):
        D = data(p["seed"])
        parts = [self.phrase(D, c) for c in p["ch"]]
        return "In Huddle, " + (", ".join(parts[:-1]) + ", and " + parts[-1] if len(parts) > 2 else " and ".join(parts)) + "."

    def change(self, p, s, D):
        for c in p["ch"]:
            if c["k"] == "status":
                s["profile"]["status"] = c["v"]
            elif c["k"] == "receipts":
                s["profile"]["read_receipts"] = c["v"]
            elif c["k"] == "lastseen":
                s["profile"]["last_seen"] = c["v"]
            elif c["k"] in ("block", "unblock"):
                scontact(s, c["v"])["blocked"] = c["k"] == "block"
            else:
                scontact(s, c["v"])["favorite"] = c["on"]
        return s

    def do(self, c, v=None):
        v = c["v"] if v is None else v
        if c["k"] == "status":
            api("profile_set", status=v)
        elif c["k"] == "receipts":
            api("privacy_set", read_receipts=v)
        elif c["k"] == "lastseen":
            api("privacy_set", last_seen=v)
        elif c["k"] in ("block", "unblock"):
            api("contact_block", contact_id=v, on=c["k"] == "block")
        else:
            api("contact_favorite", contact_id=v, on=c["on"])

    def solve(self, p, skip=None, alt=None):
        for i, c in enumerate(p["ch"]):
            if i != skip:
                self.do(c, (alt or {}).get(i))

    def wrongs(self, p):
        D = data(p["seed"])
        out = [("last change missing", lambda: self.solve(p, skip=len(p["ch"]) - 1))]
        for i, c in enumerate(p["ch"]):
            if c["k"] == "status":
                out.append(("new status added after the old one", lambda i=i, c=c: self.solve(p, alt={i: D["profile"]["status"] + " " + c["v"]})))
            if c["k"] == "block":
                out.append(("blocked the contact with the same first name", lambda i=i, c=c: self.solve(p, alt={i: twin(D, c["v"])})))
            if c["k"] == "lastseen":
                out.append(("wrong last-seen choice", lambda i=i, c=c: self.solve(p, alt={i: next(x for x in H.LAST_SEEN if x not in (c["v"], D["profile"]["last_seen"]))})))
        return out


# ================================================================ 10. ANSWER: a meeting's time / length / size
class ChatAnswerMeeting(ChatTask):
    name = "chat_answer_meeting"
    answer = True
    max_steps = 20
    steps = "3-8"

    def pick(self, rng, D):
        mode = rng.choice(["time", "time", "minutes", "people", "next_with"])
        if mode == "next_with":
            counts = {}
            for m in [x for x in D["meetings"] if x["rsvp"] != "declined"]:
                for g in m["participants"] + ([m["organizer"]] if m["organizer"] != "me" else []):
                    counts.setdefault(g, []).append(m)
            cand = [(g, ms) for g, ms in counts.items() if len(ms) >= 2]
            if not cand:
                return None
            g, ms = rng.choice(cand)
            ms = sorted(ms, key=lambda m: (m["date"], m["start"]))
            if ms[0]["start"] == ms[1]["start"]:
                return None
            return {"mode": mode, "who": g, "mid": ms[0]["id"], "other": ms[1]["id"]}
        dup = [m for m in D["meetings"] if sum(x["title"] == m["title"] for x in D["meetings"]) > 1]
        m = rng.choice(dup if dup and rng.random() < 0.4 else D["meetings"])
        other = next((x for x in D["meetings"] if x["title"] == m["title"] and x["id"] != m["id"]), None)
        return {"mode": mode, "mid": m["id"], "other": other["id"] if other else None}

    def ask(self, p):
        D = data(p["seed"])
        m = meeting(D, p["mid"])
        ref = meeting_ref(D, m, "meeting")
        if p["mode"] == "next_with":
            return f"In Huddle, at what time does your next meeting with {cname(D, p['who'])} start? Answer with the time."
        if p["mode"] == "time":
            return f"In Huddle, what time does the {ref} start? Answer with the time."
        if p["mode"] == "minutes":
            return f"In Huddle, how many minutes long is the {ref}? Answer with the number of minutes."
        return f"In Huddle, how many people are in the {ref}, counting you? Answer with the number."

    def want(self, p):
        m = meeting(data(p["seed"]), p["mid"])
        return {"time": m["start"], "next_with": m["start"], "minutes": m["duration"], "people": H.meeting_people(m)}[p["mode"]]

    def say(self, p, v):
        return H.clock(v) if p["mode"] in ("time", "next_with") else str(v)

    def check_answer(self, p, answer):
        w = self.want(p)
        ok = time_is(answer, w) if p["mode"] in ("time", "next_with") else answer_is(answer, w, self.goal(p))
        return ok, f"answer {answer!r} want {self.say(p, w)}"

    def solve(self, p):
        return self.say(p, self.want(p))

    def wrongs(self, p):
        D = data(p["seed"])
        m = meeting(D, p["mid"])
        w = self.want(p)
        out = []
        if p["other"]:
            o = meeting(D, p["other"])
            ov = {"time": o["start"], "next_with": o["start"], "minutes": o["duration"], "people": H.meeting_people(o)}[p["mode"]]
            if ov != w:
                out.append(("the other meeting's value", lambda: self.say(p, ov)))
        if p["mode"] in ("time", "next_with"):
            out.append(("the end time", lambda: H.clock(H.add_minutes(m["start"], m["duration"]))))
            out.append(("two times", lambda: f"{H.clock(w)} or {H.clock(H.add_minutes(w, 60))}"))
        elif p["mode"] == "people":
            out.append(("forgot to count yourself", lambda: str(w - 1)))
        else:
            out.append(("in hours", lambda: str(m["duration"] / 60) if m["duration"] % 60 else str(m["duration"] // 60)))
        pend = next((x for x in D["meetings"] if x["rsvp"] == "pending"), None)
        if pend:
            out.append(("right answer, an invitation accepted on the way", lambda: (api("meeting_rsvp", id=pend["id"], rsvp="accepted"), self.say(p, w))[1]))
        return out


# ================================================================ 11. ANSWER: a number someone sent (or a Terms fact)
class ChatAnswerMessage(ChatTask):
    name = "chat_answer_message"
    answer = True
    max_steps = 22
    steps = "3-10"
    TERMS_Q = {"group_max": "how many members can a Huddle group have at most",
               "meeting_max": "how many people can a meeting invitation include at most",
               "deleted_days": "for how many days do messages of a deleted chat stay recoverable",
               "diag_days": "for how many days does Huddle keep shared usage diagnostics"}
    TERMS_WRONG = {"group_max": ["100", "16"], "meeting_max": ["24", "100"], "deleted_days": ["30", "24"], "diag_days": ["30", "3"]}

    def pick(self, rng, D):
        mode = rng.choice(["dm", "dm", "group", "terms"])
        if mode == "terms":
            return {"mode": mode, "fact": rng.choice(list(self.TERMS_Q)), "how": None}
        fs = [f for f in D["msg_facts"] if (conv_of(D, f["conv"])["kind"] == "dm") == (mode == "dm")]
        f = rng.choice(fs)
        other = next(x for x in D["msg_facts"] if x["kind"] == f["kind"] and x is not f)
        return {"mode": mode, "conv": f["conv"], "sender": f["sender"], "kind": f["kind"], "value": f["value"], "other": other["value"]}

    def gen(self, rng):
        p = super().gen(rng)
        if p["mode"] == "terms":
            p["how"] = rng.choice(["read_only", "accept"]) if self.pending(p) else "settings"
            if p["how"] == "read_only":
                p["say_diag"] = False
        return p

    def ask(self, p):
        D = data(p["seed"])
        if p["mode"] == "terms":
            q = self.TERMS_Q[p["fact"]]
            if p["how"] == "read_only":
                return f"Open Huddle and find out from its Terms of Service {q}. Do not accept the terms; just read them and answer with the number."
            return f"According to Huddle's Terms of Service, {q}? Answer with the number."
        what = H.FACTS[p["kind"]][2]
        if p["mode"] == "dm":
            return f"In Huddle, what is {what} that {cname(D, p['sender'])} sent you? Answer with the number."
        return (f"In the Huddle group \"{conv_of(D, p['conv'])['title']}\", {cname(D, p['sender'])} posted {what}. "
                "What is it? Answer with the number.")

    def expected(self, p, s0):
        return s0 if p.get("how") == "read_only" else self.onboarded(p, s0)

    def want(self, p):
        return data(p["seed"])["facts"][p["fact"]] if p["mode"] == "terms" else int(p["value"])

    def check_answer(self, p, answer):
        ok = answer_is(answer, self.want(p), self.goal(p))
        return ok, f"answer {answer!r} want {self.want(p)}"

    def onboard(self, p, diag=None):
        if p.get("how") != "read_only":
            super().onboard(p, diag)

    def solve(self, p):
        return str(self.want(p))

    def wrongs(self, p):
        D = data(p["seed"])
        out = [("two numbers", lambda: f"{self.want(p)} or {int(self.want(p)) + 1}")]
        if p["mode"] == "terms":
            out += [(f"distractor number {w} from the terms", lambda w=w: w) for w in self.TERMS_WRONG[p["fact"]]]
            other = next(v for k, v in D["facts"].items() if v != self.want(p))
            out.append(("another clause's number", lambda: str(other)))
            if p["how"] == "read_only":
                out.append(("right answer, but accepted the terms", lambda: (super(ChatAnswerMessage, self).onboard(p), str(self.want(p)))[1]))
        else:
            out.append(("the same kind of number from the other chat", lambda: p["other"]))
            out.append(("right answer, a reaction added on the way", lambda: (api("react", message_id=next(m["id"] for m in D["messages"] if m["conv"] == p["conv"] and m["reaction"] is None), reaction="like"), str(self.want(p)))[1]))
        if self.pending(p) and p.get("how") != "read_only":
            out.append(("right answer, terms left unaccepted", None))
        return [(lab, fn) for lab, fn in out if fn is not None]

    def negatives(self, d, p):
        out = super().negatives(d, p)
        if self.pending(p) and p.get("how") != "read_only":
            out.append(("right answer, terms left unaccepted", lambda: str(self.want(p))))
        return [(lab, fn) for lab, fn in out if not lab.startswith("onboarding:") or p.get("how") != "read_only"]


CHAT_TEMPLATES = [c() for c in [ChatSendMessage, ChatReact, ChatOrganize, ChatCreateGroup, ChatScheduleMeeting, ChatRSVP,
                                ChatEditMeeting, ChatNotifications, ChatPrivacyBlock, ChatAnswerMeeting, ChatAnswerMessage]]
