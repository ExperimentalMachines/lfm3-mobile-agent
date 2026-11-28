"""Cartwheel (simulated general store, simapp "shop"): seeded data and the rules the server and the checkers share.

build(seed) returns everything POST /reset loads: a catalogue of ~150 products with deliberate distractors (same title
in other colours at another price, same brand at different prices, near-identical titles), saved addresses, payment
methods (two cards with near-miss last digits), delivery slots, past orders, the cart, the wishlist, the first-run
onboarding state (Terms of Service + privacy choices) and the facts written into the Terms text.
The server (server.py) and the task checkers (eval/pool/tasks_sim_shop.py) both import this module, so prices, totals,
order numbers and the return window are computed one way. Pure Python, deterministic: same seed -> same data.

Seed conventions (the task generators pick seeds by these):
  onboarding pending (terms not accepted, privacy choices not confirmed)  iff  seed is odd
  the cart starts empty                                                  iff  seed % 3 == 0
"""
import datetime as dt
import random

BASE_DAY = dt.date(2026, 12, 1)
DELIVERY_FEE = 499  # cents, below the seeded free-delivery minimum
SLOT_TIMES = [("morning", "8:00–10:00 AM"), ("morning", "10:00 AM–12:00 PM"), ("afternoon", "12:00–2:00 PM"),
              ("afternoon", "2:00–4:00 PM"), ("afternoon", "4:00–6:00 PM"), ("evening", "6:00–8:00 PM"),
              ("evening", "8:00–10:00 PM")]
SLOT_DAYS = 6
CANCEL_REASONS = ["Ordered by mistake", "Found a better price", "Delivery is too slow", "Need to change the address",
                  "Bought it somewhere else"]
RETURN_REASONS = ["Damaged", "Wrong item sent", "Not as described", "No longer needed", "Doesn't fit", "Arrived too late"]
REFUNDS = ["Original payment method", "Cartwheel credit"]
PRIVACY_KEYS = ["personalised_ads", "recommendations", "analytics", "marketing_emails"]
PRIVACY_LABELS = {"personalised_ads": "Personalised ads", "recommendations": "Product recommendations",
                  "analytics": "Usage analytics", "marketing_emails": "Marketing emails"}
PRIVACY_DEFAULT = {"personalised_ads": False, "recommendations": True, "analytics": True, "marketing_emails": False}
TERMS_VERSION = "4.2"

COLOURS = {"Blue": "#3d6fd6", "Navy": "#26345f", "Teal": "#1c9a96", "Green": "#3f9a5c", "Sage": "#9db79a",
           "Black": "#2b2d31", "White": "#eeeeea", "Grey": "#9a9da3", "Red": "#d1453b", "Coral": "#f0816c",
           "Pink": "#ef9fc0", "Yellow": "#f1c84b", "Orange": "#ef9443", "Purple": "#8a6ad1", "Brown": "#8a5d3b",
           "Beige": "#d8c6a6", "Gold": "#c9a44a"}
APPAREL = ["XS", "S", "M", "L", "XL"]
SHOES = ["6", "7", "8", "9", "10", "11", "12"]
CATEGORIES = [("Kitchen", "🍳"), ("Outdoor", "⛰️"), ("Apparel", "👕"), ("Footwear", "👟"), ("Electronics", "🎧"),
              ("Home", "🛋️"), ("Office", "📎"), ("Fitness", "🏋️"), ("Pets", "🐾")]
BRANDS = {"Kitchen": ["Hollowbrook", "Copperleaf", "Brimwell", "Saltgrass"],
          "Outdoor": ["Pinecrest", "Trailwise", "Duskway", "Hollowbrook"],
          "Apparel": ["Wrenmoor", "Fennick", "Larkfield", "Amberlee"],
          "Footwear": ["Fennick", "Velloro", "Stridewell", "Larkfield"],
          "Electronics": ["Sonari", "Corvel", "Nimbly", "Voltwick"],
          "Home": ["Mirelle", "Oakhaven", "Brimwell", "Tessaro"],
          "Office": ["Quillon", "Tessaro", "Nimbly", "Paperwren"],
          "Fitness": ["Kitecraft", "Ostara", "Trailwise"],
          "Pets": ["Pawsley", "Halloway", "Ostara"]}
