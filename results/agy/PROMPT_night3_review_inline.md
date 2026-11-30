# Review request: night-3 correction collection and FB1 evaluation (read-only)

You are reviewing an Android GUI-agent project (a 2B vision-language model, "Main", trained with LoRA). Be adversarial:
look for bugs, biased or wasteful decisions, and anything that would make the results misleading. Do not modify files.
Do not read `logs/`, any `*.env` file, `~/.config` or `~/.claude`.

## Material (inline; you need no tools)

### Pre-registration entries (FB1 design and rule, night-3 plan and changes)
```
**2026-11-30 14:31 Asia/Manila (PHT), FB1: retrain from the base model (the owner's fallback: different data, fewer
of the apps we already train on).** Every candidate so far continued Main (a new LoRA on Main's merged weights). FB1
instead repeats Main's own training exactly (base LFM3-VL-2B @ 23387bed, LoRA r64/alpha128, lr 2e-4, 1,250 x 32 rows,
`scripts/training/r15/vm_train_base.sh`) on Main's 92,229 rows plus 1,830 new rows x 5 (9 % of the mix):

| New rows | Rows |
|---|---|
| Simulated multi-step apps (Cartwheel shopping, Wayfare flights + hotels, Huddle, Kindred) | 396 |
| Training websites | 239 |
| AnkiDroid, Simple Time Tracker | 270 |
| F-Droid app coverage (judged), 30 held-out apps removed | 578 |
| Pool apps: correction rows only (recovery 220, fork 127); their 381 plain rows dropped (variant B memorized these apps) | 347 |

Kinds: teacher 839, own success 514, recovery 288, fork 189; 16 % terminal. Rows: `data/round16/rows_fb1/`.
**Held-out evaluation (all on the Mac, Metal, T = 0, paired with Main served the same way):**
1. held-out 2 (MedTimer, Cavity, Forkful, Kayak/OSM; 69) vs Main@Metal 13;
2. Catima + openScale (gate A's held-out apps; 6 task types x 5 instances);
3. **30 held-out F-Droid apps, 120 tasks** (`results/fdroid/heldout_apps.json`: every app with tasks runs on arm64; first
   30 by md5 of the package; none of their rows is in FB1), device profiles as in collection, judged blind by Haiku
   subagents (the calibrated judge) with Main's and FB1's episodes shuffled together.
Rule: FB1 replaces Main only if it solves more in total over the three sets with no set worse by more than 2, and
false "done" not higher; otherwise Main stays. Budget: ~3 h on a Colab A100 (~20 of 41 units); evaluation on the Mac
(free). Expected effect: small (9 % new data); this is the last experiment the evidence leaves open.

**2026-11-30 16:07 Asia/Manila (PHT), FB1 running (GPU fallback, no change to the design).** Colab had no A100 or G4
from 14:48 (H100 not entitled; Modal credit ~$3; the new AWS account has no SageMaker role), so FB1 runs on a Colab
L4 from 16:03: bs 2 x grad_accum 16 (the same 32 rows per step) without gradient checkpointing, ~19 s/step, ~6.5 h.
Training log: `mixed replay: agent=9150 replay=92229` (new rows 9.0 %), 65.9 M LoRA parameters. The blocking cell
crashed once on a cut UTF-8 progress character (fixed in `vm_wait.py`, re-attached; training was not interrupted).

**2026-11-30 18:08 Asia/Manila (PHT), night 3: corrections on all 14 cloud emulators (owner: "Let's do that all 14
emulators afterwards").** Corrections (what to do after Main's own mistake) are the scarcest kind: 718 attempts and 369
verified over two nights, none on the new apps. After FB1's training, the same Colab L4 serves MAI-UI-8B (pinned
e00a0097ab, Q8_0, 8 slots) to EC2 (4 emulators) and Azure (10) through the EC2 hub; `recovery_host.sh` per host on its own
sources, in the order false "done" -> real mistakes -> injected detours -> environment interruptions.
- Pool apps: verified by the exact checkers. New apps: Main's judged failures are sources (`run_recovery.py --verdicts`,
  the 30 held-out apps excluded); continuations are judged blind afterwards (same judge, same rules).
- Jobs available: about 2,900 (EC2 838 incl. 307 false "done"; ~320 per Azure host; app coverage ~500); expected ~1,000
  attempts tonight on one L4.
- Smoke test 18:00 on EC2 with MAI-UI-2B as a stand-in teacher: an app-coverage false-"done" job replayed and continued
  (success left to the judge); a pool job replayed and was checked; a Calendar job was skipped by the replay-mismatch
  guard (date-dependent screens). Smoke outputs archived, not used.
Main's new held-out baselines (Mac, Metal, T = 0): Catima + openScale 12/30 (3 undecided by the checker); 120 held-out
F-Droid episodes to be judged together with FB1's.

  attempts tonight on one L4.
- Smoke test 18:00 on EC2 with MAI-UI-2B as a stand-in teacher: an app-coverage false-"done" job replayed and continued
  (success left to the judge); a pool job replayed and was checked; a Calendar job was skipped by the replay-mismatch
  guard (date-dependent screens). Smoke outputs archived, not used.
Main's new held-out baselines (Mac, Metal, T = 0): Catima + openScale 12/30 (3 undecided by the checker); 120 held-out
F-Droid episodes to be judged together with FB1's.

**2026-11-30 22:18 PHT: FB1 trained, night 3 running.** FB1 finished 1,250 steps on the L4 at 21:50 (5 h 43 min); Q8_0
GGUF sha-checked on the Mac; held-out 2, Catima/openScale and held-out F-Droid running on the Mac (Metal, T = 0, as Main).
MAI-UI-8B (Q8_0, 8 slots) up on the same L4 at 22:12; recovery_host.sh started on all 14 cloud emulators 22:13-22:16
(EC2 4, five Azure hosts 2 each). Before the start, last night's unsynced corrections were pulled to the Mac (Azure 78,
EC2 68 episodes; 101 verified). Replay guard skips (date-dependent first screens, e.g. Calendar) are expected.

**2026-11-30 22:41 PHT: deviation, 7 task types deferred to a last pass.** In the first 20 min, 5 of 34 continuations
verified; the teacher ran camera tasks to the 25-step limit (~9 min each). Over nights 1-2, 7 templates had >= 5
correction attempts and 0 verified (habits_create_weekly 0/16, camera_save_location 0/9, camera_timer_and_grid 0/9,
habits_rename 0/6, chat_edit_meeting 0/6, notes_append_line 0/5, notes_checklist 0/5). Their jobs (EC2: 28 of 838) now run
after all four modes (`recovery_host.sh` DEFER_T, `run_recovery.py --skip_templates`), not dropped. Runners restarted
22:37-22:41; finished episodes are kept and skipped, only in-progress ones were lost. Corrections stop ~07:00 (Colab units).

**2026-11-30 23:10 PHT: deviation, mode order split across emulators; second teacher.** Tonight's false-"done"
continuations verified 24 of 125 (19 %; nights 1-2: 33 %), against 62 % for real mistakes and 70 % for injected detours.
About 1,100 false-"done" jobs would fill the whole night, so the other modes would never run; false "done" is about a
quarter of Main's held-out failures, the rest are wrong or stuck paths. Odd emulators now run real -> inject -> done -> env,
even ones keep done -> real -> inject -> env (`MODES_ODD`); every emulator still works through its own shard of every
mode, deferred templates last. Restarted 23:06-23:10. A second MAI-UI-8B teacher (same build, conversion and settings)
on the other Colab account (L4, 141 units) serves az1-az4 through EC2 localhost:18083 once up; EC2 and az5 stay on the
first. With two teachers the collection can continue past ~07:00, when the first account's units run low.
```

