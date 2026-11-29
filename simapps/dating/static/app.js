/* Kindred: single-page mobile UI. Every change goes through POST /api/<action>; data from /data/boot and /data/me.
   Routes: #/discover #/likes #/liker/<id> #/chats #/chat/<id> #/profile/<id> #/me #/me/edit #/me/interests #/settings
   #/settings/blocked #/guidelines #/report/<id>. Buttons only (no swiping or dragging needed). */
'use strict';

const $ = (s, r = document) => r.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const GRADS = [['#ffb199', '#ff0844'], ['#a1c4fd', '#c2e9fb'], ['#f6d365', '#fda085'], ['#84fab0', '#8fd3f4'], ['#fbc2eb', '#a6c1ee'],
  ['#fdcbf1', '#e6dee9'], ['#ffecd2', '#fcb69f'], ['#cfd9df', '#a1b5c7'], ['#d4fc79', '#96e6a1'], ['#e0c3fc', '#8ec5fc']];
const SVG = {
  discover: '<svg viewBox="0 0 24 24"><path d="M12 21s-7.5-4.6-9.3-9.3C1.4 8.3 3.6 4.5 7.2 4.5c2 0 3.4 1 4.8 2.7 1.4-1.7 2.8-2.7 4.8-2.7 3.6 0 5.8 3.8 4.5 7.2C19.5 16.4 12 21 12 21z"/></svg>',
  likes: '<svg viewBox="0 0 24 24"><path d="M12 2.8l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 16.8l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/></svg>',
  chats: '<svg viewBox="0 0 24 24"><path d="M21 12a8 8 0 0 1-11.8 7L4 20.5l1.5-4.7A8 8 0 1 1 21 12z"/></svg>',
  me: '<svg viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"/><path d="M4 21c1.4-4 4.4-6 8-6s6.6 2 8 6"/></svg>',
  back: '<svg viewBox="0 0 24 24"><path d="M15 5l-7 7 7 7"/></svg>',
  sliders: '<svg viewBox="0 0 24 24"><path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/></svg>',
  dots: '<svg viewBox="0 0 24 24"><circle cx="5" cy="12" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="19" cy="12" r="1.4"/></svg>',
  heart: '<svg viewBox="0 0 24 24"><path d="M12 21s-7.5-4.6-9.3-9.3C1.4 8.3 3.6 4.5 7.2 4.5c2 0 3.4 1 4.8 2.7 1.4-1.7 2.8-2.7 4.8-2.7 3.6 0 5.8 3.8 4.5 7.2C19.5 16.4 12 21 12 21z"/></svg>',
};
const S = {
  boot: null, me: null, P: {}, cur: '', layer: null, scroll: {}, footKey: '', drafts: {}, bio: null, ints: null, rep: null,
  ob: { scrolled: false, adult: false, dist: true },
};

/* ---------------------------------------------------------------- data */
async function getJSON(u) { const r = await fetch(u, { cache: 'no-store' }); return r.json(); }
async function boot() {
  S.boot = await getJSON('/data/boot');
  S.me = S.boot.me_data;
  S.P = {};
  S.boot.deck.concat(S.boot.matches).forEach((p) => { S.P[p.id] = p; });
  render(true);
}
function resetLocal() { Object.assign(S, { layer: null, scroll: {}, footKey: '', drafts: {}, bio: null, ints: null, rep: null, ob: { scrolled: false, adult: false, dist: true } }); }
async function refresh() {
  const me = await getJSON('/data/me');
  if (S.boot && me.token !== S.boot.token) { resetLocal(); location.hash = '#/discover'; await boot(); return false; }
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

/* ---------------------------------------------------------------- derived */
function onboarded() { return S.me.onboarding.guidelines && S.me.onboarding.adult; }
function gone() {
  const g = new Set(S.me.swipes.map((x) => x.profile));
  S.me.matches.forEach((x) => g.add(x));
  S.me.blocked.forEach((x) => g.add(x));
  S.me.reports.forEach((x) => g.add(x.profile));
  return g;
}
function passes(p, f) {
  return (f.show_me === 'everyone' || (f.show_me === 'women' && p.gender === 'woman') || (f.show_me === 'men' && p.gender === 'man'))
    && f.age_min <= p.age && p.age <= f.age_max && p.distance <= f.distance && (p.verified || !f.verified_only);
}
function deck() { const g = gone(); return S.boot.order.filter((i) => !g.has(i) && passes(S.P[i], S.me.filters)); }
function likers() { const g = gone(); return S.boot.order.filter((i) => !g.has(i) && S.P[i].likes_you); }
function isMatch(id) { return S.me.matches.includes(id); }
function msgsOf(id) { return S.me.messages.filter((m) => m.match === id); }
function grad(i) { const g = GRADS[i % GRADS.length]; return `background:linear-gradient(150deg, ${g[0]} 0%, ${g[1]} 100%)`; }
function av(p, cls) { return `<div class="av ${cls || ''}" style="${grad(p.id)}" aria-hidden="true">${p.photos[0].emoji}</div>`; }
function myPhoto(id) { return S.boot.photos.find((x) => x.id === id); }
function stamp(t) { const d = t.slice(0, 10); if (d === S.boot.today) return 'Today'; const [y, m, dd] = d.split('-').map(Number); return `${MON[m - 1]} ${dd}`; }
function tog(on, act, label, extra) { return `<button class="tog" role="switch" aria-checked="${on ? 'true' : 'false'}" aria-label="${esc(label)}" data-act="${act}" ${extra || ''}></button>`; }
let toastTimer = null;
function toast(msg) { const t = $('#toast'); t.textContent = msg; t.hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, 2400); }

