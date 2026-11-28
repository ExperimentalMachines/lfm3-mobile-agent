"""Wayfare world: everything the simulated travel app shows, generated deterministically from the reset seed.

Shared by simapps/travel/server.py (what the UI shows, what /state returns) and eval/pool/tasks_sim_travel.py (task
parameters and the exact expected state). Pure functions of the seed: no clock, no I/O.

Inventory
  flights(seed, o, d, day)  ~40 itineraries per route-day (6-9 nonstop, the rest 1-2 stops). Built-in distractors on every
                            route-day: a 1-stop that is cheaper than the cheapest nonstop, a 1-stop at exactly the
                            cheapest nonstop's price, a connecting flight that leaves before the earliest nonstop.
  hotels(seed)              60 hotels in 6 cities; two hotel names exist in two cities each.
  world(seed)               seeded bookings (two trips with flights + hotels, cancelled history), onboarding state,
                            the numbers in the Terms of Service.
"""
import math
import random
from datetime import date, timedelta
from functools import lru_cache

TODAY = date(2026, 12, 1)          # the app's own "today" (fixed, not the wall clock)
LAST_DAY = date(2027, 1, 31)       # last bookable day

CITIES = {  # code: (city, country, lat, lon)
    "LIS": ("Lisbon", "Portugal", 38.77, -9.13), "OPO": ("Porto", "Portugal", 41.24, -8.68),
    "OSL": ("Oslo", "Norway", 60.19, 11.10), "MAD": ("Madrid", "Spain", 40.49, -3.57),
    "VIE": ("Vienna", "Austria", 48.11, 16.57), "PRG": ("Prague", "Czechia", 50.10, 14.26),
    "DUB": ("Dublin", "Ireland", 53.42, -6.27), "ATH": ("Athens", "Greece", 37.94, 23.94),
}
CITY_CODE = {v[0]: k for k, v in CITIES.items()}
HUB_COORDS = {"FRA": (50.03, 8.57), "AMS": (52.31, 4.76), "CPH": (55.62, 12.65), "ZRH": (47.46, 8.55),
              "MUC": (48.35, 11.79), "BRU": (50.90, 4.48)}
HUBS = ["FRA", "AMS", "CPH", "ZRH", "MUC", "BRU", "MAD", "LIS", "VIE"]
AIRLINES = {"NV": "Nordvik Air", "TW": "Tagus Wings", "CR": "Corvina Air", "MB": "Meridian Blue",
            "HJ": "Halcyon Jet", "KS": "Kestrel Lines"}

CABINS = ["economy", "premium", "business"]
CABIN_LABEL = {"economy": "Economy", "premium": "Premium economy", "business": "Business"}
CABIN_MULT = {"economy": 1.0, "premium": 1.65, "business": 2.9}
FARES = ["saver", "standard", "flex"]
FARE_LABEL = {"saver": "Saver", "standard": "Standard", "flex": "Flex"}
FARE_ADD = {"economy": {"saver": 0, "standard": 28, "flex": 74},
            "premium": {"saver": 0, "standard": 38, "flex": 96},
            "business": {"saver": 0, "standard": 55, "flex": 160}}
CHANGE_FEE = {"saver": 60, "standard": 30, "flex": 0}   # per traveller, per change
SEAT_FEE = 12                                          # per chosen seat, Economy Saver only
LAYOUT = {"business": ([1, 2, 3], "ACDF"), "premium": ([5, 6, 7, 8], "ABCDEF"),
          "economy": ([r for r in range(10, 33) if r != 13], "ABCDEF")}
EXIT_ROWS = (15, 16)
WINDOWS = [("night", "Night", 0, 360), ("morning", "Morning", 360, 720), ("afternoon", "Afternoon", 720, 1080),
           ("evening", "Evening", 1080, 1440)]

