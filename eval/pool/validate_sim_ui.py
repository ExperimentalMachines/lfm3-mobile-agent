"""Live validation of simulated-app tasks THROUGH THE REAL UI on a pool emulator (Huddle "chat", Kindred "dating").

For each template x K instances: setup (POST /reset with the instance's seed on the live server), open the app in the
emulator's Chrome like open_app does, run the template's scripted positive as UI actions (adb taps, `input text` +
ENTER, swipes to scroll, long-press; Chrome DevTools only locates elements, see simui.py), then the template's own
check() must PASS. Answer tasks navigate to the screen that shows the answer, assert it is visible, then answer.
Writes a screenshot of the final screen per case.

Usage (servers on their simapps_cfg ports, emulator booted; never touches other emulators or the adb server):
  .venv-aw/bin/python eval/pool/validate_sim_ui.py --serial emulator-5578 --apps chat,dating [--k 1] [--only a,b]
"""
import argparse
import json
import os
import random
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tasks_sim_chat as TC  # noqa: E402
import tasks_sim_dating as TD  # noqa: E402
from device import Dev  # noqa: E402
from simapps_cfg import SIMAPPS, emu_url  # noqa: E402
from simui import EmuUI, Miss  # noqa: E402

H = TC.H
K = TD.K


def visible_text(ui):
    return ui.js("document.body.innerText")


def must_see(ui, s):
    t = ui.js("(document.querySelector('#scroll').innerText + ' ' + document.querySelector('#hdr').innerText + ' ' + (document.querySelector('#layer') || document.body).innerText)")
    if s.lower() not in t.lower():
        raise Miss(f"expected to see {s!r} on screen")


def back_to(ui, tab):
    """Close any sheet, then tap a bottom tab (going back first if the tab bar is hidden)."""
    for _ in range(5):
        if ui.exists("#layer .backdrop"):
            ui.back()
            continue
        if ui.exists(f'#tabs a[href="#/{tab}"]'):
            ui.tap(f'#tabs a[href="#/{tab}"]')
            return
        ui.tap("[data-act=back]")
    raise Miss(f"could not get to the {tab} tab")


# ================================================================ Huddle
def chat_onboard(ui, p):
    if not ui.exists("[data-act=tosaccept]"):
        return
    ui.tap("[data-act=tostick]")                     # at the end of the terms: reveal() scrolls there with swipes
    if p.get("diag"):
        ui.tap("[data-act=tosdiag]")
    ui.tap("[data-act=tosaccept]")
    ui.wait("#tabs a[href='#/chats']")


def chat_open_conv(ui, D, conv_id):
    cv = next(c for c in ui.state["conversations"] if c["id"] == conv_id)
    back_to(ui, "chats")
    if cv["archived"]:
        ui.tap("[data-to='#/archived']")
    ui.tap(f"[data-act=openconv][data-id='{conv_id}']")
    ui.wait("#composer, .blocked-foot")


def chat_type_message(ui, text):
    ui.tap("#composer")
    ui.type(text)


def ui_chat_send_message(ui, t, p, D):
    if p["mode"] == "new":
        back_to(ui, "contacts")
        ui.tap(f"[data-to='#/p/{p['contact']}']")
        ui.tap(f"[data-act=startdm][data-id='{p['contact']}']")
        ui.wait("#composer")
    else:
        chat_open_conv(ui, D, p["conv"])
    chat_type_message(ui, p["text"])


def ui_chat_react_message(ui, t, p, D):
    chat_open_conv(ui, D, p["conv"])
    ui.long_press(f".bub[data-id='{p['msg']}']")    # long-press opens the reaction bar (a tap does too)
    m = next(x for x in D["messages"] if x["id"] == p["msg"])
    r = p["r"] or m["reaction"]                       # removing = tapping your current reaction again
    ui.tap(f"[data-act=react][data-id='{p['msg']}'][data-r='{r}']")


def ui_chat_organize_chats(ui, t, p, D):
    for i, o in enumerate(p["ops"]):
        cv = next(c for c in ui.state["conversations"] if c["id"] == o["conv"])
        if i % 2 == 0 and not cv["archived"]:      # long-press the row in the chat list
            back_to(ui, "chats")
            ui.long_press(f"[data-act=openconv][data-id='{o['conv']}']")
        else:                                        # the ⋮ menu inside the chat
            chat_open_conv(ui, D, o["conv"])
            ui.tap("[data-act=convmenu]")
        if o["op"] == "mute":
            ui.tap("[data-act=mutemenu]")
            ui.tap(f"[data-act=mutepick][data-v='{o['mute']}']")
            ui.tap("[data-act=mutesave]")
        elif o["op"] == "archive":
            ui.tap("#layer [data-act=archive]")
            ui.tap(".dialog [data-act=confirmok]")
        else:
            ui.tap(f"#layer [data-act={o['op']}]")
        ui.refresh_state()


