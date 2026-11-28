"""Wayfare: simulated flights + hotels booking app (round 15 sim app "travel", eval/pool/simapps_base.py contract).

  python simapps/travel/server.py --port 18502 --db /tmp/travel.db

Contract: POST /reset {"seed"} rebuilds the database from the seed; GET /state returns all mutable user-visible data
(onboarding choices, flight bookings, hotel bookings) as canonical JSON; GET / is the mobile UI; POST /api/<action>
makes the same changes the UI makes. Read-only data for the UI is under GET /data/... . Inventory (flights, seats,
hotels, terms) is generated from the seed by wayfare.py; the database holds only what the user can change.
"""
import argparse
import json
import os
import re
import sqlite3
import sys
import threading
from datetime import date

from flask import Flask, jsonify, render_template, request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wayfare as W  # noqa: E402

app = Flask(__name__, template_folder=os.path.join(HERE, "templates"), static_folder=os.path.join(HERE, "static"))
app.json.sort_keys = True
DB_PATH = None
LOCK = threading.Lock()
NAME_RE = re.compile(r"^[A-Za-zÀ-ɏ][A-Za-zÀ-ɏ' -]*$")
PRIV_KEYS = [k for k, _, _, _ in W.PRIVACY]

SCHEMA = """
drop table if exists meta; drop table if exists onboarding; drop table if exists fbook; drop table if exists fleg;
drop table if exists hbook;
create table meta(k text primary key, v text);
create table onboarding(id integer primary key check (id = 1), accepted integer not null, privacy text not null);
create table fbook(id integer primary key autoincrement, status text not null, cabin text not null,
                   adults integer not null, passengers text not null, change_fees integer not null);
create table fleg(booking integer not null, leg integer not null, flight text not null, fare text not null,
                  seats text not null, primary key (booking, leg));
create table hbook(id integer primary key autoincrement, status text not null, hotel text not null, room text not null,
                   checkin text not null, nights integer not null, rooms integer not null, adults integer not null,
                   guest text not null);
"""


