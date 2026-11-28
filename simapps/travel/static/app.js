/* Wayfare client: a hash-routed single-page app. Every change goes through POST /api/<action>. */
'use strict';
const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
let B = null, S = null, SHEET = null, AFTER_CLOSE = null, BUSY = false, lastHash = null;
const CACHE = {};
const ACT = {}, CHG = {}, SHEETS = {}, VIEWS = {};

/* ---------------------------------------------------------------- dates, numbers */
const WD = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const WDL = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const MONL = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const D = s => { const [y, m, d] = s.split('-').map(Number); return new Date(Date.UTC(y, m - 1, d)); };
const iso = t => t.toISOString().slice(0, 10);
const addDays = (s, n) => { const t = D(s); t.setUTCDate(t.getUTCDate() + n); return iso(t); };
const nightsBetween = (a, b) => Math.round((D(b) - D(a)) / 86400000);
const fmtShort = s => { const t = D(s); return `${WD[t.getUTCDay()]} ${t.getUTCDate()} ${MON[t.getUTCMonth()]}`; };
const fmtLong = s => { const t = D(s); return `${WD[t.getUTCDay()]}, ${t.getUTCDate()} ${MON[t.getUTCMonth()]} ${t.getUTCFullYear()}`; };
const hm = m => `${String(Math.floor(m / 60) % 24).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
const dur = m => `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, '0')}m`;
const eur = n => '€' + Number(n).toLocaleString('en-GB');
const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
const cityName = c => (B.cities.find(x => x.code === c) || {}).city || B.hubs[c] || c;
const NAME_RE = /^[A-Za-zÀ-ɏ][A-Za-zÀ-ɏ' -]*$/;
const cleanName = v => String(v || '').trim().split(/\s+/).filter(Boolean).join(' ');
const nameOk = v => { const c = cleanName(v); return c.length >= 2 && c.length <= 30 && NAME_RE.test(c); };
const FARE_ORDER = ['saver', 'standard', 'flex'], CABIN_ORDER = ['economy', 'premium', 'business'];
const winOf = m => (B.windows.find(w => m >= w[2] && m < w[3]) || B.windows[0])[0];

/* ---------------------------------------------------------------- state */
const newLeg = () => ({stops: 'any', airlines: null, windows: [], sort: 'rec', flight: null, fare: null, f: null});
const FRESH = () => ({
  epoch: B ? B.epoch : null,
  fl: {trip: 'oneway', from: null, to: null, dep: null, ret: null, adults: 1, cabin: 'economy'},
  leg: [newLeg(), newLeg()], pax: [], seats: [[], []], seatLeg: 0, seatPax: 0, agree: false, bookErr: null,
  ht: {city: null, hotel: null, checkin: null, checkout: null, adults: 2, rooms: 1, price: 0, rating: 0, amen: [], sort: 'rec',
       hid: null, room: null, first: '', last: '', note: '', agree: false, err: null},
  trips: 'upcoming', chg: {id: null, leg: 0, date: null, same: false, nonstop: false, err: null},
  hchg: {id: null, checkin: null, checkout: null, err: null},
  onb: {scrolled: false, read: false, privacy: null}, priv: null, done: null, errs: {},
});
function save() { try { sessionStorage.setItem('wayfare', JSON.stringify(S)); } catch (e) { /* storage off */ } }
function loadState() {
  let s = null;
  try { s = JSON.parse(sessionStorage.getItem('wayfare') || 'null'); } catch (e) { s = null; }
  S = (s && s.epoch === B.epoch) ? Object.assign(FRESH(), s) : FRESH();
  S.epoch = B.epoch;
}
function setPath(path, v) {
  const ks = path.split('.'); let o = S;
  for (let i = 0; i < ks.length - 1; i++) o = o[ks[i]];
  o[ks[ks.length - 1]] = v;
}
function clearCache() { for (const k of Object.keys(CACHE)) delete CACHE[k]; }
function need(url) {
  if (url in CACHE) return CACHE[url];
  CACHE[url] = undefined;
  fetch(url).then(r => r.json()).then(j => { CACHE[url] = j; render(); }).catch(() => { delete CACHE[url]; });
  return undefined;
}
async function post(action, body) {
  try {
    const r = await fetch('/api/' + action, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    return await r.json();
  } catch (e) { return {ok: false, error: 'Network error, please try again'}; }
}
function toast(msg) {
  const t = $('#toast'); t.textContent = msg; t.classList.add('show');
  clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.remove('show'), 1600);
}

/* ---------------------------------------------------------------- router + sheets */
const parts = () => (location.hash.replace(/^#\/?/, '') || 'flights').split('?')[0].split('/');
const go = h => { location.hash = h; };
const redirect = h => ({redirect: h});
function render() {
  if (!B) return;
  const p = parts();
  if (!B.onboarding.terms_accepted && p[0] !== 'welcome') { location.replace('#/welcome'); return; }
  if (location.hash !== lastHash) S.errs = {};
  const v = (VIEWS[p[0]] || VIEWS.flights)(p);
  if (v.redirect) { location.replace(v.redirect); return; }
  $('#tabs').style.display = v.tabs === false ? 'none' : '';
  $('.icon-btn').style.visibility = B.onboarding.terms_accepted ? 'visible' : 'hidden';
  document.querySelectorAll('#tabs a').forEach(a => a.classList.toggle('on', a.dataset.tab === v.tab));
  $('#view').innerHTML = v.html;
  if (location.hash !== lastHash) { window.scrollTo(0, 0); lastHash = location.hash; }
  if (v.after) v.after();
  if (SHEET) renderSheet();
}
function openSheet(kind, args) {
  SHEET = Object.assign({kind}, args || {});
  history.pushState({sheet: true}, '');
  renderSheet();
}
function closeSheet(then) { if (!SHEET) { if (then) then(); return; } AFTER_CLOSE = then || null; history.back(); }
function renderSheet() {
  const root = $('#sheet-root');
  if (!SHEET) { root.innerHTML = ''; document.body.classList.remove('locked'); return; }
  const keepScroll = root.querySelector('.sheet') ? root.querySelector('.sheet').scrollTop : 0;
  root.innerHTML = `<div class="scrim" data-act="closeSheet"></div><div class="sheet ${SHEET.full ? 'full' : ''}" role="dialog" aria-modal="true">${SHEETS[SHEET.kind](SHEET)}</div>`;
  root.querySelector('.sheet').scrollTop = keepScroll;
  document.body.classList.add('locked');
  const q = root.querySelector('#cityq');
  if (q) q.value = SHEET.q || '';
}
window.addEventListener('popstate', () => {
  if (!SHEET) return;
  SHEET = null; renderSheet();
  const fn = AFTER_CLOSE; AFTER_CLOSE = null;
  if (fn) fn(); else render();
});
window.addEventListener('hashchange', () => { if (SHEET) { SHEET = null; renderSheet(); } render(); });
document.addEventListener('click', e => {
  const el = e.target.closest('[data-act]');
  if (!el || el.disabled) return;
  e.preventDefault();
  const fn = ACT[el.dataset.act];
  if (fn) fn(el, e);
});
document.addEventListener('change', e => {
  const el = e.target;
  if (el.dataset && el.dataset.chg && CHG[el.dataset.chg]) { CHG[el.dataset.chg](el); save(); }
});
document.addEventListener('input', e => {
  const el = e.target;
  if (el.dataset && el.dataset.bind) { setPath(el.dataset.bind, el.value); save(); }
  if (el.id === 'cityq' && SHEET) { SHEET.q = el.value; $('#citylist').innerHTML = cityList(SHEET); }
});
document.addEventListener('visibilitychange', () => { if (!document.hidden) checkEpoch(); });
async function checkEpoch() {
  try {
    const nb = await (await fetch('/data/boot')).json();
    if (nb.epoch !== B.epoch) { B = nb; clearCache(); S = FRESH(); save(); SHEET = null; renderSheet(); location.replace('#/flights'); render(); }
  } catch (e) { /* offline */ }
}
ACT.closeSheet = () => closeSheet();
ACT.nav = el => closeSheet(() => go(el.dataset.href));
ACT.menu = () => openSheet('menu');

/* ---------------------------------------------------------------- shared widgets */
function fieldBtn(lab, val, ph, act, field, err) {
  return `<button class="field ${err ? 'err' : ''}" data-act="${act}" data-field="${field}" aria-label="${esc(lab)}: ${esc(val || ph)}">` +
    `<span class="lab">${esc(lab)}</span><span class="val ${val ? '' : 'ph'}">${esc(val || ph)}</span></button>` +
    (err ? `<div class="errmsg">${esc(err)}</div>` : '');
}
function stepper(label, sub, key, n, lo, hi) {
  return `<div class="stepper"><div><b>${label}</b><div class="small muted">${sub}</div></div><div class="ctl">` +
    `<button data-act="step" data-k="${key}" data-d="-1" ${n <= lo ? 'disabled' : ''} aria-label="Decrease ${label}">−</button>` +
    `<span class="n" aria-label="${label}: ${n}">${n}</span>` +
    `<button data-act="step" data-k="${key}" data-d="1" ${n >= hi ? 'disabled' : ''} aria-label="Increase ${label}">+</button></div></div>`;
}
function calendar(month, o) {
  const m0 = D(month), y = m0.getUTCFullYear(), mo = m0.getUTCMonth();
  const first = B.today.slice(0, 8) + '01', last = B.last_day.slice(0, 8) + '01';
  const lead = (m0.getUTCDay() + 6) % 7, days = new Date(Date.UTC(y, mo + 1, 0)).getUTCDate();
  let h = `<div class="cal-head"><button class="cal-nav" data-act="calMonth" data-d="-1" ${month <= first ? 'disabled' : ''} aria-label="Previous month">‹</button>` +
    `<b>${MONL[mo]} ${y}</b><button class="cal-nav" data-act="calMonth" data-d="1" ${month >= last ? 'disabled' : ''} aria-label="Next month">›</button></div><div class="cal">`;
  for (const w of ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su']) h += `<div class="wd">${w}</div>`;
  for (let i = 0; i < lead; i++) h += '<div></div>';
  for (let d = 1; d <= days; d++) {
    const ds = `${y}-${String(mo + 1).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
    const dis = ds < o.min || ds > o.max, dow = D(ds).getUTCDay();
    const sel = ds === o.sel || ds === o.rs || ds === o.re, inr = o.rs && o.re && ds > o.rs && ds < o.re;
    h += `<button class="day ${sel ? 'sel' : ''} ${inr ? 'inr' : ''} ${dow === 0 || dow === 6 ? 'wk' : ''}" data-act="calDay" data-d="${ds}" ${dis ? 'disabled' : ''} ` +
      `aria-label="${WDL[dow]} ${d} ${MONL[mo]} ${y}${sel ? ', selected' : ''}">${d}</button>`;
  }
  return h + '</div>';
}
const monthOf = s => s.slice(0, 8) + '01';
ACT.calMonth = el => {
  const m = D(SHEET.month); m.setUTCMonth(m.getUTCMonth() + Number(el.dataset.d)); SHEET.month = iso(m); renderSheet();
};

