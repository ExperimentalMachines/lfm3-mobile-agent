"""Cartwheel: a simulated general-store web app for the round-15 pool (contract: eval/pool/simapps_base.py).

    python simapps/shop/server.py --port 18501 --db /tmp/shop.db

POST /reset {"seed": n}   rebuild the database from the seed (shopdata.build)
GET  /state               canonical JSON of all mutable user-visible data (onboarding, privacy, addresses, cart,
                          wishlist, orders with their returns); no wall-clock values
GET  /                    the mobile UI (static/index.html + app.js + app.css)
GET  /data/boot, /data/me what the UI reads (catalogue, slots, terms text; the user's data)
POST /api/<action>        every change the UI makes (the UI calls exactly these)
Static data (catalogue, payment methods, slots, terms) comes from shopdata.build(seed); mutable data lives in SQLite.
Until onboarding is finished (terms accepted + privacy choices confirmed) every action except the two onboarding ones
is refused, as the UI also blocks every screen.
"""
import argparse
import json
import os
import sqlite3
import sys
import threading

from flask import Flask, jsonify, request, send_from_directory

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import shopdata as SD  # noqa: E402

app = Flask(__name__, static_folder=None)
LOCK = threading.RLock()
G = {"db": None, "data": None, "token": "", "resets": 0}

SCHEMA = """
create table meta(k text primary key, v text);
create table onboarding(id integer primary key check (id = 1), terms_accepted integer, privacy_confirmed integer,
  personalised_ads integer, recommendations integer, analytics integer, marketing_emails integer);
create table addresses(id integer primary key, label text, name text, street text, city text, zip text, phone text,
  is_default integer);
create table cart(id integer primary key, product_id integer, color text, size text, qty integer, added text,
  unique(product_id, color, size));
create table wishlist(product_id integer primary key, seq integer);
create table orders(id integer primary key, number text, placed text, status text, cancel_reason text,
  a_label text, a_name text, a_street text, a_city text, a_zip text, a_phone text, slot_date text, slot_time text,
  payment text, subtotal integer, delivery integer, total integer);
create table order_items(order_id integer, line integer, product_id integer, title text, color text, size text,
  qty integer, price integer, ret_qty integer, ret_reason text, ret_refund text, primary key(order_id, line));
"""
ADDR_FIELDS = ("label", "name", "street", "city", "zip", "phone")


class Bad(Exception):
    def __init__(self, msg, fields=None, code=400):
        super().__init__(msg)
        self.msg, self.fields, self.code = msg, fields or {}, code


def db():
    return G["db"]


def q(sql, args=()):
    return db().execute(sql, args).fetchall()


def load(seed):
    """(Re)build the database from the seed."""
    data = SD.build(seed)
    c = db()
    for (name,) in c.execute("select name from sqlite_master where type='table'").fetchall():
        c.execute(f"drop table {name}")
    c.executescript(SCHEMA)
    c.execute("insert into meta values('seed', ?)", (str(seed),))
    ob, pr = data["onboarding"], data["privacy"]
    c.execute("insert into onboarding values(1,?,?,?,?,?,?)", (int(ob["terms_accepted"]), int(ob["privacy_confirmed"]),
              *[int(pr[k]) for k in SD.PRIVACY_KEYS]))
    for a in data["addresses"]:
        c.execute("insert into addresses values(?,?,?,?,?,?,?,?)",
                  (a["id"], *[a[k] for k in ADDR_FIELDS], int(a["default"])))
    for i, x in enumerate(data["cart"], 1):
        c.execute("insert into cart values(?,?,?,?,?,?)", (i, x["product_id"], x["color"], x["size"], x["qty"], x["added"]))
    for i, pid in enumerate(data["wishlist"], 1):
        c.execute("insert into wishlist values(?,?)", (pid, i))
    for o in data["orders"]:
        a = o["address"]
        c.execute("insert into orders values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (o["id"], o["number"], o["placed"], o["status"], o["cancel_reason"], *[a[k] for k in ADDR_FIELDS],
                   o["slot"]["date"], o["slot"]["time"], o["payment"], o["subtotal"], o["delivery"], o["total"]))
        for it in o["items"]:
            r = it["ret"] or {}
            c.execute("insert into order_items values(?,?,?,?,?,?,?,?,?,?,?)",
                      (o["id"], it["line"], it["product_id"], it["title"], it["color"], it["size"], it["qty"], it["price"],
                       r.get("qty"), r.get("reason"), r.get("refund")))
    c.commit()
    G["data"] = data
    G["data"]["pmap"] = {p["id"]: p for p in data["products"]}
    G["resets"] += 1
    G["token"] = f"{seed}.{G['resets']}"


