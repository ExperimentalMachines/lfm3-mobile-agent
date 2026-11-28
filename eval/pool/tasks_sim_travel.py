"""Round 15 sim app "travel" (Wayfare, simapps/travel): flight + hotel booking tasks with EXACT state checks.

Every template's expected(p, s0) is the complete /state a correct solution leaves: s0 plus exactly the requested change
(a new booking with the right flight, fare, cabin, passengers and seats; a cancelled or changed booking), so an extra
booking, a wrong seat, a wrong fare or an extra cancelled booking fails. Inventory and the seeded bookings come from
simapps/travel/wayfare.py (the same code the server uses), so gen() can pick targets with known distractors.

Onboarding: for about half the seeds the app opens on a Terms of Service screen (Accept stays disabled until the user
scrolls to the end and ticks "I have read the terms") followed by privacy choices. When it is pending, a task that
needs the app expects the terms accepted and the privacy choices left at their defaults (unless the goal asks for
specific choices); travel_answer_terms_fact only reads the terms and expects nothing accepted.
"""
import copy
import importlib.util
import os
import re
import sys
import time
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from simapps_base import SimTask, _diff, sim_api, sim_state  # noqa: E402
from tasks import answer_has  # noqa: E402

_WF = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "simapps", "travel",
                   "wayfare.py")
if "wayfare" not in sys.modules:
    _spec = importlib.util.spec_from_file_location("wayfare", _WF)
    sys.modules["wayfare"] = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(sys.modules["wayfare"])
W = sys.modules["wayfare"]

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
AMENITY_PHRASE = {"breakfast": "free breakfast", "pool": "a pool", "parking": "free parking", "gym": "a gym",
                  "spa": "a spa", "pets": "pets allowed"}
PRIVACY_PHRASE = {"share_partners": "sharing trip data with partners", "personalised_offers": "personalised offers",
                  "usage_analytics": "usage analytics", "price_alerts": "price-drop emails"}


# ------------------------------------------------------------------ helpers
def say_day(day):
    d = date.fromisoformat(day)
    return f"{MONTHS[d.month - 1]} {d.day}"


def city(code):
    return W.CITIES[code][0]


def rand_day(rng, lo, hi):
    return W.iso(W.TODAY + timedelta(days=rng.randint(lo, hi)))


def rand_person(rng, avoid=()):
    while True:
        f, l = rng.choice(W.FIRSTS), rng.choice(W.LASTS)
        if W.norm_name(f, l) not in avoid:
            return f, l


def s0_of(seed):
    return W.initial_state(seed)


def taken0(seed, fid):
    return W.base_taken(seed, fid) | W.user_taken(s0_of(seed)["flight_bookings"], fid)


def cheapest_nonstop(fl):
    return min((f for f in fl if f["stops"] == 0), key=lambda f: f["price"])


def window_rows(seed, fid, cabin="economy"):
    """Rows where exactly one window seat is free (so "the free window seat in row R" is unique), with that seat and a
    free aisle seat of the same row."""
    rows, letters = W.LAYOUT[cabin]
    tk = taken0(seed, fid)
    out = {}
    for r in rows:
        win = [f"{r}{c}" for c in "AF" if f"{r}{c}" not in tk]
        aisle = [f"{r}{c}" for c in "CD" if f"{r}{c}" not in tk]
        if len(win) == 1 and aisle:
            out[r] = (win[0], aisle[0])
    return out


def free_or_none(seed, fid, seat):
    return seat if seat and seat not in taken0(seed, fid) else None


def next_id(recs):
    return max([b["id"] for b in recs], default=0) + 1


def flight_rec(seed, recs, cabin, pax, legs):
    return W.flight_record(seed, {"id": next_id(recs), "status": "confirmed", "cabin": cabin, "adults": len(pax),
                                  "passengers": [W.norm_name(f, l) for f, l in pax], "change_fees": 0,
                                  "legs": [{"flight": f, "fare": fa, "seats": list(se)} for f, fa, se in legs]})


def hotel_rec(seed, recs, hid, room, checkin, nights, rooms, adults, guest):
    return W.hotel_record(seed, {"id": next_id(recs), "status": "confirmed", "hotel": hid, "room": room,
                                 "checkin": checkin, "nights": nights, "rooms": rooms, "adults": adults,
                                 "guest": W.norm_name(*guest)})


def api_book_flight(cabin, pax, legs):
    return sim_api("travel", "book_flight", {
        "cabin": cabin, "adults": len(pax), "passengers": [{"first": f, "last": l} for f, l in pax],
        "legs": [{"flight": f, "fare": fa, "seats": list(se)} for f, fa, se in legs]})


def api_book_hotel(hid, room, checkin, nights, rooms, adults, guest):
    return sim_api("travel", "book_hotel", {"hotel": hid, "room": room, "checkin": checkin, "nights": nights,
                                            "rooms": rooms, "adults": adults,
                                            "guest": {"first": guest[0], "last": guest[1]}})