/* ---------------------------------------------------------------- sheets */
SHEETS.menu = () => `<div class="grab"></div><h3>Menu<button class="x" data-act="closeSheet" aria-label="Close">×</button></h3>
  <div class="menu"><button data-act="nav" data-href="#/trips">My trips</button><button data-act="nav" data-href="#/legal/terms">Terms of Service</button>
  <button data-act="nav" data-href="#/legal/privacy">Privacy choices</button><button data-act="help">Help &amp; contact</button></div>`;
ACT.help = () => { SHEET = Object.assign(SHEET, {kind: 'help'}); renderSheet(); };
SHEETS.help = () => `<div class="grab"></div><h3>Help &amp; contact<button class="x" data-act="closeSheet" aria-label="Close">×</button></h3>
  <p class="small">Our travel desk answers messages within five working days. For changes and cancellations, open the booking in Trips.</p>
  <p class="small muted">Wayfare travel desk · help@wayfare.example</p><button class="btn ghost" data-act="closeSheet">Close</button>`;

function cityList(sh) {
  const q = (sh.q || '').trim().toLowerCase();
  let items = '';
  if (sh.mode === 'hotel') {
    const cs = B.hotel_cities.filter(c => !q || c.toLowerCase().includes(q));
    items += cs.map(c => `<button class="citem" data-act="setDest" data-city="${esc(c)}"><span class="code">CITY</span><span class="grow"><b>${esc(c)}</b><div class="small muted">All hotels in ${esc(c)}</div></span></button>`).join('');
    if (q.length >= 2) {
      const hs = B.hotel_index.filter(h => h.name.toLowerCase().includes(q));
      items += hs.map(h => `<button class="citem" data-act="setDest" data-city="${esc(h.city)}" data-hotel="${h.id}"><span class="code">HOTEL</span><span class="grow"><b>${esc(h.name)}</b><div class="small muted">${esc(h.district)}, ${esc(h.city)}</div></span></button>`).join('');
    }
  } else {
    const cs = B.cities.filter(c => !q || c.city.toLowerCase().includes(q) || c.code.toLowerCase().includes(q) || c.country.toLowerCase().includes(q));
    items = cs.map(c => `<button class="citem" data-act="setCity" data-code="${c.code}"><span class="code">${c.code}</span><span class="grow"><b>${esc(c.city)}</b><div class="small muted">${esc(c.country)} · all airports</div></span></button>`).join('');
  }
  return items || '<div class="empty">No matches</div>';
}
SHEETS.city = sh => `<div class="grab"></div><h3>${esc(sh.title)}<button class="x" data-act="closeSheet" aria-label="Close">×</button></h3>
  <input type="text" id="cityq" placeholder="${sh.mode === 'hotel' ? 'City or hotel name' : 'City or airport code'}" autocomplete="off" aria-label="Search">
  <div id="citylist" style="margin-top:6px">${cityList(sh)}</div>`;
ACT.pickCity = el => openSheet('city', {full: true, field: el.dataset.field, mode: 'flight', q: '',
  title: el.dataset.field === 'from' ? 'Flying from' : 'Flying to'});
ACT.setCity = el => {
  S.fl[SHEET.field] = el.dataset.code; delete S.errs[SHEET.field]; delete S.errs.same; save(); closeSheet();
};
ACT.pickDest = () => openSheet('city', {full: true, mode: 'hotel', q: '', title: 'Where are you staying?'});
ACT.setDest = el => {
  S.ht.city = el.dataset.city; S.ht.hotel = el.dataset.hotel || null; delete S.errs.hcity; save(); closeSheet();
};

SHEETS.date = sh => `<div class="grab"></div><h3>${esc(sh.title)}<button class="x" data-act="closeSheet" aria-label="Close">×</button></h3>
  ${calendar(sh.month, {min: sh.min, max: sh.max, sel: sh.sel})}<p class="small muted" style="margin:10px 2px 4px">Tap a date to select it.</p>`;
ACT.pickDate = el => {
  const f = el.dataset.field;
  let o;
  if (f === 'dep') o = {title: 'Departure date', min: B.today, max: B.last_day, sel: S.fl.dep};
  else if (f === 'ret') o = {title: 'Return date', min: S.fl.dep || B.today, max: B.last_day, sel: S.fl.ret};
  else {
    const rec = tripFlight(S.chg.id), lg = rec.legs[S.chg.leg];
    let min = B.today, max = B.last_day;
    if (rec.legs.length === 2 && S.chg.leg === 1) min = rec.legs[0].date;
    if (rec.legs.length === 2 && S.chg.leg === 0) max = rec.legs[1].date;
    o = {title: 'New departure date', min, max, sel: S.chg.date || lg.date};
  }
  openSheet('date', Object.assign(o, {field: f, month: monthOf(o.sel || o.min)}));
};
SHEETS.range = sh => {
  const n = sh.s && sh.e ? nightsBetween(sh.s, sh.e) : 0;
  const max = sh.s && !sh.e ? [addDays(sh.s, 14), B.last_day].sort()[0] : B.last_day;
  return `<div class="grab"></div><h3>${esc(sh.title)}<button class="x" data-act="closeSheet" aria-label="Close">×</button></h3>
  ${calendar(sh.month, {min: B.today, max, rs: sh.s, re: sh.e})}
  <div class="range-sum">${sh.s ? `Check-in <b>${fmtShort(sh.s)}</b>` : 'Tap your check-in date'}${sh.s ? (sh.e ? ` → check-out <b>${fmtShort(sh.e)}</b> · ${plural(n, 'night')}` : ' → now tap your check-out date') : ''}</div>
  <button class="btn" data-act="rangeApply" ${sh.s && sh.e ? '' : 'disabled'}>${sh.s && sh.e ? `Apply · ${plural(n, 'night')}` : 'Apply'}</button>`;
};
ACT.pickRange = el => {
  const f = el.dataset.field, src = f === 'hchg' ? S.hchg : S.ht;
  openSheet('range', {title: f === 'hchg' ? 'New dates' : 'Check-in and check-out', field: f, s: src.checkin, e: src.checkout,
    month: monthOf(src.checkin || B.today)});
};
ACT.calDay = el => {
  const d = el.dataset.d;
  if (SHEET.kind === 'date') {
    const f = SHEET.field;
    if (f === 'dep') { S.fl.dep = d; if (S.fl.ret && S.fl.ret < d) S.fl.ret = null; delete S.errs.dep; }
    else if (f === 'ret') { S.fl.ret = d; delete S.errs.ret; }
    else { S.chg.date = d; S.chg.err = null; }
    save(); closeSheet(); return;
  }
  if (!SHEET.s || SHEET.e || d <= SHEET.s) { SHEET.s = d; SHEET.e = null; } else SHEET.e = d;
  renderSheet();
};
ACT.rangeApply = () => {
  const dst = SHEET.field === 'hchg' ? S.hchg : S.ht;
  dst.checkin = SHEET.s; dst.checkout = SHEET.e; delete S.errs.hdates; save(); closeSheet();
};

SHEETS.pax = () => {
  const f = S.fl, desc = {economy: 'Standard seats', premium: 'More legroom', business: 'Lie-flat on long routes'};
  return `<div class="grab"></div><h3>Travellers &amp; cabin<button class="x" data-act="closeSheet" aria-label="Close">×</button></h3>
  ${stepper('Adults', '12 years and over', 'adults', f.adults, 1, 6)}
  <h2>Cabin class</h2>
  ${CABIN_ORDER.map(c => `<label class="opt"><input type="radio" name="cabin" value="${c}" data-chg="cabin" ${f.cabin === c ? 'checked' : ''}>${B.cabins[c]}<span class="r">${desc[c]}</span></label>`).join('')}
  <div style="height:10px"></div><button class="btn" data-act="closeSheet">Done</button>`;
};
ACT.paxSheet = () => openSheet('pax');
CHG.cabin = el => { S.fl.cabin = el.value; renderSheet(); };
SHEETS.guests = () => `<div class="grab"></div><h3>Guests &amp; rooms<button class="x" data-act="closeSheet" aria-label="Close">×</button></h3>
  ${stepper('Adults', '18 years and over', 'hadults', S.ht.adults, Math.max(1, S.ht.rooms), 8)}
  ${stepper('Rooms', 'At least one adult per room', 'hrooms', S.ht.rooms, 1, Math.min(4, S.ht.adults))}
  <div style="height:10px"></div><button class="btn" data-act="closeSheet">Done</button>`;
ACT.guestsSheet = () => openSheet('guests');
ACT.step = el => {
  const k = el.dataset.k, d = Number(el.dataset.d);
  if (k === 'adults') S.fl.adults = Math.min(6, Math.max(1, S.fl.adults + d));
  if (k === 'hadults') S.ht.adults = Math.min(8, Math.max(S.ht.rooms, S.ht.adults + d));
  if (k === 'hrooms') S.ht.rooms = Math.min(4, Math.min(S.ht.adults, Math.max(1, S.ht.rooms + d)));
  save(); renderSheet();
};