# ---------------------------------------------------------------- reading
def onboarding():
    r = q("select * from onboarding")[0]
    return ({"terms_accepted": bool(r[1]), "privacy_confirmed": bool(r[2])},
            {k: bool(v) for k, v in zip(SD.PRIVACY_KEYS, r[3:])})


def addresses():
    return [dict(zip(("id",) + ADDR_FIELDS, r[:7]), default=bool(r[7])) for r in q("select * from addresses order by id")]


def cart_lines(with_ids=False):
    rows = q("select id, product_id, color, size, qty, added from cart order by product_id, color, size")
    out = []
    for r in rows:
        x = {"product_id": r[1], "color": r[2], "size": r[3], "qty": r[4], "added": r[5]}
        if with_ids:
            x["id"] = r[0]
        out.append(x)
    return out


def wishlist(order_by_seq=False):
    if order_by_seq:
        return [r[0] for r in q("select product_id from wishlist order by seq desc")]
    return [r[0] for r in q("select product_id from wishlist order by product_id")]


def orders():
    out = []
    for r in q("select * from orders order by id"):
        items = []
        for it in q("select * from order_items where order_id=? order by line", (r[0],)):
            items.append({"line": it[1], "product_id": it[2], "title": it[3], "color": it[4], "size": it[5],
                          "qty": it[6], "price": it[7],
                          "return": None if it[8] is None else {"qty": it[8], "reason": it[9], "refund": it[10]}})
        out.append({"id": r[0], "number": r[1], "placed": r[2], "status": r[3], "cancel_reason": r[4],
                    "address": dict(zip(ADDR_FIELDS, r[5:11])), "slot": {"date": r[11], "time": r[12]},
                    "payment": r[13], "items": items, "subtotal": r[14], "delivery": r[15], "total": r[16]})
    return out


def state():
    ob, pr = onboarding()
    return {"onboarding": ob, "privacy": pr, "addresses": addresses(), "cart": cart_lines(), "wishlist": wishlist(),
            "orders": orders()}


def me():
    ob, pr = onboarding()
    d = G["data"]
    ords = orders()
    for o in ords:
        o["returnable"] = SD.returnable(o, d["today"], d["facts"]["return_days"])
        o["return_by"] = SD.return_deadline(o, d["facts"]["return_days"]) if o["status"] == "Delivered" else None
    return {"token": G["token"], "onboarding": ob, "privacy": pr, "addresses": addresses(),
            "cart": cart_lines(with_ids=True), "wishlist": wishlist(order_by_seq=True), "orders": ords}


# ---------------------------------------------------------------- actions
def need_onboarded():
    ob, _ = onboarding()
    if not (ob["terms_accepted"] and ob["privacy_confirmed"]):
        raise Bad("Finish setting up Cartwheel first (terms and privacy choices).", code=403)


def product(pid):
    p = G["data"]["pmap"].get(int(pid or 0))
    if not p:
        raise Bad("No such product")
    return p


def variant(p, color, size):
    if color not in p["colors"]:
        raise Bad("Choose a colour", {"color": "Choose a colour"})
    if p["sizes"] and size not in p["sizes"]:
        raise Bad("Choose a size", {"size": "Choose a size"})
    if not p["sizes"] and size:
        raise Bad("This product has no sizes")
    return color, (size or "")


def qty_ok(n, hi=10):
    n = int(n)
    if not 1 <= n <= hi:
        raise Bad(f"Quantity must be between 1 and {hi}")
    return n


def a_accept_terms(b):
    db().execute("update onboarding set terms_accepted=1")
    return {}