HOTEL_CITIES = {"lis": "Lisbon", "opo": "Porto", "osl": "Oslo", "kyo": "Kyoto", "vie": "Vienna", "prg": "Prague"}
TRIP_CITIES = ["Lisbon", "Porto", "Oslo", "Vienna", "Prague"]   # have both an airport and hotels
DISTRICTS = {
    "Lisbon": ["Alfama", "Baixa", "Chiado", "Belem", "Principe Real", "Avenidas Novas", "Graca"],
    "Porto": ["Ribeira", "Bonfim", "Cedofeita", "Boavista", "Foz do Douro", "Baixa", "Miragaia"],
    "Oslo": ["Grunerlokka", "Frogner", "Sentrum", "Bjorvika", "Majorstuen", "Gamle Oslo", "Tjuvholmen"],
    "Kyoto": ["Gion", "Higashiyama", "Nakagyo", "Shimogyo", "Arashiyama", "Kita", "Okazaki"],
    "Vienna": ["Innere Stadt", "Leopoldstadt", "Mariahilf", "Neubau", "Wieden", "Josefstadt", "Landstrasse"],
    "Prague": ["Stare Mesto", "Mala Strana", "Vinohrady", "Zizkov", "Nove Mesto", "Karlin", "Holesovice"],
}
NAMES = {
    "Lisbon": ["Casa Azulejo", "Hotel Tejo Alto", "Miradouro Suites", "Rua Nova Rooms", "Hotel Sete Colinas",
               "Lumen Lisboa", "Patio das Laranjas", "The Tram Stop", "Hotel Alfaiate", "Quinta do Largo",
               "Casa Pombal", "Varanda Guesthouse"],
    "Porto": ["Douro Steps Hotel", "Casa da Ribeira", "Hotel Granito", "Ponte Nova Suites", "Azul Porto Rooms",
              "The Cork House", "Hotel Vinhateiro", "Torre Clerigos Inn", "Casa Bolhao", "Hotel Miragaia",
              "Rabelo Lodge", "Cais Velho Hotel"],
    "Oslo": ["Fjordlys Hotel", "The Akerbrygge Rooms", "Hotel Nordlys", "Granlund Suites", "Bjork Hotel",
             "The Ferry House", "Hotel Isbre", "Holmen Lodge", "Kvartal Hotel", "Hotel Tidevann",
             "Furu Guesthouse", "Skansen Rooms"],
    "Kyoto": ["Kamo River Lodge", "Machiya Hanare", "Hotel Sanjo Gate", "Momiji Stay", "Yasaka Terrace",
              "Kiyomizu Garden Inn", "Nishiki Rooms", "Hotel Tsuki", "Bamboo Path Inn", "Kitayama Lodge",
              "Pontocho House", "Shijo Crossing Hotel"],
    "Vienna": ["Hotel Ringstrasse 9", "Palais Lindner", "The Coffeehouse Rooms", "Hotel Donaublick", "Haus Mozartgasse",
               "Naschmarkt Suites", "Hotel Belvedere Hof", "Prater Lodge", "Hotel Spittelberg", "Graben Residence",
               "Hotel Kahlenberg", "Wiener Werkstatt Hotel"],
    "Prague": ["Hotel Vltava Bend", "Charles Arch Rooms", "U Zlate Hvezdy", "Hotel Petrin", "Vinohrady Loft Hotel",
               "Castle Steps Inn", "Hotel Kampa Mill", "Old Clock Suites", "Hotel Lucerna Court", "Zizkov Tower Rooms",
               "Hotel Letna", "Karlin Yard Hotel"],
}
TWIN_NAMES = ["Harbor Lantern", "Cedar Court", "Juniper House", "Hotel Halden", "The Wren", "Blue Ladder Inn"]
AMENITIES = [("breakfast", "Free breakfast"), ("pool", "Pool"), ("parking", "Free parking"), ("gym", "Gym"),
             ("spa", "Spa"), ("pets", "Pets allowed")]
