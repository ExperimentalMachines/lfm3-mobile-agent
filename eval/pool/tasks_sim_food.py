"""Round 15 held-out APP CATEGORY: Forkful, a simulated food-delivery web app (simapps/food/server.py; launcher
label "Forkful", port 18503, split "heldout_app"). The agent never trains on a food-delivery app; these templates
measure whether it carries over to one. Each check compares the server's full /state with the EXACT state a correct
solution leaves (expected(p, s0)); free text (notes, comments, address fields) is compared after the pool's norm()
(case, punctuation and spacing ignored), everything else exactly. Pricing is re-implemented here, not imported, so
the server's arithmetic is checked too.

First run (owner request 2026-11-29): for about half of the seeds Forkful starts with its onboarding pending (a long
Terms of Service screen whose Continue button needs a scroll to the end and a ticked box, then a location /
notifications sheet). The server refuses every other change until it is done. On those seeds the goal names the two
choices and expected() includes them; on the other seeds the stored choices must stay as they are.
"""
import copy
import importlib.util
import os
import time
from fractions import Fraction

from simapps_base import SimTask, _diff, _req, host_url, sim_api, sim_state
from tasks import norm, numbers

_CAT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "simapps", "food", "catalog.py"))
_spec = importlib.util.spec_from_file_location("forkful_catalog", _CAT)
FC = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(FC)

APP = "food"
TEXT_KEYS = {"note", "comment", "label", "street", "details"}
LOC_WORDS = {"precise": "Precise location", "approximate": "Approximate location", "off": "Don't allow"}
NOTIF_WORDS = {"all": "All notifications", "order_updates": "Order updates only", "off": "No notifications"}
ONBOARD_STEPS = 10  # scroll the terms, tick, continue, two choices, start (added to every template's step budget)
SIMILAR = {"Extra tofu": "Extra fried tofu", "Extra fried tofu": "Extra tofu", "Seasoned egg": "Soft-boiled egg",
           "Soft-boiled egg": "Seasoned egg", "Extra brisket": "Extra rare beef", "Extra rare beef": "Extra brisket",
           "Guacamole": "Guacamole on the side", "Guacamole on the side": "Guacamole", "Extra kimchi": "Kimchi on the side",
           "Kimchi on the side": "Extra kimchi", "Fried egg": "Raw egg yolk", "Raw egg yolk": "Fried egg",
           "Garlic naan": "Butter naan", "Butter naan": "Garlic naan"}


# ------------------------------------------------------------------ catalogue + independent pricing
def cat(seed):
    return FC.build(int(seed))


def opt_name(c, o):
    return c["options"][o]["name"]


def group_of(c, item_id, name=None, kind=None):
    for g in c["items"][item_id]["groups"]:
        G = c["groups"][g]
        if (name is None or G["name"] == name) and (kind is None or G["kind"] == kind) and \
                not (name is None and kind == "one" and G["default"]):
            return G
    return None


def full_opts(c, item_id, chosen):
    """The chosen options plus the preselected default of every pick-one group the customer did not touch."""
    out = list(chosen)
    for g in c["items"][item_id]["groups"]:
        G = c["groups"][g]
        if G["kind"] == "one" and not any(o in G["options"] for o in out):
            assert G["default"], f"{c['items'][item_id]['name']}: {G['name']} has no default"
            out.append(G["default"])
    return sorted(out)


def some_opts(c, item_id):
    """A valid configuration for a dish nobody specified (scripted extras): defaults, else the first option."""
    return full_opts(c, item_id, [c["groups"][g]["options"][0] for g in c["items"][item_id]["groups"]
                                  if c["groups"][g]["kind"] == "one" and not c["groups"][g]["default"]])


def opts_like(c, item_id, size):
    """Defaults plus the size option with the same name as `size` (a look-alike dish may have its own size group)."""
    g = group_of(c, item_id, "Size")
    pick = [o for o in (g["options"] if g else []) if opt_name(c, o) == opt_name(c, size)]
    if g and not g["default"] and not pick:
        pick = [g["options"][0]]
    return full_opts(c, item_id, pick)


def line(c, item_id, opts, qty=1, note=""):
    opts = sorted(opts)
    it = c["items"][item_id]
    return {"item_id": item_id, "item": it["name"], "qty": qty, "options": opts,
            "choices": [opt_name(c, o) for o in opts], "note": note,
            "unit": it["price"] + sum(c["options"][o]["delta"] for o in opts)}


def _key(ln):
    return (ln["item_id"], ln["options"], ln["note"], ln["qty"])


def half_up(fr):
    return int(fr + Fraction(1, 2))


def offer(c, code):
    return next(o for o in c["offers"] if o["code"] == code)


def promo_valid(o, status, cuisine, subtotal):
    return status == "active" and o["cuisine"] in (None, cuisine) and subtotal >= o["min"]