# key, category, noun (what goals and searches call it), emoji, title patterns, variants, colour pool, size kind,
# price range in dollars, number of listings, blurb
TYPES = [
    ("mug", "Kitchen", "mug", "☕", ["Stoneware Mug", "Enamel Camp Mug", "Double-Wall Glass Mug", "Ceramic Coffee Mug"],
     ["300 ml", "350 ml", "450 ml"], ["White", "Blue", "Grey", "Green", "Coral", "Black", "Yellow"], None, (8, 24), 6,
     "Holds heat well and is dishwasher safe."),
    ("kettle", "Kitchen", "kettle", "🫖", ["Electric Kettle", "Gooseneck Kettle", "Stovetop Kettle"],
     ["1.0 L", "1.2 L", "1.7 L"], ["Black", "White", "Grey", "Red", "Green"], None, (22, 89), 4,
     "Boils quickly with an auto shut-off and a cool-touch handle."),
    ("pan", "Kitchen", "frying pan", "🍳", ["Non-Stick Frying Pan", "Cast Iron Frying Pan", "Ceramic Frying Pan"],
     ["20 cm", "24 cm", "28 cm"], ["Black", "Grey", "Red", "Blue"], None, (18, 75), 4,
     "Even heating on every hob, including induction."),
    ("knife", "Kitchen", "kitchen knife", "🔪", ["Chef's Knife", "Santoku Knife", "Utility Knife"],
     ["15 cm", "18 cm", "20 cm"], ["Black", "Brown", "Grey"], None, (15, 90), 4,
     "High-carbon steel blade with a balanced handle."),
    ("board", "Kitchen", "cutting board", "🪵", ["Bamboo Cutting Board", "Walnut Cutting Board", "Composite Cutting Board"],
     ["Small", "Medium", "Large"], ["Brown", "Beige", "Black"], None, (12, 55), 3,
     "Knife-friendly surface with a juice groove."),
    ("lunchbox", "Kitchen", "lunch box", "🍱", ["Bento Lunch Box", "Steel Lunch Box", "Leakproof Lunch Box"],
     ["800 ml", "1.2 L"], ["Blue", "Green", "Pink", "Grey", "Black"], None, (10, 32), 4,
     "Two compartments and a lid that clicks shut."),
    ("bottle", "Outdoor", "water bottle", "💧", ["Insulated Steel Bottle", "Flip-Top Water Bottle", "Glass Water Bottle",
                                                "Trail Bottle"],
     ["500 ml", "750 ml", "1 L"], ["Blue", "Teal", "Black", "White", "Green", "Coral", "Navy"], None, (9, 38), 7,
     "Leak-proof lid; keeps drinks cold for hours."),
    ("backpack", "Outdoor", "backpack", "🎒", ["Daypack", "Rolltop Backpack", "Hiking Backpack"], ["18 L", "22 L", "30 L"],
     ["Black", "Navy", "Green", "Grey", "Orange", "Red"], None, (29, 120), 5,
     "Padded straps, a laptop sleeve and water-resistant fabric."),
    ("tent", "Outdoor", "tent", "⛺", ["Dome Tent", "Trekking Tent", "Pop-Up Tent"], ["2-Person", "3-Person", "4-Person"],
     ["Green", "Orange", "Grey", "Blue"], None, (59, 240), 3, "Sets up in minutes; taped seams keep the rain out."),
    ("headlamp", "Outdoor", "headlamp", "🔦", ["LED Headlamp", "Rechargeable Headlamp", "Ultralight Headlamp"],
     ["300 lm", "450 lm", "600 lm"], ["Black", "Red", "Blue", "Yellow"], None, (12, 49), 4,
     "Tilting beam with a red night mode."),
    ("socks", "Apparel", "socks", "🧦", ["Merino Hiking Socks", "Merino Running Socks", "Cushioned Hiking Socks",
                                       "Wool Crew Socks"],
     ["", "3-Pack"], ["Grey", "Navy", "Black", "Green", "Red", "Beige"], "socks", (9, 32), 6,
     "Breathable knit with a cushioned sole."),
    ("tee", "Apparel", "t-shirt", "👕", ["Cotton Crew Tee", "Organic Pocket Tee", "Performance Tee"], [""],
     ["White", "Black", "Navy", "Grey", "Green", "Red", "Yellow"], "apparel", (12, 38), 4,
     "Soft cotton jersey with a relaxed fit."),
    ("shirt", "Apparel", "shirt", "👔", ["Linen Camp Shirt", "Oxford Button-Down Shirt", "Flannel Overshirt",
                                       "Chambray Work Shirt"],
     [""], ["White", "Blue", "Sage", "Beige", "Navy", "Grey"], "apparel", (24, 69), 6,
     "Garment-washed for a lived-in feel."),
    ("hoodie", "Apparel", "hoodie", "🧥", ["Fleece Hoodie", "Zip-Up Hoodie", "Heavyweight Hoodie"], [""],
     ["Grey", "Black", "Navy", "Green", "Purple"], "apparel", (32, 78), 3, "Brushed fleece inside, ribbed cuffs."),
    ("cap", "Apparel", "cap", "🧢", ["Baseball Cap", "Trucker Cap", "Wool Cap"], [""],
     ["Black", "Navy", "Beige", "Green", "Red"], None, (12, 30), 3, "Adjustable strap; one size fits most."),
    ("sneaker", "Footwear", "sneakers", "👟", ["Everyday Knit Sneaker", "Canvas Low-Top Sneaker", "Leather Court Sneaker"],
     [""], ["White", "Black", "Grey", "Navy", "Green"], "shoes", (45, 120), 5, "Light, flexible sole for all-day wear."),
    ("runner", "Footwear", "running shoes", "🏃", ["Trail Running Shoe", "Road Running Shoe", "Cushioned Running Shoe"],
     [""], ["Blue", "Black", "Orange", "Grey", "Red"], "shoes", (60, 150), 4, "Responsive foam and a grippy outsole."),
    ("boot", "Footwear", "boots", "🥾", ["Waterproof Hiking Boot", "Chelsea Boot", "Winter Snow Boot"], [""],
     ["Brown", "Black", "Grey", "Beige"], "shoes", (70, 180), 3, "Sturdy leather upper with a padded collar."),
    ("slipper", "Footwear", "slippers", "🩴", ["House Slipper", "Shearling Slipper"], [""],
     ["Grey", "Beige", "Navy", "Pink"], "shoes", (18, 45), 3, "Memory-foam footbed and a non-slip sole."),
    ("headphones", "Electronics", "headphones", "🎧", ["Wireless Over-Ear Headphones", "Noise-Cancelling Headphones",
                                                     "On-Ear Headphones", "Studio Headphones"],
     [""], ["Black", "White", "Navy", "Beige", "Grey"], None, (35, 220), 6, "Up to 30 hours of playback per charge."),
    ("earbuds", "Electronics", "earbuds", "🎵", ["Sport Earbuds", "True Wireless Earbuds", "Compact Earbuds"], [""],
     ["Black", "White", "Blue", "Green"], None, (19, 120), 4, "Pocket-size case with fast charging."),
    ("powerbank", "Electronics", "power bank", "🔋", ["Power Bank 10000 mAh", "Slim Power Bank 5000 mAh",
                                                    "Fast-Charge Power Bank 20000 mAh"],
     [""], ["Black", "White", "Blue"], None, (15, 60), 4, "Charges two devices at once over USB-C."),
    ("speaker", "Electronics", "speaker", "🔊", ["Bluetooth Speaker", "Waterproof Mini Speaker", "Smart Home Speaker"], [""],
     ["Black", "Grey", "Blue", "Red", "Teal"], None, (25, 160), 4, "Room-filling sound with deep bass."),
    ("charger", "Electronics", "charger", "🔌", ["USB-C Wall Charger 30 W", "Dual-Port Charger 45 W",
                                               "Wireless Charging Pad"],
     [""], ["White", "Black"], None, (12, 45), 3, "Smart charging that protects your battery."),
    ("lamp", "Home", "desk lamp", "💡", ["LED Desk Lamp", "Clip-On Desk Lamp", "Arc Desk Lamp"], [""],
     ["Black", "White", "Gold", "Grey", "Green"], None, (19, 89), 4, "Dimmable warm-to-cool light."),
    ("candle", "Home", "candle", "🕯️", ["Soy Candle", "Scented Jar Candle", "Pillar Candle"],
     ["Lavender", "Cedar", "Vanilla", "Citrus"], ["White", "Beige", "Green", "Pink", "Grey"], None, (9, 34), 4,
     "Clean-burning wax, about 40 hours of burn time."),
    ("towel", "Home", "bath towel", "🛁", ["Cotton Bath Towel", "Quick-Dry Bath Towel", "Waffle Bath Towel"],
     ["", "2-Pack"], ["White", "Grey", "Blue", "Sage", "Beige", "Navy"], None, (12, 45), 4,
     "Absorbent, soft and quick to dry."),
    ("planter", "Home", "planter", "🪴", ["Ceramic Planter", "Self-Watering Planter", "Hanging Planter"],
     ["12 cm", "16 cm", "20 cm"], ["White", "Green", "Grey", "Coral", "Black"], None, (11, 42), 4,
     "Drainage hole and a matching saucer."),
    ("blanket", "Home", "throw blanket", "🛋️", ["Knit Throw Blanket", "Fleece Throw Blanket", "Waffle Throw Blanket"],
     [""], ["Grey", "Beige", "Green", "Navy", "Pink"], None, (25, 79), 3, "Cosy and machine washable."),
    ("notebook", "Office", "notebook", "📓", ["Dot Grid Notebook", "Lined Notebook", "Hardcover Journal Notebook"],
     ["A5", "A4"], ["Black", "Navy", "Green", "Red", "Yellow", "Beige"], None, (6, 24), 4,
     "Thick paper that stops ink bleeding through."),
    ("pens", "Office", "pens", "🖊️", ["Gel Pen Set", "Fineliner Pen Set", "Ballpoint Pen Set"], ["5-Pack", "10-Pack"],
     ["Black", "Blue", "Red"], None, (5, 22), 3, "Smooth, quick-drying ink."),
    ("mouse", "Office", "mouse", "🖱️", ["Wireless Mouse", "Silent-Click Mouse", "Vertical Ergonomic Mouse"], [""],
     ["Black", "Grey", "White", "Pink"], None, (14, 60), 4, "Precise sensor and months of battery life."),
    ("yogamat", "Fitness", "yoga mat", "🧘", ["Yoga Mat", "Travel Yoga Mat", "Cork Yoga Mat"], ["4 mm", "6 mm"],
     ["Purple", "Blue", "Teal", "Black", "Pink", "Green"], None, (19, 79), 4, "Non-slip grip on both sides."),
    ("dumbbell", "Fitness", "dumbbells", "🏋️", ["Neoprene Dumbbell Pair", "Adjustable Dumbbell", "Hex Dumbbell Pair"],
     ["2 kg", "5 kg", "10 kg"], ["Black", "Purple", "Blue", "Grey"], None, (19, 140), 3, "Comfortable grip, no rolling."),
    ("jumprope", "Fitness", "jump rope", "➰", ["Speed Jump Rope", "Weighted Jump Rope"], [""], ["Black", "Red", "Blue"],
     None, (8, 29), 2, "Tangle-free cable and ball-bearing handles."),
    ("petbowl", "Pets", "pet bowl", "🥣", ["Steel Pet Bowl", "Slow-Feed Pet Bowl", "Ceramic Pet Bowl"], ["Small", "Large"],
     ["Blue", "Grey", "Pink", "Green", "White"], None, (7, 29), 3, "Non-slip base; dishwasher safe."),
    ("dogtoy", "Pets", "dog toy", "🦴", ["Rope Dog Toy", "Squeaky Dog Toy", "Chew Dog Toy"], [""],
     ["Red", "Blue", "Green", "Yellow", "Orange"], None, (5, 19), 3, "Tough enough for enthusiastic chewers."),
]
TYPE_BY_KEY = {t[0]: t for t in TYPES}
PAIR_TYPES = ["mug", "candle", "towel", "bottle", "notebook", "petbowl", "lunchbox", "planter", "pens", "dogtoy"]