AMENITY_P = {"breakfast": 0.45, "pool": 0.3, "parking": 0.4, "gym": 0.4, "spa": 0.25, "pets": 0.3}
ROOM_TYPES = [("std", "Standard Double", "1 double bed", 2, 1.0), ("twin", "Twin Room", "2 single beds", 2, 1.06),
              ("sup", "Superior Double", "1 queen bed", 2, 1.27), ("dlx", "Deluxe King", "1 king bed", 2, 1.52),
              ("jrs", "Junior Suite", "1 king bed + sofa bed", 3, 2.05),
              ("fam", "Family Room", "1 double + 2 single beds", 4, 1.85)]
STAR_PRICE = {2: (48, 78), 3: (70, 118), 4: (105, 185), 5: (175, 320)}

PRIVACY = [  # key, label, description, default
    ("share_partners", "Share trip data with partners",
     "Lets airlines, hotels and insurance partners use your itineraries for their own offers.", False),
    ("personalised_offers", "Personalised offers",
     "Uses your searches to rank deals and show destinations you may like.", True),
    ("usage_analytics", "Usage analytics", "Sends anonymous app usage statistics to help us fix problems.", True),
    ("price_alerts", "Price-drop emails", "Emails you when a route you searched gets cheaper.", False),
]
PRIVACY_DEFAULT = {k: v for k, _, _, v in PRIVACY}

FIRSTS = ["Mara", "Leo", "Ines", "Tobias", "Aiko", "Jonas", "Clara", "Mateus", "Elif", "Ruben", "Nadia", "Oskar",
          "Lena", "Hugo", "Sana", "Pavel", "Greta", "Tiago", "Yara", "Emil"]
LASTS = ["Quint", "Varga", "Holm", "Serrano", "Okoro", "Lindqvist", "Brandao", "Mikkelsen", "Novak", "Duval",
         "Hartmann", "Sato", "Castell", "Ferreira", "Bauer", "Kowalczyk", "Strand", "Moreau", "Ilic", "Pereira"]

REF_ALPH = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


# ------------------------------------------------------------------ small helpers
def iso(d):
    return d.isoformat()


def day_add(day, n):
    return iso(date.fromisoformat(day) + timedelta(days=n))


def hhmm(m):
    return f"{(m // 60) % 24:02d}:{m % 60:02d}"


def ref_code(seed, kind, bid):
    rng = random.Random(f"{seed}|ref|{kind}|{bid}")
    return "".join(rng.choice(REF_ALPH) for _ in range(6))


def _coord(code):
    return CITIES[code][2:] if code in CITIES else HUB_COORDS[code]


def km(a, b):
    (la1, lo1), (la2, lo2) = _coord(a), _coord(b)
    p1, p2 = math.radians(la1), math.radians(la2)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lo2 - lo1) / 2) ** 2
    return int(2 * 6371 * math.asin(math.sqrt(h)))


def _leg_min(a, b):
    return 35 + km(a, b) // 12


def _r5(x):
    return int(5 * round(x / 5))


# ------------------------------------------------------------------ flights
@lru_cache(maxsize=512)
def route_airlines(seed, o, d):
    rng = random.Random(f"{seed}|al|{'-'.join(sorted((o, d)))}")
    return tuple(sorted(rng.sample(sorted(AIRLINES), rng.randint(4, 5))))