### Code changed tonight (git diff 52fd347c HEAD, scripts and evaluation code)
```diff
diff --git a/eval/pool/run_recovery.py b/eval/pool/run_recovery.py
index 2d087755..c7a0e4ee 100644
--- a/eval/pool/run_recovery.py
+++ b/eval/pool/run_recovery.py
@@ -376,6 +376,7 @@ def main():
     ap.add_argument("--teacher", default="maiui8b", choices=["maiui8b", "gemini"], help="gemini: gemini_teacher.py (API or agy)")
     ap.add_argument("--thinking", default="low")
     ap.add_argument("--templates", default="", help="comma-separated: only jobs of these templates")
+    ap.add_argument("--skip_templates", default="", help="comma-separated: no jobs of these templates (deferred to a last pass)")
     ap.add_argument("--verdicts", default="", help="JSON {episode id: success bool} from the judge (app-coverage episodes)")
     a = ap.parse_args()
     if a.verdicts:
@@ -386,6 +387,9 @@ def main():
     if a.templates:
         keep_t = set(a.templates.split(","))
         jobs = [j for j in jobs if j["template"] in keep_t]
+    if a.skip_templates:
+        skip_t = set(a.skip_templates.split(","))
+        jobs = [j for j in jobs if j["template"] not in skip_t]
     si, sn = (int(x) for x in a.shard.split("/"))
     jobs = jobs[si::sn][:a.limit or None]
     temps = [float(x) for x in a.temps.split(",")]
diff --git a/scripts/training/r15/colab_teacher.sh b/scripts/training/r15/colab_teacher.sh
new file mode 100644
index 00000000..ea62f8ce
--- /dev/null
+++ b/scripts/training/r15/colab_teacher.sh
@@ -0,0 +1,39 @@
+#!/bin/bash
+# Night 3: a second MAI-UI-8B teacher on the OTHER Colab account (plain `colab`, account A): get an L4 (the llama.cpp build
+# targets sm_80/sm_89 only), install the pinned packages (colab_bootstrap.py, as on the first teacher's VM), upload
+# the llama.cpp build script, vm_teacher.sh and the restricted EC2 tunnel key, allow this VM in the EC2 security group,
+# start the blocking teacher cell (vm_teacher_cell.py: build -> convert -> serve -> reverse tunnel to EC2 localhost:$RPORT).
+# Addresses stay out of the log. Usage: [CB=colab S=teachA RPORT=18083] bash scripts/training/r15/colab_teacher.sh
+set -u
+cd "$(dirname "$0")/../../.."
+. logs/r15_cloud.env  # EC2_IP, EC2_SG (gitignored)
+CB=${CB:-$HOME/.local/bin/colab}; S=${S:-teachA}; RPORT=${RPORT:-18083}; LPORT=${LPORT:-18093}
+LOG=logs/colab_${S}.log
+log() { echo "[$(date +%T)] $*" | tee -a "$LOG"; }
+C() { perl -e 'alarm shift; exec @ARGV' "${T:-180}" "$CB" "$@" < /dev/null 2>&1 | grep -v -i "new version\|colab update\|silence"; }
+have() { C sessions | grep -q "\[$S\]"; }
+end=$(( $(date +%s) + ${WAIT_S:-3600} ))
+until have; do
+  for g in ${GPUS:-L4}; do have && break; C new -s "$S" --gpu $g | tail -1 | sed "s/^/$g: /" | tee -a "$LOG" | cut -c1-120; have && break; sleep 20; done
+  [ "$(date +%s)" -gt $end ] && { log "NO GPU after ${WAIT_S:-3600}s"; exit 1; }
+done
+log "session: $(C sessions | grep "\[$S\]" | cut -c1-100)"
+T=1600 C exec -s "$S" --timeout 1500 -f scripts/training/r15/colab_bootstrap.py | grep -E "pip rc|versions|mismatch|Error|L4|A100" | tail -4 | tee -a "$LOG"
+printf 'import os\nos.makedirs("/content/work", exist_ok=True)\nos.makedirs("/content/srv", exist_ok=True)\nprint("mk ok")\n' > /tmp/r15_mk_$$.py
+C exec -s "$S" --timeout 120 -f /tmp/r15_mk_$$.py | tail -1
+for pair in scripts/training/r15/vm_build_llama.sh:/content/work/vm_build_llama.sh scripts/training/r15/vm_teacher.sh:/content/work/vm_teacher.sh \
+            $HOME/.ssh/r15_colab_to_ec2:/content/srv/r15_ec2_key; do
+  C upload -s "$S" "${pair%%:*}" "${pair#*:}" | grep -q -i uploaded || { log "upload failed: ${pair%%:*}"; exit 1; }
+done
+log "uploaded build script, teacher script, tunnel key"
+printf 'import subprocess\nprint("IP", subprocess.run("curl -s --max-time 10 https://checkip.amazonaws.com", shell=True, capture_output=True, text=True).stdout.strip())\n' > /tmp/r15_ip_$$.py
+VMIP=$(T=90 C exec -s "$S" --timeout 60 -f /tmp/r15_ip_$$.py | sed -n 's/^IP \([0-9.]*\)$/\1/p' | tail -1)
+if [ -n "$VMIP" ]; then
+  out=$(aws ec2 authorize-security-group-ingress --region us-west-2 --group-id "${EC2_SG:?}" \
+    --ip-permissions "IpProtocol=tcp,FromPort=22,ToPort=22,IpRanges=[{CidrIp=$VMIP/32,Description=colab-$S-teacher}]" 2>&1)
+  if [ $? = 0 ] || echo "$out" | grep -q Duplicate; then log "EC2 tunnel allowed for this VM"
+  else log "WARNING: EC2 security group NOT updated: $(echo "$out" | head -1 | cut -c1-120)"; exit 1; fi
+else log "VM IP unknown: EC2 security group not updated"; exit 1; fi
+nohup "$CB" exec -s "$S" --timeout 200000 --env EC2_IP="$EC2_IP" --env LPORT="$LPORT" --env RPORT="$RPORT" \
+  -f scripts/training/r15/vm_teacher_cell.py > "logs/colab_${S}_cell.log" 2>&1 < /dev/null &
+log "teacher cell started (build, convert, serve, tunnel to EC2 localhost:$RPORT)"
diff --git a/scripts/training/r15/night3_launch.sh b/scripts/training/r15/night3_launch.sh
new file mode 100644
index 00000000..58f0a10f
--- /dev/null
+++ b/scripts/training/r15/night3_launch.sh
@@ -0,0 +1,41 @@
+#!/bin/bash
+# Night 3 (pre-registered 2026-11-30 18:08): once the MAI-UI-8B teacher answers on the EC2 hub (127.0.0.1:18082, reverse
+# tunnel from the Colab L4 after FB1), start recovery_host.sh on all 14 cloud emulators: EC2 (4) on its pool sources plus
+# Main's app-coverage failures (blind verdicts), each Azure host (2) on its own pool sources (az5 also app coverage).
+# Per-host shards (offset 0, total = the host's emulators): sources differ per host. No addresses in the log.
+# DEFER_T (passed to recovery_host.sh): templates moved to a last pass. RESTART=1: stop the hosts' running correction
+# runners first (finished episodes are kept and skipped on restart; only the in-progress ones are lost).
+# Usage (Mac): [DEFER_T=..] [RESTART=1] AZ_IPS=<file> bash scripts/training/r15/night3_launch.sh > logs/night3_launch.log 2>&1
+set -u
+cd "$(dirname "$0")/../../.."
+. logs/r15_cloud.env
+SP=${AZ_IPS:?file with Azure lines: name power state ip}
+AK=$HOME/.ssh/ma_pool_azure; EK=$HOME/.ssh/ma_pool_aws.pem
+R=results/round15/rollouts
+log() { echo "[$(date +%T)] $*"; }
+E() { ssh -o ConnectTimeout=15 -o BatchMode=yes -i "$EK" "ubuntu@${EC2_IP}" "$@" < /dev/null; }
+A() { local ip=$1; shift; ssh -o ConnectTimeout=15 -o BatchMode=yes -i "$AK" "azureuser@${ip}" "$@" < /dev/null; }
+
+log "waiting for the teacher on the EC2 hub"
+for i in $(seq 1 360); do E "curl -s --max-time 5 127.0.0.1:18082/health" 2>/dev/null | grep -q ok && break; sleep 30; done
+E "curl -s --max-time 5 127.0.0.1:18082/health" 2>/dev/null | grep -q ok || { log "teacher never came up; nothing started"; exit 1; }
+log "teacher up on the hub: $(E "curl -s --max-time 5 127.0.0.1:18082/v1/models" | grep -o '"id":"[^"]*"' | head -1)"
+
+STOP=""; [ "${RESTART:-0}" = 1 ] && STOP="pkill -f 'run_recovery[.]py'; sleep 5; "
+HOSTENV="DEFER_T='${DEFER_T:-}' MODES_ODD='${MODES_ODD:-}'"
+SRC_EC2="$R/main_q8_ext $R/main_q8_new $R/main_q8_low $R/main_q8_v6 $R/fdroid_main"
+E "${STOP}cd ~/lfm3 && $HOSTENV VERDICTS=data/round16/verdicts_ec2.json bash scripts/training/r15/recovery_host.sh 18082 0 4 '$SRC_EC2' 5570 5572 5574 5576" \
+  | sed 's/^/  ec2: /'
+log "EC2 started (4 emulators)"
+
+while read -r n _ _ ip; do
+  h=${n#ma-pool-}
+  A "$ip" "curl -s --max-time 5 127.0.0.1:18082/health" 2>/dev/null | grep -q ok || { log "$h: teacher not reachable through its tunnel; skipped"; continue; }
+  if [ "$h" = az5 ]; then
+    A "$ip" "${STOP}cd ~/lfm3 && $HOSTENV VERDICTS=data/round16/verdicts_az5.json bash scripts/training/r15/recovery_host.sh 18082 0 2 '$R/main_q8_v7 $R/fdroid_main' 5570 5572" | sed "s/^/  $h: /"
+  else
+    A "$ip" "${STOP}cd ~/lfm3 && $HOSTENV bash scripts/training/r15/recovery_host.sh 18082 0 2 '$R/main_q8_v7' 5570 5572" | sed "s/^/  $h: /"
+  fi
+  log "$h started (2 emulators)"
+done < "$SP"
+log "launch done"
diff --git a/scripts/training/r15/recovery_host.sh b/scripts/training/r15/recovery_host.sh
index cadf59a1..6870ee1d 100644
--- a/scripts/training/r15/recovery_host.sh
+++ b/scripts/training/r15/recovery_host.sh
@@ -7,6 +7,10 @@
 # 2026-11-30 night 3 (owner: corrections on all 14 emulators): default order done -> real -> inject -> env (false "done" is
 # Main's dominant failure); VERDICTS=<json {episode id: success}> lets app-coverage (fd_) episodes, judged blind, be sources;
 # their continuations have no checker and are judged afterwards.
+# DEFER_T=<t1,t2,..>: templates where the teacher has never produced a verified correction (>= 5 attempts, 0 verified
+# over nights 1-2; each attempt runs to the 25-step limit) go to a last pass after all modes. Logs are appended.
+# MODES_ODD="real inject done env": odd emulators use this order (night 3 22:55: false "done" alone would take the whole
+# night at ~20-33% verified; real mistakes / injected detours verify at 62-70%). Shards stay per emulator.
 # Usage (on the host, in ~/lfm3): [MODES="inject done real"] bash scripts/training/r15/recovery_host.sh <server_port> <shard_offset> <shard_total> \
 #   "<source dirs>" <emulator> [<emulator> ...]
 set -u
@@ -16,10 +20,17 @@ i=0
 for s in "$@"; do
   sh=$((OFF + i)); off=$(( (i+1)*100 ))
   bash scripts/training/r15/simapps_up.sh $off > /dev/null 2>&1
+  ORDER=${MODES:-done real inject env}; [ $((i % 2)) = 1 ] && [ -n "${MODES_ODD:-}" ] && ORDER=$MODES_ODD
   SIMAPPS_PORT_OFFSET=$off setsid nohup bash -c "
-    for mode in ${MODES:-done real inject env}; do
+    for mode in $ORDER; do
       ~/venv/bin/python eval/pool/run_recovery.py --serial emulator-$s --server http://127.0.0.1:$PORT --mode \$mode \
-        --per_instance 2 --main_dirs $SRC --succ_dirs $SRC --out $R/recovery_r4 --shard $sh/$TOT ${VERDICTS:+--verdicts $VERDICTS} > $R/recovery_r4.\$mode.$sh.log 2>&1
+        --per_instance 2 --main_dirs $SRC --succ_dirs $SRC --out $R/recovery_r4 --shard $sh/$TOT ${VERDICTS:+--verdicts $VERDICTS} \
+        ${DEFER_T:+--skip_templates $DEFER_T} >> $R/recovery_r4.\$mode.$sh.log 2>&1
+    done
+    for mode in ${DEFER_T:+${MODES:-done real inject env}}; do
+      ~/venv/bin/python eval/pool/run_recovery.py --serial emulator-$s --server http://127.0.0.1:$PORT --mode \$mode \
+        --per_instance 2 --main_dirs $SRC --succ_dirs $SRC --out $R/recovery_r4 --shard $sh/$TOT ${VERDICTS:+--verdicts $VERDICTS} \
+        --templates $DEFER_T >> $R/recovery_r4.\$mode.deferred.$sh.log 2>&1
     done" > /dev/null 2>&1 < /dev/null &
   i=$((i+1)); sleep 3
 done
diff --git a/scripts/training/r15/vm_teacher.sh b/scripts/training/r15/vm_teacher.sh
new file mode 100644
index 00000000..8d13cdd2
--- /dev/null
+++ b/scripts/training/r15/vm_teacher.sh
@@ -0,0 +1,27 @@
+#!/bin/bash
+# ON A COLAB VM (night 3, second teacher on the other Colab account): build llama.cpp cd959bae9 if missing, convert
+# MAI-UI-8B (Tongyi-MAI, Apache-2.0, pinned e00a0097ab) to Q8_0 + f16 mmproj, serve it with 8 slots (q8_0 KV cache to
+# fit an L4) on 127.0.0.1:$LPORT, and keep a reverse tunnel to the EC2 hub (EC2 localhost:$RPORT; the key may only open
+# listeners on localhost:18080-18084). Same model and settings as vm_teacher_fb1.sh. Env: EC2_IP, LPORT, RPORT.
+set -u
+S=/content/srv; L=$S/teach.log; LPORT=${LPORT:-18093}; RPORT=${RPORT:-18083}; mkdir -p $S
+[ -x $S/llama.cpp/build/bin/llama-server ] || bash /content/work/vm_build_llama.sh
+grep -q "BUILD_RC 0" $S/build.log || { echo "llama.cpp build FAILED" >> $L; exit 1; }
+cd $S/llama.cpp
+python -c "from huggingface_hub import snapshot_download as s; s('Tongyi-MAI/MAI-UI-8B', revision='e00a0097ab', local_dir='$S/maiui8b')" >> $S/maiui_dl.log 2>&1; echo "download rc $?" >> $L
+[ -s $S/maiui8b-Q8_0.gguf ] || {
+  python convert_hf_to_gguf.py $S/maiui8b --outtype f16 --outfile $S/maiui8b-F16.gguf >> $S/teach_convert.log 2>&1; echo "convert rc $?" >> $L
+  python convert_hf_to_gguf.py $S/maiui8b --mmproj --outtype f16 --outfile $S/maiui8b-mmproj-F16.gguf >> $S/teach_convert.log 2>&1; echo "mmproj rc $?" >> $L
+  ./build/bin/llama-quantize $S/maiui8b-F16.gguf $S/maiui8b-Q8_0.gguf Q8_0 >> $S/teach_quant.log 2>&1; echo "quant rc $?" >> $L
+  rm -f $S/maiui8b-F16.gguf; }
+nohup ./build/bin/llama-server -m $S/maiui8b-Q8_0.gguf --mmproj $S/maiui8b-mmproj-F16.gguf -c 98304 -np 8 -fa on -ctk q8_0 -ctv q8_0 \
+  --image-max-tokens 1400 -ngl 99 --port $LPORT --host 127.0.0.1 > $S/teach_server.log 2>&1 &
+for _ in $(seq 1 120); do curl -s --max-time 2 127.0.0.1:$LPORT/health | grep -q ok && break; sleep 3; done
+curl -s --max-time 2 127.0.0.1:$LPORT/health | grep -q ok || { echo "teacher FAILED to start: $(tail -3 $S/teach_server.log)" >> $L; exit 1; }
+echo "teacher up $(date +%T) $(nvidia-smi --query-gpu=memory.used --format=csv,noheader)" >> $L
+chmod 600 $S/r15_ec2_key
+while true; do
+  ssh -N -o ServerAliveInterval=20 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes -o StrictHostKeyChecking=accept-new \
+      -i $S/r15_ec2_key -R $RPORT:127.0.0.1:$LPORT ubuntu@${EC2_IP:?} >> $S/teach_tunnel.log 2>&1
+  echo "teach tunnel dropped $(date +%T)" >> $L; sleep 5
+done
diff --git a/scripts/training/r15/vm_teacher_cell.py b/scripts/training/r15/vm_teacher_cell.py
new file mode 100644
index 00000000..783e9836
--- /dev/null
+++ b/scripts/training/r15/vm_teacher_cell.py
@@ -0,0 +1,13 @@
+"""Blocking Colab cell for a teacher-only session: start vm_teacher.sh (build, convert, serve, tunnel) in its own
+session, then print a heartbeat every 60 s so Colab never sees an idle VM. Env: EC2_IP, LPORT, RPORT."""
+import os, subprocess, time
+subprocess.Popen(["setsid", "bash", "/content/work/vm_teacher.sh"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
+                 start_new_session=True, env=dict(os.environ))
+lp = os.environ.get("LPORT", "18093")
+while True:
+    h = subprocess.run(f"curl -s --max-time 3 127.0.0.1:{lp}/health; echo; tail -1 /content/srv/teach.log 2>/dev/null; "
+                       "tail -c 120 /content/srv/build.log 2>/dev/null | tr '\\r\\n' '  '; echo; "
+                       "nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader", shell=True,
+                       capture_output=True, text=True, errors="replace").stdout
+    print("heartbeat", time.strftime("%H:%M:%S"), h.replace("\n", " | ")[:220], flush=True)
+    time.sleep(60)
```

