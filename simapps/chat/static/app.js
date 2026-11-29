/* Huddle: single-page mobile UI. Every change goes through POST /api/<action>; data from /data/boot and /data/me.
   Routes: #/chats #/archived #/c/<conv> #/dm/<contact> #/info/<conv> #/add/<conv> #/new #/newgroup #/newgroup/name
   #/contacts #/p/<contact> #/meetings #/m/<id> #/mform/new #/mform/<id> #/settings #/settings/notifications
   #/settings/privacy #/settings/blocked #/settings/terms. Menus open by long-press or the ⋮ button. */
'use strict';

const $ = (s, r = document) => r.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const MONL = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const DOWL = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const PAL = ['#8ef0c6', '#ffd166', '#ff9fb2', '#9ad0ff', '#c3a6ff', '#ffb38a', '#a8e6a1', '#f6a6ff', '#7fe3e8', '#e8d48b'];
const SVG = {
  chats: '<svg viewBox="0 0 24 24"><path d="M4 5h16v11H9l-5 4z"/></svg>',
  contacts: '<svg viewBox="0 0 24 24"><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.6 3.4-5.5 6.5-5.5s5.7 1.9 6.5 5.5"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14.6c1.8.8 3 2.6 3.5 5.4"/></svg>',
  meetings: '<svg viewBox="0 0 24 24"><rect x="3.5" y="5" width="17" height="15" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4"/></svg>',
  settings: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/></svg>',
  back: '<svg viewBox="0 0 24 24"><path d="M15 5l-7 7 7 7"/></svg>',
  kebab: '<svg viewBox="0 0 24 24"><circle cx="12" cy="5" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="12" cy="19" r="1.3"/></svg>',
  pen: '<svg viewBox="0 0 24 24"><path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/></svg>',
  plus: '<svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg>',
  search: '<svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>',
  pin: '<svg viewBox="0 0 24 24"><path d="M9 4h6l-1 6 4 3v1H6v-1l4-3z"/><path d="M12 14v6"/></svg>',
  mute: '<svg viewBox="0 0 24 24"><path d="M11 5L6 9H3v6h3l5 4z"/><path d="M16 9l5 6M21 9l-5 6"/></svg>',
  bell: '<svg viewBox="0 0 24 24"><path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4z"/><path d="M10 20a2 2 0 0 0 4 0"/></svg>',
  archive: '<svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="5" rx="1"/><path d="M5 9v10h14V9M10 13h4"/></svg>',
  info: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/></svg>',
  cal: '<svg viewBox="0 0 24 24"><rect x="3.5" y="5" width="17" height="15" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4"/></svg>',
  msg: '<svg viewBox="0 0 24 24"><path d="M4 5h16v11H9l-5 4z"/></svg>',
  star: '<svg viewBox="0 0 24 24"><path d="M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.8L12 16.8l-5.2 2.8 1-5.8L3.5 9.7l5.9-.8z"/></svg>',
  starf: '<svg viewBox="0 0 24 24" style="fill:var(--accent)"><path d="M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.8L12 16.8l-5.2 2.8 1-5.8L3.5 9.7l5.9-.8z"/></svg>',
  block: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><path d="M6 6l12 12"/></svg>',
  people: '<svg viewBox="0 0 24 24"><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.6 3.4-5.5 6.5-5.5s5.7 1.9 6.5 5.5"/><path d="M19 8v6M16 11h6"/></svg>',
  group: '<svg viewBox="0 0 24 24"><circle cx="8" cy="9" r="3"/><circle cx="16" cy="9" r="3"/><path d="M2.5 19c.6-3 2.8-4.5 5.5-4.5s4.9 1.5 5.5 4.5M10.5 19c.6-3 2.8-4.5 5.5-4.5s4.9 1.5 5.5 4.5"/></svg>',
  send: '<svg viewBox="0 0 24 24"><path d="M3 20.5l18-8.5L3 3.5l2.5 7L14 12l-8.5 1.5z"/></svg>',
  chev: '›',
};

const S = {
  boot: null, me: null, P: {}, cur: '', layer: null, sel: null, drafts: {}, q: { chats: '', contacts: '', pick: '', newc: '' },
  mtab: 'upcoming', calMonth: '', calDay: '', ng: null, mf: null, addm: null, read: {}, scroll: {}, footKey: '',
  tos: { ticked: false, diag: false }, toBottom: false,
};

/* ---------------------------------------------------------------- data */
async function getJSON(u) { const r = await fetch(u, { cache: 'no-store' }); return r.json(); }
function saveRead() { try { sessionStorage.setItem('hd-read', JSON.stringify({ token: S.boot.token, read: S.read })); } catch (e) { /* none */ } }
async function boot() {
  S.boot = await getJSON('/data/boot');
  S.me = S.boot.me_data;
  S.P = {};
  S.boot.people.forEach((p) => { S.P[p.id] = p; });
  try { const r = JSON.parse(sessionStorage.getItem('hd-read') || 'null'); if (r && r.token === S.boot.token) S.read = r.read; } catch (e) { /* none */ }
  if (!S.calMonth) { S.calMonth = S.boot.today.slice(0, 7); S.calDay = S.boot.today; }
  render(true);
}
function resetLocal() {
  Object.assign(S, { layer: null, sel: null, drafts: {}, q: { chats: '', contacts: '', pick: '', newc: '' }, mtab: 'upcoming', calMonth: '', calDay: '',
    ng: null, mf: null, addm: null, read: {}, scroll: {}, footKey: '', tos: { ticked: false, diag: false } });
  try { sessionStorage.removeItem('hd-read'); } catch (e) { /* none */ }
}
async function refresh() {
  const me = await getJSON('/data/me');
  if (S.boot && me.token !== S.boot.token) { resetLocal(); location.hash = '#/chats'; await boot(); return false; }
  S.me = me;
  return true;
}
async function api(action, body) {
  const r = await fetch('/api/' + action, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
  let j = {};
  try { j = await r.json(); } catch (e) { /* empty */ }
  await refresh();
  if (!r.ok) { const err = new Error(j.error || 'Something went wrong'); err.fields = j.fields || {}; throw err; }
  return j;
}

/* ---------------------------------------------------------------- formatting */
function d8(iso) { const [y, m, d] = iso.slice(0, 10).split('-').map(Number); return new Date(Date.UTC(y, m - 1, d)); }
function isoOf(dt) { return dt.toISOString().slice(0, 10); }
function addDays(iso, n) { const d = d8(iso); d.setUTCDate(d.getUTCDate() + n); return isoOf(d); }
function dayLabel(iso, long) { const d = d8(iso); return long ? `${DOWL[d.getUTCDay()]}, ${MONL[d.getUTCMonth()]} ${d.getUTCDate()}` : `${DOW[d.getUTCDay()]}, ${MON[d.getUTCMonth()]} ${d.getUTCDate()}`; }
function clock(hm) { let [h, m] = hm.split(':').map(Number); const ap = h < 12 ? 'AM' : 'PM'; h = h % 12 || 12; return `${h}:${String(m).padStart(2, '0')} ${ap}`; }
function addMin(hm, n) { const [h, m] = hm.split(':').map(Number); const t = h * 60 + m + n; return `${String(Math.floor(t / 60) % 24).padStart(2, '0')}:${String(t % 60).padStart(2, '0')}`; }
function durText(n) { return n < 60 ? `${n} min` : (n % 60 ? `${Math.floor(n / 60)} h ${n % 60} min` : `${n / 60} h`); }
function remText(n) { return n === 0 ? 'None' : (n < 60 ? `${n} min before` : '1 hour before'); }
function stamp(t) {
  const day = t.slice(0, 10), today = S.boot.today;
  if (day === today) return clock(t.slice(11, 16));
  if (day === addDays(today, -1)) return 'Yesterday';
  const diff = (d8(today) - d8(day)) / 86400000;
  if (diff < 7) return DOW[d8(day).getUTCDay()];
  return `${MON[d8(day).getUTCMonth()]} ${d8(day).getUTCDate()}`;
}
function dayHead(day) { const t = S.boot.today; return day === t ? 'Today' : day === addDays(t, -1) ? 'Yesterday' : dayLabel(day); }
function initials(n) { return n.split(' ').map((w) => w[0]).slice(0, 2).join('').toUpperCase(); }
function av(name, id, cls) { return `<div class="av ${cls || ''}" style="background:${PAL[(id * 7) % PAL.length]}" aria-hidden="true">${esc(initials(name))}</div>`; }
function person(id) { return S.P[id]; }
function cinfo(id) { return S.me.contacts.find((c) => c.id === id); }
function first(id) { return person(id).first; }
function sw(on, act, label, extra) { return `<button class="sw" role="switch" aria-checked="${on ? 'true' : 'false'}" aria-label="${esc(label)}" data-act="${act}" ${extra || ''}></button>`; }

/* ---------------------------------------------------------------- derived */
function msgsOf(cid) { return S.me.messages.filter((m) => m.conv === cid); }
function convById(id) { return S.me.conversations.find((c) => c.id === id); }
function dmOf(contactId) { return S.me.conversations.find((c) => c.kind === 'dm' && c.members[0] === contactId); }
function lastOf(cid) { const ms = msgsOf(cid); return ms.length ? ms[ms.length - 1] : null; }
function unreadOf(c) { return S.read[c.id] ? 0 : (S.boot.unread[String(c.id)] || 0); }
function sortConvs(list) {
  const key = (c) => { const l = lastOf(c.id); return l ? l.id : 1e9 + c.id; };
  return list.slice().sort((a, b) => (b.pinned - a.pinned) || key(b) - key(a));
}
function muteLabel(m) { const x = S.boot.mutes.find((y) => y[0] === m); return x ? x[1] : ''; }
function mutedUntil(m) {
  if (m === 'always') return 'Muted';
  const add = { '1h': 60, '8h': 480, '1w': 7 * 1440 }[m];
  const hm = S.boot.now.slice(11, 16);
  const [h, mm] = hm.split(':').map(Number);
  const t = h * 60 + mm + add;
  const day = addDays(S.boot.today, Math.floor(t / 1440));
  const at = `${String(Math.floor((t % 1440) / 60)).padStart(2, '0')}:${String(t % 60).padStart(2, '0')}`;
  return `Muted until ${day === S.boot.today ? '' : dayLabel(day) + ', '}${clock(at)}`;
}
function meetingById(id) { return S.me.meetings.find((m) => m.id === id); }
function orgName(m) { return m.organizer === 'me' ? 'You' : person(m.organizer).name; }
function pending() { return S.me.meetings.filter((m) => m.rsvp === 'pending'); }
function nPeople(m) { return m.participants.length + 1 + (m.organizer === 'me' ? 0 : 1); }
function sortMeetings(list) { return list.slice().sort((a, b) => (a.date + a.start).localeCompare(b.date + b.start) || a.id - b.id); }

/* ---------------------------------------------------------------- pieces */
function hbar(title, opts = {}) {
  return `<div class="hbar ${opts.back ? 'inner' : ''}">${opts.back ? `<button class="ib" data-act="back" aria-label="Back">${SVG.back}</button>` : ''}
    ${opts.avatar || ''}<div class="htitle ${opts.big ? 'big' : ''}" ${opts.titleAct || ''}>${esc(title)}${opts.sub ? `<small>${esc(opts.sub)}</small>` : ''}</div>${opts.right || ''}</div>`;
}
function searchBox(key, ph) { return `<div class="search">${SVG.search}<input type="search" id="q-${key}" data-q="${key}" placeholder="${esc(ph)}" value="${esc(S.q[key])}" enterkeyhint="search" autocomplete="off" aria-label="${esc(ph)}" data-enter="blur"><button class="qclr" data-act="qclr" data-k="${key}" aria-label="Clear search">✕</button></div>`; }
function tabsHtml(active) {
  const n = pending().length;
  const tab = (k, label) => `<a href="#/${k}" class="${active === k ? 'on' : ''}" aria-label="${label}${k === 'meetings' && n ? `, ${n} invitations` : ''}"><span class="pill">${SVG[k]}</span>${label}${k === 'meetings' && n ? `<b>${n}</b>` : ''}</a>`;
  return tab('chats', 'Chats') + tab('contacts', 'Contacts') + tab('meetings', 'Meetings') + tab('settings', 'Settings');
}
let toastTimer = null;
function toast(msg) { const t = $('#toast'); t.textContent = msg; t.hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, 2600); }

