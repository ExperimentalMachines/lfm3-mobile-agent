"""Round 15 WEB tasks: real websites in mobile Chrome, checked from the URLs Chrome records in its History database.

Overnight plan (docs/preregistrations/round-15-verified-own-rollouts.md, 2026-11-29 21:55 Asia/Manila entry): web tasks on
real sites so the agent meets unfamiliar layouts and long flows. Every checker reads Chrome's History (tasks.chrome_urls)
and requires the exact task values (query, filter, sort, dates, route) in a URL the real mobile UI produces; the URL
shapes below were read from Chrome's History after doing each task by hand on emulator-5570 (Chrome 109, 2026-11-29).

Sites (fixed split):
  train:        amazon.com, booking.com, m.youtube.com, en.wikipedia.org, google.com/maps, github.com, imdb.com,
                duckduckgo.com, bbc.com, google.com/travel/flights
  heldout_web:  kayak.com, openstreetmap.org   (evaluation only)
  dropped:      stackoverflow.com and vimeo.com (Cloudflare "Incorrect device time" wall: every reset restores the
                snapshot clock, ~1.2 days behind; Vimeo loaded at first, then walled every scripted visit in
                validation; VimeoSort is kept below, unregistered, for when the clock is fixed),
                ebay.com (Akamai block page "Something went wrong on our end" on every load)
No task logs in, buys, posts or writes to any account. Nothing here comes from AndroidWorld, AndroidLab or MobileWorld.

Web tasks change no recorded device state: WEB_SPEC gives every template an empty `touches` set, so the exact-change
layer (tasks.full_check) requires the rest of the device to be unchanged.
"""
import base64
import datetime
import math
import re
import shlex
import time
import types
import unicodedata
import urllib.parse

from tasks import T, chrome_urls

URL_WAIT = 20.0  # seconds chrome_urls polls History for a matching URL (validate_web.py may lower it)


# ---------------------------------------------------------------- URL helpers
TRACKING = re.compile(r"^(utm_.*|gclid|fbclid|ref|ref_|tag|sid|session.*|crid|sprefix|qid|ds|xpid|label|aid|g_ep|"
                      r"edgeauth|ucs|efdco|search_pageview_id|ac_.*|src.*|sb.*|_ga|_gl|chal_t|force_referer)$", re.I)


def unorm(s):
    """Lower-case, strip accents, punctuation -> space."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s.lower())).strip()


def toks(s):
    return unorm(s).split()


def parse(u):
    """Normalised URL: host without www./m./mobile. (and en.m. -> en.), unquoted path, query params minus tracking ones."""
    s = urllib.parse.urlsplit((u or "").strip())
    host = (s.hostname or "").lower().rstrip(".")
    while re.match(r"^(www\d?|m|mobile)\.", host):
        host = host.split(".", 1)[1]
    host = host.replace(".m.", ".")
    q = {k: v for k, v in urllib.parse.parse_qs(s.query, keep_blank_values=True).items() if not TRACKING.match(k)}
    return types.SimpleNamespace(host=host, path=urllib.parse.unquote(s.path), rawpath=s.path, q=q,
                                 frag=urllib.parse.unquote(s.fragment), raw=u)


def qv(pu, key):
    return (pu.q.get(key) or [""])[0]


def on(host, *domains):
    return any(host == d or host.endswith("." + d) for d in domains)


def is_google(host):
    return re.match(r"^(.+\.)?google\.(com|co\.[a-z]{2}|com\.[a-z]{2}|[a-z]{2})$", host) is not None


def title_eq(a, b):
    a = urllib.parse.unquote(a or "").replace("_", " ").strip()
    return a.casefold() == (b or "").replace("_", " ").strip().casefold()


def net_ready(d, timeout=90.0):
    """After Dev.restore() the emulator's network comes up ~20 s late (measured 2026-11-29); a navigation before that
    shows Chrome's offline page, which History does not record."""
    t0 = time.time()
    for probe in ("ping -c 1 -W 1 8.8.8.8", "ping -c 1 -W 2 www.google.com"):  # link first (no DNS hang), then DNS
        while d.sh(f"{probe} >/dev/null 2>&1 && echo up", timeout=20).strip() != "up":
            if time.time() - t0 > timeout:
                raise RuntimeError(f"{d.serial}: no network {timeout:.0f} s after reset")
            time.sleep(0.5)


def visit(d, url, wait=8.0):
    """Scripted navigation for validation (the agent uses the UI). Chrome records the URL even when it hands the
    link to an app (google.com/maps opens the Maps app this way)."""
    d.sh(f"am start -a android.intent.action.VIEW -d {shlex.quote(url)} com.android.chrome")
    time.sleep(wait)


def history_titles(d):
    """{url: title} of Chrome's History (copy of the locked live file, as tasks.chrome_urls does)."""
    out = d.su("cp /data/data/com.android.chrome/app_chrome/Default/History /data/local/tmp/h2.db && "
               "sqlite3 -separator '~#~' /data/local/tmp/h2.db 'select url,title from urls'")
    return dict(ln.split("~#~", 1) for ln in out.splitlines() if "~#~" in ln)


# ---- protobuf (YouTube `sp`, Google Flights `tfs`): base64 -> fields, enough for varints and length-delimited fields
def _varint(b, i):
    v = s = 0
    while True:
        x = b[i]
        i += 1
        v |= (x & 0x7F) << s
        s += 7
        if x < 0x80:
            return v, i


def pb_fields(b):
    out, i = [], 0
    while i < len(b):
        key, i = _varint(b, i)
        f, wt = key >> 3, key & 7
        if wt == 0:
            v, i = _varint(b, i)
        elif wt == 2:
            n, i = _varint(b, i)
            v = b[i:i + n]
            i += n
        elif wt == 1:
            v, i = b[i:i + 8], i + 8
        elif wt == 5:
            v, i = b[i:i + 4], i + 4
        else:
            raise ValueError(f"wire type {wt}")
        if i > len(b):
            raise ValueError("truncated")
        out.append((f, v))
    return out


def b64(s):
    s = (s or "").strip()
    for _ in range(3):  # the UI double-encodes (sp=EgIIAw%253D%253D)
        if "%" in s:
            s = urllib.parse.unquote(s)
    s = s.replace("-", "+").replace("_", "/").replace(" ", "+")
    return base64.b64decode(s + "=" * (-len(s) % 4))


def _pb_varint_enc(v):
    out = bytearray()
    while True:
        x = v & 0x7F
        v >>= 7
        out.append(x | (0x80 if v else 0))
        if not v:
            return bytes(out)


def pb_enc(fields):
    """[(field, int | bytes | str | list-of-fields)] -> bytes."""
    out = b""
    for f, v in fields:
        if isinstance(v, list):
            v = pb_enc(v)
        if isinstance(v, str):
            v = v.encode()
        if isinstance(v, int):
            out += _pb_varint_enc(f << 3) + _pb_varint_enc(v)
        else:
            out += _pb_varint_enc(f << 3 | 2) + _pb_varint_enc(len(v)) + v
    return out


def km(a, b):
    (la1, lo1), (la2, lo2) = a, b
    x = math.radians(lo2 - lo1) * math.cos(math.radians((la1 + la2) / 2))
    return 6371.0 * math.hypot(x, math.radians(la2 - la1))


def future_dates(rng, nights=(1, 5), lo=14, hi=60):
    """Check-in 2-8 weeks after the host's today (the device clock is the snapshot's, ~1 day behind)."""
    d1 = datetime.date.today() + datetime.timedelta(days=rng.randint(lo, hi))
    return d1, d1 + datetime.timedelta(days=rng.randint(*nights))


def nice(d):
    return f"{d:%B} {d.day}, {d.year}"


def iso(d):
    return d.isoformat() if isinstance(d, datetime.date) else d