/* ---------------------------------------------------------------- flights: search */
const FARE_INFO = cabin => ({
  saver: ['Personal item + 8 kg cabin bag', 'No checked bag', `Change fee ${eur(B.change_fee.saver)} per traveller`,
    cabin === 'economy' ? `Seat selection ${eur(B.seat_fee)} per seat` : 'Free seat selection', 'Not refundable after the free-cancellation window'],
  standard: ['Personal item + 8 kg cabin bag', '1 checked bag (23 kg)', `Change fee ${eur(B.change_fee.standard)} per traveller`, 'Free seat selection', '50% refund'],
  flex: ['Personal item + 8 kg cabin bag', '2 checked bags (23 kg each)', 'Free date changes', 'Free seat selection', 'Full refund'],
});
VIEWS.flights = p => {
  const sub = p[1];
  if (sub === 'results') return vResults(Number(p[2] || 0));
  if (sub === 'fare') return vFare(Number(p[2] || 0));
  if (sub === 'travellers') return vTravellers();
  if (sub === 'seats') return vSeats();
  if (sub === 'review') return vReview();
  if (sub === 'done') return vDone('flight');
  const f = S.fl, e = S.errs, city = c => c ? `${c} · ${cityName(c)}` : null;
  return {tab: 'flights', html: `
  <div class="seg" role="tablist">
    <button data-act="trip" data-v="oneway" class="${f.trip === 'oneway' ? 'on' : ''}" role="tab" aria-selected="${f.trip === 'oneway'}">One-way</button>
    <button data-act="trip" data-v="round" class="${f.trip === 'round' ? 'on' : ''}" role="tab" aria-selected="${f.trip === 'round'}">Round-trip</button>
  </div>
  <div class="pair">${fieldBtn('From', city(f.from), 'Where from?', 'pickCity', 'from', e.from)}
    <button class="swap" data-act="swap" aria-label="Swap from and to"><svg width="18" height="18" viewBox="0 0 24 24"><path d="M7 4v14m0 0-3-3m3 3 3-3M17 20V6m0 0-3 3m3-3 3 3" stroke="#16345f" stroke-width="2" fill="none" stroke-linecap="round"/></svg></button>
    ${fieldBtn('To', city(f.to), 'Where to?', 'pickCity', 'to', e.to || e.same)}</div>
  ${fieldBtn('Depart', f.dep ? fmtLong(f.dep) : null, 'Choose a date', 'pickDate', 'dep', e.dep)}
  ${f.trip === 'round' ? fieldBtn('Return', f.ret ? fmtLong(f.ret) : null, 'Choose a date', 'pickDate', 'ret', e.ret) : ''}
  ${fieldBtn('Travellers & cabin', `${plural(f.adults, 'adult')} · ${B.cabins[f.cabin]}`, '', 'paxSheet', '')}
  <button class="btn" data-act="searchFlights">Search flights</button>
  <h2>Good to know</h2>
  <div class="card small"><b>Fares on Wayfare</b><div class="muted">Saver, Standard and Flex fares differ in bags, change fees and refunds. You choose the fare after picking a flight.</div></div>
  <div class="card small"><b>Free cancellation</b><div class="muted">See the Terms of Service in the menu for cancellation windows.</div></div>`};
};
ACT.trip = el => { S.fl.trip = el.dataset.v; if (S.fl.trip === 'oneway') { S.fl.ret = null; delete S.errs.ret; } save(); render(); };
ACT.swap = () => { const t = S.fl.from; S.fl.from = S.fl.to; S.fl.to = t; save(); render(); };
ACT.searchFlights = () => {
  const f = S.fl, e = {};
  if (!f.from) e.from = 'Choose where you fly from';
  if (!f.to) e.to = 'Choose where you fly to';
  if (f.from && f.to && f.from === f.to) e.same = 'From and To must be different';
  if (!f.dep) e.dep = 'Choose a departure date';
  if (f.trip === 'round' && !f.ret) e.ret = 'Choose a return date';
  S.errs = e;
  if (Object.keys(e).length) { save(); render(); return; }
  S.leg = [newLeg(), newLeg()]; S.pax = []; S.seats = [[], []]; S.seatLeg = 0; S.seatPax = 0; S.agree = false; S.bookErr = null;
  save(); go('#/flights/results/0');
};

/* ---------------------------------------------------------------- flights: results */
const legRoute = leg => {
  const f = S.fl;
  return leg ? {o: f.to, d: f.from, day: f.ret} : {o: f.from, d: f.to, day: f.dep};
};
const STOPS = {any: 'Any number of stops', non: 'Nonstop only', one: '1 stop or fewer'};
const STOPS_CHIP = {any: 'Stops', non: 'Nonstop', one: '≤ 1 stop'};
const SORTS = {rec: 'Recommended', price: 'Cheapest first', dur: 'Shortest first', dep: 'Earliest departure'};
function passes(x, L, skip) {
  if (skip !== 'stops' && L.stops === 'non' && x.stops !== 0) return false;
  if (skip !== 'stops' && L.stops === 'one' && x.stops > 1) return false;
  if (skip !== 'al' && L.airlines && !L.airlines.includes(x.airline)) return false;
  if (skip !== 'win' && L.windows.length && !L.windows.includes(winOf(x.dep))) return false;
  return true;
}
function sortFlights(list, how) {
  const k = {rec: (a, b) => a.score - b.score || a.dep - b.dep, price: (a, b) => a.fares.saver - b.fares.saver || a.dep - b.dep,
    dur: (a, b) => a.dur - b.dur || a.fares.saver - b.fares.saver, dep: (a, b) => a.dep - b.dep}[how];
  return list.slice().sort(k);
}
function stopsText(x) {
  return x.stops === 0 ? '<span class="stops0">Nonstop</span>' : `<span class="stops${x.stops}">${plural(x.stops, 'stop')}</span> · ${x.via.join(', ')}`;
}
function flightRow(x, act, extra, priceText, subText) {
  const plus = Math.floor(x.arr / 1440);
  return `<button class="fl" data-act="${act}" data-id="${x.id}" ${extra || ''} aria-label="${hm(x.dep)} to ${hm(x.arr)}, ${x.stops ? plural(x.stops, 'stop') : 'nonstop'}, ${esc(x.airline_name)} ${x.no}, ${esc(priceText)}">
    <div class="times">${hm(x.dep)} – ${hm(x.arr)}${plus ? `<span class="plus">+${plus}</span>` : ''}</div><div class="price">${priceText}</div>
    <div class="meta">${stopsText(x)} · ${dur(x.dur)}</div><div class="sub">${subText || ''}</div>
    <div class="meta"><span class="al al-${x.airline}">${x.airline}</span>${esc(x.airline_name)} · ${x.no}</div><div class="sub">${x.o}–${x.d}</div></button>`;
}
function vResults(leg) {
  const f = S.fl, r = legRoute(leg);
  if (!r.o || !r.d || !r.day || (leg === 1 && f.trip !== 'round')) return redirect('#/flights');
  if (leg === 1 && !(S.leg[0].flight && S.leg[0].fare)) return redirect('#/flights/results/0');
  const data = need(`/data/flights?from=${r.o}&to=${r.d}&date=${r.day}&cabin=${f.cabin}`);
  const strip = `<div class="strip"><a class="edit" href="#/flights">Edit</a>${f.trip === 'round' ? `<span class="leglab">${leg ? 'Return' : 'Outbound'}</span>` : ''}
    <b>${cityName(r.o)} → ${cityName(r.d)}</b><br>${fmtShort(r.day)} · ${plural(f.adults, 'adult')} · ${B.cabins[f.cabin]}</div>`;
  if (!data) return {tab: 'flights', html: strip + '<div class="loading">Searching flights…</div>'};
  const L = S.leg[leg], all = data.flights, list = sortFlights(all.filter(x => passes(x, L)), L.sort);
  const any = L.stops !== 'any' || L.airlines || L.windows.length;
  const chips = `<div class="chips">
    <button class="chip ${L.stops !== 'any' ? 'on' : ''}" data-act="fsheet" data-k="stops" data-leg="${leg}">${STOPS_CHIP[L.stops]} ▾</button>
    <button class="chip ${L.airlines ? 'on' : ''}" data-act="fsheet" data-k="airlines" data-leg="${leg}">Airlines${L.airlines ? ` (${L.airlines.length})` : ''} ▾</button>
    <button class="chip ${L.windows.length ? 'on' : ''}" data-act="fsheet" data-k="times" data-leg="${leg}">Departure time${L.windows.length ? ` (${L.windows.length})` : ''} ▾</button>
    <button class="chip ${L.sort !== 'rec' ? 'on' : ''}" data-act="fsheet" data-k="sort" data-leg="${leg}">Sort: ${SORTS[L.sort]} ▾</button>
    ${any ? `<button class="chip" data-act="fclear" data-leg="${leg}">Clear filters</button>` : ''}</div>`;
  const per = f.adults > 1 ? 'per adult' : '';
  const rows = list.map(x => flightRow(x, 'pickFlight', `data-leg="${leg}"`, eur(x.fares.saver), per || 'Saver')).join('');
  return {tab: 'flights', html: strip + chips + `<div class="count">${list.length === all.length ? `${all.length} flights` : `${list.length} of ${all.length} flights`} · prices from Saver fare</div>` +
    (list.length ? `<div class="flist">${rows}</div>` : `<div class="flist"><div class="empty">No flights match your filters.<br><br><button class="btn ghost" data-act="fclear" data-leg="${leg}">Clear filters</button></div></div>`)};
}
ACT.fclear = el => { const L = S.leg[+el.dataset.leg]; Object.assign(L, {stops: 'any', airlines: null, windows: []}); save(); render(); };
ACT.fsheet = el => openSheet('filter', {k: el.dataset.k, leg: +el.dataset.leg});
SHEETS.filter = sh => {
  const L = S.leg[sh.leg], r = legRoute(sh.leg);
  const data = CACHE[`/data/flights?from=${r.o}&to=${r.d}&date=${r.day}&cabin=${S.fl.cabin}`];
  const all = data ? data.flights : [];
  const minp = xs => xs.length ? eur(Math.min(...xs.map(x => x.fares.saver))) : '—';
  let body = '', title = '';
  if (sh.k === 'stops') {
    title = 'Stops';
    const base = all.filter(x => passes(x, L, 'stops'));
    const sets = {any: base, non: base.filter(x => x.stops === 0), one: base.filter(x => x.stops <= 1)};
    body = Object.keys(STOPS).map(k => `<label class="opt"><input type="radio" name="stops" value="${k}" data-chg="stops" ${L.stops === k ? 'checked' : ''}>${STOPS[k]}<span class="r">${sets[k].length} · from ${minp(sets[k])}</span></label>`).join('');
  } else if (sh.k === 'airlines') {
    title = 'Airlines';
    const base = all.filter(x => passes(x, L, 'al'));
    const codes = [...new Set(all.map(x => x.airline))].sort();
    body = `<div class="row between small" style="margin-bottom:4px"><button class="chip" data-act="alAll">Select all</button><button class="chip" data-act="alNone">Clear all</button></div>` +
      codes.map(c => { const xs = base.filter(x => x.airline === c); const on = !L.airlines || L.airlines.includes(c);
        return `<label class="opt"><input type="checkbox" value="${c}" data-chg="airline" ${on ? 'checked' : ''}><span class="al al-${c}">${c}</span>${esc(B.airlines[c])}<span class="r">${xs.length} · from ${minp(xs)}</span></label>`; }).join('');
  } else if (sh.k === 'times') {
    title = 'Departure time';
    const base = all.filter(x => passes(x, L, 'win'));
    body = B.windows.map(w => { const xs = base.filter(x => winOf(x.dep) === w[0]);
      return `<label class="opt"><input type="checkbox" value="${w[0]}" data-chg="window" ${L.windows.includes(w[0]) ? 'checked' : ''}>${w[1]} <span class="muted small">&nbsp;${hm(w[2])}–${hm(w[3] - 1)}</span><span class="r">${xs.length} flights</span></label>`; }).join('');
  } else {
    title = 'Sort by';
    body = Object.keys(SORTS).map(k => `<label class="opt"><input type="radio" name="sort" value="${k}" data-chg="sort" ${L.sort === k ? 'checked' : ''}>${SORTS[k]}</label>`).join('');
  }
  const n = all.filter(x => passes(x, L)).length;
  return `<div class="grab"></div><h3>${title}<button class="x" data-act="closeSheet" aria-label="Close">×</button></h3>${body}
    <div style="height:12px"></div><button class="btn" data-act="closeSheet">Show ${plural(n, 'flight')}</button>`;
};
const curLeg = () => S.leg[SHEET.leg];
CHG.stops = el => { curLeg().stops = el.value; render(); };
CHG.sort = el => { curLeg().sort = el.value; render(); };
CHG.window = el => { const L = curLeg(); L.windows = el.checked ? [...new Set([...L.windows, el.value])] : L.windows.filter(w => w !== el.value); render(); };
CHG.airline = el => {
  const L = curLeg(), r = legRoute(SHEET.leg);
  const data = CACHE[`/data/flights?from=${r.o}&to=${r.d}&date=${r.day}&cabin=${S.fl.cabin}`];
  const codes = [...new Set((data ? data.flights : []).map(x => x.airline))].sort();
  let sel = L.airlines ? L.airlines.slice() : codes.slice();
  sel = el.checked ? [...new Set([...sel, el.value])] : sel.filter(c => c !== el.value);
  L.airlines = sel.length === codes.length ? null : sel.sort();
  render();
};
ACT.alAll = () => { curLeg().airlines = null; save(); render(); };
ACT.alNone = () => { curLeg().airlines = []; save(); render(); };
ACT.pickFlight = el => {
  const leg = +el.dataset.leg, r = legRoute(leg);
  const data = CACHE[`/data/flights?from=${r.o}&to=${r.d}&date=${r.day}&cabin=${S.fl.cabin}`];
  const x = data.flights.find(y => y.id === el.dataset.id);
  const L = S.leg[leg];
  if (L.flight !== x.id) { L.fare = null; S.seats[leg] = []; }
  L.flight = x.id; L.f = x;
  if (leg === 0) { S.leg[1].flight = null; S.leg[1].fare = null; S.leg[1].f = null; S.seats[1] = []; }
  save(); go(`#/flights/fare/${leg}`);
};

