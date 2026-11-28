"""Forkful: a simulated food-delivery web app for EVALUATING the agent on an unseen app category (round 15,
split "heldout_app"; never trained on). Flask + sqlite3 only, no external network, fonts or images.

  python simapps/food/server.py --port 18503 --db /tmp/food.db [--host 127.0.0.1]

Contract (eval/pool/simapps_base.py):
  POST /reset {"seed": int}   rebuild the database from the seed (simapps/food/catalog.py; same seed = same data)
  GET  /state                 canonical JSON of all mutable user-visible data (no wall-clock anywhere)
  GET  /                      the mobile UI (templates/index.html + static/app.js, static/app.css)
  POST /api/<action>          every change the UI makes (the UI calls these same endpoints)
UI-only reads: GET /data/catalog (menus, terms), GET /data/user (state + ids + computed totals).
"""
import argparse
import json
import os
import sqlite3
import sys
import threading

from flask import Flask, jsonify, render_template, request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import catalog as C  # noqa: E402

app = Flask(__name__, template_folder=os.path.join(HERE, "templates"), static_folder=os.path.join(HERE, "static"))
LOCK = threading.RLock()
DB = {"path": None, "con": None}
ASSET_VERSION = "2"

SCHEMA = """
CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE addresses(id INTEGER PRIMARY KEY, label TEXT, street TEXT, details TEXT, is_default INTEGER);
CREATE TABLE cart_lines(id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER, qty INTEGER, options TEXT, note TEXT);
CREATE TABLE orders(id INTEGER PRIMARY KEY, rid INTEGER, status TEXT, placed TEXT, when_label TEXT,
  address_id INTEGER, address_label TEXT, address_street TEXT, subtotal INTEGER, fee INTEGER, promo TEXT,
  discount INTEGER, tip INTEGER, total INTEGER, rating INTEGER, comment TEXT);
CREATE TABLE order_lines(id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER, item_id INTEGER, qty INTEGER,
  options TEXT, note TEXT, unit INTEGER);
CREATE TABLE offers(id INTEGER PRIMARY KEY, code TEXT, status TEXT);
"""
TABLES = ["meta", "addresses", "cart_lines", "orders", "order_lines", "offers"]
HOURS = list(range(11, 23))
MINUTES = [0, 15, 30, 45]
TIP_PCTS = [0, 10, 15, 20]


class ApiError(Exception):
    def __init__(self, msg, status=400, code="invalid"):
        super().__init__(msg)
        self.msg, self.status, self.code = msg, status, code


# ------------------------------------------------------------------ db helpers
def con():
    if DB["con"] is None:
        DB["con"] = sqlite3.connect(DB["path"], check_same_thread=False, isolation_level=None)
        DB["con"].row_factory = sqlite3.Row
    return DB["con"]


def q(sql, args=()):
    return con().execute(sql, args).fetchall()


def meta(k, default=None):
    r = q("SELECT v FROM meta WHERE k=?", (k,))
    return json.loads(r[0]["v"]) if r else default


def set_meta(k, v):
    q("INSERT OR REPLACE INTO meta(k, v) VALUES(?, ?)", (k, json.dumps(v)))


def cat():
    return C.build(meta("seed", 0))


def clean(s, n):
    return " ".join(str(s or "").split())[:n]


def default_address_id():
    r = q("SELECT id FROM addresses WHERE is_default=1 ORDER BY id LIMIT 1")
    return r[0]["id"] if r else None


def fresh_cart():
    return {"restaurant_id": None, "address_id": default_address_id(), "when": {"mode": "now"},
            "tip": dict(C.DEFAULT_TIP), "promo": None}


# ------------------------------------------------------------------ pricing
def unit(c, item_id, opts):
    it = c["items"][item_id]
    return it["price"] + sum(c["options"][o]["delta"] for o in opts)


def offer_by_code(code):
    code = clean(code, 40).upper().replace(" ", "")
    c = cat()
    o = next((x for x in c["offers"] if x["code"] == code), None)
    if not o:
        return None
    st = q("SELECT status FROM offers WHERE id=?", (o["id"],))
    return dict(o, status=st[0]["status"] if st else o["status"])