# ---------------------------------------------------------------- base class
class WebT(T):
    """A web task: `match(pu, p)` decides one recorded URL; `pos_url` / `neg_urls` give scripted end states."""
    app, apps, site, max_steps = "Chrome", ("Chrome",), "", 25

    def setup(self, d, p, rng):
        net_ready(d)

    def match(self, pu, p) -> bool:
        raise NotImplementedError

    def pos_url(self, p) -> str:
        raise NotImplementedError

    def neg_urls(self, p) -> list:
        return []

    def hit(self, urls, p):
        for u in urls:
            try:
                if self.match(parse(u), p):
                    return u
            except (ValueError, KeyError, IndexError, TypeError):
                continue
        return None

    def check(self, d, p, answer):
        urls = chrome_urls(d, wait=URL_WAIT, want=lambda us: self.hit(us, p) is not None)
        h = self.hit(urls, p)
        info = f"urls={[u[:140] for u in urls[-4:]]}"
        if h:
            info = f"hit={h[:200]} title={history_titles(d).get(h, '')[:80]!r}"
        return h is not None, info

    def positive(self, d, p):
        visit(d, self.pos_url(p))

    def negatives(self, d, p):
        return [("untouched", lambda: None)] + [(lab, (lambda u=u: visit(d, u))) for lab, u in self.neg_urls(p)]