def api_cancel(kind, bid):
    return sim_api("travel", "cancel", {"kind": kind, "id": bid})


def api_change_flight(bid, fid, leg=0):
    return sim_api("travel", "change_flight", {"id": bid, "leg": leg, "flight": fid})


def times_in(answer):
    """[(hour, minute, had_am_pm)] for every clock time written in the answer (am/pm converted to 24 h)."""
    out = []
    for hh, mm, ap in re.findall(r"(\d{1,2})[:.h](\d{2})\s*([ap]\.?\s?m\.?)?", (answer or "").lower()):
        hh, mm = int(hh), int(mm)
        out.append((hh % 12 + (12 if ap.startswith("p") else 0), mm, True) if ap else (hh, mm, False))
    return out


# ------------------------------------------------------------------ base class
class TravelTask(SimTask):
    simapp = "travel"
    split = "train"
    uses_app = True          # needs the app past onboarding (pending onboarding -> terms accepted, default privacy)
    privacy_negative = True  # add the generic "correct + a privacy choice changed" near miss

    def expected(self, p, s0):
        s = copy.deepcopy(s0)
        if self.uses_app and not s["onboarding"]["terms_accepted"]:
            s["onboarding"]["terms_accepted"] = True
        self.change(p, s)
        return s

    def change(self, p, s):
        pass

    def check(self, d, p, answer):
        time.sleep(1.0)  # let a last form submission land
        s = sim_state(self.simapp)
        want = self.expected(p, copy.deepcopy(p["_sim0"]))
        st_ok = s == want
        st_info = "state exact" if st_ok else "state differs: " + "; ".join(_diff(want, s))
        if self.answer:
            ok, info = self.check_answer(p, answer)
            return ok and st_ok, f"{info} | {st_info}"
        return st_ok, st_info

    # ---- scripted helpers (validation only)
    def pending(self, p):
        return not p["_sim0"]["onboarding"]["terms_accepted"]

    def onboard(self, p):
        """Pass onboarding (default privacy unless p["_onb_priv"]) if it is still pending; idempotent."""
        if self.uses_app and not sim_state("travel")["onboarding"]["terms_accepted"]:
            sim_api("travel", "onboarding", {"accept_terms": True, "privacy": p.get("_onb_priv") or {}})

    def near_misses(self, d, p):
        return []

    def negatives(self, d, p):
        out = self.near_misses(d, p)
        if self.privacy_negative:
            if self.pending(p):
                out.append(("correct, but partner sharing switched on during setup", lambda: self._with_priv(d, p)))
            else:
                cur = p["_sim0"]["onboarding"]["privacy"]["share_partners"]
                out.append(("correct + partner sharing toggled", lambda: self._then(
                    d, p, lambda: sim_api("travel", "privacy", {"privacy": {"share_partners": not cur}}))))
        return out

    def _then(self, d, p, fn):
        r = self.positive(d, p)
        fn()
        return r

    def _with_priv(self, d, p):
        p["_onb_priv"] = {"share_partners": True}
        try:
            return self.positive(d, p)
        finally:
            p.pop("_onb_priv", None)


# ------------------------------------------------------------------ 1. one-way, cheapest nonstop, window seat by row
class TravelOnewayNonstop(TravelTask):
    name = "travel_flight_oneway_nonstop"
    max_steps = 40

    def gen(self, rng):
        while True:
            seed = rng.randint(1, 999999)
            o, d = rng.sample(sorted(W.CITIES), 2)
            day = rand_day(rng, 2, 57)
            fl = W.flights(seed, o, d, day)
            tgt = cheapest_nonstop(fl)
            rows = window_rows(seed, tgt["id"])
            if not rows:
                continue
            row = rng.choice(sorted(rows))
            first, last = rand_person(rng, [W.world(seed)["user"]])
            return {"seed": seed, "o": o, "d": d, "day": day, "flight": tgt["id"], "fare": rng.choice(W.FARES),
                    "first": first, "last": last, "row": row, "seat": rows[row][0], "aisle": rows[row][1]}

    def goal(self, p):
        return (f"Book the cheapest nonstop one-way flight from {city(p['o'])} to {city(p['d'])} on {say_day(p['day'])}, "
                f"economy class with the {W.FARE_LABEL[p['fare']]} fare, for {p['first']} {p['last']}, and give them "
                f"the free window seat in row {p['row']}.")

    def _book(self, p, fid=None, fare=None, seat="__"):
        fid = fid or p["flight"]
        seat = p["seat"] if seat == "__" else seat
        return api_book_flight("economy", [(p["first"], p["last"])], [(fid, fare or p["fare"], [seat])])

    def change(self, p, s):
        s["flight_bookings"].append(flight_rec(p["seed"], s["flight_bookings"], "economy", [(p["first"], p["last"])],
                                               [(p["flight"], p["fare"], [p["seat"]])]))

    def positive(self, d, p):
        self.onboard(p)
        self._book(p)

    def near_misses(self, d, p):
        seed, fl = p["seed"], W.flights(p["seed"], p["o"], p["d"], p["day"])
        nmin = W.get_flight(seed, p["flight"])["price"]
        cheaper = min(fl, key=lambda f: f["price"])                       # a 1-stop, cheaper than every nonstop
        twin = next(f for f in fl if f["stops"] == 1 and f["price"] == nmin)
        nxt = cheapest_nonstop(W.flights(seed, p["o"], p["d"], W.day_add(p["day"], 1)))
        other_fare = W.FARES[(W.FARES.index(p["fare"]) + 1) % 3]
        on = lambda f: free_or_none(seed, f["id"], p["seat"])  # noqa: E731
        return [
            ("cheaper 1-stop flight", lambda: (self.onboard(p), self._book(p, cheaper["id"], seat=on(cheaper)))),
            ("same price but 1 stop", lambda: (self.onboard(p), self._book(p, twin["id"], seat=on(twin)))),
            ("cheapest nonstop on the next day", lambda: (self.onboard(p), self._book(p, nxt["id"], seat=on(nxt)))),
            ("aisle seat in that row instead of the window", lambda: (self.onboard(p), self._book(p, seat=p["aisle"]))),
            (f"{W.FARE_LABEL[other_fare]} fare instead", lambda: (self.onboard(p), self._book(p, fare=other_fare))),
            ("no seat chosen", lambda: (self.onboard(p), self._book(p, seat=None))),
            ("booked twice", lambda: (self.positive(d, p), self._book(p, seat=None))),
            ("wrong flight booked and cancelled, then the right one", lambda: (
                self.onboard(p), api_cancel("flight", self._book(p, cheaper["id"], seat=None)["id"]), self._book(p))),
        ]