@lru_cache(maxsize=8192)
def flights(seed, o, d, day):
    """All itineraries o -> d leaving on `day` (ISO), as a tuple of dicts; a flight's position is its `idx`.
    Callers must not mutate the returned dicts (cached)."""
    if o == d or o not in CITIES or d not in CITIES:
        return ()
    dd = date.fromisoformat(day)
    if dd < TODAY or dd > LAST_DAY:
        return ()
    rng = random.Random(f"{seed}|fl|{o}|{d}|{day}")
    als = route_airlines(seed, o, d)
    dist = km(o, d)
    base_price = 45 + dist * 0.055
    n_non, n_two = rng.randint(6, 9), rng.randint(6, 8)
    n_one = rng.randint(38, 42) - n_non - n_two
    slots = list(range(330, 1381, 5))                                   # 05:30 .. 23:00
    non_dep = rng.sample([s for s in slots if s >= 390], n_non)        # nonstops from 06:30
    early = rng.choice([s for s in slots if s <= min(non_dep) - 10])   # a 1-stop leaves before every nonstop
    con_dep = [early] + rng.sample([s for s in slots if s not in non_dep and s != early], n_one + n_two - 1)
    hubs = [h for h in HUBS if h not in (o, d)]
    near = [h for h in hubs if km(o, h) + km(h, d) <= 1.5 * dist + 500]
    if len(near) < 2:
        near = hubs
    out, used = [], set()
    for k in range(n_non + n_one + n_two):
        stops = 0 if k < n_non else (1 if k < n_non + n_one else 2)
        dep = non_dep[k] if stops == 0 else con_dep[k - n_non]
        al = rng.choice(als)
        while True:
            no = f"{al} {rng.randint(101, 1989)}"
            if no not in used:
                used.add(no)
                break
        if stops == 0:
            via, dur = [], _r5(_leg_min(o, d) + rng.randint(-8, 14))
            price = base_price * rng.uniform(1.0, 1.7)
        elif stops == 1:
            h = rng.choice(near)
            via, dur = [h], _r5(_leg_min(o, h) + _leg_min(h, d) + rng.randrange(45, 335, 5))
            price = base_price * rng.uniform(0.72, 1.35)
        else:
            h1, h2 = rng.sample(near, 2)
            via = [h1, h2]
            dur = _r5(_leg_min(o, h1) + _leg_min(h1, h2) + _leg_min(h2, d) + rng.randrange(45, 245, 5)
                      + rng.randrange(45, 245, 5))
            price = base_price * rng.uniform(0.62, 1.15)
        out.append({"stops": stops, "via": via, "dep": dep, "dur": dur, "airline": al, "no": no,
                    "price": int(round(price))})
    seen = set()  # nonstop prices are all different, so "the cheapest nonstop" is unique
    for f in sorted((f for f in out if f["stops"] == 0), key=lambda f: f["price"]):
        while f["price"] in seen:
            f["price"] += 1
        seen.add(f["price"])
    nmin = min(seen)
    twin, cheaper = rng.sample([f for f in out if f["stops"] == 1], 2)
    twin["price"] = nmin                                  # same price as the cheapest nonstop, one stop
    cheaper["price"] = nmin - rng.randint(9, 40)          # cheaper than every nonstop, one stop
    rng.shuffle(out)
    res = []
    for i, f in enumerate(out):
        f.update(id=f"{o}{d}{day.replace('-', '')}{i:02d}", o=o, d=d, date=day, idx=i, arr=f["dep"] + f["dur"],
                 score=f["price"] + f["dur"] * 0.45 + f["stops"] * 35 + (i % 7) * 3)
        res.append(f)
    return tuple(res)


def get_flight(seed, fid):
    if not isinstance(fid, str) or len(fid) != 16 or not fid[6:].isdigit():
        return None
    o, d, ymd, idx = fid[:3], fid[3:6], fid[6:14], int(fid[14:])
    try:
        fl = flights(seed, o, d, f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:]}")
    except ValueError:
        return None
    return fl[idx] if idx < len(fl) else None


def fare_price(f, cabin, fare):
    return int(round(f["price"] * CABIN_MULT[cabin])) + FARE_ADD[cabin][fare]


def seat_fee(cabin, fare):
    return SEAT_FEE if (cabin == "economy" and fare == "saver") else 0


def seat_codes(cabin):
    rows, letters = LAYOUT[cabin]
    return [f"{r}{c}" for r in rows for c in letters]