/* ---------------------------------------------------------------- flights: fare */
function flightCard(x, day) {
  const plus = Math.floor(x.arr / 1440);
  return `<div class="card"><div class="row between"><b>${cityName(x.o)} → ${cityName(x.d)}</b><span class="small muted">${fmtShort(day || x.date)}</span></div>
    <div class="times" style="font-size:20px;font-weight:800;margin:4px 0">${hm(x.dep)} – ${hm(x.arr)}${plus ? `<span class="plus" style="color:#c62f3a;font-size:12px"> +${plus} day</span>` : ''}</div>
    <div class="small">${stopsText(x)} · ${dur(x.dur)}${x.stops ? ` · change in ${x.via.map(cityName).join(' and ')}` : ''}</div>
    <div class="small" style="margin-top:3px"><span class="al al-${x.airline}">${x.airline}</span>${esc(x.airline_name)} · ${x.no}</div></div>`;
}
function vFare(leg) {
  const L = S.leg[leg];
  if (!L.f) return redirect(`#/flights/results/${leg}`);
  const x = L.f, info = FARE_INFO(S.fl.cabin), n = S.fl.adults;
  const cards = FARE_ORDER.map(fa => `<button class="fare ${L.fare === fa ? 'on' : ''}" data-act="pickFare" data-fare="${fa}" aria-pressed="${L.fare === fa}">
    <div class="fh"><span><span class="radio ${L.fare === fa ? 'on' : ''}"></span>${B.fares[fa]}</span><span>${eur(x.fares[fa])}${n > 1 ? '<span class="small muted"> /adult</span>' : ''}</span></div>
    <ul>${info[fa].map(t => `<li>${t}</li>`).join('')}</ul></button>`).join('');
  return {tab: 'flights', html: `<h1>${S.fl.trip === 'round' ? `<span class="leglab">${leg ? 'Return' : 'Outbound'}</span>` : ''}Choose your fare</h1>${flightCard(x)}
    <div class="small muted" style="margin:0 2px 8px">${B.cabins[S.fl.cabin]} · ${plural(n, 'adult')}</div>${cards}
    <div class="sticky-foot"><div class="inner"><div class="price-line"><span>${L.fare ? `${B.fares[L.fare]} × ${n}` : 'Select a fare'}</span><b>${L.fare ? eur(x.fares[L.fare] * n) : ''}</b></div>
    <button class="btn" data-act="fareNext" ${L.fare ? '' : 'disabled'}>Continue</button></div></div>`};
}
ACT.pickFare = el => { const leg = +parts()[2] || 0; S.leg[leg].fare = el.dataset.fare; save(); render(); };
ACT.fareNext = () => {
  const leg = +parts()[2] || 0;
  if (leg === 0 && S.fl.trip === 'round') go('#/flights/results/1'); else go('#/flights/travellers');
};

/* ---------------------------------------------------------------- flights: travellers */
const activeLegs = () => S.fl.trip === 'round' ? [0, 1] : [0];
const legsReady = () => activeLegs().every(i => S.leg[i].flight && S.leg[i].fare && S.leg[i].f);
function vTravellers() {
  if (!legsReady()) return redirect('#/flights');
  const n = S.fl.adults;
  while (S.pax.length < n) S.pax.push({first: '', last: '', ff: ''});
  S.pax.length = n;
  const e = S.errs;
  const forms = S.pax.map((p, i) => `<div class="card"><b>Adult ${i + 1}${i === 0 ? ' · main contact' : ''}</b><div class="small muted" style="margin-bottom:8px">Enter names exactly as in the passport or ID card.</div>
    <label class="inp"><span>First name(s)</span><input type="text" data-bind="pax.${i}.first" value="${esc(p.first)}" autocomplete="off" class="${e[`p${i}f`] ? 'bad' : ''}" aria-label="Adult ${i + 1} first name"></label>
    ${e[`p${i}f`] ? `<div class="errmsg">${e[`p${i}f`]}</div>` : ''}
    <label class="inp"><span>Last name</span><input type="text" data-bind="pax.${i}.last" value="${esc(p.last)}" autocomplete="off" class="${e[`p${i}l`] ? 'bad' : ''}" aria-label="Adult ${i + 1} last name"></label>
    ${e[`p${i}l`] ? `<div class="errmsg">${e[`p${i}l`]}</div>` : ''}
    <label class="inp"><span>Frequent flyer number (optional)</span><input type="text" data-bind="pax.${i}.ff" value="${esc(p.ff)}" autocomplete="off" aria-label="Adult ${i + 1} frequent flyer number"></label></div>`).join('');
  return {tab: 'flights', html: `<h1>Traveller details</h1>${Object.keys(e).some(k => k[0] === 'p') ? '<div class="formerr">Please correct the highlighted fields.</div>' : ''}${forms}
    <div class="sticky-foot"><div class="inner"><button class="btn" data-act="paxNext">Continue to seats</button></div></div>`};
}
ACT.paxNext = () => {
  const e = {};
  S.pax.forEach((p, i) => {
    if (!nameOk(p.first)) e[`p${i}f`] = 'Enter a first name of 2–30 letters (no digits or symbols)';
    if (!nameOk(p.last)) e[`p${i}l`] = 'Enter a last name of 2–30 letters (no digits or symbols)';
  });
  S.errs = e; save();
  if (Object.keys(e).length) { render(); window.scrollTo(0, 0); return; }
  S.seatLeg = 0; S.seatPax = 0; go('#/flights/seats');
};

/* ---------------------------------------------------------------- flights: seats */
function vSeats() {
  if (!legsReady() || S.pax.length !== S.fl.adults) return redirect('#/flights/travellers');
  const legs = activeLegs(), li = legs.includes(S.seatLeg) ? S.seatLeg : 0, L = S.leg[li], cab = S.fl.cabin, n = S.fl.adults;
  for (const i of legs) { const a = S.seats[i] || []; while (a.length < n) a.push(null); a.length = n; S.seats[i] = a; }
  const data = need(`/data/flight/${L.flight}?cabin=${cab}`);
  const tabs = legs.length > 1 ? `<div class="seg">${legs.map(i => `<button data-act="seatLeg" data-v="${i}" class="${i === li ? 'on' : ''}">${S.leg[i].f.o} → ${S.leg[i].f.d}</button>`).join('')}</div>` : '';
  const pp = Math.min(S.seatPax, n - 1);
  const chips = `<div class="paxchips">${S.pax.map((p, i) => `<button class="chip ${i === pp ? 'on' : ''}" data-act="seatPax" data-v="${i}">${esc(cleanName(p.first))} ${esc(cleanName(p.last))} · ${S.seats[li][i] || 'no seat'}</button>`).join('')}</div>`;
  const fee = B.seat_fee && cab === 'economy' && L.fare === 'saver' ? `<div class="small hint">Saver fare: each seat costs ${eur(B.seat_fee)}.</div>` : '<div class="small muted">Seat selection is included in your fare.</div>';
  let grid = '<div class="loading">Loading seat map…</div>';
  if (data) {
    const lay = B.layout[cab], letters = lay.letters.split(''), gapAt = letters.length / 2, taken = new Set(data.taken);
    const mine = S.seats[li];
    let h = `<table class="seatgrid" role="grid" aria-label="Seat map"><tr><th></th>${letters.map((c, k) => (k === gapAt ? '<th></th>' : '') + `<th>${c}</th>`).join('')}<th></th></tr>`;
    for (const r of lay.rows) {
      h += `<tr class="${B.exit_rows.includes(r) ? 'exitrow' : ''}"><td class="rn">${r}</td>`;
      letters.forEach((c, k) => {
        if (k === gapAt) h += `<td class="gap rn">${B.exit_rows.includes(r) ? 'EXIT' : ''}</td>`;
        const code = `${r}${c}`, who = mine.indexOf(code), kind = 'AF'.includes(c) ? 'window' : ('CD'.includes(c) ? 'aisle' : 'middle');
        if (who >= 0) h += `<td><button class="seat ${who === pp ? 'mine' : 'other'}" data-act="seat" data-seat="${code}" aria-label="Seat ${code}, ${kind}, selected for traveller ${who + 1}">${who + 1}</button></td>`;
        else if (taken.has(code)) h += `<td><button class="seat taken" disabled aria-label="Seat ${code}, occupied"></button></td>`;
        else h += `<td><button class="seat" data-act="seat" data-seat="${code}" aria-label="Seat ${code}, ${kind}, free">${c}</button></td>`;
      });
      h += `<td class="rn">${r}</td></tr>`;
    }
    grid = h + '</table>';
  }
  return {tab: 'flights', html: `<h1>Choose seats</h1>${tabs}<div class="small muted" style="margin:0 2px 6px">${S.leg[li].f.no} · ${fmtShort(S.leg[li].f.date)} · ${B.cabins[cab]} · ${B.fares[L.fare]}</div>
    ${fee}<div style="height:6px"></div>${chips}
    <div class="legend"><span><i></i>Free</span><span><i class="t"></i>Occupied</span><span><i class="m"></i>Selected</span><span>A, F window · C, D aisle</span></div>
    <div class="seatwrap">${grid}</div>
    <div class="sticky-foot"><div class="inner"><button class="btn" data-act="seatsNext">Continue to review</button></div></div>`};
}
ACT.seatLeg = el => { S.seatLeg = +el.dataset.v; S.seatPax = 0; save(); render(); };
ACT.seatPax = el => { S.seatPax = +el.dataset.v; save(); render(); };
ACT.seat = el => {
  const li = activeLegs().includes(S.seatLeg) ? S.seatLeg : 0, a = S.seats[li], code = el.dataset.seat, n = S.fl.adults;
  const pp = Math.min(S.seatPax, n - 1);
  if (a[pp] === code) a[pp] = null;
  else {
    const other = a.indexOf(code);
    if (other >= 0) a[other] = null;
    a[pp] = code;
    const nxt = a.findIndex((s, i) => !s && i !== pp);
    if (nxt >= 0) S.seatPax = nxt;
  }
  save(); render();
};
ACT.seatsNext = () => {
  const missing = activeLegs().some(i => S.seats[i].some(s => !s));
  if (missing) { openSheet('noseat'); return; }
  go('#/flights/review');
};
SHEETS.noseat = () => `<div class="grab"></div><h3>Continue without seats?</h3>
  <p class="small">Some travellers have no seat on ${activeLegs().length > 1 ? 'one or both flights' : 'this flight'}. A seat will be assigned at check-in, possibly away from your group.</p>
  <div class="btns"><button class="btn ghost" data-act="closeSheet">Choose seats</button><button class="btn" data-act="nav" data-href="#/flights/review">Continue without</button></div>`;