FIRSTS = ["Maya", "Jonah", "Priya", "Theo", "Lena", "Marcus", "Ines", "Rafael", "Nadia", "Owen", "Clara", "Samir",
          "Hazel", "Diego", "Freya", "Kofi", "Ada", "Milo", "Rosa", "Elliot"]
LASTS = ["Whitfield", "Okoro", "Lindqvist", "Marsh", "Castell", "Ibarra", "Kaplan", "Moreau", "Achebe", "Sato",
         "Delaney", "Varga", "Holm", "Quinn", "Ferreira", "Novak", "Bauer", "Esposito", "Nakamura", "Price"]
STREETS = ["Maple", "Orchard", "Willow", "Juniper", "Elm", "Birch", "Harbor", "Mill", "Station", "Hillcrest", "Lakeside",
           "Chestnut", "Meadow", "Cedar", "Foundry", "Larkspur"]
SUFFIXES = ["St", "Ave", "Rd", "Lane", "Way", "Blvd"]
CITIES = ["Millbrook", "Ashford", "Lakeview", "Riverton", "Cedar Falls", "Brookhaven", "Fairmont", "Westfield",
          "Oakridge", "Harborview", "Pine Hollow", "Stonebridge"]
THIRD_LABELS = ["Parents", "Gym", "Cabin", "Grandma's"]
NEW_LABELS = ["Studio", "Lake house", "Office 2", "Workshop", "Beach house", "Dorm"]


