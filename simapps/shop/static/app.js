/* Cartwheel: single-page mobile UI. Every change goes through POST /api/<action>; data comes from /data/boot and
   /data/me. Hash routes: #/home #/search #/p/<id> #/cart #/checkout/<step> #/placed/<id> #/orders #/order/<id>
   #/account #/wishlist #/addresses #/address/<id|new> #/payments #/privacy #/terms #/help */
'use strict';

const $ = (s, r = document) => r.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const money = (c) => '$' + (c / 100).toFixed(2);
const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const DOWL = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const SORTS = [['relevance', 'Relevance'], ['price_asc', 'Price: low to high'], ['price_desc', 'Price: high to low'],
  ['rating', 'Customer rating'], ['reviews', 'Most reviewed']];
const RATINGS = [[0, 'Any rating'], [30, '3★ & up'], [40, '4★ & up'], [45, '4.5★ & up']];
const PRICE_PRESETS = [['', '25', 'Under $25'], ['25', '50', '$25–$50'], ['50', '100', '$50–$100'], ['100', '', 'Over $100']];
const PRIV_DESC = {
  personalised_ads: 'Ads on other sites based on what you browse here',
  recommendations: 'Suggestions on Home based on your orders',
  analytics: 'Anonymous statistics that help us improve the app',
  marketing_emails: 'Deals and news by email, about twice a month',
};

const blankFilters = () => ({ cat: '', min: '', max: '', brands: [], rating: 0 });
const S = {
  boot: null, me: null, P: {}, cur: '', scroll: {},
  ui: { q: '', f: blankFilters(), sort: 'relevance', otab: 'All' },
  fd: null, pd: null, co: null, form: null, sheet: null, ret: null, cx: null, del: null,
  tos: { scrolled: false, ticked: false }, priv: null, privAcct: null,
};

/* ---------------------------------------------------------------- data */
async function getJSON(u) { const r = await fetch(u, { cache: 'no-store' }); return r.json(); }

async function boot() {
  S.boot = await getJSON('/data/boot');
  S.me = S.boot.me;
  S.P = {};
  S.boot.products.forEach((p) => { S.P[p.id] = p; });
  try { const co = JSON.parse(sessionStorage.getItem('cw-co') || 'null'); if (co && co.token === S.boot.token) S.co = co; } catch (e) { /* none */ }
  render(true);
}

function resetLocal() {
  Object.assign(S, { ui: { q: '', f: blankFilters(), sort: 'relevance', otab: 'All' }, fd: null, pd: null, co: null,
    form: null, sheet: null, ret: null, cx: null, del: null, tos: { scrolled: false, ticked: false }, priv: null,
    privAcct: null, scroll: {} });
  try { sessionStorage.removeItem('cw-co'); } catch (e) { /* none */ }
}

async function refresh() {
  const me = await getJSON('/data/me');
  if (S.boot && me.token !== S.boot.token) { resetLocal(); await boot(); return false; }
  S.me = me;
  return true;
}