# ------------------------------------------------------------------ 2. round trip, cheapest nonstop each way
class TravelRoundTrip(TravelTask):
    name = "travel_flight_round_trip"
    max_steps = 55

    def gen(self, rng):
        while True:
            seed = rng.randint(1, 999999)
            o, d = rng.sample(sorted(W.CITIES), 2)
            out = rand_day(rng, 3, 50)
            ret = W.day_add(out, rng.randint(2, 9))
            if ret > W.iso(W.LAST_DAY - timedelta(days=1)):
                continue
            f0 = cheapest_nonstop(W.flights(seed, o, d, out))
            f1 = cheapest_nonstop(W.flights(seed, d, o, ret))
            r0, r1 = window_rows(seed, f0["id"]), window_rows(seed, f1["id"])
            rows = sorted(set(r0) & set(r1))
            if not rows:
                continue
            row = rng.choice(rows)
            first, last = rand_person(rng, [W.world(seed)["user"]])
            return {"seed": seed, "o": o, "d": d, "out": out, "ret": ret, "f0": f0["id"], "f1": f1["id"],
                    "fare": rng.choice(W.FARES), "first": first, "last": last, "row": row,
                    "s0": r0[row][0], "s1": r1[row][0], "a1": r1[row][1]}

    def goal(self, p):
        return (f"Book a round trip from {city(p['o'])} to {city(p['d'])}, leaving on {say_day(p['out'])} and returning "
                f"on {say_day(p['ret'])}: the cheapest nonstop flight in each direction, economy class, "
                f"{W.FARE_LABEL[p['fare']]} fare on both flights, for {p['first']} {p['last']}, with the free window "
                f"seat in row {p['row']} on each flight.")

    def _pax(self, p):
        return [(p["first"], p["last"])]

    def change(self, p, s):
        s["flight_bookings"].append(flight_rec(p["seed"], s["flight_bookings"], "economy", self._pax(p),
                                               [(p["f0"], p["fare"], [p["s0"]]), (p["f1"], p["fare"], [p["s1"]])]))

    def positive(self, d, p):
        self.onboard(p)
        api_book_flight("economy", self._pax(p), [(p["f0"], p["fare"], [p["s0"]]), (p["f1"], p["fare"], [p["s1"]])])

    def near_misses(self, d, p):
        seed = p["seed"]
        late = cheapest_nonstop(W.flights(seed, p["d"], p["o"], W.day_add(p["ret"], 1)))
        cheap0 = min(W.flights(seed, p["o"], p["d"], p["out"]), key=lambda f: f["price"])
        bk = lambda legs: (self.onboard(p), api_book_flight("economy", self._pax(p), legs))  # noqa: E731
        L0, L1 = (p["f0"], p["fare"], [p["s0"]]), (p["f1"], p["fare"], [p["s1"]])
        return [
            ("return one day later", lambda: bk([L0, (late["id"], p["fare"], [free_or_none(seed, late["id"], p["s1"])])])),
            ("cheaper 1-stop outbound", lambda: bk([(cheap0["id"], p["fare"], [free_or_none(seed, cheap0["id"], p["s0"])]), L1])),
            ("outbound only (one-way)", lambda: bk([L0])),
            ("two separate one-way bookings", lambda: (bk([L0]), api_book_flight("economy", self._pax(p), [L1]))),
            ("aisle seat on the return", lambda: bk([L0, (p["f1"], p["fare"], [p["a1"]])])),
            ("business class instead of economy", lambda: (self.onboard(p), api_book_flight(
                "business", self._pax(p), [(p["f0"], p["fare"], [None]), (p["f1"], p["fare"], [None])]))),
        ]