function convRow(c) {
  const l = lastOf(c.id);
  const u = unreadOf(c);
  const title = c.kind === 'dm' ? person(c.members[0]).name : c.title;
  const prev = l ? (l.from === 'me' ? 'You: ' : (c.kind === 'group' ? first(l.from) + ': ' : '')) + l.text : (c.kind === 'group' ? 'You created this group' : 'No messages yet');
  const blocked = c.kind === 'dm' && cinfo(c.members[0]).blocked;
  return `<div class="row" role="button" tabindex="0" data-act="openconv" data-id="${c.id}" data-lp="conv" aria-label="${esc(title)}">
    ${av(title, c.kind === 'dm' ? c.members[0] : c.id + 50, c.kind === 'group' ? 'sq' : '')}
    <div class="grow"><div class="t"><span class="nm">${esc(title)}</span>${blocked ? '<span class="tag red">Blocked</span>' : ''}</div><div class="s">${esc(prev)}</div></div>
    <div class="side"><span class="tm ${u ? 'new' : ''}">${l ? stamp(l.time) : ''}</span>
      <span class="icons">${c.muted ? `<svg class="ico" viewBox="0 0 24 24" aria-label="Muted"><path d="M11 5L6 9H3v6h3l5 4z"/><path d="M16 9l5 6M21 9l-5 6"/></svg>` : ''}${c.pinned ? `<svg class="ico" viewBox="0 0 24 24" aria-label="Pinned"><path d="M9 4h6l-1 6 4 3v1H6v-1l4-3z"/><path d="M12 14v6"/></svg>` : ''}${u ? `<span class="unread ${c.muted ? 'muted' : ''}">${u}</span>` : ''}</span></div></div>`;
}
function contactRow(c, opts = {}) {
  const p = person(c.id);
  const ci = cinfo(c.id);
  const right = opts.check !== undefined ? `<span class="check ${opts.check ? 'on' : ''}" style="width:auto;min-height:0;padding:0"><span class="box">${opts.check ? '✓' : ''}</span></span>` : (ci.favorite ? '<span class="tag mint">★</span>' : '');
  return `<div class="row" role="${opts.check !== undefined ? 'checkbox' : 'button'}" ${opts.check !== undefined ? `aria-checked="${opts.check}"` : ''} tabindex="0" data-act="${opts.act}" data-id="${c.id}" aria-label="${esc(p.name)}" ${ci.blocked && opts.check !== undefined ? 'aria-disabled="true"' : ''}>
    ${av(p.name, c.id, 'sm')}<div class="grow"><div class="t"><span class="nm">${esc(p.name)}</span>${ci.blocked ? '<span class="tag red">Blocked</span>' : ''}</div><div class="s">${esc(p.team)} · ${esc(p.handle)}</div></div>${right}</div>`;
}
function matchName(p, q) { if (!q) return true; const s = (p.name + ' ' + p.handle + ' ' + p.team).toLowerCase(); return q.toLowerCase().split(/\s+/).every((w) => s.includes(w)); }
function sortedPeople() { return S.boot.people.slice().sort((a, b) => a.name.localeCompare(b.name)); }

/* ---------------------------------------------------------------- views */
function vWelcome() {
  const secs = S.boot.terms.map(([h, ps]) => `<h3>${esc(h)}</h3>${ps.map((x) => `<p>${esc(x)}</p>`).join('')}`).join('');
  return { hdr: hbar('Huddle', { avatar: '<span class="logo" style="margin-left:2px"></span>' }), tabs: null,
    main: `<div class="welcome"><span class="logo big"></span><h1>Welcome to Huddle</h1><p>Messages, groups and meetings in one place. Before you start, read our Terms of Service and Privacy Policy below and agree to them.</p></div>
    <div class="terms" id="terms-text"><p style="color:var(--muted);margin-top:12px">Terms of Service and Privacy Policy · Version ${esc(S.boot.terms_version)}</p>${secs}</div>
    <div class="agree">
      <button class="check ${S.tos.ticked ? 'on' : ''}" role="checkbox" aria-checked="${S.tos.ticked}" data-act="tostick"><span class="box">${S.tos.ticked ? '✓' : ''}</span><span class="grow">I have read and agree to the Terms of Service and Privacy Policy</span></button>
      <div class="set"><div class="grow"><b>Share usage diagnostics</b><span>Optional. Crash reports and anonymous usage data.</span></div>${sw(S.tos.diag, 'tosdiag', 'Share usage diagnostics')}</div>
    </div>
    <button class="btn" data-act="tosaccept" ${S.tos.ticked ? '' : 'disabled'}>Agree and continue</button>
    <button class="btn ghost" data-act="tosdecline">Decline</button>` };
}

function vChats() {
  const q = S.q.chats.trim().toLowerCase();
  const live = S.me.conversations.filter((c) => !c.archived);
  const arch = S.me.conversations.filter((c) => c.archived);
  return { tabs: 'chats', fab: `<button class="fab" data-act="compose" aria-label="New chat">${SVG.pen}</button>`,
    hdr: hbar('Chats', { big: true, right: `<button class="ib" data-act="go" data-to="#/settings" aria-label="Your profile">${av(S.boot.me.name, 99, 'sm')}</button>` }),
    main: `${searchBox('chats', 'Search chats')}<div id="chatlist">${chatList(q, live, arch)}</div>` };
}
function chatList(q, live, arch) {
  const hit = (c) => { if (!q) return true; const t = (c.kind === 'dm' ? person(c.members[0]).name : c.title).toLowerCase(); return t.includes(q) || msgsOf(c.id).some((m) => m.text.toLowerCase().includes(q)); };
  const rows = sortConvs(live.filter(hit));
  const archRow = !q && arch.length ? `<div class="row" role="button" data-act="go" data-to="#/archived" aria-label="Archived chats" style="min-height:52px"><div class="av sm" style="background:var(--surface2);color:var(--muted)">${SVG.archive.replace('<svg', '<svg class="ico" style="width:20px;height:20px"')}</div><div class="grow"><div class="t">Archived</div></div><div class="side"><span class="tm">${arch.length}</span></div></div>` : '';
  const aq = q ? sortConvs(arch.filter(hit)) : [];
  return archRow + (rows.length || aq.length ? rows.map(convRow).join('') + (aq.length ? `<div class="sect">In the archive</div>${aq.map(convRow).join('')}` : '') : `<div class="empty">No chats match “${esc(q)}”.</div>`);
}
function vArchived() {
  const arch = sortConvs(S.me.conversations.filter((c) => c.archived));
  return { tabs: 'chats', hdr: hbar('Archived', { back: true }),
    main: `<p class="sect" style="text-transform:none;letter-spacing:0;font-weight:500">Archived chats stay here until you unarchive them. Long-press a chat for options.</p>${arch.length ? arch.map(convRow).join('') : '<div class="empty">No archived chats.</div>'}` };
}