def priced(c, rid, lines, tip, promo):
    sub = sum(ln["unit"] * ln["qty"] for ln in lines)
    fee = c["restaurants"][rid]["fee"]
    disc = 0
    if promo:
        o = offer(c, promo)
        if o["kind"] == "flat":
            disc = min(o["value"], sub)
        elif o["kind"] == "pct":
            disc = half_up(Fraction(sub * o["value"], 100))
            disc = min(disc, o["cap"]) if o["cap"] else disc
        else:
            disc = fee
    t = half_up(Fraction(sub * tip["value"], 100)) if tip["kind"] == "pct" else tip["cents"]
    return sub, fee, disc, t


def fresh_cart(s):
    return {"restaurant_id": None, "lines": [], "address_id": next(a["id"] for a in s["addresses"] if a["default"]),
            "when": {"mode": "now"}, "tip": dict(FC.DEFAULT_TIP), "promo": None}


def place(c, s, rid, lines, address=None, when=None, tip=None, promo=None):
    """s after placing an order: the order appended (id = max + 1), the code used up, the basket back to defaults.
    address / tip default to what the basket had selected in s (the seeded default unless the task changed it)."""
    address = address or next(a for a in s["addresses"] if a["id"] == s["cart"]["address_id"])
    tip = tip or s["cart"]["tip"]
    lines = sorted(lines, key=_key)
    sub, fee, disc, t = priced(c, rid, lines, tip, promo)
    s["orders"].append({
        "id": max(o["id"] for o in s["orders"]) + 1, "restaurant_id": rid, "restaurant": c["restaurants"][rid]["name"],
        "status": "scheduled" if when else "preparing", "placed": "Today",
        "when": f"{'Today' if when[0] == 'today' else 'Tomorrow'} {when[1]}" if when else "now",
        "address": {"id": address["id"], "label": address["label"], "street": address["street"]},
        "lines": lines, "subtotal": sub, "delivery_fee": fee, "promo": promo, "discount": disc, "tip": t,
        "total": sub + fee - disc + t, "rating": None, "comment": ""})
    if promo:
        next(o for o in s["offers"] if o["code"] == promo)["status"] = "used"
    s["cart"] = fresh_cart(s)
    return s


def _canon(x, key=None):
    if isinstance(x, dict):
        return {k: _canon(v, k) for k, v in x.items()}
    if isinstance(x, list):
        out = [_canon(v) for v in x]
        return sorted(out, key=_key) if key == "lines" else out
    if key in TEXT_KEYS and isinstance(x, str):
        return norm(x)
    return x


# ------------------------------------------------------------------ scripted UI actions (validation only)
def api(action, **kw):
    return sim_api(APP, action, kw)


def add(item_id, opts, qty=1, note=""):
    return api("cart_add", item_id=item_id, options=list(opts), qty=qty, note=note)


def onboard(p, loc=None, notif=None):
    if p.get("pending"):
        api("accept_terms")
        api("set_permissions", location=loc or p["loc"], notifications=notif or p["notif"])


def other(choices, cur, rng_key):
    rest = [x for x in choices if x != cur]
    return rest[rng_key % len(rest)]