/* ---------------------------------------------------------------- pieces */
function topbar(title, opts = {}) {
  const left = opts.back ? `<button class="ib" data-act="back" aria-label="Back">${SVG.back}</button>` : (opts.left || '<span class="ib ph"></span>');
  const mid = opts.logo ? '<span class="logo">kindred</span>' : `<span class="ttl">${esc(title)}${opts.sub ? `<small>${esc(opts.sub)}</small>` : ''}</span>`;
  return `<div class="top">${left}<div class="mid">${mid}</div>${opts.right || '<span class="ib ph"></span>'}</div>`;
}
function tabsHtml(active) {
  const n = likers().length;
  const t = (k, label) => `<a href="#/${k}" class="${active === k ? 'on' : ''}" aria-label="${label}${k === 'likes' && n ? `, ${n} new` : ''}">${SVG[k]}${label}${k === 'likes' && n ? `<b>${n}</b>` : ''}</a>`;
  return t('discover', 'Discover') + t('likes', 'Likes') + t('chats', 'Chats') + t('me', 'Profile');
}
function photoBlock(p, i, first, opts) {
  const ph = p.photos[i];
  const over = first ? `<div class="over"><h2>${esc(p.name)}, ${p.age}${p.verified ? '<span class="ver" aria-label="Verified">✓</span>' : ''}</h2><p>${esc(p.job)} · ${p.distance} km away</p></div>` : `<div class="cap">${esc(ph.caption)}</div>`;
  return `<div class="photo" style="${grad(p.id + i)}"><span class="em">${ph.emoji}</span>${over}${first && opts.menu ? `<button class="more" data-act="pmenu" data-id="${p.id}" aria-label="More options for ${esc(p.name)}">⋯</button>` : ''}</div>`;
}
function pvHtml(p, opts = {}) {
  const ph = p.photos.map((_, i) => i);
  const basics = `<div class="box"><h3>Basics</h3><div class="basics"><div><span>Age</span><b>${p.age}</b></div><div><span>Distance</span><b>${p.distance} km away</b></div><div><span>Lives in</span><b>${esc(p.city)}</b></div><div><span>Works as</span><b>${esc(p.job)}</b></div></div></div>`;
  const ints = `<div class="box"><h3>Interests</h3><div class="ichips">${p.interests.map((x) => `<span class="ichip">${S.boot.interest_emoji[x]} ${esc(x)}</span>`).join('')}</div></div>`;
  let html = photoBlock(p, 0, true, opts) + `<div class="box"><h3>About ${esc(p.name)}</h3><p>${esc(p.bio)}</p></div>`;
  if (ph[1] !== undefined) html += photoBlock(p, 1, false, opts);
  html += ints + basics;
  ph.slice(2).forEach((i) => { html += photoBlock(p, i, false, opts); });
  if (opts.menu) html += `<button class="linkish" data-act="pmenu" data-id="${p.id}">Report or block ${esc(p.name)}</button>`;
  return `<article class="pv" aria-label="${esc(p.name)}'s profile">${html}</article>`;
}