# ------------------------------------------------------------------ 3. airline + departure window, 2 adults, cabin, seats
class TravelAirlineEvening(TravelTask):
    name = "travel_flight_airline_evening"
    max_steps = 55

    def gen(self, rng):
        while True:
            seed = rng.randint(1, 999999)
            o, d = rng.sample(sorted(W.CITIES), 2)
            day = rand_day(rng, 2, 58)
            fl = W.flights(seed, o, d, day)
            al = rng.choice(W.route_airlines(seed, o, d))
            ev = sorted((f for f in fl if f["airline"] == al and f["dep"] >= 1080), key=lambda f: f["dep"])
            aft = sorted((f for f in fl if f["airline"] == al and 720 <= f["dep"] < 1080), key=lambda f: f["dep"])
            other = sorted((f for f in fl if f["airline"] != al and f["dep"] >= 1080), key=lambda f: f["dep"])
            if not ev or not aft or not other:
                continue
            tgt = ev[0]
            cabin = rng.choice(["premium", "business"])
            rows, letters = W.LAYOUT[cabin]
            pairs = [("A", "C"), ("D", "F")] if cabin == "business" else [("A", "B"), ("B", "C"), ("D", "E"), ("E", "F")]
            tk = taken0(seed, tgt["id"])
            free = [(f"{r}{a}", f"{r}{b}") for r in rows for a, b in pairs if f"{r}{a}" not in tk and f"{r}{b}" not in tk]
            if not free:
                continue
            s1, s2 = rng.choice(free)
            f1, l1 = rand_person(rng, [W.world(seed)["user"]])
            f2 = rng.choice([x for x in W.FIRSTS if x != f1])
            earlier_other = [f for f in other if f["dep"] < tgt["dep"]]
            return {"seed": seed, "o": o, "d": d, "day": day, "airline": al, "flight": tgt["id"], "cabin": cabin,
                    "fare": rng.choice(W.FARES), "pax": [[f1, l1], [f2, l1]], "seats": [s1, s2],
                    "aft": aft[-1]["id"], "other": (earlier_other[-1] if earlier_other else other[0])["id"],
                    "later": ev[1]["id"] if len(ev) > 1 else None}

    def goal(self, p):
        (f1, l1), (f2, l2) = p["pax"]
        return (f"Book the earliest {W.AIRLINES[p['airline']]} flight from {city(p['o'])} to {city(p['d'])} on "
                f"{say_day(p['day'])} that departs at 18:00 or later, {W.CABIN_LABEL[p['cabin']]} class, "
                f"{W.FARE_LABEL[p['fare']]} fare, for two adults: {f1} {l1} in seat {p['seats'][0]} and {f2} {l2} in "
                f"seat {p['seats'][1]}.")

    def _bk(self, p, fid=None, cabin=None, seats=None, pax=None):
        fid, cabin = fid or p["flight"], cabin or p["cabin"]
        pax = [tuple(x) for x in (pax or p["pax"])]
        seats = list(p["seats"]) if seats is None else seats
        self.onboard(p)
        return api_book_flight(cabin, pax, [(fid, p["fare"], seats)])

    def _free(self, p, fid):
        tk = taken0(p["seed"], fid)
        return [s if s not in tk else None for s in p["seats"]]

    def change(self, p, s):
        s["flight_bookings"].append(flight_rec(p["seed"], s["flight_bookings"], p["cabin"], [tuple(x) for x in p["pax"]],
                                               [(p["flight"], p["fare"], list(p["seats"]))]))

    def positive(self, d, p):
        self._bk(p)

    def near_misses(self, d, p):
        out = [
            ("same airline's last flight before 18:00", lambda: self._bk(p, p["aft"], seats=self._free(p, p["aft"]))),
            ("another airline's evening flight", lambda: self._bk(p, p["other"], seats=self._free(p, p["other"]))),
            ("economy instead", lambda: self._bk(p, cabin="economy", seats=[None, None])),
            ("seats swapped between the two travellers", lambda: self._bk(p, seats=[p["seats"][1], p["seats"][0]])),
            ("only the first traveller", lambda: self._bk(p, seats=[p["seats"][0]], pax=p["pax"][:1])),
        ]
        if p["later"]:
            out.append(("a later evening flight of the same airline",
                        lambda: self._bk(p, p["later"], seats=self._free(p, p["later"]))))
        return out