### run_recovery.py job loop (context)
```python
            "done": lambda: done_jobs(main_eps, a.per_instance), "env": lambda: env_jobs(succ_eps, a.per_instance, 23)}[a.mode]()
    if a.templates:
        keep_t = set(a.templates.split(","))
        jobs = [j for j in jobs if j["template"] in keep_t]
    if a.skip_templates:
        skip_t = set(a.skip_templates.split(","))
        jobs = [j for j in jobs if j["template"] not in skip_t]
    si, sn = (int(x) for x in a.shard.split("/"))
    jobs = jobs[si::sn][:a.limit or None]
    temps = [float(x) for x in a.temps.split(",")]
    os.makedirs(a.out, exist_ok=True)
    done = {f[:-5] for f in os.listdir(a.out) if f.endswith(".json")}
    print(f"{a.mode}: {len(jobs)} jobs in shard {a.shard}", flush=True)
    dev = Dev(a.serial)
    env = PoolEnv(dev)
    n = ok = skipped = 0
    for job in jobs:
        tag = {"real": "r", "inject": "j", "done": "d", "env": "e"}[job["kind"]]
        src_tag = hashlib.md5(job["src"]["_dir"].encode()).hexdigest()[:4]  # the same attempt id exists on several hosts
        base = f"{job['template']}__{job['inst']}__{tag}{job['src']['id'].split('__')[-1]}s{job['j']}x{src_tag}"
        for k, tp in enumerate(temps):
            ep_id = f"{base}t{k}"
            if ep_id in done:
                continue
            try:
                ep, why = run_job(dev, env, a.server, job, tp, a.out, ep_id, a.match, a.extra_steps, a.teacher, a.thinking)
            except Exception as e:
                print(f"ERR {ep_id}: {type(e).__name__}: {e}", flush=True)
                break
            if ep is None:
                skipped += 1
                print(f"SKIP {ep_id}: {why}", flush=True)
                break  # the replay does not reproduce: no point retrying at another temperature
            n += 1
            ok += bool(ep["success"])
            print(f"[{time.strftime('%H:%M:%S')}] {ep_id} T={tp} mistake={ep['recovery']['mistake']} {ep['ended_by']} "
                  f"steps={ep['n_steps']} success={ep['success']} ({ep['duration_s']}s) | {ok}/{n} skipped {skipped}", flush=True)
            if ep["success"]:
                break

```