# ---------------------------------------------------------------- formatting and shared rules
def money(cents):
    return f"${cents / 100:.2f}"


def phone_fmt(raw):
    """Canonical phone "(415) 555-0137" from any typing of 10 digits (a leading 1 is dropped); None if invalid."""
    ds = "".join(c for c in str(raw or "") if c.isdigit())
    if len(ds) == 11 and ds[0] == "1":
        ds = ds[1:]
    return f"({ds[:3]}) {ds[3:6]}-{ds[6:]}" if len(ds) == 10 else None


def clean(s):
    return " ".join(str(s or "").split())


def delivery_fee(subtotal, free_min_dollars):
    return 0 if subtotal >= free_min_dollars * 100 else DELIVERY_FEE


def totals(lines, free_min_dollars):
    sub = sum(x["price"] * x["qty"] for x in lines)
    fee = delivery_fee(sub, free_min_dollars)
    return sub, fee, sub + fee


def order_number(seed, oid):
    base = random.Random(f"cartwheel-num-{int(seed)}").randint(0, 89999)
    return f"CW-{(base + oid * 7919) % 90000 + 10000}"


def today_of(seed):
    return BASE_DAY + dt.timedelta(days=int(seed) % 21)


def returnable(order, today_iso, return_days):
    """Delivered orders can be returned until `return_days` days after the delivery date (the slot date)."""
    if order["status"] != "Delivered":
        return False
    days = (dt.date.fromisoformat(today_iso) - dt.date.fromisoformat(order["slot"]["date"])).days
    return days <= return_days