function msgHtml(m, c, prev) {
  const mine = m.from === 'me';
  const showFrom = c.kind === 'group' && !mine && (!prev || prev.from !== m.from || prev.time.slice(0, 10) !== m.time.slice(0, 10));
  const sel = S.sel === m.id;
  const counts = Object.assign({}, m.others || {});
  if (m.reaction) counts[m.reaction] = (counts[m.reaction] || 0) + 1;
  const reacts = Object.keys(counts).length ? `<div class="reacts">${S.boot.reactions.filter((r) => counts[r]).map((r) => `<span class="${m.reaction === r ? 'mine' : ''}">${S.boot.emoji[r]} ${counts[r]}</span>`).join('')}</div>` : '';
  const bar = sel ? `<div class="rbar" role="toolbar" aria-label="React">${S.boot.reactions.map((r) => `<button class="${m.reaction === r ? 'on' : ''}" data-act="react" data-id="${m.id}" data-r="${r}" aria-label="React ${r}">${S.boot.emoji[r]}</button>`).join('')}<button class="x" data-act="unsel" aria-label="Close">✕</button></div>` : '';
  return `<div class="msg ${mine ? 'me' : 'them'} ${sel ? 'sel' : ''}" id="m${m.id}">${showFrom ? `<div class="from" style="color:${PAL[(m.from * 7) % PAL.length]}">${esc(person(m.from).name)}</div>` : ''}${bar}
    <button class="bub" data-act="msg" data-id="${m.id}" data-lp="msg">${esc(m.text)}<span class="tm">${clock(m.time.slice(11, 16))}</span></button>${reacts}</div>`;
}
function vConv(id, contactId) {
  let c = id ? convById(id) : null;
  if (!c && contactId) {
    const ex = dmOf(contactId);
    if (ex) { location.replace('#/c/' + ex.id); return null; }
    c = { id: 0, kind: 'dm', members: [contactId], pinned: false, muted: null, archived: false, title: person(contactId).name };
  }
  if (!c) return { tabs: null, hdr: hbar('Chat', { back: true }), main: '<div class="empty">This chat no longer exists.</div>' };
  if (c.id) { S.read[c.id] = true; saveRead(); }
  const isDm = c.kind === 'dm';
  const title = isDm ? person(c.members[0]).name : c.title;
  const blocked = isDm && cinfo(c.members[0]).blocked;
  const sub = isDm ? (blocked ? 'Blocked' : person(c.members[0]).handle) : `${c.members.length + 1} members · ${c.members.map(first).slice(0, 4).join(', ')}${c.members.length > 4 ? '…' : ''}`;
  const ms = c.id ? msgsOf(c.id) : [];
  let html = '', lastDay = '';
  ms.forEach((m, i) => { const d = m.time.slice(0, 10); if (d !== lastDay) { html += `<div class="day">${dayHead(d)}</div>`; lastDay = d; } html += msgHtml(m, c, ms[i - 1]); });
  const top = c.archived ? `<div class="banner"><div class="grow">This chat is archived.</div><button data-act="unarchive" data-id="${c.id}">Unarchive</button></div>` : '';
  const empty = !ms.length ? `<div class="empty">${isDm ? `Say hello to ${esc(person(c.members[0]).first)}.` : 'You created this group. Say hello!'}</div>` : '';
  const key = c.id ? 'c' + c.id : 'dm' + contactId;
  const draft = S.drafts[key] || '';
  const foot = blocked ? `<div class="blocked-foot">You blocked ${esc(title)}. Unblock them from their profile to send messages.</div>`
    : `<div class="composer"><input id="composer" placeholder="Message" autocomplete="off" enterkeyhint="send" value="${esc(draft)}" data-draft="${key}" data-enter="act:send" aria-label="Message"><button class="send" data-act="send" aria-label="Send" ${draft.trim() ? '' : 'disabled'}>${SVG.send}</button></div>`;
  return { tabs: null, footKey: key + (blocked ? 'b' : ''), conv: true,
    hdr: hbar(title, { back: true, sub, avatar: av(title, isDm ? c.members[0] : c.id + 50, (isDm ? '' : 'sq ') + 'sm'),
      titleAct: c.id || isDm ? `data-act="go" data-to="${isDm ? '#/p/' + c.members[0] : '#/info/' + c.id}" role="button"` : '',
      right: c.id ? `<button class="ib" data-act="convmenu" data-id="${c.id}" aria-label="More options">${SVG.kebab}</button>` : '' }),
    main: `${top}<div class="msgs" id="msgs">${html}${empty}</div>`, foot };
}

function vInfo(id) {
  const c = convById(id);
  if (!c || c.kind !== 'group') return { tabs: 'chats', hdr: hbar('Group info', { back: true }), main: '<div class="empty">Group not found.</div>' };
  const mem = c.members.map((m) => `<div class="row" role="button" data-act="go" data-to="#/p/${m}" aria-label="${esc(person(m).name)}">${av(person(m).name, m, 'sm')}<div class="grow"><div class="t">${esc(person(m).name)}</div><div class="s">${esc(person(m).team)}</div></div></div>`).join('');
  return { tabs: null, hdr: hbar('Group info', { back: true }),
    main: `<div class="prof">${av(c.title, c.id + 50, 'lg sq')}<h1>${esc(c.title)}</h1><p>Group · ${c.members.length + 1} members</p></div>
    <div class="actions3"><button class="abtn" data-act="rename" data-id="${c.id}">${SVG.pen}Rename</button><button class="abtn" data-act="${c.muted ? 'unmute' : 'mutemenu'}" data-id="${c.id}">${SVG.mute}${c.muted ? 'Unmute' : 'Mute'}</button><button class="abtn" data-act="meetwith" data-id="${c.id}">${SVG.cal}Meet</button></div>
    ${c.muted ? `<p class="warnline">${esc(mutedUntil(c.muted))}</p>` : ''}
    <div class="sect">${c.members.length + 1} members</div>
    <div class="row" role="button" data-act="addm" data-id="${c.id}" aria-label="Add people"><div class="av sm" style="background:var(--accent-soft);color:var(--accent)">+</div><div class="grow"><div class="t" style="color:var(--accent)">Add people</div></div></div>
    <div class="row" style="cursor:default">${av(S.boot.me.name, 99, 'sm')}<div class="grow"><div class="t">You</div><div class="s">${esc(S.me.profile.status)}</div></div></div>${mem}
    <div class="card flush" style="margin-top:16px">
      <button class="mi" data-act="${c.pinned ? 'unpin' : 'pin'}" data-id="${c.id}">${SVG.pin}${c.pinned ? 'Unpin chat' : 'Pin chat'}</button>
      <button class="mi" data-act="${c.archived ? 'unarchive' : 'archive'}" data-id="${c.id}">${SVG.archive}${c.archived ? 'Unarchive chat' : 'Archive chat'}</button></div>` };
}

function pickList(selected, opts) {
  const q = S.q.pick;
  const rows = sortedPeople().filter((p) => matchName(p, q) && !(opts.exclude || []).includes(p.id));
  return rows.length ? rows.map((p) => contactRow(p, { act: opts.act, check: selected.includes(p.id) })).join('') : `<div class="empty">Nobody matches “${esc(q)}”.</div>`;
}
function chipsOf(ids, act) { return ids.length ? `<div class="chips" style="margin:8px 14px">${ids.map((i) => `<button class="chip person" data-act="${act}" data-id="${i}" aria-label="Remove ${esc(person(i).name)}">${av(person(i).name, i, 'sm')}${esc(person(i).first)} ✕</button>`).join('')}</div>` : ''; }
function vNew() {
  const q = S.q.newc;
  const rows = sortedPeople().filter((p) => matchName(p, q));
  return { tabs: null, hdr: hbar('New message', { back: true }),
    main: `${searchBox('newc', 'Search people')}
    <div class="row" role="button" data-act="newgroup" aria-label="New group"><div class="av sm sq" style="background:var(--accent-soft);color:var(--accent)">${SVG.group.replace('<svg', '<svg class="ico" style="width:20px;height:20px;stroke:var(--accent)"')}</div><div class="grow"><div class="t">New group</div></div></div>
    <div class="row" role="button" data-act="mnew" aria-label="New meeting"><div class="av sm sq" style="background:var(--accent-soft);color:var(--accent)">${SVG.cal.replace('<svg', '<svg class="ico" style="width:20px;height:20px;stroke:var(--accent)"')}</div><div class="grow"><div class="t">New meeting</div></div></div>
    <div class="sect">Contacts</div><div id="newlist">${newList(rows)}</div>` };
}
function newList(rows) { return rows.length ? rows.map((p) => contactRow(p, { act: 'startdm' })).join('') : `<div class="empty">Nobody matches.</div>`; }
function vNewGroup() {
  if (!S.ng) S.ng = { members: [], title: '', err: '' };
  const n = S.ng.members.length;
  return { tabs: null, hdr: hbar('New group', { back: true, sub: n ? `${n} selected` : 'Add people', right: `<button class="hbtn" data-act="ngnext" ${n >= S.boot.group_min ? '' : 'disabled'}>Next</button>` }),
    main: `<div id="ngchips">${chipsOf(S.ng.members, 'ngrm')}</div>${searchBox('pick', 'Search people')}<p class="sect" style="text-transform:none;letter-spacing:0;font-weight:500;padding-top:0">Pick at least ${S.boot.group_min} people.</p><div id="picklist">${pickList(S.ng.members, { act: 'ngtoggle' })}</div>` };
}
function vNewGroupName() {
  if (!S.ng || S.ng.members.length < S.boot.group_min) { location.replace('#/newgroup'); return null; }
  return { tabs: null, hdr: hbar('Name the group', { back: true }),
    main: `<div class="prof">${av(S.ng.title || 'G', 77, 'lg sq')}</div>
    <div class="field"><label for="gname">Group name</label><div class="inp"><input id="gname" maxlength="40" placeholder="e.g. Weekend plans" value="${esc(S.ng.title)}" data-bind="ng.title" data-enter="act:ngcreate" enterkeyhint="done" autocomplete="off"><button class="clr" data-act="clr" data-for="gname" aria-label="Clear">✕</button></div>${S.ng.err ? `<div class="err">${esc(S.ng.err)}</div>` : ''}</div>
    <div class="sect">${S.ng.members.length} people + you</div>${S.ng.members.map((i) => `<div class="row">${av(person(i).name, i, 'sm')}<div class="grow"><div class="t">${esc(person(i).name)}</div></div></div>`).join('')}
    <button class="btn" data-act="ngcreate">Create group</button>` };
}
function vAddMembers(id) {
  const c = convById(id);
  if (!c) return null;
  if (!S.addm || S.addm.id !== id) S.addm = { id, members: [] };
  const n = S.addm.members.length;
  return { tabs: null, hdr: hbar('Add people', { back: true, sub: c.title, right: `<button class="hbtn" data-act="addmsave" ${n ? '' : 'disabled'}>Add${n ? ' ' + n : ''}</button>` }),
    main: `<div id="ngchips">${chipsOf(S.addm.members, 'addmrm')}</div>${searchBox('pick', 'Search people')}<div id="picklist">${pickList(S.addm.members, { act: 'addmtoggle', exclude: c.members })}</div>` };
}