def seat_cabin(code):
    for cab in CABINS:
        if code in seat_codes(cab):
            return cab
    return None


def seat_kind(code):
    c = code[-1]
    return "window" if c in "AF" else ("aisle" if c in "CD" else "middle")


@lru_cache(maxsize=8192)
def base_taken(seed, fid):
    """Seats other travellers hold on this flight (the user's own bookings come on top)."""
    rng = random.Random(f"{seed}|seat|{fid}")
    p = {"business": 0.45, "premium": 0.5, "economy": 0.55}
    return frozenset(s for cab in CABINS for s in seat_codes(cab) if rng.random() < p[cab])


def user_taken(records, fid, exclude_id=None):
    """Seats the user's own confirmed flight bookings (state records) hold on flight fid."""
    out = set()
    for b in records:
        if b["status"] != "confirmed" or b["id"] == exclude_id:
            continue
        for lg in b["legs"]:
            if lg["flight"] == fid:
                out |= {s for s in lg["seats"] if s}
    return out


def carry_seats(seed, new_fid, seats, other_taken):
    """Seats kept when a flight is changed: the same seat if it is free on the new flight, otherwise none."""
    taken = base_taken(seed, new_fid) | set(other_taken)
    return [s if (s and s not in taken) else None for s in seats]


def norm_name(first, last):
    return " ".join(f"{first} {last}".split()).upper()


def flight_record(seed, b):
    """State record of a flight booking from its stored fields
    b = {id, status, cabin, adults, passengers [NAME], legs [{flight, fare, seats}], change_fees}."""
    legs, total = [], 0
    for lg in b["legs"]:
        f = get_flight(seed, lg["flight"])
        total += fare_price(f, b["cabin"], lg["fare"]) * b["adults"]
        total += seat_fee(b["cabin"], lg["fare"]) * sum(1 for s in lg["seats"] if s)
        legs.append({"flight": f["id"], "date": f["date"], "from": f["o"], "to": f["d"], "flight_no": f["no"],
                     "airline": f["airline"], "dep": hhmm(f["dep"]), "stops": f["stops"], "fare": lg["fare"],
                     "seats": list(lg["seats"])})
    total += b["change_fees"]
    return {"id": b["id"], "ref": ref_code(seed, "F", b["id"]), "status": b["status"],
            "trip": "round_trip" if len(legs) == 2 else "one_way", "cabin": b["cabin"], "adults": b["adults"],
            "passengers": list(b["passengers"]), "legs": legs, "change_fees": b["change_fees"], "total": total}


def flight_min(rec):
    """Stored fields of a flight booking, back from its state record."""
    return {"id": rec["id"], "status": rec["status"], "cabin": rec["cabin"], "adults": rec["adults"],
            "passengers": list(rec["passengers"]), "change_fees": rec["change_fees"],
            "legs": [{"flight": lg["flight"], "fare": lg["fare"], "seats": list(lg["seats"])} for lg in rec["legs"]]}


# ------------------------------------------------------------------ hotels
def _hotel(rng, hid, name, city):
    stars = rng.choice([2, 3, 3, 4, 4, 4, 5, 5])
    rating = round(min(9.8, rng.uniform(5.9, 8.7) + (stars - 3) * 0.35), 1)
    if rating in (6.0, 7.0, 8.0, 9.0):
        rating = round(rating + 0.1, 1)
    base = rng.randint(*STAR_PRICE[stars])
    extra = rng.sample(ROOM_TYPES[1:], rng.randint(2, 3))
    rooms = []
    for code, rname, beds, maxg, mult in [ROOM_TYPES[0]] + sorted(extra, key=ROOM_TYPES.index):
        rooms.append({"code": code, "name": rname, "beds": beds, "max": maxg, "price": int(round(base * mult))})
    return {"id": hid, "name": name, "city": city, "district": rng.choice(DISTRICTS[city]), "stars": stars,
            "rating": rating, "reviews": rng.randint(40, 4200),
            "amenities": [a for a, _ in AMENITIES if rng.random() < AMENITY_P[a]], "rooms": rooms}