# ------------------------------------------------------------------ 4. hotel: filters + cheapest room
class TravelHotelCheapest(TravelTask):
    name = "travel_hotel_filtered_cheapest"
    max_steps = 40

    @staticmethod
    def _cands(seed, cityname, adults, pred):
        out = []
        for h in W.hotels(seed):
            if h["city"] == cityname and pred(h):
                out += [(r["price"], h["id"], r["code"]) for r in h["rooms"] if W.room_fits(r, adults, 1)]
        return sorted(out)

    def gen(self, rng):
        while True:
            seed = rng.randint(1, 999999)
            cityname = rng.choice(list(W.HOTEL_CITIES.values()))
            am = rng.choice([a for a, _ in W.AMENITIES])
            t = rng.choice([7, 8, 8])
            adults = rng.choice([1, 2, 2, 2])
            ok = self._cands(seed, cityname, adults, lambda h: am in h["amenities"] and h["rating"] >= t)
            if len(ok) < 2 or ok[0][0] == ok[1][0]:
                continue
            price, hid, room = ok[0]
            low = [c for c in self._cands(seed, cityname, adults, lambda h: am in h["amenities"] and h["rating"] < t) if c[0] < price]
            noam = [c for c in self._cands(seed, cityname, adults, lambda h: am not in h["amenities"] and h["rating"] >= t) if c[0] < price]
            if not low and not noam:
                continue
            pricier = [c for c in ok if c[1] == hid and c[2] != room]
            checkin, nights = rand_day(rng, 2, 50), rng.randint(2, 5)
            return {"seed": seed, "city": cityname, "amenity": am, "rating": t, "adults": adults, "hotel": hid,
                    "room": room, "checkin": checkin, "nights": nights,
                    "guest": list(rand_person(rng, [W.world(seed)["user"]])),
                    "low": low[0][1:] if low else None, "noam": noam[0][1:] if noam else None,
                    "pricier": pricier[0][2] if pricier else None}

    def goal(self, p):
        who = "1 adult" if p["adults"] == 1 else f"{p['adults']} adults"
        return (f"Book a hotel in {p['city']} for {p['nights']} nights from {say_day(p['checkin'])} for {who} in one "
                f"room: the cheapest room at a hotel with {AMENITY_PHRASE[p['amenity']]} and a guest rating of "
                f"{p['rating']}+. The lead guest is {p['guest'][0]} {p['guest'][1]}.")

    def _bk(self, p, hid=None, room=None, checkin=None, nights=None):
        self.onboard(p)
        return api_book_hotel(hid or p["hotel"], room or p["room"], checkin or p["checkin"], nights or p["nights"], 1,
                              p["adults"], p["guest"])

    def change(self, p, s):
        s["hotel_bookings"].append(hotel_rec(p["seed"], s["hotel_bookings"], p["hotel"], p["room"], p["checkin"],
                                             p["nights"], 1, p["adults"], p["guest"]))

    def positive(self, d, p):
        self._bk(p)

    def near_misses(self, d, p):
        out = [("one night fewer", lambda: self._bk(p, nights=p["nights"] - 1)),
               ("check-in one day later", lambda: self._bk(p, checkin=W.day_add(p["checkin"], 1))),
               ("booked twice", lambda: (self._bk(p), self._bk(p)))]
        if p["low"]:
            out.append((f"cheaper hotel rated below {p['rating']}", lambda: self._bk(p, *p["low"])))
        if p["noam"]:
            out.append((f"cheaper hotel without {AMENITY_PHRASE[p['amenity']]}", lambda: self._bk(p, *p["noam"])))
        if p["pricier"]:
            out.append(("a pricier room at the right hotel", lambda: self._bk(p, room=p["pricier"])))
        return out