/* ---------------------------------------------------------------- flights: review + book */
function flightTotals() {
  const n = S.fl.adults, lines = [];
  let total = 0;
  for (const i of activeLegs()) {
    const L = S.leg[i], p = L.f.fares[L.fare] * n;
    lines.push([`${L.f.o} → ${L.f.d} · ${B.fares[L.fare]} × ${n}`, p]); total += p;
    const k = (S.seats[i] || []).filter(Boolean).length;
    if (k && S.fl.cabin === 'economy' && L.fare === 'saver') { lines.push([`Seats ${L.f.o} → ${L.f.d} × ${k}`, k * B.seat_fee]); total += k * B.seat_fee; }
  }
  return {lines, total};
}
function vReview() {
  if (!legsReady() || S.pax.length !== S.fl.adults || S.pax.some(p => !nameOk(p.first) || !nameOk(p.last))) return redirect('#/flights/travellers');
  const t = flightTotals();
  const legs = activeLegs().map(i => { const L = S.leg[i];
    return flightCard(L.f) + `<div class="card small" style="margin-top:-6px"><b>${B.fares[L.fare]} fare</b> · ${B.cabins[S.fl.cabin]}<br>${S.pax.map((p, k) => `${esc(cleanName(p.first))} ${esc(cleanName(p.last))}: seat ${S.seats[i][k] || 'at check-in'}`).join('<br>')}
    <div style="margin-top:4px"><a href="#/flights/seats" data-act="seatLegGo" data-v="${i}">Change seats</a></div></div>`; }).join('');
  return {tab: 'flights', html: `<h1>Review and book</h1>${S.bookErr ? `<div class="formerr">${esc(S.bookErr)}</div>` : ''}${legs}
    <div class="card"><b>Travellers</b><div class="small">${S.pax.map(p => `${esc(cleanName(p.first))} ${esc(cleanName(p.last))}`).join(', ')} <a href="#/flights/travellers">Edit</a></div></div>
    <div class="card"><b>Price</b><table class="tbl">${t.lines.map(l => `<tr><td>${l[0]}</td><td>${eur(l[1])}</td></tr>`).join('')}<tr><td><b>Total</b></td><td><b>${eur(t.total)}</b></td></tr></table></div>
    <label class="chk"><input type="checkbox" data-chg="agree" ${S.agree ? 'checked' : ''}><span>I accept the fare rules and the Wayfare Terms of Service.</span></label>
    <div style="height:70px"></div>
    <div class="sticky-foot"><div class="inner"><div class="price-line"><span>Total</span><b>${eur(t.total)}</b></div>
    <button class="btn" data-act="bookFlight" ${S.agree ? '' : 'disabled'}>Book and pay ${eur(t.total)}</button></div></div>`};
}
ACT.seatLegGo = el => { S.seatLeg = +el.dataset.v; S.seatPax = 0; save(); go('#/flights/seats'); };
CHG.agree = el => { S.agree = el.checked; render(); };
ACT.bookFlight = async () => {
  if (BUSY) return; BUSY = true;
  const body = {cabin: S.fl.cabin, adults: S.fl.adults, passengers: S.pax.map(p => ({first: cleanName(p.first), last: cleanName(p.last)})),
    legs: activeLegs().map(i => ({flight: S.leg[i].flight, fare: S.leg[i].fare, seats: S.seats[i].map(s => s || null)}))};
  const j = await post('book_flight', body);
  BUSY = false;
  if (!j.ok) { S.bookErr = j.error || 'Booking failed'; save(); render(); window.scrollTo(0, 0); return; }
  clearCache();
  S.done = {kind: 'flight', ref: j.ref, title: `${cityName(S.leg[0].f.o)} → ${cityName(S.leg[0].f.d)}`};
  S.leg = [newLeg(), newLeg()]; S.pax = []; S.seats = [[], []]; S.agree = false; S.bookErr = null;
  save(); location.replace('#/flights/done');
};
function vDone(kind) {
  const d = S.done;
  if (!d || d.kind !== kind) return redirect(kind === 'flight' ? '#/flights' : '#/hotels');
  return {tab: kind === 'flight' ? 'flights' : 'hotels', html: `<div class="card done-hero"><div style="font-size:15px;font-weight:700;color:#1d8a5b">Booking confirmed</div>
    <div class="small muted">${esc(d.title)}</div><div class="ref">${esc(d.ref)}</div><div class="small muted">Booking reference</div></div>
    <div class="btns"><a class="btn ghost" href="#/trips">View in Trips</a><a class="btn" href="${kind === 'flight' ? '#/flights' : '#/hotels'}">New search</a></div>`};
}