async function api(action, body) {
  const r = await fetch('/api/' + action, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
  let j = {};
  try { j = await r.json(); } catch (e) { /* empty */ }
  if (!r.ok) { const err = new Error(j.error || 'Something went wrong'); err.fields = j.fields || {}; await refresh(); throw err; }
  await refresh();
  return j;
}

function saveCo() { try { if (S.co) { S.co.token = S.boot.token; sessionStorage.setItem('cw-co', JSON.stringify(S.co)); } else sessionStorage.removeItem('cw-co'); } catch (e) { /* none */ } }

/* ---------------------------------------------------------------- formatting */
function d8(iso) { const [y, m, d] = iso.slice(0, 10).split('-').map(Number); return new Date(Date.UTC(y, m - 1, d)); }
function dayLabel(iso, long) { const d = d8(iso); return long ? `${DOWL[d.getUTCDay()]}, ${MON[d.getUTCMonth()]} ${d.getUTCDate()}` : `${DOW[d.getUTCDay()]}, ${MON[d.getUTCMonth()]} ${d.getUTCDate()}`; }
function clock(hm) { let [h, m] = hm.split(':').map(Number); const ap = h < 12 ? 'AM' : 'PM'; h = h % 12 || 12; return `${h}:${String(m).padStart(2, '0')} ${ap}`; }
function addedLabel(st) { return st === S.boot.now ? 'Added just now' : `Added ${dayLabel(st)} · ${clock(st.slice(11, 16))}`; }
function stars(r) { return `<span class="star">★</span> ${(r / 10).toFixed(1)}`; }
function hex(c) { return S.boot.colours[c] || '#bbbbbb'; }
function mix(h, t) { const a = parseInt(h.slice(1), 16); const r = (a >> 16) & 255, g = (a >> 8) & 255, b = a & 255; const f = (x) => Math.round(x + (255 - x) * t); return `rgb(${f(r)},${f(g)},${f(b)})`; }
function artStyle(colour) { const h = hex(colour); const light = colour === 'White' || colour === 'Beige' || colour === 'Yellow'; return `background:linear-gradient(140deg, ${light ? '#e6e2d8' : mix(h, 0.15)} 0%, ${mix(h, 0.62)} 100%)`; }
function art(p, colour, cls) { return `<div class="art ${cls || ''}" style="${artStyle(colour || p.colors[0])}" aria-hidden="true">${p.emoji}</div>`; }
function variantText(x) { return [x.color, x.size ? 'Size ' + x.size : ''].filter(Boolean).join(' · '); }
function inWish(id) { return S.me.wishlist.includes(id); }
function cartCount() { return S.me.cart.reduce((a, x) => a + x.qty, 0); }
function onboarded() { return S.me.onboarding.terms_accepted && S.me.onboarding.privacy_confirmed; }

/* ---------------------------------------------------------------- search */
function toks(s) {
  return String(s).toLowerCase().replace(/[-']/g, '').replace(/[^a-z0-9\s]/g, ' ').split(/\s+/).filter(Boolean)
    .map((w) => (w.length > 3 && w.endsWith('s') ? w.slice(0, -1) : w));
}
function matchQuery(q) {
  const qt = toks(q);
  const out = [];
  for (const p of S.boot.products) {
    if (!qt.length) { out.push([p, 0]); continue; }
    const pt = toks([p.title, p.brand, p.noun, p.cat].concat(p.colors).join(' '));
    const tt = toks(p.title);
    let ok = true, score = 0;
    for (const t of qt) {
      if (!pt.some((w) => w.startsWith(t))) { ok = false; break; }
      if (tt.includes(t)) score += 2; else if (tt.some((w) => w.startsWith(t))) score += 1;
    }
    if (ok) out.push([p, score]);
  }
  return out;
}
function applyFilters(rows, f) {
  const lo = f.min === '' ? null : Math.round(parseFloat(f.min) * 100);
  const hi = f.max === '' ? null : Math.round(parseFloat(f.max) * 100);
  return rows.filter(([p]) => (!f.cat || p.cat === f.cat) && (lo === null || isNaN(lo) || p.price >= lo)
    && (hi === null || isNaN(hi) || p.price <= hi) && (!f.brands.length || f.brands.includes(p.brand)) && p.rating >= f.rating);
}
function sortRows(rows, how) {
  const cmp = {
    relevance: (a, b) => b[1] - a[1] || b[0].reviews - a[0].reviews || a[0].id - b[0].id,
    price_asc: (a, b) => a[0].price - b[0].price || a[0].id - b[0].id,
    price_desc: (a, b) => b[0].price - a[0].price || a[0].id - b[0].id,
    rating: (a, b) => b[0].rating - a[0].rating || b[0].reviews - a[0].reviews || a[0].id - b[0].id,
    reviews: (a, b) => b[0].reviews - a[0].reviews || a[0].id - b[0].id,
  }[how];
  return rows.slice().sort(cmp);
}
function nFilters(f) { return (f.cat ? 1 : 0) + (f.min !== '' || f.max !== '' ? 1 : 0) + f.brands.length + (f.rating ? 1 : 0); }
function priceText(f) { return f.min !== '' && f.max !== '' ? `$${f.min}–$${f.max}` : f.min !== '' ? `$${f.min} and up` : `Up to $${f.max}`; }

/* ---------------------------------------------------------------- shared pieces */
function pcard(p) {
  const w = inWish(p.id);
  return `<article class="pcard"><a href="#/p/${p.id}">${art(p)}<div class="pc-body"><div class="pc-title">${esc(p.title)}</div>
    <div class="pc-brand">${esc(p.brand)}</div><div class="pc-rate">${stars(p.rating)} <span>(${p.reviews.toLocaleString('en-US')})</span></div>
    <div class="pc-cols">${p.colors.map(esc).join(' · ')}</div><div class="pc-price">${money(p.price)}</div></div></a>
    <button class="heart" data-act="wish" data-id="${p.id}" aria-label="${w ? 'Remove from wishlist' : 'Add to wishlist'}">${w ? '♥' : '♡'}</button></article>`;
}
function topbar(title, opts = {}) {
  return `<header class="top">${opts.noBack ? '' : '<button class="icon-btn" data-act="back" aria-label="Back">←</button>'}
    <div class="top-title">${esc(title)}</div>${opts.right || ''}</header>`;
}
const ICONS = {
  home: '<svg viewBox="0 0 24 24"><path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/></svg>',
  search: '<svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>',
  cart: '<svg viewBox="0 0 24 24"><path d="M3 4h2l2.4 11h11l2-8H6.2"/><circle cx="9" cy="20" r="1.5"/><circle cx="17" cy="20" r="1.5"/></svg>',
  orders: '<svg viewBox="0 0 24 24"><path d="M4 7l8-4 8 4v10l-8 4-8-4z"/><path d="M4 7l8 4 8-4"/><path d="M12 11v10"/></svg>',
  account: '<svg viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/></svg>',
};
function renderTabs(show, active) {
  const nav = $('#tabs');
  if (!show) { nav.hidden = true; return; }
  nav.hidden = false;
  const n = cartCount();
  const tab = (k, label, href) => `<a href="${href}" class="${active === k ? 'on' : ''}" aria-label="${label}${k === 'cart' && n ? ', ' + n + ' items' : ''}">${ICONS[k]}<span>${label}</span>${k === 'cart' && n ? `<b class="bdg">${n}</b>` : ''}</a>`;
  nav.innerHTML = `<div class="in">${tab('home', 'Home', '#/home')}${tab('search', 'Search', '#/search')}${tab('cart', 'Cart', '#/cart')}${tab('orders', 'Orders', '#/orders')}${tab('account', 'Account', '#/account')}</div>`;
}
let toastTimer = null;
function toast(msg, href, label) {
  const t = $('#toast');
  t.innerHTML = `<span>${esc(msg)}</span>${href ? `<a href="${href}">${esc(label)}</a>` : ''}`;
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, 2600);
}

/* ---------------------------------------------------------------- onboarding */
function vTerms(onboarding) {
  const secs = S.boot.terms.map(([h, ps]) => `<h3>${esc(h)}</h3>${ps.map((x) => `<p>${esc(x)}</p>`).join('')}`).join('');
  if (!onboarding) {
    return `${topbar('Terms of Service')}<div class="card terms"><p class="muted small">Version ${esc(S.boot.terms_version)} · You accepted these terms.</p>${secs}</div>`;
  }
  const ready = S.tos.scrolled && S.tos.ticked;
  return `<header class="top"><div class="brand"><span class="wheel"></span>Cartwheel</div></header>
    <div class="card"><h1>Welcome to Cartwheel</h1><p class="muted">Before you start shopping, please read our Terms of Service to the end and accept them.</p></div>
    <div class="card terms" id="terms-text"><p class="muted small">Terms of Service · Version ${esc(S.boot.terms_version)}</p>${secs}
    <div class="endmark">— End of the Terms of Service —</div></div><div class="tos-pad"></div>
    <div class="tos-foot"><div class="inner">
      <p class="hint ${S.tos.scrolled ? 'ok' : ''}" id="tos-hint">${S.tos.scrolled ? '✓ You reached the end of the terms' : 'Scroll to the end of the terms to continue'}</p>
      <label class="check"><input type="checkbox" id="tos-tick" ${S.tos.ticked ? 'checked' : ''}> I have read the terms</label>
      <div class="row" style="margin-top:6px"><button class="linkbtn" data-act="tosdecline">Decline</button>
      <button class="btn grow" id="tos-accept" data-act="tosaccept" ${ready ? '' : 'disabled'}>Accept and continue</button></div>
    </div></div>`;
}
function tosUpdate() {
  const btn = $('#tos-accept');
  if (!btn) return;
  btn.disabled = !(S.tos.scrolled && S.tos.ticked);
  const h = $('#tos-hint');
  if (h) { h.className = 'hint' + (S.tos.scrolled ? ' ok' : ''); h.textContent = S.tos.scrolled ? '✓ You reached the end of the terms' : 'Scroll to the end of the terms to continue'; }
}
function tosScrollCheck() {
  if (!$('#tos-accept') || S.tos.scrolled) return;
  const end = $('.endmark');
  if (end && end.getBoundingClientRect().bottom <= window.innerHeight - $('.tos-foot').offsetHeight + 4) {
    S.tos.scrolled = true;
    tosUpdate();
  }
}
window.addEventListener('scroll', tosScrollCheck, { passive: true });

function privRows(vals, scope) {
  return `<div class="sw-row"><div class="grow"><b>Strictly necessary</b><span>Needed for the cart, checkout and sign-in. Always on.</span></div>
    <button class="switch" role="switch" aria-checked="true" aria-label="Strictly necessary" disabled></button></div>`
    + S.boot.privacy_keys.map((k) => `<div class="sw-row"><div class="grow"><b>${esc(S.boot.privacy_labels[k])}</b><span>${esc(PRIV_DESC[k])}</span></div>
    <button class="switch" role="switch" aria-checked="${vals[k] ? 'true' : 'false'}" aria-label="${esc(S.boot.privacy_labels[k])}" data-act="ptoggle" data-k="${k}" data-scope="${scope}"></button></div>`).join('');
}
function sheetPrivacy() {
  if (!S.priv) S.priv = { ...S.me.privacy };
  return `<div class="grab"></div><div class="sheet-h"><b>Your privacy choices</b></div>
    <div class="sheet-b"><p class="muted small">Cartwheel uses strictly necessary cookies to work. Choose which optional uses you allow. You can change this later under Account › Privacy choices.</p>
    ${privRows(S.priv, 'onb')}</div>
    <div class="sheet-f"><button class="btn ghost" data-act="privreject">Reject optional</button><button class="btn ghost" data-act="privall">Accept all</button>
    <button class="btn block" data-act="privsave">Save my choices</button></div>`;
}

/* ---------------------------------------------------------------- views */
function vHome() {
  const first = S.boot.profile.name.split(' ')[0];
  const ps = S.boot.products;
  const top = ps.slice().sort((a, b) => b.rating - a.rating || b.reviews - a.reviews).slice(0, 8);
  const cheap = ps.filter((p) => p.price < 2000).sort((a, b) => b.reviews - a.reviews).slice(0, 6);
  return `<header class="top"><div class="brand"><span class="wheel"></span>Cartwheel</div>
    <a class="icon-btn" href="#/wishlist" aria-label="Wishlist">♡</a></header>
    <a class="searchpill" href="#/search"><span>🔍</span>Search products and brands</a>
    <p class="hello">Hi ${esc(first)} · free delivery on orders of $${S.boot.free_min} or more</p>
    <section><h2>Shop by department</h2><div class="cats">${S.boot.categories.map(([c, e]) => `<a href="#/search" class="cat" data-act="cat" data-cat="${esc(c)}"><span>${e}</span>${esc(c)}</a>`).join('')}</div></section>
    <section><h2>Top rated</h2><div class="hscroll">${top.map(pcard).join('')}</div></section>
    <section><h2>Popular under $20</h2><div class="grid">${cheap.map(pcard).join('')}</div></section>`;
}

function vSearch() {
  const f = S.ui.f;
  const head = `<header class="top"><form class="sbar" data-form="search" role="search"><input type="search" name="q" value="${esc(S.ui.q)}" placeholder="Search Cartwheel" enterkeyhint="search" autocomplete="off" aria-label="Search">
    <button class="btn-sm solid" type="submit">Search</button></form></header>`;
  if (!S.ui.q && !nFilters(f)) {
    const pop = ['water bottle', 'headphones', 'hiking socks', 'mug', 'backpack', 'desk lamp', 'yoga mat', 'kettle'];
    return head + `<section><h2>Departments</h2><div class="chips">${S.boot.categories.map(([c, e]) => `<button class="chip" data-act="cat" data-cat="${esc(c)}">${e} ${esc(c)}</button>`).join('')}</div></section>
      <section><h2>Popular searches</h2><div class="chips">${pop.map((q) => `<button class="chip" data-act="q" data-q="${esc(q)}">${esc(q)}</button>`).join('')}</div></section>`;
  }
  const rows = sortRows(applyFilters(matchQuery(S.ui.q), f), S.ui.sort);
  const n = nFilters(f);
  const act = [];
  if (f.cat) act.push(`<button class="chip on x" data-act="frm" data-k="cat">${esc(f.cat)}</button>`);
  if (f.min !== '' || f.max !== '') act.push(`<button class="chip on x" data-act="frm" data-k="price">${esc(priceText(f))}</button>`);
  f.brands.forEach((b) => act.push(`<button class="chip on x" data-act="frm" data-k="brand" data-v="${esc(b)}">${esc(b)}</button>`));
  if (f.rating) act.push(`<button class="chip on x" data-act="frm" data-k="rating">${RATINGS.find((r) => r[0] === f.rating)[1]}</button>`);
  const sortName = SORTS.find((s) => s[0] === S.ui.sort)[1];
  return head + `<div class="toolbar"><button class="btn-sm" data-act="filters">⚙︎ Filters${n ? ` (${n})` : ''}</button>
    <button class="btn-sm" data-act="sorts">⇅ ${esc(sortName)}</button></div>
    ${act.length ? `<div class="chips active-f">${act.join('')}</div>` : ''}
    <p class="count">${rows.length} result${rows.length === 1 ? '' : 's'}${S.ui.q ? ` for “${esc(S.ui.q)}”` : ''}</p>
    ${rows.length ? `<div class="grid">${rows.map(([p]) => pcard(p)).join('')}</div>` : '<div class="empty"><div class="big">🔎</div><p>No products match. Try fewer filters or another search.</p></div>'}`;
}

function sheetFilters() {
  const f = S.fd;
  const base = matchQuery(S.ui.q);
  const inCat = base.filter(([p]) => !f.cat || p.cat === f.cat);
  const brands = {};
  inCat.forEach(([p]) => { brands[p.brand] = (brands[p.brand] || 0) + 1; });
  f.brands.forEach((b) => { if (!(b in brands)) brands[b] = 0; });
  const n = applyFilters(base, f).length;
  const cats = [''].concat(S.boot.categories.map((c) => c[0]));
  return `<div class="grab"></div><div class="sheet-h"><b>Filters</b><button class="icon-btn" data-act="sheetclose" aria-label="Close">✕</button></div>
    <div class="sheet-b">
    <div class="fsec"><h4>Department</h4><div class="chips">${cats.map((c) => `<button class="chip ${f.cat === c ? 'on' : ''}" data-act="fcat" data-cat="${esc(c)}">${c ? esc(c) : 'All'}</button>`).join('')}</div></div>
    <div class="fsec"><h4>Price</h4><div class="two"><div class="field"><label for="fmin">Min ($)</label><input id="fmin" data-fprice="min" inputmode="decimal" value="${esc(f.min)}" placeholder="0"></div>
      <div class="field"><label for="fmax">Max ($)</label><input id="fmax" data-fprice="max" inputmode="decimal" value="${esc(f.max)}" placeholder="Any"></div></div>
      <div class="chips">${PRICE_PRESETS.map(([a, b, l]) => `<button class="chip ${f.min === a && f.max === b ? 'on' : ''}" data-act="fpreset" data-min="${a}" data-max="${b}">${l}</button>`).join('')}</div></div>
    <div class="fsec"><h4>Brand</h4>${Object.keys(brands).sort().map((b) => `<label class="opt"><input type="checkbox" data-fbrand="${esc(b)}" ${f.brands.includes(b) ? 'checked' : ''}>${esc(b)}<span class="n">${brands[b]}</span></label>`).join('') || '<p class="muted small">No brands</p>'}</div>
    <div class="fsec"><h4>Customer rating</h4>${RATINGS.map(([v, l]) => `<label class="opt"><input type="radio" name="frating" data-frating="${v}" ${f.rating === v ? 'checked' : ''}>${l}</label>`).join('')}</div>
    </div>
    <div class="sheet-f"><button class="btn ghost" data-act="fclear">Clear all</button><button class="btn" data-act="fapply" id="fapply">Show ${n} result${n === 1 ? '' : 's'}</button></div>`;
}
function sheetSorts() {
  return `<div class="grab"></div><div class="sheet-h"><b>Sort by</b><button class="icon-btn" data-act="sheetclose" aria-label="Close">✕</button></div>
    <div class="sheet-b">${SORTS.map(([k, l]) => `<label class="opt"><input type="radio" name="sort" data-sort="${k}" ${S.ui.sort === k ? 'checked' : ''}>${l}</label>`).join('')}</div>`;
}

function vProduct(id) {
  const p = S.P[Number(id)];
  if (!p) return topbar('Not found') + '<div class="empty">This product does not exist.</div>';
  if (!S.pd || S.pd.id !== p.id) S.pd = { id: p.id, color: p.colors[0], size: '', qty: 1, err: '' };
  const d = S.pd;
  const w = inWish(p.id);
  const similar = S.boot.products.filter((x) => x.type === p.type && x.id !== p.id).slice(0, 8);
  return topbar(p.brand, { right: `<button class="icon-btn" data-act="wish" data-id="${p.id}" aria-label="${w ? 'Remove from wishlist' : 'Add to wishlist'}" style="color:var(--danger)">${w ? '♥' : '♡'}</button>` })
    + `${art(p, d.color, 'hero')}
    <div class="card"><h1>${esc(p.title)}</h1><div class="by">by ${esc(p.brand)} · ${esc(p.cat)}</div>
      <div class="rate">${stars(p.rating)} <span>· ${p.reviews.toLocaleString('en-US')} reviews</span></div><div class="price">${money(p.price)}</div></div>
    <div class="card"><div class="opt-label" style="margin-top:0">Colour: <b>${esc(d.color)}</b></div>
      <div class="chips">${p.colors.map((c) => `<button class="chip ${c === d.color ? 'on' : ''}" data-act="pdcolor" data-v="${esc(c)}"><span class="sw" style="background:${hex(c)}"></span>${esc(c)}</button>`).join('')}</div>
      ${p.sizes.length ? `<div class="opt-label">Size: <b>${d.size ? esc(d.size) : 'choose one'}</b></div>
      <div class="chips">${p.sizes.map((s) => `<button class="chip ${s === d.size ? 'on' : ''}" data-act="pdsize" data-v="${esc(s)}">${esc(s)}</button>`).join('')}</div>` : ''}
      ${d.err ? `<div class="err">${esc(d.err)}</div>` : ''}
      <div class="opt-label">Quantity</div>
      <div class="stepper"><button data-act="pdq" data-d="-1" aria-label="Decrease quantity" ${d.qty <= 1 ? 'disabled' : ''}>−</button><span aria-label="Quantity">${d.qty}</span><button data-act="pdq" data-d="1" aria-label="Increase quantity" ${d.qty >= 10 ? 'disabled' : ''}>+</button></div>
    </div>
    <div class="cta-row"><button class="btn ghost" data-act="buynow">Buy now</button><button class="btn" data-act="addcart">Add to cart</button></div>
    <div class="card"><h3>About this item</h3><p style="margin:0">${esc(p.desc)}</p>
      <ul class="facts"><li>Free delivery on orders of $${S.boot.free_min} or more</li><li>Returns accepted within ${S.boot.return_days} days of delivery</li></ul></div>
    ${similar.length ? `<section><h2>Similar items</h2><div class="hscroll">${similar.map(pcard).join('')}</div></section>` : ''}`;
}

function cartTotals(lines) {
  const sub = lines.reduce((a, x) => a + S.P[x.product_id].price * x.qty, 0);
  const fee = sub >= S.boot.free_min * 100 ? 0 : S.boot.fee;
  return { sub, fee, tot: sub + fee };
}
function sumBlock(t, label) {
  return `<div class="sum"><div><span>${label || 'Subtotal'}</span><span>${money(t.sub)}</span></div>
    <div><span>Delivery</span><span>${t.fee ? money(t.fee) : 'Free'}</span></div><div class="tot"><span>Total</span><span>${money(t.tot)}</span></div></div>`;
}

function vCart() {
  const lines = S.me.cart;
  if (!lines.length) {
    return topbar('Cart', { noBack: true }) + '<div class="empty"><div class="big">🛒</div><p>Your cart is empty.</p><a class="btn" href="#/home">Start shopping</a></div>';
  }
  const groups = {};
  lines.forEach((x) => { const c = S.P[x.product_id].cat; (groups[c] = groups[c] || []).push(x); });
  const t = cartTotals(lines);
  const body = Object.keys(groups).sort().map((c) => `<h3 class="group">${esc(c)}</h3><div class="card tight">${groups[c]
    .sort((a, b) => S.P[a.product_id].title.localeCompare(S.P[b.product_id].title) || a.color.localeCompare(b.color))
    .map((x) => { const p = S.P[x.product_id]; const k = `data-pid="${p.id}" data-color="${esc(x.color)}" data-size="${esc(x.size)}"`;
      return `<article class="cline"><a href="#/p/${p.id}">${art(p, x.color, 'sm')}</a><div class="grow">
        <a href="#/p/${p.id}" class="t">${esc(p.title)}</a><div class="muted small">${esc(variantText(x))}</div>
        <div class="muted small">${esc(addedLabel(x.added))}</div>
        <div class="row between" style="margin-top:8px"><div class="stepper"><button data-act="cq" data-d="-1" ${k} aria-label="Decrease quantity" ${x.qty <= 1 ? 'disabled' : ''}>−</button><span>${x.qty}</span><button data-act="cq" data-d="1" ${k} aria-label="Increase quantity" ${x.qty >= 10 ? 'disabled' : ''}>+</button></div>
        <b>${money(p.price * x.qty)}</b></div>
        <div class="row"><button class="linkbtn" data-act="c2w" ${k}>Move to wishlist</button><button class="linkbtn danger" data-act="crm" ${k}>Remove</button></div>
      </div></article>`; }).join('')}</div>`).join('');
  const short = S.boot.free_min * 100 - t.sub;
  return topbar(`Cart · ${cartCount()} item${cartCount() === 1 ? '' : 's'}`, { noBack: true }) + body
    + `<div class="card">${sumBlock(t)}${short > 0 ? `<p class="muted small">Add ${money(short)} more for free delivery.</p>` : ''}</div>
    <div class="sticky-cta"><button class="btn block" data-act="checkout">Checkout · ${money(t.tot)}</button></div>`;
}

/* ---- checkout */
function coLines() {
  if (!S.co) return [];
  return S.co.source === 'item' ? [S.co.item] : S.me.cart;
}
function startCheckout(source, item) {
  const defA = S.me.addresses.find((a) => a.default) || S.me.addresses[0];
  const defP = S.boot.payments.find((p) => p.default);
  S.co = { source, item: item || null, address_id: defA ? defA.id : null, slot: null, date: S.boot.slots[0].date,
    payment_id: defP.id, adding: false, err: '' };
  saveCo();
  location.hash = '#/checkout/address';
}
function steps(n) {
  const names = ['Address', 'Delivery', 'Payment', 'Review'];
  return `<div class="steps">${names.map((x, i) => `<div class="${i + 1 === n ? 'on' : i + 1 < n ? 'done' : ''}">${i + 1}. ${x}</div>`).join('')}</div>`;
}
function addrLines(a) { return `${esc(a.name)}<br>${esc(a.street)}<br>${esc(a.city)} ${esc(a.zip)}<br>${esc(a.phone)}`; }

function addressForm(mode) {
  const f = S.form || { mode, values: {}, errors: {} };
  const v = f.values, e = f.errors;
  const fld = (k, label, attrs) => `<div class="field ${e[k] ? 'bad' : ''}"><label for="af-${k}">${label}</label><input id="af-${k}" name="${k}" value="${esc(v[k] || '')}" ${attrs || ''}>${e[k] ? `<div class="err">${esc(e[k])}</div>` : ''}</div>`;
  return `<form data-form="address" data-mode="${mode}" novalidate>
    ${Object.keys(e).length ? '<div class="formerr">Please fix the highlighted fields.</div>' : ''}
    ${fld('label', 'Address name (e.g. Home, Work)', 'autocomplete="off"')}
    ${fld('name', 'Full name', 'autocomplete="off"')}
    ${fld('street', 'Street address', 'autocomplete="off"')}
    <div class="two">${fld('city', 'City', 'autocomplete="off"')}${fld('zip', 'ZIP code', 'inputmode="numeric" autocomplete="off"')}</div>
    ${fld('phone', 'Phone number', 'inputmode="tel" autocomplete="off"')}
    <label class="check"><input type="checkbox" name="default" ${v.default ? 'checked' : ''}> Make this my default address</label>
    <div class="row" style="margin-top:10px">${mode === 'checkout' ? '<button type="button" class="btn ghost" data-act="addrcancel">Cancel</button>' : ''}
    <button type="submit" class="btn grow">Save address</button></div></form>`;
}
function validateAddress(v) {
  const e = {};
  const clean = (s) => String(s || '').trim().replace(/\s+/g, ' ');
  if (!clean(v.label)) e.label = 'Give this address a name, e.g. Home';
  if (clean(v.name).length < 2) e.name = 'Enter the full name';
  if (clean(v.street).length < 4) e.street = 'Enter the street address';
  if (clean(v.city).length < 2) e.city = 'Enter the city';
  if (!/^\d{5}$/.test(clean(v.zip))) e.zip = 'ZIP code must be 5 digits';
  let ds = String(v.phone || '').replace(/\D/g, '');
  if (ds.length === 11 && ds[0] === '1') ds = ds.slice(1);
  if (ds.length !== 10) e.phone = 'Phone number must be 10 digits';
  return e;
}

function vCheckout(step) {
  if (!S.co || (S.co.source === 'cart' && !S.me.cart.length)) {
    return topbar('Checkout') + '<div class="empty"><p>There is nothing to check out.</p><a class="btn" href="#/cart">Go to cart</a></div>';
  }
  const co = S.co;
  if (step === 'address') {
    if (!S.me.addresses.some((a) => a.id === co.address_id)) co.address_id = null;
    return topbar('Checkout') + steps(1) + `<h2>Where should we deliver?</h2>
      ${S.me.addresses.map((a) => `<label class="rcard ${co.address_id === a.id ? 'on' : ''}"><input type="radio" name="addr" data-coaddr="${a.id}" ${co.address_id === a.id ? 'checked' : ''}>
        <div class="grow"><b>${esc(a.label)}</b>${a.default ? '<span class="badge">Default</span>' : ''}<div class="muted small" style="margin-top:4px">${addrLines(a)}</div></div></label>`).join('')}
      ${co.adding ? `<div class="card"><h3>New address</h3>${addressForm('checkout')}</div>` : '<button class="btn-sm" data-act="addrnew" style="width:100%;justify-content:center;min-height:48px">＋ Add a new address</button>'}
      ${co.err ? `<div class="err">${esc(co.err)}</div>` : ''}
      ${co.adding ? '' : '<div class="sticky-cta" style="margin-top:14px"><button class="btn block" data-act="costep" data-to="delivery">Continue to delivery</button></div>'}`;
  }
  if (step === 'delivery') {
    const days = [...new Set(S.boot.slots.map((s) => s.date))];
    const day = co.date || days[0];
    const list = S.boot.slots.filter((s) => s.date === day);
    const per = { morning: 'Morning', afternoon: 'Afternoon', evening: 'Evening' };
    const blocks = Object.keys(per).map((k) => `<div class="period">${per[k]}</div>${list.filter((s) => s.period === k).map((s) => {
      const on = co.slot && co.slot.date === s.date && co.slot.time === s.time;
      return `<label class="trow ${s.available ? '' : 'full'} ${on ? 'on' : ''}"><input type="radio" name="slot" data-coslot="${esc(s.time)}" data-date="${s.date}" ${on ? 'checked' : ''} ${s.available ? '' : 'disabled'}>
        <span>${esc(s.time)}</span><span class="tag">${s.available ? (on ? 'Selected' : '') : 'Full'}</span></label>`; }).join('')}`).join('');
    return topbar('Checkout') + steps(2) + `<h2>Choose a delivery slot</h2>
      <div class="dates">${days.map((d) => { const n = S.boot.slots.filter((s) => s.date === d && s.available).length; const dd = d8(d);
        return `<button class="dchip ${d === day ? 'on' : ''}" data-act="codate" data-d="${d}"><span>${DOW[dd.getUTCDay()]}</span><b>${MON[dd.getUTCMonth()]} ${dd.getUTCDate()}</b><span>${n ? n + ' open' : 'Full'}</span></button>`; }).join('')}</div>
      <p class="muted small" style="margin:2px">${esc(dayLabel(day, true))}</p>${blocks}
      ${co.slot ? `<p class="chosen">Selected: ${esc(dayLabel(co.slot.date))} · ${esc(co.slot.time)}</p>` : ''}
      ${co.err ? `<div class="err">${esc(co.err)}</div>` : ''}
      <div class="sticky-cta" style="margin-top:14px"><button class="btn block" data-act="costep" data-to="payment">Continue to payment</button></div>`;
  }
  if (step === 'payment') {
    return topbar('Checkout') + steps(3) + `<h2>How would you like to pay?</h2>
      ${S.boot.payments.map((p) => `<label class="rcard ${co.payment_id === p.id ? 'on' : ''}"><input type="radio" name="pay" data-copay="${p.id}" ${co.payment_id === p.id ? 'checked' : ''}>
        <div class="grow"><b>${esc(p.label)}</b>${p.default ? '<span class="badge">Default</span>' : ''}<div class="muted small">${p.exp ? 'Expires ' + esc(p.exp) : 'Pay the courier when your order arrives'}</div></div></label>`).join('')}
      ${co.err ? `<div class="err">${esc(co.err)}</div>` : ''}
      <div class="sticky-cta" style="margin-top:14px"><button class="btn block" data-act="costep" data-to="review">Review order</button></div>`;
  }
  const a = S.me.addresses.find((x) => x.id === co.address_id);
  const pay = S.boot.payments.find((x) => x.id === co.payment_id);
  const lines = coLines();
  const t = cartTotals(lines);
  return topbar('Checkout') + steps(4) + `<h2>Review and place your order</h2>
    <div class="card"><div class="row between"><h3>Items</h3></div>${lines.map((x) => { const p = S.P[x.product_id];
      return `<div class="cline">${art(p, x.color, 'xs')}<div class="grow"><div class="t">${esc(p.title)}</div><div class="muted small">${esc(variantText(x))} · Qty ${x.qty}</div></div><b>${money(p.price * x.qty)}</b></div>`; }).join('')}</div>
    <div class="card"><div class="row between"><h3>Deliver to</h3><button class="linkbtn" data-act="costep" data-to="address" data-back="1">Change</button></div>
      ${a ? `<b>${esc(a.label)}</b><div class="muted small">${addrLines(a)}</div>` : '<div class="err">Choose an address</div>'}</div>
    <div class="card"><div class="row between"><h3>Delivery slot</h3><button class="linkbtn" data-act="costep" data-to="delivery" data-back="1">Change</button></div>
      ${co.slot ? `${esc(dayLabel(co.slot.date, true))}<br>${esc(co.slot.time)}` : '<div class="err">Choose a delivery slot</div>'}</div>
    <div class="card"><div class="row between"><h3>Payment</h3><button class="linkbtn" data-act="costep" data-to="payment" data-back="1">Change</button></div>${esc(pay ? pay.label : '')}</div>
    <div class="card">${sumBlock(t)}</div>
    ${co.err ? `<div class="err">${esc(co.err)}</div>` : ''}
    <div class="sticky-cta"><button class="btn block" data-act="place">Place order · ${money(t.tot)}</button></div>`;
}

function vPlaced(id) {
  const o = S.me.orders.find((x) => x.id === Number(id));
  if (!o) return topbar('Order') + '<div class="empty">Order not found.</div>';
  return `<div class="empty" style="padding-top:60px"><div class="big">🎉</div><h1>Order placed</h1>
    <p>Order <b>#${esc(o.number)}</b> is confirmed.</p><p class="muted">Arriving ${esc(dayLabel(o.slot.date, true))}, ${esc(o.slot.time)}</p>
    <div class="cta-row"><a class="btn ghost" href="#/home">Keep shopping</a><a class="btn" href="#/order/${o.id}">View order</a></div></div>`;
}

function orderWhen(o) {
  if (o.status === 'Delivered') return `Delivered ${dayLabel(o.slot.date)}`;
  if (o.status === 'Cancelled') return 'Cancelled';
  return `Arriving ${dayLabel(o.slot.date)} · ${o.slot.time}`;
}
function vOrders() {
  const tabs = ['All', 'Processing', 'Shipped', 'Delivered', 'Cancelled'];
  const list = S.me.orders.slice().sort((a, b) => b.placed.localeCompare(a.placed) || b.id - a.id)
    .filter((o) => S.ui.otab === 'All' || o.status === S.ui.otab);
  return topbar('Your orders', { noBack: true }) + `<div class="hscroll" style="margin-bottom:6px">${tabs.map((t) => `<button class="chip ${S.ui.otab === t ? 'on' : ''}" data-act="otab" data-t="${t}" style="flex:none">${t}</button>`).join('')}</div>
    ${list.length ? list.map((o) => `<a class="card" href="#/order/${o.id}" style="display:block"><div class="row between"><b>Order #${esc(o.number)}</b><span class="pill ${o.status}">${o.status}</span></div>
      <div class="muted small" style="margin:4px 0 8px">Placed ${esc(dayLabel(o.placed))} · ${esc(orderWhen(o))}</div>
      <div class="row" style="gap:6px">${o.items.slice(0, 4).map((it) => art(S.P[it.product_id], it.color, 'xs')).join('')}
      <span class="muted small grow">${o.items.reduce((a, it) => a + it.qty, 0)} item${o.items.reduce((a, it) => a + it.qty, 0) === 1 ? '' : 's'}</span><b>${money(o.total)}</b></div></a>`).join('')
      : '<div class="empty"><div class="big">📦</div><p>No orders here.</p></div>'}`;
}
function vOrder(id) {
  const o = S.me.orders.find((x) => x.id === Number(id));
  if (!o) return topbar('Order') + '<div class="empty">Order not found.</div>';
  let when = '';
  if (o.status === 'Delivered') when = `Delivered ${dayLabel(o.slot.date, true)}<br>${o.returnable ? `Returns open until ${dayLabel(o.return_by)}` : 'The return window for this order has closed'}`;
  else if (o.status === 'Cancelled') when = `Cancelled${o.cancel_reason ? ' · ' + esc(o.cancel_reason) : ''}`;
  else when = `Arriving ${dayLabel(o.slot.date, true)}<br>${esc(o.slot.time)}${o.status === 'Shipped' ? '<br>On its way with the courier' : ''}`;
  const items = o.items.map((it) => { const p = S.P[it.product_id];
    const ret = it.return ? `<div class="retbox">Return requested: ${it.return.qty} of ${it.qty} · ${esc(it.return.reason)} · Refund to ${esc(it.return.refund)}
      <br><button class="linkbtn danger" data-act="retcancel" data-o="${o.id}" data-line="${it.line}">Cancel return</button></div>` : '';
    return `<div class="cline"><a href="#/p/${p.id}">${art(p, it.color, 'sm')}</a><div class="grow"><a class="t" href="#/p/${p.id}">${esc(it.title)}</a>
      <div class="muted small">${esc(variantText(it))}</div><div class="muted small">Qty ${it.qty} · ${money(it.price)} each</div>
      <div class="row between"><b>${money(it.price * it.qty)}</b>${o.returnable && !it.return ? `<button class="btn-sm" data-act="retopen" data-o="${o.id}" data-line="${it.line}">Return</button>` : ''}</div>${ret}</div></div>`; }).join('');
  return topbar(`Order #${o.number}`) + `<div class="card"><div class="row between"><span class="pill ${o.status}">${o.status}</span><span class="muted small">Placed ${esc(dayLabel(o.placed))}</span></div>
      <p style="margin:10px 0 0">${when}</p></div>
    <div class="card"><h3>Items</h3>${items}</div>
    <div class="card"><h3>Delivery address</h3><b>${esc(o.address.label)}</b><div class="muted small">${addrLines(o.address)}</div>
      <h3 style="margin-top:12px">Delivery slot</h3><div class="muted small">${esc(dayLabel(o.slot.date, true))} · ${esc(o.slot.time)}</div></div>
    <div class="card"><h3>Payment</h3><p class="muted small" style="margin-top:0">${esc(o.payment)}</p>${sumBlock({ sub: o.subtotal, fee: o.delivery, tot: o.total })}</div>
    ${o.status === 'Processing' ? `<button class="btn danger-ghost block" data-act="cxopen" data-o="${o.id}">Cancel order</button>` : ''}`;
}
function sheetReturn() {
  const r = S.ret;
  const o = S.me.orders.find((x) => x.id === r.order_id);
  const it = o.items.find((x) => x.line === r.line);
  return `<div class="grab"></div><div class="sheet-h"><b>Return an item</b><button class="icon-btn" data-act="sheetclose" aria-label="Close">✕</button></div>
    <div class="sheet-b"><div class="cline">${art(S.P[it.product_id], it.color, 'xs')}<div class="grow"><div class="t">${esc(it.title)}</div><div class="muted small">${esc(variantText(it))} · Ordered ${it.qty}</div></div></div>
    ${it.qty > 1 ? `<div class="fsec"><h4>How many are you returning?</h4><div class="stepper"><button data-act="retq" data-d="-1" aria-label="Fewer" ${r.qty <= 1 ? 'disabled' : ''}>−</button><span>${r.qty}</span><button data-act="retq" data-d="1" aria-label="More" ${r.qty >= it.qty ? 'disabled' : ''}>+</button></div></div>` : ''}
    <div class="fsec"><h4>Reason for return</h4>${S.boot.return_reasons.map((x) => `<label class="opt"><input type="radio" name="rr" data-retreason="${esc(x)}" ${r.reason === x ? 'checked' : ''}>${esc(x)}</label>`).join('')}</div>
    <div class="fsec"><h4>Refund to</h4>${S.boot.refunds.map((x) => `<label class="opt"><input type="radio" name="rf" data-retrefund="${esc(x)}" ${r.refund === x ? 'checked' : ''}>${esc(x)}</label>`).join('')}
      <p class="muted small">Refunds are paid within ${S.boot.refund_days} business days of us receiving the item.</p></div>
    ${r.err ? `<div class="err">${esc(r.err)}</div>` : ''}</div>
    <div class="sheet-f"><button class="btn block" data-act="retsubmit">Submit return</button></div>`;
}
function sheetCancel() {
  const c = S.cx;
  const o = S.me.orders.find((x) => x.id === c.order_id);
  return `<div class="grab"></div><div class="sheet-h"><b>Cancel order #${esc(o.number)}?</b><button class="icon-btn" data-act="sheetclose" aria-label="Close">✕</button></div>
    <div class="sheet-b"><p class="muted small">All items in this order will be cancelled. Tell us why:</p>
    ${S.boot.cancel_reasons.map((x) => `<label class="opt"><input type="radio" name="cr" data-cxreason="${esc(x)}" ${c.reason === x ? 'checked' : ''}>${esc(x)}</label>`).join('')}
    ${c.err ? `<div class="err">${esc(c.err)}</div>` : ''}</div>
    <div class="sheet-f"><button class="btn ghost" data-act="sheetclose">Keep order</button><button class="btn danger" data-act="cxsubmit">Cancel order</button></div>`;
}
function sheetDelete() {
  const a = S.me.addresses.find((x) => x.id === S.del);
  return `<div class="grab"></div><div class="sheet-h"><b>Delete “${esc(a ? a.label : '')}”?</b></div>
    <div class="sheet-b"><p class="muted">This address will be removed from your address book.</p></div>
    <div class="sheet-f"><button class="btn ghost" data-act="sheetclose">Keep it</button><button class="btn danger" data-act="addrdelok">Delete</button></div>`;
}

function vAccount() {
  const pr = S.boot.profile;
  const ini = pr.name.split(' ').map((x) => x[0]).join('');
  const row = (href, ic, label, extra) => `<a href="${href}"><span class="ic">${ic}</span>${label}${extra ? `<span class="muted small">${extra}</span>` : ''}<span class="chev">›</span></a>`;
  return topbar('Account', { noBack: true }) + `<div class="card row"><div class="avatar">${esc(ini)}</div><div class="grow"><b>${esc(pr.name)}</b><div class="muted small">${esc(pr.email)}</div></div></div>
    <div class="card menu">${row('#/wishlist', '♡', 'Wishlist', `· ${S.me.wishlist.length}`)}${row('#/orders', '📦', 'Orders', `· ${S.me.orders.length}`)}
    ${row('#/addresses', '📍', 'Addresses', `· ${S.me.addresses.length}`)}${row('#/payments', '💳', 'Payment methods')}</div>
    <div class="card menu">${row('#/privacy', '🛡️', 'Privacy choices')}${row('#/terms', '📄', 'Terms of Service')}${row('#/help', '💬', 'Help')}</div>`;
}
function vWishlist() {
  const ps = S.me.wishlist.map((id) => S.P[id]).filter(Boolean);
  return topbar(`Wishlist · ${ps.length}`) + (ps.length ? `<div class="grid">${ps.map(pcard).join('')}</div>`
    : '<div class="empty"><div class="big">♡</div><p>Tap the heart on a product to save it here.</p></div>');
}
function vAddresses() {
  return topbar('Addresses') + S.me.addresses.map((a) => `<div class="card"><div class="row between"><b>${esc(a.label)}${a.default ? '<span class="badge">Default</span>' : ''}</b></div>
    <div class="muted small" style="margin-top:4px">${addrLines(a)}</div>
    <div class="row"><a class="linkbtn" href="#/address/${a.id}">Edit</a>${a.default ? '' : `<button class="linkbtn" data-act="addrdef" data-id="${a.id}">Set as default</button><button class="linkbtn danger" data-act="addrdel" data-id="${a.id}">Delete</button>`}</div></div>`).join('')
    + '<a class="btn ghost block" href="#/address/new">＋ Add a new address</a>';
}
function vAddressEdit(id) {
  const a = id === 'new' ? null : S.me.addresses.find((x) => x.id === Number(id));
  const mode = a ? 'edit-' + a.id : 'new';
  if (!S.form || S.form.mode !== mode) S.form = { mode, values: a ? { ...a } : {}, errors: {} };
  return topbar(a ? `Edit “${a.label}”` : 'New address') + `<div class="card">${addressForm(mode)}</div>`;
}
function vPayments() {
  return topbar('Payment methods') + S.boot.payments.map((p) => `<div class="card row"><span class="ic" style="font-size:24px">${p.exp ? '💳' : '💵'}</span><div class="grow"><b>${esc(p.label)}</b>${p.default ? '<span class="badge">Default</span>' : ''}
    <div class="muted small">${p.exp ? 'Expires ' + esc(p.exp) : 'Pay the courier when your order arrives'}</div></div></div>`).join('');
}
function vPrivacy() {
  if (!S.privAcct) S.privAcct = { ...S.me.privacy };
  return topbar('Privacy choices') + `<div class="card"><p class="muted small" style="margin-top:0">Choose which optional uses of your data you allow.</p>${privRows(S.privAcct, 'acct')}</div>
    <button class="btn block" data-act="privacctsave">Save choices</button>`;
}
function vHelp() {
  const qa = [['Where is my order?', 'Open Orders and tap the order to see its delivery slot.'],
    ['How do I return something?', `Open the delivered order in Orders and tap Return next to the item. Returns are accepted within ${S.boot.return_days} days of delivery.`],
    ['Can I cancel an order?', 'Yes, while it is Processing: open it in Orders and tap Cancel order.']];
  return topbar('Help') + qa.map(([q, a]) => `<div class="card"><h3>${esc(q)}</h3><p class="muted" style="margin:0">${esc(a)}</p></div>`).join('');
}

/* ---------------------------------------------------------------- render */
function route() {
  const h = location.hash.replace(/^#\/?/, '') || 'home';
  const parts = h.split('?')[0].split('/');
  return { name: parts[0] || 'home', arg: parts[1] };
}
function renderSheet() {
  const root = $('#sheet-root');
  const prev = root.querySelector('.sheet-b');
  const top = prev ? prev.scrollTop : 0;
  const same = root.dataset.kind === S.sheet;
  if (!S.sheet) { root.innerHTML = ''; root.dataset.kind = ''; document.body.classList.remove('locked'); return; }
  const fn = { privacy: sheetPrivacy, filters: sheetFilters, sorts: sheetSorts, ret: sheetReturn, cx: sheetCancel, del: sheetDelete }[S.sheet];
  const modal = S.sheet === 'privacy';
  root.innerHTML = `<div class="backdrop" ${modal ? '' : 'data-act="sheetclose"'}></div><div class="sheet" role="dialog" aria-modal="true">${fn()}</div>`;
  root.dataset.kind = S.sheet;
  document.body.classList.add('locked');
  const b = root.querySelector('.sheet-b');
  if (b && same) b.scrollTop = top;
}
function render(nav) {
  if (!S.boot) return;
  const r = route();
  const view = $('#view');
  const ob = S.me.onboarding;
  let html, tab = r.name, tabs = true;
  if (!ob.terms_accepted) { html = vTerms(true); tabs = false; if (S.sheet) S.sheet = null; }
  else if (!ob.privacy_confirmed) { html = vHome(); tab = 'home'; S.sheet = 'privacy'; }
  else {
    if (S.sheet === 'privacy') S.sheet = null;
    switch (r.name) {
      case 'search': html = vSearch(); break;
      case 'p': html = vProduct(r.arg); tab = 'search'; break;
      case 'cart': html = vCart(); break;
      case 'checkout': html = vCheckout(r.arg || 'address'); tabs = false; break;
      case 'placed': html = vPlaced(r.arg); tab = 'orders'; break;
      case 'orders': html = vOrders(); break;
      case 'order': html = vOrder(r.arg); tab = 'orders'; break;
      case 'account': html = vAccount(); break;
      case 'wishlist': html = vWishlist(); tab = 'account'; break;
      case 'addresses': html = vAddresses(); tab = 'account'; break;
      case 'address': html = vAddressEdit(r.arg); tab = 'account'; break;
      case 'payments': html = vPayments(); tab = 'account'; break;
      case 'privacy': html = vPrivacy(); tab = 'account'; break;
      case 'terms': html = vTerms(false); tab = 'account'; break;
      case 'help': html = vHelp(); tab = 'account'; break;
      default: html = vHome(); tab = 'home';
    }
  }
  view.innerHTML = html;
  view.className = tabs ? '' : 'no-tabs';
  renderTabs(tabs, tab);
  renderSheet();
  if (nav) {
    const y = S.scroll[location.hash] || 0;
    window.scrollTo(0, y);
  }
  tosScrollCheck();
}

/* ---------------------------------------------------------------- actions */
function key(el) { return { product_id: Number(el.dataset.pid), color: el.dataset.color, size: el.dataset.size }; }
async function run(fn) { try { await fn(); } catch (e) { toast(e.message); } render(); }
function back() { if (history.length > 1) history.back(); else location.hash = '#/home'; }
function goStep(to) { location.hash = '#/checkout/' + to; }

const ACT = {
  back,
  sheetclose() { S.sheet = null; S.fd = null; renderSheet(); },
  wish: (el) => run(async () => { const id = Number(el.dataset.id); const on = inWish(id);
    await api(on ? 'wishlist_remove' : 'wishlist_add', { product_id: id }); toast(on ? 'Removed from wishlist' : 'Saved to wishlist', on ? '' : '#/wishlist', 'View'); }),
  cat(el) { S.ui.q = ''; S.ui.f = { ...blankFilters(), cat: el.dataset.cat }; S.ui.sort = 'relevance'; delete S.scroll['#/search'];
    if (location.hash === '#/search') render(true); else location.hash = '#/search'; },
  q(el) { S.ui.q = el.dataset.q; S.ui.f = blankFilters(); render(true); },
  filters() { S.fd = JSON.parse(JSON.stringify(S.ui.f)); S.sheet = 'filters'; renderSheet(); },
  sorts() { S.sheet = 'sorts'; renderSheet(); },
  fcat(el) { S.fd.cat = el.dataset.cat; S.fd.brands = []; renderSheet(); },
  fpreset(el) { const on = S.fd.min === el.dataset.min && S.fd.max === el.dataset.max; S.fd.min = on ? '' : el.dataset.min; S.fd.max = on ? '' : el.dataset.max; renderSheet(); },
  fclear() { S.fd = blankFilters(); renderSheet(); },
  fapply() { S.ui.f = S.fd; S.fd = null; S.sheet = null; window.scrollTo(0, 0); render(); },
  frm(el) { const f = S.ui.f; const k = el.dataset.k;
    if (k === 'cat') f.cat = ''; else if (k === 'price') { f.min = ''; f.max = ''; } else if (k === 'rating') f.rating = 0; else f.brands = f.brands.filter((b) => b !== el.dataset.v);
    render(); },
  pdcolor(el) { S.pd.color = el.dataset.v; render(); },
  pdsize(el) { S.pd.size = el.dataset.v; S.pd.err = ''; render(); },
  pdq(el) { S.pd.qty = Math.max(1, Math.min(10, S.pd.qty + Number(el.dataset.d))); render(); },
  addcart: () => run(async () => { const p = S.P[S.pd.id];
    if (p.sizes.length && !S.pd.size) { S.pd.err = 'Choose a size'; return; }
    await api('cart_add', { product_id: p.id, color: S.pd.color, size: S.pd.size, qty: S.pd.qty });
    toast(`Added ${S.pd.qty} to cart`, '#/cart', 'View cart'); }),
  buynow() { const p = S.P[S.pd.id];
    if (p.sizes.length && !S.pd.size) { S.pd.err = 'Choose a size'; render(); return; }
    startCheckout('item', { product_id: p.id, color: S.pd.color, size: S.pd.size, qty: S.pd.qty }); },
  cq: (el) => run(async () => { const k = key(el); const line = S.me.cart.find((x) => x.product_id === k.product_id && x.color === k.color && x.size === k.size);
    await api('cart_set_qty', { ...k, qty: line.qty + Number(el.dataset.d) }); }),
  crm: (el) => run(async () => { await api('cart_remove', key(el)); toast('Removed from cart'); }),
  c2w: (el) => run(async () => { await api('cart_to_wishlist', key(el)); toast('Moved to wishlist', '#/wishlist', 'View'); }),
  checkout() { startCheckout('cart'); },
  addrnew() { S.co.adding = true; S.form = { mode: 'checkout', values: {}, errors: {} }; saveCo(); render(); },
  addrcancel() { S.co.adding = false; S.form = null; saveCo(); render(); },
  costep(el) {
    const co = S.co; const to = el.dataset.to; co.err = '';
    if (!el.dataset.back) {
      if (to === 'delivery' && !co.address_id) { co.err = 'Choose a delivery address'; render(); return; }
      if (to === 'payment' && !co.slot) { co.err = 'Choose a delivery time'; render(); return; }
      if (to === 'review' && !co.payment_id) { co.err = 'Choose a payment method'; render(); return; }
    }
    saveCo(); goStep(to);
  },
  codate(el) { S.co.date = el.dataset.d; saveCo(); render(); },
  place: () => run(async () => { const co = S.co; co.err = '';
    if (!co.address_id || !co.slot || !co.payment_id) { co.err = 'Complete every step first'; return; }
    try {
      const j = await api('place_order', { source: co.source, item: co.item, address_id: co.address_id, slot: co.slot, payment_id: co.payment_id });
      S.co = null; saveCo(); location.replace('#/placed/' + j.order_id);
    } catch (e) { co.err = e.message; } }),
  otab(el) { S.ui.otab = el.dataset.t; render(); },
  retopen(el) { S.ret = { order_id: Number(el.dataset.o), line: Number(el.dataset.line), qty: 1, reason: '', refund: S.boot.refunds[0], err: '' }; S.sheet = 'ret'; renderSheet(); },
  retq(el) { const o = S.me.orders.find((x) => x.id === S.ret.order_id); const it = o.items.find((x) => x.line === S.ret.line);
    S.ret.qty = Math.max(1, Math.min(it.qty, S.ret.qty + Number(el.dataset.d))); renderSheet(); },
  retsubmit: () => run(async () => { const r = S.ret;
    if (!r.reason) { r.err = 'Choose a reason'; return; }
    try { await api('return_request', { order_id: r.order_id, line: r.line, qty: r.qty, reason: r.reason, refund: r.refund }); S.sheet = null; toast('Return requested'); }
    catch (e) { r.err = e.message; } }),
  retcancel: (el) => run(async () => { await api('return_cancel', { order_id: Number(el.dataset.o), line: Number(el.dataset.line) }); toast('Return cancelled'); }),
  cxopen(el) { S.cx = { order_id: Number(el.dataset.o), reason: '', err: '' }; S.sheet = 'cx'; renderSheet(); },
  cxsubmit: () => run(async () => { const c = S.cx;
    if (!c.reason) { c.err = 'Choose a reason'; return; }
    try { await api('order_cancel', { order_id: c.order_id, reason: c.reason }); S.sheet = null; toast('Order cancelled'); }
    catch (e) { c.err = e.message; } }),
  addrdef: (el) => run(async () => { await api('address_default', { id: Number(el.dataset.id) }); toast('Default address updated'); }),
  addrdel(el) { S.del = Number(el.dataset.id); S.sheet = 'del'; renderSheet(); },
  addrdelok: () => run(async () => { await api('address_delete', { id: S.del }); S.sheet = null; toast('Address deleted'); }),
  tosdecline() { toast('You need to accept the terms to use Cartwheel'); },
  tosaccept: () => run(async () => { if (!(S.tos.scrolled && S.tos.ticked)) return; await api('accept_terms', {}); window.scrollTo(0, 0); }),
  ptoggle(el) { const tgt = el.dataset.scope === 'onb' ? S.priv : S.privAcct; tgt[el.dataset.k] = !tgt[el.dataset.k];
    if (el.dataset.scope === 'onb') renderSheet(); else render(); },
  privsave: () => run(async () => { await api('privacy_save', S.priv); S.priv = null; S.sheet = null; toast('Privacy choices saved'); }),
  privall: () => run(async () => { const v = {}; S.boot.privacy_keys.forEach((k) => { v[k] = true; }); await api('privacy_save', v); S.priv = null; S.sheet = null; toast('Privacy choices saved'); }),
  privreject: () => run(async () => { const v = {}; S.boot.privacy_keys.forEach((k) => { v[k] = false; }); await api('privacy_save', v); S.priv = null; S.sheet = null; toast('Privacy choices saved'); }),
  privacctsave: () => run(async () => { await api('privacy_save', S.privAcct); S.privAcct = null; toast('Privacy choices saved'); }),
};

document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-act]');
  if (!el || el.disabled) return;
  const fn = ACT[el.dataset.act];
  if (!fn) return;
  e.preventDefault();
  fn(el, e);
});
document.addEventListener('change', (e) => {
  const t = e.target;
  const d = t.dataset;
  if (t.id === 'tos-tick') { S.tos.ticked = t.checked; tosUpdate(); return; }
  if (d.coaddr) { S.co.address_id = Number(d.coaddr); S.co.err = ''; saveCo(); render(); return; }
  if (d.coslot) { S.co.slot = { date: d.date, time: d.coslot }; S.co.err = ''; saveCo(); render(); return; }
  if (d.copay) { S.co.payment_id = Number(d.copay); S.co.err = ''; saveCo(); render(); return; }
  if (d.fbrand !== undefined) { const b = d.fbrand; S.fd.brands = t.checked ? S.fd.brands.concat([b]) : S.fd.brands.filter((x) => x !== b); renderSheet(); return; }
  if (d.frating !== undefined) { S.fd.rating = Number(d.frating); renderSheet(); return; }
  if (d.sort) { S.ui.sort = d.sort; S.sheet = null; window.scrollTo(0, 0); render(); return; }
  if (d.retreason) { S.ret.reason = d.retreason; S.ret.err = ''; renderSheet(); return; }
  if (d.retrefund) { S.ret.refund = d.retrefund; renderSheet(); return; }
  if (d.cxreason) { S.cx.reason = d.cxreason; S.cx.err = ''; renderSheet(); }
});
document.addEventListener('input', (e) => {
  const d = e.target.dataset;
  if (d.fprice && S.fd) {
    S.fd[d.fprice] = e.target.value.replace(/[^0-9.]/g, '');
    const n = applyFilters(matchQuery(S.ui.q), S.fd).length;
    const b = $('#fapply');
    if (b) b.textContent = `Show ${n} result${n === 1 ? '' : 's'}`;
  }
});
document.addEventListener('submit', async (e) => {
  const form = e.target;
  e.preventDefault();
  if (form.dataset.form === 'search') {
    const q = form.q.value.trim();
    S.ui.q = q;
    if (!q) S.ui.f = blankFilters();
    if (document.activeElement) document.activeElement.blur();
    window.scrollTo(0, 0);
    render();
    return;
  }
  if (form.dataset.form === 'address') {
    const mode = form.dataset.mode;
    const fd = new FormData(form);
    const v = { label: fd.get('label'), name: fd.get('name'), street: fd.get('street'), city: fd.get('city'), zip: fd.get('zip'), phone: fd.get('phone'), default: !!fd.get('default') };
    const errs = validateAddress(v);
    S.form = { mode, values: v, errors: errs };
    if (Object.keys(errs).length) { render(); return; }
    try {
      if (mode.startsWith('edit-')) {
        await api('address_update', { ...v, id: Number(mode.slice(5)) });
        S.form = null; toast('Address saved'); location.hash = '#/addresses';
      } else {
        const j = await api('address_add', v);
        S.form = null; toast('Address saved');
        if (mode === 'checkout') { S.co.adding = false; S.co.address_id = j.id; saveCo(); } else { location.hash = '#/addresses'; return; }
      }
    } catch (err) { S.form = { mode, values: v, errors: err.fields || {} }; toast(err.message); }
    render();
  }
});
window.addEventListener('hashchange', async () => {
  S.scroll[S.cur] = window.scrollY;
  S.cur = location.hash;
  if (!location.hash.startsWith('#/address/')) S.form = (S.form && S.form.mode === 'checkout') ? S.form : null;
  if (S.sheet && S.sheet !== 'privacy') { S.sheet = null; S.fd = null; }
  await refresh();
  render(true);
});
document.addEventListener('visibilitychange', async () => { if (!document.hidden && S.boot) { await refresh(); render(); } });
S.cur = location.hash;
boot();