def return_deadline(order, return_days):
    return (dt.date.fromisoformat(order["slot"]["date"]) + dt.timedelta(days=return_days)).isoformat()


def first_slot(slots, period=None, date=None):
    for s in slots:  # slots are in (date, time) order
        if s["available"] and (period is None or s["period"] == period) and (date is None or s["date"] == date):
            return s
    return None


def day_label(iso, long=False):
    d = dt.date.fromisoformat(iso)
    return f"{d:%A}, {d:%B} {d.day}" if long else f"{d:%a}, {d:%b} {d.day}"


# ---------------------------------------------------------------- the seeded world
def _price(rng, lo, hi):
    return rng.randint(lo, hi - 1) * 100 + rng.choice([29, 49, 79, 95, 99, 99])


def _rating(rng):
    return max(28, min(49, int(round(rng.triangular(3.0, 4.95, 4.35) * 10))))


def _sizes(rng, kind):
    if kind == "apparel":
        a = rng.randint(0, 1)
        return APPAREL[a:rng.randint(a + 2, 4) + 1]
    if kind == "shoes":
        a = rng.randint(0, 2)
        return SHOES[a:rng.randint(a + 3, 6) + 1]
    if kind == "socks":
        return ["S/M", "L/XL"]
    return []


def _catalog(rng):
    items = []
    for ty in TYPES:
        key, cat, noun, emoji, names, variants, pool, skind, (lo, hi), n, blurb = ty
        combos = [(b, nm, v) for b in BRANDS[cat] for nm in names for v in variants]
        rng.shuffle(combos)
        made = []
        for b, nm, v in combos[:n]:
            made.append({"type": key, "cat": cat, "noun": noun, "emoji": emoji, "brand": b, "name": nm, "variant": v,
                         "title": " ".join(x for x in (b, nm, v) if x), "price": _price(rng, lo, hi),
                         "rating": _rating(rng), "reviews": max(3, min(9800, int(rng.lognormvariate(5.0, 1.1)))),
                         "colors": rng.sample(pool, rng.randint(2, min(4, len(pool)))), "sizes": _sizes(rng, skind),
                         "desc": f"{nm} by {b}. {blurb}"})
        if rng.random() < 0.3 and len(pool) >= 4:  # twin: the same title again, other colours, another price/rating
            base = rng.choice(made)
            cols = [c for c in pool if c not in base["colors"]][:2] + base["colors"][:1]
            rng.shuffle(cols)
            made.append(dict(base, colors=cols, price=max(300, int(base["price"] * rng.uniform(0.72, 1.35)) // 100 * 100
                                                          + rng.choice([49, 99])),
                             rating=_rating(rng), reviews=max(3, int(rng.lognormvariate(4.2, 1.0)))))
        items += made
    rng.shuffle(items)
    for i, it in enumerate(items, 1):
        it["id"] = i
    return items


def _addresses(rng):
    first, last = rng.choice(FIRSTS), rng.choice(LASTS)
    me = f"{first} {last}"
    cities = rng.sample(CITIES, 3)
    streets = rng.sample(STREETS, 3)

    def addr(i, label, name, city, street, extra=""):
        return {"id": i, "label": label, "name": name,
                "street": f"{rng.randint(2, 980)} {street} {rng.choice(SUFFIXES)}{extra}", "city": city,
                "zip": f"{rng.randint(10000, 99999)}", "phone": phone_fmt(f"{rng.randint(201, 989)}555{rng.randint(100, 199):04d}"),
                "default": False}
    out = [addr(1, "Home", me, cities[0], streets[0]),
           addr(2, "Work", me, cities[1], streets[1], f", Suite {rng.choice([110, 204, 300, 415, 520])}"),
           addr(3, rng.choice(THIRD_LABELS), f"{rng.choice(FIRSTS)} {last}", cities[2], streets[2])]
    out[0 if rng.random() < 0.8 else 1]["default"] = True
    return out, {"name": me, "email": f"{first.lower()}.{last.lower()}@example.com"}