def pick_people(ui, ids, act):
    for i in ids:
        ui.tap(f"[data-act={act}][data-id='{i}']")


def ui_chat_create_group(ui, t, p, D):
    back_to(ui, "chats")
    ui.tap("[data-act=compose]")
    ui.tap("#layer [data-act=newgroup]")
    first = p["order"][0]
    ui.tap("#q-pick")                                 # search for the first person, select, clear the search
    ui.type(D["cmap"][first]["name"])
    ui.tap(f"[data-act=ngtoggle][data-id='{first}']")
    ui.tap("[data-act=qclr][data-k=pick]")
    pick_people(ui, p["order"][1:], "ngtoggle")
    ui.tap("[data-act=ngnext]")
    ui.tap("#gname")
    ui.type(p["title"])                               # ENTER creates the group
    ui.wait("#composer")
    if p["text"]:
        chat_type_message(ui, p["text"])


def pick_date(ui, iso):
    ui.tap("[data-act=mdate]")
    for _ in range(4):
        if ui.exists(f"[data-act=mdatepick][data-d='{iso}']"):
            break
        ui.tap("[data-act=mdatenav][aria-label='Next month']")
    ui.tap(f"[data-act=mdatepick][data-d='{iso}']")


def meeting_form(ui, f, cur=None):
    """Fill the meeting form with the fields in f (title, people, date, start, duration, reminder)."""
    if "title" in f:
        ui.tap("[data-act=clr][data-for=mtitle]")
        ui.tap("#mtitle")
        ui.type(f["title"])
    if f.get("people"):
        ui.tap("[data-act=mpeople]")
        pick_people(ui, f["people"], "mftoggle")
        ui.tap("#layer .hbtn[data-act=close]")
    if f.get("date"):
        pick_date(ui, f["date"])
    if f.get("start"):
        ui.tap("[data-act=mtime]")
        ui.tap(f"[data-act=mtimepick][data-v='{f['start']}']")
    if f.get("duration"):
        ui.tap(f"[data-act=mdur][data-v='{f['duration']}']")
    if f.get("reminder") is not None:
        ui.tap(f"[data-act=mrem][data-v='{f['reminder']}']")
    ui.tap("[data-act=msave]")
    ui.wait("[data-act=remmenu]")


def ui_chat_schedule_meeting(ui, t, p, D):
    back_to(ui, "meetings")
    ui.tap("[data-act=mnew]")
    meeting_form(ui, {"title": p["title"], "people": p["order"], "date": p["date"], "start": p["start"],
                      "duration": p["duration"], "reminder": p["reminder"]})


def open_meeting(ui, mid):
    back_to(ui, "meetings")
    ui.tap("[data-act=mtab][data-t=upcoming]")
    ui.tap(f".mcard[data-to='#/m/{mid}']")
    ui.wait("[data-act=remmenu]")


def ui_chat_rsvp_invites(ui, t, p, D):
    for i, (mid, a) in enumerate(p["ans"]):
        if i == 0:                                    # first one from its detail page, the rest from the Invites tab
            open_meeting(ui, mid)
            ui.tap(f".rsvp [data-r='{a}']")
        else:
            back_to(ui, "meetings")
            ui.tap("[data-act=mtab][data-t=invites]")
            ui.tap(f".inv [data-act=rsvp][data-id='{mid}'][data-r='{a}']")
        if a == "declined":
            ui.tap(".dialog [data-act=confirmok]")


def ui_chat_edit_meeting(ui, t, p, D):
    open_meeting(ui, p["mid"])
    if p["mode"] == "cancel":
        ui.tap("[data-act=mcancelask]")
        ui.tap(".dialog [data-act=confirmok]")
        ui.wait("[data-act=mtab]")
    elif p["mode"] == "reminder":
        ui.tap("[data-act=remmenu]")
        ui.tap(f"[data-act=rempick][data-v='{p['reminder']}']")
    else:
        ui.tap("[data-act=medit]")
        ui.wait("#mtitle")
        if p["mode"] == "invite":
            meeting_form(ui, {"people": [p["add"]]})
        else:
            m = TC.meeting(D, p["mid"])
            n = p["new"]
            meeting_form(ui, {k: n[k] for k in ("date", "start", "duration") if n[k] != m[k]})