/* ---------------------------------------------------------------- views */
function vGuidelinesOb() {
  const g = S.boot.guidelines.map(([h, t], i) => `<div class="gl"><div class="num">${i + 1}</div><div><h3>${esc(h)}</h3><p>${esc(t)}</p></div></div>`).join('');
  return { tabs: null, hdr: topbar('', { logo: true }), footKey: 'ob1' + S.ob.scrolled,
    main: `<div class="welcome"><h1>Welcome to Kindred</h1><p>Kindred is for people looking for something real. Please read our community guidelines before you start.</p></div>${g}<div class="endmark" id="endmark">— You've reached the end of the guidelines —</div>`,
    foot: `<div class="obfoot"><p class="${S.ob.scrolled ? 'ok' : ''}">${S.ob.scrolled ? '✓ Thanks for reading' : 'Scroll to the end to continue'}</p><button class="btn" data-act="obagree" ${S.ob.scrolled ? '' : 'disabled'}>I agree</button></div>` };
}
function vAgeOb() {
  return { tabs: null, hdr: topbar('', { logo: true }),
    main: `<div class="welcome"><h1>Almost there</h1><p>Two quick things before you start exploring.</p></div>
    <div class="card"><button class="chk ${S.ob.adult ? 'on' : ''}" role="checkbox" aria-checked="${S.ob.adult}" data-act="obadult"><span class="bx">${S.ob.adult ? '✓' : ''}</span>I confirm I'm 18 or older</button></div>
    <div class="card"><div class="srow"><div class="g"><b>Show my distance on my profile</b><span>Others see roughly how far away you are. You can change this later in Settings.</span></div>${tog(S.ob.dist, 'obdist', 'Show my distance on my profile')}</div></div>
    <button class="btn" data-act="obstart" ${S.ob.adult ? '' : 'disabled'}>Start exploring</button>` };
}
function vDiscover() {
  const d = deck();
  const hdr = topbar('', { logo: true, left: `<button class="ib" data-act="go" data-to="#/settings" aria-label="Discovery filters">${SVG.sliders}</button>` });
  if (!d.length) {
    return { tabs: 'discover', hdr, main: `<div class="empty"><span class="big">🌙</span><b>You've seen everyone for now</b><p>Widen your age range or distance to see more people.</p></div><button class="btn light" data-act="go" data-to="#/settings">Adjust filters</button>` };
  }
  const p = S.P[d[0]];
  return { tabs: 'discover', hdr, main: pvHtml(p, { menu: true }), footKey: 'deck' + p.id,
    foot: `<div class="actbar"><button class="act pass" data-act="swipe" data-id="${p.id}" data-a="pass" aria-label="Pass on ${esc(p.name)}">✕</button><button class="act star" data-act="swipe" data-id="${p.id}" data-a="superlike" aria-label="Super like ${esc(p.name)}">★</button><button class="act like" data-act="swipe" data-id="${p.id}" data-a="like" aria-label="Like ${esc(p.name)}">${SVG.heart}</button></div>` };
}
function vLikes() {
  const l = likers();
  return { tabs: 'likes', hdr: topbar('Likes you', { sub: l.length ? `${l.length} people like you` : '' }),
    main: l.length ? `<p class="sec" style="text-transform:none;letter-spacing:0;font:500 14px system-ui">Like them back to match, or pass.</p><div class="grid">${l.map((i) => { const p = S.P[i]; return `<button class="lcard" data-act="go" data-to="#/liker/${p.id}" aria-label="${esc(p.name)}, ${p.age}"><div class="ph" style="${grad(p.id)}">${p.photos[0].emoji}</div><div class="nm">${esc(p.name)}, ${p.age}${p.verified ? ' <span class="ver" style="width:18px;height:18px;font-size:11px">✓</span>' : ''}<span>${p.distance} km away</span></div></button>`; }).join('')}</div>`
      : '<div class="empty"><span class="big">💌</span><b>No new likes yet</b><p>Keep exploring, they will come.</p></div>' };
}
function vLiker(id) {
  const p = S.P[id];
  if (!p || !likers().includes(id)) return { tabs: 'likes', hdr: topbar('Likes you', { back: true }), main: '<div class="empty">This person is no longer here.</div>' };
  return { tabs: null, hdr: topbar(p.name, { back: true, sub: 'Likes you' }), main: pvHtml(p, { menu: true }), footKey: 'liker' + id,
    foot: `<div class="actbar"><button class="act pass" data-act="swipe" data-id="${p.id}" data-a="pass" aria-label="Pass on ${esc(p.name)}">✕</button><button class="act like" data-act="swipe" data-id="${p.id}" data-a="like" aria-label="Like ${esc(p.name)} back">${SVG.heart}</button></div>` };
}
function vChats() {
  const ms = S.me.matches.map((i) => S.P[i]);
  const fresh = ms.filter((p) => !msgsOf(p.id).length);
  const talk = ms.filter((p) => msgsOf(p.id).length).sort((a, b) => { const la = msgsOf(a.id), lb = msgsOf(b.id); return lb[lb.length - 1].id - la[la.length - 1].id; });
  return { tabs: 'chats', hdr: topbar('Matches'),
    main: (fresh.length ? `<div class="sec">New matches</div><div class="bubbles">${fresh.map((p) => `<button class="bubble" data-act="go" data-to="#/chat/${p.id}" aria-label="${esc(p.name)}">${av(p)}${esc(p.name)}</button>`).join('')}</div>` : '')
      + `<div class="sec">Messages</div>` + (talk.length ? talk.map((p) => { const l = msgsOf(p.id); const last = l[l.length - 1];
        return `<button class="crow" data-act="go" data-to="#/chat/${p.id}" aria-label="${esc(p.name)}">${av(p)}<div class="g"><b>${esc(p.name)}</b><span>${last.from === 'me' ? 'You: ' : ''}${esc(last.text)}</span></div><span style="color:var(--muted);font-size:12.5px">${stamp(last.time)}</span></button>`; }).join('') : '<div class="empty" style="padding:24px">No conversations yet.</div>') };
}
function vChat(id) {
  const p = S.P[id];
  if (!p || !isMatch(id)) return { tabs: null, hdr: topbar('Chat', { back: true }), main: '<div class="empty">This match is no longer available.</div>' };
  const ms = msgsOf(id);
  let html = '', lastD = '';
  ms.forEach((m) => { const d = m.time.slice(0, 10); if (d !== lastD) { html += `<div class="day">${stamp(m.time)}</div>`; lastD = d; } html += `<div class="b ${m.from === 'me' ? 'me' : ''}">${esc(m.text)}</div>`; });
  const draft = S.drafts[id] || '';
  return { tabs: null, chat: true, footKey: 'chat' + id,
    hdr: topbar(p.name, { back: true, sub: `Matched · ${p.distance} km away`, right: `<button class="ib" data-act="pmenu" data-id="${id}" aria-label="More options">${SVG.dots}</button>` }),
    main: `<div style="text-align:center;padding:16px 0 4px"><button data-act="go" data-to="#/profile/${id}" aria-label="View ${esc(p.name)}'s profile">${av(p)}</button><div style="font-weight:700;margin-top:6px">${esc(p.name)}, ${p.age}</div></div><div class="thread">${html || `<div class="empty" style="padding:20px">You matched with ${esc(p.name)}! Say hello.</div>`}</div>`,
    foot: `<div class="composer"><input id="composer" placeholder="Write a message" autocomplete="off" enterkeyhint="send" value="${esc(draft)}" data-draft="${id}" data-enter="act:send" aria-label="Message"><button class="send" data-act="send" ${draft.trim() ? '' : 'disabled'}>Send</button></div>` };
}
function vProfile(id) {
  const p = S.P[id];
  if (!p) return null;
  return { tabs: null, hdr: topbar(p.name, { back: true }), main: pvHtml(p, { menu: true }) + (isMatch(id) ? `<button class="btn" data-act="go" data-to="#/chat/${id}">Message ${esc(p.name)}</button>` : '') };
}
function vMe() {
  const m = S.me.me, pf = S.boot.profile;
  const main = myPhoto(m.photos[0]);
  return { tabs: 'me', hdr: topbar('Profile'),
    main: `<div class="me-head"><div class="av" style="${grad(3)}">${main.emoji}</div><h1>${esc(pf.name)}, ${pf.age}</h1><p>${esc(pf.job)} · ${esc(pf.city)}${S.me.privacy.show_distance ? '' : ' · distance hidden'}</p></div>
    <button class="btn" data-act="go" data-to="#/me/edit">Edit profile</button>
    <div class="box" style="margin:0 14px 12px"><h3>About me</h3><p>${esc(m.bio) || '<span style="color:var(--muted)">No bio yet</span>'}</p></div>
    <div class="box" style="margin:0 14px 12px"><h3>Interests</h3><div class="ichips">${m.interests.map((x) => `<span class="ichip">${S.boot.interest_emoji[x]} ${esc(x)}</span>`).join('')}</div></div>
    <div class="card"><button class="srow" data-act="go" data-to="#/settings"><div class="g"><b>Settings</b><span>Discovery filters and privacy</span></div><span class="v">›</span></button>
      <button class="srow" data-act="go" data-to="#/settings/blocked"><div class="g"><b>Blocked profiles</b><span>${S.me.blocked.length} blocked</span></div><span class="v">›</span></button>
      <button class="srow" data-act="go" data-to="#/guidelines"><div class="g"><b>Community guidelines</b><span>How we keep Kindred kind and safe</span></div><span class="v">›</span></button></div>` };
}
function vEdit() {
  const m = S.me.me;
  if (S.bio === null) S.bio = m.bio;
  const tiles = m.photos.map((id, i) => { const ph = myPhoto(id); return `<button class="ptile" style="${grad(i + 5)}" data-act="photo" data-id="${id}" aria-label="Photo ${i + 1}: ${esc(ph.caption)}"><span class="n">${i === 0 ? 'Main' : i + 1}</span><span class="em">${ph.emoji}</span><span class="c">${esc(ph.caption)}</span></button>`; }).join('');
  const changed = S.bio.trim().replace(/\s+/g, ' ') !== m.bio;
  return { tabs: null, hdr: topbar('Edit profile', { back: true }),
    main: `<div class="sec">Photos</div><p style="margin:0 16px 4px;color:var(--muted);font-size:13.5px">Tap a photo to reorder or delete it. Your first photo is your main photo.</p><div class="pgrid">${tiles}</div>
    <div class="sec">About me</div><div class="field"><textarea id="bio" maxlength="${S.boot.bio_max}" placeholder="Write something about yourself" data-bio="1" aria-label="About me">${esc(S.bio)}</textarea>
      <div class="frow"><span id="biocount">${S.bio.length}/${S.boot.bio_max}</span><button data-act="bioclear">Clear</button></div></div>
    <button class="btn" id="biosave" data-act="biosave" ${changed ? '' : 'disabled'}>Save bio</button>
    <div class="sec">Interests</div><div class="ichips" style="padding:0 16px 8px">${m.interests.map((x) => `<span class="ichip">${S.boot.interest_emoji[x]} ${esc(x)}</span>`).join('')}</div>
    <button class="btn light" data-act="editints">Edit interests</button><div style="height:20px"></div>` };
}
function vInterests() {
  if (!S.ints) S.ints = S.me.me.interests.slice();
  const n = S.ints.length;
  return { tabs: null, hdr: topbar('Interests', { back: true, sub: `${n} of ${S.boot.max_interests} chosen`, right: `<button class="pillbtn" data-act="intsave" ${n ? '' : 'disabled'}>Save</button>` }),
    main: `<p style="margin:6px 16px 12px;color:var(--muted)">Pick up to ${S.boot.max_interests}. Tap a chosen one to remove it.</p><div class="ichips" style="padding:0 16px 24px">${S.boot.interests.map((x) => `<button class="ichip ${S.ints.includes(x) ? 'on' : ''}" data-act="inttoggle" data-v="${esc(x)}" aria-pressed="${S.ints.includes(x)}">${S.boot.interest_emoji[x]} ${esc(x)}</button>`).join('')}</div>` };
}
function vSettings() {
  const f = S.me.filters, pr = S.me.privacy;
  return { tabs: null, hdr: topbar('Settings', { back: true }),
    main: `<div class="card"><div class="hd">Show me</div><div class="seg">${Object.entries(S.boot.show_me).map(([k, l]) => `<button class="${f.show_me === k ? 'on' : ''}" data-act="showme" data-v="${k}" aria-pressed="${f.show_me === k}">${l}</button>`).join('')}</div></div>
    <div class="card"><div class="hd">Age range · ${f.age_min}–${f.age_max}</div>
      <button class="srow" data-act="agepick" data-k="age_min"><div class="g"><b>Minimum age</b></div><span class="v">${f.age_min}</span></button>
      <button class="srow" data-act="agepick" data-k="age_max"><div class="g"><b>Maximum age</b></div><span class="v">${f.age_max}</span></button></div>
    <div class="card"><div class="hd">Maximum distance</div><div class="dchips">${S.boot.distances.map((d) => `<button class="${f.distance === d ? 'on' : ''}" data-act="dist" data-v="${d}" aria-pressed="${f.distance === d}">${d} km</button>`).join('')}</div>
      <div class="srow"><div class="g"><b>Verified profiles only</b><span>Only show people who verified their photos</span></div>${tog(f.verified_only, 'verified', 'Verified profiles only')}</div></div>
    <div class="card"><div class="hd">Privacy</div>
      <div class="srow"><div class="g"><b>Show my distance</b><span>Let others see how far away you are</span></div>${tog(pr.show_distance, 'priv', 'Show my distance', 'data-k="show_distance"')}</div>
      <div class="srow"><div class="g"><b>Read receipts</b><span>Let matches see when you've read their messages</span></div>${tog(pr.read_receipts, 'priv', 'Read receipts', 'data-k="read_receipts"')}</div>
      <div class="srow"><div class="g"><b>Incognito mode</b><span>Only people you like can see you</span></div>${tog(pr.incognito, 'priv', 'Incognito mode', 'data-k="incognito"')}</div></div>
    <div class="card"><button class="srow" data-act="go" data-to="#/settings/blocked"><div class="g"><b>Blocked profiles</b><span>${S.me.blocked.length} blocked</span></div><span class="v">›</span></button>
      <button class="srow" data-act="go" data-to="#/guidelines"><div class="g"><b>Community guidelines</b></div><span class="v">›</span></button></div><div style="height:16px"></div>` };
}
function vBlocked() {
  const b = S.me.blocked.map((i) => S.P[i]);
  return { tabs: null, hdr: topbar('Blocked profiles', { back: true }),
    main: b.length ? b.map((p) => `<div class="crow">${av(p)}<div class="g"><b>${esc(p.name)}</b><span>Blocked</span></div><button class="pillbtn" data-act="unblock" data-id="${p.id}">Unblock</button></div>`).join('') : '<div class="empty">You haven\'t blocked anyone.</div>' };
}
function vGuidelines() {
  const g = S.boot.guidelines.map(([h, t], i) => `<div class="gl"><div class="num">${i + 1}</div><div><h3>${esc(h)}</h3><p>${esc(t)}</p></div></div>`).join('');
  return { tabs: null, hdr: topbar('Community guidelines', { back: true }), main: `<p style="margin:8px 18px;color:var(--muted)">You agreed to these guidelines.</p>${g}<div style="height:16px"></div>` };
}
function vReport(id) {
  const p = S.P[id];
  if (!p) return null;
  if (!S.rep || S.rep.pid !== id) S.rep = { pid: id, step: 1, reason: '', details: '', block: true, err: '' };
  const r = S.rep;
  if (r.step === 3) {
    return { tabs: null, hdr: topbar('Report', {}), main: `<div class="empty"><span class="big">🛡️</span><b>Thanks for keeping Kindred safe</b><p>Our safety team will review your report.${r.blocked ? ` ${esc(p.name)} is blocked and can't see you anymore.` : ''}</p></div><button class="btn" data-act="repdone">Done</button>` };
  }
  if (r.step === 2) {
    return { tabs: null, hdr: topbar(`Report ${p.name}`, { back: true, sub: 'Step 2 of 2' }),
      main: `<p style="margin:10px 18px 6px"><b>Reason:</b> ${esc(r.reason)}</p><div class="sec">Tell us more (optional)</div>
      <div class="field"><textarea id="repdetails" maxlength="500" placeholder="What happened?" data-bind="details" aria-label="Details">${esc(r.details)}</textarea></div>
      <div class="card"><button class="chk ${r.block ? 'on' : ''}" role="checkbox" aria-checked="${r.block}" data-act="repblock"><span class="bx">${r.block ? '✓' : ''}</span>Also block ${esc(p.name)}</button></div>
      ${r.err ? `<div class="err">${esc(r.err)}</div>` : ''}<button class="btn" data-act="repsubmit">Submit report</button>` };
  }
  return { tabs: null, hdr: topbar(`Report ${p.name}`, { back: true, sub: 'Step 1 of 2' }),
    main: `<p style="margin:10px 18px 10px;font-weight:600">Why are you reporting ${esc(p.name)}? ${esc(p.name)} won't know you reported them.</p><div class="card">${S.boot.reasons.map((x) => `<button class="rad ${r.reason === x ? 'on' : ''}" role="radio" aria-checked="${r.reason === x}" data-act="repreason" data-v="${esc(x)}"><i></i>${esc(x)}</button>`).join('')}</div>
    <button class="btn" data-act="repnext" ${r.reason ? '' : 'disabled'}>Next</button>` };
}

/* ---------------------------------------------------------------- layer */
function sheet(title, body) { return `<div class="backdrop" data-act="close"></div><div class="sheet" role="dialog" aria-modal="true" aria-label="${esc(title)}"><div class="grab"></div><h3>${esc(title)}</h3><div class="sb" id="sheetbody">${body}</div></div>`; }
function dialog(title, text, acts) { return `<div class="backdrop" data-act="close"></div><div class="dialog" role="alertdialog" aria-modal="true" aria-label="${esc(title)}"><h3>${esc(title)}</h3><p>${esc(text)}</p><div class="da">${acts}</div></div>`; }
function layerHtml() {
  const L = S.layer;
  if (!L) return '';
  if (L.kind === 'pmenu') {
    const p = S.P[L.id];
    const m = isMatch(p.id);
    const inChat = location.hash.startsWith('#/chat/');
    return sheet(p.name, `${inChat ? `<button class="mi" data-act="go" data-to="#/profile/${p.id}">View profile</button>` : ''}${m ? `<button class="mi" data-act="unmatchask" data-id="${p.id}">Unmatch</button>` : ''}
      <button class="mi" data-act="report" data-id="${p.id}">Report ${esc(p.name)}</button><button class="mi red" data-act="blockask" data-id="${p.id}">Block ${esc(p.name)}</button><button class="mi" data-act="close" style="color:var(--muted)">Cancel</button>`);
  }
  if (L.kind === 'photo') {
    const ph = S.me.me.photos, i = ph.indexOf(L.id), x = myPhoto(L.id);
    return sheet(x.caption, `<button class="mi" data-act="phmain" ${i === 0 ? 'disabled' : ''}>Make main photo</button><button class="mi" data-act="phmove" data-d="-1" ${i === 0 ? 'disabled' : ''}>Move earlier</button>
      <button class="mi" data-act="phmove" data-d="1" ${i === ph.length - 1 ? 'disabled' : ''}>Move later</button><button class="mi red" data-act="phdelask">Delete photo</button><button class="mi" data-act="close" style="color:var(--muted)">Cancel</button>`);
  }
  if (L.kind === 'age') {
    const cur = S.me.filters[L.k];
    const ages = [];
    for (let a = S.boot.age_lo; a <= S.boot.age_hi; a++) ages.push(a);
    return sheet(L.k === 'age_min' ? 'Minimum age' : 'Maximum age', `<div class="agelist">${ages.map((a) => `<button class="${a === cur ? 'on' : ''}" data-act="agesel" data-v="${a}">${a}</button>`).join('')}</div>`);
  }
  if (L.kind === 'confirm') return dialog(L.title, L.text, `<button class="${L.red ? 'red' : 'go'}" data-act="confirmok">${esc(L.ok)}</button><button data-act="close">Cancel</button>`);
  if (L.kind === 'match') {
    const p = S.P[L.id];
    return `<div class="match" role="dialog" aria-modal="true" aria-label="It's a match"><div class="pair"><div class="av" style="${grad(3)}">${myPhoto(S.me.me.photos[0]).emoji}</div>${av(p)}</div><h2>It's a match!</h2><p>You and ${esc(p.name)} like each other.</p>
      <button class="btn" data-act="matchmsg" data-id="${p.id}">Send a message</button><button class="btn ghost" data-act="close">Keep exploring</button></div>`;
  }
  return '';
}
function renderLayer() {
  const root = $('#layer');
  root.innerHTML = layerHtml();
  const b = root.querySelector('#sheetbody');
  if (b && S.layer && S.layer.kind === 'age') { const on = b.querySelector('.on'); if (on) b.scrollTop = Math.max(0, on.offsetTop - 150); }
}
function openLayer(L) { S.layer = L; renderLayer(); }
function closeLayer() { S.layer = null; renderLayer(); }

/* ---------------------------------------------------------------- render */
function route() { const h = location.hash.replace(/^#\/?/, ''); const [name, arg] = h.split('/'); return { name: name || 'discover', arg }; }
function view() {
  if (!S.me.onboarding.guidelines) return vGuidelinesOb();
  if (!S.me.onboarding.adult) return vAgeOb();
  const r = route();
  switch (r.name) {
    case 'likes': return vLikes();
    case 'liker': return vLiker(Number(r.arg));
    case 'chats': return vChats();
    case 'chat': return vChat(Number(r.arg));
    case 'profile': return vProfile(Number(r.arg));
    case 'me': return r.arg === 'edit' ? vEdit() : r.arg === 'interests' ? vInterests() : vMe();
    case 'settings': return r.arg === 'blocked' ? vBlocked() : vSettings();
    case 'guidelines': return vGuidelines();
    case 'report': return vReport(Number(r.arg));
    default: return vDiscover();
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
  const tabs = $('#tabs');
  if (v.tabs) { tabs.hidden = false; tabs.innerHTML = tabsHtml(v.tabs); } else tabs.hidden = true;
  if (keep !== null) main.scrollTop = keep;
  else if (v.chat) main.scrollTop = main.scrollHeight;
  else main.scrollTop = S.scroll[location.hash] || 0;
  renderLayer();
  obScrollCheck();
}
function obScrollCheck() {
  const end = $('#endmark');
  if (!end || S.ob.scrolled) return;
  if (end.getBoundingClientRect().top <= $('#scroll').getBoundingClientRect().bottom - 4) { S.ob.scrolled = true; S.footKey = ''; render(); }
}

/* ---------------------------------------------------------------- actions */
async function run(fn) { try { await fn(); } catch (e) { toast(e.message); } render(); }
function back() { if (history.length > 1) history.back(); else location.hash = '#/discover'; }
function go(h) { if (location.hash === h) render(true); else location.hash = h; }
function confirmAsk(o) { openLayer(Object.assign({ kind: 'confirm' }, o)); }
const CONFIRM = {
  block: (id) => run(async () => { const n = S.P[id].name; await api('block', { profile_id: id }); closeLayer(); toast(`${n} is blocked`); if (location.hash.startsWith('#/chat/') || location.hash.startsWith('#/profile/') || location.hash.startsWith('#/liker/')) location.replace('#/chats'); }),
  unmatch: (id) => run(async () => { await api('unmatch', { profile_id: id }); closeLayer(); toast('Unmatched'); location.replace('#/chats'); }),
  phdel: () => run(async () => { await api('photo_delete', { photo_id: S.layer.photo }); closeLayer(); toast('Photo deleted'); }),
  incognito: () => run(async () => { await api('set_privacy', { incognito: true }); closeLayer(); toast('Incognito mode is on'); }),
};
function sendNow() {
  const inp = $('#composer');
  if (!inp || !inp.value.trim()) return;
  const id = Number(inp.dataset.draft), text = inp.value.trim();
  run(async () => { await api('send', { profile_id: id, text }); delete S.drafts[id]; inp.value = ''; const b = $('.send'); if (b) b.disabled = true; $('#scroll').scrollTop = 1e9; });
}
const ACT = {
  back, close: closeLayer,
  go: (el) => { closeLayer(); go(el.dataset.to); },
  obagree: () => run(async () => { if (!S.ob.scrolled) return; await api('accept_guidelines', {}); $('#scroll').scrollTop = 0; }),
  obadult() { S.ob.adult = !S.ob.adult; render(); },
  obdist() { S.ob.dist = !S.ob.dist; render(); },
  obstart: () => run(async () => { if (!S.ob.adult) return; await api('finish_onboarding', { adult: true, show_distance: S.ob.dist }); location.hash = '#/discover'; }),
  swipe: (el) => run(async () => { const id = Number(el.dataset.id), a = el.dataset.a; const n = S.P[id].name;
    const j = await api('swipe', { profile_id: id, action: a });
    S.scroll[location.hash] = 0; $('#scroll').scrollTop = 0; S.footKey = '';
    if (j.match) openLayer({ kind: 'match', id }); else toast(a === 'pass' ? `Passed on ${n}` : a === 'superlike' ? `Super liked ${n}` : `You liked ${n}`);
    if (location.hash.startsWith('#/liker/')) { S.keepLayer = !!j.match; location.replace('#/likes'); } }),
  matchmsg: (el) => { const id = el.dataset.id; S.layer = null; go('#/chat/' + id); },
  pmenu: (el) => openLayer({ kind: 'pmenu', id: Number(el.dataset.id) }),
  report: (el) => { const id = Number(el.dataset.id); closeLayer(); S.rep = null; go('#/report/' + id); },
  blockask: (el) => { const id = Number(el.dataset.id); confirmAsk({ title: `Block ${S.P[id].name}?`, text: `${S.P[id].name} won't be able to see your profile or message you${isMatch(id) ? ', and your match and chat will be removed' : ''}.`, ok: 'Block', red: true, what: 'block', id }); },
  unmatchask: (el) => { const id = Number(el.dataset.id); confirmAsk({ title: `Unmatch ${S.P[id].name}?`, text: 'Your chat will be deleted for both of you. This cannot be undone.', ok: 'Unmatch', red: true, what: 'unmatch', id }); },
  confirmok: () => { const L = S.layer; CONFIRM[L.what](L.id); },
  unblock: (el) => run(async () => { const id = Number(el.dataset.id); await api('unblock', { profile_id: id }); toast(`${S.P[id].name} is unblocked`); }),
  send: sendNow,
  photo: (el) => openLayer({ kind: 'photo', id: el.dataset.id }),
  phmain: () => run(async () => { await api('photo_main', { photo_id: S.layer.id }); closeLayer(); toast('Main photo updated'); }),
  phmove: (el) => run(async () => { await api('photo_move', { photo_id: S.layer.id, dir: Number(el.dataset.d) }); closeLayer(); }),
  phdelask: () => { const id = S.layer.id; confirmAsk({ title: 'Delete this photo?', text: `“${myPhoto(id).caption}” will be removed from your profile.`, ok: 'Delete', red: true, what: 'phdel', photo: id }); },
  bioclear: () => { const t = $('#bio'); t.value = ''; t.dispatchEvent(new Event('input', { bubbles: true })); t.focus(); },
  biosave: () => run(async () => { await api('save_bio', { bio: S.bio }); S.bio = null; toast('Bio saved'); }),
  editints: () => { S.ints = null; go('#/me/interests'); },
  inttoggle: (el) => { const v = el.dataset.v; const i = S.ints.indexOf(v);
    if (i >= 0) S.ints.splice(i, 1); else if (S.ints.length >= S.boot.max_interests) { toast(`You can pick up to ${S.boot.max_interests} interests. Remove one first.`); return; } else S.ints.push(v);
    render(); },
  intsave: () => run(async () => { await api('save_interests', { interests: S.ints }); S.ints = null; toast('Interests saved'); back(); }),
  showme: (el) => run(async () => { await api('set_filters', { show_me: el.dataset.v }); }),
  agepick: (el) => openLayer({ kind: 'age', k: el.dataset.k }),
  agesel: (el) => run(async () => { const k = S.layer.k; closeLayer(); await api('set_filters', { [k]: Number(el.dataset.v) }); }),
  dist: (el) => run(async () => { await api('set_filters', { distance: Number(el.dataset.v) }); }),
  verified: () => run(async () => { await api('set_filters', { verified_only: !S.me.filters.verified_only }); }),
  priv: (el) => { const k = el.dataset.k; const on = !S.me.privacy[k];
    if (k === 'incognito' && on) { confirmAsk({ title: 'Turn on Incognito mode?', text: 'Only people you like will see your profile. You will see fewer likes.', ok: 'Turn on', what: 'incognito' }); return; }
    run(async () => { await api('set_privacy', { [k]: on }); }); },
  repreason: (el) => { S.rep.reason = el.dataset.v; render(); },
  repnext: () => { if (!S.rep.reason) return; S.rep.step = 2; render(true); },
  repblock: () => { S.rep.block = !S.rep.block; render(); },
  repsubmit: () => run(async () => { const r = S.rep; try { await api('report', { profile_id: r.pid, reason: r.reason, details: r.details, block: r.block }); r.blocked = r.block; r.step = 3; } catch (e) { r.err = e.message; } }),
  repdone: () => { S.rep = null; location.replace(isMatch(Number(route().arg)) ? '#/chats' : '#/discover'); },
};

document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-act]');
  if (!el || el.disabled) return;
  const fn = ACT[el.dataset.act];
  if (!fn) return;
  e.preventDefault();
  fn(el, e);
});
document.addEventListener('input', (e) => {
  const t = e.target, d = t.dataset;
  if (d.draft) { S.drafts[d.draft] = t.value; const b = $('.send'); if (b) b.disabled = !t.value.trim(); return; }
  if (d.bio) { S.bio = t.value; const c = $('#biocount'); if (c) c.textContent = `${t.value.length}/${S.boot.bio_max}`; const b = $('#biosave'); if (b) b.disabled = t.value.trim().replace(/\s+/g, ' ') === S.me.me.bio; return; }
  if (d.bind && S.rep) S.rep[d.bind] = t.value;
});
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Enter' && e.keyCode !== 13) return;
  const how = e.target.dataset && e.target.dataset.enter;
  if (!how) return;
  e.preventDefault();
  if (how === 'blur') { e.target.blur(); return; }
  const fn = ACT[how.slice(4)];
  if (fn) fn(e.target, e);
});
document.addEventListener('contextmenu', (e) => e.preventDefault());
$('#scroll').addEventListener('scroll', obScrollCheck, { passive: true });
window.addEventListener('hashchange', async () => {
  S.scroll[S.cur] = $('#scroll').scrollTop;
  S.cur = location.hash;
  if (!S.keepLayer) S.layer = null;
  S.keepLayer = false;
  if (!location.hash.startsWith('#/me/edit')) S.bio = null;
  await refresh();
  render(true);
});
document.addEventListener('visibilitychange', async () => { if (!document.hidden && S.boot) { await refresh(); render(); } });
S.cur = location.hash;
boot();