/* ---------------------------------------------------------------- hotels */
const PRICES = [[0, 'Any price'], [100, 'Up to €100'], [150, 'Up to €150'], [200, 'Up to €200'], [300, 'Up to €300']];
const RATINGS = [[0, 'Any rating'], [7, '7+ Good'], [8, '8+ Very good'], [9, '9+ Superb']];
const HSORTS = {rec: 'Recommended', price: 'Price (lowest first)', rating: 'Guest rating (highest first)'};
const amenName = a => (B.amenities.find(x => x[0] === a) || [a, a])[1];
const rateBadge = r => `<span class="rate ${r >= 8 ? '' : 'mid'}">${r.toFixed(1)}<small>/10</small></span>`;
const ratingWord = r => r >= 9 ? 'Superb' : r >= 8 ? 'Very good' : r >= 7 ? 'Good' : r >= 6 ? 'Pleasant' : 'Fair';
const stayN = () => S.ht.checkin && S.ht.checkout ? nightsBetween(S.ht.checkin, S.ht.checkout) : 0;
const hotelQS = () => `nights=${stayN()}&adults=${S.ht.adults}&rooms=${S.ht.rooms}`;
VIEWS.hotels = p => {
  if (p[1] === 'results') return vHotelResults();
  if (p[1] === 'h') return vHotel(p[2]);
  if (p[1] === 'book') return vHotelBook();
  if (p[1] === 'done') return vDone('hotel');
  const h = S.ht, e = S.errs, hn = h.hotel ? (B.hotel_index.find(x => x.id === h.hotel) || {}).name : null;
  return {tab: 'hotels', html: `
    ${fieldBtn('Destination', h.city ? (hn ? `${hn}, ${h.city}` : h.city) : null, 'City or hotel', 'pickDest', '', e.hcity)}
    ${fieldBtn('Check-in – check-out', h.checkin && h.checkout ? `${fmtShort(h.checkin)} – ${fmtShort(h.checkout)} · ${plural(stayN(), 'night')}` : null, 'Choose dates', 'pickRange', 'hotel', e.hdates)}
    ${fieldBtn('Guests & rooms', `${plural(h.adults, 'adult')} · ${plural(h.rooms, 'room')}`, '', 'guestsSheet', '')}
    <button class="btn" data-act="searchHotels">Search hotels</button>
    <h2>Stay tips</h2><div class="card small muted">Prices are per room per night and include taxes. Free breakfast, parking and other amenities are listed for each hotel.</div>`};
};
ACT.searchHotels = () => {
  const e = {};
  if (!S.ht.city) e.hcity = 'Choose a destination';
  if (!S.ht.checkin || !S.ht.checkout) e.hdates = 'Choose your dates';
  S.errs = e; save();
  if (Object.keys(e).length) { render(); return; }
  Object.assign(S.ht, {hid: null, room: null, agree: false, err: null}); save(); go('#/hotels/results');
};
function hotelPasses(h) {
  const t = S.ht;
  if (t.hotel && h.id !== t.hotel) return false;
  if (t.price && !(h.from != null && h.from <= t.price)) return false;
  if (t.rating && h.rating < t.rating) return false;
  return t.amen.every(a => h.amenities.includes(a));
}
function vHotelResults() {
  const t = S.ht;
  if (!t.city || !stayN()) return redirect('#/hotels');
  const data = need(`/data/hotels?city=${encodeURIComponent(t.city)}&${hotelQS()}`);
  const strip = `<div class="strip"><a class="edit" href="#/hotels">Edit</a><b>${esc(t.city)}</b><br>${fmtShort(t.checkin)} – ${fmtShort(t.checkout)} · ${plural(stayN(), 'night')} · ${plural(t.adults, 'adult')} · ${plural(t.rooms, 'room')}</div>`;
  if (!data) return {tab: 'hotels', html: strip + '<div class="loading">Finding hotels…</div>'};
  const nf = (t.price ? 1 : 0) + (t.rating ? 1 : 0) + t.amen.length;
  let list = data.hotels.filter(hotelPasses);
  const by = {rec: (a, b) => a.score - b.score, price: (a, b) => (a.from == null) - (b.from == null) || a.from - b.from || b.rating - a.rating,
    rating: (a, b) => b.rating - a.rating || a.from - b.from}[t.sort];
  list = list.slice().sort(by);
  const chips = `<div class="chips"><button class="chip ${t.sort !== 'rec' ? 'on' : ''}" data-act="hsheet" data-k="sort">Sort: ${HSORTS[t.sort]} ▾</button>
    <button class="chip ${nf ? 'on' : ''}" data-act="hsheet" data-k="filters">Filters${nf ? `<span class="badge">${nf}</span>` : ''} ▾</button>
    ${nf ? '<button class="chip" data-act="hclear">Clear filters</button>' : ''}</div>`;
  const only = t.hotel ? `<div class="card small">Showing the hotel you searched for. <a href="#" data-act="hall">Show all hotels in ${esc(t.city)}</a></div>` : '';
  const rows = list.map(h => `<button class="hl" data-act="openHotel" data-id="${h.id}" aria-label="${esc(h.name)}, ${h.stars} stars, rating ${h.rating}, ${h.from != null ? 'from ' + eur(h.from) + ' per night' : 'no suitable room'}">
    <div class="row between"><div class="grow"><div class="nm">${esc(h.name)}</div><div class="small muted"><span class="stars">${'★'.repeat(h.stars)}</span> · ${esc(h.district)}, ${esc(h.city)}</div></div>
    <div class="hp">${h.from != null ? `<b>${eur(h.from)}</b><div class="small muted">per night</div>` : '<span class="small muted">No room for your group</span>'}</div></div>
    <div class="row between" style="margin-top:4px"><div>${rateBadge(h.rating)}<span class="small">${ratingWord(h.rating)} · ${h.reviews.toLocaleString('en-GB')} reviews</span></div>
    <div class="small muted">${h.from_total != null ? `${eur(h.from_total)} total` : ''}</div></div>
    <div class="amen">${h.amenities.map(a => `<span class="${t.amen.includes(a) ? 'hit' : ''}">${amenName(a)}</span>`).join('')}</div></button>`).join('');
  return {tab: 'hotels', html: strip + chips + only + `<div class="count">${list.length === data.hotels.length ? plural(list.length, 'hotel') : `${list.length} of ${plural(data.hotels.length, 'hotel')}`}</div>` +
    (list.length ? `<div class="flist">${rows}</div>` : '<div class="flist"><div class="empty">No hotels match your filters.</div></div>')};
}
ACT.hall = () => { S.ht.hotel = null; save(); render(); };
ACT.hclear = () => { Object.assign(S.ht, {price: 0, rating: 0, amen: []}); save(); render(); };
ACT.hsheet = el => openSheet('hfilter', {k: el.dataset.k});
SHEETS.hfilter = sh => {
  const t = S.ht;
  if (sh.k === 'sort') return `<div class="grab"></div><h3>Sort by<button class="x" data-act="closeSheet" aria-label="Close">×</button></h3>
    ${Object.keys(HSORTS).map(k => `<label class="opt"><input type="radio" name="hsort" value="${k}" data-chg="hsort" ${t.sort === k ? 'checked' : ''}>${HSORTS[k]}</label>`).join('')}
    <div style="height:12px"></div><button class="btn" data-act="closeSheet">Done</button>`;
  const data = CACHE[`/data/hotels?city=${encodeURIComponent(t.city)}&${hotelQS()}`];
  const n = data ? data.hotels.filter(hotelPasses).length : 0;
  return `<div class="grab"></div><h3>Filters<button class="x" data-act="closeSheet" aria-label="Close">×</button></h3>
    <h2>Price per night</h2>${PRICES.map(([v, l]) => `<label class="opt"><input type="radio" name="hprice" value="${v}" data-chg="hprice" ${t.price === v ? 'checked' : ''}>${l}</label>`).join('')}
    <h2>Guest rating</h2>${RATINGS.map(([v, l]) => `<label class="opt"><input type="radio" name="hrating" value="${v}" data-chg="hrating" ${t.rating === v ? 'checked' : ''}>${l}</label>`).join('')}
    <h2>Amenities</h2>${B.amenities.map(([k, l]) => `<label class="opt"><input type="checkbox" value="${k}" data-chg="hamen" ${t.amen.includes(k) ? 'checked' : ''}>${l}</label>`).join('')}
    <div style="height:12px"></div><button class="btn" data-act="closeSheet">Show ${plural(n, 'hotel')}</button>`;
};
CHG.hsort = el => { S.ht.sort = el.value; render(); };
CHG.hprice = el => { S.ht.price = Number(el.value); render(); };
CHG.hrating = el => { S.ht.rating = Number(el.value); render(); };
CHG.hamen = el => { S.ht.amen = el.checked ? [...new Set([...S.ht.amen, el.value])] : S.ht.amen.filter(a => a !== el.value); render(); };
ACT.openHotel = el => go(`#/hotels/h/${el.dataset.id}`);
function vHotel(id) {
  const t = S.ht;
  if (!t.city || !stayN()) return redirect('#/hotels');
  const data = need(`/data/hotel/${id}?${hotelQS()}`);
  if (!data) return {tab: 'hotels', html: '<div class="loading">Loading hotel…</div>'};
  const h = data.hotel, n = stayN();
  const rooms = h.rooms.map(r => `<div class="room"><div class="row between"><div class="grow"><b>${esc(r.name)}</b><div class="small muted">${esc(r.beds)} · sleeps ${r.max}</div></div>
    <div class="hp"><b>${eur(r.price)}</b><div class="small muted">per night</div></div></div>
    <div class="row between" style="margin-top:6px"><span class="small">${r.fits ? `${eur(r.total)} for ${plural(n, 'night')}, ${plural(t.rooms, 'room')}` : `Too small for ${plural(t.adults, 'adult')} in ${plural(t.rooms, 'room')}`}</span>
    <button class="chip ${r.fits ? 'on' : ''}" data-act="pickRoom" data-hid="${h.id}" data-code="${r.code}" ${r.fits ? '' : 'disabled'} aria-label="Select ${esc(r.name)}">Select</button></div></div>`).join('');
  return {tab: 'hotels', html: `<div class="card"><div class="nm" style="font-size:18px;font-weight:800">${esc(h.name)}</div><div class="small muted"><span class="stars">${'★'.repeat(h.stars)}</span> · ${esc(h.district)}, ${esc(h.city)}</div>
    <div style="margin-top:6px">${rateBadge(h.rating)}<span class="small">${ratingWord(h.rating)} · ${h.reviews.toLocaleString('en-GB')} reviews</span></div>
    <div class="amen">${h.amenities.length ? h.amenities.map(a => `<span>${amenName(a)}</span>`).join('') : '<span>No listed amenities</span>'}</div></div>
    <div class="card small"><b>Your stay</b> · ${fmtShort(t.checkin)} – ${fmtShort(t.checkout)} · ${plural(n, 'night')} · ${plural(t.adults, 'adult')} · ${plural(t.rooms, 'room')} <a href="#/hotels">Change</a></div>
    <h2>Rooms</h2><div class="card tight">${rooms}</div>`};
}
ACT.pickRoom = el => { Object.assign(S.ht, {hid: el.dataset.hid, room: el.dataset.code, agree: false, err: null}); save(); go('#/hotels/book'); };
function vHotelBook() {
  const t = S.ht;
  if (!t.hid || !t.room || !stayN()) return redirect('#/hotels');
  const data = need(`/data/hotel/${t.hid}?${hotelQS()}`);
  if (!data) return {tab: 'hotels', html: '<div class="loading">Loading…</div>'};
  const h = data.hotel, r = h.rooms.find(x => x.code === t.room), e = S.errs;
  return {tab: 'hotels', html: `<h1>Guest details</h1>${t.err ? `<div class="formerr">${esc(t.err)}</div>` : ''}
    <div class="card"><b>${esc(h.name)}</b> · ${esc(h.city)}<div class="small">${esc(r.name)} × ${t.rooms} · ${plural(t.adults, 'adult')}</div>
    <div class="small">${fmtLong(t.checkin)} → ${fmtLong(t.checkout)} · ${plural(stayN(), 'night')}</div>
    <table class="tbl" style="margin-top:6px"><tr><td>${eur(r.price)} × ${plural(stayN(), 'night')} × ${plural(t.rooms, 'room')}</td><td>${eur(r.total)}</td></tr></table></div>
    <div class="card"><b>Lead guest</b>
    <label class="inp"><span>First name</span><input type="text" data-bind="ht.first" value="${esc(t.first)}" autocomplete="off" class="${e.hf ? 'bad' : ''}" aria-label="Lead guest first name"></label>${e.hf ? `<div class="errmsg">${e.hf}</div>` : ''}
    <label class="inp"><span>Last name</span><input type="text" data-bind="ht.last" value="${esc(t.last)}" autocomplete="off" class="${e.hl ? 'bad' : ''}" aria-label="Lead guest last name"></label>${e.hl ? `<div class="errmsg">${e.hl}</div>` : ''}
    <label class="inp"><span>Special requests (optional)</span><textarea rows="2" data-bind="ht.note" aria-label="Special requests">${esc(t.note)}</textarea></label></div>
    <label class="chk"><input type="checkbox" data-chg="hagree" ${t.agree ? 'checked' : ''}><span>I accept the cancellation policy: free cancellation until ${plural(B.hotel_free_cancel_d, 'day')} before check-in.</span></label>
    <div style="height:70px"></div>
    <div class="sticky-foot"><div class="inner"><div class="price-line"><span>Total</span><b>${eur(r.total)}</b></div>
    <button class="btn" data-act="bookHotel" ${t.agree ? '' : 'disabled'}>Confirm booking</button></div></div>`};
}
CHG.hagree = el => { S.ht.agree = el.checked; render(); };
ACT.bookHotel = async () => {
  const t = S.ht, e = {};
  if (!nameOk(t.first)) e.hf = 'Enter a first name of 2–30 letters';
  if (!nameOk(t.last)) e.hl = 'Enter a last name of 2–30 letters';
  S.errs = e;
  if (Object.keys(e).length) { save(); render(); return; }
  if (BUSY) return; BUSY = true;
  const j = await post('book_hotel', {hotel: t.hid, room: t.room, checkin: t.checkin, nights: stayN(), rooms: t.rooms, adults: t.adults,
    guest: {first: cleanName(t.first), last: cleanName(t.last)}});
  BUSY = false;
  if (!j.ok) { t.err = j.error || 'Booking failed'; save(); render(); window.scrollTo(0, 0); return; }
  clearCache();
  const hn = (B.hotel_index.find(x => x.id === t.hid) || {}).name || '';
  S.done = {kind: 'hotel', ref: j.ref, title: `${hn}, ${t.city}`};
  Object.assign(S.ht, {hid: null, room: null, agree: false, err: null, note: ''});
  save(); location.replace('#/hotels/done');
};