def ui_chat_notification_settings(ui, t, p, D):
    back_to(ui, "settings")
    ui.tap("[data-to='#/settings/notifications']")
    q0 = ui.state["notifications"]["quiet"]
    for c in p["ch"]:
        if c["k"] == "sound":
            ui.tap("[data-act=soundmenu]")
            ui.tap(f"[data-act=soundpick][data-v='{c['v']}']")
        elif c["k"] == "quiet":
            v = c["v"]
            if v["enabled"] != q0["enabled"]:
                ui.tap("[data-act=nset][data-k=quiet_enabled]")
            if v["enabled"]:
                for k, key in (("start", "quiet_start"), ("end", "quiet_end")):
                    if v[k] != q0[k]:
                        ui.tap(f"[data-act=qtime][data-k={key}]")
                        ui.tap(f"[data-act=qpick][data-v='{v[k]}']")
        else:
            ui.tap(f"[data-act=nset][data-k={c['k']}]")


def ui_chat_privacy_block(ui, t, p, D):
    for c in p["ch"]:
        if c["k"] == "status":
            back_to(ui, "settings")
            ui.tap("[data-act=status]")
            ui.tap("[data-act=clr][data-for=stin]")
            ui.type(c["v"])                           # ENTER saves
        elif c["k"] in ("receipts", "lastseen"):
            back_to(ui, "settings")
            ui.tap("[data-to='#/settings/privacy']")
            if c["k"] == "receipts":
                ui.tap("[data-act=rr]")
            else:
                ui.tap("[data-act=lsmenu]")
                ui.tap(f"[data-act=lspick][data-v='{c['v']}']")
        elif c["k"] == "unblock":
            back_to(ui, "settings")
            ui.tap("[data-to='#/settings/blocked']")
            ui.tap(f"[data-act=unblock][data-id='{c['v']}']")
        else:
            back_to(ui, "contacts")
            ui.tap(f"[data-to='#/p/{c['v']}']")
            if c["k"] == "block":
                ui.tap("[data-act=blockask]")
                ui.tap(".dialog [data-act=confirmok]")
            else:
                ui.tap(".abtn[data-act=fav]")


def ui_chat_answer_meeting(ui, t, p, D):
    open_meeting(ui, p["mid"])
    m = TC.meeting(D, p["mid"])
    d = m["duration"]
    dur = f"{d} min" if d < 60 else (f"{d // 60} h {d % 60} min" if d % 60 else f"{d // 60} h")
    must_see(ui, {"time": H.clock(m["start"]), "next_with": H.clock(m["start"]), "minutes": dur,
                  "people": f"{H.meeting_people(m)} people"}[p["mode"]])
    return t.solve(p)


def ui_chat_answer_message(ui, t, p, D):
    if p["mode"] == "terms":
        if p["how"] == "read_only":
            for _ in range(8):
                ui.scroll("down")
        else:
            if p["how"] == "accept":
                chat_onboard(ui, p)
            back_to(ui, "settings")
            ui.tap("[data-to='#/settings/terms']")
            for _ in range(2):
                ui.scroll("down")
        must_see(ui, str(t.want(p)))
        return t.solve(p)
    chat_open_conv(ui, D, p["conv"])
    f = next(x for x in D["msg_facts"] if x["conv"] == p["conv"])
    ui.reveal(f".bub[data-id='{f['message']}']")
    must_see(ui, p["value"])
    return t.solve(p)


# ================================================================ Kindred
def dating_onboard(ui, p):
    if ui.exists("[data-act=obagree]"):
        for _ in range(30):                           # the agent's scroll until "I agree" is enabled
            if not ui.find("[data-act=obagree]")["disabled"]:
                break
            ui.scroll("down")
        ui.tap("[data-act=obagree]")
    if ui.exists("[data-act=obstart]"):
        ui.tap("[data-act=obadult]")
        if p.get("show_dist") is False:
            ui.tap("[data-act=obdist]")
        ui.tap("[data-act=obstart]")
        ui.wait("#tabs a[href='#/discover']")


def dismiss_match(ui):
    time.sleep(0.5)
    if ui.exists(".match"):
        ui.tap(".match .btn.ghost")


def d_swipe(ui, pid, a, read=False):
    ui.wait(f"[data-act=swipe][data-id='{pid}']")
    if read:                                          # look at the interests like a user deciding
        ui.reveal(".pv .box:nth-of-type(3)") if ui.exists(".pv .box:nth-of-type(3)") else None
    ui.tap(f"[data-act=swipe][data-id='{pid}'][data-a='{a}']")
    dismiss_match(ui)