# ------------------------------------------------------------------ 5. hotel: named hotel that exists in two cities
class TravelHotelTwin(TravelTask):
    name = "travel_hotel_named_city_rooms"
    max_steps = 40

    def gen(self, rng):
        while True:
            seed = rng.randint(1, 999999)
            w = W.world(seed)
            nm = w["trips"]["twin2"]
            tc, oc = rng.sample(w["trips"]["twin2_cities"], 2)
            h = next(x for x in w["hotels"] if x["city"] == tc and x["name"] == nm)
            oh = next(x for x in w["hotels"] if x["city"] == oc and x["name"] == nm)
            adults, rooms = rng.choice([(2, 1), (3, 2), (4, 2)])
            fit = [r for r in h["rooms"] if W.room_fits(r, adults, rooms)]
            if len(fit) < 2:
                continue
            r = rng.choice(fit)
            alt = rng.choice([x for x in fit if x["code"] != r["code"]])
            ofit = [x for x in oh["rooms"] if W.room_fits(x, adults, rooms)]
            orr = next((x for x in ofit if x["code"] == r["code"]), ofit[0] if ofit else None)
            if orr is None:
                continue
            checkin, nights = rand_day(rng, 2, 50), rng.randint(2, 4)
            return {"seed": seed, "name": nm, "city": tc, "hotel": h["id"], "room": r["code"], "room_name": r["name"],
                    "adults": adults, "rooms": rooms, "checkin": checkin, "nights": nights,
                    "guest": list(rand_person(rng, [w["user"]])), "other": [oh["id"], orr["code"]], "other_city": oc,
                    "alt": alt["code"]}

    def goal(self, p):
        rooms = f"{p['rooms']} rooms" if p["rooms"] > 1 else "1 room"
        return (f"Book {rooms} of the type \"{p['room_name']}\" at {p['name']} in {p['city']} for {p['adults']} adults, checking in on "
                f"{say_day(p['checkin'])} and checking out on {say_day(W.day_add(p['checkin'], p['nights']))}. "
                f"The lead guest is {p['guest'][0]} {p['guest'][1]}.")

    def _bk(self, p, hid=None, room=None, nights=None, rooms=None):
        self.onboard(p)
        return api_book_hotel(hid or p["hotel"], room or p["room"], p["checkin"], nights or p["nights"],
                              rooms or p["rooms"], p["adults"], p["guest"])

    def change(self, p, s):
        s["hotel_bookings"].append(hotel_rec(p["seed"], s["hotel_bookings"], p["hotel"], p["room"], p["checkin"],
                                             p["nights"], p["rooms"], p["adults"], p["guest"]))

    def positive(self, d, p):
        self._bk(p)

    def near_misses(self, d, p):
        return [(f"same hotel name in {p['other_city']}", lambda: self._bk(p, *p["other"])),
                ("a different room type", lambda: self._bk(p, room=p["alt"])),
                ("check-out one day early", lambda: self._bk(p, nights=p["nights"] - 1)),
                ("one room too many", lambda: self._bk(p, rooms=p["rooms"] + 1))]


# ------------------------------------------------------------------ 6. Trips: move a flight to the next day, same airline
class TravelChangeFlight(TravelTask):
    name = "travel_trip_change_flight"
    max_steps = 30

    def gen(self, rng):
        while True:
            seed = rng.randint(1, 999999)
            s0 = s0_of(seed)
            bid = rng.choice([1, 3])
            rec = next(b for b in s0["flight_bookings"] if b["id"] == bid)
            lg = rec["legs"][0]
            new_day = W.day_add(lg["date"], 1)
            fl = W.flights(seed, lg["from"], lg["to"], new_day)
            mine = sorted((f for f in fl if f["airline"] == lg["airline"] and f["stops"] == 0), key=lambda f: f["dep"])
            if not mine:
                continue
            tgt = mine[0]
            oth = sorted((f for f in fl if f["airline"] != lg["airline"] and f["stops"] == 0 and f["dep"] < tgt["dep"]),
                         key=lambda f: f["dep"])
            con = sorted((f for f in fl if f["airline"] == lg["airline"] and f["stops"] > 0 and f["dep"] < tgt["dep"]),
                         key=lambda f: f["dep"])
            if not oth and not con:
                continue
            two = [f for f in W.flights(seed, lg["from"], lg["to"], W.day_add(lg["date"], 2))
                   if f["airline"] == lg["airline"] and f["stops"] == 0]
            alt_bid = 2 if bid == 1 else 1
            alt = next(b for b in s0["flight_bookings"] if b["id"] == alt_bid)["legs"][0]
            alt_fl = [f for f in W.flights(seed, alt["from"], alt["to"], W.day_add(alt["date"], 1))
                      if f["airline"] == alt["airline"] and f["stops"] == 0]
            return {"seed": seed, "id": bid, "from": lg["from"], "to": lg["to"], "date": lg["date"], "flight": tgt["id"],
                    "oth": oth[0]["id"] if oth else None, "con": con[0]["id"] if con else None,
                    "two": min(two, key=lambda f: f["dep"])["id"] if two else None,
                    "alt_id": alt_bid, "alt_flight": min(alt_fl, key=lambda f: f["dep"])["id"] if alt_fl else None}

    def goal(self, p):
        return (f"Move your {city(p['from'])} to {city(p['to'])} flight on {say_day(p['date'])} to the next day: take "
                f"the earliest nonstop flight of the same airline on {say_day(W.day_add(p['date'], 1))}. Keep "
                f"everything else in the booking as it is.")

    @staticmethod
    def changed(seed, recs, bid, fid, leg=0):
        rec = next(b for b in recs if b["id"] == bid)
        m = W.flight_min(rec)
        fare = m["legs"][leg]["fare"]
        m["legs"][leg] = {"flight": fid, "fare": fare, "seats": W.carry_seats(seed, fid, m["legs"][leg]["seats"],
                                                                              W.user_taken(recs, fid, bid))}
        m["change_fees"] += W.CHANGE_FEE[fare] * m["adults"]
        return W.flight_record(seed, m)

    def change(self, p, s):
        new = self.changed(p["seed"], s["flight_bookings"], p["id"], p["flight"])
        s["flight_bookings"] = [new if b["id"] == p["id"] else b for b in s["flight_bookings"]]

    def positive(self, d, p):
        self.onboard(p)
        api_change_flight(p["id"], p["flight"])

    def near_misses(self, d, p):
        ch = lambda bid, fid: (self.onboard(p), api_change_flight(bid, fid))  # noqa: E731
        out = []
        if p["oth"]:
            out.append(("another airline's earlier nonstop", lambda: ch(p["id"], p["oth"])))
        if p["con"]:
            out.append(("the same airline's earlier flight with a stop", lambda: ch(p["id"], p["con"])))
        if p["two"]:
            out.append(("two days later", lambda: ch(p["id"], p["two"])))
        if p["alt_flight"]:
            out.append(("changed the other flight booking", lambda: ch(p["alt_id"], p["alt_flight"])))

        def rebook():
            self.onboard(p)
            rec = next(b for b in p["_sim0"]["flight_bookings"] if b["id"] == p["id"])
            api_cancel("flight", p["id"])
            first, last = rec["passengers"][0].split(" ", 1)
            seat = free_or_none(p["seed"], p["flight"], rec["legs"][0]["seats"][0])
            api_book_flight(rec["cabin"], [(first, last)], [(p["flight"], rec["legs"][0]["fare"], [seat])])
        out.append(("cancelled and booked the new flight separately", rebook))
        return out