class FoodTask(SimTask):
    simapp = APP
    split = "heldout_app"
    answer = False
    settle = 1.0      # seconds to wait before reading /state (validate_sim_food.py sets 0)
    steps = 20        # budget without onboarding

    @property
    def max_steps(self):
        return self.steps + ONBOARD_STEPS

    # ---- parameters
    def gen(self, rng):
        for _ in range(300):
            seed = rng.randint(1, 999_999)
            p = self.pick(rng, cat(seed))
            if p is not None:
                break
        else:
            raise RuntimeError(f"{self.name}: no valid seed found")
        p["seed"] = seed
        p["pending"] = not cat(seed)["settings"]["terms_accepted"]
        if p["pending"]:
            p["loc"], p["notif"] = rng.choice(FC.LOCATION_CHOICES), rng.choice(FC.NOTIFY_CHOICES)
        return p

    def pick(self, rng, c):
        raise NotImplementedError

    def goal(self, p):
        g = self.ask(p)
        if p["pending"]:
            g += (f" Forkful will first ask you to accept its terms of service: accept them, then choose "
                  f"\"{LOC_WORDS[p['loc']]}\" for location and \"{NOTIF_WORDS[p['notif']]}\" for notifications.")
        return g

    # ---- start state
    def basket(self, p):
        return []

    def setup(self, d, p, rng):
        _req(host_url(APP, "/reset"), {"seed": int(p["seed"]), "basket": self.basket(p)})
        p["_sim0"] = sim_state(APP)

    # ---- expected end state
    def expected(self, p, s0):
        s = copy.deepcopy(s0)
        if p["pending"]:
            s["settings"] = {"terms_accepted": True, "location": p["loc"], "notifications": p["notif"]}
        return self.change(p, s, cat(p["seed"]))

    def change(self, p, s, c):
        return s

    def check(self, d, p, answer):
        if self.settle:
            time.sleep(self.settle)
        got = _canon(sim_state(APP))
        want = _canon(self.expected(p, copy.deepcopy(p["_sim0"])))
        same = got == want
        if self.answer:
            ok_ans, info = self.check_answer(p, answer or "")
            return ok_ans and same, f"{info} | state as expected={same}" + ("" if same else f" ({'; '.join(_diff(want, got))})")
        return same, "exact" if same else "state differs: " + "; ".join(_diff(want, got))

    # ---- scripted end states (validation)
    def solve(self, p):
        raise NotImplementedError

    def wrongs(self, p):
        return []

    def positive(self, d, p):
        onboard(p)
        return self.solve(p)

    def negatives(self, d, p):
        def after_onboarding(fn):
            return lambda: (onboard(p), fn())[1]
        out = [("empty" if self.answer else "untouched", (lambda: "") if self.answer else (lambda: None))]
        out += [(lab, after_onboarding(fn)) for lab, fn in self.wrongs(p)]
        k = p["seed"]
        if p["pending"]:
            lo, no = other(FC.LOCATION_CHOICES, p["loc"], k), other(FC.NOTIFY_CHOICES, p["notif"], k)
            out += [("onboarding only, task not done", lambda: (onboard(p), "")[1]),
                    (f"onboarding: location {lo}", lambda: (onboard(p, loc=lo), self.solve(p))[1]),
                    (f"onboarding: notifications {no}", lambda: (onboard(p, notif=no), self.solve(p))[1])]
        else:
            cur = cat(k)["settings"]["notifications"]
            no = other(FC.NOTIFY_CHOICES, cur, k)

            def side():
                r = self.solve(p)
                api("set_permissions", notifications=no)
                return r
            out.append((f"correct + notifications changed to {no}", side))
        return out


# ================================================================ 1. customised, scheduled order
CUSTOM = [("Thai", "Pad Thai"), ("Vietnamese", "Beef Pho"), ("Vietnamese", "Chicken Pho"), ("Korean", "Bibimbap"),
          ("Mexican", "Chicken Burrito"), ("Mexican", "Carnitas Burrito"), ("Indian", "Butter Chicken"),
          ("Indian", "Paneer Tikka Masala"), ("Japanese", "Tonkotsu Ramen"), ("Japanese", "Spicy Miso Ramen")]