def _build_hotels(seed, twins):
    """twins: city -> list of names that must appear there."""
    out = []
    for cc, city in HOTEL_CITIES.items():
        rng = random.Random(f"{seed}|hotels|{city}")
        names = list(twins.get(city, [])) + rng.sample(NAMES[city], 10 - len(twins.get(city, [])))
        rng.shuffle(names)
        for i, nm in enumerate(names):
            out.append(_hotel(random.Random(f"{seed}|hotel|{city}|{nm}"), f"{cc}-{i + 1:02d}", nm, city))
    return out


def hotels(seed):
    return world(seed)["hotels"]


def get_hotel(seed, hid):
    return world(seed)["hotel_by_id"].get(hid)


def get_room(h, code):
    return next((r for r in h["rooms"] if r["code"] == code), None)


def room_fits(r, adults, rooms):
    return rooms <= adults <= rooms * r["max"]


def hotel_record(seed, b):
    """State record of a hotel booking; b = {id, status, hotel, room, checkin, nights, rooms, adults, guest}."""
    h = get_hotel(seed, b["hotel"])
    r = get_room(h, b["room"])
    return {"id": b["id"], "ref": ref_code(seed, "H", b["id"]), "status": b["status"], "hotel": h["id"],
            "hotel_name": h["name"], "city": h["city"], "room": r["code"], "room_name": r["name"],
            "checkin": b["checkin"], "checkout": day_add(b["checkin"], b["nights"]), "nights": b["nights"],
            "rooms": b["rooms"], "adults": b["adults"], "guest": b["guest"], "total": r["price"] * b["nights"] * b["rooms"]}


def hotel_min(rec):
    return {k: rec[k] for k in ("id", "status", "hotel", "room", "checkin", "nights", "rooms", "adults", "guest")}


# ------------------------------------------------------------------ terms of service
TERMS_CHOICES = {"flight_free_cancel_h": [24, 36, 48, 72], "hotel_free_cancel_d": [1, 2, 3, 5],
                 "refund_days": [7, 10, 14], "checkin_close_min": [40, 45, 60], "name_fix_h": [2, 3, 6, 12],
                 "retention_months": [13, 18, 26], "min_age": [16, 18]}


def terms_numbers(seed):
    rng = random.Random(f"{seed}|terms")
    return {k: rng.choice(v) for k, v in TERMS_CHOICES.items()}