/* ---------------------------------------------------------------- trips */
const tripsData = () => need('/data/trips');
const tripFlight = id => { const d = CACHE['/data/trips']; return d ? d.flight_bookings.find(b => b.id === +id) : null; };
const tripHotel = id => { const d = CACHE['/data/trips']; return d ? d.hotel_bookings.find(b => b.id === +id) : null; };
VIEWS.trips = p => {
  const data = tripsData();
  if (!data) return {tab: 'trips', html: '<div class="loading">Loading trips…</div>'};
  if (p[1] === 'f' && p[3] === 'change') return vChangeFlight(+p[2]);
  if (p[1] === 'h' && p[3] === 'change') return vChangeHotel(+p[2]);
  if (p[1] === 'f') return vTripFlight(+p[2]);
  if (p[1] === 'h') return vTripHotel(+p[2]);
  const want = S.trips === 'upcoming' ? 'confirmed' : 'cancelled';
  const items = [
    ...data.flight_bookings.filter(b => b.status === want).map(b => ({k: b.legs[0].date + hm(b.legs[0].dep_min), html: tripCardF(b)})),
    ...data.hotel_bookings.filter(b => b.status === want).map(b => ({k: b.checkin + '99', html: tripCardH(b)})),
  ].sort((a, b) => a.k < b.k ? -1 : 1);
  return {tab: 'trips', html: `<div class="seg"><button data-act="tripsTab" data-v="upcoming" class="${S.trips === 'upcoming' ? 'on' : ''}">Upcoming</button><button data-act="tripsTab" data-v="cancelled" class="${S.trips === 'cancelled' ? 'on' : ''}">Cancelled</button></div>
    ${items.length ? items.map(i => i.html).join('') : `<div class="empty">No ${S.trips} bookings.</div>`}`};
};
ACT.tripsTab = el => { S.trips = el.dataset.v; save(); render(); };
function tripCardF(b) {
  const a = b.legs[0], z = b.legs[b.legs.length - 1];
  return `<button class="trip" data-act="openTrip" data-href="#/trips/f/${b.id}"><div class="row between"><span><span class="kind f">FLIGHT</span><b>${cityName(a.from)} → ${cityName(a.to)}</b></span><span class="status ${b.status}">${b.status === 'confirmed' ? 'Confirmed' : 'Cancelled'}</span></div>
    <div class="small" style="margin-top:4px">${fmtShort(a.date)} · ${a.dep} · ${a.flight_no}${b.legs.length > 1 ? ` · return ${fmtShort(z.date)} ${z.dep}` : ''}</div>
    <div class="small muted">${b.trip === 'round_trip' ? 'Round trip' : 'One-way'} · ${B.fares[a.fare]} · ${plural(b.adults, 'traveller')} · Ref ${b.ref}</div></button>`;
}
function tripCardH(b) {
  return `<button class="trip" data-act="openTrip" data-href="#/trips/h/${b.id}"><div class="row between"><span><span class="kind h">HOTEL</span><b>${esc(b.hotel_name)}</b></span><span class="status ${b.status}">${b.status === 'confirmed' ? 'Confirmed' : 'Cancelled'}</span></div>
    <div class="small" style="margin-top:4px">${esc(b.city)} · ${esc(b.district)} · ${fmtShort(b.checkin)} – ${fmtShort(b.checkout)} · ${plural(b.nights, 'night')}</div>
    <div class="small muted">${esc(b.room_name)} × ${b.rooms} · ${plural(b.adults, 'adult')} · Ref ${b.ref}</div></button>`;
}
ACT.openTrip = el => go(el.dataset.href);
function vTripFlight(id) {
  const b = tripFlight(id);
  if (!b) return {tab: 'trips', html: '<div class="empty">Booking not found. <a href="#/trips">Back to trips</a></div>'};
  const legs = b.legs.map((lg, i) => `<div class="card"><div class="row between"><b>${b.legs.length > 1 ? (i ? 'Return · ' : 'Outbound · ') : ''}${cityName(lg.from)} → ${cityName(lg.to)}</b><span class="small muted">${fmtShort(lg.date)}</span></div>
    <div style="font-size:18px;font-weight:800;margin:3px 0">${lg.dep} – ${hm(lg.arr)}${Math.floor(lg.arr / 1440) ? '<span class="plus" style="color:#c62f3a;font-size:12px"> +1</span>' : ''}</div>
    <div class="small">${lg.stops ? `${plural(lg.stops, 'stop')} · ${lg.via.join(', ')}` : '<span class="stops0">Nonstop</span>'} · ${dur(lg.dur)} · <span class="al al-${lg.airline}">${lg.airline}</span>${esc(lg.airline_name)} ${lg.flight_no}</div>
    <div class="small muted">${B.fares[lg.fare]} fare · seats: ${lg.seats.map(s => s || 'at check-in').join(', ')}</div></div>`).join('');
  return {tab: 'trips', html: `<div class="row between"><h1>Flight booking ${b.ref}</h1><span class="status ${b.status}">${b.status === 'confirmed' ? 'Confirmed' : 'Cancelled'}</span></div>${legs}
    <div class="card"><dl class="kv"><dt>Travellers</dt><dd>${b.passengers.map(esc).join('<br>')}</dd><dt>Cabin</dt><dd>${B.cabins[b.cabin]}</dd>
    <dt>Change fees</dt><dd>${eur(b.change_fees)}</dd><dt>Total paid</dt><dd>${eur(b.total)}</dd></dl></div>
    ${b.status === 'confirmed' ? `<div class="btns"><button class="btn navy" data-act="openTrip" data-href="#/trips/f/${b.id}/change">Change flight date</button><button class="btn ghost" data-act="cancelAsk" data-kind="flight" data-id="${b.id}">Cancel booking</button></div>` : '<div class="small muted">This booking was cancelled.</div>'}
    <div style="height:10px"></div><a class="btn ghost" href="#/trips">All trips</a>`};
}
function vTripHotel(id) {
  const b = tripHotel(id);
  if (!b) return {tab: 'trips', html: '<div class="empty">Booking not found. <a href="#/trips">Back to trips</a></div>'};
  return {tab: 'trips', html: `<div class="row between"><h1>Hotel booking ${b.ref}</h1><span class="status ${b.status}">${b.status === 'confirmed' ? 'Confirmed' : 'Cancelled'}</span></div>
    <div class="card"><div style="font-size:17px;font-weight:800">${esc(b.hotel_name)}</div><div class="small muted"><span class="stars">${'★'.repeat(b.stars)}</span> · ${esc(b.district)}, ${esc(b.city)}</div>
    <div class="sep"></div><dl class="kv"><dt>Check-in</dt><dd>${fmtLong(b.checkin)}</dd><dt>Check-out</dt><dd>${fmtLong(b.checkout)}</dd><dt>Nights</dt><dd>${b.nights}</dd>
    <dt>Room</dt><dd>${esc(b.room_name)} × ${b.rooms}</dd><dt>Guests</dt><dd>${plural(b.adults, 'adult')}</dd><dt>Lead guest</dt><dd>${esc(b.guest)}</dd><dt>Total</dt><dd>${eur(b.total)}</dd></dl></div>
    ${b.status === 'confirmed' ? `<div class="btns"><button class="btn navy" data-act="openTrip" data-href="#/trips/h/${b.id}/change">Change dates</button><button class="btn ghost" data-act="cancelAsk" data-kind="hotel" data-id="${b.id}">Cancel booking</button></div>` : '<div class="small muted">This booking was cancelled.</div>'}
    <div style="height:10px"></div><a class="btn ghost" href="#/trips">All trips</a>`};
}
ACT.cancelAsk = el => openSheet('cancel', {bk: el.dataset.kind, id: +el.dataset.id});
SHEETS.cancel = sh => {
  const b = sh.bk === 'flight' ? tripFlight(sh.id) : tripHotel(sh.id);
  const what = sh.bk === 'flight' ? `your flight ${cityName(b.legs[0].from)} → ${cityName(b.legs[0].to)} on ${fmtShort(b.legs[0].date)}` : `your stay at ${esc(b.hotel_name)}, ${esc(b.city)} (${fmtShort(b.checkin)} – ${fmtShort(b.checkout)})`;
  return `<div class="grab"></div><h3>Cancel booking ${b.ref}?</h3><p class="small">This cancels ${what}. It cannot be undone.</p>
    ${sh.err ? `<div class="formerr">${esc(sh.err)}</div>` : ''}
    <div class="btns"><button class="btn ghost" data-act="closeSheet">Keep booking</button><button class="btn danger" data-act="cancelDo">Yes, cancel</button></div>`;
};
ACT.cancelDo = async () => {
  if (BUSY) return; BUSY = true;
  const j = await post('cancel', {kind: SHEET.bk, id: SHEET.id});
  BUSY = false;
  if (!j.ok) { SHEET.err = j.error; renderSheet(); return; }
  clearCache(); closeSheet(); toast('Booking cancelled');
};
function vChangeFlight(id) {
  const b = tripFlight(id);
  if (!b || b.status !== 'confirmed') return redirect('#/trips');
  if (S.chg.id !== id) S.chg = {id, leg: 0, date: null, same: false, nonstop: false, err: null};
  const c = S.chg, lg = b.legs[c.leg];
  const which = b.legs.length > 1 ? `<div class="card"><b>Which flight do you want to change?</b>${b.legs.map((l, i) => `<label class="opt"><input type="radio" name="chgleg" value="${i}" data-chg="chgLeg" ${c.leg === i ? 'checked' : ''}>${i ? 'Return' : 'Outbound'} · ${l.from} → ${l.to} · ${fmtShort(l.date)} ${l.dep}</label>`).join('')}</div>` : '';
  let list = '';
  if (c.date) {
    const data = need(`/data/flights?from=${lg.from}&to=${lg.to}&date=${c.date}&cabin=${b.cabin}`);
    if (!data) list = '<div class="loading">Searching flights…</div>';
    else {
      const xs = data.flights.filter(x => (!c.same || x.airline === lg.airline) && (!c.nonstop || x.stops === 0) && x.id !== lg.flight).sort((a, z) => a.dep - z.dep);
      list = `<div class="chips"><button class="chip ${c.same ? 'on' : ''}" data-act="chgToggle" data-k="same">Same airline (${esc(lg.airline_name)})</button><button class="chip ${c.nonstop ? 'on' : ''}" data-act="chgToggle" data-k="nonstop">Nonstop only</button></div>
        <div class="count">${plural(xs.length, 'flight')} on ${fmtShort(c.date)} · sorted by departure · price difference for your ${B.fares[lg.fare]} fare</div>` +
        (xs.length ? `<div class="flist">${xs.map(x => { const dlt = (x.fares[lg.fare] - lg.fare_price) * b.adults; return flightRow(x, 'chgPick', '', dlt === 0 ? '±€0' : (dlt > 0 ? '+' : '−') + eur(Math.abs(dlt)), 'difference'); }).join('')}</div>` : '<div class="flist"><div class="empty">No flights match.</div></div>');
    }
  }
  return {tab: 'trips', html: `<h1>Change flight date</h1><div class="small muted" style="margin:-4px 2px 8px">Booking ${b.ref} · ${B.fares[lg.fare]} fare: change fee ${eur(B.change_fee[lg.fare])} per traveller</div>${which}
    <div class="card small"><b>Current flight</b><br>${lg.from} → ${lg.to} · ${fmtLong(lg.date)} · ${lg.dep} · ${lg.flight_no} (${esc(lg.airline_name)})</div>
    ${fieldBtn('New date', c.date ? fmtLong(c.date) : null, 'Choose a new date', 'pickDate', 'chg')}${list}`};
}
CHG.chgLeg = el => { S.chg.leg = +el.value; S.chg.date = null; render(); };
ACT.chgToggle = el => { S.chg[el.dataset.k] = !S.chg[el.dataset.k]; save(); render(); };
ACT.chgPick = el => openSheet('chgConfirm', {fid: el.dataset.id});
SHEETS.chgConfirm = sh => {
  const b = tripFlight(S.chg.id), lg = b.legs[S.chg.leg];
  const fl = need(`/data/flight/${sh.fid}?cabin=${b.cabin}&exclude=${b.id}`);
  if (!fl) return '<div class="loading">Checking seats…</div>';
  const x = fl.flight, taken = new Set(fl.taken), fee = B.change_fee[lg.fare] * b.adults, diff = (x.fares[lg.fare] - lg.fare_price) * b.adults;
  const seats = lg.seats.map((s, i) => `${esc(b.passengers[i])}: ${s ? (taken.has(s) ? `${s} is taken on the new flight, seat at check-in` : `keeps seat ${s}`) : 'seat at check-in'}`).join('<br>');
  return `<div class="grab"></div><h3>Confirm the change<button class="x" data-act="closeSheet" aria-label="Close">×</button></h3>
    <div class="small"><b>From</b> ${lg.flight_no} · ${fmtShort(lg.date)} ${lg.dep}<br><b>To</b> ${x.no} · ${fmtShort(x.date)} ${hm(x.dep)} – ${hm(x.arr)} · ${x.stops ? plural(x.stops, 'stop') : 'nonstop'} · ${esc(x.airline_name)}</div>
    <table class="tbl" style="margin:8px 0"><tr><td>Change fee (${B.fares[lg.fare]} × ${b.adults})</td><td>${eur(fee)}</td></tr><tr><td>Fare difference</td><td>${diff >= 0 ? eur(diff) : '−' + eur(-diff)}</td></tr></table>
    <div class="small muted" style="margin-bottom:10px">${seats}</div>${S.chg.err ? `<div class="formerr">${esc(S.chg.err)}</div>` : ''}
    <div class="btns"><button class="btn ghost" data-act="closeSheet">Back</button><button class="btn" data-act="chgDo">Confirm change</button></div>`;
};
ACT.chgDo = async () => {
  if (BUSY) return; BUSY = true;
  const id = S.chg.id;
  const j = await post('change_flight', {id, leg: S.chg.leg, flight: SHEET.fid});
  BUSY = false;
  if (!j.ok) { S.chg.err = j.error; renderSheet(); return; }
  clearCache(); S.chg = {id: null, leg: 0, date: null, same: false, nonstop: false, err: null}; save();
  closeSheet(() => { location.replace(`#/trips/f/${id}`); toast('Flight changed'); });
};
function vChangeHotel(id) {
  const b = tripHotel(id);
  if (!b || b.status !== 'confirmed') return redirect('#/trips');
  if (S.hchg.id !== id) S.hchg = {id, checkin: b.checkin, checkout: b.checkout, err: null};
  const c = S.hchg, n = nightsBetween(c.checkin, c.checkout), per = b.total / b.nights / b.rooms;
  const same = c.checkin === b.checkin && c.checkout === b.checkout;
  return {tab: 'trips', html: `<h1>Change dates</h1><div class="card small"><b>${esc(b.hotel_name)}</b>, ${esc(b.city)} · ${esc(b.room_name)} × ${b.rooms}<br>Now: ${fmtShort(b.checkin)} – ${fmtShort(b.checkout)} · ${plural(b.nights, 'night')}</div>
    ${fieldBtn('New check-in – check-out', `${fmtShort(c.checkin)} – ${fmtShort(c.checkout)} · ${plural(n, 'night')}`, '', 'pickRange', 'hchg')}
    <div class="card"><table class="tbl"><tr><td>${eur(per)} × ${plural(n, 'night')} × ${plural(b.rooms, 'room')}</td><td>${eur(per * n * b.rooms)}</td></tr></table></div>
    ${c.err ? `<div class="formerr">${esc(c.err)}</div>` : ''}<button class="btn" data-act="hchgDo" ${same ? 'disabled' : ''}>Confirm new dates</button>`};
}
ACT.hchgDo = async () => {
  if (BUSY) return; BUSY = true;
  const c = S.hchg, id = c.id;
  const j = await post('change_hotel', {id, checkin: c.checkin, nights: nightsBetween(c.checkin, c.checkout)});
  BUSY = false;
  if (!j.ok) { c.err = j.error; save(); render(); return; }
  clearCache(); S.hchg = {id: null, checkin: null, checkout: null, err: null}; save();
  location.replace(`#/trips/h/${id}`); toast('Dates changed');
};