function vContacts() {
  return { tabs: 'contacts', fab: `<button class="fab" data-act="go" data-to="#/new" aria-label="New message">${SVG.msg}</button>`,
    hdr: hbar('Contacts', { big: true, right: `<span class="tag" style="margin-right:8px">${S.boot.people.length}</span>` }),
    main: `${searchBox('contacts', 'Search contacts')}<div id="clist">${contactList()}</div>` };
}
function contactList() {
  const q = S.q.contacts;
  const rows = sortedPeople().filter((p) => matchName(p, q));
  if (!rows.length) return `<div class="empty">No contacts match “${esc(q)}”.</div>`;
  let out = '';
  const favs = rows.filter((p) => cinfo(p.id).favorite);
  if (favs.length && !q) out += `<div class="sect">★ Favourites</div>${favs.map((p) => contactRow(p, { act: 'go' })).join('')}`;
  let letter = '';
  rows.forEach((p) => { const L = p.name[0].toUpperCase(); if (L !== letter) { out += `<div class="sect">${L}</div>`; letter = L; } out += contactRow(p, { act: 'go' }); });
  return out.replace(/data-act="go" data-id="(\d+)"/g, 'data-act="go" data-to="#/p/$1" data-id="$1"');
}
function vContact(id) {
  const p = person(id);
  if (!p) return null;
  const ci = cinfo(id);
  const groups = S.me.conversations.filter((c) => c.kind === 'group' && c.members.includes(id));
  return { tabs: 'contacts', hdr: hbar('', { back: true, right: `<button class="ib" data-act="fav" data-id="${id}" aria-label="${ci.favorite ? 'Remove from favourites' : 'Add to favourites'}">${ci.favorite ? SVG.starf : SVG.star}</button>` }),
    main: `<div class="prof">${av(p.name, id, 'lg')}<h1>${esc(p.name)}</h1><p>${esc(p.handle)}</p>${ci.blocked ? '<p style="margin-top:8px"><span class="tag red">Blocked</span></p>' : ''}</div>
    <div class="actions3"><button class="abtn" data-act="startdm" data-id="${id}" ${ci.blocked ? 'disabled style="opacity:.4"' : ''}>${SVG.msg}Message</button><button class="abtn" data-act="meetwithc" data-id="${id}" ${ci.blocked ? 'disabled style="opacity:.4"' : ''}>${SVG.cal}Meet</button><button class="abtn ${ci.favorite ? 'on' : ''}" data-act="fav" data-id="${id}">${ci.favorite ? SVG.starf : SVG.star}${ci.favorite ? 'Favourite' : 'Favourite'}</button></div>
    <div class="card flush"><div class="kv"><span>Phone</span><span>${esc(p.phone)}</span></div><div class="kv"><span>Team</span><span>${esc(p.team)}</span></div><div class="kv"><span>Username</span><span>${esc(p.handle)}</span></div></div>
    ${groups.length ? `<div class="sect">Groups in common</div>${groups.map((g) => `<div class="row" role="button" data-act="openconv" data-id="${g.id}" aria-label="${esc(g.title)}">${av(g.title, g.id + 50, 'sm sq')}<div class="grow"><div class="t">${esc(g.title)}</div><div class="s">${g.members.length + 1} members</div></div></div>`).join('')}` : ''}
    <div class="card flush" style="margin-top:18px"><button class="mi red" data-act="${ci.blocked ? 'unblock' : 'blockask'}" data-id="${id}">${SVG.block}${ci.blocked ? 'Unblock ' : 'Block '}${esc(p.first)}</button></div>` };
}