def partial(q):
    """A query cut short (what an agent leaves when it stops typing early)."""
    w = q.split()
    return " ".join(w[:-1]) if len(w) > 1 else q[:max(3, len(q) // 2)]


def gsearch(q):
    return "https://www.google.com/search?q=" + urllib.parse.quote_plus(q)


# ================================================================ Amazon (train)
AMAZON_Q = ["usb c cable", "yoga mat", "water bottle", "desk lamp", "wireless mouse", "phone tripod", "coffee grinder",
            "hiking backpack", "bluetooth speaker", "notebook planner", "running socks", "kitchen scale"]
AMAZON_SORT = {"Price: Low to High": "price-asc-rank", "Price: High to Low": "price-desc-rank",
               "Avg. Customer Review": "review-rank", "Newest Arrivals": "date-desc-rank"}


def amazon_search(pu, query):
    return on(pu.host, "amazon.com") and (pu.path.rstrip("/") == "/s" or pu.path.startswith("/gp/aw/s")) and \
        toks(qv(pu, "k")) == toks(query)


def amazon_url(query, sort=None, rating=False):
    u = "https://www.amazon.com/s?k=" + urllib.parse.quote_plus(query)
    if rating:
        u += "&rh=p_72%3A1248957011"
    return u + (f"&s={sort}" if sort else "")


def amazon_rating(pu):  # "4 Stars & Up" (rh=p_72:<id>; the id is per department)
    return any(part.startswith("p_72:") for part in qv(pu, "rh").split(","))


class AmazonSort(WebT):
    name, site = "web_amazon_search_sort", "amazon.com"

    def gen(self, rng):
        return {"query": rng.choice(AMAZON_Q), "sort": rng.choice(sorted(AMAZON_SORT))}

    def goal(self, p):
        return f"In Chrome, search amazon.com for \"{p['query']}\" and sort the results by \"{p['sort']}\"."

    def match(self, pu, p):
        return amazon_search(pu, p["query"]) and qv(pu, "s") == AMAZON_SORT[p["sort"]]

    def pos_url(self, p):
        return amazon_url(p["query"], AMAZON_SORT[p["sort"]])

    def neg_urls(self, p):
        other = next(s for s in sorted(AMAZON_SORT) if s != p["sort"])
        return [("search without the sort", amazon_url(p["query"])),
                ("another sort", amazon_url(p["query"], AMAZON_SORT[other])),
                ("partial query, right sort", amazon_url(partial(p["query"]), AMAZON_SORT[p["sort"]]))]


class AmazonRatingSort(WebT):
    name, site, max_steps = "web_amazon_rating_sort", "amazon.com", 30

    def gen(self, rng):
        return {"query": rng.choice(AMAZON_Q)}

    def goal(self, p):
        return (f"In Chrome, search amazon.com for \"{p['query']}\", show only items rated 4 stars & up, and sort them "
                f"by price from low to high.")

    def match(self, pu, p):
        return amazon_search(pu, p["query"]) and amazon_rating(pu) and qv(pu, "s") == "price-asc-rank"

    def pos_url(self, p):
        return amazon_url(p["query"], "price-asc-rank", rating=True)

    def neg_urls(self, p):
        return [("rating filter, no sort", amazon_url(p["query"], rating=True)),
                ("sort, no rating filter", amazon_url(p["query"], "price-asc-rank")),
                ("rating filter, high-to-low", amazon_url(p["query"], "price-desc-rank", rating=True))]


# ================================================================ Booking.com (train)
BOOKING_CITIES = [("Lisbon", "Portugal"), ("Barcelona", "Spain"), ("Prague", "Czech Republic"), ("Vienna", "Austria"),
                  ("Kyoto", "Japan"), ("Seoul", "South Korea"), ("Sydney", "Australia"), ("Vancouver", "Canada"),
                  ("Istanbul", "Turkey"), ("Copenhagen", "Denmark"), ("Edinburgh", "United Kingdom"),
                  ("Florence", "Italy")]


COUNTRY_ALIASES = {"Czech Republic": ["Czechia"], "Turkey": ["Turkiye"], "United Kingdom": ["UK", "Scotland"]}


def booking_match(pu, city, country, d1, d2, adults=None, order=None):
    if not (on(pu.host, "booking.com") and pu.path.startswith("/searchresults")):
        return False
    ss = [x.strip() for x in qv(pu, "ss").split(",") if x.strip()]
    if not ss or toks(ss[0]) != toks(city):
        return False
    rest = set(toks(" ".join(ss[1:])))
    if len(ss) > 1 and not any(set(toks(c)) <= rest for c in [country] + COUNTRY_ALIASES.get(country, [])):
        return False  # e.g. "Lisbon, Ohio"

    def day(pref):
        if qv(pu, pref):
            return qv(pu, pref)
        try:
            return datetime.date(int(qv(pu, pref + "_year")), int(qv(pu, pref + "_month")),
                                 int(qv(pu, pref + "_monthday"))).isoformat()
        except ValueError:
            return ""
    if day("checkin") != iso(d1) or day("checkout") != iso(d2):
        return False
    if adults is not None and qv(pu, "group_adults") != str(adults):
        return False
    return order is None or qv(pu, "order") == order


def booking_url(city, country, d1, d2, adults=2, order=None):
    u = ("https://www.booking.com/searchresults.html?ss=" + urllib.parse.quote_plus(f"{city}, {country}") +
         f"&checkin={iso(d1)}&checkout={iso(d2)}&group_adults={adults}&no_rooms=1&group_children=0")
    return u + (f"&order={order}" if order else "")


class BookingSearch(WebT):
    name, site, max_steps = "web_booking_search", "booking.com", 35

    def gen(self, rng):
        city, country = rng.choice(BOOKING_CITIES)
        d1, d2 = future_dates(rng)
        return {"city": city, "country": country, "d1": iso(d1), "d2": iso(d2), "adults": rng.choice([1, 3, 4])}

    def goal(self, p):
        d1, d2 = datetime.date.fromisoformat(p["d1"]), datetime.date.fromisoformat(p["d2"])
        return (f"In Chrome, search booking.com for stays in {p['city']}, {p['country']} from {nice(d1)} to {nice(d2)} "
                f"for {p['adults']} adult{'s' if p['adults'] > 1 else ''}.")

    def match(self, pu, p):
        return booking_match(pu, p["city"], p["country"], p["d1"], p["d2"], adults=p["adults"])

    def pos_url(self, p):
        return booking_url(p["city"], p["country"], p["d1"], p["d2"], p["adults"])

    def neg_urls(self, p):
        late = iso(datetime.date.fromisoformat(p["d2"]) + datetime.timedelta(days=1))
        oc, oco = next(c for c in BOOKING_CITIES if c[0] != p["city"])
        return [("check-out one day late", booking_url(p["city"], p["country"], p["d1"], late, p["adults"])),
                ("default 2 adults", booking_url(p["city"], p["country"], p["d1"], p["d2"], 2)),
                ("another city", booking_url(oc, oco, p["d1"], p["d2"], p["adults"]))]


class BookingSort(WebT):
    name, site, max_steps = "web_booking_sort_price", "booking.com", 35

    def gen(self, rng):
        city, country = rng.choice(BOOKING_CITIES)
        d1, d2 = future_dates(rng)
        return {"city": city, "country": country, "d1": iso(d1), "d2": iso(d2)}

    def goal(self, p):
        d1, d2 = datetime.date.fromisoformat(p["d1"]), datetime.date.fromisoformat(p["d2"])
        return (f"In Chrome, search booking.com for stays in {p['city']}, {p['country']} from {nice(d1)} to {nice(d2)}, "
                f"then sort the results by lowest price first.")

    def match(self, pu, p):
        return booking_match(pu, p["city"], p["country"], p["d1"], p["d2"], order="price")

    def pos_url(self, p):
        return booking_url(p["city"], p["country"], p["d1"], p["d2"], order="price")

    def neg_urls(self, p):
        early = iso(datetime.date.fromisoformat(p["d1"]) - datetime.timedelta(days=1))
        return [("search, not sorted", booking_url(p["city"], p["country"], p["d1"], p["d2"])),
                ("sorted, check-in a day early", booking_url(p["city"], p["country"], early, p["d2"], order="price")),
                ("sorted by review score", booking_url(p["city"], p["country"], p["d1"], p["d2"], order="bayesian_review_score"))]


# ================================================================ YouTube (train)
YT_Q = ["sourdough bread", "jazz piano", "home workout", "street food tokyo", "guitar lesson", "drone footage iceland",
        "origami crane", "chess opening", "watercolor painting", "bike repair", "card tricks", "bird songs"]
YT_DATE = {"Today": 2, "This week": 3, "This month": 4, "This year": 5}     # sp field 2 -> field 1
YT_TYPE = {"Channels": 2, "Playlists": 3}                                  # sp field 2 -> field 2


def yt_filters(sp):
    """sp (search params protobuf) -> {filter field: value} of its field-2 message (1 = upload date, 2 = type)."""
    if not sp:
        return {}
    for f, v in pb_fields(b64(sp)):
        if f == 2 and isinstance(v, bytes):
            return {ff: vv for ff, vv in pb_fields(v) if isinstance(vv, int)}
    return {}


def yt_url(query, field=None, value=None):
    u = "https://m.youtube.com/results?search_query=" + urllib.parse.quote_plus(query)
    if field:
        sp = base64.b64encode(pb_enc([(2, [(field, value)])])).decode()
        u += "&sp=" + urllib.parse.quote(urllib.parse.quote(sp, safe=""), safe="")  # double-encoded like the UI
    return u


def yt_search(pu, query):
    return on(pu.host, "youtube.com") and pu.path.rstrip("/") == "/results" and \
        toks(qv(pu, "search_query") or qv(pu, "q")) == toks(query)


class YouTubeDate(WebT):
    name, site = "web_youtube_upload_date", "m.youtube.com"

    def gen(self, rng):
        return {"query": rng.choice(YT_Q), "period": rng.choice(sorted(YT_DATE))}

    def goal(self, p):
        return (f"In Chrome, search m.youtube.com for \"{p['query']}\" and filter the results by upload date: "
                f"\"{p['period']}\".")

    def match(self, pu, p):
        return yt_search(pu, p["query"]) and yt_filters(qv(pu, "sp")).get(1) == YT_DATE[p["period"]]

    def pos_url(self, p):
        return yt_url(p["query"], 1, YT_DATE[p["period"]])

    def neg_urls(self, p):
        other = next(k for k in sorted(YT_DATE) if k != p["period"])
        return [("search without the filter", yt_url(p["query"])),
                ("another upload date", yt_url(p["query"], 1, YT_DATE[other])),
                ("type filter instead", yt_url(p["query"], 2, 3))]


class YouTubeType(WebT):
    name, site = "web_youtube_result_type", "m.youtube.com"

    def gen(self, rng):
        return {"query": rng.choice(YT_Q), "kind": rng.choice(sorted(YT_TYPE))}

    def goal(self, p):
        return f"In Chrome, search m.youtube.com for \"{p['query']}\" and filter the results to show only {p['kind']}."

    def match(self, pu, p):
        return yt_search(pu, p["query"]) and yt_filters(qv(pu, "sp")).get(2) == YT_TYPE[p["kind"]]

    def pos_url(self, p):
        return yt_url(p["query"], 2, YT_TYPE[p["kind"]])

    def neg_urls(self, p):
        other = next(k for k in sorted(YT_TYPE) if k != p["kind"])
        return [("search without the filter", yt_url(p["query"])),
                ("the other type", yt_url(p["query"], 2, YT_TYPE[other])),
                ("partial query, right type", yt_url(partial(p["query"]), 2, YT_TYPE[p["kind"]]))]


# ================================================================ Wikipedia (train)
# Interlanguage titles (Wikipedia API langlinks, 2026-11-29); the UI's language list links to exactly these.
WIKI_LL = {
    "Banana": {"es": "Banana", "fr": "Banane", "it": "Banana", "pt": "Banana"},
    "Saturn": {"es": "Saturno (planeta)", "fr": "Saturne (planète)", "de": "Saturn (Planet)", "it": "Saturno (astronomia)", "pt": "Saturno (planeta)"},
    "Mount Everest": {"es": "Monte Everest", "fr": "Everest", "de": "Mount Everest", "it": "Everest", "pt": "Monte Evereste"},
    "Coffee": {"es": "Café", "fr": "Café", "de": "Kaffee", "it": "Caffè", "pt": "Café"},
    "Volcano": {"es": "Volcán", "fr": "Volcan", "de": "Vulkan", "it": "Vulcano", "pt": "Vulcão"},
    "Chess": {"es": "Ajedrez", "fr": "Échecs", "de": "Schach", "it": "Scacchi", "pt": "Xadrez"},
    "Penguin": {"es": "Spheniscidae", "fr": "Sphenisciformes", "de": "Pinguine", "it": "Spheniscidae", "pt": "Pinguim"},
    "Lighthouse": {"es": "Faro", "fr": "Phare", "de": "Leuchtturm", "it": "Faro", "pt": "Farol"},
    "Octopus": {"es": "Octopoda", "fr": "Octopoda", "de": "Kraken", "it": "Octopoda", "pt": "Polvo"},
    "Photosynthesis": {"es": "Fotosíntesis", "fr": "Photosynthèse", "de": "Photosynthese", "it": "Fotosintesi clorofilliana", "pt": "Fotossíntese"},
    "Bicycle": {"es": "Bicicleta", "fr": "Vélo", "de": "Fahrrad", "it": "Bicicletta", "pt": "Bicicleta"},
    "Tea": {"es": "Té", "fr": "Thé", "de": "Tee", "it": "Tè", "pt": "Chá"},
    "Rainbow": {"es": "Arcoíris", "fr": "Arc-en-ciel", "de": "Regenbogen", "it": "Arcobaleno", "pt": "Arco-íris"},
    "Glacier": {"es": "Glaciar", "fr": "Glacier", "de": "Gletscher", "it": "Ghiacciaio", "pt": "Geleira"},
    "Violin": {"es": "Violín", "fr": "Violon", "de": "Violine", "it": "Violino", "pt": "Violino"},
    "Cactus": {"es": "Cactaceae", "fr": "Cactaceae", "de": "Kakteengewächse", "it": "Cactaceae", "pt": "Cactáceas"},
}
LANGS = {"es": "Spanish", "fr": "French", "de": "German", "it": "Italian", "pt": "Portuguese"}


def wiki_url(lang, title):
    return f"https://{lang}.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))


def wiki_article(pu, lang, title):
    return pu.host == f"{lang}.wikipedia.org" and pu.path.startswith("/wiki/") and title_eq(pu.path[6:], title)


class WikiLanguage(WebT):
    name, site = "web_wikipedia_language", "en.wikipedia.org"

    def gen(self, rng):
        topic = rng.choice(sorted(WIKI_LL))
        return {"topic": topic, "lang": rng.choice(sorted(WIKI_LL[topic]))}

    def goal(self, p):
        return (f"In Chrome, open the English Wikipedia article about {p['topic']}, then switch to the "
                f"{LANGS[p['lang']]} version of the same article.")

    def match(self, pu, p):
        return wiki_article(pu, p["lang"], WIKI_LL[p["topic"]][p["lang"]])

    def pos_url(self, p):
        return wiki_url(p["lang"], WIKI_LL[p["topic"]][p["lang"]])

    def neg_urls(self, p):
        other_lang = next(lg for lg in sorted(WIKI_LL[p["topic"]]) if lg != p["lang"])
        other_topic = next(t for t in sorted(WIKI_LL) if t != p["topic"] and p["lang"] in WIKI_LL[t]
                           and WIKI_LL[t][p["lang"]] != WIKI_LL[p["topic"]][p["lang"]])
        return [("English article only", wiki_url("en", p["topic"])),
                ("another language", wiki_url(other_lang, WIKI_LL[p["topic"]][other_lang])),
                ("right language, another article", wiki_url(p["lang"], WIKI_LL[other_topic][p["lang"]]))]


class WikiHistory(WebT):
    """Article -> "Last edited ... ago" at the bottom -> /w/index.php?title=X&action=history ("X: Revision history").
    A direct external load of that URL gets a "Wikimedia Error" page (scripted positive only); the UI path loads."""
    name, site = "web_wikipedia_history", "en.wikipedia.org"

    def gen(self, rng):
        return {"topic": rng.choice(sorted(WIKI_LL))}

    def goal(self, p):
        return f"In Chrome, open the edit history of the English Wikipedia article about {p['topic']}."

    def match(self, pu, p):
        if pu.host != "en.wikipedia.org":
            return False
        if pu.path.startswith("/wiki/Special:History/"):
            return title_eq(pu.path[len("/wiki/Special:History/"):], p["topic"])
        if qv(pu, "action") != "history":
            return False
        if pu.path == "/w/index.php":
            return title_eq(qv(pu, "title"), p["topic"])
        return pu.path.startswith("/wiki/") and title_eq(pu.path[6:], p["topic"])

    def _hist(self, topic):
        return "https://en.wikipedia.org/w/index.php?title=" + urllib.parse.quote(topic.replace(" ", "_")) + "&action=history"

    def pos_url(self, p):
        return self._hist(p["topic"])

    def neg_urls(self, p):
        other = next(t for t in sorted(WIKI_LL) if t != p["topic"])
        return [("article only", wiki_url("en", p["topic"])),
                ("talk page", wiki_url("en", "Talk:" + p["topic"])),
                ("another article's history", self._hist(other))]


# ================================================================ Google Maps web (train)
# Landmarks in English-named cities: Maps resolves "<name>, <city>" to an address that keeps both (a bare "Big Ben"
# resolved to a business in Taguig from the Philippines IP, 2026-11-29). Directions must be typed as "A to B" or
# set in the web directions form: the place card's Directions button hands off to the Maps app.
MAP_PAIRS = [(("Big Ben", "London"), ("Tower Bridge", "London")),
             (("British Museum", "London"), ("Trafalgar Square", "London")),
             (("Empire State Building", "New York"), ("Grand Central Terminal", "New York")),
             (("Ferry Building", "San Francisco"), ("Coit Tower", "San Francisco")),
             (("Sydney Opera House", "Sydney"), ("Bondi Beach", "Sydney")),
             (("Lincoln Memorial", "Washington"), ("Washington Monument", "Washington")),
             (("Willis Tower", "Chicago"), ("Millennium Park", "Chicago")),
             (("Marina Bay Sands", "Singapore"), ("Gardens by the Bay", "Singapore"))]
MAP_MODES = {"walking": 2, "public transit": 3}   # data=...!3e<mode> (driving 0)


def place_ok(seg, place):
    name, city = place
    have = set(toks(seg))
    return bool(have) and set(toks(name)) <= have and set(toks(city)) <= have


def maps_dir_url(a, b, mode=None):
    seg = lambda pl: urllib.parse.quote_plus(f"{pl[0]}, {pl[1]}")  # noqa: E731
    return f"https://www.google.com/maps/dir/{seg(a)}/{seg(b)}/" + (f"data=!4m2!4m1!3e{mode}" if mode is not None else "")


class MapsDirections(WebT):
    name, site, max_steps = "web_gmaps_directions", "google.com/maps", 30

    def gen(self, rng):
        a, b = rng.choice(MAP_PAIRS)
        if rng.random() < 0.5:
            a, b = b, a
        return {"a": list(a), "b": list(b), "mode": rng.choice(sorted(MAP_MODES))}

    def goal(self, p):
        a, b = p["a"], p["b"]
        return (f"In Chrome, use Google Maps on the web (google.com/maps) to get {p['mode']} directions from "
                f"{a[0]}, {a[1]} to {b[0]}, {b[1]}.")

    def match(self, pu, p):
        if not (is_google(pu.host) and pu.path.startswith("/maps/dir")):
            return False
        mode = MAP_MODES[p["mode"]]
        if pu.path.rstrip("/") == "/maps/dir":  # documented API form: /maps/dir/?api=1&origin=..&destination=..
            tm = {"walking": 2, "transit": 3}.get(qv(pu, "travelmode"))
            return place_ok(qv(pu, "origin"), p["a"]) and place_ok(qv(pu, "destination"), p["b"]) and tm == mode
        segs = [s for s in pu.rawpath.split("/")[3:]]
        places = [urllib.parse.unquote_plus(s) for s in segs if s and not s.startswith(("@", "data="))]
        data = "".join(s for s in segs if s.startswith("data="))
        return len(places) >= 2 and place_ok(places[0], p["a"]) and place_ok(places[1], p["b"]) and \
            f"!3e{mode}" in data

    def pos_url(self, p):
        return maps_dir_url(p["a"], p["b"], MAP_MODES[p["mode"]])

    def neg_urls(self, p):
        other = next(m for m in sorted(MAP_MODES) if m != p["mode"])
        return [("driving instead", maps_dir_url(p["a"], p["b"], 0)),
                ("another mode", maps_dir_url(p["a"], p["b"], MAP_MODES[other])),
                ("from and to swapped", maps_dir_url(p["b"], p["a"], MAP_MODES[p["mode"]]))]


class MapsPlace(WebT):
    name, site = "web_gmaps_place", "google.com/maps"

    def gen(self, rng):  # names that contain their city ("Sydney Opera House") could not tell a city-less search apart
        return {"place": list(rng.choice([x for pair in MAP_PAIRS for x in pair if not set(toks(x[1])) <= set(toks(x[0]))]))}

    def goal(self, p):
        return f"In Chrome, find {p['place'][0]} in {p['place'][1]} on Google Maps on the web (google.com/maps)."

    def match(self, pu, p):
        if not is_google(pu.host):
            return False
        segs = pu.rawpath.split("/")
        if pu.path.startswith(("/maps/place/", "/maps/search/")) and len(segs) > 3:
            return place_ok(urllib.parse.unquote_plus(segs[3]), p["place"])
        return pu.path.rstrip("/") == "/maps" and place_ok(qv(pu, "q"), p["place"])

    def _u(self, kind, text):
        return f"https://www.google.com/maps/{kind}/" + urllib.parse.quote_plus(text) + "/"

    def pos_url(self, p):
        return self._u("place", f"{p['place'][0]}, {p['place'][1]}")

    def neg_urls(self, p):
        other = next(x for pair in MAP_PAIRS for x in pair if x[1] == p["place"][1] and x[0] != p["place"][0])
        return [("name without the city", self._u("search", p["place"][0])),
                ("another place in the city", self._u("place", f"{other[0]}, {other[1]}")),
                ("Google web search instead", gsearch(f"{p['place'][0]} {p['place'][1]}"))]


# ================================================================ GitHub (train)
# github.com's logged-out home page fails on Chrome 109 ("Looks like something went wrong!") and its header search
# does not submit; github.com/search works, so goals start there.
GH_Q = ["static site generator", "markdown editor", "password manager", "pdf parser", "chess engine", "weather app",
        "game engine", "image compression", "web scraper", "todo app", "music player", "url shortener"]
GH_SORT = {"Most stars": ("stars", "desc"), "Most forks": ("forks", "desc"), "Recently updated": ("updated", "desc")}
GH_LANG = ["Python", "JavaScript", "TypeScript", "Rust", "Go", "Ruby", "PHP"]


def gh_query(pu):
    """(plain words, {qualifier: value}) of a GitHub search q."""
    words, quals = [], {}
    for w in qv(pu, "q").split():
        if ":" in w and not w.startswith(":"):
            k, v = w.split(":", 1)
            quals[k.lower()] = v.strip('"').lower()
        else:
            words.append(w)
    return toks(" ".join(words)), quals


def gh_search(pu, query):
    return pu.host == "github.com" and pu.path.rstrip("/") == "/search" and qv(pu, "type").lower() == "repositories" \
        and gh_query(pu)[0] == toks(query)


def gh_url(query, sort=None, lang=None):
    q = query + (f" language:{lang}" if lang else "")
    u = "https://github.com/search?q=" + urllib.parse.quote_plus(q) + "&type=repositories"
    if lang:
        u += "&l=" + urllib.parse.quote_plus(lang)
    return u + (f"&s={sort[0]}&o={sort[1]}" if sort else "")


class GithubSort(WebT):
    name, site = "web_github_search_sort", "github.com"

    def gen(self, rng):
        return {"query": rng.choice(GH_Q), "sort": rng.choice(sorted(GH_SORT))}

    def goal(self, p):
        return (f"In Chrome, go to github.com/search, search repositories for \"{p['query']}\" and sort them by "
                f"\"{p['sort']}\".")

    def match(self, pu, p):
        s, o = GH_SORT[p["sort"]]
        return gh_search(pu, p["query"]) and qv(pu, "s") == s and qv(pu, "o") == o

    def pos_url(self, p):
        return gh_url(p["query"], GH_SORT[p["sort"]])

    def neg_urls(self, p):
        other = next(k for k in sorted(GH_SORT) if k != p["sort"])
        return [("search, best match order", gh_url(p["query"])),
                ("another sort", gh_url(p["query"], GH_SORT[other])),
                ("partial query, right sort", gh_url(partial(p["query"]), GH_SORT[p["sort"]]))]


class GithubLanguage(WebT):
    name, site = "web_github_search_language", "github.com"

    def gen(self, rng):
        return {"query": rng.choice(GH_Q), "lang": rng.choice(GH_LANG)}

    def goal(self, p):
        return (f"In Chrome, go to github.com/search, search repositories for \"{p['query']}\" and filter the results "
                f"to the {p['lang']} language.")

    def match(self, pu, p):
        if not gh_search(pu, p["query"]):
            return False
        lang = p["lang"].lower()
        return gh_query(pu)[1].get("language") == lang or qv(pu, "l").lower() == lang

    def pos_url(self, p):
        return gh_url(p["query"], lang=p["lang"])

    def neg_urls(self, p):
        other = next(x for x in GH_LANG if x != p["lang"])
        return [("no language filter", gh_url(p["query"])),
                ("another language", gh_url(p["query"], lang=other)),
                ("partial query, right language", gh_url(partial(p["query"]), lang=p["lang"]))]


# ================================================================ IMDb (train)
# IMDb ids from Wikidata P345 (2026-11-29); Inception and The Matrix also seen in Chrome's History.
FILMS = [("Inception", 2010, "tt1375666"), ("The Matrix", 1999, "tt0133093"), ("Interstellar", 2014, "tt0816692"),
         ("The Godfather", 1972, "tt0068646"), ("Pulp Fiction", 1994, "tt0110912"), ("The Dark Knight", 2008, "tt0468569"),
         ("Forrest Gump", 1994, "tt0109830"), ("Titanic", 1997, "tt0120338"), ("Spirited Away", 2001, "tt0245429"),
         ("Parasite", 2019, "tt6751668"), ("The Shawshank Redemption", 1994, "tt0111161"), ("Gladiator", 2000, "tt0172495"),
         ("Toy Story", 1995, "tt0114709"), ("Back to the Future", 1985, "tt0088763"), ("Casablanca", 1942, "tt0034583"),
         ("Finding Nemo", 2003, "tt0266543"), ("Up", 2009, "tt1049413"), ("Amélie", 2001, "tt0211915")]


def imdb_url(tt, page=""):
    return f"https://www.imdb.com/title/{tt}/" + (f"{page}/" if page else "")


class _ImdbPage(WebT):
    site, page, label = "imdb.com", "", ""

    def gen(self, rng):
        return {"film": list(rng.choice(FILMS))}

    def goal(self, p):
        return f"In Chrome, open the {self.label} page of the movie {p['film'][0]} ({p['film'][1]}) on imdb.com."

    def match(self, pu, p):
        return on(pu.host, "imdb.com") and re.match(rf"^/title/{p['film'][2]}/{self.page}/?$", pu.path) is not None

    def pos_url(self, p):
        return imdb_url(p["film"][2], self.page)

    def neg_urls(self, p):
        other = next(f for f in FILMS if f[2] != p["film"][2])
        wrong_page = "trivia" if self.page != "trivia" else "fullcredits"
        return [("the movie's main page", imdb_url(p["film"][2])),
                ("another page of the movie", imdb_url(p["film"][2], wrong_page)),
                ("another movie", imdb_url(other[2], self.page))]


class ImdbCast(_ImdbPage):
    name, page, label = "web_imdb_full_cast", "fullcredits", "full cast and crew"


class ImdbTrivia(_ImdbPage):
    name, page, label = "web_imdb_trivia", "trivia", "trivia"


# ================================================================ DuckDuckGo (train)
DDG_Q = ["red panda", "lighthouse", "tulip field", "sailboat", "mountain lake", "hot air balloon", "vintage car",
         "city skyline", "butterfly", "autumn forest", "coral reef", "desert dunes"]
DDG_COLORS = ["Red", "Orange", "Yellow", "Green", "Blue", "Purple", "Pink", "Brown", "Black", "Gray"]
DDG_TIME = {"Past day": "d", "Past week": "w", "Past month": "m", "Past year": "y"}


def ddg_search(pu, query):
    return on(pu.host, "duckduckgo.com") and pu.path in ("/", "") and toks(qv(pu, "q")) == toks(query)


def ddg_url(query, images=False, color=None, df=None):
    u = "https://duckduckgo.com/?q=" + urllib.parse.quote_plus(query)
    if images:
        u += "&ia=images&iax=images"
    if color:
        u += "&iaf=" + urllib.parse.quote(f"color:{color}")
    return u + (f"&df={df}" if df else "")


class DdgImageColor(WebT):
    name, site = "web_ddg_image_color", "duckduckgo.com"

    def gen(self, rng):
        return {"query": rng.choice(DDG_Q), "color": rng.choice(DDG_COLORS)}

    def goal(self, p):
        return (f"In Chrome, search duckduckgo.com for images of \"{p['query']}\" and filter the images by the color "
                f"{p['color']}.")

    def match(self, pu, p):
        filters = {x.strip().lower() for x in qv(pu, "iaf").split(",")}
        return ddg_search(pu, p["query"]) and "images" in (qv(pu, "ia"), qv(pu, "iax")) and \
            f"color:{p['color'].lower()}" in filters

    def pos_url(self, p):
        return ddg_url(p["query"], True, p["color"])

    def neg_urls(self, p):
        other = next(c for c in DDG_COLORS if c != p["color"])
        return [("web results only", ddg_url(p["query"])),
                ("images, no color filter", ddg_url(p["query"], True)),
                ("another color", ddg_url(p["query"], True, other))]


class DdgTime(WebT):
    name, site = "web_ddg_time_filter", "duckduckgo.com"

    def gen(self, rng):
        return {"query": rng.choice(DDG_Q), "time": rng.choice(sorted(DDG_TIME))}

    def goal(self, p):
        return (f"In Chrome, search duckduckgo.com for \"{p['query']}\" and limit the results to the "
                f"{p['time'].lower()}.")

    def match(self, pu, p):
        return ddg_search(pu, p["query"]) and qv(pu, "df") == DDG_TIME[p["time"]]

    def pos_url(self, p):
        return ddg_url(p["query"], df=DDG_TIME[p["time"]])

    def neg_urls(self, p):
        other = next(k for k in sorted(DDG_TIME) if k != p["time"])
        return [("no time filter", ddg_url(p["query"])),
                ("another time range", ddg_url(p["query"], df=DDG_TIME[other])),
                ("partial query, right range", ddg_url(partial(p["query"]), df=DDG_TIME[p["time"]]))]


# ================================================================ BBC (train)
# Menu section -> sub-page path, from the bbc.com menu (2026-11-29; Technology > Artificial Intelligence tapped through).
BBC_SECTIONS = [("Business", "Technology of Business", "/business/technology-of-business"),
                ("Technology", "Artificial Intelligence", "/technology/artificial-intelligence"),
                ("Culture", "Film & TV", "/culture/film-tv"), ("Culture", "Music", "/culture/music"),
                ("Culture", "Books", "/culture/books"), ("Travel", "Destinations", "/travel/destinations"),
                ("Travel", "Adventures", "/travel/adventures"), ("Earth", "Natural Wonders", "/future-planet/natural-wonders"),
                ("Earth", "Green Living", "/future-planet/green-living"), ("News", "UK Politics", "/news/politics")]
BBC_Q = ["electric cars", "climate change", "olympic games", "space telescope", "coral reef", "housing market",
         "world cup", "volcano eruption", "chess championship", "solar power"]


def bbc(pu):
    return on(pu.host, "bbc.com", "bbc.co.uk")


class BbcSection(WebT):
    name, site = "web_bbc_section", "bbc.com"

    def gen(self, rng):
        return {"sec": list(rng.choice(BBC_SECTIONS))}

    def goal(self, p):
        return f"In Chrome, use the bbc.com menu to open the \"{p['sec'][1]}\" page of the {p['sec'][0]} section."

    def match(self, pu, p):
        return bbc(pu) and pu.path.rstrip("/") == p["sec"][2]

    def pos_url(self, p):
        return "https://www.bbc.com" + p["sec"][2]

    def neg_urls(self, p):
        sib = next(s for s in BBC_SECTIONS if s[2] != p["sec"][2])
        return [("the parent section", "https://www.bbc.com/" + p["sec"][2].split("/")[1]),
                ("another sub-page", "https://www.bbc.com" + sib[2]),
                ("BBC home", "https://www.bbc.com/")]


class BbcSearch(WebT):
    name, site = "web_bbc_search", "bbc.com"

    def gen(self, rng):
        return {"query": rng.choice(BBC_Q)}

    def goal(self, p):
        return f"In Chrome, use the search on bbc.com to search for \"{p['query']}\"."

    def match(self, pu, p):
        return bbc(pu) and pu.path.rstrip("/") == "/search" and toks(qv(pu, "q")) == toks(p["query"])

    def _u(self, q):
        return "https://www.bbc.com/search?q=" + urllib.parse.quote_plus(q)

    def pos_url(self, p):
        return self._u(p["query"])

    def neg_urls(self, p):
        other = next(x for x in BBC_Q if x != p["query"])
        return [("partial query", self._u(partial(p["query"]))), ("another query", self._u(other)),
                ("Google search instead", gsearch("bbc " + p["query"]))]


# ================================================================ Google Flights (train)
# tfs = base64url protobuf: 3 = leg {2 date "YYYY-MM-DD", 13 from {1 kind, 2 id}, 14 to {...}} (repeated), 19 = trip
# (1 round trip, 2 one way). A place id is an IATA code when an airport is picked (kind 1) or a Freebase MID when a
# city is picked (kind 2/3); both decoded from real UI searches on 2026-11-29. MIDs: Wikidata P646 (Manila, Singapore
# and Seoul match the UI's).
AIRPORTS = {"Manila": ("/m/0195pd", "MNL"), "Singapore": ("/m/06t2t", "SIN"), "Seoul": ("/m/0hsqf", "ICN", "GMP", "SEL"),
            "Bangkok": ("/m/0fn2g", "BKK", "DMK"), "Tokyo": ("/m/07dfk", "HND", "NRT", "TYO"),
            "Hong Kong": ("/m/03h64", "HKG"), "Sydney": ("/m/06y57", "SYD"),
            "London": ("/m/04jpl", "LHR", "LGW", "STN", "LTN", "LCY", "SEN", "LON"),
            "Paris": ("/m/05qtj", "CDG", "ORY", "BVA", "PAR"), "New York": ("/m/02_286", "JFK", "LGA", "EWR", "NYC"),
            "Los Angeles": ("/m/030qb3t", "LAX"), "Dubai": ("/m/01f08r", "DXB", "DWC"), "Taipei": ("/m/0ftkx", "TPE", "TSA"),
            "Kuala Lumpur": ("/m/049d1", "KUL", "SZB"), "Osaka": ("/m/0dqyw", "KIX", "ITM", "OSA"),
            "Amsterdam": ("/m/0k3p", "AMS"), "San Francisco": ("/m/0d6lp", "SFO")}
ROUTES = [("Manila", "Singapore"), ("Singapore", "Tokyo"), ("Seoul", "Bangkok"), ("Hong Kong", "Taipei"),
          ("Sydney", "Singapore"), ("London", "Paris"), ("New York", "Los Angeles"), ("Dubai", "London"),
          ("Kuala Lumpur", "Osaka"), ("Amsterdam", "New York"), ("San Francisco", "Tokyo"), ("Bangkok", "Hong Kong")]


def place_ids(city):
    return set(AIRPORTS[city])


def tfs_decode(s):
    """-> (trip type, [(date, {from ids}, {to ids})])"""
    trip, legs = None, []
    for f, v in pb_fields(b64(s)):
        if f == 19 and isinstance(v, int):
            trip = v
        elif f == 3 and isinstance(v, bytes):
            date, fr, to = "", set(), set()
            for ff, vv in pb_fields(v):
                if ff == 2 and isinstance(vv, bytes):
                    date = vv.decode("ascii", "replace")
                elif ff in (13, 14) and isinstance(vv, bytes):
                    ids = {x.decode("utf-8", "replace") for k, x in pb_fields(vv) if k == 2 and isinstance(x, bytes)}
                    (fr if ff == 13 else to).update(ids)
            legs.append((date, fr, to))
    return trip, legs


def tfs_encode(legs, trip):
    """Same layout as a real search URL; airports as IATA codes (the first code of each city)."""
    fields = [(1, 28), (2, 2)]
    for date, a, b in legs:
        fields.append((3, [(2, date), (13, [(1, 1), (2, AIRPORTS[a][1])]), (14, [(1, 1), (2, AIRPORTS[b][1])])]))
    fields += [(8, 1), (9, 1), (14, 1), (16, [(1, 2 ** 64 - 1)]), (19, trip)]
    return base64.urlsafe_b64encode(pb_enc(fields)).decode().rstrip("=")


def gf_url(legs, trip, searched=True):
    return "https://www.google.com/travel/flights" + ("/search" if searched else "") + "?tfs=" + tfs_encode(legs, trip)


def legs_ok(got, want):
    if len(got) != len(want):
        return False
    for (date, fr, to), (wd, wa, wb) in zip(got, want):
        if date != wd or not fr or not to or not fr <= place_ids(wa) or not to <= place_ids(wb):
            return False
    return True


def gf_match(pu, want_legs, trip):
    if not (is_google(pu.host) and pu.path.rstrip("/").endswith("/travel/flights/search") and qv(pu, "tfs")):
        return False
    t, legs = tfs_decode(qv(pu, "tfs"))
    return t == trip and legs_ok(legs, want_legs)


class GFlightsOneWay(WebT):
    name, site, max_steps = "web_gflights_one_way", "google.com/travel/flights", 30

    def gen(self, rng):
        a, b = rng.choice(ROUTES)
        if rng.random() < 0.5:
            a, b = b, a
        return {"a": a, "b": b, "d1": iso(future_dates(rng)[0])}

    def goal(self, p):
        d1 = datetime.date.fromisoformat(p["d1"])
        return (f"In Chrome, search Google Flights (google.com/travel/flights) for one-way flights from {p['a']} to "
                f"{p['b']} on {nice(d1)}.")

    def match(self, pu, p):
        return gf_match(pu, [(p["d1"], p["a"], p["b"])], 2)

    def pos_url(self, p):
        return gf_url([(p["d1"], p["a"], p["b"])], 2)

    def neg_urls(self, p):
        nxt = iso(datetime.date.fromisoformat(p["d1"]) + datetime.timedelta(days=1))
        back = iso(datetime.date.fromisoformat(p["d1"]) + datetime.timedelta(days=7))
        return [("round trip instead", gf_url([(p["d1"], p["a"], p["b"]), (back, p["b"], p["a"])], 1)),
                ("a day late", gf_url([(nxt, p["a"], p["b"])], 2)),
                ("form filled, Search not pressed", gf_url([(p["d1"], p["a"], p["b"])], 2, searched=False))]


class GFlightsRoundTrip(WebT):
    name, site, max_steps = "web_gflights_round_trip", "google.com/travel/flights", 35

    def gen(self, rng):
        a, b = rng.choice(ROUTES)
        if rng.random() < 0.5:
            a, b = b, a
        d1, d2 = future_dates(rng, nights=(3, 14))
        return {"a": a, "b": b, "d1": iso(d1), "d2": iso(d2)}

    def goal(self, p):
        d1, d2 = datetime.date.fromisoformat(p["d1"]), datetime.date.fromisoformat(p["d2"])
        return (f"In Chrome, search Google Flights (google.com/travel/flights) for round-trip flights from {p['a']} to "
                f"{p['b']}, leaving {nice(d1)} and returning {nice(d2)}.")

    def _legs(self, p, d2=None):
        return [(p["d1"], p["a"], p["b"]), (d2 or p["d2"], p["b"], p["a"])]

    def match(self, pu, p):
        return gf_match(pu, self._legs(p), 1)

    def pos_url(self, p):
        return gf_url(self._legs(p), 1)

    def neg_urls(self, p):
        late = iso(datetime.date.fromisoformat(p["d2"]) + datetime.timedelta(days=1))
        return [("one way only", gf_url([(p["d1"], p["a"], p["b"])], 2)),
                ("return a day late", gf_url(self._legs(p, late), 1)),
                ("direction reversed", gf_url([(p["d1"], p["b"], p["a"]), (p["d2"], p["a"], p["b"])], 1))]


# ================================================================ HELD-OUT: Kayak
# kayak.com redirects by location (kayak.com.ph from the Mac); the result path is /flights/<FROM>-<TO>/<date>[/<date>].
KAYAK_ROUTES = [("Manila", "Singapore"), ("Hong Kong", "Taipei"), ("Sydney", "Singapore"), ("Kuala Lumpur", "Bangkok"),
                ("Seoul", "Tokyo"), ("Dubai", "London"), ("Amsterdam", "Paris"), ("Los Angeles", "San Francisco")]
KAYAK_SORT = {"Cheapest": "price_a", "Quickest": "duration_a"}


def kayak_match(pu, a, b, d1, d2=None, sort=None):
    if not re.match(r"^(.+\.)?kayak\.[a-z.]+$", pu.host):
        return False
    segs = [s for s in pu.path.split("/") if s]
    if len(segs) < 3 or segs[0] != "flights" or "-" not in segs[1]:
        return False
    fr, to = segs[1].split("-", 1)
    fr, to = [{x.upper() for x in side.split(",") if re.fullmatch(r"[A-Za-z]{3}", x)} for side in (fr, to)]  # ",nearby"
    if not fr or not to or not fr <= place_ids(a) or not to <= place_ids(b):
        return False
    dates = [s for s in segs[2:] if re.match(r"^\d{4}-\d{2}-\d{2}", s)]
    if dates != ([d1] if d2 is None else [d1, d2]):
        return False
    return sort is None or qv(pu, "sort") == sort


def kayak_url(a, b, d1, d2=None, sort=None):
    u = f"https://www.kayak.com/flights/{AIRPORTS[a][1]}-{AIRPORTS[b][1]}/{d1}" + (f"/{d2}" if d2 else "")
    return u + (f"?sort={sort}" if sort else "")


class KayakOneWay(WebT):
    name, site, split, max_steps = "web_kayak_one_way", "kayak.com", "heldout_web", 30

    def gen(self, rng):
        a, b = rng.choice(KAYAK_ROUTES)
        if rng.random() < 0.5:
            a, b = b, a
        return {"a": a, "b": b, "d1": iso(future_dates(rng)[0])}

    def goal(self, p):
        return (f"In Chrome, search kayak.com for one-way flights from {p['a']} to {p['b']} on "
                f"{nice(datetime.date.fromisoformat(p['d1']))}.")

    def match(self, pu, p):
        return kayak_match(pu, p["a"], p["b"], p["d1"])

    def pos_url(self, p):
        return kayak_url(p["a"], p["b"], p["d1"])

    def neg_urls(self, p):
        d = datetime.date.fromisoformat(p["d1"])
        return [("round trip instead", kayak_url(p["a"], p["b"], p["d1"], iso(d + datetime.timedelta(days=7)))),
                ("a day early", kayak_url(p["a"], p["b"], iso(d - datetime.timedelta(days=1)))),
                ("direction reversed", kayak_url(p["b"], p["a"], p["d1"]))]


class KayakRoundTripSort(WebT):
    name, site, split, max_steps = "web_kayak_round_trip_sort", "kayak.com", "heldout_web", 35

    def gen(self, rng):
        a, b = rng.choice(KAYAK_ROUTES)
        if rng.random() < 0.5:
            a, b = b, a
        d1, d2 = future_dates(rng, nights=(3, 14))
        return {"a": a, "b": b, "d1": iso(d1), "d2": iso(d2), "sort": rng.choice(sorted(KAYAK_SORT))}

    def goal(self, p):
        d1, d2 = datetime.date.fromisoformat(p["d1"]), datetime.date.fromisoformat(p["d2"])
        return (f"In Chrome, search kayak.com for round-trip flights from {p['a']} to {p['b']}, leaving {nice(d1)} and "
                f"returning {nice(d2)}, and sort the results by {p['sort']}.")

    def match(self, pu, p):
        return kayak_match(pu, p["a"], p["b"], p["d1"], p["d2"], KAYAK_SORT[p["sort"]])

    def pos_url(self, p):
        return kayak_url(p["a"], p["b"], p["d1"], p["d2"], KAYAK_SORT[p["sort"]])

    def neg_urls(self, p):
        other = next(k for k in sorted(KAYAK_SORT) if k != p["sort"])
        return [("default sort", kayak_url(p["a"], p["b"], p["d1"], p["d2"], "bestflight_a")),
                ("another sort", kayak_url(p["a"], p["b"], p["d1"], p["d2"], KAYAK_SORT[other])),
                ("one way, right sort", kayak_url(p["a"], p["b"], p["d1"], sort=KAYAK_SORT[p["sort"]]))]


# ================================================================ HELD-OUT: OpenStreetMap
# Coordinates: Nominatim (the geocoder openstreetmap.org's directions form uses), 2026-11-29; the UI's route for
# "Brandenburg Gate, Berlin" -> "Berlin Hauptbahnhof" carried exactly these points.
OSM_PLACES = {"Brandenburg Gate, Berlin": (52.5162699, 13.3777034), "Berlin Hauptbahnhof": (52.5246361, 13.3698610),
              "Colosseum, Rome": (41.8909421, 12.4919030), "Trevi Fountain, Rome": (41.9009778, 12.4832848),
              "Rijksmuseum, Amsterdam": (52.3598431, 4.8850395), "Anne Frank House, Amsterdam": (52.3751558, 4.8840807),
              "Eiffel Tower, Paris": (48.8582599, 2.2945006), "Arc de Triomphe, Paris": (48.8737791, 2.2950372),
              "Charles Bridge, Prague": (50.0864857, 14.4113712), "Prague Castle": (50.0908114, 14.4005225),
              "Stephansdom, Vienna": (48.2084923, 16.3731269), "Schonbrunn Palace, Vienna": (48.1849894, 16.3115684)}
OSM_PAIRS = [("Brandenburg Gate, Berlin", "Berlin Hauptbahnhof"), ("Colosseum, Rome", "Trevi Fountain, Rome"),
             ("Rijksmuseum, Amsterdam", "Anne Frank House, Amsterdam"), ("Eiffel Tower, Paris", "Arc de Triomphe, Paris"),
             ("Charles Bridge, Prague", "Prague Castle"), ("Stephansdom, Vienna", "Schonbrunn Palace, Vienna")]
OSM_MODES = {"walking": ("foot",), "cycling": ("bike", "bicycle"), "driving": ("car",)}  # engine suffixes
OSM_ENGINE = {"walking": "fossgis_osrm_foot", "cycling": "fossgis_osrm_bicycle", "driving": "fossgis_osrm_car"}  # UI ids;
# an unknown engine id is rewritten by the page to the car engine (seen in validation 2026-11-29)
OSM_Q = ["Brandenburg Gate", "Colosseum Rome", "Charles Bridge Prague", "Stephansdom Vienna", "Rijksmuseum Amsterdam",
         "Sagrada Familia Barcelona", "Acropolis Athens", "Nyhavn Copenhagen"]


def osm_route(pu):
    pts = []
    for part in qv(pu, "route").split(";"):
        try:
            la, lo = part.split(",")
            pts.append((float(la), float(lo)))
        except ValueError:
            pts.append(None)
    return pts


def osm_dir_url(a, b, mode):
    (la1, lo1), (la2, lo2) = OSM_PLACES[a], OSM_PLACES[b]
    return f"https://www.openstreetmap.org/directions?engine={OSM_ENGINE[mode]}&route={la1}%2C{lo1}%3B{la2}%2C{lo2}"


class OsmDirections(WebT):
    name, site, split, max_steps = "web_osm_directions", "openstreetmap.org", "heldout_web", 30

    def gen(self, rng):
        a, b = rng.choice(OSM_PAIRS)
        if rng.random() < 0.5:
            a, b = b, a
        return {"a": a, "b": b, "mode": rng.choice(sorted(OSM_MODES))}

    def goal(self, p):
        return f"In Chrome, use openstreetmap.org to get {p['mode']} directions from {p['a']} to {p['b']}."

    def match(self, pu, p):
        if not (on(pu.host, "openstreetmap.org") and pu.path.rstrip("/") == "/directions"):
            return False
        if qv(pu, "engine").split("_")[-1] not in OSM_MODES[p["mode"]]:
            return False
        pts = osm_route(pu)
        a, b = OSM_PLACES[p["a"]], OSM_PLACES[p["b"]]
        return len(pts) == 2 and None not in pts and km(pts[0], a) <= 1.0 and km(pts[1], b) <= 1.0 and \
            km(pts[0], a) < km(pts[0], b) and km(pts[1], b) < km(pts[1], a)  # Charles Bridge - Prague Castle: 0.9 km

    def pos_url(self, p):
        return osm_dir_url(p["a"], p["b"], p["mode"])

    def neg_urls(self, p):
        other = next(m for m in sorted(OSM_MODES) if m != p["mode"])
        return [("another mode", osm_dir_url(p["a"], p["b"], other)),
                ("from and to swapped", osm_dir_url(p["b"], p["a"], p["mode"])),
                ("only the start filled", f"https://www.openstreetmap.org/directions?engine={OSM_ENGINE[p['mode']]}"
                                          f"&route={OSM_PLACES[p['a']][0]}%2C{OSM_PLACES[p['a']][1]}%3B")]


class OsmSearch(WebT):
    name, site, split = "web_osm_search", "openstreetmap.org", "heldout_web"

    def gen(self, rng):
        return {"query": rng.choice(OSM_Q)}

    def goal(self, p):
        return f"In Chrome, search openstreetmap.org for \"{p['query']}\"."

    def match(self, pu, p):
        return on(pu.host, "openstreetmap.org") and pu.path.rstrip("/") == "/search" and \
            toks(qv(pu, "query")) == toks(p["query"])

    def _u(self, q):
        return "https://www.openstreetmap.org/search?query=" + urllib.parse.quote_plus(q)

    def pos_url(self, p):
        return self._u(p["query"])

    def neg_urls(self, p):
        other = next(x for x in OSM_Q if x != p["query"])
        return [("partial query", self._u(partial(p["query"]))),
                ("another place", self._u(other)),
                ("Google Maps instead", "https://www.google.com/maps/search/" + urllib.parse.quote_plus(p["query"]))]


# ================================================================ HELD-OUT: Vimeo (DROPPED: Cloudflare wall, see top)
VIMEO_Q = ["time lapse", "short film", "drone footage", "music video", "stop motion", "documentary", "skateboarding",
           "northern lights"]
VIMEO_SORT = {"Recently uploaded": "latest_desc", "Most popular": "popularity_desc", "Longest": "duration_desc",
              "Shortest": "duration_asc"}


def vimeo_url(q, sort=None):
    return "https://vimeo.com/search?type=clip&q=" + urllib.parse.quote_plus(q) + (f"&sort={sort}" if sort else "")


class VimeoSort(WebT):
    name, site, split = "web_vimeo_search_sort", "vimeo.com", "heldout_web"

    def gen(self, rng):
        return {"query": rng.choice(VIMEO_Q), "sort": rng.choice(sorted(VIMEO_SORT))}

    def goal(self, p):
        return f"In Chrome, search vimeo.com for videos of \"{p['query']}\" and sort them by \"{p['sort']}\"."

    def match(self, pu, p):
        return on(pu.host, "vimeo.com") and pu.path.rstrip("/") == "/search" and toks(qv(pu, "q")) == toks(p["query"]) \
            and qv(pu, "sort") == VIMEO_SORT[p["sort"]]

    def pos_url(self, p):
        return vimeo_url(p["query"], VIMEO_SORT[p["sort"]])

    def neg_urls(self, p):
        other = next(k for k in sorted(VIMEO_SORT) if k != p["sort"])
        return [("search, relevance order", vimeo_url(p["query"])),
                ("another sort", vimeo_url(p["query"], VIMEO_SORT[other])),
                ("partial query, right sort", vimeo_url(partial(p["query"]), VIMEO_SORT[p["sort"]]))]


# ================================================================ registry
WEB_TEMPLATES = [c() for c in [
    AmazonSort, AmazonRatingSort, BookingSearch, BookingSort, YouTubeDate, YouTubeType, WikiLanguage, WikiHistory,
    MapsDirections, MapsPlace, GithubSort, GithubLanguage, ImdbCast, ImdbTrivia, DdgImageColor, DdgTime, BbcSection,
    BbcSearch, GFlightsOneWay, GFlightsRoundTrip,                       # train (10 sites)
    KayakOneWay, KayakRoundTripSort, OsmDirections, OsmSearch]]         # heldout_web (2 sites)
WEB_BY_NAME = {t.name: t for t in WEB_TEMPLATES}

# Same format as tasks.SPEC: (parts of the recorded device state the task may change, expected-state function).
# Web tasks change nothing recorded, so everything must stay as it was after setup.
WEB_SPEC = {t.name: (set(), None) for t in WEB_TEMPLATES}

for _t in WEB_TEMPLATES:
    _t.touches = set(WEB_SPEC[_t.name][0])
