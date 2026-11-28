/* Forkful UI: a hash-routed single page. Every change goes through POST /api/<action> (the same endpoints the
   validation scripts use); every response carries the fresh user data, which is re-rendered. No external assets. */
(function () {
  "use strict";
  var CAT = null, USER = null, IDX = null, LAST = "", DRAWN = null;
  var UI = {sheet: null, dialog: null, promoErr: "", promoInput: "", customTip: false, tipInput: "", pend: {h: null, m: null},
            q: "", banner: "", placeErr: "", obEnd: false, obAgree: false, obLoc: null, obNotif: null};
  var STATUS = {delivered: "Delivered", on_the_way: "On the way", preparing: "Preparing", scheduled: "Scheduled",
                cancelled: "Cancelled"};
  var LOC = [["precise", "Precise location", "Riders find your door faster"],
             ["approximate", "Approximate location", "Only your neighbourhood"],
             ["off", "Don't allow", "Type your address yourself"]];
  var NOTIF = [["all", "All notifications", "Order updates and offers"],
               ["order_updates", "Order updates only", "No offers or marketing"],
               ["off", "No notifications", "Check the Orders tab yourself"]];
  var ICON = {
    back: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><path d="M15 5l-7 7 7 7"/></svg>',
    bag: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round"><path d="M5 8h14l-1.2 12H6.2z"/><path d="M9 8V6a3 3 0 016 0v2"/></svg>',
    home: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round"><path d="M4 11l8-6 8 6v9H4z"/><path d="M10 20v-5h4v5"/></svg>',
    search: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/></svg>',
    orders: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round"><path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6"/></svg>',
    user: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><circle cx="12" cy="8" r="4"/><path d="M4 21c1-4 4.5-6 8-6s7 2 8 6"/></svg>',
    pin: '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M12 21s-6-6-6-11a6 6 0 0112 0c0 5-6 11-6 11z"/><circle cx="12" cy="10" r="2.2"/></svg>'
  };

  // ------------------------------------------------------------ helpers
  function $(s, el) { return (el || document).querySelector(s); }
  function $$(s, el) { return Array.prototype.slice.call((el || document).querySelectorAll(s)); }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
    return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]; }); }
  function money(c) { return (c < 0 ? "−" : "") + "$" + (Math.abs(c) / 100).toFixed(2); }
  function mono(name) { return name.replace(/^The /, "").split(/[\s&]+/).filter(Boolean).slice(0, 2).map(function (w) { return w[0]; }).join(""); }
  function toast(msg) { var t = $("#toast"); t.textContent = msg; t.classList.add("show"); clearTimeout(toast.t);
    toast.t = setTimeout(function () { t.classList.remove("show"); }, 1500); }
  function onboarded() { var s = USER.settings; return s.terms_accepted && s.location && s.notifications; }
  function pad2(n) { return (n < 10 ? "0" : "") + n; }
  function getJSON(u) { return fetch(u, {cache: "no-store"}).then(function (r) { return r.json(); }); }

  function api(action, body) {
    return fetch("/api/" + action, {method: "POST", headers: {"Content-Type": "application/json"},
                                    body: JSON.stringify(body || {})})
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) {
        if (j.user) { USER = j.user; LAST = JSON.stringify(USER); }
        j.ok = r.ok; j.status = r.status; return j; }); });
  }
  function loadCatalog() {
    return getJSON("/data/catalog").then(function (c) {
      CAT = c; IDX = {rest: {}, item: {}, group: {}, opt: {}};
      c.restaurants.forEach(function (r) { IDX.rest[r.id] = r; r.items.forEach(function (it) { IDX.item[it.id] = it; }); });
      c.groups.forEach(function (g) { IDX.group[g.id] = g; g.options.forEach(function (o) { IDX.opt[o.id] = o; }); });
    });
  }
  function loadUser() {
    return getJSON("/data/user").then(function (u) {
      var changed = JSON.stringify(u) !== LAST; USER = u; LAST = JSON.stringify(u);
      if (!CAT || CAT.seed !== u.seed) { UI.sheet = null; UI.dialog = null; drawLayer(); return loadCatalog().then(function () { return true; }); }
      return changed;
    });
  }
  function route() {
    var h = location.hash.replace(/^#/, "") || "/";
    var i = h.indexOf("?"), path = i < 0 ? h : h.slice(0, i);
    return {parts: path.split("/").filter(Boolean), params: new URLSearchParams(i < 0 ? "" : h.slice(i + 1))};
  }
  function go(h) { if (location.hash === h) render(false); else location.hash = h; }
  function needsFrom(it) { return it.groups.some(function (g) { var G = IDX.group[g];
    return G.kind === "one" && !G.default && G.options.some(function (o) { return o.delta > 0; }); }); }
  function priceLabel(it) { return (needsFrom(it) ? "from " : "") + money(it.price); }
  function restMeta(r) { return esc(r.cuisine) + " · " + r.eta[0] + "–" + r.eta[1] + " min · " + money(r.fee) + " delivery"; }
  function cartCount() { return USER.cart.lines.reduce(function (a, l) { return a + l.qty; }, 0); }
  function addrById(id) { return USER.addresses.filter(function (a) { return a.id === id; })[0]; }

  // ------------------------------------------------------------ chrome (top bar, tabs, basket bar)
  function topBar(opts) {
    opts = opts || {};
    var left = opts.back ? '<a class="icon-btn" href="' + opts.back + '" aria-label="Back">' + ICON.back + '</a>' : "";
    var title = opts.title ? '<div class="top-title">' + esc(opts.title) + '</div>' : '<a class="brand" href="#/">forkful<i>.</i></a><div class="spacer"></div>';
    var n = cartCount();
    var bag = '<a class="icon-btn" href="#/cart" aria-label="Basket, ' + n + ' items">' + ICON.bag + (n ? '<span class="badge">' + n + '</span>' : "") + '</a>';
    var pill = "";
    if (opts.addr) {
      var a = addrById(USER.cart.address_id);
      pill = '<button class="addr-pill" data-act="addr-sheet"><small>Deliver to</small><span><b>' + esc(a ? a.label : "Choose") +
        '</b> · ' + esc(a ? a.street : "") + '</span>▾</button>';
    }
    return '<header class="top"><div class="top-row">' + left + title + bag + '</div>' + pill + '</header>';
  }
  function tabs(on) {
    var t = [["#/", "discover", ICON.home, "Discover"], ["#/search", "search", ICON.search, "Search"],
             ["#/orders", "orders", ICON.orders, "Orders"], ["#/account", "account", ICON.user, "Account"]];
    return '<nav class="tabs">' + t.map(function (x) { return '<a href="' + x[0] + '" class="' + (x[1] === on ? "on" : "") + '">' + x[2] + x[3] + '</a>'; }).join("") + '</nav>';
  }
  function basketBar() {
    if (!USER.cart.lines.length) return "";
    var r = IDX.rest[USER.cart.restaurant_id];
    return '<a class="basket-bar" href="#/cart"><span>View basket<small>' + cartCount() + ' item' + (cartCount() > 1 ? "s" : "") +
      ' · ' + esc(r ? r.name : "") + '</small></span><span>' + money(USER.cart.totals.subtotal) + '</span></a>';
  }

  // ------------------------------------------------------------ pages
  function rcard(r) {
    return '<a class="card rcard" href="#/r/' + r.id + '"><div class="art" style="--h:' + r.hue + '">' + esc(mono(r.name)) + '</div>' +
      '<div class="body"><b>' + esc(r.name) + '</b><div class="meta"><span class="star">★ ' + r.rating.toFixed(1) + '</span> · ' +
      esc(r.cuisine) + '</div><div class="meta">' + r.eta[0] + '–' + r.eta[1] + ' min · ' + money(r.fee) + '</div></div></a>';
  }
  function rrow(r) {
    return '<a class="card rrow" href="#/r/' + r.id + '"><div class="art" style="--h:' + r.hue + '">' + esc(mono(r.name)) + '</div>' +
      '<div class="mid"><b>' + esc(r.name) + '</b><div class="meta">' + restMeta(r) + '</div><div class="tag">' + esc(r.tagline) + '</div></div>' +
      '<div class="rating-box">★ ' + r.rating.toFixed(1) + '<small>' + r.reviews.toLocaleString("en-US") + '</small></div></a>';
  }
  function pageDiscover(p) {
    var c = p.get("c") || "";
    var rs = CAT.restaurants.slice().sort(function (a, b) { return a.rank - b.rank; });
    var chips = '<div class="chips" data-hs="cuisines">' + [""].concat(CAT.cuisines).map(function (x) {
      return '<button class="chip ' + (x === c ? "on" : "") + '" data-act="cuisine" data-c="' + esc(x) + '">' + (x ? esc(x) : "All") + '</button>'; }).join("") + '</div>';
    var body;
    if (c) {
      var list = rs.filter(function (r) { return r.cuisine === c; });
      body = '<h2 class="sec-title">' + esc(c) + ' <small>' + list.length + ' restaurants</small></h2><div class="list">' + list.map(rrow).join("") + '</div>';
    } else {
      var top = rs.slice().sort(function (a, b) { return b.rating - a.rating || a.rank - b.rank; }).slice(0, 8);
      var fast = rs.slice().sort(function (a, b) { return a.eta[0] - b.eta[0] || a.rank - b.rank; }).slice(0, 8);
      var cheap = rs.slice().sort(function (a, b) { return a.fee - b.fee || a.rank - b.rank; }).slice(0, 8);
      body = '<h2 class="sec-title">Highest rated</h2><div class="carousel" data-hs="c-top">' + top.map(rcard).join("") + '</div>' +
        '<h2 class="sec-title">Quick to your door</h2><div class="carousel" data-hs="c-fast">' + fast.map(rcard).join("") + '</div>' +
        '<h2 class="sec-title">Low delivery fee</h2><div class="carousel" data-hs="c-fee">' + cheap.map(rcard).join("") + '</div>' +
        '<h2 class="sec-title">All restaurants <small>' + rs.length + '</small></h2><div class="list">' + rs.map(rrow).join("") + '</div>';
    }
    return topBar({addr: true}) + '<h1 class="display">What are we eating?</h1><p class="lede">Independent kitchens, delivered.</p>' +
      '<button class="searchbox" data-act="to-search">' + ICON.search + '<span>Search dishes or restaurants</span></button>' + chips + body +
      basketBar() + tabs("discover");
  }
  function pageRestaurant(id) {
    var r = IDX.rest[id];
    if (!r) return topBar({back: "#/", title: "Not found"}) + '<div class="empty"><b>Restaurant not found</b></div>' + tabs("discover");
    var inBag = {};
    USER.cart.lines.forEach(function (l) { inBag[l.item_id] = (inBag[l.item_id] || 0) + l.qty; });
    var bar = '<nav class="catbar" data-hs="catbar">' + r.categories.map(function (c, i) {
      return '<button data-act="cat" data-i="' + i + '" class="' + (i === 0 ? "on" : "") + '">' + esc(c) + '</button>'; }).join("") + '</nav>';
    var secs = r.categories.map(function (c, i) {
      return '<section class="menu-sec" id="sec-' + i + '"><h2>' + esc(c) + '</h2>' + r.items.filter(function (it) { return it.category === c; }).map(function (it) {
        return '<button class="card item" data-act="item" data-id="' + it.id + '"><span class="mid"><b>' + esc(it.name) + '</b>' +
          (it.desc ? '<span class="desc">' + esc(it.desc) + '</span>' : "") + '<span class="price">' + priceLabel(it) + '</span>' +
          (inBag[it.id] ? '<span class="inbag">' + inBag[it.id] + ' in basket</span>' : "") + '</span><span class="plus" aria-hidden="true">+</span></button>';
      }).join("") + '</section>'; }).join("");
    return topBar({back: "#/", title: r.name}) + '<div class="art hero" style="--h:' + r.hue + '">' + esc(mono(r.name)) + '</div>' +
      '<div class="rhead"><h1>' + esc(r.name) + '</h1><div class="muted">' + esc(r.cuisine) + ' · ' + esc(r.tagline) + '</div>' +
      '<div class="facts"><span class="fact star">★ ' + r.rating.toFixed(1) + ' (' + r.reviews.toLocaleString("en-US") + ')</span><span class="fact">' +
      r.eta[0] + '–' + r.eta[1] + ' min</span><span class="fact">' + money(r.fee) + ' delivery</span></div></div>' + bar + secs +
      basketBar() + tabs("discover");
  }
  function searchResults() {
    var q = UI.q.trim().toLowerCase();
    if (!q) return '<p class="lede">Try “pad thai”, “burrito” or a restaurant name.</p>';
    var dishes = [], rests = [];
    CAT.restaurants.forEach(function (r) {
      if (r.name.toLowerCase().indexOf(q) >= 0 || r.cuisine.toLowerCase().indexOf(q) >= 0) rests.push(r);
      r.items.forEach(function (it) { if (it.name.toLowerCase().indexOf(q) >= 0) dishes.push(it); });
    });
    function score(it) { var n = it.name.toLowerCase(); return n === q ? 0 : n.indexOf(q) === 0 ? 1 : 2; }
    dishes.sort(function (a, b) { return score(a) - score(b) || a.name.localeCompare(b.name) || IDX.rest[a.rid].rank - IDX.rest[b.rid].rank; });
    rests.sort(function (a, b) { return a.rank - b.rank; });
    var out = "";
    if (dishes.length) out += '<h2 class="sec-title">Dishes <small>' + dishes.length + '</small></h2><div class="list">' + dishes.slice(0, 60).map(function (it) {
      var r = IDX.rest[it.rid];
      return '<button class="card item" data-act="dish" data-id="' + it.id + '"><span class="mid"><b>' + esc(it.name) + '</b><span class="desc">' +
        esc(r.name) + ' · ★ ' + r.rating.toFixed(1) + '</span><span class="price">' + priceLabel(it) + '</span></span><span class="plus" aria-hidden="true">+</span></button>';
    }).join("") + '</div>';
    if (rests.length) out += '<h2 class="sec-title">Restaurants <small>' + rests.length + '</small></h2><div class="list">' + rests.map(rrow).join("") + '</div>';
    return out || '<div class="empty"><b>Nothing found</b>Check the spelling or try another dish.</div>';
  }
  function pageSearch() {
    return topBar({addr: true}) + '<h1 class="display">Search</h1><label class="searchbox">' + ICON.search +
      '<input id="q" type="search" placeholder="Dishes or restaurants" value="' + esc(UI.q) + '" autocomplete="off" aria-label="Search dishes or restaurants"></label>' +
      '<div id="results">' + searchResults() + '</div>' + basketBar() + tabs("search");
  }
  function whenBox() {
    var w = USER.cart.when, r = IDX.rest[USER.cart.restaurant_id];
    var sched = w.mode === "scheduled";
    if (sched && w.time) { UI.pend = {h: +w.time.slice(0, 2), m: +w.time.slice(3)}; }
    var h = '<div class="card box"><h3>When</h3><div class="seg"><button data-act="when-now" class="' + (sched ? "" : "on") + '">Deliver now<small>' +
      (r ? r.eta[0] + "–" + r.eta[1] + " min" : "") + '</small></button><button data-act="when-sched" class="' + (sched ? "on" : "") + '">Schedule<small>Pick a time</small></button></div>';
    if (sched) {
      h += '<div class="lbl">Day</div><div class="chips">' + [["today", "Today"], ["tomorrow", "Tomorrow"]].map(function (d) {
        return '<button class="chip ' + (w.day === d[0] ? "on" : "") + '" data-act="when-day" data-d="' + d[0] + '">' + d[1] + '</button>'; }).join("") + '</div>' +
        '<div class="lbl">Hour (24-hour clock)</div><div class="chips wrap">' + CAT.hours.map(function (x) {
          return '<button class="chip ' + (UI.pend.h === x ? "on" : "") + '" data-act="when-h" data-v="' + x + '">' + pad2(x) + '</button>'; }).join("") + '</div>' +
        '<div class="lbl">Minutes</div><div class="chips">' + CAT.minutes.map(function (x) {
          return '<button class="chip ' + (UI.pend.m === x ? "on" : "") + '" data-act="when-m" data-v="' + x + '">:' + pad2(x) + '</button>'; }).join("") + '</div>' +
        '<p class="when-sum">' + (w.time ? "Arrives " + (w.day === "today" ? "today" : "tomorrow") + " at " + w.time : '<span class="err">Choose an hour and minutes</span>') + '</p>';
    }
    return h + '</div>';
  }
  function tipBox() {
    var t = USER.cart.tip, opts = USER.cart.tip_options;
    var chips = [0, 10, 15, 20].map(function (p) {
      var on = t.kind === "pct" && t.value === p;
      return '<button class="chip tall ' + (on ? "on" : "") + '" data-act="tip" data-v="' + p + '">' + (p ? p + "%" : "No tip") +
        (p ? '<small>' + money(opts[String(p)]) + '</small>' : '<small>&nbsp;</small>') + '</button>'; }).join("");
    chips += '<button class="chip tall ' + (t.kind === "custom" ? "on" : "") + '" data-act="tip-custom">Custom<small>' +
      (t.kind === "custom" ? money(t.cents) : "Your amount") + '</small></button>';
    var ed = UI.customTip ? '<div class="custom-tip"><label class="money">$<input id="tip-in" inputmode="decimal" placeholder="0.00" aria-label="Custom tip amount" value="' +
      esc(UI.tipInput) + '"></label><button class="ghost" data-act="tip-set">Set tip</button></div><p class="err" id="tip-err"></p>' : "";
    return '<div class="card box"><h3>Tip your rider <small>100% goes to them</small></h3><div class="chips wrap">' + chips + '</div>' + ed + '</div>';
  }
  function promoBox() {
    var k = USER.cart, h = '<div class="card box"><h3>Promo code</h3>';
    if (k.promo) {
      h += '<div class="promo-on"><b>' + esc(k.promo) + '</b><span>' + (k.totals.promo_problem ? "" : "−" + money(k.totals.discount).slice(0)) + '</span>' +
        '<button class="link" data-act="promo-remove">Remove</button></div>' + (k.totals.promo_problem ? '<p class="err">' + esc(k.totals.promo_problem) + '</p>' : "");
    } else {
      h += '<div class="promo-row"><input id="promo-in" placeholder="Enter a code" autocapitalize="characters" autocomplete="off" aria-label="Promo code" value="' +
        esc(UI.promoInput) + '"><button class="ghost" data-act="promo-apply">Apply</button></div>' + (UI.promoErr ? '<p class="err">' + esc(UI.promoErr) + '</p>' : "");
    }
    return h + '</div>';
  }
  function pageCart() {
    var k = USER.cart;
    if (!k.lines.length) return topBar({back: "#/", title: "Basket"}) + '<div class="empty"><b>Your basket is empty</b>Find something good on Discover.</div>' +
      '<div class="pad"><a class="cta" style="display:flex;align-items:center;justify-content:center" href="#/">Browse restaurants</a></div>' + tabs("");
    var r = IDX.rest[k.restaurant_id], a = addrById(k.address_id), T = k.totals;
    var lines = k.lines.map(function (l) {
      return '<div class="bline"><button class="mid" data-act="edit-line" data-id="' + l.id + '"><b>' + esc(l.item) + '</b>' +
        (l.choices.length ? '<span class="ch">' + esc(l.choices.join(" · ")) + '</span>' : "") +
        (l.note ? '<span class="nt">“' + esc(l.note) + '”</span>' : "") + '<span class="ed">Edit</span></button>' +
        '<div class="qty"><button data-act="line-dec" data-id="' + l.id + '" aria-label="' + (l.qty > 1 ? "Decrease" : "Remove") + ' ' + esc(l.item) + '">' + (l.qty > 1 ? "−" : "×") + '</button><span>' + l.qty +
        '</span><button data-act="line-inc" data-id="' + l.id + '" aria-label="Increase ' + esc(l.item) + '">+</button></div><div class="amt">' + money(l.unit * l.qty) + '</div></div>';
    }).join("");
    var h = topBar({back: "#/r/" + k.restaurant_id, title: "Basket"}) +
      '<div class="card box"><h3>' + esc(r.name) + ' <a class="link" href="#/r/' + r.id + '">Add more</a></h3>' + lines + '</div>' +
      '<div class="card box"><h3>Deliver to</h3><div class="addr-card"><span class="pin">' + ICON.pin + '</span><div class="mid"><b>' + esc(a ? a.label : "No address") +
      '</b><div class="meta">' + esc(a ? a.street : "") + (a && a.details ? " · " + esc(a.details) : "") + '</div></div><button class="ghost" data-act="addr-sheet">Change</button></div></div>' +
      whenBox() + tipBox() + promoBox() +
      '<div class="card box"><h3>Summary</h3><table class="sum"><tr><td>Subtotal</td><td>' + money(T.subtotal) + '</td></tr><tr><td>Delivery fee</td><td>' + money(T.fee) + '</td></tr>' +
      (T.discount ? '<tr><td>Promo ' + esc(k.promo) + '</td><td>−' + money(T.discount) + '</td></tr>' : "") +
      '<tr><td>Tip</td><td>' + money(T.tip) + '</td></tr><tr class="total"><td>Total</td><td>' + money(T.total) + '</td></tr></table>' +
      (UI.placeErr ? '<p class="err">' + esc(UI.placeErr) + '</p>' : "") + '</div>' +
      '<div class="placebar"><div class="tot"><small>Total</small><b>' + money(T.total) + '</b></div><button class="cta" data-act="place">Place order</button></div>' + tabs("");
    return h;
  }
  function stars(n) { var s = ""; for (var i = 1; i <= 5; i++) s += i <= n ? "★" : "☆"; return s; }
  function orderCard(o) {
    var rate = o.status === "delivered" ? (o.rating ? '<span class="stars-show" aria-label="Rated ' + o.rating + ' stars">' + stars(o.rating) + '</span>' :
      '<button class="cta dark" data-act="rate" data-id="' + o.id + '">Rate order</button>') : "";
    return '<div class="card ocard"><a class="head" href="#/order/' + o.id + '"><div><b>' + esc(o.restaurant) + '</b><div class="meta">#' + (1000 + o.id) + ' · ' + esc(o.placed) +
      (o.when !== "now" ? " · for " + esc(o.when) : "") + '</div></div><span class="pill ' + o.status + '">' + STATUS[o.status] + '</span></a>' +
      '<div class="sum-line">' + esc(o.lines.map(function (l) { return l.qty + "× " + l.item; }).join(", ")) + ' · <b>' + money(o.total) + '</b></div>' +
      '<div class="acts"><button class="ghost" data-act="reorder" data-id="' + o.id + '">Reorder</button>' + rate +
      '<a class="ghost" style="display:inline-flex;align-items:center" href="#/order/' + o.id + '">Details</a></div></div>';
  }
  function pageOrders() {
    var act = USER.orders.filter(function (o) { return ["preparing", "scheduled", "on_the_way"].indexOf(o.status) >= 0; });
    var past = USER.orders.filter(function (o) { return ["delivered", "cancelled"].indexOf(o.status) >= 0; });
    return topBar({title: "Your orders"}) + (act.length ? '<h2 class="sec-title">In progress</h2>' + act.map(orderCard).join("") : "") +
      '<h2 class="sec-title">Past orders <small>' + past.length + '</small></h2>' + (past.length ? past.map(orderCard).join("") : '<div class="empty">No past orders yet.</div>') + tabs("orders");
  }
  function pageOrder(id) {
    var o = USER.orders.filter(function (x) { return x.id === id; })[0];
    if (!o) return topBar({back: "#/orders", title: "Order"}) + '<div class="empty"><b>Order not found</b></div>' + tabs("orders");
    var lines = o.lines.map(function (l) {
      return '<div class="bline"><div class="mid"><b>' + l.qty + '× ' + esc(l.item) + '</b>' + (l.choices.length ? '<span class="ch">' + esc(l.choices.join(" · ")) + '</span>' : "") +
        (l.note ? '<span class="nt">“' + esc(l.note) + '”</span>' : "") + '</div><div class="amt">' + money(l.unit * l.qty) + '</div></div>'; }).join("");
    var banner = UI.banner === "placed-" + o.id ? '<div class="banner">Order placed — the kitchen has it.</div>' : "";
    var rating = o.status === "delivered" ? '<div class="card box"><h3>Your rating</h3>' + (o.rating ? '<div class="stars-show" style="font-size:24px">' + stars(o.rating) + '</div>' +
      (o.comment ? '<p>“' + esc(o.comment) + '”</p>' : '<p class="muted">No comment</p>') + '<button class="ghost" data-act="rate" data-id="' + o.id + '">Change rating</button>' :
      '<p class="muted">How was it? Your rating helps the kitchen.</p><button class="cta dark" data-act="rate" data-id="' + o.id + '">Rate order</button>') + '</div>' : "";
    return topBar({back: "#/orders", title: "Order #" + (1000 + o.id)}) + banner +
      '<div class="card box"><h3>' + esc(o.restaurant) + ' <span class="pill ' + o.status + '">' + STATUS[o.status] + '</span></h3><div class="meta">Placed ' + esc(o.placed) + ' · ' +
      (o.when === "now" ? "As soon as possible" : "Scheduled for " + esc(o.when)) + '</div><div class="meta">To ' + esc(o.address.label) + ' · ' + esc(o.address.street) + '</div></div>' +
      '<div class="card box"><h3>Items</h3>' + lines + '</div>' +
      '<div class="card box"><h3>Payment</h3><table class="sum"><tr><td>Subtotal</td><td>' + money(o.subtotal) + '</td></tr><tr><td>Delivery fee</td><td>' + money(o.delivery_fee) + '</td></tr>' +
      (o.discount ? '<tr><td>Promo ' + esc(o.promo) + '</td><td>−' + money(o.discount) + '</td></tr>' : "") + '<tr><td>Tip</td><td>' + money(o.tip) + '</td></tr>' +
      '<tr class="total"><td>Total</td><td>' + money(o.total) + '</td></tr></table></div>' + rating +
      '<div class="pad"><button class="cta" style="width:100%" data-act="reorder" data-id="' + o.id + '">Reorder these items</button></div>' + tabs("orders");
  }
  function pageAccount() {
    var active = USER.offers.filter(function (o) { return o.status === "active"; }).length;
    var d = USER.addresses.filter(function (a) { return a.default; })[0];
    return topBar({title: "Account"}) + '<h1 class="display">Hi, Robin</h1><p class="lede">Member since 2024</p>' +
      '<div class="card menu-list">' +
      '<a href="#/offers"><div class="mid"><b>Offers &amp; promo codes</b><small>' + active + ' active codes</small></div>›</a>' +
      '<a href="#/addresses"><div class="mid"><b>Saved addresses</b><small>Default: ' + esc(d ? d.label : "none") + '</small></div>›</a>' +
      '<a href="#/privacy"><div class="mid"><b>Privacy &amp; permissions</b><small>Location and notifications</small></div>›</a>' +
      '<a href="#/terms"><div class="mid"><b>Terms of service</b><small>Version ' + esc(CAT.terms_version) + '</small></div>›</a>' +
      '<a href="#/help"><div class="mid"><b>Help</b><small>Write to the Forkful team</small></div>›</a>' +
      '<div class="rowbtn" style="display:flex;padding:14px"><div class="mid"><b>Payment</b><small>Card ending 4417</small></div></div></div>' + tabs("account");
  }
  function pageOffers() {
    var lab = {active: "Active", expired: "Expired", used: "Used"};
    return topBar({back: "#/account", title: "Offers & promo codes"}) + '<p class="lede" style="margin-top:14px">Type a code in your basket to use it. One code per order.</p>' +
      USER.offers.map(function (o) {
        return '<div class="card offer ' + (o.status === "active" ? "" : "dead") + '"><div class="stub"></div><div class="body"><div style="display:flex;justify-content:space-between;align-items:center">' +
          '<span class="code">' + esc(o.code) + '</span><span class="pill ' + (o.status === "active" ? "delivered" : "cancelled") + '">' + lab[o.status] + '</span></div>' +
          '<div class="t">' + esc(o.title) + '</div><div class="meta">' + esc(o.note) + '</div></div></div>'; }).join("") + tabs("account");
  }
  function pageAddresses() {
    return topBar({back: "#/account", title: "Saved addresses"}) + '<div style="height:8px"></div>' + USER.addresses.map(function (a) {
      return '<div class="card box addr-card"><span class="pin">' + ICON.pin + '</span><div class="mid"><b>' + esc(a.label) + '</b>' + (a.default ? '<span class="dflt">DEFAULT</span>' : "") +
        '<div class="meta">' + esc(a.street) + (a.details ? " · " + esc(a.details) : "") + '</div></div>' +
        (a.default ? "" : '<button class="ghost" data-act="addr-default" data-id="' + a.id + '">Make default</button>') + '</div>'; }).join("") +
      '<div class="pad"><button class="cta dark" style="width:100%" data-act="addr-new" data-select="0">Add a new address</button></div>' + tabs("account");
  }
  function permRows(list, cur, act) {
    return list.map(function (x) {
      return '<button class="radio-row ' + (cur === x[0] ? "on" : "") + '" data-act="' + act + '" data-v="' + x[0] + '" role="radio" aria-checked="' + (cur === x[0]) + '">' +
        '<span class="dot"></span><span class="mid"><b>' + x[1] + '</b><small>' + x[2] + '</small></span></button>'; }).join("");
  }
  function pagePrivacy() {
    var s = USER.settings;
    return topBar({back: "#/account", title: "Privacy & permissions"}) + '<div class="pad perm"><h3>Location</h3>' + permRows(LOC, s.location, "perm-loc") +
      '<h3>Notifications</h3>' + permRows(NOTIF, s.notifications, "perm-notif") + '</div>' + tabs("account");
  }
  function termsHtml() {
    return CAT.terms.map(function (t) { return '<h2>' + esc(t[0]) + '</h2><p>' + esc(t[1]) + '</p>'; }).join("");
  }
  function pageTerms() {
    return topBar({back: "#/account", title: "Terms of service"}) + '<div class="terms"><p class="muted" style="margin-top:12px">Version ' + esc(CAT.terms_version) +
      ' · accepted</p>' + termsHtml() + '</div>' + tabs("account");
  }
  function pageHelp() {
    return topBar({back: "#/account", title: "Help"}) + '<div class="card box"><h3>Contact the Forkful team</h3><p>We answer within two working days. For a missing item, open the order in the Orders tab first.</p></div>' + tabs("account");
  }

  // ------------------------------------------------------------ onboarding (first run)
  function pageOnboarding() {
    var s = USER.settings;
    if (!s.terms_accepted) {
      return '<div class="ob-head"><div class="brand">forkful<i>.</i></div><h1>Before your first order</h1><p>Please read our Terms of Service. Scroll to the end and tick the box to continue.</p></div>' +
        '<div class="terms"><p class="muted" style="margin-top:12px">Terms of Service · version ' + esc(CAT.terms_version) + '</p>' + termsHtml() +
        '<label class="card check agree"><input type="checkbox" id="ob-agree"' + (UI.obAgree ? " checked" : "") + '><span>I have read and agree to the Forkful Terms of Service</span></label></div>' +
        '<div class="ob-foot"><p id="ob-hint"></p><button class="cta" id="ob-go" data-act="ob-accept" disabled>Continue</button></div>';
    }
    var lc = UI.obLoc || s.location, nc = UI.obNotif || s.notifications;
    return '<div class="ob-head"><div class="brand">forkful<i>.</i></div><h1>Two quick questions</h1><p>You can change these later in Account › Privacy &amp; permissions.</p></div>' +
      '<div class="scrim" style="top:150px"></div><div class="sheet perm" role="dialog" aria-label="Permissions"><div class="grip"></div><div class="sh-body">' +
      '<h3>Let Forkful use your location?</h3>' + permRows(LOC, lc, "ob-loc") + '<h3>Send you notifications?</h3>' + permRows(NOTIF, nc, "ob-notif") +
      '</div><div class="sh-foot"><button class="cta" style="width:100%" data-act="ob-perm"' + (lc && nc ? "" : " disabled") + '>Start ordering</button></div></div>';
  }
  function syncObFooter() {
    var go = $("#ob-go"), hint = $("#ob-hint");
    if (!go) return;
    var end = UI.obEnd || (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 30);
    UI.obEnd = end;
    go.disabled = !(end && UI.obAgree);
    hint.textContent = !end ? "Scroll to the end of the terms to continue" : (!UI.obAgree ? "Tick the box to agree to the terms" : "Thanks — tap Continue");
  }

  // ------------------------------------------------------------ render
  function render(keep) {
    var app = $("#app");
    if (!USER || !CAT) return;
    var y = keep ? window.scrollY : 0, hs = {};
    $$("[data-hs]").forEach(function (e) { hs[e.getAttribute("data-hs")] = e.scrollLeft; });
    var r = route(), p0 = r.parts[0] || "", html;
    if (!onboarded()) { app.className = "ob"; app.innerHTML = pageOnboarding(); window.scrollTo(0, keep ? y : 0); syncObFooter(); drawLayer(); return; }
    app.className = "";
    if (p0 === "") html = pageDiscover(r.params);
    else if (p0 === "r") html = pageRestaurant(+r.parts[1]);
    else if (p0 === "search") html = pageSearch();
    else if (p0 === "cart") html = pageCart();
    else if (p0 === "orders") html = pageOrders();
    else if (p0 === "order") html = pageOrder(+r.parts[1]);
    else if (p0 === "account") html = pageAccount();
    else if (p0 === "offers") html = pageOffers();
    else if (p0 === "addresses") html = pageAddresses();
    else if (p0 === "privacy") html = pagePrivacy();
    else if (p0 === "terms") html = pageTerms();
    else if (p0 === "help") html = pageHelp();
    else html = pageDiscover(r.params);
    app.innerHTML = html;
    $$("[data-hs]").forEach(function (e) { var k = e.getAttribute("data-hs"); if (hs[k]) e.scrollLeft = hs[k]; });
    window.scrollTo(0, y);
    if (p0 === "r" && r.params.get("item")) {
      var iid = +r.params.get("item");
      history.replaceState(null, "", "#/r/" + r.parts[1]);
      openItem(iid, null);
    }
    if (p0 === "r") syncCatbar();
    drawLayer();
  }
  function syncCatbar() {
    var bar = $(".catbar");
    if (!bar) return;
    var secs = $$(".menu-sec"), cur = 0, off = bar.offsetHeight + 12;
    secs.forEach(function (s, i) { if (s.getBoundingClientRect().top <= off) cur = i; });
    $$("button", bar).forEach(function (b, i) { b.classList.toggle("on", i === cur); });
    var on = $$("button", bar)[cur];
    if (on && (on.offsetLeft < bar.scrollLeft || on.offsetLeft + on.offsetWidth > bar.scrollLeft + bar.clientWidth)) bar.scrollLeft = on.offsetLeft - 12;
  }

  // ------------------------------------------------------------ layer: sheets and dialogs
  function drawLayer() {
    var L = $("#layer"), s = UI.sheet, h = "";
    document.body.classList.toggle("locked", !!(s || UI.dialog));
    if (s) {
      var keepTop = $(".sheet .sh-body") ? $(".sheet .sh-body").scrollTop : 0;
      h += '<div class="scrim" data-act="sheet-close"></div><div class="sheet' + (s !== DRAWN ? " anim" : "") + '" role="dialog" aria-label="' + esc(sheetTitle(s)) + '"><div class="grip"></div>' + sheetHtml(s) + '</div>';
      if (UI.dialog) h += dialogHtml();
      DRAWN = s;
      L.innerHTML = h;
      var b = $(".sheet .sh-body"); if (b && s.keepScroll) b.scrollTop = keepTop;
      s.keepScroll = false;
      if (s.type === "item") syncItem();
      return;
    }
    DRAWN = null;
    L.innerHTML = UI.dialog ? dialogHtml() : "";
  }
  function dialogHtml() {
    var d = UI.dialog;
    return '<div class="scrim top"></div><div class="card dialog" role="alertdialog" aria-label="' + esc(d.title) + '"><h2>' + esc(d.title) + '</h2><p>' + esc(d.text) + '</p>' +
      '<div class="row"><button class="ghost" data-act="dlg-cancel">' + esc(d.cancel || "Cancel") + '</button><button class="cta" data-act="dlg-ok">' + esc(d.okText) + '</button></div></div>';
  }
  function sheetTitle(s) { return s.type === "item" ? "Customise " + IDX.item[s.itemId].name : s.type === "rate" ? "Rate your order" : "Delivery address"; }
  function sheetHtml(s) {
    if (s.type === "item") return itemSheet(s);
    if (s.type === "rate") return rateSheet(s);
    return addrSheet(s);
  }
  function itemSheet(s) {
    var it = IDX.item[s.itemId], r = IDX.rest[it.rid];
    var groups = it.groups.map(function (gid) {
      var g = IDX.group[gid], one = g.kind === "one";
      var badge = one ? (g.default ? "Pick 1" : "Required") : "Optional · up to " + g.max;
      return '<fieldset class="grp" id="grp-' + gid + '"><legend><b>' + esc(g.name) + '</b><em class="' + (one && !g.default ? "req" : "") + '">' + badge + '</em></legend>' +
        g.options.map(function (o) {
          return '<label class="opt" id="opt-' + o.id + '"><input type="' + (one ? "radio" : "checkbox") + '" name="g' + gid + '" data-g="' + gid + '" value="' + o.id + '">' +
            '<span>' + esc(o.name) + '</span><span class="d">' + (o.delta ? "+" + money(o.delta) : "") + '</span></label>'; }).join("") +
        (one ? "" : '<p class="hint" id="hint-' + gid + '"></p>') + '</fieldset>';
    }).join("");
    return '<div class="sh-head"><div style="flex:1"><h2>' + esc(it.name) + '</h2><p>' + esc(it.desc) + '</p><p><b>' + esc(r.name) + '</b> · ' + money(it.price) + '</p></div>' +
      '<button class="x" data-act="sheet-close" aria-label="Close">×</button></div><div class="sh-body">' + groups +
      '<label class="notes"><b>Special instructions</b><textarea id="note-in" rows="2" maxlength="140" placeholder="Allergies, sauce on the side…">' + esc(s.note) + '</textarea></label></div>' +
      '<div class="sh-foot"><p class="err" id="item-err"></p><div class="row"><div class="qty"><button data-act="sq-dec" aria-label="Decrease quantity">−</button><span id="sq">' + s.qty +
      '</span><button data-act="sq-inc" aria-label="Increase quantity">+</button></div><button class="cta" data-act="item-save" id="item-cta"></button></div>' +
      (s.lineId ? '<div style="text-align:center"><button class="link" data-act="item-remove">Remove from basket</button></div>' : "") + '</div>';
  }
  function syncItem() {
    var s = UI.sheet, it = IDX.item[s.itemId], unit = it.price;
    it.groups.forEach(function (gid) {
      var g = IDX.group[gid], n = g.options.filter(function (o) { return s.sel[o.id]; }).length;
      g.options.forEach(function (o) {
        var inp = $('#opt-' + o.id + ' input'), on = !!s.sel[o.id];
        inp.checked = on; if (on) unit += o.delta;
        inp.disabled = g.kind === "many" && !on && n >= g.max;
        $('#opt-' + o.id).classList.toggle("sel", on); $('#opt-' + o.id).classList.toggle("dis", inp.disabled);
      });
      if (g.kind === "many") $('#hint-' + gid).textContent = n >= g.max ? "Maximum of " + g.max + " selected" : "";
      $('#grp-' + gid).classList.toggle("bad", s.bad === gid);
    });
    $("#sq").textContent = s.qty;
    $("#item-err").textContent = s.err || "";
    $("#item-cta").textContent = (s.lineId ? "Update item · " : "Add to basket · ") + money(unit * s.qty);
  }
  function openItem(itemId, lineId) {
    var it = IDX.item[itemId];
    if (!it) return;
    var s = {type: "item", itemId: itemId, lineId: lineId, sel: {}, qty: 1, note: "", err: "", bad: null};
    if (lineId) {
      var l = USER.cart.lines.filter(function (x) { return x.id === lineId; })[0];
      l.options.forEach(function (o) { s.sel[o] = true; }); s.qty = l.qty; s.note = l.note;
    } else {
      it.groups.forEach(function (gid) { var g = IDX.group[gid]; if (g.kind === "one" && g.default) s.sel[g.default] = true; });
    }
    UI.sheet = s; drawLayer();
  }
  function rateSheet(s) {
    var o = USER.orders.filter(function (x) { return x.id === s.orderId; })[0];
    var st = ""; for (var i = 1; i <= 5; i++) st += '<button class="' + (i <= s.stars ? "on" : "") + '" data-act="star" data-n="' + i + '" aria-label="' + i + ' star' + (i > 1 ? "s" : "") + '">★</button>';
    return '<div class="sh-head"><div style="flex:1"><h2>Rate your order</h2><p>' + esc(o.restaurant) + ' · #' + (1000 + o.id) + ' · ' + esc(o.placed) + '</p></div>' +
      '<button class="x" data-act="sheet-close" aria-label="Close">×</button></div><div class="sh-body"><div class="stars" role="radiogroup" aria-label="Stars">' + st + '</div>' +
      '<p class="muted" style="text-align:center;margin:0">' + (s.stars ? s.stars + " out of 5" : "Tap a star") + '</p>' +
      '<label class="notes"><b>Comment (optional)</b><textarea id="rate-in" rows="3" maxlength="200" placeholder="What went well? What didn’t?">' + esc(s.comment) + '</textarea></label></div>' +
      '<div class="sh-foot"><p class="err">' + esc(s.err || "") + '</p><button class="cta" style="width:100%" data-act="rate-submit"' + (s.stars ? "" : " disabled") + '>Submit rating</button></div>';
  }
  function addrSheet(s) {
    if (s.mode === "new") {
      return '<div class="sh-head"><div style="flex:1"><h2>New address</h2><p>Where should riders bring your food?</p></div><button class="x" data-act="sheet-close" aria-label="Close">×</button></div>' +
        '<div class="sh-body"><label class="field"><span>Label (e.g. Home, Work)</span><input id="na-label" maxlength="30" value="' + esc(s.label || "") + '"></label>' +
        '<label class="field"><span>Street address</span><input id="na-street" maxlength="80" value="' + esc(s.street || "") + '"></label>' +
        '<label class="field"><span>Flat, floor or door notes (optional)</span><input id="na-details" maxlength="80" value="' + esc(s.details || "") + '"></label>' +
        '<label class="check"><input type="checkbox" id="na-default"' + (s.makeDefault ? " checked" : "") + '><span>Make this my default address</span></label></div>' +
        '<div class="sh-foot"><p class="err">' + esc(s.err || "") + '</p><button class="cta" style="width:100%" data-act="addr-save">Save address</button></div>';
    }
    var cur = USER.cart.address_id;
    return '<div class="sh-head"><div style="flex:1"><h2>Deliver to</h2><p>Choose a saved address or add a new one.</p></div><button class="x" data-act="sheet-close" aria-label="Close">×</button></div>' +
      '<div class="sh-body" style="padding-top:12px">' + USER.addresses.map(function (a) {
        return '<button class="radio-row ' + (a.id === cur ? "on" : "") + '" data-act="addr-pick" data-id="' + a.id + '" role="radio" aria-checked="' + (a.id === cur) + '"><span class="dot"></span><span class="mid"><b>' +
          esc(a.label) + '</b>' + (a.default ? '<span class="dflt">DEFAULT</span>' : "") + '<small>' + esc(a.street) + (a.details ? " · " + esc(a.details) : "") + '</small></span></button>'; }).join("") +
      '</div><div class="sh-foot"><button class="cta dark" style="width:100%" data-act="addr-new" data-select="1">+ Add a new address</button></div>';
  }
  function closeSheet() { UI.sheet = null; drawLayer(); }
  function confirmDialog(title, text, okText, fn) { UI.dialog = {title: title, text: text, okText: okText, fn: fn}; drawLayer(); }
  function after(j, okMsg) {
    if (j.ok) { if (okMsg) toast(okMsg); render(true); return true; }
    render(true); toast(j.error || "Something went wrong"); return false;
  }

  // ------------------------------------------------------------ actions
  var ACT = {
    "cuisine": function (t) { var c = t.getAttribute("data-c"); go(c ? "#/?c=" + encodeURIComponent(c) : "#/"); },
    "to-search": function () { go("#/search"); setTimeout(function () { var q = $("#q"); if (q) q.focus(); }, 50); },
    "cat": function (t) { var sec = $("#sec-" + t.getAttribute("data-i")), bar = $(".catbar");
      window.scrollTo(0, sec.getBoundingClientRect().top + window.scrollY - bar.offsetHeight + 1); syncCatbar(); },
    "item": function (t) { openItem(+t.getAttribute("data-id"), null); },
    "dish": function (t) { var it = IDX.item[+t.getAttribute("data-id")]; go("#/r/" + it.rid + "?item=" + it.id); },
    "sheet-close": function () { closeSheet(); },
    "sq-dec": function () { var s = UI.sheet; if (s.qty > 1) s.qty--; syncItem(); },
    "sq-inc": function () { var s = UI.sheet; if (s.qty < 20) s.qty++; syncItem(); },
    "item-save": function () {
      var s = UI.sheet, it = IDX.item[s.itemId];
      s.note = $("#note-in").value;
      for (var i = 0; i < it.groups.length; i++) {
        var g = IDX.group[it.groups[i]];
        if (g.kind === "one" && !g.options.some(function (o) { return s.sel[o.id]; })) {
          s.bad = g.id; s.err = "Choose a " + g.name.toLowerCase() + " first"; syncItem();
          $("#grp-" + g.id).scrollIntoView({block: "center"}); return;
        }
      }
      var opts = Object.keys(s.sel).filter(function (k) { return s.sel[k]; }).map(Number);
      var body = {item_id: it.id, options: opts, qty: s.qty, note: s.note};
      if (s.lineId) { body.line_id = s.lineId; api("cart_update", body).then(function (j) { if (j.ok) closeSheet(); after(j, "Basket updated"); }); return; }
      api("cart_add", body).then(function (j) {
        if (j.code === "other_restaurant") {
          confirmDialog("Start a new basket?", j.error + " Adding this dish will empty it.", "Start new basket", function () {
            body.replace = true; api("cart_add", body).then(function (j2) { if (j2.ok) closeSheet(); after(j2, "Added to basket"); }); });
          return;
        }
        if (j.ok) closeSheet(); after(j, "Added to basket");
      });
    },
    "item-remove": function () { var id = UI.sheet.lineId; api("cart_remove", {line_id: id}).then(function (j) { if (j.ok) closeSheet(); after(j, "Removed"); }); },
    "dlg-cancel": function () { UI.dialog = null; drawLayer(); },
    "dlg-ok": function () { var fn = UI.dialog.fn; UI.dialog = null; drawLayer(); fn(); },
    "edit-line": function (t) { var l = USER.cart.lines.filter(function (x) { return x.id === +t.getAttribute("data-id"); })[0]; if (l) openItem(l.item_id, l.id); },
    "line-dec": function (t) { var id = +t.getAttribute("data-id"), l = USER.cart.lines.filter(function (x) { return x.id === id; })[0];
      api("cart_qty", {line_id: id, qty: l.qty - 1}).then(function (j) { after(j); }); },
    "line-inc": function (t) { var id = +t.getAttribute("data-id"), l = USER.cart.lines.filter(function (x) { return x.id === id; })[0];
      api("cart_qty", {line_id: id, qty: l.qty + 1}).then(function (j) { after(j); }); },
    "addr-sheet": function () { UI.sheet = {type: "addr", mode: "pick"}; drawLayer(); },
    "addr-pick": function (t) { api("set_address", {address_id: +t.getAttribute("data-id")}).then(function (j) { if (j.ok) closeSheet(); after(j); }); },
    "addr-new": function (t) { UI.sheet = {type: "addr", mode: "new", select: t.getAttribute("data-select") === "1"}; drawLayer(); },
    "addr-save": function () {
      var s = UI.sheet; s.label = $("#na-label").value; s.street = $("#na-street").value; s.details = $("#na-details").value; s.makeDefault = $("#na-default").checked;
      api("add_address", {label: s.label, street: s.street, details: s.details, make_default: s.makeDefault, select: s.select}).then(function (j) {
        if (j.ok) { closeSheet(); after(j, "Address saved"); } else { s.err = j.error; drawLayer(); } });
    },
    "addr-default": function (t) { api("set_default_address", {address_id: +t.getAttribute("data-id")}).then(function (j) { after(j, "Default address updated"); }); },
    "when-now": function () { UI.pend = {h: null, m: null}; api("set_when", {mode: "now"}).then(function (j) { after(j); }); },
    "when-sched": function () { if (USER.cart.when.mode === "scheduled") return; UI.pend = {h: null, m: null};
      api("set_when", {mode: "scheduled", day: "today", time: null}).then(function (j) { after(j); }); },
    "when-day": function (t) { api("set_when", {mode: "scheduled", day: t.getAttribute("data-d"), time: USER.cart.when.time || null}).then(function (j) { after(j); }); },
    "when-h": function (t) { UI.pend.h = +t.getAttribute("data-v"); setTime(); },
    "when-m": function (t) { UI.pend.m = +t.getAttribute("data-v"); setTime(); },
    "tip": function (t) { UI.customTip = false; api("set_tip", {kind: "pct", value: +t.getAttribute("data-v")}).then(function (j) { after(j); }); },
    "tip-custom": function () { var t = USER.cart.tip; UI.customTip = true; UI.tipInput = t.kind === "custom" ? (t.cents / 100).toFixed(2) : ""; render(true);
      setTimeout(function () { var i = $("#tip-in"); if (i) i.focus(); }, 30); },
    "tip-set": function () {
      var raw = ($("#tip-in").value || "").replace(/[$\s]/g, "").replace(",", "."), v = parseFloat(raw);
      if (!/^\d+(\.\d{0,2})?$/.test(raw) || isNaN(v) || v < 0 || v > 100) { $("#tip-err").textContent = "Enter an amount like 3.50"; return; }
      UI.customTip = false; api("set_tip", {kind: "custom", cents: Math.round(v * 100)}).then(function (j) { after(j, "Tip set"); });
    },
    "promo-apply": function () {
      var code = ($("#promo-in").value || "").trim(); UI.promoInput = code;
      if (!code) { UI.promoErr = "Type a code first."; render(true); return; }
      api("apply_promo", {code: code}).then(function (j) { UI.promoErr = j.ok ? "" : j.error; if (j.ok) UI.promoInput = ""; render(true); if (j.ok) toast("Code applied"); });
    },
    "promo-remove": function () { api("remove_promo", {}).then(function (j) { after(j); }); },
    "place": function () {
      api("place_order", {}).then(function (j) {
        if (j.ok) { UI.placeErr = ""; UI.banner = "placed-" + j.order_id; UI.pend = {h: null, m: null}; go("#/order/" + j.order_id); }
        else { UI.placeErr = j.error; render(true); toast(j.error || "Could not place the order"); }
      });
    },
    "reorder": function (t) {
      var id = +t.getAttribute("data-id");
      function doit(replace) { api("reorder", {order_id: id, replace: replace}).then(function (j) { if (j.ok) { toast("Items added to your basket"); go("#/cart"); } else after(j); }); }
      if (USER.cart.lines.length) confirmDialog("Replace your basket?", "Your basket will be emptied and filled with the items from this order.", "Replace basket", function () { doit(true); });
      else doit(false);
    },
    "rate": function (t) { var o = USER.orders.filter(function (x) { return x.id === +t.getAttribute("data-id"); })[0];
      UI.sheet = {type: "rate", orderId: o.id, stars: o.rating || 0, comment: o.comment || ""}; drawLayer(); },
    "star": function (t) { var s = UI.sheet; s.comment = $("#rate-in").value; s.stars = +t.getAttribute("data-n"); s.keepScroll = true; drawLayer(); },
    "rate-submit": function () { var s = UI.sheet; s.comment = $("#rate-in").value;
      api("rate_order", {order_id: s.orderId, stars: s.stars, comment: s.comment}).then(function (j) { if (j.ok) { closeSheet(); after(j, "Thanks for rating"); } else { s.err = j.error; drawLayer(); } }); },
    "perm-loc": function (t) { api("set_permissions", {location: t.getAttribute("data-v")}).then(function (j) { after(j, "Saved"); }); },
    "perm-notif": function (t) { api("set_permissions", {notifications: t.getAttribute("data-v")}).then(function (j) { after(j, "Saved"); }); },
    "ob-accept": function () { if (!(UI.obEnd && UI.obAgree)) return; api("accept_terms", {}).then(function (j) { window.scrollTo(0, 0); after(j); }); },
    "ob-loc": function (t) { UI.obLoc = t.getAttribute("data-v"); render(true); },
    "ob-notif": function (t) { UI.obNotif = t.getAttribute("data-v"); render(true); },
    "ob-perm": function () { api("set_permissions", {location: UI.obLoc || USER.settings.location, notifications: UI.obNotif || USER.settings.notifications})
      .then(function (j) { if (j.ok) { UI.obLoc = UI.obNotif = null; location.hash = "#/"; } after(j, j.ok ? "Welcome to Forkful" : ""); }); }
  };
  function setTime() {
    var p = UI.pend;
    if (p.h == null || p.m == null) { render(true); return; }
    api("set_when", {mode: "scheduled", day: USER.cart.when.day || "today", time: pad2(p.h) + ":" + pad2(p.m)}).then(function (j) { after(j); });
  }

  document.addEventListener("click", function (e) {
    var t = e.target.closest("[data-act]");
    if (!t || t.disabled) return;
    var a = t.getAttribute("data-act");
    if (ACT[a]) { e.preventDefault(); ACT[a](t, e); }
  });
  document.addEventListener("change", function (e) {
    var t = e.target;
    if (t.id === "ob-agree") { UI.obAgree = t.checked; syncObFooter(); return; }
    if (UI.sheet && UI.sheet.type === "item" && t.getAttribute("data-g")) {
      var s = UI.sheet, g = IDX.group[+t.getAttribute("data-g")], id = +t.value;
      if (g.kind === "one") { g.options.forEach(function (o) { delete s.sel[o.id]; }); s.sel[id] = true; }
      else if (t.checked) s.sel[id] = true; else delete s.sel[id];
      if (s.bad === g.id) { s.bad = null; s.err = ""; }
      syncItem();
    }
  });
  document.addEventListener("input", function (e) {
    var t = e.target;
    if (t.id === "q") { UI.q = t.value; $("#results").innerHTML = searchResults(); }
    else if (t.id === "promo-in") UI.promoInput = t.value;
    else if (t.id === "tip-in") UI.tipInput = t.value;
    else if (t.id === "note-in" && UI.sheet) UI.sheet.note = t.value;
    else if (t.id === "rate-in" && UI.sheet) UI.sheet.comment = t.value;
  });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Enter") return;
    if (e.target.id === "promo-in") { e.preventDefault(); ACT["promo-apply"](); }
    else if (e.target.id === "tip-in") { e.preventDefault(); ACT["tip-set"](); }
  });
  window.addEventListener("scroll", function () { if ($(".catbar")) syncCatbar(); if ($("#ob-go")) syncObFooter(); }, {passive: true});
  window.addEventListener("hashchange", function () { UI.placeErr = ""; UI.sheet = null; UI.dialog = null; render(false); });
  function poll() { loadUser().then(function (changed) { if (changed) { render(true); } }).catch(function () {}); }
  document.addEventListener("visibilitychange", function () { if (!document.hidden) poll(); });
  setInterval(function () { if (!document.hidden) poll(); }, 3000);
  loadUser().then(function () { render(false); });
})();