class FoodOrderCustomScheduled(FoodTask):
    name = "food_order_custom_scheduled"
    steps = 35

    def pick(self, rng, c):
        cu, dish = rng.choice(CUSTOM)
        rs = sorted((r for r in c["restaurants"].values() if r["cuisine"] == cu), key=lambda r: -r["rating"])
        iid = FC.item_by_name(c, rs[0]["id"], dish)
        alts = [r for r in rs[1:] if FC.item_by_name(c, r["id"], dish)]
        if not iid or not alts:
            return None
        size_g, out_g = group_of(c, iid, "Size"), group_of(c, iid, "Leave out")
        add_g = next(c["groups"][g] for g in c["items"][iid]["groups"]
                     if c["groups"][g]["kind"] == "many" and c["groups"][g]["name"] != "Leave out")
        size = rng.choice(size_g["options"])
        adds = [o for o in add_g["options"] if SIMILAR.get(opt_name(c, o)) in [opt_name(c, x) for x in add_g["options"]]]
        add_o = rng.choice(adds or add_g["options"])
        sim_name = SIMILAR.get(opt_name(c, add_o))
        similar = next((o for o in add_g["options"] if opt_name(c, o) == sim_name),
                       rng.choice([o for o in add_g["options"] if o != add_o]))
        addr = rng.choice(c["addresses"])
        dflt = next(a for a in c["addresses"] if a["default"])
        wrong_addr = dflt if dflt["id"] != addr["id"] else rng.choice([a for a in c["addresses"] if a["id"] != addr["id"]])
        hh, mm = rng.randint(12, 21), rng.choice([0, 15, 30, 45])
        return {"cuisine": cu, "dish": dish, "rid": rs[0]["id"], "item_id": iid, "alt_rid": alts[0]["id"],
                "alt_item_id": FC.item_by_name(c, alts[0]["id"], dish), "size": size,
                "other_size": rng.choice([o for o in size_g["options"] if o != size]), "add": add_o, "similar": similar,
                "out": rng.choice(out_g["options"]), "day": rng.choice(["today", "today", "tomorrow"]),
                "time": f"{hh:02d}:{mm:02d}", "wrong_time": f"{hh:02d}:{(mm + 30) % 60:02d}" if mm < 30 else f"{hh - 1:02d}:{mm - 30:02d}",
                "address_id": addr["id"], "address_label": addr["label"], "wrong_address_id": wrong_addr["id"],
                "tip": rng.choice([15, 20])}

    def ask(self, p):
        c = cat(p["seed"])
        return (f"In Forkful, order a {opt_name(c, p['size']).lower()} {p['dish']} with {opt_name(c, p['add']).lower()} and "
                f"{opt_name(c, p['out']).lower()} from the highest-rated {p['cuisine']} restaurant. Schedule it for "
                f"{p['day']} at {p['time']}, deliver it to the {p['address_label']} address and tip {p['tip']}%.")

    def _ln(self, c, p, item=None, size=None, add="keep", out="keep", qty=1):
        picks = [size or p["size"]] + ([p["add"]] if add == "keep" else [add] if add else []) + \
                ([p["out"]] if out == "keep" else [])
        iid = item or p["item_id"]
        return iid, full_opts(c, iid, picks), qty

    def change(self, p, s, c):
        iid, opts, qty = self._ln(c, p)
        addr = next(a for a in s["addresses"] if a["id"] == p["address_id"])
        return place(c, s, p["rid"], [line(c, iid, opts, qty)], address=addr, when=(p["day"], p["time"]),
                     tip={"kind": "pct", "value": p["tip"]})

    def _do(self, p, item=None, size=None, add="keep", out="keep", qty=1, address=None, when="keep", tip=None, go=True):
        c = cat(p["seed"])
        iid, opts, qty = self._ln(c, p, item, size, add, out, qty)
        api("cart_add", item_id=iid, options=opts, qty=qty, note="")
        api("set_address", address_id=address or p["address_id"])
        w = (p["day"], p["time"]) if when == "keep" else when
        if w:
            api("set_when", mode="scheduled", day=w[0], time=w[1])
        api("set_tip", kind="pct", value=tip if tip is not None else p["tip"])
        if go:
            api("place_order")

    def solve(self, p):
        self._do(p)

    def wrongs(self, p):
        other_day = "tomorrow" if p["day"] == "today" else "today"
        return [(f"second-best {p['cuisine']} restaurant", lambda: self._do(p, item=p["alt_item_id"])),
                ("other size", lambda: self._do(p, size=p["other_size"])),
                ("add-on left out", lambda: self._do(p, add=None)),
                ("similar add-on instead", lambda: self._do(p, add=p["similar"])),
                ("leave-out not ticked", lambda: self._do(p, out=None)),
                ("tip left at 10%", lambda: self._do(p, tip=10)),
                ("wrong address", lambda: self._do(p, address=p["wrong_address_id"])),
                ("delivered now, not scheduled", lambda: self._do(p, when=None)),
                ("scheduled 30 minutes off", lambda: self._do(p, when=(p["day"], p["wrong_time"]))),
                (f"scheduled for {other_day}", lambda: self._do(p, when=(other_day, p["time"]))),
                ("left in the basket", lambda: self._do(p, go=False)),
                ("two of them", lambda: self._do(p, qty=2))]


# ================================================================ 2. reorder with one option changed
class FoodReorderSwapDrink(FoodTask):
    name = "food_reorder_swap_drink"
    steps = 20

    def pick(self, rng, c):
        h = rng.choice([h for h in c["history"] if h["role"] == "reg_new"])
        r = c["restaurants"][h["rid"]]
        set_id = FC.item_by_name(c, r["id"], FC.SET_ITEMS[r["name"]])
        set_line = next(ln for ln in h["lines"] if ln["item_id"] == set_id)
        drink_g = group_of(c, set_id, "Drink")
        cur = next(o for o in set_line["options"] if o in drink_g["options"])
        names = {c["items"][i]["name"].lower(): i for i in r["items"]}
        cands = [o for o in drink_g["options"] if o != cur]
        stand = [o for o in cands if opt_name(c, o).lower() in names]
        to = rng.choice(stand or cands)
        older = next(x for x in c["history"] if x["rid"] == r["id"] and x["role"] == "reg_old")
        return {"rid": r["id"], "rest": r["name"], "order_id": h["id"], "older_id": older["id"], "set_id": set_id,
                "set": c["items"][set_id]["name"], "from": cur, "to": to,
                "third": rng.choice([o for o in cands if o != to]),
                "standalone": names.get(opt_name(c, to).lower())}

    def ask(self, p):
        c = cat(p["seed"])
        return (f"In Forkful, reorder your most recent order from {p['rest']}, but change the drink in the {p['set']} to "
                f"{opt_name(c, p['to']).lower()}. Keep the other items as they were, have it delivered now and place the order.")

    def change(self, p, s, c):
        old = next(o for o in s["orders"] if o["id"] == p["order_id"])
        lines = [line(c, ln["item_id"], sorted([o for o in ln["options"] if o != p["from"]] + [p["to"]])
                      if ln["item_id"] == p["set_id"] else ln["options"], ln["qty"], ln["note"]) for ln in old["lines"]]
        return place(c, s, p["rid"], lines)

    def _do(self, p, order=None, to="keep", extra=None, drop_other=False, go=True):
        u = api("reorder", order_id=order or p["order_id"], replace=True)["user"]
        to = p["to"] if to == "keep" else to
        for ln in u["cart"]["lines"]:
            if ln["item_id"] == p["set_id"] and to and p["from"] in ln["options"]:
                api("cart_update", line_id=ln["id"], options=[o for o in ln["options"] if o != p["from"]] + [to],
                    qty=ln["qty"], note=ln["note"])
        if drop_other:
            api("cart_qty", line_id=next(ln["id"] for ln in u["cart"]["lines"] if ln["item_id"] != p["set_id"]), qty=0)
        if extra:
            c = cat(p["seed"])
            add(extra, some_opts(c, extra))
        if go:
            api("place_order")

    def solve(self, p):
        self._do(p)

    def wrongs(self, p):
        c = cat(p["seed"])
        out = [("reordered without changing the drink", lambda: self._do(p, to=None)),
               ("changed to another drink", lambda: self._do(p, to=p["third"])),
               ("the older order reordered", lambda: self._do(p, order=p["older_id"])),
               ("drink changed, not placed", lambda: self._do(p, go=False))]
        if p["standalone"]:
            out.append((f"unchanged + {opt_name(c, p['to']).lower()} added as a separate item",
                        lambda: self._do(p, to=None, extra=p["standalone"])))
        old = next(h for h in c["history"] if h["id"] == p["order_id"])
        if len(old["lines"]) > 1:
            out.append(("drink changed, another item dropped", lambda: self._do(p, drop_other=True)))
        return out