def promo_problem(o, rid, subtotal):
    """Why the offer cannot be used on this basket (None = it can)."""
    if o is None:
        return "That code doesn't exist. Check the spelling."
    if o["status"] == "expired":
        return f"{o['code']} has expired."
    if o["status"] == "used":
        return f"You've already used {o['code']}."
    if rid is None:
        return "Add something to your basket first."
    r = cat()["restaurants"][rid]
    if o["cuisine"] and r["cuisine"] != o["cuisine"]:
        return f"{o['code']} only works at {o['cuisine']} restaurants."
    if subtotal < o["min"]:
        return f"{o['code']} needs a subtotal of at least ${o['min'] / 100:.2f}."
    return None


def discount_for(o, subtotal, fee):
    if o is None:
        return 0
    if o["kind"] == "flat":
        return min(o["value"], subtotal)
    if o["kind"] == "pct":
        d = (subtotal * o["value"] + 50) // 100
        return min(d, o["cap"]) if o["cap"] else d
    if o["kind"] == "freedel":
        return fee
    return 0


def tip_for(tip, subtotal):
    if tip["kind"] == "pct":
        return (subtotal * tip["value"] + 50) // 100
    return int(tip["cents"])


def totals(rid, lines, tip, promo, check_promo=True):
    """Amounts for a basket or order. check_promo=False prices a past (seeded) order whose code is now used up."""
    c = cat()
    subtotal = sum(unit(c, ln["item_id"], ln["options"]) * ln["qty"] for ln in lines)
    fee = c["restaurants"][rid]["fee"] if rid else 0
    o = offer_by_code(promo) if promo else None
    problem = promo_problem(o, rid, subtotal) if (promo and check_promo) else None
    disc = 0 if (problem or not promo) else discount_for(o, subtotal, fee)
    t = tip_for(tip, subtotal) if lines else 0
    return {"subtotal": subtotal, "fee": fee, "discount": disc, "tip": t, "total": subtotal + fee - disc + t,
            "promo_problem": problem}


def when_label(w):
    if w["mode"] == "now":
        return "now"
    return f"{'Today' if w['day'] == 'today' else 'Tomorrow'} {w['time']}"


# ------------------------------------------------------------------ reset
def do_reset(seed):
    c = C.build(seed)
    cx = con()
    for t in TABLES:
        cx.execute(f"DROP TABLE IF EXISTS {t}")
    cx.executescript(SCHEMA)
    set_meta("seed", int(seed))
    set_meta("settings", c["settings"])
    for a in c["addresses"]:
        q("INSERT INTO addresses VALUES(?,?,?,?,?)", (a["id"], a["label"], a["street"], a["details"], int(a["default"])))
    for o in c["offers"]:
        q("INSERT INTO offers VALUES(?,?,?)", (o["id"], o["code"], o["status"]))
    addr = {a["id"]: a for a in c["addresses"]}
    for h in c["history"]:
        tt = totals(h["rid"], h["lines"], h["tip"], h["promo"], check_promo=False)
        a = addr[h["address_id"]]
        q("INSERT INTO orders VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
          (h["id"], h["rid"], h["status"], h["placed"], h["when"], a["id"], a["label"], a["street"], tt["subtotal"],
           tt["fee"], h["promo"], tt["discount"], tt["tip"], tt["total"], h["rating"], h["comment"]))
        for ln in h["lines"]:
            q("INSERT INTO order_lines(order_id,item_id,qty,options,note,unit) VALUES(?,?,?,?,?,?)",
              (h["id"], ln["item_id"], ln["qty"], json.dumps(sorted(ln["options"])), ln["note"],
               unit(c, ln["item_id"], ln["options"])))
    set_meta("cart", fresh_cart())


def ensure_db():
    with LOCK:
        if not q("SELECT name FROM sqlite_master WHERE type='table' AND name='meta'") or meta("seed") is None:
            do_reset(0)


# ------------------------------------------------------------------ views of the data
def line_view(c, item_id, qty, opts, note, unit_cents=None, line_id=None):
    opts = sorted(opts)
    v = {"item_id": item_id, "item": c["items"][item_id]["name"], "qty": qty, "options": opts,
         "choices": [c["options"][o]["name"] for o in opts], "note": note,
         "unit": unit(c, item_id, opts) if unit_cents is None else unit_cents}
    if line_id is not None:
        v["id"] = line_id
    return v


def line_key(v):
    return (v["item_id"], v["options"], v["note"], v["qty"])


def cart_lines(c, with_ids=False):
    out = [line_view(c, r["item_id"], r["qty"], json.loads(r["options"]), r["note"],
                     line_id=r["id"] if with_ids else None)
           for r in q("SELECT * FROM cart_lines ORDER BY id")]
    return out if with_ids else sorted(out, key=line_key)


