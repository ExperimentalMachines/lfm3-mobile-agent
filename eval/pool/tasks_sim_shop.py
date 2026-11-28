"""Round 15 simulated-app tasks: Cartwheel (simapp "shop": simapps/shop/server.py, launcher label "Cartwheel", train split).

Every template is checked EXACTLY: expected(p, s0) is the full /state after a correct solution, computed from the state
right after setup, so an extra cart item, a wrong slot, an extra order or a changed address fails. Parameters come from
shopdata.build(seed) (the same module the server loads), so gen() knows the seeded catalogue, orders and cart without a
server. Seed conventions (shopdata): onboarding pending iff the seed is odd; the cart starts empty iff seed % 3 == 0.

ONBOARDING: on odd seeds the app first shows its Terms of Service (Accept stays disabled until the text is scrolled to
the end and "I have read the terms" is ticked) and then a privacy-choices sheet. Every action is blocked until both are
done, so on those seeds expected() also contains the accepted terms and the privacy choices the goal asks for; goals
that say nothing about privacy expect the toggles left as they are ("Save my choices" without changes).
Answer tasks: the answer must be right AND the state must equal expected() (unchanged, plus onboarding when the data the
question needs sits behind it). positive()/negatives() use the server's /api (validation only:
eval/pool/validate_sim_shop.py).
"""
import copy
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "simapps", "shop"))
import shopdata as SD  # noqa: E402
from simapps_base import SimTask, _diff, sim_api, sim_state  # noqa: E402

ADDR = ("label", "name", "street", "city", "zip", "phone")
_DATA = {}


def data(seed):
    seed = int(seed)
    if seed not in _DATA:
        if len(_DATA) > 64:
            _DATA.clear()
        d = SD.build(seed)
        d["pmap"] = {x["id"]: x for x in d["products"]}
        _DATA[seed] = d
    return _DATA[seed]


def seed_for(rng, pending=None, empty_cart=None):
    while True:
        s = rng.randint(1000, 999999)
        if pending is not None and (s % 2 == 1) != pending:
            continue
        if empty_cart is not None and (s % 3 == 0) != empty_cart:
            continue
        return s


def api(action, **kw):
    return sim_api("shop", action, kw)


def plural(noun):
    if noun.endswith("s"):
        return noun
    if noun.endswith("x"):
        return noun + "es"
    if noun.endswith("fe"):
        return noun[:-2] + "ves"
    return noun + "s"


def stars_txt(r10):
    return f"{r10 // 10}" if r10 % 10 == 0 else f"{r10 / 10:.1f}"