# ================================================================ 3. promo code from the offers page
class FoodPromoFromOffers(FoodTask):
    name = "food_promo_from_offers"
    steps = 20

    def pick(self, rng, c):
        targets = [o for o in c["offers"] if o["status"] == "active" and o["cuisine"]]
        o = rng.choice(targets)
        rs = [r for r in c["restaurants"].values() if r["cuisine"] == o["cuisine"]]
        for _ in range(60):
            r = rng.choice(rs)
            picks = rng.sample(r["items"], rng.randint(2, 3))
            basket = [{"item_id": i, "options": FC.random_config(rng, c, i), "qty": rng.randint(1, 2), "note": ""} for i in picks]
            sub = sum(line(c, b["item_id"], b["options"], b["qty"])["unit"] * b["qty"] for b in basket)
            valid = [x["code"] for x in c["offers"] if promo_valid(x, x["status"], r["cuisine"], sub)]
            if valid == [o["code"]]:
                extra = rng.choice([i for i in r["items"] if i not in picks])
                return {"rid": r["id"], "rest": r["name"], "basket": basket, "code": o["code"], "extra": extra}
        return None

    def basket(self, p):
        return p["basket"]

    def ask(self, p):
        return (f"In Forkful, your basket from {p['rest']} is ready. Find the promo code on your account's offers page that "
                f"works for this basket, apply it and place the order.")

    def change(self, p, s, c):
        lines = [line(c, ln["item_id"], ln["options"], ln["qty"], ln["note"]) for ln in s["cart"]["lines"]]
        return place(c, s, p["rid"], lines, promo=p["code"])

    def _do(self, p, code=True, tip=None, extra=False, go=True):
        if extra:
            c = cat(p["seed"])
            add(p["extra"], some_opts(c, p["extra"]))
        if code:
            api("apply_promo", code=p["code"].lower())
        if tip is not None:
            api("set_tip", kind="pct", value=tip)
        if go:
            api("place_order")

    def solve(self, p):
        self._do(p)

    def wrongs(self, p):
        return [("placed without a code", lambda: self._do(p, code=False)),
                ("code applied, not placed", lambda: self._do(p, go=False)),
                ("code + tip changed to 15%", lambda: self._do(p, tip=15)),
                ("code + an extra item added", lambda: self._do(p, extra=True))]


# ================================================================ 4. rate a delivered order
RATE_COMMENTS = ["Arrived warm", "Rider was very kind", "Sauce was spilled", "Exactly what we ordered",
                 "Too salty this time", "Fast and still hot"]