def ui_dating_swipe_sequence(ui, t, p, D):
    back_to(ui, "discover")
    for pid, a in p["acts"]:
        d_swipe(ui, pid, a)


def ui_dating_like_by_criteria(ui, t, p, D):
    back_to(ui, "discover")
    for pid in p["pids"][:-1]:
        d_swipe(ui, pid, "pass", read=True)
    d_swipe(ui, p["pids"][-1], "like", read=True)


def ui_dating_discovery_settings(ui, t, p, D):
    back_to(ui, "discover")
    ui.tap("[aria-label='Discovery filters']")
    c = p["ch"]
    f0 = ui.state["filters"]
    if "show_me" in c:
        ui.tap(f"[data-act=showme][data-v={c['show_me']}]")
    if "age_min" in c:
        order = ["age_max", "age_min"] if c["age_min"] > f0["age_max"] else ["age_min", "age_max"]
        for k in order:
            if c[k] != f0[k]:
                ui.tap(f"[data-act=agepick][data-k={k}]")
                ui.tap(f"[data-act=agesel][data-v='{c[k]}']")
    if "distance" in c:
        ui.tap(f"[data-act=dist][data-v='{c['distance']}']")
    if "verified_only" in c:
        ui.tap("[data-act=verified]")
    for k in ("show_distance", "read_receipts", "incognito"):
        if k in c:
            ui.tap(f"[data-act=priv][data-k={k}]")
            if k == "incognito":
                ui.tap(".dialog [data-act=confirmok]")


def open_chat(ui, pid):
    back_to(ui, "chats")
    ui.tap(f"[data-to='#/chat/{pid}']")
    ui.wait("#composer")


def ui_dating_message_match(ui, t, p, D):
    open_chat(ui, p["pid"])
    ui.tap("#composer")
    ui.type(p["text"])


def ui_dating_edit_profile(ui, t, p, D):
    back_to(ui, "me")
    ui.tap("[data-to='#/me/edit']")
    if p["bio"]:
        ui.tap("[data-act=bioclear]")
        ui.tap("#bio")
        ui.type(p["bio"])                             # ENTER adds a newline in a textarea; the app trims it
        ui.hide_keyboard()
        ui.tap("[data-act=biosave]")
    if p["add"] or p["remove"]:
        ui.tap("[data-act=editints]")
        for x in p["remove"] + p["add"]:
            ui.tap(f"[data-act=inttoggle][data-v='{x}']")
        ui.tap("[data-act=intsave]")


def ui_dating_photo_order(ui, t, p, D):
    back_to(ui, "me")
    ui.tap("[data-to='#/me/edit']")
    order = list(ui.state["me"]["photos"])
    for o in p["ops"]:
        if o["op"] == "last":
            for _ in range(len(order) - 1 - order.index(o["id"])):
                ui.tap(f"[data-act=photo][data-id='{o['id']}']")
                ui.tap("#layer [data-act=phmove][data-d='1']")
        else:
            ui.tap(f"[data-act=photo][data-id='{o['id']}']")
            if o["op"] == "main":
                ui.tap("#layer [data-act=phmain]")
            elif o["op"] == "earlier":
                ui.tap("#layer [data-act=phmove][data-d='-1']")
            else:
                ui.tap("#layer [data-act=phdelask]")
                ui.tap(".dialog [data-act=confirmok]")
        order = TD.DatingPhotoOrder.apply(order, o)


def ui_dating_report_block(ui, t, p, D):
    if p["mode"] == "report_deck":
        back_to(ui, "discover")
        ui.tap(f".photo [data-act=pmenu][data-id='{p['pid']}']")
    else:
        open_chat(ui, p["pid"])
        ui.tap("[data-act=pmenu]")
    if p["mode"] == "block":
        ui.tap("#layer [data-act=blockask]")
        ui.tap(".dialog [data-act=confirmok]")
    elif p["mode"] == "unmatch":
        ui.tap("#layer [data-act=unmatchask]")
        ui.tap(".dialog [data-act=confirmok]")
    else:
        ui.tap("#layer [data-act=report]")
        ui.tap(f"[data-act=repreason][data-v='{p['reason']}']")
        ui.tap("[data-act=repnext]")
        if p["details"]:
            ui.tap("#repdetails")
            ui.type(p["details"])
            ui.hide_keyboard()
        if not p["block"]:
            ui.tap("[data-act=repblock]")
        ui.tap("[data-act=repsubmit]")
        ui.tap("[data-act=repdone]")