def _payments(rng):
    while True:
        a = f"{rng.randint(0, 9999):04d}"
        if a[2] != a[3]:
            break
    b = a[:2] + a[3] + a[2]  # near miss: last two digits swapped
    c = f"{rng.randint(0, 9999):04d}"
    while c in (a, b):
        c = f"{rng.randint(0, 9999):04d}"
    kinds = rng.sample(["Visa", "Mastercard", "Amex"], 3)
    cards = [(kinds[0], a), (kinds[1], b), (kinds[2], c)]
    rng.shuffle(cards)
    out = [{"id": i + 1, "kind": k, "last4": l4, "label": f"{k} •••• {l4}",
            "exp": f"{rng.randint(1, 12):02d}/{rng.randint(27, 31)}", "default": False} for i, (k, l4) in enumerate(cards)]
    out[rng.randint(0, 2)]["default"] = True
    out.append({"id": 4, "kind": "Cash", "last4": "", "label": "Cash on delivery", "exp": "", "default": False})
    return out


def _slots(rng, today):
    out = []
    for i in range(1, SLOT_DAYS + 1):
        d = (today + dt.timedelta(days=i)).isoformat()
        day = [{"date": d, "time": t, "period": per, "available": rng.random() < 0.25 + 0.1 * i} for per, t in SLOT_TIMES]
        while sum(s["available"] for s in day) < 2:
            rng.choice(day)["available"] = True
        out += day
    for per in ("morning", "afternoon", "evening"):
        if not any(s["available"] for s in out if s["period"] == per):
            rng.choice([s for s in out if s["period"] == per and s["date"] == out[-1]["date"]])["available"] = True
    return out