function meetCard(m) {
  const tag = m.rsvp === 'pending' ? '<span class="tag warn">Needs reply</span>' : m.rsvp === 'maybe' ? '<span class="tag">Maybe</span>' : m.rsvp === 'declined' ? '<span class="tag red">Declined</span>' : m.rsvp === 'organizer' ? '<span class="tag mint">Organiser</span>' : '<span class="tag mint">Going</span>';
  return `<button class="mcard ${m.rsvp === 'declined' ? 'declined' : ''}" data-act="go" data-to="#/m/${m.id}" aria-label="${esc(m.title)}"><div class="when">${clock(m.start)}<span>${durText(m.duration)}</span></div>
    <div class="grow"><b>${esc(m.title)}</b><span>${m.organizer === 'me' ? 'You organise' : 'From ' + esc(person(m.organizer).name)} · ${nPeople(m)} people</span><span style="margin-top:6px">${tag}</span></div></button>`;
}
function monthGrid(ym, opts) {
  const [y, mo] = ym.split('-').map(Number);
  const firstDay = new Date(Date.UTC(y, mo - 1, 1));
  const days = new Date(Date.UTC(y, mo, 0)).getUTCDate();
  const lead = (firstDay.getUTCDay() + 6) % 7; // Monday first
  let cells = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'].map((d) => `<div class="dow">${d}</div>`).join('');
  for (let i = 0; i < lead; i++) cells += '<div></div>';
  for (let d = 1; d <= days; d++) {
    const iso = `${ym}-${String(d).padStart(2, '0')}`;
    const dis = (opts.min && iso < opts.min) || (opts.max && iso > opts.max);
    cells += `<button class="${iso === S.boot.today ? 'today' : ''} ${iso === opts.sel ? 'sel' : ''}" data-act="${opts.act}" data-d="${iso}" ${dis ? 'disabled' : ''} aria-label="${dayLabel(iso, true)}">${d}${opts.dots && opts.dots.has(iso) ? '<i></i>' : ''}</button>`;
  }
  const prev = addDays(`${ym}-01`, -1).slice(0, 7), next = addDays(`${ym}-${days}`, 1).slice(0, 7);
  const minM = (opts.min || '0000-00').slice(0, 7), maxM = (opts.max || '9999-99').slice(0, 7);
  return `<div class="calhead"><button class="ib" data-act="${opts.nav}" data-m="${prev}" aria-label="Previous month" ${prev < minM ? 'disabled style="opacity:.3"' : ''}>‹</button><span>${MONL[mo - 1]} ${y}</span><button class="ib" data-act="${opts.nav}" data-m="${next}" aria-label="Next month" ${next > maxM ? 'disabled style="opacity:.3"' : ''}>›</button></div><div class="calgrid">${cells}</div>`;
}
function vMeetings() {
  const all = sortMeetings(S.me.meetings);
  const inv = all.filter((m) => m.rsvp === 'pending');
  let body = '';
  if (S.mtab === 'invites') {
    body = inv.length ? inv.map((m) => `<div class="inv"><b>${esc(m.title)}</b><div class="meta">${dayLabel(m.date)} · ${clock(m.start)}–${clock(addMin(m.start, m.duration))}<br>From ${esc(person(m.organizer).name)} · ${nPeople(m)} people</div>
      <div class="acts"><button class="yes" data-act="rsvp" data-id="${m.id}" data-r="accepted">Accept</button><button data-act="rsvp" data-id="${m.id}" data-r="maybe">Maybe</button><button class="no" data-act="rsvp" data-id="${m.id}" data-r="declined">Decline</button></div>
      <button class="mi" style="min-height:40px;padding:0;margin-top:6px;font-size:14px;color:var(--accent)" data-act="go" data-to="#/m/${m.id}">View details ›</button></div>`).join('') : '<div class="empty">No invitations waiting for an answer.</div>';
  } else if (S.mtab === 'calendar') {
    const dots = new Set(all.filter((m) => m.rsvp !== 'declined').map((m) => m.date));
    const day = all.filter((m) => m.date === S.calDay);
    body = `<div class="cal">${monthGrid(S.calMonth, { act: 'calday', nav: 'calnav', sel: S.calDay, dots })}</div><div class="sect">${esc(dayLabel(S.calDay, true))}</div>${day.length ? day.map(meetCard).join('') : '<div class="empty" style="padding:20px">Nothing scheduled.</div>'}`;
  } else {
    let lastD = '';
    body = all.map((m) => { let h = ''; if (m.date !== lastD) { h = `<div class="sect">${m.date === S.boot.today ? 'Today · ' : m.date === addDays(S.boot.today, 1) ? 'Tomorrow · ' : ''}${esc(dayLabel(m.date))}</div>`; lastD = m.date; } return h + meetCard(m); }).join('') || '<div class="empty">No meetings.</div>';
  }
  const seg = (k, l) => `<button class="${S.mtab === k ? 'on' : ''}" data-act="mtab" data-t="${k}">${l}</button>`;
  return { tabs: 'meetings', fab: `<button class="fab" data-act="mnew" aria-label="New meeting">${SVG.plus}</button>`,
    hdr: hbar('Meetings', { big: true }),
    main: `<div class="seg">${seg('upcoming', 'Upcoming')}${seg('invites', `Invites${inv.length ? ' (' + inv.length + ')' : ''}`)}${seg('calendar', 'Calendar')}</div>${body}<div style="height:80px"></div>` };
}
function vMeeting(id) {
  const m = meetingById(id);
  if (!m) return { tabs: 'meetings', hdr: hbar('Meeting', { back: true }), main: '<div class="empty">This meeting was cancelled or no longer exists.</div>' };
  const mine = m.organizer === 'me';
  const ppl = (mine ? [] : [`<div class="row">${av(person(m.organizer).name, m.organizer, 'sm')}<div class="grow"><div class="t">${esc(person(m.organizer).name)}</div><div class="s">Organiser</div></div></div>`])
    .concat(m.participants.map((g) => `<div class="row">${av(person(g).name, g, 'sm')}<div class="grow"><div class="t">${esc(person(g).name)}</div><div class="s">Guest</div></div></div>`))
    .concat([`<div class="row">${av(S.boot.me.name, 99, 'sm')}<div class="grow"><div class="t">You</div><div class="s">${mine ? 'Organiser' : ({ pending: 'Not answered yet', accepted: 'Going', maybe: 'Maybe', declined: 'Not going' }[m.rsvp])}</div></div></div>`]);
  const rs = (r, l, cls) => `<button class="${m.rsvp === r ? 'on' : ''} ${cls || ''}" data-act="rsvp" data-id="${m.id}" data-r="${r}">${l}</button>`;
  return { tabs: 'meetings', hdr: hbar('Meeting', { back: true }),
    main: `<div class="card"><h2 style="font-size:21px">${esc(m.title)}</h2><p style="margin:0;color:var(--muted)">${esc(dayLabel(m.date, true))}<br>${clock(m.start)} – ${clock(addMin(m.start, m.duration))} · ${durText(m.duration)}</p></div>
    ${mine ? '' : `<div class="sect">Going?</div><div class="rsvp">${rs('accepted', 'Yes')}${rs('maybe', 'Maybe')}${rs('declined', 'No', 'no')}</div>`}
    <div class="card flush"><button class="set" data-act="remmenu" data-id="${m.id}"><div class="grow"><b>Reminder</b><span>Only for you</span></div><span class="val">${remText(m.reminder)}</span></button></div>
    <div class="sect">${nPeople(m)} people</div>${ppl.join('')}
    ${mine ? `<button class="btn ghost" data-act="medit" data-id="${m.id}">Edit meeting</button><button class="btn danger" data-act="mcancelask" data-id="${m.id}">Cancel meeting</button>` : ''}` };
}
function newMf(prefill) {
  const now = S.boot.now.slice(11, 16);
  return { id: 0, title: '', participants: prefill || [], date: S.boot.today, start: S.boot.start_times.find((t) => t > now) || S.boot.start_times[0], duration: 30, reminder: 10, errs: {} };
}
function vMeetingForm(arg) {
  if (arg !== 'new') {
    const m = meetingById(Number(arg));
    if (!m) return { tabs: null, hdr: hbar('Edit meeting', { back: true }), main: '<div class="empty">Meeting not found.</div>' };
    if (!S.mf || S.mf.id !== m.id) S.mf = { id: m.id, title: m.title, participants: m.participants.slice(), date: m.date, start: m.start, duration: m.duration, reminder: m.reminder, errs: {} };
  } else if (!S.mf || S.mf.id) S.mf = newMf();
  const f = S.mf, e = f.errs || {};
  const clash = S.me.meetings.filter((m) => m.id !== f.id && m.date === f.date && m.rsvp !== 'declined' && m.start < addMin(f.start, f.duration) && f.start < addMin(m.start, m.duration));
  const chip = (act, v, l, on) => `<button class="chip ${on ? 'on' : ''}" data-act="${act}" data-v="${v}">${l}</button>`;
  return { tabs: null, hdr: hbar(f.id ? 'Edit meeting' : 'New meeting', { back: true }),
    main: `<div class="field"><label for="mtitle">Title</label><div class="inp"><input id="mtitle" maxlength="60" placeholder="What is it about?" value="${esc(f.title)}" data-bind="mf.title" data-enter="blur" enterkeyhint="next" autocomplete="off"><button class="clr" data-act="clr" data-for="mtitle" aria-label="Clear title">✕</button></div>${e.title ? `<div class="err">${esc(e.title)}</div>` : ''}</div>
    <div class="field"><span class="flabel">People</span>${f.participants.length ? `<div class="chips" style="margin-bottom:8px">${f.participants.map((i) => `<button class="chip person" data-act="mfrm" data-id="${i}" aria-label="Remove ${esc(person(i).name)}">${av(person(i).name, i, 'sm')}${esc(person(i).name)} ✕</button>`).join('')}</div>` : ''}
      <button class="pick" data-act="mpeople"><span class="grow ph">+ Add people</span><span class="chev">›</span></button>${e.participants ? `<div class="err">${esc(e.participants)}</div>` : ''}</div>
    <div class="field"><span class="flabel">Date</span><button class="pick" data-act="mdate" aria-label="Date, ${esc(dayLabel(f.date, true))}"><span class="grow">${esc(dayLabel(f.date, true))}</span><span class="chev">›</span></button>${e.date ? `<div class="err">${esc(e.date)}</div>` : ''}</div>
    <div class="field"><span class="flabel">Start time</span><button class="pick" data-act="mtime" aria-label="Start time, ${clock(f.start)}"><span class="grow">${clock(f.start)}</span><span class="chev">›</span></button>${e.start ? `<div class="err">${esc(e.start)}</div>` : ''}</div>
    <div class="field"><span class="flabel">Duration</span><div class="chips">${S.boot.durations.map((d) => chip('mdur', d, durText(d), f.duration === d)).join('')}</div><p style="color:var(--muted);font-size:13px;margin:8px 0 0">Ends at ${clock(addMin(f.start, f.duration))}</p></div>
    ${clash.length ? `<p class="warnline">⚠ Overlaps with ${clash.map((m) => esc(m.title)).join(', ')}</p>` : ''}
    <div class="field"><span class="flabel">Reminder</span><div class="chips">${S.boot.reminders.map((r) => chip('mrem', r, r === 0 ? 'None' : (r < 60 ? r + ' min' : '1 hour'), f.reminder === r)).join('')}</div></div>
    <button class="btn" data-act="msave" style="margin-top:24px">${f.id ? 'Save changes' : 'Schedule meeting'}</button><div style="height:30px"></div>` };
}

function vSettings() {
  const p = S.me.profile;
  const nb = S.me.contacts.filter((c) => c.blocked).length;
  return { tabs: 'settings', hdr: hbar('Settings', { big: true }),
    main: `<button class="card" style="display:flex;gap:14px;align-items:center;width:calc(100% - 24px);text-align:left" data-act="status" aria-label="Edit status">${av(S.boot.me.name, 99, 'lg')}<div style="flex:1;min-width:0"><b style="font-size:18px">${esc(S.boot.me.name)}</b><div style="color:var(--muted);margin-top:2px">${esc(p.status || 'No status')}</div><div style="color:var(--accent);font-size:13px;margin-top:6px;font-weight:700">Edit status</div></div></button>
    <div class="card flush">
      <button class="set" data-act="go" data-to="#/settings/notifications">${SVG.bell.replace('<svg', '<svg class="ico" style="width:22px;height:22px"')}<div class="grow"><b>Notifications</b><span>Messages, groups, meetings, quiet hours</span></div><span class="val">›</span></button>
      <button class="set" data-act="go" data-to="#/settings/privacy">${SVG.info.replace('<svg', '<svg class="ico" style="width:22px;height:22px"')}<div class="grow"><b>Privacy</b><span>Read receipts, last seen, diagnostics</span></div><span class="val">›</span></button>
      <button class="set" data-act="go" data-to="#/settings/blocked">${SVG.block.replace('<svg', '<svg class="ico" style="width:22px;height:22px"')}<div class="grow"><b>Blocked contacts</b><span>${nb} blocked</span></div><span class="val">›</span></button>
      <button class="set" data-act="go" data-to="#/settings/terms">${SVG.archive.replace('<svg', '<svg class="ico" style="width:22px;height:22px"')}<div class="grow"><b>Terms of Service</b><span>Version ${esc(S.boot.terms_version)} · accepted</span></div><span class="val">›</span></button>
    </div><p class="sect" style="text-align:center;text-transform:none;letter-spacing:0;font-weight:500">Huddle 3.4.1</p>` };
}
function vNotif() {
  const n = S.me.notifications;
  const sound = `<button class="set" data-act="soundmenu"><div class="grow"><b>Notification sound</b></div><span class="val">${esc(n.sound)}</span></button>`;
  const rows = S.boot.notif_keys.map((k) => `<div class="set"><div class="grow"><b>${esc(S.boot.notif_labels[k])}</b></div>${sw(n[k], 'nset', S.boot.notif_labels[k], `data-k="${k}"`)}</div>`).join('');
  const qd = n.quiet.enabled ? '' : 'disabled';
  return { tabs: 'settings', hdr: hbar('Notifications', { back: true }),
    main: `<div class="card flush">${rows}${sound}</div>
    <div class="sect">Quiet hours</div><div class="card flush"><div class="set"><div class="grow"><b>Quiet hours</b><span>Silence notifications every night</span></div>${sw(n.quiet.enabled, 'nset', 'Quiet hours', 'data-k="quiet_enabled"')}</div>
      <button class="set" data-act="qtime" data-k="quiet_start" ${qd}><div class="grow"><b>From</b></div><span class="val">${clock(n.quiet.start)}</span></button>
      <button class="set" data-act="qtime" data-k="quiet_end" ${qd}><div class="grow"><b>To</b></div><span class="val">${clock(n.quiet.end)}</span></button></div>
    ${n.quiet.enabled ? '' : '<p class="sect" style="text-transform:none;letter-spacing:0;font-weight:500">Turn on quiet hours to choose the times.</p>'}` };
}
function vPrivacy() {
  const p = S.me.profile;
  const nb = S.me.contacts.filter((c) => c.blocked).length;
  return { tabs: 'settings', hdr: hbar('Privacy', { back: true }),
    main: `<div class="card flush"><div class="set"><div class="grow"><b>Read receipts</b><span>Let people see when you have read their messages</span></div>${sw(p.read_receipts, 'rr', 'Read receipts')}</div>
      <button class="set" data-act="lsmenu"><div class="grow"><b>Last seen</b><span>Who can see when you were last online</span></div><span class="val">${esc(S.boot.last_seen[p.last_seen])}</span></button>
      <div class="set"><div class="grow"><b>Share usage diagnostics</b><span>Crash reports and anonymous usage data</span></div>${sw(S.me.onboarding.diagnostics, 'diag', 'Share usage diagnostics')}</div>
      <button class="set" data-act="go" data-to="#/settings/blocked"><div class="grow"><b>Blocked contacts</b><span>${nb} blocked</span></div><span class="val">›</span></button></div>` };
}
function vBlocked() {
  const bl = S.me.contacts.filter((c) => c.blocked);
  return { tabs: 'settings', hdr: hbar('Blocked contacts', { back: true }),
    main: bl.length ? bl.map((c) => `<div class="row">${av(c.name, c.id, 'sm')}<div class="grow"><div class="t">${esc(c.name)}</div><div class="s">${esc(person(c.id).handle)}</div></div><button class="chip" data-act="unblock" data-id="${c.id}">Unblock</button></div>`).join('') : '<div class="empty">You have not blocked anyone.</div>' };
}
function vTermsRO() {
  const secs = S.boot.terms.map(([h, ps]) => `<h3>${esc(h)}</h3>${ps.map((x) => `<p>${esc(x)}</p>`).join('')}`).join('');
  return { tabs: 'settings', hdr: hbar('Terms of Service', { back: true }), main: `<div class="terms"><p style="color:var(--muted);margin-top:12px">Version ${esc(S.boot.terms_version)} · You accepted these terms.</p>${secs}</div>` };
}