class ApiError(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.msg, self.code = msg, code


@app.errorhandler(ApiError)
def _api_error(e):
    return jsonify({"ok": False, "error": e.msg}), e.code


def con():
    c = sqlite3.connect(DB_PATH, timeout=15)
    c.row_factory = sqlite3.Row
    return c


def seed_of(c):
    r = c.execute("select v from meta where k='seed'").fetchone()
    return int(r["v"]) if r else 0


def epoch_of(c):
    r = c.execute("select v from meta where k='epoch'").fetchone()
    return r["v"] if r else "0"


def reset_db(seed):
    w = W.world(seed)
    with LOCK:
        c = con()
        try:
            try:
                old = int(epoch_of(c).split(":")[-1])
            except Exception:
                old = 0
            c.executescript(SCHEMA)
            c.execute("insert into meta values('seed', ?)", (str(seed),))
            c.execute("insert into meta values('epoch', ?)", (f"{seed}:{old + 1}",))
            c.execute("insert into onboarding values(1, ?, ?)", (int(w["onboarding"]["terms_accepted"]),
                                                                 json.dumps(w["onboarding"]["privacy"], sort_keys=True)))
            for b in w["flight_bookings"]:
                _insert_flight(c, b, bid=b["id"])
            for b in w["hotel_bookings"]:
                _insert_hotel(c, b, bid=b["id"])
            c.commit()
        finally:
            c.close()


def _insert_flight(c, b, bid=None):
    cur = c.execute("insert into fbook(id, status, cabin, adults, passengers, change_fees) values(?,?,?,?,?,?)",
                    (bid, b["status"], b["cabin"], b["adults"], json.dumps(b["passengers"]), b["change_fees"]))
    nid = cur.lastrowid
    for i, lg in enumerate(b["legs"]):
        c.execute("insert into fleg values(?,?,?,?,?)", (nid, i, lg["flight"], lg["fare"], json.dumps(lg["seats"])))
    return nid


def _insert_hotel(c, b, bid=None):
    cur = c.execute("insert into hbook(id, status, hotel, room, checkin, nights, rooms, adults, guest) "
                    "values(?,?,?,?,?,?,?,?,?)", (bid, b["status"], b["hotel"], b["room"], b["checkin"], b["nights"],
                                                  b["rooms"], b["adults"], b["guest"]))
    return cur.lastrowid


def load(c):
    seed = seed_of(c)
    o = c.execute("select accepted, privacy from onboarding where id=1").fetchone()
    onb = {"terms_accepted": bool(o["accepted"]), "privacy": json.loads(o["privacy"])} if o else \
        {"terms_accepted": True, "privacy": dict(W.PRIVACY_DEFAULT)}
    fbs = []
    for r in c.execute("select * from fbook order by id"):
        legs = [{"flight": x["flight"], "fare": x["fare"], "seats": json.loads(x["seats"])}
                for x in c.execute("select * from fleg where booking=? order by leg", (r["id"],))]
        fbs.append({"id": r["id"], "status": r["status"], "cabin": r["cabin"], "adults": r["adults"],
                    "passengers": json.loads(r["passengers"]), "change_fees": r["change_fees"], "legs": legs})
    hbs = [dict(r) for r in c.execute("select * from hbook order by id")]
    return seed, onb, fbs, hbs


def build_state(c):
    seed, onb, fbs, hbs = load(c)
    return {"onboarding": onb, "flight_bookings": [W.flight_record(seed, b) for b in fbs],
            "hotel_bookings": [W.hotel_record(seed, b) for b in hbs]}


def ensure_db():
    c = con()
    try:
        ok = c.execute("select name from sqlite_master where type='table' and name='meta'").fetchone()
    finally:
        c.close()
    if not ok:
        reset_db(0)


# ------------------------------------------------------------------ contract endpoints
@app.get("/")
def index():
    return render_template("index.html")


@app.get("/state")
def state():
    c = con()
    try:
        return jsonify(build_state(c))
    finally:
        c.close()


@app.post("/reset")
def reset():
    body = request.get_json(force=True, silent=True) or {}
    seed = int(body.get("seed", 0))
    reset_db(seed)
    return jsonify({"ok": True, "seed": seed})


# ------------------------------------------------------------------ read-only data for the UI
def _day(s, field="date"):
    try:
        d = date.fromisoformat(str(s))
    except ValueError:
        raise ApiError(f"Invalid {field}")
    if d < W.TODAY or d > W.LAST_DAY:
        raise ApiError(f"{field} must be between {W.TODAY} and {W.LAST_DAY}")
    return d.isoformat()


def _flight_view(f, cabin):
    return {"id": f["id"], "o": f["o"], "d": f["d"], "date": f["date"], "airline": f["airline"],
            "airline_name": W.AIRLINES[f["airline"]], "no": f["no"], "dep": f["dep"], "arr": f["arr"], "dur": f["dur"],
            "stops": f["stops"], "via": f["via"], "score": round(f["score"], 2),
            "fares": {fa: W.fare_price(f, cabin, fa) for fa in W.FARES}}


@app.get("/data/boot")
def boot():
    c = con()
    try:
        seed, onb, _, _ = load(c)
        epoch = epoch_of(c)
    finally:
        c.close()
    w = W.world(seed)
    return jsonify({
        "epoch": epoch, "today": W.TODAY.isoformat(), "last_day": W.LAST_DAY.isoformat(),
        "cities": [{"code": k, "city": v[0], "country": v[1]} for k, v in W.CITIES.items()],
        "hubs": {"FRA": "Frankfurt", "AMS": "Amsterdam", "CPH": "Copenhagen", "ZRH": "Zurich", "MUC": "Munich",
                 "BRU": "Brussels", "MAD": "Madrid", "LIS": "Lisbon", "VIE": "Vienna"},
        "hotel_cities": list(W.HOTEL_CITIES.values()),
        "hotel_index": [{"id": h["id"], "name": h["name"], "city": h["city"], "district": h["district"]}
                        for h in w["hotels"]],
        "airlines": W.AIRLINES, "cabins": W.CABIN_LABEL, "fares": W.FARE_LABEL, "fare_add": W.FARE_ADD,
        "change_fee": W.CHANGE_FEE, "seat_fee": W.SEAT_FEE, "amenities": W.AMENITIES,
        "layout": {k: {"rows": v[0], "letters": v[1]} for k, v in W.LAYOUT.items()}, "exit_rows": W.EXIT_ROWS,
        "windows": W.WINDOWS, "onboarding": onb,
        "privacy_items": [{"key": k, "label": lab, "desc": desc, "default": dv} for k, lab, desc, dv in W.PRIVACY],
        "terms": [{"title": t, "paras": ps} for t, ps in W.terms_sections(seed)],
        "hotel_free_cancel_d": w["terms"]["hotel_free_cancel_d"], "flight_free_cancel_h": w["terms"]["flight_free_cancel_h"],
    })


@app.get("/data/flights")
def data_flights():
    a = request.args
    o, d, cabin = a.get("from", ""), a.get("to", ""), a.get("cabin", "economy")
    if cabin not in W.CABINS:
        raise ApiError("Unknown cabin")
    c = con()
    try:
        seed = seed_of(c)
    finally:
        c.close()
    day = _day(a.get("date"))
    return jsonify({"flights": [_flight_view(f, cabin) for f in W.flights(seed, o, d, day)]})


@app.get("/data/flight/<fid>")
def data_flight(fid):
    cabin = request.args.get("cabin", "economy")
    exclude = request.args.get("exclude", type=int)
    c = con()
    try:
        st = build_state(c)
        seed = seed_of(c)
    finally:
        c.close()
    f = W.get_flight(seed, fid)
    if f is None or cabin not in W.CABINS:
        raise ApiError("Unknown flight", 404)
    taken = sorted((W.base_taken(seed, fid) | W.user_taken(st["flight_bookings"], fid, exclude)) &
                   set(W.seat_codes(cabin)))
    return jsonify({"flight": _flight_view(f, cabin), "taken": taken})


def _hotel_view(h, nights, adults, rooms):
    rs = [dict(r, fits=W.room_fits(r, adults, rooms), total=r["price"] * nights * rooms) for r in h["rooms"]]
    fit = [r for r in rs if r["fits"]]
    score = h["rating"] * -9 + (min(r["price"] for r in h["rooms"]) / 12) - h["stars"] * 2 + (int(h["id"][-2:]) % 5)
    return dict({k: h[k] for k in ("id", "name", "city", "district", "stars", "rating", "reviews", "amenities")},
                rooms=rs, **({"from": min(r["price"] for r in fit), "from_total": min(r["total"] for r in fit)}
                             if fit else {"from": None, "from_total": None}), score=round(score, 2))


@app.get("/data/hotels")
def data_hotels():
    a = request.args
    city = a.get("city", "")
    nights, adults, rooms = a.get("nights", 1, type=int), a.get("adults", 2, type=int), a.get("rooms", 1, type=int)
    c = con()
    try:
        seed = seed_of(c)
    finally:
        c.close()
    hs = [h for h in W.hotels(seed) if h["city"] == city]
    return jsonify({"hotels": [_hotel_view(h, max(1, nights), max(1, adults), max(1, rooms)) for h in hs]})


@app.get("/data/hotel/<hid>")
def data_hotel(hid):
    a = request.args
    c = con()
    try:
        seed = seed_of(c)
    finally:
        c.close()
    h = W.get_hotel(seed, hid)
    if h is None:
        raise ApiError("Unknown hotel", 404)
    return jsonify({"hotel": _hotel_view(h, max(1, a.get("nights", 1, type=int)), max(1, a.get("adults", 2, type=int)),
                                         max(1, a.get("rooms", 1, type=int)))})


@app.get("/data/trips")
def data_trips():
    c = con()
    try:
        st = build_state(c)
        seed = seed_of(c)
    finally:
        c.close()
    for b in st["flight_bookings"]:
        for lg in b["legs"]:
            f = W.get_flight(seed, lg["flight"])
            lg.update(arr=f["arr"], dep_min=f["dep"], dur=f["dur"], via=f["via"], airline_name=W.AIRLINES[f["airline"]],
                      fare_price=W.fare_price(f, b["cabin"], lg["fare"]))
    for b in st["hotel_bookings"]:
        h = W.get_hotel(seed, b["hotel"])
        b.update(district=h["district"], stars=h["stars"], rating=h["rating"])
    return jsonify(st)


# ------------------------------------------------------------------ changes (the UI's forms call these)
def _body():
    return request.get_json(force=True, silent=True) or {}


def _need_onboarded(c):
    o = c.execute("select accepted from onboarding where id=1").fetchone()
    if o is not None and not o["accepted"]:
        raise ApiError("Please accept the Terms of Service first", 403)


def _name(first, last):
    first, last = " ".join(str(first or "").split()), " ".join(str(last or "").split())
    for v, lab in ((first, "First name"), (last, "Last name")):
        if len(v) < 2 or len(v) > 30 or not NAME_RE.match(v):
            raise ApiError(f"{lab} must be 2-30 letters")
    return W.norm_name(first, last)


def _int(v, lo, hi, lab):
    try:
        v = int(v)
    except (TypeError, ValueError):
        raise ApiError(f"Invalid {lab}")
    if not lo <= v <= hi:
        raise ApiError(f"{lab} must be {lo}-{hi}")
    return v


def _privacy(cur, given):
    out = dict(cur)
    for k, v in (given or {}).items():
        if k in PRIV_KEYS:
            out[k] = bool(v)
    return out


@app.post("/api/onboarding")
def api_onboarding():
    b = _body()
    with LOCK:
        c = con()
        try:
            o = c.execute("select accepted, privacy from onboarding where id=1").fetchone()
            if o["accepted"]:
                raise ApiError("Terms already accepted")
            if not b.get("accept_terms", True):
                raise ApiError("You must accept the Terms of Service")
            pv = _privacy(json.loads(o["privacy"]), b.get("privacy"))
            c.execute("update onboarding set accepted=1, privacy=? where id=1", (json.dumps(pv, sort_keys=True),))
            c.commit()
        finally:
            c.close()
    return jsonify({"ok": True, "privacy": pv})


@app.post("/api/privacy")
def api_privacy():
    b = _body()
    with LOCK:
        c = con()
        try:
            _need_onboarded(c)
            o = c.execute("select privacy from onboarding where id=1").fetchone()
            pv = _privacy(json.loads(o["privacy"]), b.get("privacy"))
            c.execute("update onboarding set privacy=? where id=1", (json.dumps(pv, sort_keys=True),))
            c.commit()
        finally:
            c.close()
    return jsonify({"ok": True, "privacy": pv})


@app.post("/api/book_flight")
def api_book_flight():
    b = _body()
    with LOCK:
        c = con()
        try:
            _need_onboarded(c)
            seed = seed_of(c)
            st = build_state(c)
            cabin = b.get("cabin")
            if cabin not in W.CABINS:
                raise ApiError("Choose a cabin")
            adults = _int(b.get("adults"), 1, 6, "Adults")
            pax = b.get("passengers") or []
            if len(pax) != adults:
                raise ApiError("Enter every traveller's name")
            names = [_name(p.get("first"), p.get("last")) for p in pax]
            legs_in = b.get("legs") or []
            if not 1 <= len(legs_in) <= 2:
                raise ApiError("Choose your flights")
            legs, fl = [], []
            for lg in legs_in:
                f = W.get_flight(seed, lg.get("flight"))
                if f is None:
                    raise ApiError("Unknown flight")
                _day(f["date"])
                if lg.get("fare") not in W.FARES:
                    raise ApiError("Choose a fare")
                seats = list(lg.get("seats") or [None] * adults)
                if len(seats) != adults:
                    raise ApiError("One seat entry per traveller")
                taken = W.base_taken(seed, f["id"]) | W.user_taken(st["flight_bookings"], f["id"])
                codes = set(W.seat_codes(cabin))
                chosen = [s for s in seats if s]
                if len(set(chosen)) != len(chosen):
                    raise ApiError("Two travellers cannot share a seat")
                for s in chosen:
                    if s not in codes:
                        raise ApiError(f"Seat {s} is not in {W.CABIN_LABEL[cabin]}")
                    if s in taken:
                        raise ApiError(f"Seat {s} is already taken")
                legs.append({"flight": f["id"], "fare": lg["fare"], "seats": seats})
                fl.append(f)
            if len(fl) == 2 and not (fl[1]["o"] == fl[0]["d"] and fl[1]["d"] == fl[0]["o"] and fl[1]["date"] >= fl[0]["date"]):
                raise ApiError("The return flight must go back on or after the outbound date")
            nid = _insert_flight(c, {"status": "confirmed", "cabin": cabin, "adults": adults, "passengers": names,
                                     "change_fees": 0, "legs": legs})
            c.commit()
        finally:
            c.close()
    return jsonify({"ok": True, "id": nid, "ref": W.ref_code(seed, "F", nid)})


@app.post("/api/book_hotel")
def api_book_hotel():
    b = _body()
    with LOCK:
        c = con()
        try:
            _need_onboarded(c)
            seed = seed_of(c)
            h = W.get_hotel(seed, b.get("hotel"))
            if h is None:
                raise ApiError("Unknown hotel")
            r = W.get_room(h, b.get("room"))
            if r is None:
                raise ApiError("Choose a room")
            checkin = _day(b.get("checkin"), "Check-in")
            nights = _int(b.get("nights"), 1, 14, "Nights")
            _day(W.day_add(checkin, nights), "Check-out")
            rooms = _int(b.get("rooms"), 1, 4, "Rooms")
            adults = _int(b.get("adults"), 1, 8, "Adults")
            if not W.room_fits(r, adults, rooms):
                raise ApiError(f"{rooms} x {r['name']} cannot sleep {adults} adults")
            g = b.get("guest") or {}
            guest = _name(g.get("first"), g.get("last"))
            nid = _insert_hotel(c, {"status": "confirmed", "hotel": h["id"], "room": r["code"], "checkin": checkin,
                                    "nights": nights, "rooms": rooms, "adults": adults, "guest": guest})
            c.commit()
        finally:
            c.close()
    return jsonify({"ok": True, "id": nid, "ref": W.ref_code(seed, "H", nid)})


@app.post("/api/cancel")
def api_cancel():
    b = _body()
    table = {"flight": "fbook", "hotel": "hbook"}.get(b.get("kind"))
    if table is None:
        raise ApiError("Unknown booking kind")
    with LOCK:
        c = con()
        try:
            _need_onboarded(c)
            r = c.execute(f"select status from {table} where id=?", (b.get("id"),)).fetchone()
            if r is None:
                raise ApiError("Unknown booking", 404)
            if r["status"] != "confirmed":
                raise ApiError("This booking is already cancelled")
            c.execute(f"update {table} set status='cancelled' where id=?", (b.get("id"),))
            c.commit()
        finally:
            c.close()
    return jsonify({"ok": True})


@app.post("/api/change_flight")
def api_change_flight():
    b = _body()
    with LOCK:
        c = con()
        try:
            _need_onboarded(c)
            seed = seed_of(c)
            st = build_state(c)
            rec = next((x for x in st["flight_bookings"] if x["id"] == b.get("id")), None)
            if rec is None or rec["status"] != "confirmed":
                raise ApiError("Unknown or cancelled booking")
            leg = _int(b.get("leg", 0), 0, len(rec["legs"]) - 1, "Leg")
            old = W.get_flight(seed, rec["legs"][leg]["flight"])
            new = W.get_flight(seed, b.get("flight"))
            if new is None or new["o"] != old["o"] or new["d"] != old["d"]:
                raise ApiError("The new flight must be on the same route")
            _day(new["date"])
            if new["id"] == old["id"]:
                raise ApiError("That is your current flight")
            if len(rec["legs"]) == 2:
                other = rec["legs"][1 - leg]["date"]
                if (leg == 0 and new["date"] > other) or (leg == 1 and new["date"] < other):
                    raise ApiError("The outbound flight must leave before the return flight")
            m = W.flight_min(rec)
            fare = m["legs"][leg]["fare"]
            m["legs"][leg] = {"flight": new["id"], "fare": fare, "seats": W.carry_seats(
                seed, new["id"], m["legs"][leg]["seats"], W.user_taken(st["flight_bookings"], new["id"], rec["id"]))}
            m["change_fees"] += W.CHANGE_FEE[fare] * m["adults"]
            c.execute("update fleg set flight=?, seats=? where booking=? and leg=?",
                      (new["id"], json.dumps(m["legs"][leg]["seats"]), rec["id"], leg))
            c.execute("update fbook set change_fees=? where id=?", (m["change_fees"], rec["id"]))
            c.commit()
        finally:
            c.close()
    return jsonify({"ok": True, "seats": m["legs"][leg]["seats"]})


@app.post("/api/change_hotel")
def api_change_hotel():
    b = _body()
    with LOCK:
        c = con()
        try:
            _need_onboarded(c)
            r = c.execute("select * from hbook where id=?", (b.get("id"),)).fetchone()
            if r is None or r["status"] != "confirmed":
                raise ApiError("Unknown or cancelled booking")
            checkin = _day(b.get("checkin"), "Check-in")
            nights = _int(b.get("nights"), 1, 14, "Nights")
            _day(W.day_add(checkin, nights), "Check-out")
            if checkin == r["checkin"] and nights == r["nights"]:
                raise ApiError("Those are your current dates")
            c.execute("update hbook set checkin=?, nights=? where id=?", (checkin, nights, r["id"]))
            c.commit()
        finally:
            c.close()
    return jsonify({"ok": True})


def main():
    global DB_PATH
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18502)
    ap.add_argument("--host", default="127.0.0.1")  # the emulator's 10.0.2.2 is the host's loopback
    ap.add_argument("--db", default="/tmp/travel.db")
    a = ap.parse_args()
    DB_PATH = a.db
    ensure_db()
    app.run(host=a.host, port=a.port, threaded=True, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