def ui_dating_likes_you(ui, t, p, D):
    for pid, a in p["acts"]:
        back_to(ui, "likes")
        ui.tap(f"[data-to='#/liker/{pid}']")
        ui.tap(f"[data-act=swipe][data-id='{pid}'][data-a='{a}']")
        dismiss_match(ui)


def ui_dating_answer_match(ui, t, p, D):
    if p["mode"] == "new":
        back_to(ui, "chats")
        n = ui.js("document.querySelectorAll('.bubble').length")
        if n != t.val(p, None):
            raise Miss(f"{n} new-match bubbles on screen, want {t.val(p, None)}")
        return t.solve(p)
    open_chat(ui, p["pid"])
    pr = D["pmap"][p["pid"]]
    if p["mode"] == "time":
        ui.scroll("up")
        must_see(ui, K.clock(pr["suggested"]))
    else:
        must_see(ui, f"{pr['name']}, {pr['age']}" if p["mode"] == "age" else f"{pr['distance']} km away")
    return t.solve(p)


def ui_dating_answer_guidelines(ui, t, p, D):
    if p["how"] == "read_only":
        for _ in range(6):
            ui.scroll("down")
    else:
        if p["how"] == "accept":
            dating_onboard(ui, p)
        back_to(ui, "me")
        ui.tap("[data-to='#/guidelines']")
        for _ in range(3):
            ui.scroll("down")
    must_see(ui, str(t.want(p)))
    return t.solve(p)


APPS = {"chat": (TC.CHAT_TEMPLATES, chat_onboard), "dating": (TD.DATING_TEMPLATES, dating_onboard)}


def run_case(dev, app, t, p, outdir, k):
    import simapps_base
    simapps_base.sim_lock(app)  # the live servers are shared with every emulator's runs on this host
    t.setup(None, p, random.Random(1))
    ui = EmuUI(dev, SIMAPPS[app]["port"], log=lambda m: None)
    ui.state = p["_sim0"]
    ui.refresh_state = lambda: setattr(ui, "state", simapps_base.sim_state(app))
    try:
        ui.open(emu_url(app, "/"), path_prefix=emu_url(app, ""))
        ui.wait("#hdr .hbar, #hdr .top", timeout=15)
        D = (TC if app == "chat" else TD).data(p["seed"])
        read_only = p.get("how") == "read_only"
        if not read_only:
            APPS[app][1](ui, p)
        fn = globals()[f"ui_{t.name}"]
        ans = fn(ui, t, p, D)
        ok, info = t.check(None, p, ans if t.answer else "")
        shot = os.path.join(outdir, f"{t.name}_k{k}.png")
        ui.screenshot(shot)
        return ok, info, ui.actions, shot
    finally:
        ui.close()
        simapps_base.sim_unlock(app)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--serial", default="emulator-5578")
    ap.add_argument("--apps", default="chat,dating")
    ap.add_argument("--k", type=int, default=1)
    ap.add_argument("--only", default="")
    ap.add_argument("--seed-tag", default="ui")
    ap.add_argument("--outdir", default="results/round15/pool/sim_ui_live")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    dev = Dev(a.serial)
    only = set(filter(None, a.only.split(",")))
    rows = []
    for app in a.apps.split(","):
        for t in APPS[app][0]:
            if only and t.name not in only:
                continue
            for k in range(a.k):
                p = t.gen(random.Random(f"{t.name}-{a.seed_tag}-{k}"))
                t0 = time.time()
                try:
                    ok, info, n, shot = run_case(dev, app, t, p, a.outdir, k)
                except Exception as e:  # a UI step that could not be done = the script or the UI is wrong
                    ok, info, n, shot = False, f"UI ERROR {type(e).__name__}: {e} | {traceback.format_exc()[-400:]}", 0, ""
                rows.append({"app": app, "template": t.name, "k": k, "seed": p["seed"], "pending": p["seed"] % 2 == 1,
                             "ok": ok, "ui_actions": n, "secs": round(time.time() - t0, 1), "info": info[:400],
                             "goal": t.goal(p), "shot": shot})
                print(f"{'PASS' if ok else 'FAIL'} {app} {t.name} k{k} seed={p['seed']} actions={n} "
                      f"{time.time() - t0:.0f}s {'' if ok else info[:300]}", flush=True)
    print(f"\nLIVE UI: {sum(r['ok'] for r in rows)}/{len(rows)} cases passed")
    if a.out:
        json.dump(rows, open(a.out, "w"), indent=1)
    sys.exit(0 if all(r["ok"] for r in rows) else 1)


if __name__ == "__main__":
    main()