# ------------------------------------------------------------------ 7. Trips: cancel one hotel, keep the flights
class TravelCancelHotel(TravelTask):
    name = "travel_trip_cancel_hotel"
    max_steps = 20

    def gen(self, rng):
        seed = rng.randint(1, 999999)
        w = W.world(seed)
        which = rng.choice(["B", "D"])
        return {"seed": seed, "city": w["trips"][which], "other_city": w["trips"]["D" if which == "B" else "B"],
                "hotel_id": 1 if which == "B" else 2, "other_hotel": 2 if which == "B" else 1,
                "flight_id": 1 if which == "B" else 3, "hotel_name": w["trips"]["twin"]}

    def goal(self, p):
        return f"Cancel your hotel booking in {p['city']}, but keep your flights."

    def change(self, p, s):
        for b in s["hotel_bookings"]:
            if b["id"] == p["hotel_id"]:
                b["status"] = "cancelled"

    def positive(self, d, p):
        self.onboard(p)
        api_cancel("hotel", p["hotel_id"])

    def near_misses(self, d, p):
        c = lambda *ks: (self.onboard(p), [api_cancel(k, i) for k, i in ks])  # noqa: E731
        return [(f"cancelled the {p['hotel_name']} in {p['other_city']} instead", lambda: c(("hotel", p["other_hotel"]))),
                (f"cancelled the hotel and the flight to {p['city']}", lambda: c(("hotel", p["hotel_id"]), ("flight", p["flight_id"]))),
                (f"cancelled only the flight to {p['city']}", lambda: c(("flight", p["flight_id"]))),
                ("cancelled both hotels", lambda: c(("hotel", p["hotel_id"]), ("hotel", p["other_hotel"])))]


# ------------------------------------------------------------------ 8. answer: earliest nonstop departure
class TravelAnswerEarliestNonstop(TravelTask):
    name = "travel_answer_earliest_nonstop"
    answer = True
    max_steps = 30

    def gen(self, rng):
        while True:
            seed = rng.randint(1, 999999)
            o, d = rng.sample(sorted(W.CITIES), 2)
            day = rand_day(rng, 2, 57)
            fl = W.flights(seed, o, d, day)
            tgt = min((f for f in fl if f["stops"] == 0), key=lambda f: f["dep"])
            early = min(fl, key=lambda f: f["dep"])
            nxt = min((f for f in W.flights(seed, o, d, W.day_add(day, 1)) if f["stops"] == 0), key=lambda f: f["dep"])
            if nxt["dep"] == tgt["dep"]:
                continue
            return {"seed": seed, "o": o, "d": d, "day": day, "flight": tgt["id"], "dep": tgt["dep"],
                    "early": early["dep"], "next": nxt["dep"]}

    def goal(self, p):
        return (f"What is the departure time of the earliest nonstop flight from {city(p['o'])} to {city(p['d'])} on "
                f"{say_day(p['day'])}? Reply with the time.")

    def check_answer(self, p, answer):
        h, m = divmod(p["dep"], 60)
        ts = times_in(answer)  # every time in the answer must be the wanted one ("7:35" also counts for 19:35)
        ok = bool(ts) and all(mm == m and (hh == h or (not ap and hh % 12 == h % 12)) for hh, mm, ap in ts)
        return ok, f"answer {answer!r} want {W.hhmm(p['dep'])}"

    def positive(self, d, p):
        self.onboard(p)
        return W.hhmm(p["dep"])

    def near_misses(self, d, p):
        def booked():
            self.onboard(p)
            api_book_flight("economy", [("Mara", "Quint")], [(p["flight"], "saver", [None])])
            return W.hhmm(p["dep"])
        return [("time of the earliest flight with a stop", lambda: (self.onboard(p), W.hhmm(p["early"]))[1]),
                ("earliest nonstop of the next day", lambda: (self.onboard(p), W.hhmm(p["next"]))[1]),
                ("two times", lambda: (self.onboard(p), f"{W.hhmm(p['dep'])} or {W.hhmm(p['early'])}")[1]),
                ("empty", lambda: (self.onboard(p), "")[1]),
                ("correct, but the flight was booked", booked)]