def _hist_price(rng, cents):
    return max(300, int(cents * rng.uniform(0.85, 1.1)) // 100 * 100 + rng.choice([29, 49, 79, 99]))


def _orders(rng, seed, today, products, addresses, payments, free_min):
    def line(p, qty=1, color=None):
        return {"product_id": p["id"], "title": p["title"], "color": color or rng.choice(p["colors"]),
                "size": rng.choice(p["sizes"]) if p["sizes"] else "", "qty": qty, "price": _hist_price(rng, p["price"])}

    nosize = [p for p in products if not p["sizes"]]
    pair = rng.choice([p for p in nosize if p["type"] in PAIR_TYPES])
    by_type = {}
    for p in products:
        by_type.setdefault(p["type"], []).append(p)
    while True:  # cancel target and a near-identical product of the same type (different title)
        s = rng.choice([p for p in products if p["type"] != pair["type"]])
        twins = [q for q in by_type[s["type"]] if q["title"] != s["title"]]
        near = [q for q in twins if q["name"] == s["name"] or q["brand"] == s["brand"]]
        if twins:
            s2 = rng.choice(near or twins)
            break
    reserved = {pair["id"], s["id"], s2["id"]}
    reserved_titles = {pair["title"], s["title"], s2["title"]}
    others = [p for p in products if p["id"] not in reserved and p["title"] not in reserved_titles]
    cheap = [p for p in others if p["price"] < free_min * 100 - 600]

    def fill(lines, k, pool=None):
        used = {x["product_id"] for x in lines}
        for p in rng.sample([q for q in (pool or others) if q["id"] not in used], k):
            lines.append(line(p, rng.choice([1, 1, 1, 2])))
        rng.shuffle(lines)
        return lines

    pc = rng.choice(pair["colors"])
    specs = [  # status, placed (days ago), delivery offset from placed, lines, role
        ("Delivered", rng.randint(5, 11), None, fill([line(pair, rng.choice([2, 2, 3]), pc)], rng.randint(1, 2)), "return"),
        ("Delivered", rng.randint(6, 12), None, fill([line(pair, 1, rng.choice([pc] + pair["colors"]))], 1), "return_other"),
        ("Processing", rng.randint(0, 1), None, fill([line(s)], rng.randint(0, 1)), "cancel"),
        ("Processing", rng.randint(0, 2), None, fill([line(s2)], rng.randint(0, 1)), "cancel_other"),
        ("Shipped", rng.randint(2, 4), None, fill([], rng.randint(1, 2), cheap if rng.random() < 0.5 else None), ""),
        ("Delivered", rng.randint(14, 45), None, fill([], rng.randint(1, 3)), ""),
        ("Delivered", rng.randint(8, 30), None, fill([], 1, cheap), ""),
        ("Cancelled", rng.randint(5, 20), None, fill([], rng.randint(1, 2)), ""),
    ]
    homes = [a for a in addresses if a["default"]] * 3 + addresses
    cards = [x for x in payments]
    raw = []
    for status, ago, _, lines, role in specs:
        placed = today - dt.timedelta(days=ago)
        if status == "Delivered":
            sd = placed + dt.timedelta(days=rng.randint(2, 3))
            if sd >= today:
                sd = today - dt.timedelta(days=1)
        elif status == "Cancelled":
            sd = placed + dt.timedelta(days=3)
        elif status == "Shipped":
            sd = today + dt.timedelta(days=rng.randint(1, 2))
        else:
            sd = today + dt.timedelta(days=rng.randint(1, 5))
        a = rng.choice(homes)
        raw.append({"status": status, "placed": placed.isoformat(), "role": role, "tie": rng.random(),
                    "cancel_reason": rng.choice(CANCEL_REASONS) if status == "Cancelled" else None,
                    "address": {k: a[k] for k in ("label", "name", "street", "city", "zip", "phone")},
                    "slot": {"date": sd.isoformat(), "time": rng.choice(SLOT_TIMES)[1]},
                    "payment": rng.choice(cards)["label"], "lines": lines})
    raw.sort(key=lambda o: (o["placed"], o["tie"]))
    orders, roles = [], {}
    for i, o in enumerate(raw, 1):
        items = [dict(x, line=j, ret=None) for j, x in enumerate(o["lines"], 1)]
        sub, fee, tot = totals(items, free_min)
        orders.append({"id": i, "number": order_number(seed, i), "placed": o["placed"], "status": o["status"],
                       "cancel_reason": o["cancel_reason"], "address": o["address"], "slot": o["slot"],
                       "payment": o["payment"], "items": items, "subtotal": sub, "delivery": fee, "total": tot})
        if o["role"]:
            roles[o["role"]] = i
    # an older return already on file in the long-ago delivered order (status variety)
    old = next(o for o in orders if o["status"] == "Delivered" and o["id"] not in (roles["return"], roles["return_other"]))
    if rng.random() < 0.5:
        it = old["items"][0]
        it["ret"] = {"qty": 1, "reason": rng.choice(RETURN_REASONS), "refund": rng.choice(REFUNDS)}
    scen = {"return": {"order_id": roles["return"], "product_id": pair["id"],
                       "other_order_id": roles["return_other"]},
            "cancel": {"order_id": roles["cancel"], "product_id": s["id"], "other_order_id": roles["cancel_other"],
                       "other_product_id": s2["id"]}}
    return orders, scen


def _cart(rng, seed, today, products, avoid):
    if int(seed) % 3 == 0:
        return []
    pool = [p for p in products if p["id"] not in avoid]
    picks = rng.sample(pool, rng.randint(3, 4))
    lines = []
    for p in picks:
        lines.append({"product_id": p["id"], "color": rng.choice(p["colors"]),
                      "size": rng.choice(p["sizes"]) if p["sizes"] else "", "qty": rng.choice([1, 1, 2, 3])})
    if rng.random() < 0.6:  # the same product twice, in two colours
        p = rng.choice([q for q in picks if len(q["colors"]) >= 2])
        first = next(x for x in lines if x["product_id"] == p["id"])
        lines.append({"product_id": p["id"], "color": rng.choice([c for c in p["colors"] if c != first["color"]]),
                      "size": first["size"], "qty": 1})
    stamps = set()
    while len(stamps) < len(lines):
        ago = rng.randint(0, 6)
        h = rng.randint(7, 8) if ago == 0 else rng.randint(7, 23)
        stamps.add(f"{(today - dt.timedelta(days=ago)).isoformat()}T{h:02d}:{rng.randint(0, 59):02d}")
    stamps = sorted(stamps)
    rng.shuffle(stamps)
    for x, st in zip(lines, stamps):
        x["added"] = st
    rng.shuffle(lines)
    return lines


def build(seed):
    seed = int(seed)

    def R(tag):
        return random.Random(f"cartwheel-{tag}-{seed}")
    today = today_of(seed)
    rf = R("terms")
    facts = {"return_days": rf.choice([14, 21, 28, 45, 60]), "free_min": rf.choice([25, 35, 49, 59]),
             "refund_days": rf.choice([3, 5, 7, 10]), "credit_months": rf.choice([6, 9, 12, 18, 24])}
    products = _catalog(R("catalog"))
    addresses, profile = _addresses(R("addr"))
    payments = _payments(R("pay"))
    slots = _slots(R("slots"), today)
    orders, scen = _orders(R("orders"), seed, today, products, addresses, payments, facts["free_min"])
    ro = next(o for o in orders if o["id"] == scen["return"]["order_id"])
    assert returnable(ro, today.isoformat(), facts["return_days"]), "return scenario outside the window"
    cart = _cart(R("cart"), seed, today, products, {scen["return"]["product_id"], scen["cancel"]["product_id"]})
    rw = R("wish")
    in_cart = {x["product_id"] for x in cart}
    wishlist = rw.sample([p["id"] for p in products if p["id"] not in in_cart], rw.randint(3, 5))
    pending = seed % 2 == 1
    rp = R("privacy")
    privacy = dict(PRIVACY_DEFAULT) if pending else {k: (not v if rp.random() < 0.3 else v)
                                                     for k, v in PRIVACY_DEFAULT.items()}
    return {"seed": seed, "today": today.isoformat(), "now": f"{today.isoformat()}T09:00", "profile": profile,
            "facts": facts, "products": products, "addresses": addresses, "payments": payments, "slots": slots,
            "orders": orders, "scenarios": scen, "cart": cart, "wishlist": wishlist,
            "onboarding": {"terms_accepted": not pending, "privacy_confirmed": not pending}, "privacy": privacy}


def terms_sections(facts):
    """The Terms of Service text (headings + paragraphs). The facts are the seeded numbers; the rest are fixed numbers
    that act as distractors (age 16, 48 hours, 6 days ahead, $500, 30 days' notice, 2 business days)."""
    f = facts
    return [
        ("1. About these terms", [
            f"These Terms of Service (version {TERMS_VERSION}) govern your use of the Cartwheel app and every order you "
            "place through it. By tapping Accept you agree to them. Please read them carefully; they include the rules "
            "for delivery, cancellations, returns and refunds."]),
        ("2. Your account", [
            "You must be at least 16 years old to create an account. Keep your sign-in details private; you are "
            "responsible for activity on your account.",
            "We may suspend accounts that break these terms or that we reasonably believe are being used for fraud."]),
        ("3. Orders and prices", [
            "Prices are shown in US dollars and include sales tax where it applies. An order is confirmed when you see "
            "its order number on the confirmation screen.",
            "If an item is priced incorrectly we will contact you before shipping it, and you may cancel at no cost."]),
        ("4. Delivery", [
            f"Delivery is free on orders of ${f['free_min']} or more. Smaller orders pay a delivery fee of "
            f"{money(DELIVERY_FEE)}. Delivery slots can be booked up to 6 days ahead, and a slot marked Full cannot be "
            "chosen.",
            "Someone must be available at the address during the slot you choose. If nobody is there, the courier will "
            "try once more on the next working day."]),
        ("5. Cancelling an order", [
            "You can cancel an order free of charge while its status is Processing. Once an order has shipped it can no "
            "longer be cancelled, but you can return it after delivery."]),
        ("6. Returns", [
            f"You can return most items within {f['return_days']} days of delivery. Start a return from the order's "
            "page in Orders, choose the item, the quantity and a reason, then hand the parcel to the courier.",
            "Please report items that arrive damaged within 48 hours of delivery so we can investigate with the "
            "courier. Opened personal-care products cannot be returned unless they are faulty."]),
        ("7. Refunds", [
            f"Approved refunds are paid to the original payment method within {f['refund_days']} business days of us "
            "receiving the item. If you prefer, we can pay the refund as Cartwheel credit instead."]),
        ("8. Cartwheel credit", [
            f"Cartwheel credit can be used on any order. Credit expires {f['credit_months']} months after it is issued "
            "and cannot be exchanged for cash."]),
        ("9. Reviews and content", [
            "Reviews must describe your own experience with the product. We remove reviews that contain personal data, "
            "offensive language or advertising."]),
        ("10. Privacy and cookies", [
            "We use strictly necessary cookies to run the app. Personalised ads, product recommendations, usage "
            "analytics and marketing emails are optional: you choose them on the Privacy choices screen and can change "
            "them at any time under Account."]),
        ("11. Acceptable use", [
            "Do not use Cartwheel to resell items in bulk, to scrape the catalogue, or to place orders on behalf of "
            "someone without their permission."]),
        ("12. Our liability", [
            "Nothing in these terms limits your rights as a consumer. Otherwise our total liability for any order is "
            "limited to the amount you paid for it, and never more than $500."]),
        ("13. Changes to these terms", [
            "We may update these terms. We will tell you at least 30 days before a change takes effect, and you will "
            "be asked to accept the new version the next time you open the app."]),
        ("14. Contact", [
            "Questions? Write to the Cartwheel help team from Account > Help. We reply within 2 business days."]),
    ]