class FoodRateOrder(FoodTask):
    name = "food_rate_delivered_order"
    steps = 15

    def pick(self, rng, c):
        open_ = [h for h in c["history"] if h["status"] == "delivered" and h["rating"] is None]
        count = {}
        for h in open_:
            count[h["rid"]] = count.get(h["rid"], 0) + 1
        ok = [h for h in open_ if count[h["rid"]] == 1]
        if not ok or len(open_) < 2:
            return None
        h = rng.choice(ok)
        stars = rng.randint(2, 5)
        return {"order_id": h["id"], "rest": c["restaurants"][h["rid"]]["name"], "stars": stars,
                "comment": rng.choice(RATE_COMMENTS), "other_id": rng.choice([x for x in open_ if x["id"] != h["id"]])["id"],
                "wrong_stars": stars - 1 if stars == 5 else stars + 1}

    def ask(self, p):
        return f"In Forkful, rate your delivered order from {p['rest']} {p['stars']} stars with the comment \"{p['comment']}\"."

    def change(self, p, s, c):
        o = next(o for o in s["orders"] if o["id"] == p["order_id"])
        o["rating"], o["comment"] = p["stars"], p["comment"]
        return s

    def _rate(self, oid, stars, comment):
        api("rate_order", order_id=oid, stars=stars, comment=comment)

    def solve(self, p):
        self._rate(p["order_id"], p["stars"], p["comment"])

    def wrongs(self, p):
        return [("another order rated", lambda: self._rate(p["other_id"], p["stars"], p["comment"])),
                (f"{p['wrong_stars']} stars", lambda: self._rate(p["order_id"], p["wrong_stars"], p["comment"])),
                ("no comment", lambda: self._rate(p["order_id"], p["stars"], "")),
                ("comment with a typo", lambda: self._rate(p["order_id"], p["stars"], p["comment"][:-1])),
                ("correct + another order rated too", lambda: (self.solve(p), self._rate(p["other_id"], 5, "")))]


# ================================================================ 5. new address, then an order to it
NEW_LABELS = ["Studio", "Book Club", "Workshop", "Lake House", "Grandma"]
NEW_STREETS = ["27 Quarry Lane", "8 Ferris Court", "112 Tannery Road", "45 Linden Walk", "9 Copper Street"]
NOTES = ["Mild please", "Sauce on the side", "Extra napkins please", "No cutlery needed", "Please pack separately"]


class FoodNewAddressOrder(FoodTask):
    name = "food_new_address_order"
    steps = 30

    def pick(self, rng, c):
        cands = [i for i, it in c["items"].items() if group_of(c, i, "Size") and not group_of(c, i, "Size")["default"]]
        iid = rng.choice(cands)
        it = c["items"][iid]
        size_g = group_of(c, iid, "Size")
        size = rng.choice(size_g["options"])
        alt = next((j for j, x in c["items"].items() if x["name"] == it["name"] and x["rid"] != it["rid"]), None)
        return {"rid": it["rid"], "rest": c["restaurants"][it["rid"]]["name"], "item_id": iid, "dish": it["name"],
                "size": size, "other_size": rng.choice([o for o in size_g["options"] if o != size]),
                "qty": rng.choice([2, 3]), "note": rng.choice(NOTES), "label": rng.choice(NEW_LABELS),
                "street": rng.choice(NEW_STREETS), "alt_item_id": alt}

    def ask(self, p):
        c = cat(p["seed"])
        return (f"In Forkful, add a new delivery address labelled \"{p['label']}\" at \"{p['street']}\". Then order "
                f"{p['qty']} x {p['dish']} ({opt_name(c, p['size'])}) from {p['rest']} with the special instructions "
                f"\"{p['note']}\", delivered now to the new address.")

    def change(self, p, s, c):
        new = {"id": max(a["id"] for a in s["addresses"]) + 1, "label": p["label"], "street": p["street"], "details": "",
               "default": False}
        s["addresses"].append(new)
        return place(c, s, p["rid"], [line(c, p["item_id"], full_opts(c, p["item_id"], [p["size"]]), p["qty"], p["note"])],
                     address=new)

    def _do(self, p, select=True, make_default=False, qty=None, note="keep", size=None, item=None, go=True):
        c = cat(p["seed"])
        api("add_address", label=p["label"], street=p["street"], details="", make_default=make_default, select=select)
        if not go:
            return
        iid = item or p["item_id"]
        api("cart_add", item_id=iid, options=full_opts(c, iid, [size or p["size"]]), qty=qty or p["qty"],
            note=p["note"] if note == "keep" else note)
        api("place_order")

    def solve(self, p):
        self._do(p)

    def wrongs(self, p):
        out = [("address added, ordered to the old default", lambda: self._do(p, select=False)),
               ("address added, nothing ordered", lambda: self._do(p, go=False)),
               (f"{p['qty'] - 1} instead of {p['qty']}", lambda: self._do(p, qty=p["qty"] - 1)),
               ("special instructions left out", lambda: self._do(p, note="")),
               ("other size", lambda: self._do(p, size=p["other_size"])),
               ("new address also made the default", lambda: self._do(p, make_default=True))]
        if p["alt_item_id"]:
            out.append(("same dish from another restaurant", lambda: self._do(p, item=p["alt_item_id"])))
        return out