def orders_view(c):
    out = []
    for r in q("SELECT * FROM orders ORDER BY id"):
        lines = sorted((line_view(c, x["item_id"], x["qty"], json.loads(x["options"]), x["note"], x["unit"])
                        for x in q("SELECT * FROM order_lines WHERE order_id=? ORDER BY id", (r["id"],))), key=line_key)
        out.append({"id": r["id"], "restaurant_id": r["rid"], "restaurant": c["restaurants"][r["rid"]]["name"],
                    "status": r["status"], "placed": r["placed"], "when": r["when_label"],
                    "address": {"id": r["address_id"], "label": r["address_label"], "street": r["address_street"]},
                    "lines": lines, "subtotal": r["subtotal"], "delivery_fee": r["fee"], "promo": r["promo"],
                    "discount": r["discount"], "tip": r["tip"], "total": r["total"], "rating": r["rating"],
                    "comment": r["comment"] or ""})
    return out


def addresses_view():
    return [{"id": r["id"], "label": r["label"], "street": r["street"], "details": r["details"],
             "default": bool(r["is_default"])} for r in q("SELECT * FROM addresses ORDER BY id")]


def canonical_state():
    c = cat()
    k = meta("cart")
    return {
        "seed": meta("seed"),
        "settings": meta("settings"),
        "addresses": addresses_view(),
        "cart": {"restaurant_id": k["restaurant_id"], "lines": cart_lines(c), "address_id": k["address_id"],
                 "when": k["when"], "tip": k["tip"], "promo": k["promo"]},
        "orders": orders_view(c),
        "offers": [{"id": r["id"], "code": r["code"], "status": r["status"]} for r in q("SELECT * FROM offers ORDER BY id")],
    }