def terms_sections(seed):
    n = terms_numbers(seed)
    return [
        ("1. About these terms",
         ["These Terms of Service (the \"Terms\") apply to every search, booking and change you make with Wayfare, "
          "whether in the app or on the web. Wayfare is a booking agent: the airline or hotel that provides your "
          "flight or stay is the supplier, and its own conditions of carriage or house rules also apply.",
          "By tapping Accept you confirm that you have read these Terms and that you are allowed to enter into a "
          f"contract. You must be at least {n['min_age']} years old to create bookings."]),
        ("2. Searching and prices",
         ["Prices are shown in euros and include taxes and airport charges known at the time of the search. "
          "A price is only guaranteed once your booking is confirmed and you have received a booking reference.",
          "Results are ranked by our recommendation score unless you choose another sort order. The score combines "
          "price, travel time and number of stops; suppliers cannot pay to change it."]),
        ("3. Making a booking",
         ["You are responsible for entering every traveller's name exactly as it appears in the travel document "
          f"they will use. Spelling mistakes in a name can be corrected free of charge up to {n['name_fix_h']} hours "
          "after booking; after that a correction counts as a change.",
          "A booking is confirmed when the app shows a booking reference. If a payment fails, no booking is made."]),
        ("4. Fares",
         ["Saver fares include one personal item and a cabin bag. Standard fares add one checked bag of 23 kg. "
          "Flex fares add a second checked bag and can be changed without a change fee.",
          f"Seat selection costs {SEAT_FEE} euros per seat on Economy Saver fares and is free on all other fares."]),
        ("5. Cancelling a flight",
         [f"You can cancel a flight booking free of charge up to {n['flight_free_cancel_h']} hours before the "
          "scheduled departure of its first flight. After that, Saver fares are not refundable, Standard fares are "
          "refunded at 50 percent and Flex fares are refunded in full.",
          f"Refunds are paid to the original payment method within {n['refund_days']} days of the cancellation."]),
        ("6. Changing a flight",
         ["You can move a flight to another date on the same route in Trips. A change fee applies per traveller: "
          f"{CHANGE_FEE['saver']} euros on Saver fares, {CHANGE_FEE['standard']} euros on Standard fares and none on "
          "Flex fares. If the new flight costs more, you pay the difference; if it costs less, the difference is not "
          "refunded on Saver fares.",
          "Your seat is kept if the same seat is free on the new flight. Otherwise a seat is assigned at check-in."]),
        ("7. Hotel stays",
         [f"Hotel bookings can be cancelled free of charge up to {n['hotel_free_cancel_d']} days before check-in. "
          "Later cancellations and no-shows are charged one night per room.",
          "Check-in and check-out times are set by each hotel. Extra guests or rooms must be booked in advance."]),
        ("8. Check-in and travel documents",
         [f"Online check-in for flights opens 48 hours before departure and closes {n['checkin_close_min']} minutes "
          "before departure. You must hold a valid passport or identity card and any visa your trip requires.",
          "Wayfare is not responsible if a supplier refuses travel because of missing or invalid documents."]),
        ("9. Disruptions",
         ["If an airline cancels or reschedules a flight, we tell you in Trips and by email and help you choose "
          "between a refund and an alternative flight. Compensation rules depend on the airline and the route.",
          "Weather, strikes and air traffic control restrictions are outside our control."]),
        ("10. Your account and data",
         ["We store your bookings, traveller names and the privacy choices you make when you first open the app. "
          "You can change those choices at any time under Menu, Privacy choices.",
          f"Search history is kept for {n['retention_months']} months and then deleted. Booking records are kept "
          "for as long as tax law requires."]),
        ("11. Acceptable use",
         ["Do not use automated tools to make bookings you do not intend to use, and do not resell bookings. "
          "We may cancel bookings made in breach of these Terms after telling you why."]),
        ("12. Liability",
         ["Our liability for a booking is limited to the amount you paid for it, except where the law does not allow "
          "such a limit. Suppliers are liable for the flights and stays they provide."]),
        ("13. Changes to these Terms",
         ["We may update these Terms. The version you accepted applies to bookings you made under it. We will ask "
          "you to accept a new version before your next booking if anything important changes."]),
        ("14. Contact and complaints",
         ["Write to us from Menu, Help. We answer within five working days. If you are not satisfied, you can refer "
          "a complaint to the consumer dispute body of your country of residence."]),
    ]


# ------------------------------------------------------------------ the seeded world
def onboarding_pending(seed):
    return random.Random(f"{seed}|onboarding").random() < 0.5


def _pick_nonstop(rng, seed, o, d, day):
    return rng.choice([f for f in flights(seed, o, d, day) if f["stops"] == 0])


def _free_seat(rng, seed, fid, cabin="economy"):
    taken = base_taken(seed, fid)
    return rng.choice([s for s in seat_codes(cabin) if s not in taken])