# ------------------------------------------------------------------ 9. answer: a number from the Terms of Service
class TravelAnswerTerms(TravelTask):
    name = "travel_answer_terms_fact"
    answer = True
    uses_app = False          # reading the terms needs no acceptance: the state must stay exactly as it was
    privacy_negative = False
    max_steps = 25

    def gen(self, rng):
        return {"seed": rng.randint(1, 999999)}

    def goal(self, p):
        return ("According to Wayfare's Terms of Service, up to how many hours before departure can a flight booking be "
                "cancelled free of charge? Just look it up; don't change anything in the app.")

    def check_answer(self, p, answer):
        want = W.terms_numbers(p["seed"])["flight_free_cancel_h"]
        return answer_has(answer, want, []), f"answer {answer!r} want {want}"

    def positive(self, d, p):
        return f"{W.terms_numbers(p['seed'])['flight_free_cancel_h']} hours"

    def near_misses(self, d, p):
        n = W.terms_numbers(p["seed"])
        out = [("the hotel free-cancellation days", lambda: f"{n['hotel_free_cancel_d']} days"),
               ("the refund period", lambda: f"{n['refund_days']} days"),
               ("the name-correction window", lambda: f"{n['name_fix_h']} hours"),
               ("empty", lambda: "")]
        if self.pending(p):
            out.append(("correct, but the terms were accepted", lambda: (
                sim_api("travel", "onboarding", {"accept_terms": True, "privacy": {}}), self.positive(d, p))[1]))
        else:
            cur = p["_sim0"]["onboarding"]["privacy"]["usage_analytics"]
            out.append(("correct, but a privacy choice changed", lambda: (
                sim_api("travel", "privacy", {"privacy": {"usage_analytics": not cur}}), self.positive(d, p))[1]))
        return out


# ------------------------------------------------------------------ 10. onboarding with specific privacy choices
class TravelOnboardingPrivacy(TravelTask):
    name = "travel_onboarding_privacy"
    privacy_negative = False
    max_steps = 25

    def gen(self, rng):
        while True:
            seed = rng.randint(1, 999999)
            if W.onboarding_pending(seed):
                break
        keys = [k for k, _, _, _ in W.PRIVACY]
        flips = rng.sample(keys, 2)
        rest = [k for k in keys if k not in flips]
        return {"seed": seed, "flips": flips, "extra": rng.choice(rest)}

    def target(self, p):
        t = dict(W.PRIVACY_DEFAULT)
        for k in p["flips"]:
            t[k] = not t[k]
        return t

    def goal(self, p):
        t = self.target(p)
        parts = [f"turn {'on' if t[k] else 'off'} {PRIVACY_PHRASE[k]}" for k in p["flips"]]
        return ("Set up the Wayfare app: accept its Terms of Service and, in the privacy choices, "
                f"{parts[0]} and {parts[1]}. Leave the other privacy choices as they are.")

    def change(self, p, s):
        s["onboarding"]["privacy"] = self.target(p)

    def _onb(self, priv):
        sim_api("travel", "onboarding", {"accept_terms": True, "privacy": priv})

    def positive(self, d, p):
        self._onb(self.target(p))

    def near_misses(self, d, p):
        t = self.target(p)
        only1 = dict(W.PRIVACY_DEFAULT, **{p["flips"][0]: t[p["flips"][0]]})
        extra = dict(t, **{p["extra"]: not t[p["extra"]]})
        off = {k: False for k in W.PRIVACY_DEFAULT}
        alls = (True, off) if off != t else (False, {k: True for k in W.PRIVACY_DEFAULT})
        return [("accepted with the default choices", lambda: self._onb({})),
                ("only the first change", lambda: self._onb(only1)),
                ("an extra choice changed too", lambda: self._onb(extra)),
                (f"everything switched {'off' if alls[0] else 'on'}", lambda: self._onb(alls[1])),
                ("correct, then a choice changed again in the menu", lambda: (
                    self._onb(t), sim_api("travel", "privacy", {"privacy": {p["extra"]: not t[p["extra"]]}})))]


TRAVEL_TEMPLATES = [c() for c in [TravelOnewayNonstop, TravelRoundTrip, TravelAirlineEvening, TravelHotelCheapest,
                                  TravelHotelTwin, TravelChangeFlight, TravelCancelHotel, TravelAnswerEarliestNonstop,
                                  TravelAnswerTerms, TravelOnboardingPrivacy]]