def a_privacy_save(b):
    ob, _ = onboarding()
    if not ob["terms_accepted"]:
        raise Bad("Accept the terms first", code=403)
    vals = [int(bool(b.get(k))) for k in SD.PRIVACY_KEYS]
    db().execute("update onboarding set privacy_confirmed=1, personalised_ads=?, recommendations=?, analytics=?, "
                 "marketing_emails=?", vals)
    return {}


def a_cart_add(b):
    p = product(b.get("product_id"))
    color, size = variant(p, b.get("color"), b.get("size"))
    n = qty_ok(b.get("qty", 1))
    row = q("select id, qty from cart where product_id=? and color=? and size=?", (p["id"], color, size))
    if row:
        db().execute("update cart set qty=? where id=?", (min(10, row[0][1] + n), row[0][0]))
    else:
        db().execute("insert into cart(product_id, color, size, qty, added) values(?,?,?,?,?)",
                     (p["id"], color, size, n, G["data"]["now"]))
    return {}


def cart_row(b):
    row = q("select id, qty from cart where product_id=? and color=? and size=?",
            (int(b.get("product_id") or 0), b.get("color") or "", b.get("size") or ""))
    if not row:
        raise Bad("That item is not in the cart")
    return row[0]


def a_cart_set_qty(b):
    rid, _ = cart_row(b)
    db().execute("update cart set qty=? where id=?", (qty_ok(b.get("qty")), rid))
    return {}


def a_cart_remove(b):
    rid, _ = cart_row(b)
    db().execute("delete from cart where id=?", (rid,))
    return {}


def a_cart_to_wishlist(b):
    rid, _ = cart_row(b)
    db().execute("delete from cart where id=?", (rid,))
    wish_add(int(b["product_id"]))
    return {}


def wish_add(pid):
    if not q("select 1 from wishlist where product_id=?", (pid,)):
        seq = (q("select max(seq) from wishlist")[0][0] or 0) + 1
        db().execute("insert into wishlist values(?,?)", (pid, seq))


def a_wishlist_add(b):
    wish_add(product(b.get("product_id"))["id"])
    return {}


def a_wishlist_remove(b):
    db().execute("delete from wishlist where product_id=?", (int(b.get("product_id") or 0),))
    return {}


def address_values(b):
    v = {k: SD.clean(b.get(k)) for k in ADDR_FIELDS}
    errs = {}
    if not v["label"]:
        errs["label"] = "Give this address a name, e.g. Home"
    if len(v["name"]) < 2:
        errs["name"] = "Enter the full name"
    if len(v["street"]) < 4:
        errs["street"] = "Enter the street address"
    if len(v["city"]) < 2:
        errs["city"] = "Enter the city"
    if not (len(v["zip"]) == 5 and v["zip"].isdigit()):
        errs["zip"] = "ZIP code must be 5 digits"
    ph = SD.phone_fmt(v["phone"])
    if not ph:
        errs["phone"] = "Phone number must be 10 digits"
    if errs:
        raise Bad("Please fix the highlighted fields", errs)
    v["phone"] = ph
    return v


def a_address_add(b):
    v = address_values(b)
    nid = (q("select max(id) from addresses")[0][0] or 0) + 1
    if b.get("default"):
        db().execute("update addresses set is_default=0")
    db().execute("insert into addresses values(?,?,?,?,?,?,?,?)", (nid, *[v[k] for k in ADDR_FIELDS], int(bool(b.get("default")))))
    return {"id": nid}


def a_address_update(b):
    aid = int(b.get("id") or 0)
    if not q("select 1 from addresses where id=?", (aid,)):
        raise Bad("No such address")
    v = address_values(b)
    db().execute("update addresses set label=?, name=?, street=?, city=?, zip=?, phone=? where id=?",
                 (*[v[k] for k in ADDR_FIELDS], aid))
    if b.get("default"):
        a_address_default({"id": aid})
    return {"id": aid}


def a_address_delete(b):
    aid = int(b.get("id") or 0)
    row = q("select is_default from addresses where id=?", (aid,))
    if not row:
        raise Bad("No such address")
    if row[0][0]:
        raise Bad("Choose another default address before deleting this one")
    db().execute("delete from addresses where id=?", (aid,))
    return {}