## Facts measured tonight
- FB1 vs Main (Mac, Metal, T = 0, paired): held-out 2: 13 vs 14 of 69 (only-FB1 8, only-Main 7); Catima/openScale:
  12 vs 14 of 30 (Main 3, FB1 5 undecided by the checker on one task type). Failures that ended with the agent's own
  "complete" or answer: Main 22, FB1 28. Per app on held-out 2: Forkful 2 -> 8, MedTimer 5 -> 1.
- 30 held-out F-Droid apps (120 tasks) for both models will be judged by Claude Haiku subagents from screenshots,
  shuffled together with random ids (blind_packets.py); judge calibration on checker-labelled episodes: precision 0.97,
  recall 0.91 (n = 63).
- Corrections tonight (606 attempts): injected detour 107/137 verified, real mistake 53/77, false "done" 60/276;
  113 new-app continuations await the blind judge.

## Questions
1. Do the two mid-night changes (deferring 7 templates with 0 verified corrections over >= 5 attempts; splitting the mode
   order across emulators) bias the collected data or the later training in a way that matters? Is the deferral rule
   sound given the sample sizes?
2. Any correctness bug in the changed code (shell quoting, sharding overlap, resume/skip logic, restart losing data,
   the tunnel/port setup for the second teacher)?
3. Is the FB1 comparison and its decision rule being applied soundly (paired design, undecided checker cases, the
   false-"done" criterion, blinding)? What would you change before reading the F-Droid result?
4. Given these numbers, what single next experiment would most likely improve generalization to unseen apps, without
   tuning to these held-out sets? Argue for or against "FB2 = FB1's data + all verified corrections".

## Output
Start with one line `VERDICT: OK | CONCERNS | BLOCKING`, then a findings table (severity, file:line or entry, finding,
suggested fix), then short answers to the four questions.