# ================================================================ 6. cheapest dish across restaurants + custom tip
class FoodCheapestDishCustomTip(FoodTask):
    name = "food_cheapest_dish_custom_tip"
    steps = 25

    def pick(self, rng, c):
        by = {}
        for i, it in c["items"].items():
            g = group_of(c, i, "Size")
            if g and not g["default"]:
                by.setdefault(it["name"], []).append(i)
        names = sorted(n for n, ids in by.items() if len(ids) >= 2)
        dish = rng.choice(names)
        ids = sorted(by[dish], key=lambda i: c["items"][i]["price"])
        if c["items"][ids[0]]["price"] == c["items"][ids[1]]["price"]:
            return None
        iid = ids[0]
        size_g = group_of(c, iid, "Size")
        size = rng.choice(size_g["options"])
        sub = line(c, iid, full_opts(c, iid, [size]))["unit"]
        presets = {half_up(Fraction(sub * x, 100)) for x in (0, 10, 15, 20)}
        tips = [t for t in (250, 300, 350, 400, 450, 500) if t not in presets and t - 50 not in presets]
        if not tips:
            return None
        longer = sorted((j for j, x in c["items"].items() if dish in x["name"] and x["name"] != dish and
                         x["price"] < c["items"][iid]["price"]), key=lambda j: c["items"][j]["price"])
        return {"dish": dish, "item_id": iid, "rid": c["items"][iid]["rid"], "second_id": ids[1], "size": size,
                "other_size": rng.choice([o for o in size_g["options"] if o != size]), "tip": rng.choice(tips),
                "longer_id": longer[0] if longer else None}

    def ask(self, p):
        c = cat(p["seed"])
        return (f"In Forkful, order 1 x {p['dish']} ({opt_name(c, p['size'])}) from whichever restaurant sells it at the lowest "
                f"price, and give a custom tip of ${p['tip'] / 100:.2f}. Have it delivered now to the address that is "
                f"already selected.")

    def change(self, p, s, c):
        return place(c, s, p["rid"], [line(c, p["item_id"], full_opts(c, p["item_id"], [p["size"]]))],
                     tip={"kind": "custom", "cents": p["tip"]})

    def _do(self, p, item=None, size=None, tip="keep", go=True):
        c = cat(p["seed"])
        iid = item or p["item_id"]
        add(iid, opts_like(c, iid, size or p["size"]))
        if tip == "keep":
            api("set_tip", kind="custom", cents=p["tip"])
        elif tip is not None:
            api("set_tip", kind="custom", cents=tip)
        if go:
            api("place_order")

    def solve(self, p):
        self._do(p)

    def wrongs(self, p):
        out = [("second-cheapest restaurant", lambda: self._do(p, item=p["second_id"])),
               ("tip left at 10%", lambda: self._do(p, tip=None)),
               ("tip 50 cents short", lambda: self._do(p, tip=p["tip"] - 50)),
               ("other size", lambda: self._do(p, size=p["other_size"])),
               ("left in the basket", lambda: self._do(p, go=False))]
        if p["longer_id"]:
            out.append(("cheaper dish with a longer name", lambda: self._do(p, item=p["longer_id"])))
        return out


# ================================================================ answer tasks (state must stay as it was)
class _FoodAnswer(FoodTask):
    answer = True
    steps = 12

    def change(self, p, s, c):
        return s

    def _poke(self, p):
        """A change nobody asked for (validation negative): something added to the basket."""
        c = cat(p["seed"])
        i = c["restaurants"][1]["items"][0]
        add(i, some_opts(c, i))


def _has(nums, cents):
    return any(abs(x * 100 - cents) < 0.5 for x in nums)


class FoodAnswerTopRatedFee(_FoodAnswer):
    name = "food_answer_top_rated_fee"

    def pick(self, rng, c):
        cu = rng.choice(FC.CUISINES)
        rs = sorted((r for r in c["restaurants"].values() if r["cuisine"] == cu), key=lambda r: -r["rating"])
        fees = [r["fee"] for r in rs]
        if fees[0] in fees[1:]:
            return None
        return {"cuisine": cu, "fee": fees[0], "wrong": [f for f in fees[1:]], "second": fees[1]}

    def ask(self, p):
        return f"In Forkful, what is the delivery fee of the highest-rated {p['cuisine']} restaurant?"

    def check_answer(self, p, answer):
        ns = numbers(answer)
        ok = _has(ns, p["fee"]) and not any(_has(ns, w) for w in p["wrong"])
        return ok, f"answer={answer!r} want ${p['fee'] / 100:.2f}"

    def solve(self, p):
        return f"${p['fee'] / 100:.2f}"

    def wrongs(self, p):
        return [("second-best restaurant's fee", lambda: f"${p['second'] / 100:.2f}"),
                ("two fees given", lambda: f"${p['fee'] / 100:.2f} or ${p['second'] / 100:.2f}"),
                ("right answer + something added to the basket", lambda: (self._poke(p), self.solve(p))[1])]