/* ---------------------------------------------------------------- layer (sheets, menus, dialogs) */
function sheet(title, body, opts = {}) {
  return `<div class="backdrop" data-act="close"></div><div class="sheet ${opts.full ? 'full' : ''}" role="dialog" aria-modal="true" aria-label="${esc(title)}">${opts.full ? '' : '<div class="grab"></div>'}
    <div class="sh">${opts.full ? `<button class="ib" data-act="close" aria-label="Close">✕</button>` : ''}<h3>${esc(title)}</h3>${opts.right || ''}</div><div class="sb" id="sheetbody">${body}</div></div>`;
}
function dialog(title, text, acts, extra) {
  return `<div class="backdrop" data-act="close"></div><div class="dialog" role="alertdialog" aria-modal="true" aria-label="${esc(title)}"><h3>${esc(title)}</h3>${text ? `<p>${esc(text)}</p>` : ''}${extra || ''}<div class="dacts">${acts}</div></div>`;
}
function layerHtml() {
  const L = S.layer;
  if (!L) return '';
  if (L.kind === 'convmenu') {
    const c = convById(L.id);
    if (!c) return '';
    const t = c.kind === 'dm' ? person(c.members[0]).name : c.title;
    return sheet(t, `${c.kind === 'dm' ? `<button class="mi" data-act="go" data-to="#/p/${c.members[0]}">${SVG.info}View contact</button>` : `<button class="mi" data-act="go" data-to="#/info/${c.id}">${SVG.info}Group info</button>`}
      <button class="mi" data-act="${c.pinned ? 'unpin' : 'pin'}" data-id="${c.id}">${SVG.pin}${c.pinned ? 'Unpin chat' : 'Pin chat'}</button>
      <button class="mi" data-act="${c.muted ? 'unmute' : 'mutemenu'}" data-id="${c.id}">${SVG.mute}${c.muted ? 'Unmute notifications' : 'Mute notifications'}</button>
      <button class="mi" data-act="${c.archived ? 'unarchive' : 'archive'}" data-id="${c.id}">${SVG.archive}${c.archived ? 'Unarchive chat' : 'Archive chat'}</button>
      <button class="mi" data-act="meetwith" data-id="${c.id}">${SVG.cal}Schedule a meeting</button>`);
  }
  if (L.kind === 'mute') {
    return sheet('Mute notifications for…', `${S.boot.mutes.map(([k, l]) => `<button class="radio ${L.choice === k ? 'on' : ''}" role="radio" aria-checked="${L.choice === k}" data-act="mutepick" data-v="${k}"><i></i>${esc(l)}</button>`).join('')}
      <div style="display:flex;gap:8px;padding:8px 14px"><button class="btn ghost" style="margin:0" data-act="close">Cancel</button><button class="btn" style="margin:0" data-act="mutesave" ${L.choice ? '' : 'disabled'}>Mute</button></div>`);
  }
  if (L.kind === 'compose') {
    return sheet('Start something', `<button class="mi" data-act="go" data-to="#/new">${SVG.msg}New message</button><button class="mi" data-act="newgroup">${SVG.group}New group</button><button class="mi" data-act="mnew">${SVG.cal}New meeting</button>`);
  }
  if (L.kind === 'status') {
    return sheet('Your status', `<div class="field"><div class="inp"><input id="stin" maxlength="60" value="${esc(L.value)}" placeholder="What are you up to?" data-bind="layer.value" data-enter="act:statussave" enterkeyhint="done" autocomplete="off" aria-label="Status"><button class="clr" data-act="clr" data-for="stin" aria-label="Clear status">✕</button></div>${L.err ? `<div class="err">${esc(L.err)}</div>` : ''}</div>
      <div class="sect">Suggestions</div><div class="chips" style="margin:0 14px">${S.boot.statuses.map((s) => `<button class="chip" data-act="statuspick" data-v="${esc(s)}">${esc(s)}</button>`).join('')}</div>
      <button class="btn" data-act="statussave">Save</button>`);
  }
  if (L.kind === 'sound') {
    const cur = S.me.notifications.sound;
    return sheet('Notification sound', S.boot.sounds.map((s) => `<button class="radio ${cur === s ? 'on' : ''}" role="radio" aria-checked="${cur === s}" data-act="soundpick" data-v="${s}"><i></i>${s}</button>`).join(''));
  }
  if (L.kind === 'lastseen') {
    const cur = S.me.profile.last_seen;
    return sheet('Who can see my last seen', Object.entries(S.boot.last_seen).map(([k, l]) => `<button class="radio ${cur === k ? 'on' : ''}" role="radio" aria-checked="${cur === k}" data-act="lspick" data-v="${k}"><i></i>${esc(l)}</button>`).join(''));
  }
  if (L.kind === 'qtime') {
    const cur = S.me.notifications.quiet[L.k === 'quiet_start' ? 'start' : 'end'];
    return sheet(L.k === 'quiet_start' ? 'Quiet hours start' : 'Quiet hours end', `<div class="tlist">${S.boot.quiet_times.map((t) => `<button class="${t === cur ? 'on' : ''}" data-act="qpick" data-v="${t}">${clock(t)}</button>`).join('')}</div>`);
  }
  if (L.kind === 'mtime') {
    return sheet('Start time', `<div class="tlist">${S.boot.start_times.map((t) => `<button class="${t === S.mf.start ? 'on' : ''}" data-act="mtimepick" data-v="${t}">${clock(t)}</button>`).join('')}</div>`);
  }
  if (L.kind === 'mdate') {
    return sheet('Choose a date', `<div class="cal" style="margin:0 10px">${monthGrid(L.month, { act: 'mdatepick', nav: 'mdatenav', sel: S.mf.date, min: S.boot.today, max: S.boot.last_day })}</div>`);
  }
  if (L.kind === 'mpeople') {
    const n = S.mf.participants.length;
    return sheet('Add people', `<div id="ngchips">${chipsOf(S.mf.participants, 'mfrm2')}</div>${searchBox('pick', 'Search people')}<div id="picklist">${pickList(S.mf.participants, { act: 'mftoggle' })}</div>`,
      { full: true, right: `<button class="hbtn" data-act="close">Done${n ? ' (' + n + ')' : ''}</button>` });
  }
  if (L.kind === 'remmenu') {
    const m = meetingById(L.id);
    return sheet('Remind me', S.boot.reminders.map((r) => `<button class="radio ${m.reminder === r ? 'on' : ''}" role="radio" aria-checked="${m.reminder === r}" data-act="rempick" data-v="${r}"><i></i>${remText(r)}</button>`).join(''));
  }
  if (L.kind === 'confirm') {
    return dialog(L.title, L.text, `<button data-act="close">${esc(L.cancel || 'Cancel')}</button><button class="red" data-act="confirmok">${esc(L.ok)}</button>`);
  }
  if (L.kind === 'rename') {
    return dialog('Rename group', '', `<button data-act="close">Cancel</button><button class="solid" data-act="renamesave">Save</button>`,
      `<div class="inp"><input id="rnin" maxlength="40" value="${esc(L.value)}" data-bind="layer.value" data-enter="act:renamesave" enterkeyhint="done" autocomplete="off" aria-label="Group name"><button class="clr" data-act="clr" data-for="rnin" aria-label="Clear name">✕</button></div>${L.err ? `<div class="err" style="margin:-8px 0 10px">${esc(L.err)}</div>` : ''}`);
  }
  return '';
}
function renderLayer() {
  const root = $('#layer');
  const prev = root.querySelector('#sheetbody');
  const top = prev && root.dataset.kind === (S.layer && S.layer.kind) ? prev.scrollTop : 0;
  root.innerHTML = layerHtml();
  root.dataset.kind = S.layer ? S.layer.kind : '';
  const b = root.querySelector('#sheetbody');
  if (b && top) b.scrollTop = top;
  if (b && !top && S.layer && (S.layer.kind === 'qtime' || S.layer.kind === 'mtime')) { const on = b.querySelector('.on'); if (on) b.scrollTop = Math.max(0, on.offsetTop - 120); }
}
function openLayer(L) { S.layer = L; renderLayer(); }
function closeLayer() { S.layer = null; renderLayer(); }