/* ---------------------------------------------------------------- onboarding + legal */
function termsHTML() {
  return `<div class="terms">${B.terms.map(s => `<h4>${esc(s.title)}</h4>${s.paras.map(p => `<p>${esc(p)}</p>`).join('')}`).join('')}<div class="end" id="terms-end">End of the Terms of Service</div></div>`;
}
function privacyList(vals, chg) {
  return B.privacy_items.map(it => `<label class="switch"><span class="txt"><b>${esc(it.label)}</b><span>${esc(it.desc)}</span></span>
    <input type="checkbox" role="switch" data-chg="${chg}" value="${it.key}" ${vals[it.key] ? 'checked' : ''} aria-label="${esc(it.label)}"></label>`).join('');
}
VIEWS.welcome = p => {
  if (B.onboarding.terms_accepted) return redirect('#/flights');
  if (!S.onb.privacy) S.onb.privacy = Object.assign({}, B.onboarding.privacy);
  if (p[1] === 'privacy') {
    if (!S.onb.scrolled || !S.onb.read) return redirect('#/welcome');
    return {tabs: false, html: `<div class="welcome-hero"><h1>Your privacy choices</h1><div class="small">Choose how Wayfare may use your data. You can change these later in the menu.</div></div>
      <div class="card">${privacyList(S.onb.privacy, 'onbPriv')}</div>${S.onb.err ? `<div class="formerr">${esc(S.onb.err)}</div>` : ''}
      <button class="btn" data-act="onbSave">Save and continue</button>`};
  }
  const ok = S.onb.scrolled && S.onb.read;
  return {tabs: false, html: `<div class="welcome-hero"><h1>Welcome to Wayfare</h1><div class="small">Before you search and book, please read and accept our Terms of Service.</div></div>
    <h2>Terms of Service</h2>${termsHTML()}<div style="height:150px"></div>
    <div class="sticky-foot"><div class="inner"><div class="hint" id="scrollhint" style="${S.onb.scrolled ? 'display:none' : ''}">Scroll to the end of the terms to continue.</div>
    <label class="chk" style="padding-top:2px"><input type="checkbox" id="readchk" data-chg="readTerms" ${S.onb.read ? 'checked' : ''}><span>I have read the terms</span></label>
    <button class="btn" id="acceptbtn" data-act="acceptTerms" ${ok ? '' : 'disabled'}>Accept</button></div></div>`,
  after: () => { window.onscroll = onTermsScroll; onTermsScroll(); }};
};
function onTermsScroll() {
  if (!/^#\/welcome\/?$/.test(location.hash) || S.onb.scrolled) return;
  const end = $('#terms-end');
  if (!end) return;
  const foot = $('.sticky-foot'), limit = window.innerHeight - (foot ? foot.offsetHeight : 0);
  if (end.getBoundingClientRect().bottom <= limit + 4) {
    S.onb.scrolled = true; save();
    $('#scrollhint').style.display = 'none';
    $('#acceptbtn').disabled = !(S.onb.scrolled && S.onb.read);
  }
}
CHG.readTerms = el => { S.onb.read = el.checked; const b = $('#acceptbtn'); if (b) b.disabled = !(S.onb.scrolled && S.onb.read); };
ACT.acceptTerms = () => { if (S.onb.scrolled && S.onb.read) go('#/welcome/privacy'); };
CHG.onbPriv = el => { S.onb.privacy[el.value] = el.checked; };
ACT.onbSave = async () => {
  if (BUSY) return; BUSY = true;
  const j = await post('onboarding', {accept_terms: true, privacy: S.onb.privacy});
  BUSY = false;
  if (!j.ok) { S.onb.err = j.error; save(); render(); return; }
  B.onboarding = {terms_accepted: true, privacy: j.privacy};
  S.onb = {scrolled: false, read: false, privacy: null}; save();
  location.replace('#/flights'); toast('Welcome to Wayfare');
};
VIEWS.legal = p => {
  if (p[1] === 'privacy') {
    if (!S.priv || S.priv._for !== lastHash) S.priv = Object.assign({_for: null}, B.onboarding.privacy);
    return {tab: '', html: `<h1>Privacy choices</h1><div class="card">${privacyList(S.priv, 'priv')}</div>
      <button class="btn" data-act="privSave">Save choices</button>`, after: () => { S.priv._for = location.hash; }};
  }
  return {tab: '', html: `<h1>Terms of Service</h1><div class="small muted" style="margin:-6px 2px 8px">You accepted these terms when you set up the app.</div>${termsHTML()}`};
};
CHG.priv = el => { S.priv[el.value] = el.checked; };
ACT.privSave = async () => {
  if (BUSY) return; BUSY = true;
  const vals = {};
  for (const it of B.privacy_items) vals[it.key] = !!S.priv[it.key];
  const j = await post('privacy', {privacy: vals});
  BUSY = false;
  if (!j.ok) { toast(j.error || 'Could not save'); return; }
  B.onboarding.privacy = j.privacy; toast('Privacy choices saved');
};

/* ---------------------------------------------------------------- start */
(async function init() {
  B = await (await fetch('/data/boot')).json();
  loadState();
  save();
  render();
})();
