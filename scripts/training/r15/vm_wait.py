"""Blocking Colab cell for round 15 (it owns the kernel while training runs, so the Mac never needs `exec`).

1. Start vm_train.sh once (nohup; survives a dropped CLI connection). Env: RUN, REPEAT, REPLAY_ROWS, LR, MAX_STEPS, BS, GA.
2. Every 20 s: print a heartbeat; when a NEW checkpoint-N appears (and its trainer_state.json is written), pack it
   into /content/sync/checkpoint-N.tar (write .part, then rename) and keep only the newest two tars.
3. When <out>/DONE appears: pack logs + train.log, the LoRA adapter and the merged model into /content/sync/,
   then write /content/sync/FINAL_READY (contents: the DONE line) and return.
The Mac-side guard only lists, downloads and uploads files (Jupyter contents API), which works while this cell runs;
to ask for an immediate checkpoint it uploads /content/SAVE_NOW (the trainer's SaveSafety callback reacts to it).
"""
import os
import re
import subprocess
import time

run = os.environ.get("RUN", "r15a")
out = f"/content/out/{run}"
sync = "/content/sync"
os.makedirs(out, exist_ok=True)
os.makedirs(sync, exist_ok=True)


def sh(cmd):
    # errors="replace": `tail -c` can cut a multi-byte progress-bar character (crashed the fb1 cell 2026-11-30)
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, errors="replace")


def pack(src_parent, name, dst):
    tmp = dst + ".part"
    r = sh(f"tar -cf {tmp} -C {src_parent} {name}")
    if r.returncode == 0:
        os.replace(tmp, dst)
        return True
    print("pack failed", name, r.stderr[-300:], flush=True)
    return False


if not sh("pgrep -f '[s]ft_vlm.py'").stdout.strip() and not os.path.exists(f"{out}/DONE"):
    env = " ".join(f"{k}={os.environ[k]}" for k in ("RUN", "REPEAT", "REPLAY_ROWS", "LR", "MAX_STEPS", "BS", "GA", "NO_GC")
                   if k in os.environ)
    subprocess.Popen(f"nohup env {env} bash /content/work/vm_train.sh > /content/out/{run}_wrapper.log 2>&1 &", shell=True)
    print("started training", flush=True)
else:
    print("training already running or done; attaching", flush=True)

t_start = time.time()


def maybe_build():
    """llama.cpp build (CPU) only once training is past data loading (a step is logged) or 15 min in: the r15a VM was
    lost at 03:42 PST 11-29 while the replay download, data loading and the build all started together."""
    if not os.path.exists("/content/work/vm_build_llama.sh") or os.path.exists("/content/srv/build.log") \
            or os.path.exists("/content/srv/build.started"):
        return
    tl = sh(f"tail -c 2000 {out}/train.log 2>/dev/null").stdout
    if re.search(r"\d+/\d+ \[[^\]]*(s/it|it/s)\]", tl) or time.time() - t_start > 900:
        os.makedirs("/content/srv", exist_ok=True)
        open("/content/srv/build.started", "w").close()
        subprocess.Popen(["setsid", "bash", "/content/work/vm_build_llama.sh"], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        print("llama.cpp build started in the background", flush=True)


packed = set(f.split(".")[0] for f in os.listdir(sync) if f.startswith("checkpoint-") and f.endswith(".tar"))
while True:
    ck = sorted((d for d in os.listdir(out) if d.startswith("checkpoint-")), key=lambda d: int(d.split("-")[1]))
    for d in ck[-1:]:
        if d not in packed and os.path.exists(f"{out}/{d}/trainer_state.json"):
            time.sleep(5)  # let the save finish writing
            if pack(out, d, f"{sync}/{d}.tar"):
                packed.add(d)
                old = sorted((f for f in os.listdir(sync) if f.startswith("checkpoint-") and f.endswith(".tar")),
                             key=lambda f: int(f.split("-")[1].split(".")[0]))
                for f in old[:-2]:
                    os.remove(f"{sync}/{f}")
                print(f"packed {d}", flush=True)
    if os.path.exists(f"{out}/DONE"):
        break
    maybe_build()
    last = sh(f"tail -c 400 {out}/train.log 2>/dev/null | tr '\\r' '\\n' | grep -v '^$' | tail -1").stdout.strip()
    res = sh("free -g | awk '/Mem/{printf \"ram %s/%sG\", $3, $2}'; df -h /content | awk 'NR==2{printf \" disk %s/%s\", $3, $2}'").stdout.strip()
    print(f"heartbeat {time.strftime('%H:%M:%S')} ckpt={ck[-1] if ck else None} {res} | {last[-160:]}", flush=True)
    time.sleep(20)

done_line = open(f"{out}/DONE").read().strip()
sh(f"mkdir -p {out}/_logs && cp -r {out}/logs {out}/train.log {out}/_logs/ 2>/dev/null")
ok = True
for name, src in (("logs", "_logs"), ("lora", "lora"), ("merged", "merged")):
    if os.path.isdir(f"{out}/{src}"):
        ok &= pack(out, src, f"{sync}/{name}.tar")
    else:
        print(f"missing {src}", flush=True)
        ok = ok and name == "logs"
open(f"{sync}/FINAL_READY", "w").write(f"{done_line} packed_ok={ok}\n")
print("DONE", done_line, "packed_ok", ok, flush=True)
# Serve the candidate for the gates (vm_post.sh: convert to Q8 GGUF, llama-server, reverse tunnel to EC2) if asked.
if os.environ.get("SERVE") == "1" and ok:
    subprocess.Popen(["setsid", "env", f"RUN={run}", f"EC2_IP={os.environ.get('EC2_IP', '')}", "bash", "/content/work/vm_post.sh"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    print("vm_post.sh started (convert + serve + tunnel)", flush=True)
# Colab releases an idle VM soon after the last cell ends: keep this cell alive until the Mac has pulled the final
# files (the guard uploads /content/sync/PULLED, then stops the session unless it keeps it), at most 4 h; when
# serving, stay alive for as long as the session exists.
t0 = time.time()
while (os.environ.get("SERVE") == "1") or (not os.path.exists(f"{sync}/PULLED") and time.time() - t0 < 4 * 3600):
    post = subprocess.run("tail -1 /content/srv/post.log 2>/dev/null", shell=True, capture_output=True, text=True, errors="replace").stdout.strip()
    print(f"alive {int(time.time() - t0)} s | pulled={os.path.exists(sync + '/PULLED')} | post: {post[-120:]}", flush=True)
    time.sleep(60)
print("released", flush=True)