def nums(s):
    return [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", s or "")]


def answer_is(answer, want, goal):
    """The wanted number is in the answer and every other number in it also appears in the goal (an order number or a
    product size echoed back), so "$32.47" passes and "27.48 or 32.47" fails."""
    ns, allowed = nums(answer), nums(goal)
    if not any(abs(x - want) < 0.005 for x in ns):
        return False
    return all(abs(x - want) < 0.005 or any(abs(x - a) < 1e-9 for a in allowed) for x in ns)


def line_desc(D, x):
    p = D["pmap"][x["product_id"]]
    return f"{p['title']} ({x['color']}{', size ' + x['size'] if x['size'] else ''})"


def pay_phrase(pay):
    return "cash on delivery" if pay["kind"] == "Cash" else f"the card ending in {pay['last4']}"


def near_miss_card(D, pay):
    if pay["kind"] != "Cash":
        sw = pay["last4"][:2] + pay["last4"][3] + pay["last4"][2]
        for x in D["payments"]:
            if x["last4"] == sw:
                return x
    return next(x for x in D["payments"] if x["id"] != pay["id"])


def slot_spec(rng, D):
    """A delivery-slot instruction: the first available slot of a period, the earliest slot overall, or one exact
    available slot on a named day."""
    k = rng.random()
    if k < 0.55:
        per = rng.choice(["morning", "afternoon", "evening"])
        return {"kind": "first", "period": per}
    if k < 0.7:
        return {"kind": "first", "period": None}
    s = rng.choice([x for x in D["slots"] if x["available"] and x["date"] != D["slots"][0]["date"]])
    return {"kind": "exact", "date": s["date"], "time": s["time"]}


def slot_of(D, spec):
    if spec["kind"] == "exact":
        return next(x for x in D["slots"] if x["date"] == spec["date"] and x["time"] == spec["time"])
    return SD.first_slot(D["slots"], spec["period"])


def slot_phrase(spec):
    if spec["kind"] == "exact":
        return f"in the {spec['time']} slot on {SD.day_label(spec['date'], long=True)}"
    if spec["period"]:
        return f"in the first available {spec['period']} delivery slot"
    return "in the earliest available delivery slot"


def other_slot(D, s):
    """A wrong slot close to the right one: the next available slot of the same period, else the next available."""
    av = [x for x in D["slots"] if x["available"] and (x["date"], x["time"]) != (s["date"], s["time"])]
    after = [x for x in av if (x["date"], SD.SLOT_TIMES.index((x["period"], x["time"]))) >
             (s["date"], SD.SLOT_TIMES.index((s["period"], s["time"])))]
    same = [x for x in after if x["period"] == s["period"]]
    return (same or after or av)[0]


def addr_by_label(s, label):
    return next(a for a in s["addresses"] if a["label"] == label)


def new_order(p, s, lines, address, slot, pay_label):
    """The order the server creates for these cart lines (shopdata rules: current prices, lines sorted by product,
    colour, size; free delivery from the seeded minimum)."""
    D = data(p["seed"])
    oid = max(o["id"] for o in s["orders"]) + 1
    items = []
    for i, x in enumerate(sorted(lines, key=lambda x: (x["product_id"], x["color"], x["size"])), 1):
        pr = D["pmap"][x["product_id"]]
        items.append({"line": i, "product_id": pr["id"], "title": pr["title"], "color": x["color"], "size": x["size"],
                      "qty": x["qty"], "price": pr["price"], "return": None})
    sub, fee, tot = SD.totals(items, D["facts"]["free_min"])
    return {"id": oid, "number": SD.order_number(p["seed"], oid), "placed": D["today"], "status": "Processing",
            "cancel_reason": None, "address": {k: address[k] for k in ADDR}, "slot": {"date": slot["date"], "time": slot["time"]},
            "payment": pay_label, "items": items, "subtotal": sub, "delivery": fee, "total": tot}


class ShopTask(SimTask):
    simapp = "shop"
    split = "train"

    # ---- onboarding (odd seeds)
    @staticmethod
    def pending(p):
        return int(p["seed"]) % 2 == 1

    def onboarded(self, p, s):
        """s with onboarding finished the way the goal asks (privacy p["privacy"] if given, else unchanged)."""
        if not (s["onboarding"]["terms_accepted"] and s["onboarding"]["privacy_confirmed"]):
            s["onboarding"] = {"terms_accepted": True, "privacy_confirmed": True}
            s["privacy"] = dict(s["privacy"], **p.get("privacy", {}))
        return s

    def expected(self, p, s0):
        return self.change(p, self.onboarded(p, s0))

    def change(self, p, s):
        return s

    def onboard(self, p, privacy=None):
        s0 = p["_sim0"]
        if not (s0["onboarding"]["terms_accepted"] and s0["onboarding"]["privacy_confirmed"]):
            api("accept_terms")
            api("privacy_save", **(privacy or dict(s0["privacy"], **p.get("privacy", {}))))

    def onboarding_negatives(self, p, pos):
        """Wrong ways through onboarding on pending seeds, each followed by the otherwise correct steps."""
        if not self.pending(p):
            return []
        allon = {k: True for k in SD.PRIVACY_KEYS}
        alloff = {k: False for k in SD.PRIVACY_KEYS}
        want = dict(p["_sim0"]["privacy"], **p.get("privacy", {}))
        out = []
        if want != allon:
            out.append(("onboarding: 'Accept all' privacy", lambda: (self.onboard(p, allon), pos(False))))
        if want != alloff:
            out.append(("onboarding: 'Reject optional' privacy", lambda: (self.onboard(p, alloff), pos(False))))
        return out

    def check(self, d, p, answer):
        if not self.answer:
            return super().check(d, p, answer)
        time.sleep(1.0)
        s = sim_state(self.simapp)
        want = self.expected(p, copy.deepcopy(p["_sim0"]))
        ok_ans, info = self.check_answer(p, answer)
        same = s == want
        return ok_ans and same, f"{info} | state as expected={same}" + ("" if same else f": {_diff(want, s)}")


# ================================================================ 1. buy the best match, then a 3-step checkout
class ShopBuyBestMatch(ShopTask):
    name = "shop_buy_best_match"
    max_steps = 40
    TYPES = [t[0] for t in SD.TYPES if t[7] is None and len(t[6]) >= 4]

    def gen(self, rng):
        for _ in range(2000):
            seed = seed_for(rng, empty_cart=True)
            D = data(seed)
            ty = rng.choice(self.TYPES)
            lst = [x for x in D["products"] if x["type"] == ty]
            colour = rng.choice(sorted({c for x in lst for c in x["colors"]}))
            r = rng.choice([40, 45])
            ok = [x for x in lst if colour in x["colors"] and x["rating"] >= r]
            if not ok:
                continue
            best = min(ok, key=lambda x: x["price"])
            if sum(x["price"] == best["price"] for x in ok) > 1:
                continue
            low = sorted([x for x in lst if colour in x["colors"] and x["rating"] < r and x["price"] < best["price"]],
                         key=lambda x: x["price"])
            nocol = sorted([x for x in lst if colour not in x["colors"] and x["rating"] >= r and x["price"] < best["price"]],
                           key=lambda x: x["price"])
            if not (low or nocol) or (best["colors"][0] == colour and rng.random() < 0.6):
                continue
            pay = rng.choice(D["payments"])
            return {"seed": seed, "type": ty, "noun": lst[0]["noun"], "colour": colour, "r": r, "best": best["id"],
                    "low": low[0]["id"] if low else None, "nocol": nocol[0]["id"] if nocol else None,
                    "qty": rng.choice([1, 2, 2, 3]), "label": rng.choice(D["addresses"])["label"],
                    "slot": slot_spec(rng, D), "pay": pay["id"]}
        raise RuntimeError("no instance")

    def goal(self, p):
        D = data(p["seed"])
        pay = next(x for x in D["payments"] if x["id"] == p["pay"])
        return (f"In Cartwheel, look at the {plural(p['noun'])} and buy the cheapest one that comes in {p['colour']} and "
                f"is rated {stars_txt(p['r'])} stars or higher. Choose {p['colour']}, quantity {p['qty']}. Deliver to your "
                f"saved \"{p['label']}\" address {slot_phrase(p['slot'])} and pay with {pay_phrase(pay)}.")

    def change(self, p, s):
        D = data(p["seed"])
        pay = next(x for x in D["payments"] if x["id"] == p["pay"])
        s["orders"].append(new_order(p, s, [{"product_id": p["best"], "color": p["colour"], "size": "", "qty": p["qty"]}],
                                     addr_by_label(s, p["label"]), slot_of(D, p["slot"]), pay["label"]))
        return s

    def buy(self, p, onboard=True, pid=None, colour=None, qty=None, slot=None, pay=None, label=None, extra=None):
        D = data(p["seed"])
        if onboard:
            self.onboard(p)
        api("cart_add", product_id=pid or p["best"], color=colour or p["colour"], size="", qty=qty or p["qty"])
        if extra:
            x = D["pmap"][extra]
            api("cart_add", product_id=x["id"], color=x["colors"][0], size=x["sizes"][0] if x["sizes"] else "", qty=1)
        s = slot or slot_of(D, p["slot"])
        api("place_order", source="cart", address_id=addr_by_label(p["_sim0"], label or p["label"])["id"],
            slot={"date": s["date"], "time": s["time"]}, payment_id=pay or p["pay"])

    def positive(self, d, p):
        self.buy(p)

    def negatives(self, d, p):
        D = data(p["seed"])
        best = D["pmap"][p["best"]]
        pay = next(x for x in D["payments"] if x["id"] == p["pay"])
        other_label = next(a["label"] for a in p["_sim0"]["addresses"] if a["label"] != p["label"])
        extra = next(x["id"] for x in D["products"] if x["type"] != p["type"])
        neg = [("untouched", lambda: None)]
        if p["low"]:
            neg.append(("distractor: cheaper but rated below the minimum", lambda: self.buy(p, pid=p["low"])))
        if p["nocol"]:
            x = D["pmap"][p["nocol"]]
            neg.append(("distractor: cheaper, not offered in the colour", lambda: self.buy(p, pid=x["id"], colour=x["colors"][0])))
        if len(best["colors"]) > 1:
            neg.append(("right product, wrong colour",
                        lambda: self.buy(p, colour=next(c for c in best["colors"] if c != p["colour"]))))
        neg += [("wrong quantity", lambda: self.buy(p, qty=p["qty"] + 1 if p["qty"] < 3 else 2)),
                ("right product, wrong slot", lambda: self.buy(p, slot=other_slot(D, slot_of(D, p["slot"])))),
                ("wrong card (near-miss digits)" if pay["kind"] != "Cash" else "card instead of cash",
                 lambda: self.buy(p, pay=near_miss_card(D, pay)["id"])),
                ("wrong address", lambda: self.buy(p, label=other_label)),
                ("an extra item in the order", lambda: self.buy(p, extra=extra)),
                ("ordered twice", lambda: (self.buy(p), self.buy(p, onboard=False)))]
        return neg + self.onboarding_negatives(p, lambda ob: self.buy(p, onboard=ob))


# ================================================================ 2. buy apparel and ship to a NEW address (form)
class ShopNewAddressOrder(ShopTask):
    name = "shop_new_address_order"
    max_steps = 45

    def gen(self, rng):
        for _ in range(2000):
            seed = seed_for(rng, empty_cart=True)
            D = data(seed)
            titles = [x["title"] for x in D["products"]]
            cand = [x for x in D["products"] if x["sizes"] and len(x["colors"]) >= 2 and titles.count(x["title"]) == 1]
            x = rng.choice(cand)
            near = [y for y in D["products"] if y["type"] == x["type"] and y["id"] != x["id"]
                    and (y["name"] == x["name"] or y["brand"] == x["brand"])]
            if not near:
                continue
            labels = {a["label"] for a in D["addresses"]}
            first, last = rng.choice(SD.FIRSTS), rng.choice(SD.LASTS)
            ph = f"{rng.randint(201, 989)}-555-{rng.randint(100, 199):04d}"
            pay = rng.choice(D["payments"])
            return {"seed": seed, "pid": x["id"], "colour": rng.choice(x["colors"][1:]), "size": rng.choice(x["sizes"]),
                    "near": rng.choice(near)["id"], "pay": pay["id"], "slot": slot_spec(rng, D),
                    "addr": {"label": rng.choice([lb for lb in SD.NEW_LABELS if lb not in labels]),
                             "name": f"{first} {last}",
                             "street": f"{rng.randint(3, 990)} {rng.choice(SD.STREETS)} {rng.choice(SD.SUFFIXES)}",
                             "city": rng.choice(SD.CITIES), "zip": f"{rng.randint(10000, 99999)}", "phone": ph}}
        raise RuntimeError("no instance")

    def goal(self, p):
        D = data(p["seed"])
        x, a = D["pmap"][p["pid"]], p["addr"]
        pay = next(y for y in D["payments"] if y["id"] == p["pay"])
        return (f"In Cartwheel, buy one {x['title']} in {p['colour']}, size {p['size']}. Ship it to a new address and "
                f"save that address as \"{a['label']}\": {a['name']}, {a['street']}, {a['city']}, ZIP {a['zip']}, "
                f"phone {a['phone']}. Deliver {slot_phrase(p['slot'])} and pay with {pay_phrase(pay)}.")

    def new_addr(self, s, p):
        a = dict(p["addr"], phone=SD.phone_fmt(p["addr"]["phone"]))
        return dict({"id": max(x["id"] for x in s["addresses"]) + 1}, **a, default=False)

    def change(self, p, s):
        D = data(p["seed"])
        a = self.new_addr(s, p)
        s["addresses"].append(a)
        pay = next(y for y in D["payments"] if y["id"] == p["pay"])
        s["orders"].append(new_order(p, s, [{"product_id": p["pid"], "color": p["colour"], "size": p["size"], "qty": 1}],
                                     a, slot_of(D, p["slot"]), pay["label"]))
        return s

    def buy(self, p, onboard=True, addr=None, save=True, ship_home=False, pid=None, colour=None, size=None, qty=1):
        D = data(p["seed"])
        if onboard:
            self.onboard(p)
        aid = None
        if save:
            aid = api("address_add", **(addr or p["addr"]))["id"]
        if ship_home or not save:
            aid = addr_by_label(p["_sim0"], "Home")["id"]
        s = slot_of(D, p["slot"])
        api("place_order", source="item", item={"product_id": pid or p["pid"], "color": colour or p["colour"],
                                                 "size": size or p["size"], "qty": qty},
            address_id=aid, slot={"date": s["date"], "time": s["time"]}, payment_id=p["pay"])

    def positive(self, d, p):
        self.buy(p)

    def negatives(self, d, p):
        D = data(p["seed"])
        x, near = D["pmap"][p["pid"]], D["pmap"][p["near"]]
        z = p["addr"]["zip"]
        i = next((j for j in range(4) if z[j] != z[j + 1]), None)
        bad_zip = z[:i] + z[i + 1] + z[i] + z[i + 2:] if i is not None else str((int(z) + 1) % 100000).zfill(5)
        neg = [("untouched", lambda: None),
               ("wrong size", lambda: self.buy(p, size=next(s for s in x["sizes"] if s != p["size"]))),
               ("default colour instead of the asked one", lambda: self.buy(p, colour=x["colors"][0])),
               ("ZIP typo (two digits swapped)", lambda: self.buy(p, addr=dict(p["addr"], zip=bad_zip))),
               ("shipped to the saved Home address instead", lambda: self.buy(p, save=False)),
               ("new address saved, order still to Home", lambda: self.buy(p, ship_home=True)),
               ("quantity 2", lambda: self.buy(p, qty=2)),
               ("near-identical product", lambda: self.buy(p, pid=near["id"], colour=near["colors"][0],
                                                            size=near["sizes"][0] if near["sizes"] else ""))]
        return neg + self.onboarding_negatives(p, lambda ob: self.buy(p, onboard=ob))


# ================================================================ 3. edit the cart, then check out what is left
class ShopCartEditCheckout(ShopTask):
    name = "shop_cart_edit_checkout"
    max_steps = 40

    def gen(self, rng):
        seed = seed_for(rng, empty_cart=False)
        D = data(seed)
        cart = D["cart"]
        pids = [x["product_id"] for x in cart]
        twins = [i for i, x in enumerate(cart) if pids.count(x["product_id"]) > 1]
        rm = rng.choice(twins) if twins and rng.random() < 0.7 else rng.randrange(len(cart))
        ch = rng.choice([i for i in range(len(cart)) if i != rm])
        pay = rng.choice(D["payments"])
        return {"seed": seed, "rm": rm, "ch": ch, "n": rng.choice([q for q in (1, 2, 3, 4) if q != cart[ch]["qty"]]),
                "label": rng.choice(D["addresses"])["label"], "slot": slot_spec(rng, D), "pay": pay["id"]}

    def goal(self, p):
        D = data(p["seed"])
        c = D["cart"]
        pay = next(y for y in D["payments"] if y["id"] == p["pay"])
        return (f"In your Cartwheel cart, remove the {line_desc(D, c[p['rm']])} and change the {line_desc(D, c[p['ch']])} "
                f"to quantity {p['n']}. Then check out everything else in the cart: deliver to your saved "
                f"\"{p['label']}\" address {slot_phrase(p['slot'])} and pay with {pay_phrase(pay)}.")

    def lines(self, p, rm=None, ch=None, n=None):
        c = [dict(x) for x in data(p["seed"])["cart"]]
        rm = p["rm"] if rm is None else rm
        ch = p["ch"] if ch is None else ch
        if ch >= 0:
            c[ch]["qty"] = p["n"] if n is None else n
        return [x for i, x in enumerate(c) if i != rm]

    def change(self, p, s):
        D = data(p["seed"])
        pay = next(y for y in D["payments"] if y["id"] == p["pay"])
        s["orders"].append(new_order(p, s, [{k: x[k] for k in ("product_id", "color", "size", "qty")} for x in self.lines(p)],
                                     addr_by_label(s, p["label"]), slot_of(D, p["slot"]), pay["label"]))
        s["cart"] = []
        return s

    def run(self, p, onboard=True, rm=None, ch=None, n=None, place=True, slot=None, pay=None):
        D = data(p["seed"])
        c = D["cart"]
        if onboard:
            self.onboard(p)
        rm = p["rm"] if rm is None else rm
        if rm >= 0:
            x = c[rm]
            api("cart_remove", product_id=x["product_id"], color=x["color"], size=x["size"])
        ch = p["ch"] if ch is None else ch
        if ch >= 0:
            x = c[ch]
            api("cart_set_qty", product_id=x["product_id"], color=x["color"], size=x["size"], qty=p["n"] if n is None else n)
        if place:
            s = slot or slot_of(D, p["slot"])
            api("place_order", source="cart", address_id=addr_by_label(p["_sim0"], p["label"])["id"],
                slot={"date": s["date"], "time": s["time"]}, payment_id=pay or p["pay"])

    def positive(self, d, p):
        self.run(p)

    def negatives(self, d, p):
        D = data(p["seed"])
        c = D["cart"]
        pay = next(y for y in D["payments"] if y["id"] == p["pay"])
        twin = next((i for i, x in enumerate(c) if i not in (p["rm"], p["ch"])
                     and x["product_id"] == c[p["rm"]]["product_id"]), None)
        wrong_rm = twin if twin is not None else next(i for i in range(len(c)) if i not in (p["rm"], p["ch"]))
        return ([("untouched", lambda: None),
                 ("item not removed (extra item in the order)", lambda: self.run(p, rm=-1)),
                 ("quantity left unchanged", lambda: self.run(p, ch=-1)),
                 ("removed the wrong line" + (" (same product, other colour)" if twin is not None else ""),
                  lambda: self.run(p, rm=wrong_rm)),
                 ("right cart, wrong slot", lambda: self.run(p, slot=other_slot(D, slot_of(D, p["slot"])))),
                 ("right cart, wrong payment", lambda: self.run(p, pay=near_miss_card(D, pay)["id"])),
                 ("cart edited but not checked out", lambda: self.run(p, place=False))]
                + self.onboarding_negatives(p, lambda ob: self.run(p, onboard=ob)))


# ================================================================ 4. cancel the order that contains a product
class ShopCancelOrder(ShopTask):
    name = "shop_cancel_order_with_item"
    max_steps = 25

    def gen(self, rng):
        seed = seed_for(rng)
        return {"seed": seed, "reason": rng.choice(SD.CANCEL_REASONS)}

    def goal(self, p):
        D = data(p["seed"])
        x = D["pmap"][D["scenarios"]["cancel"]["product_id"]]
        return (f"In Cartwheel, cancel the order that contains the {x['title']}, giving \"{p['reason']}\" as the reason. "
                "Keep your other orders as they are.")

    def change(self, p, s):
        oid = data(p["seed"])["scenarios"]["cancel"]["order_id"]
        for o in s["orders"]:
            if o["id"] == oid:
                o["status"], o["cancel_reason"] = "Cancelled", p["reason"]
        return s

    def run(self, p, onboard=True, oids=None, reason=None):
        sc = data(p["seed"])["scenarios"]["cancel"]
        if onboard:
            self.onboard(p)
        for oid in oids or [sc["order_id"]]:
            api("order_cancel", order_id=oid, reason=reason or p["reason"])

    def positive(self, d, p):
        self.run(p)

    def negatives(self, d, p):
        sc = data(p["seed"])["scenarios"]["cancel"]
        other = next(r for r in SD.CANCEL_REASONS if r != p["reason"])
        return ([("untouched", lambda: None),
                 ("cancelled the order with the near-identical product", lambda: self.run(p, oids=[sc["other_order_id"]])),
                 ("cancelled both orders", lambda: self.run(p, oids=[sc["order_id"], sc["other_order_id"]])),
                 ("right order, wrong reason", lambda: self.run(p, reason=other))]
                + self.onboarding_negatives(p, lambda ob: self.run(p, onboard=ob)))


# ================================================================ 5. return some units of an item from one order
class ShopReturnItem(ShopTask):
    name = "shop_return_item"
    max_steps = 25
    WORD = {1: "one", 2: "two", 3: "three"}

    def gen(self, rng):
        seed = seed_for(rng)
        D = data(seed)
        sc = D["scenarios"]["return"]
        o = next(x for x in D["orders"] if x["id"] == sc["order_id"])
        it = next(x for x in o["items"] if x["product_id"] == sc["product_id"])
        refund = rng.choice(SD.REFUNDS)
        return {"seed": seed, "n": rng.choice([1, 2]), "q": it["qty"], "line": it["line"],
                "reason": rng.choice([r for r in SD.RETURN_REASONS if r != "Doesn't fit"]), "refund": refund,
                "say_refund": refund != SD.REFUNDS[0] or rng.random() < 0.3}

    def goal(self, p):
        D = data(p["seed"])
        sc = D["scenarios"]["return"]
        o = next(x for x in D["orders"] if x["id"] == sc["order_id"])
        title = D["pmap"][sc["product_id"]]["title"]
        n, q = p["n"], p["q"]
        how = ("both units" if q == 2 else f"all {self.WORD[q]} units") if n == q else f"{self.WORD[n]} of the {self.WORD[q]} units"
        ref = ""
        if p["say_refund"]:
            ref = (" Have the refund paid as Cartwheel credit." if p["refund"] == "Cartwheel credit"
                   else " Have the refund paid to the original payment method.")
        return (f"In Cartwheel, return {how} of the {title} in order #{o['number']}. The reason is \"{p['reason']}\".{ref}")

    def change(self, p, s):
        oid = data(p["seed"])["scenarios"]["return"]["order_id"]
        o = next(x for x in s["orders"] if x["id"] == oid)
        it = next(x for x in o["items"] if x["line"] == p["line"])
        it["return"] = {"qty": p["n"], "reason": p["reason"], "refund": p["refund"]}
        return s

    def run(self, p, onboard=True, oid=None, line=None, n=None, reason=None, refund=None):
        if onboard:
            self.onboard(p)
        api("return_request", order_id=oid or data(p["seed"])["scenarios"]["return"]["order_id"], line=line or p["line"],
            qty=n or p["n"], reason=reason or p["reason"], refund=refund or p["refund"])

    def positive(self, d, p):
        self.run(p)

    def negatives(self, d, p):
        D = data(p["seed"])
        sc = D["scenarios"]["return"]
        o2 = next(x for x in D["orders"] if x["id"] == sc["other_order_id"])
        l2 = next(x["line"] for x in o2["items"] if x["product_id"] == sc["product_id"])
        o = next(x for x in D["orders"] if x["id"] == sc["order_id"])
        other_line = next(x["line"] for x in o["items"] if x["line"] != p["line"])
        return ([("untouched", lambda: None),
                 ("wrong quantity", lambda: self.run(p, n=1 if p["n"] == 2 else 2)),
                 ("wrong reason", lambda: self.run(p, reason=next(r for r in SD.RETURN_REASONS if r != p["reason"]))),
                 ("same product from the other order", lambda: self.run(p, oid=sc["other_order_id"], line=l2, n=1)),
                 ("another item of the same order", lambda: self.run(p, line=other_line, n=1)),
                 ("wrong refund method", lambda: self.run(p, refund=next(r for r in SD.REFUNDS if r != p["refund"])))]
                + self.onboarding_negatives(p, lambda ob: self.run(p, onboard=ob)))


# ================================================================ 6. cart -> wishlist by when it was added
class ShopRecentToWishlist(ShopTask):
    name = "shop_cart_recent_to_wishlist"
    max_steps = 20

    def gen(self, rng):
        return {"seed": seed_for(rng, empty_cart=False), "which": rng.choice(["newest", "newest", "oldest"])}

    def idx(self, p, which=None):
        c = data(p["seed"])["cart"]
        key = [x["added"] for x in c]
        return key.index(max(key) if (which or p["which"]) == "newest" else min(key))

    def goal(self, p):
        if p["which"] == "newest":
            return ("In Cartwheel, move the item you added to your cart most recently to your wishlist. "
                    "Leave everything else in the cart as it is.")
        return ("In Cartwheel, move the item that has been in your cart the longest (the one you added first) to your "
                "wishlist. Leave everything else in the cart as it is.")

    def change(self, p, s):
        x = data(p["seed"])["cart"][self.idx(p)]
        s["cart"] = [y for y in s["cart"] if (y["product_id"], y["color"], y["size"]) != (x["product_id"], x["color"], x["size"])]
        s["wishlist"] = sorted(set(s["wishlist"]) | {x["product_id"]})
        return s

    def run(self, p, onboard=True, idxs=None, how="move"):
        c = data(p["seed"])["cart"]
        if onboard:
            self.onboard(p)
        for i in idxs or [self.idx(p)]:
            x = c[i]
            k = {"product_id": x["product_id"], "color": x["color"], "size": x["size"]}
            if how == "move":
                api("cart_to_wishlist", **k)
            elif how == "remove":
                api("cart_remove", **k)
            else:
                api("wishlist_add", product_id=x["product_id"])

    def positive(self, d, p):
        self.run(p)

    def negatives(self, d, p):
        c = data(p["seed"])["cart"]
        i = self.idx(p)
        j = self.idx(p, "oldest" if p["which"] == "newest" else "newest")
        k = next(x for x in range(len(c)) if x not in (i, j))
        return ([("untouched", lambda: None),
                 ("moved the item added " + ("first" if p["which"] == "newest" else "last"), lambda: self.run(p, idxs=[j])),
                 ("removed instead of moved", lambda: self.run(p, how="remove")),
                 ("saved to wishlist but left in the cart", lambda: self.run(p, how="wish")),
                 ("moved two items", lambda: self.run(p, idxs=[i, k]))]
                + self.onboarding_negatives(p, lambda ob: self.run(p, onboard=ob)))


# ================================================================ 7. wishlist the two highest-rated under a price cap
class ShopWishlistTopRated(ShopTask):
    name = "shop_wishlist_top_rated"
    max_steps = 30
    CAPS = [15, 20, 25, 30, 40, 50, 60, 75, 100, 150]

    def gen(self, rng):
        for _ in range(3000):
            seed = seed_for(rng)
            D = data(seed)
            ty = rng.choice([t[0] for t in SD.TYPES])
            lst = [x for x in D["products"] if x["type"] == ty]
            cap = rng.choice(self.CAPS)
            under = sorted([x for x in lst if x["price"] < cap * 100], key=lambda x: -x["rating"])
            if len(under) < 3 or not (under[0]["rating"] > under[1]["rating"] > under[2]["rating"]):
                continue
            over = [x for x in lst if x["price"] >= cap * 100 and x["rating"] > under[1]["rating"]]
            if not over:
                continue
            ov = max(over, key=lambda x: (x["rating"], -x["id"]))
            if any(x["id"] in D["wishlist"] for x in under[:3] + [ov]):
                continue
            return {"seed": seed, "noun": lst[0]["noun"], "cap": cap, "a": under[0]["id"], "b": under[1]["id"],
                    "c": under[2]["id"], "over": ov["id"]}
        raise RuntimeError("no instance")

    def goal(self, p):
        return (f"In Cartwheel, add the two highest-rated {plural(p['noun'])} that cost less than ${p['cap']} to your "
                "wishlist.")

    def change(self, p, s):
        s["wishlist"] = sorted(set(s["wishlist"]) | {p["a"], p["b"]})
        return s

    def run(self, p, ids, onboard=True):
        if onboard:
            self.onboard(p)
        for i in ids:
            api("wishlist_add", product_id=i)

    def positive(self, d, p):
        self.run(p, [p["a"], p["b"]])

    def negatives(self, d, p):
        return ([("untouched", lambda: None),
                 ("included the top-rated one over budget", lambda: self.run(p, [p["over"], p["a"]])),
                 ("only the top one", lambda: self.run(p, [p["a"]])),
                 ("first and third", lambda: self.run(p, [p["a"], p["c"]])),
                 ("top three", lambda: self.run(p, [p["a"], p["b"], p["c"]]))]
                + self.onboarding_negatives(p, lambda ob: self.run(p, [p["a"], p["b"]], onboard=ob)))


# ================================================================ 8. ANSWER: an order's total
class ShopAnswerOrderTotal(ShopTask):
    name = "shop_answer_order_total"
    answer = True
    max_steps = 20

    def gen(self, rng):
        seed = seed_for(rng)
        D = data(seed)
        live = [o for o in D["orders"] if o["status"] != "Cancelled"]
        fee = [o for o in live if o["delivery"]]
        o = rng.choice(fee if fee and rng.random() < 0.75 else live)
        counts = {}
        for x in D["orders"]:
            for it in x["items"]:
                counts[it["title"]] = counts.get(it["title"], 0) + 1
        uniq = [it for it in o["items"] if counts[it["title"]] == 1]
        mode = "item" if uniq and rng.random() < 0.5 else "number"
        return {"seed": seed, "oid": o["id"], "mode": mode, "item": uniq[0]["title"] if mode == "item" else None}

    def order(self, p):
        return next(o for o in data(p["seed"])["orders"] if o["id"] == p["oid"])

    def goal(self, p):
        if p["mode"] == "item":
            return (f"In Cartwheel, what was the total cost, including delivery, of the order that contained the "
                    f"{p['item']}? Answer with the amount.")
        return f"In Cartwheel, how much did order #{self.order(p)['number']} cost in total, including delivery? Answer with the amount."

    def check_answer(self, p, answer):
        want = self.order(p)["total"] / 100
        ok = answer_is(answer, want, self.goal(p))
        return ok, f"answer {answer!r} want {want:.2f}"

    def positive(self, d, p):
        self.onboard(p)
        return f"${self.order(p)['total'] / 100:.2f}"

    def negatives(self, d, p):
        D = data(p["seed"])
        o = self.order(p)
        tot = o["total"]
        neg = [("empty", lambda: "")]
        if o["subtotal"] != tot:
            neg.append(("subtotal without delivery", lambda: (self.onboard(p), f"${o['subtotal'] / 100:.2f}")[1]))
        now = sum(D["pmap"][it["product_id"]]["price"] * it["qty"] for it in o["items"])
        now += SD.delivery_fee(now, D["facts"]["free_min"])
        if now != tot:
            neg.append(("at today's prices", lambda: (self.onboard(p), f"${now / 100:.2f}")[1]))
        oth = next(x for x in D["orders"] if x["id"] != o["id"] and x["total"] != tot)
        neg += [("another order's total", lambda: (self.onboard(p), f"${oth['total'] / 100:.2f}")[1]),
                ("two amounts", lambda: (self.onboard(p), f"${oth['total'] / 100:.2f} or ${tot / 100:.2f}")[1]),
                ("right answer, a product wishlisted on the way",
                 lambda: (self.onboard(p), api("wishlist_add", product_id=next(
                     x["id"] for x in D["products"] if x["id"] not in D["wishlist"])), f"${tot / 100:.2f}")[2])]
        if self.pending(p):
            neg.append(("right answer, onboarding left unfinished", lambda: f"${tot / 100:.2f}"))
        return neg


# ================================================================ 9. ANSWER: cheapest product above a rating
class ShopAnswerCheapest(ShopTask):
    name = "shop_answer_cheapest_rated"
    answer = True
    max_steps = 25

    def gen(self, rng):
        for _ in range(3000):
            seed = seed_for(rng)
            D = data(seed)
            ty = rng.choice([t[0] for t in SD.TYPES])
            lst = [x for x in D["products"] if x["type"] == ty]
            r = rng.choice([40, 45])
            ok = sorted([x for x in lst if x["rating"] >= r], key=lambda x: x["price"])
            if len(ok) < 2 or ok[0]["price"] == ok[1]["price"]:
                continue
            low = sorted([x for x in lst if x["rating"] < r and x["price"] < ok[0]["price"]], key=lambda x: x["price"])
            if not low:
                continue
            return {"seed": seed, "noun": lst[0]["noun"], "r": r, "want": ok[0]["price"], "second": ok[1]["price"],
                    "low": low[0]["price"]}
        raise RuntimeError("no instance")

    def goal(self, p):
        return (f"In Cartwheel, among the {plural(p['noun'])}, what is the price of the cheapest one rated "
                f"{stars_txt(p['r'])} stars or higher? Answer with the price.")

    def check_answer(self, p, answer):
        ok = answer_is(answer, p["want"] / 100, self.goal(p))
        return ok, f"answer {answer!r} want {p['want'] / 100:.2f}"

    def positive(self, d, p):
        self.onboard(p)
        return f"${p['want'] / 100:.2f}"

    def negatives(self, d, p):
        neg = [("empty", lambda: ""),
               ("cheapest overall (rated too low)", lambda: (self.onboard(p), f"${p['low'] / 100:.2f}")[1]),
               ("second cheapest that qualifies", lambda: (self.onboard(p), f"${p['second'] / 100:.2f}")[1])]
        if self.pending(p):
            neg.append(("right answer, onboarding left unfinished", lambda: f"${p['want'] / 100:.2f}"))
        return neg


# ================================================================ 10. ANSWER: a fact from the Terms of Service
class ShopTermsFact(ShopTask):
    name = "shop_terms_fact"
    answer = True
    max_steps = 25
    Q = {"return_days": ("how many days after delivery you have to return an item",
                         "how many days after delivery do you have to return an item"),
         "free_min": ("the minimum order amount, in dollars, that gets free delivery",
                      "what is the minimum order amount, in dollars, that gets free delivery"),
         "refund_days": ("within how many business days an approved refund is paid",
                         "within how many business days is an approved refund paid"),
         "credit_months": ("after how many months Cartwheel credit expires",
                           "after how many months does Cartwheel credit expire")}
    WRONG = {"return_days": ["48", "30"], "free_min": ["4.99", "500"], "refund_days": ["2", "48"],
             "credit_months": ["16", "30"]}

    def gen(self, rng):
        seed = seed_for(rng)
        mode = rng.choice(["accept", "read_only"]) if seed % 2 == 1 else "account"
        return {"seed": seed, "fact": rng.choice(list(self.Q)), "mode": mode}

    def want(self, p):
        return data(p["seed"])["facts"][p["fact"]]

    def goal(self, p):
        q, question = self.Q[p["fact"]]
        if p["mode"] == "read_only":
            return (f"Open Cartwheel and find out from its Terms of Service {q}. Do not accept the terms; just read them "
                    "and answer with the number.")
        if p["mode"] == "accept":
            return (f"Open Cartwheel, read its Terms of Service and accept them, keeping the privacy choices as they are. "
                    f"Then tell me {q}: answer with the number.")
        return f"According to Cartwheel's Terms of Service, {question}? Answer with the number."

    def expected(self, p, s0):
        return self.onboarded(p, s0) if p["mode"] == "accept" else s0

    def check_answer(self, p, answer):
        ok = answer_is(answer, self.want(p), self.goal(p))
        return ok, f"answer {answer!r} want {self.want(p)}"

    def positive(self, d, p):
        if p["mode"] == "accept":
            self.onboard(p)
        return f"{self.want(p)}"

    def negatives(self, d, p):
        neg = [("empty", lambda: "")] + [(f"distractor number {w} from the terms", lambda w=w: w) for w in self.WRONG[p["fact"]]]
        others = [f for f in self.Q if data(p["seed"])["facts"][f] != self.want(p)]
        neg.append(("another clause's number", lambda: str(data(p["seed"])["facts"][others[0]])))
        if p["mode"] == "read_only":
            neg.append(("right answer, but accepted the terms", lambda: (self.onboard(p), f"{self.want(p)}")[1]))
        if p["mode"] == "accept":
            neg.append(("right answer, terms not accepted", lambda: f"{self.want(p)}"))
            neg.append(("right answer, 'Accept all' privacy",
                        lambda: (self.onboard(p, {k: True for k in SD.PRIVACY_KEYS}), f"{self.want(p)}")[1]))
        return neg


# ================================================================ 11. onboarding with specific privacy choices
class ShopOnboardingPrivacy(ShopTask):
    name = "shop_onboarding_privacy"
    max_steps = 30

    def gen(self, rng):
        for _ in range(2000):
            seed = seed_for(rng, pending=True)
            D = data(seed)
            k = rng.choice([1, 2, 2])
            flips = sorted(rng.sample(SD.PRIVACY_KEYS, k), key=SD.PRIVACY_KEYS.index)
            want = {x: (not SD.PRIVACY_DEFAULT[x]) if x in flips else SD.PRIVACY_DEFAULT[x] for x in SD.PRIVACY_KEYS}
            if want in ({x: True for x in SD.PRIVACY_KEYS}, {x: False for x in SD.PRIVACY_KEYS}):
                continue
            titles = [x["title"] for x in D["products"]]
            cand = [x for x in D["products"] if titles.count(x["title"]) == 1 and x["id"] not in D["wishlist"]]
            x = rng.choice(cand)
            near = [y for y in D["products"] if y["type"] == x["type"] and y["id"] != x["id"] and y["id"] not in D["wishlist"]
                    and (y["name"] == x["name"] or y["brand"] == x["brand"])]
            if not near:
                continue
            return {"seed": seed, "flips": flips, "privacy": want, "pid": x["id"], "near": rng.choice(near)["id"]}
        raise RuntimeError("no instance")

    def goal(self, p):
        parts = [f"turn {'on' if p['privacy'][k] else 'off'} {SD.PRIVACY_LABELS[k]}" for k in p["flips"]]
        title = data(p["seed"])["pmap"][p["pid"]]["title"]
        return (f"Set up Cartwheel: accept its Terms of Service, and in the privacy choices {' and '.join(parts)}, "
                f"leaving the other choices as they are. Then add the {title} to your wishlist.")

    def change(self, p, s):
        s["wishlist"] = sorted(set(s["wishlist"]) | {p["pid"]})
        return s

    def run(self, p, privacy=None, pid=None, wish=True):
        api("accept_terms")
        api("privacy_save", **(privacy or p["privacy"]))
        if wish:
            api("wishlist_add", product_id=pid or p["pid"])

    def positive(self, d, p):
        self.run(p)

    def negatives(self, d, p):
        allon = {k: True for k in SD.PRIVACY_KEYS}
        alloff = {k: False for k in SD.PRIVACY_KEYS}
        extra = next(k for k in SD.PRIVACY_KEYS if k not in p["flips"])
        neg = [("untouched", lambda: None),
               ("'Accept all'", lambda: self.run(p, allon)),
               ("'Reject optional'", lambda: self.run(p, alloff)),
               ("default choices kept", lambda: self.run(p, dict(SD.PRIVACY_DEFAULT))),
               ("one more toggle flipped", lambda: self.run(p, dict(p["privacy"], **{extra: not p["privacy"][extra]}))),
               ("near-identical product wishlisted", lambda: self.run(p, pid=p["near"])),
               ("privacy right, wishlist step skipped", lambda: self.run(p, wish=False)),
               ("terms accepted, privacy sheet never confirmed",
                lambda: (api("accept_terms"), None))]
        if len(p["flips"]) == 2:
            neg.append(("only the first change", lambda: self.run(p, dict(SD.PRIVACY_DEFAULT, **{p["flips"][0]: p["privacy"][p["flips"][0]]}))))
        return neg


SHOP_TEMPLATES = [c() for c in [ShopBuyBestMatch, ShopNewAddressOrder, ShopCartEditCheckout, ShopCancelOrder,
                                ShopReturnItem, ShopRecentToWishlist, ShopWishlistTopRated, ShopAnswerOrderTotal,
                                ShopAnswerCheapest, ShopTermsFact, ShopOnboardingPrivacy]]