def user_view():
    c = cat()
    st = canonical_state()
    k = meta("cart")
    lines = cart_lines(c, with_ids=True)
    st["cart"]["lines"] = lines
    st["cart"]["totals"] = totals(k["restaurant_id"], lines, k["tip"], k["promo"])
    st["cart"]["tip_options"] = {str(p): (st["cart"]["totals"]["subtotal"] * p + 50) // 100 for p in TIP_PCTS}
    offers = {o["id"]: o for o in c["offers"]}
    st["offers"] = [dict(offers[o["id"]], status=o["status"]) for o in st["offers"]]
    st["orders"] = list(reversed(st["orders"]))
    return st


def catalog_view():
    c = cat()
    rests = []
    for r in sorted(c["restaurants"].values(), key=lambda x: x["id"]):
        rr = {k: r[k] for k in ("id", "name", "cuisine", "tagline", "rating", "reviews", "eta", "fee", "hue", "rank",
                                "categories")}
        rr["items"] = [c["items"][i] for i in r["items"]]
        rests.append(rr)
    groups = []
    for g in c["groups"].values():
        groups.append(dict(g, options=[c["options"][o] for o in g["options"]]))
    return {"seed": c["seed"], "cuisines": C.CUISINES, "restaurants": rests, "groups": groups,
            "terms": c["terms_text"], "terms_version": c["terms"]["version"], "hours": HOURS, "minutes": MINUTES}


# ------------------------------------------------------------------ actions
def onboarded():
    s = meta("settings")
    return bool(s["terms_accepted"] and s["location"] and s["notifications"])


def check_options(c, item_id, opts):
    it = c["items"].get(int(item_id))
    if it is None:
        raise ApiError("Unknown item.")
    try:
        opts = sorted({int(o) for o in (opts or [])})
    except (TypeError, ValueError):
        raise ApiError("Bad options.")
    allowed = {o for g in it["groups"] for o in c["groups"][g]["options"]}
    if any(o not in allowed for o in opts):
        raise ApiError("That option isn't available for this dish.")
    for gid in it["groups"]:
        g = c["groups"][gid]
        n = sum(o in g["options"] for o in opts)
        if g["kind"] == "one" and n != 1:
            raise ApiError(f"Choose a {g['name'].lower()}.", code="required")
        if g["kind"] == "many" and n > g["max"]:
            raise ApiError(f"Pick at most {g['max']} {g['name'].lower()}.")
    return it, opts


def check_qty(v):
    try:
        v = int(v)
    except (TypeError, ValueError):
        raise ApiError("Bad quantity.")
    if not 1 <= v <= 20:
        raise ApiError("Quantity must be between 1 and 20.")
    return v


def merge_line(item_id, opts, note, qty, skip_id=None):
    """Add qty to an identical line (same dish, options and note) if there is one; return its id or None."""
    for r in q("SELECT * FROM cart_lines ORDER BY id"):
        if r["id"] != skip_id and r["item_id"] == item_id and json.loads(r["options"]) == opts and r["note"] == note:
            q("UPDATE cart_lines SET qty=? WHERE id=?", (min(20, r["qty"] + qty), r["id"]))
            return r["id"]
    return None


def cart_emptied_check(k):
    if not q("SELECT id FROM cart_lines"):
        k["restaurant_id"], k["promo"] = None, None
    set_meta("cart", k)


def a_cart_add(b):
    c = cat()
    it, opts = check_options(c, b.get("item_id"), b.get("options"))
    qty, note = check_qty(b.get("qty", 1)), clean(b.get("note"), 140)
    k = meta("cart")
    if k["restaurant_id"] not in (None, it["rid"]) and q("SELECT id FROM cart_lines"):
        if not b.get("replace"):
            raise ApiError(f"Your basket has items from {c['restaurants'][k['restaurant_id']]['name']}.", 409,
                           "other_restaurant")
        q("DELETE FROM cart_lines")
        k["promo"] = None
    k["restaurant_id"] = it["rid"]
    if merge_line(it["id"], opts, note, qty) is None:
        q("INSERT INTO cart_lines(item_id,qty,options,note) VALUES(?,?,?,?)", (it["id"], qty, json.dumps(opts), note))
    set_meta("cart", k)


def a_cart_update(b):
    c = cat()
    r = q("SELECT * FROM cart_lines WHERE id=?", (int(b.get("line_id", 0)),))
    if not r:
        raise ApiError("That item is no longer in your basket.")
    _, opts = check_options(c, r[0]["item_id"], b.get("options"))
    qty, note = check_qty(b.get("qty", r[0]["qty"])), clean(b.get("note"), 140)
    if merge_line(r[0]["item_id"], opts, note, qty, skip_id=r[0]["id"]) is not None:
        q("DELETE FROM cart_lines WHERE id=?", (r[0]["id"],))
    else:
        q("UPDATE cart_lines SET qty=?, options=?, note=? WHERE id=?", (qty, json.dumps(opts), note, r[0]["id"]))


def a_cart_qty(b):
    lid, qty = int(b.get("line_id", 0)), int(b.get("qty", 0))
    if not q("SELECT id FROM cart_lines WHERE id=?", (lid,)):
        raise ApiError("That item is no longer in your basket.")
    if qty <= 0:
        q("DELETE FROM cart_lines WHERE id=?", (lid,))
    else:
        q("UPDATE cart_lines SET qty=? WHERE id=?", (check_qty(qty), lid))
    cart_emptied_check(meta("cart"))


def a_cart_remove(b):
    q("DELETE FROM cart_lines WHERE id=?", (int(b.get("line_id", 0)),))
    cart_emptied_check(meta("cart"))


def a_cart_clear(b):
    q("DELETE FROM cart_lines")
    cart_emptied_check(meta("cart"))


def a_set_address(b):
    aid = int(b.get("address_id", 0))
    if not q("SELECT id FROM addresses WHERE id=?", (aid,)):
        raise ApiError("Unknown address.")
    k = meta("cart")
    k["address_id"] = aid
    set_meta("cart", k)


def a_add_address(b):
    label, street, details = clean(b.get("label"), 30), clean(b.get("street"), 80), clean(b.get("details"), 80)
    if not label or not street:
        raise ApiError("Give the address a label and a street address.")
    aid = (q("SELECT MAX(id) m FROM addresses")[0]["m"] or 0) + 1
    if b.get("make_default"):
        q("UPDATE addresses SET is_default=0")
    q("INSERT INTO addresses VALUES(?,?,?,?,?)", (aid, label, street, details, int(bool(b.get("make_default")))))
    if b.get("select"):
        k = meta("cart")
        k["address_id"] = aid
        set_meta("cart", k)
    return {"address_id": aid}


def a_set_default_address(b):
    aid = int(b.get("address_id", 0))
    if not q("SELECT id FROM addresses WHERE id=?", (aid,)):
        raise ApiError("Unknown address.")
    q("UPDATE addresses SET is_default=(id=?)", (aid,))


def a_set_when(b):
    k = meta("cart")
    if b.get("mode") == "now":
        k["when"] = {"mode": "now"}
    elif b.get("mode") == "scheduled":
        day, t = b.get("day", "today"), b.get("time")
        if day not in ("today", "tomorrow"):
            raise ApiError("Pick today or tomorrow.")
        if t is not None:
            try:
                hh, mm = (int(x) for x in str(t).split(":"))
            except ValueError:
                raise ApiError("Bad time.")
            if hh not in HOURS or mm not in MINUTES:
                raise ApiError("Pick a time between 11:00 and 22:45.")
            t = f"{hh:02d}:{mm:02d}"
        k["when"] = {"mode": "scheduled", "day": day, "time": t}
    else:
        raise ApiError("Bad delivery time.")
    set_meta("cart", k)


def a_set_tip(b):
    k = meta("cart")
    if b.get("kind") == "pct" and int(b.get("value", -1)) in TIP_PCTS:
        k["tip"] = {"kind": "pct", "value": int(b["value"])}
    elif b.get("kind") == "custom":
        cents = int(b.get("cents", -1))
        if not 0 <= cents <= 10000:
            raise ApiError("A custom tip must be between $0 and $100.")
        k["tip"] = {"kind": "custom", "cents": cents}
    else:
        raise ApiError("Bad tip.")
    set_meta("cart", k)


def a_apply_promo(b):
    k = meta("cart")
    lines = cart_lines(cat())
    o = offer_by_code(b.get("code"))
    sub = totals(k["restaurant_id"], lines, k["tip"], None)["subtotal"]
    problem = promo_problem(o, k["restaurant_id"] if lines else None, sub)
    if problem:
        raise ApiError(problem, code="promo")
    k["promo"] = o["code"]
    set_meta("cart", k)


def a_remove_promo(b):
    k = meta("cart")
    k["promo"] = None
    set_meta("cart", k)


def a_place_order(b):
    c = cat()
    k = meta("cart")
    lines = cart_lines(c)
    if not lines:
        raise ApiError("Your basket is empty.")
    if k["when"]["mode"] == "scheduled" and not k["when"].get("time"):
        raise ApiError("Pick a delivery time, or choose Deliver now.", code="when")
    a = q("SELECT * FROM addresses WHERE id=?", (k["address_id"],))
    if not a:
        raise ApiError("Choose where to deliver.", code="address")
    tt = totals(k["restaurant_id"], lines, k["tip"], k["promo"])
    if tt["promo_problem"]:
        raise ApiError("Promo code problem: " + tt["promo_problem"], code="promo")
    oid = (q("SELECT MAX(id) m FROM orders")[0]["m"] or 0) + 1
    status = "preparing" if k["when"]["mode"] == "now" else "scheduled"
    q("INSERT INTO orders VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
      (oid, k["restaurant_id"], status, "Today", when_label(k["when"]), a[0]["id"], a[0]["label"], a[0]["street"],
       tt["subtotal"], tt["fee"], k["promo"], tt["discount"], tt["tip"], tt["total"], None, ""))
    for ln in lines:
        q("INSERT INTO order_lines(order_id,item_id,qty,options,note,unit) VALUES(?,?,?,?,?,?)",
          (oid, ln["item_id"], ln["qty"], json.dumps(ln["options"]), ln["note"], ln["unit"]))
    if k["promo"]:
        q("UPDATE offers SET status='used' WHERE code=?", (k["promo"],))
    q("DELETE FROM cart_lines")
    set_meta("cart", fresh_cart())
    return {"order_id": oid}


def a_reorder(b):
    oid = int(b.get("order_id", 0))
    if not q("SELECT id FROM orders WHERE id=?", (oid,)):
        raise ApiError("Unknown order.")
    k = meta("cart")
    if q("SELECT id FROM cart_lines") and not b.get("replace"):
        raise ApiError("Your basket already has items.", 409, "cart_not_empty")
    q("DELETE FROM cart_lines")
    o = q("SELECT * FROM orders WHERE id=?", (oid,))[0]
    for x in q("SELECT * FROM order_lines WHERE order_id=? ORDER BY id", (oid,)):
        q("INSERT INTO cart_lines(item_id,qty,options,note) VALUES(?,?,?,?)", (x["item_id"], x["qty"], x["options"], x["note"]))
    k["restaurant_id"], k["promo"] = o["rid"], None
    set_meta("cart", k)


def a_rate_order(b):
    oid = int(b.get("order_id", 0))
    r = q("SELECT status FROM orders WHERE id=?", (oid,))
    if not r:
        raise ApiError("Unknown order.")
    if r[0]["status"] != "delivered":
        raise ApiError("You can rate an order once it has been delivered.")
    stars = int(b.get("stars", 0))
    if not 1 <= stars <= 5:
        raise ApiError("Choose 1 to 5 stars.")
    q("UPDATE orders SET rating=?, comment=? WHERE id=?", (stars, clean(b.get("comment"), 200), oid))


def a_accept_terms(b):
    s = meta("settings")
    s["terms_accepted"] = True
    set_meta("settings", s)


def a_set_permissions(b):
    s = meta("settings")
    if not s["terms_accepted"]:
        raise ApiError("Accept the terms first.", 403, "onboarding_required")
    loc, nt = b.get("location", s["location"]), b.get("notifications", s["notifications"])
    if loc not in C.LOCATION_CHOICES or nt not in C.NOTIFY_CHOICES:
        raise ApiError("Choose an option for location and for notifications.")
    s["location"], s["notifications"] = loc, nt
    set_meta("settings", s)


ACTIONS = {"cart_add": a_cart_add, "cart_update": a_cart_update, "cart_qty": a_cart_qty, "cart_remove": a_cart_remove,
           "cart_clear": a_cart_clear, "set_address": a_set_address, "add_address": a_add_address,
           "set_default_address": a_set_default_address, "set_when": a_set_when, "set_tip": a_set_tip,
           "apply_promo": a_apply_promo, "remove_promo": a_remove_promo, "place_order": a_place_order,
           "reorder": a_reorder, "rate_order": a_rate_order, "accept_terms": a_accept_terms,
           "set_permissions": a_set_permissions}
ONBOARDING_ACTIONS = {"accept_terms", "set_permissions"}


# ------------------------------------------------------------------ routes
@app.after_request
def no_cache(resp):
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.post("/reset")
def route_reset():
    """{"seed": int} plus, for task setup only, an optional "basket": [{item_id, options, qty, note}] that starts
    the basket pre-filled (it bypasses the first-run gate, which blocks /api until onboarding is done)."""
    body = request.get_json(silent=True) or {}
    seed = int(body.get("seed", 0))
    with LOCK:
        do_reset(seed)
        try:
            for ln in body.get("basket") or []:
                a_cart_add(ln)
        except ApiError as e:
            return jsonify({"ok": False, "error": "basket: " + e.msg}), 400
        return jsonify({"ok": True, "seed": seed})


@app.get("/state")
def route_state():
    with LOCK:
        return jsonify(canonical_state())


@app.get("/")
def route_index():
    return render_template("index.html", v=ASSET_VERSION)


@app.get("/favicon.ico")
def route_favicon():
    return "", 204


@app.get("/data/catalog")
def route_catalog():
    with LOCK:
        return jsonify(catalog_view())


@app.get("/data/user")
def route_user():
    with LOCK:
        return jsonify(user_view())


@app.post("/api/<action>")
def route_api(action):
    fn = ACTIONS.get(action)
    if fn is None:
        return jsonify({"ok": False, "error": f"unknown action {action}", "code": "unknown"}), 404
    body = request.get_json(silent=True) or {}
    with LOCK:
        try:
            if action not in ONBOARDING_ACTIONS and not onboarded():
                raise ApiError("Finish setting up Forkful first.", 403, "onboarding_required")
            con().execute("BEGIN")
            try:
                extra = fn(body) or {}
                con().execute("COMMIT")
            except Exception:
                con().execute("ROLLBACK")
                raise
        except ApiError as e:
            return jsonify({"ok": False, "error": e.msg, "code": e.code, "user": user_view()}), e.status
        except (TypeError, ValueError) as e:
            return jsonify({"ok": False, "error": f"Bad request ({e}).", "code": "invalid", "user": user_view()}), 400
        return jsonify(dict(ok=True, user=user_view(), **extra))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18503)
    ap.add_argument("--db", default="/tmp/food.db")
    ap.add_argument("--host", default="127.0.0.1", help="the emulator reaches the host's 127.0.0.1 as 10.0.2.2")
    a = ap.parse_args()
    DB["path"] = a.db
    ensure_db()
    app.run(host=a.host, port=a.port, debug=False, threaded=True, use_reloader=False)


if __name__ == "__main__":
    main()