class FoodAnswerLastTotal(_FoodAnswer):
    name = "food_answer_last_order_total"

    def pick(self, rng, c):
        h = rng.choice([h for h in c["history"] if h["role"] == "reg_new"])
        name = c["restaurants"][h["rid"]]["name"]
        older = next(x for x in c["history"] if x["rid"] == h["rid"] and x["role"] == "reg_old")
        sib = next(x for x in c["history"] if c["restaurants"][x["rid"]]["name"] == FC.SIBLINGS[name])

        def total(x):
            ls = [line(c, ln["item_id"], ln["options"], ln["qty"]) for ln in x["lines"]]
            sub, fee, disc, t = priced(c, x["rid"], ls, x["tip"], x["promo"])
            return sub + fee - disc + t
        if len({total(h), total(older), total(sib)}) < 3:
            return None
        return {"rest": name, "order_id": h["id"], "older_id": older["id"], "sib_id": sib["id"],
                "sibling": FC.SIBLINGS[name]}

    def ask(self, p):
        return f"In Forkful, what was the total of your most recent order from {p['rest']}?"

    def _o(self, p, oid):
        return next(o for o in p["_sim0"]["orders"] if o["id"] == oid)

    def check_answer(self, p, answer):
        ns, want = numbers(answer), self._o(p, p["order_id"])["total"]
        bad = [self._o(p, p["older_id"])["total"], self._o(p, p["sib_id"])["total"]]
        ok = _has(ns, want) and not any(_has(ns, b) for b in bad)
        return ok, f"answer={answer!r} want ${want / 100:.2f}"

    def solve(self, p):
        return f"${self._o(p, p['order_id'])['total'] / 100:.2f}"

    def wrongs(self, p):
        o = self._o(p, p["order_id"])
        out = [("the older order's total", lambda: f"${self._o(p, p['older_id'])['total'] / 100:.2f}"),
               (f"the {p['sibling']} order's total", lambda: f"${self._o(p, p['sib_id'])['total'] / 100:.2f}"),
               ("right answer + order reordered into the basket",
                lambda: (api("reorder", order_id=p["order_id"], replace=True), self.solve(p))[1])]
        if o["subtotal"] != o["total"]:
            out.append(("the subtotal instead of the total", lambda: f"${o['subtotal'] / 100:.2f}"))
        return out


TERMS_Q = {
    "refund_days": ("within how many days of delivery must you request a refund?", ["photo_hours", 90]),
    "cancel_minutes": ("for how many minutes after placing an order can you cancel it free of charge?", ["late_minutes", 10]),
    "late_minutes": ("how many minutes after the latest estimated time must an order arrive before you get a late-delivery "
                     "credit?", ["cancel_minutes", 10]),
    "late_credit": ("how many dollars of credit do you get when an order arrives late?", ["late_minutes", 90]),
    "min_age": ("what is the minimum age for placing orders?", []),
    "retention_months": ("for how many months is your order history kept?", ["refund_days", 90]),
    "photo_hours": ("within how many hours of delivery must a photo of a wrong order be taken?", ["refund_days", 90]),
}


class FoodAnswerTermsFact(_FoodAnswer):
    name = "food_answer_terms_fact"

    def pick(self, rng, c):
        key = rng.choice(sorted(TERMS_Q))
        want = c["terms"][key]
        conf = [c["terms"][x] if isinstance(x, str) else x for x in TERMS_Q[key][1]]
        if key == "min_age":
            conf = [34 - want]  # 16 <-> 18
        conf = [x for x in conf if x != want]
        if not conf:
            return None
        return {"fact": key, "value": want, "wrong": conf[0]}

    def ask(self, p):
        return f"According to Forkful's terms of service, {TERMS_Q[p['fact']][0]} Answer with just the number."

    def check_answer(self, p, answer):
        ns = numbers(answer)
        ok = bool(ns) and all(abs(x - p["value"]) < 1e-9 for x in ns)
        return ok, f"answer={answer!r} want {p['value']}"

    def solve(self, p):
        return str(p["value"])

    def wrongs(self, p):
        return [("a confusable number from the terms", lambda: str(p["wrong"])),
                ("two numbers given", lambda: f"{p['value']} or {p['wrong']}"),
                ("right answer + something added to the basket", lambda: (self._poke(p), self.solve(p))[1])]


FOOD_TEMPLATES = [c() for c in [FoodOrderCustomScheduled, FoodReorderSwapDrink, FoodPromoFromOffers, FoodRateOrder,
                                FoodNewAddressOrder, FoodCheapestDishCustomTip, FoodAnswerTopRatedFee,
                                FoodAnswerLastTotal, FoodAnswerTermsFact]]