@lru_cache(maxsize=256)
def world(seed):
    rng = random.Random(f"{seed}|world")
    B, D = rng.sample(TRIP_CITIES, 2)
    A1 = rng.choice([c for c in CITIES if c != CITY_CODE[B]])
    A2 = rng.choice([c for c in CITIES if c != CITY_CODE[D]])
    d1 = iso(TODAY + timedelta(days=rng.randint(7, 19)))     # Dec 8 .. Dec 20
    n1 = rng.randint(2, 4)
    d2 = iso(TODAY + timedelta(days=rng.randint(27, 44)))    # Dec 28 .. Jan 14
    n2 = rng.randint(2, 4)
    t1, t2 = rng.sample(TWIN_NAMES, 2)
    others = [c for c in HOTEL_CITIES.values() if c not in (B, D)]
    c3, c4 = rng.sample(others, 2)
    twins = {B: [t1], D: [t1]}
    twins.setdefault(c3, []).append(t2)
    twins.setdefault(c4, []).append(t2)
    hl = _build_hotels(seed, twins)
    by_id = {h["id"]: h for h in hl}
    user = norm_name(rng.choice(FIRSTS), rng.choice(LASTS))

    f1 = _pick_nonstop(rng, seed, A1, CITY_CODE[B], d1)
    f2 = _pick_nonstop(rng, seed, CITY_CODE[B], A1, day_add(d1, n1))
    f3 = _pick_nonstop(rng, seed, A2, CITY_CODE[D], d2)
    x1, x2 = rng.sample(sorted(c for c in CITIES if c not in (A1, CITY_CODE[B])), 2)
    f4 = rng.choice(flights(seed, x1, x2, iso(TODAY + timedelta(days=rng.randint(10, 40)))))
    fb = []
    for i, (f, st) in enumerate([(f1, "confirmed"), (f2, "confirmed"), (f3, "confirmed"), (f4, "cancelled")]):
        fare = rng.choice(FARES)
        fb.append({"id": i + 1, "status": st, "cabin": "economy", "adults": 1, "passengers": [user], "change_fees": 0,
                   "legs": [{"flight": f["id"], "fare": fare, "seats": [_free_seat(rng, seed, f["id"])]}]})

    def twin_in(city, name):
        return next(h for h in hl if h["city"] == city and h["name"] == name)

    hb = []
    k = rng.choice([h for h in hl if h["city"] == "Kyoto"])
    for i, (h, ci, n, st) in enumerate([(twin_in(B, t1), d1, n1, "confirmed"), (twin_in(D, t1), d2, n2, "confirmed"),
                                        (k, iso(TODAY + timedelta(days=rng.randint(20, 50))), 3, "cancelled")]):
        room = rng.choice([r for r in h["rooms"] if r["max"] >= 2])
        hb.append({"id": i + 1, "status": st, "hotel": h["id"], "room": room["code"], "checkin": ci, "nights": n,
                   "rooms": 1, "adults": 2, "guest": user})

    pending = onboarding_pending(seed)
    prng = random.Random(f"{seed}|privacy")
    privacy = dict(PRIVACY_DEFAULT) if pending else {k: prng.random() < 0.5 for k, _, _, _ in PRIVACY}
    return {"seed": seed, "user": user, "hotels": hl, "hotel_by_id": by_id,
            "trips": {"B": B, "D": D, "A1": A1, "A2": A2, "d1": d1, "n1": n1, "d2": d2, "n2": n2, "twin": t1,
                      "twin2": t2, "twin2_cities": [c3, c4]},
            "flight_bookings": fb, "hotel_bookings": hb,
            "onboarding": {"terms_accepted": not pending, "privacy": privacy},
            "terms": terms_numbers(seed)}


def initial_state(seed):
    """The /state right after POST /reset {seed} (used by tests; the server builds the same from its database)."""
    w = world(seed)
    return {"onboarding": {"terms_accepted": w["onboarding"]["terms_accepted"],
                           "privacy": dict(w["onboarding"]["privacy"])},
            "flight_bookings": [flight_record(seed, b) for b in w["flight_bookings"]],
            "hotel_bookings": [hotel_record(seed, b) for b in w["hotel_bookings"]]}