/* ---------------------------------------------------------------- render */
function route() { const h = location.hash.replace(/^#\/?/, ''); const [name, arg, arg2] = h.split('/'); return { name: name || 'chats', arg, arg2 }; }
function view() {
  if (!S.me.onboarding.accepted) return vWelcome();
  const r = route();
  switch (r.name) {
    case 'archived': return vArchived();
    case 'c': return vConv(Number(r.arg));
    case 'dm': return vConv(0, Number(r.arg));
    case 'info': return vInfo(Number(r.arg));
    case 'add': return vAddMembers(Number(r.arg));
    case 'new': return vNew();
    case 'newgroup': return r.arg === 'name' ? vNewGroupName() : vNewGroup();
    case 'contacts': return vContacts();
    case 'p': return vContact(Number(r.arg));
    case 'meetings': return vMeetings();
    case 'm': return vMeeting(Number(r.arg));
    case 'mform': return vMeetingForm(r.arg);
    case 'settings': return ({ notifications: vNotif, privacy: vPrivacy, blocked: vBlocked, terms: vTermsRO }[r.arg] || vSettings)();
    default: return vChats();
  }
}
function render(nav) {
  if (!S.boot) return;
  const v = view();
  if (!v) return;
  const main = $('#scroll');
  const keep = nav ? null : main.scrollTop;
  $('#hdr').innerHTML = v.hdr;
  main.innerHTML = v.main;
  const foot = $('#foot');
  if (!v.foot) { foot.innerHTML = ''; S.footKey = ''; } else if (v.footKey !== S.footKey || !foot.innerHTML) { foot.innerHTML = v.foot; S.footKey = v.footKey; }
  $('#fabroot').innerHTML = v.fab || '';
  const tabs = $('#tabs');
  if (v.tabs) { tabs.hidden = false; tabs.innerHTML = tabsHtml(v.tabs); $('#app').classList.remove('notabs'); } else { tabs.hidden = true; $('#app').classList.add('notabs'); }
  if (keep !== null) main.scrollTop = keep;
  else if (v.conv) main.scrollTop = main.scrollHeight;
  else main.scrollTop = S.scroll[location.hash] || 0;
  if (S.toBottom) { main.scrollTop = main.scrollHeight; S.toBottom = false; }
  renderLayer();
}

/* ---------------------------------------------------------------- actions */
async function run(fn) { try { await fn(); } catch (e) { toast(e.message); } render(); }
function back() { if (history.length > 1) history.back(); else location.hash = '#/chats'; }
function go(h) { if (location.hash === h) render(true); else location.hash = h; }
function confirmAsk(o) { openLayer(Object.assign({ kind: 'confirm' }, o)); }
const CONFIRM = {
  block: (id) => run(async () => { await api('contact_block', { contact_id: id, on: true }); closeLayer(); toast(`${person(id).first} is blocked`); }),
  mcancel: (id) => run(async () => { await api('meeting_cancel', { id }); closeLayer(); toast('Meeting cancelled'); location.replace('#/meetings'); }),
  decline: (id) => run(async () => { await api('meeting_rsvp', { id, rsvp: 'declined' }); closeLayer(); toast('Declined'); }),
  archive: (id) => run(async () => { await api('conv_archive', { conv_id: id, on: true }); closeLayer(); toast('Chat archived'); }),
};
function sendNow() {
  const inp = $('#composer');
  if (!inp) return;
  const text = inp.value.trim();
  if (!text) return;
  const r = route();
  const body = r.name === 'dm' ? { contact_id: Number(r.arg), text } : { conv_id: Number(r.arg), text };
  run(async () => {
    const j = await api('send', body);
    delete S.drafts[inp.dataset.draft];
    inp.value = '';
    const btn = $('.send');
    if (btn) btn.disabled = true;
    S.toBottom = true;
    if (r.name === 'dm') { S.footKey = ''; location.replace('#/c/' + j.conv_id); }
  });
}
function listUpdate() {
  if ($('#picklist')) {
    const r = route();
    if (S.layer && S.layer.kind === 'mpeople') $('#picklist').innerHTML = pickList(S.mf.participants, { act: 'mftoggle' });
    else if (r.name === 'newgroup') $('#picklist').innerHTML = pickList(S.ng.members, { act: 'ngtoggle' });
    else if (r.name === 'add') { const c = convById(Number(r.arg)); $('#picklist').innerHTML = pickList(S.addm.members, { act: 'addmtoggle', exclude: c.members }); }
  }
  if ($('#chatlist')) $('#chatlist').innerHTML = chatList(S.q.chats.trim().toLowerCase(), S.me.conversations.filter((c) => !c.archived), S.me.conversations.filter((c) => c.archived));
  if ($('#clist')) $('#clist').innerHTML = contactList();
  if ($('#newlist')) $('#newlist').innerHTML = newList(sortedPeople().filter((p) => matchName(p, S.q.newc)));
}
function togglePick(list, id) { const i = list.indexOf(id); if (i >= 0) list.splice(i, 1); else list.push(id); }

const ACT = {
  back, close: closeLayer,
  go: (el) => { closeLayer(); go(el.dataset.to); },
  openconv: (el) => go('#/c/' + el.dataset.id),
  tostick() { S.tos.ticked = !S.tos.ticked; render(); },
  tosdiag() { S.tos.diag = !S.tos.diag; render(); },
  tosdecline() { toast('You need to agree to the terms to use Huddle'); },
  tosaccept: () => run(async () => { if (!S.tos.ticked) return; await api('accept_terms', { diagnostics: S.tos.diag }); $('#scroll').scrollTop = 0; location.hash = '#/chats'; }),
  compose: () => openLayer({ kind: 'compose' }),
  convmenu: (el) => openLayer({ kind: 'convmenu', id: Number(el.dataset.id) }),
  pin: (el) => run(async () => { await api('conv_pin', { conv_id: Number(el.dataset.id), on: true }); closeLayer(); toast('Chat pinned'); }),
  unpin: (el) => run(async () => { await api('conv_pin', { conv_id: Number(el.dataset.id), on: false }); closeLayer(); toast('Chat unpinned'); }),
  mutemenu: (el) => openLayer({ kind: 'mute', id: Number(el.dataset.id), choice: '' }),
  mutepick: (el) => { S.layer.choice = el.dataset.v; renderLayer(); },
  mutesave: () => run(async () => { const L = S.layer; await api('conv_mute', { conv_id: L.id, mute: L.choice }); closeLayer(); toast('Notifications muted'); }),
  unmute: (el) => run(async () => { await api('conv_mute', { conv_id: Number(el.dataset.id), mute: null }); closeLayer(); toast('Notifications on'); }),
  archive: (el) => { const id = Number(el.dataset.id); const c = convById(id); confirmAsk({ title: 'Archive this chat?', text: `${c.kind === 'dm' ? person(c.members[0]).name : c.title} moves to Archived. New messages you send bring it back.`, ok: 'Archive', what: 'archive', id }); },
  unarchive: (el) => run(async () => { await api('conv_archive', { conv_id: Number(el.dataset.id), on: false }); closeLayer(); toast('Chat unarchived'); }),
  msg: (el) => { const id = Number(el.dataset.id); S.sel = S.sel === id ? null : id; render(); },
  unsel: () => { S.sel = null; render(); },
  react: (el) => run(async () => { const id = Number(el.dataset.id); const m = S.me.messages.find((x) => x.id === id); const r = el.dataset.r;
    await api('react', { message_id: id, reaction: m.reaction === r ? null : r }); S.sel = null; }),
  send: sendNow,
  startdm: (el) => { const id = Number(el.dataset.id); const c = dmOf(id); go(c ? '#/c/' + c.id : '#/dm/' + id); },
  newgroup: () => { closeLayer(); S.ng = { members: [], title: '', err: '' }; S.q.pick = ''; go('#/newgroup'); },
  ngtoggle: (el) => { const id = Number(el.dataset.id); if (cinfo(id).blocked) { toast(`${person(id).first} is blocked`); return; } togglePick(S.ng.members, id); render(); },
  ngrm: (el) => { togglePick(S.ng.members, Number(el.dataset.id)); render(); },
  ngnext: () => { if (S.ng.members.length >= S.boot.group_min) go('#/newgroup/name'); },
  ngcreate: () => run(async () => { const t = (S.ng.title || '').trim(); if (!t) { S.ng.err = 'Give the group a name'; return; }
    const j = await api('group_create', { title: t, members: S.ng.members }); S.ng = null; toast('Group created'); location.replace('#/c/' + j.conv_id); }),
  rename: (el) => { const c = convById(Number(el.dataset.id)); openLayer({ kind: 'rename', id: c.id, value: c.title, err: '' }); },
  renamesave: () => run(async () => { const L = S.layer; try { await api('group_rename', { conv_id: L.id, title: L.value }); closeLayer(); toast('Group renamed'); } catch (e) { L.err = e.message; } }),
  addm: (el) => { S.addm = { id: Number(el.dataset.id), members: [] }; S.q.pick = ''; go('#/add/' + el.dataset.id); },
  addmtoggle: (el) => { const id = Number(el.dataset.id); if (cinfo(id).blocked) { toast(`${person(id).first} is blocked`); return; } togglePick(S.addm.members, id); render(); },
  addmrm: (el) => { togglePick(S.addm.members, Number(el.dataset.id)); render(); },
  addmsave: () => run(async () => { const a = S.addm; await api('group_add', { conv_id: a.id, members: a.members }); S.addm = null; toast('People added'); back(); }),
  fav: (el) => run(async () => { const id = Number(el.dataset.id); const on = !cinfo(id).favorite; await api('contact_favorite', { contact_id: id, on }); toast(on ? 'Added to favourites' : 'Removed from favourites'); }),
  blockask: (el) => { const id = Number(el.dataset.id); confirmAsk({ title: `Block ${person(id).name}?`, text: 'Blocked contacts cannot message you or invite you to meetings. They are not told that you blocked them.', ok: 'Block', what: 'block', id }); },
  unblock: (el) => run(async () => { const id = Number(el.dataset.id); await api('contact_block', { contact_id: id, on: false }); toast(`${person(id).first} is unblocked`); }),
  confirmok: () => { const L = S.layer; CONFIRM[L.what](L.id); },
  mtab: (el) => { S.mtab = el.dataset.t; $('#scroll').scrollTop = 0; render(true); },
  calday: (el) => { S.calDay = el.dataset.d; render(); },
  calnav: (el) => { S.calMonth = el.dataset.m; render(); },
  rsvp: (el) => { const id = Number(el.dataset.id), r = el.dataset.r; const m = meetingById(id);
    if (r === 'declined') { confirmAsk({ title: `Decline “${m.title}”?`, text: `${person(m.organizer).name} will be told that you can't make it.`, ok: 'Decline', cancel: 'Keep', what: 'decline', id }); return; }
    run(async () => { await api('meeting_rsvp', { id, rsvp: r }); toast(r === 'accepted' ? 'Accepted' : 'Answered maybe'); }); },
  remmenu: (el) => openLayer({ kind: 'remmenu', id: Number(el.dataset.id) }),
  rempick: (el) => run(async () => { await api('meeting_reminder', { id: S.layer.id, reminder: Number(el.dataset.v) }); closeLayer(); toast('Reminder updated'); }),
  mnew: () => { closeLayer(); S.mf = newMf(); S.q.pick = ''; go('#/mform/new'); },
  meetwith: (el) => { const c = convById(Number(el.dataset.id)); closeLayer(); S.mf = newMf(c.members.filter((m) => !cinfo(m).blocked)); go('#/mform/new'); },
  meetwithc: (el) => { S.mf = newMf([Number(el.dataset.id)]); go('#/mform/new'); },
  medit: (el) => { S.mf = null; go('#/mform/' + el.dataset.id); },
  mcancelask: (el) => { const m = meetingById(Number(el.dataset.id)); confirmAsk({ title: `Cancel “${m.title}”?`, text: 'Everyone invited will be told that the meeting is cancelled.', ok: 'Cancel meeting', cancel: 'Keep', what: 'mcancel', id: m.id }); },
  mpeople: () => { S.q.pick = ''; openLayer({ kind: 'mpeople' }); },
  mftoggle: (el) => { const id = Number(el.dataset.id); if (cinfo(id).blocked) { toast(`${person(id).first} is blocked`); return; } togglePick(S.mf.participants, id); S.mf.errs.participants = ''; renderLayer(); render(); },
  mfrm: (el) => { togglePick(S.mf.participants, Number(el.dataset.id)); render(); },
  mfrm2: (el) => { togglePick(S.mf.participants, Number(el.dataset.id)); renderLayer(); render(); },
  mdate: () => openLayer({ kind: 'mdate', month: S.mf.date.slice(0, 7) }),
  mdatenav: (el) => { S.layer.month = el.dataset.m; renderLayer(); },
  mdatepick: (el) => { S.mf.date = el.dataset.d; S.mf.errs.date = ''; closeLayer(); render(); },
  mtime: () => openLayer({ kind: 'mtime' }),
  mtimepick: (el) => { S.mf.start = el.dataset.v; S.mf.errs.start = ''; closeLayer(); render(); },
  mdur: (el) => { S.mf.duration = Number(el.dataset.v); render(); },
  mrem: (el) => { S.mf.reminder = Number(el.dataset.v); render(); },
  msave: () => run(async () => { const f = S.mf; f.errs = {};
    if (!f.title.trim()) f.errs.title = 'Add a title';
    if (!f.participants.length) f.errs.participants = 'Invite at least one person';
    if (Object.keys(f.errs).length) return;
    try { const j = await api('meeting_save', { id: f.id || null, title: f.title, participants: f.participants, date: f.date, start: f.start, duration: f.duration, reminder: f.reminder });
      const was = f.id; S.mf = null; toast(was ? 'Meeting updated' : 'Meeting scheduled'); location.replace('#/m/' + j.id);
    } catch (e) { f.errs = e.fields || {}; if (!Object.keys(f.errs).length) toast(e.message); } }),
  status: () => openLayer({ kind: 'status', value: S.me.profile.status, err: '' }),
  statuspick: (el) => { S.layer.value = el.dataset.v; renderLayer(); },
  statussave: () => run(async () => { const L = S.layer; try { await api('profile_set', { status: L.value }); closeLayer(); toast('Status updated'); } catch (e) { L.err = e.message; } }),
  nset: (el) => run(async () => { const k = el.dataset.k; const n = S.me.notifications; const cur = k === 'quiet_enabled' ? n.quiet.enabled : n[k]; await api('notif_set', { key: k, value: !cur }); }),
  soundmenu: () => openLayer({ kind: 'sound' }),
  soundpick: (el) => run(async () => { await api('notif_set', { key: 'sound', value: el.dataset.v }); closeLayer(); }),
  qtime: (el) => { if (el.disabled) return; openLayer({ kind: 'qtime', k: el.dataset.k }); },
  qpick: (el) => run(async () => { await api('notif_set', { key: S.layer.k, value: el.dataset.v }); closeLayer(); }),
  rr: () => run(async () => { await api('privacy_set', { read_receipts: !S.me.profile.read_receipts }); }),
  lsmenu: () => openLayer({ kind: 'lastseen' }),
  lspick: (el) => run(async () => { await api('privacy_set', { last_seen: el.dataset.v }); closeLayer(); }),
  diag: () => run(async () => { await api('set_diagnostics', { on: !S.me.onboarding.diagnostics }); }),
  qclr: (el) => { const k = el.dataset.k; S.q[k] = ''; const inp = document.getElementById('q-' + k); if (inp) inp.value = ''; listUpdate(); },
  clr: (el) => { const inp = document.getElementById(el.dataset.for); if (!inp) return; inp.value = ''; inp.dispatchEvent(new Event('input', { bubbles: true })); inp.focus(); },
};

/* long-press: chat rows open their menu, messages open the reaction bar */
let lp = null, lpAt = 0;
function longPress(el) {
  if (Date.now() - lpAt < 900) return;
  lpAt = Date.now();
  if (el.dataset.lp === 'conv') { el.classList.add('pressed'); openLayer({ kind: 'convmenu', id: Number(el.dataset.id) }); }
  else if (el.dataset.lp === 'msg') { S.sel = Number(el.dataset.id); render(); }
}
document.addEventListener('touchstart', (e) => {
  const el = e.target.closest('[data-lp]');
  if (!el) return;
  const t = e.touches[0];
  lp = { el, x: t.clientX, y: t.clientY, timer: setTimeout(() => { const x = lp; lp = null; if (x) longPress(x.el); }, 550) };
}, { passive: true });
document.addEventListener('touchmove', (e) => { if (!lp) return; const t = e.touches[0]; if (Math.abs(t.clientX - lp.x) > 12 || Math.abs(t.clientY - lp.y) > 12) { clearTimeout(lp.timer); lp = null; } }, { passive: true });
document.addEventListener('touchend', () => { if (lp) { clearTimeout(lp.timer); lp = null; } });
document.addEventListener('contextmenu', (e) => { e.preventDefault(); const el = e.target.closest('[data-lp]'); if (el) longPress(el); });

document.addEventListener('click', (e) => {
  if (Date.now() - lpAt < 700) { e.preventDefault(); return; }
  const el = e.target.closest('[data-act]');
  if (!el || el.disabled) return;
  const fn = ACT[el.dataset.act];
  if (!fn) return;
  e.preventDefault();
  fn(el, e);
});
document.addEventListener('input', (e) => {
  const t = e.target, d = t.dataset;
  if (d.q !== undefined) { S.q[d.q] = t.value; listUpdate(); return; }
  if (d.draft) { S.drafts[d.draft] = t.value; const b = $('.send'); if (b) b.disabled = !t.value.trim(); return; }
  if (d.bind) { const [o, k] = d.bind.split('.'); const tgt = o === 'layer' ? S.layer : S[o]; if (tgt) tgt[k] = t.value; }
});
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Enter' && e.keyCode !== 13) return;
  const t = e.target;
  const how = t.dataset && t.dataset.enter;
  if (!how) return;
  e.preventDefault();
  if (how === 'blur') { t.blur(); return; }
  const fn = ACT[how.slice(4)];
  if (fn) fn(t, e);
});
window.addEventListener('hashchange', async () => {
  S.scroll[S.cur] = $('#scroll').scrollTop;
  S.cur = location.hash;
  S.layer = null; S.sel = null;
  const r = route();
  if (r.name !== 'newgroup' && r.name !== 'add') S.q.pick = '';
  await refresh();
  render(true);
});
document.addEventListener('visibilitychange', async () => { if (!document.hidden && S.boot) { await refresh(); render(); } });
S.cur = location.hash;
boot();