def a_address_default(b):
    aid = int(b.get("id") or 0)
    if not q("select 1 from addresses where id=?", (aid,)):
        raise Bad("No such address")
    db().execute("update addresses set is_default = (id = ?)", (aid,))
    return {}


def a_place_order(b):
    d = G["data"]
    src = b.get("source")
    if src == "cart":
        lines = [dict(x) for x in cart_lines()]
        if not lines:
            raise Bad("Your cart is empty")
    elif src == "item":
        it = b.get("item") or {}
        p = product(it.get("product_id"))
        color, size = variant(p, it.get("color"), it.get("size"))
        lines = [{"product_id": p["id"], "color": color, "size": size, "qty": qty_ok(it.get("qty", 1))}]
    else:
        raise Bad("Unknown order source")
    arow = q("select * from addresses where id=?", (int(b.get("address_id") or 0),))
    if not arow:
        raise Bad("Choose a delivery address", {"address": "Choose a delivery address"})
    slot = b.get("slot") or {}
    s = next((x for x in d["slots"] if x["date"] == slot.get("date") and x["time"] == slot.get("time")), None)
    if not s:
        raise Bad("Choose a delivery slot", {"slot": "Choose a delivery slot"})
    if not s["available"]:
        raise Bad("That slot is full", {"slot": "That slot is full"})
    pay = next((x for x in d["payments"] if x["id"] == int(b.get("payment_id") or 0)), None)
    if not pay:
        raise Bad("Choose a payment method", {"payment": "Choose a payment method"})
    items = []
    for i, x in enumerate(sorted(lines, key=lambda x: (x["product_id"], x["color"], x["size"])), 1):
        p = d["pmap"][x["product_id"]]
        items.append({"line": i, "product_id": p["id"], "title": p["title"], "color": x["color"], "size": x["size"],
                      "qty": x["qty"], "price": p["price"]})
    sub, fee, tot = SD.totals(items, d["facts"]["free_min"])
    oid = (q("select max(id) from orders")[0][0] or 0) + 1
    num = SD.order_number(d["seed"], oid)
    a = arow[0]
    db().execute("insert into orders values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                 (oid, num, d["today"], "Processing", None, *a[1:7], s["date"], s["time"], pay["label"], sub, fee, tot))
    for it in items:
        db().execute("insert into order_items values(?,?,?,?,?,?,?,?,NULL,NULL,NULL)",
                     (oid, it["line"], it["product_id"], it["title"], it["color"], it["size"], it["qty"], it["price"]))
    if src == "cart":
        db().execute("delete from cart")
    return {"order_id": oid, "number": num}


def order_row(b):
    oid = int(b.get("order_id") or 0)
    o = next((x for x in orders() if x["id"] == oid), None)
    if not o:
        raise Bad("No such order")
    return o


def a_order_cancel(b):
    o = order_row(b)
    if o["status"] != "Processing":
        raise Bad("Only orders that have not shipped can be cancelled")
    if b.get("reason") not in SD.CANCEL_REASONS:
        raise Bad("Choose a reason", {"reason": "Choose a reason"})
    db().execute("update orders set status='Cancelled', cancel_reason=? where id=?", (b["reason"], o["id"]))
    return {}


def a_return_request(b):
    d = G["data"]
    o = order_row(b)
    if not SD.returnable(o, d["today"], d["facts"]["return_days"]):
        raise Bad("This order can no longer be returned")
    it = next((x for x in o["items"] if x["line"] == int(b.get("line") or 0)), None)
    if not it:
        raise Bad("No such item")
    if it["return"]:
        raise Bad("A return is already open for this item")
    n = qty_ok(b.get("qty", 1), it["qty"])
    if b.get("reason") not in SD.RETURN_REASONS:
        raise Bad("Choose a reason", {"reason": "Choose a reason"})
    if b.get("refund") not in SD.REFUNDS:
        raise Bad("Choose how to be refunded", {"refund": "Choose how to be refunded"})
    db().execute("update order_items set ret_qty=?, ret_reason=?, ret_refund=? where order_id=? and line=?",
                 (n, b["reason"], b["refund"], o["id"], it["line"]))
    return {}


def a_return_cancel(b):
    o = order_row(b)
    db().execute("update order_items set ret_qty=NULL, ret_reason=NULL, ret_refund=NULL where order_id=? and line=?",
                 (o["id"], int(b.get("line") or 0)))
    return {}


ACTIONS = {k[2:]: v for k, v in globals().items() if k.startswith("a_") and callable(v)}
OPEN_ACTIONS = {"accept_terms", "privacy_save"}


# ---------------------------------------------------------------- routes
def nocache(resp):
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.post("/reset")
def http_reset():
    seed = int((request.get_json(silent=True) or {}).get("seed", 0))
    with LOCK:
        load(seed)
    return nocache(jsonify({"ok": True, "seed": seed}))


@app.get("/state")
def http_state():
    with LOCK:
        return nocache(jsonify(state()))


@app.get("/data/boot")
def http_boot():
    with LOCK:
        d = G["data"]
        body = {k: d[k] for k in ("today", "now", "profile", "products", "payments", "slots")}
        body.update(token=G["token"], me=me(), categories=SD.CATEGORIES, colours=SD.COLOURS,
                    free_min=d["facts"]["free_min"], fee=SD.DELIVERY_FEE, return_days=d["facts"]["return_days"],
                    refund_days=d["facts"]["refund_days"], cancel_reasons=SD.CANCEL_REASONS,
                    return_reasons=SD.RETURN_REASONS, refunds=SD.REFUNDS, privacy_labels=SD.PRIVACY_LABELS,
                    privacy_keys=SD.PRIVACY_KEYS, terms=SD.terms_sections(d["facts"]), terms_version=SD.TERMS_VERSION)
    return nocache(jsonify(body))


@app.get("/data/me")
def http_me():
    with LOCK:
        return nocache(jsonify(me()))


@app.post("/api/<action>")
def http_api(action):
    fn = ACTIONS.get(action)
    if not fn:
        return nocache(jsonify({"error": f"unknown action {action}"})), 404
    b = request.get_json(silent=True) or {}
    with LOCK:
        try:
            if action not in OPEN_ACTIONS:
                need_onboarded()
            out = fn(b)
            db().commit()
        except Bad as e:
            db().rollback()
            return nocache(jsonify({"error": e.msg, "fields": e.fields})), e.code
        except (TypeError, ValueError, KeyError) as e:
            db().rollback()
            return nocache(jsonify({"error": f"bad request: {e}"})), 400
    return nocache(jsonify(dict(out or {}, ok=True)))


@app.get("/")
def http_index():
    return nocache(send_from_directory(os.path.join(HERE, "static"), "index.html"))


@app.get("/static/<path:name>")
def http_static(name):
    return nocache(send_from_directory(os.path.join(HERE, "static"), name))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18501)
    ap.add_argument("--db", default="/tmp/shop.db")
    ap.add_argument("--host", default="127.0.0.1", help="the emulator reaches the host's 127.0.0.1 as 10.0.2.2")
    ap.add_argument("--seed", type=int, default=0, help="seed for a fresh database (an existing one keeps its seed)")
    a = ap.parse_args()
    G["db"] = sqlite3.connect(a.db, check_same_thread=False)
    with LOCK:
        tables = {r[0] for r in q("select name from sqlite_master where type='table'")}
        mine = {"meta", "onboarding", "addresses", "cart", "wishlist", "orders", "order_items"}
        if tables and not mine <= tables:
            sys.exit(f"{a.db} is not a Cartwheel database (tables: {sorted(tables)}); refusing to touch it")
        try:
            seed = int(q("select v from meta where k='seed'")[0][0])
        except (sqlite3.Error, IndexError):
            seed = None
        if seed is None:
            load(a.seed)
        else:  # keep the user's data, rebuild the static parts from the stored seed
            data = SD.build(seed)
            data["pmap"] = {p["id"]: p for p in data["products"]}
            G["data"], G["token"] = data, f"{seed}.0"
    app.run(host=a.host, port=a.port, threaded=True, use_reloader=False)


if __name__ == "__main__":
    main()
