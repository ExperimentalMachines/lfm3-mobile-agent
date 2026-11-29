# Round 15 overnight report (2026-11-29, Asia/Manila)

Everything below is also logged, with times, in [the preregistration](preregistrations/round-15-verified-own-rollouts.md).

## What the data says

| Model | Held-out task types on pool apps (54) | Held-out apps Catima + openScale (30-31) | False "done" on gate A | AndroidControl task success / premature "done" (400 episodes) |
|---|---|---|---|---|
| Main | 0 | 47 % | 25 | 19.0 % / 5.5 % |
| Round 1 (801 rows, own successes x3) | 1 | 58 % | **39** | 20.5 % / 5.8 % |
| Variant A (284 corrective rows + replay) | **3** | 57 % | **24** | 20.5 % / **8.5 %** |
| Variant B (794 rows: all kinds incl. teacher demos) | **7** (p = 0.016) | 50 % | 29 | 20.3 % / 7.3 % |

- **Variant B is worse than Main on AndroidWorld** (seed 7: 13 vs 19 of 116; paired 0 wins / 6 losses, p = 0.031).
  In the lost Settings tasks it taps where toggles sit on our pool screens (Wi-Fi off -> Airplane mode toggle): memorized
  layouts from a narrow mix (80 % of rows from 4 stock apps, repeated goals).
- **Variant B (all row kinds) is the first candidate to move held-out task types**: 0 -> 7 of 54 (7 wins, 0 losses,
  p = 0.016), concentrated in 2 of 9 task types (24-hour time, archive a note); no held-out wording in its rows. It
  fails gate A only on false "done" (25 -> 29). AndroidControl stays within noise for every candidate.
- **Gate A failed for round 1 and variant A** on its +10-point rule; that rule sits on held-out task types where Main scores 0/54, so it
  barely moves.
- **Round 1 made the stopping bias worse** (false "done" 25 -> 39) while improving transfer to new apps. Cause in the
  data: 59 % of its rows were near-duplicates, every own-success ends in "done", repeated 3x.
- **Corrective data fixed that on our tasks** (39 -> 24) and kept the app gain, but **raised premature "done" on
  AndroidControl** (5.5 -> 8.5 %). The stop discipline we teach on pool screens does not transfer cleanly.
- **AndroidWorld seed 7** (Linux hosts, independent of decisions): Main **19/116**, round 1 **14/116**; on the 100
  tasks with identical goals in both runs 15 vs 14 (4 only Main, 3 only round 1; p = 1.0). No benchmark gain from round
  1; the tasks it lost include three Bluetooth tasks in Settings, a stock app the pool trains heavily.
  `results/androidworld_linux/paired_seed7_main_vs_r15r1.json`.

## What was built tonight

| Piece | Size | Status |
|---|---|---|
| Task registry | 146 templates (was 51) | `eval/pool/registry.py` |
| New pool task types | 20 (deep lists, pre-filled text to replace, cross-app, answers) | validated live |
| New offline apps | AnkiDroid, Simple Time Tracker (train); MedTimer, Cavity (held-out); 20 tasks | validated (250 cases); not yet baked into the emulator snapshot |
| Simulated apps (ours) | Cartwheel shopping, Wayfare flights + hotels (train), Forkful food (held-out); 30 tasks with Terms/consent flows | validated; servers run on pool hosts |
| Web tasks on real sites | 24 tasks: 20 train (Amazon, Booking.com, Google Flights, YouTube, Wikipedia, Google Maps, GitHub, IMDb, DuckDuckGo, BBC), 4 held-out (Kayak, OpenStreetMap); dropped Stack Overflow, Vimeo (Cloudflare: emulator clock a day behind), eBay (blocked) | validated 3/3 each |
| Device profiles | small screen, larger display size, large font, dark, permission pop-ups | per instance |
| Data pipeline | de-duplication, recovery and premature-done continuations, cycle/no-op filters, Haiku intent rewrite + reviews | `data/round15_rows.py` |

## What I recommend next

1. **Scripted expert demonstrations for our simulated apps.** The teacher solves only 3 of 18 simulated-app tasks
   (they are 12-55 steps), so teacher collection there is wasteful. The apps are ours: a script can find each element
   through Chrome's DevTools, tap through the real UI, and the exact checker verifies; unlimited, exact, diverse.
2. **Fix the stop signal at its source.** Continuation rows end in the teacher's "done"; balance them with rows where
   the right action on a done-looking screen is to continue (AndroidControl premature "done" is the guard metric).
3. **A held-out set with headroom.** The current held-out task types are at Main's floor; use the new held-out apps
   (MedTimer, Cavity, Forkful) and held-out websites, so a gain can show.
4. **Round 3 mix:** de-duplicated, at most ~35 % from the 4 stock apps, new apps/sites/simulated apps, device profiles,
   continuations at 25-35 % of the total (literature, `results/round15/literature_generalization.md`).
5. Deferred on purpose: tool use (agy risk review), pinch-zoom; action space v5 (double_tap, drag, swipe from a point,
   clear_text) needs the phone app's executor first.

## Needs you

- **Emulator clock:** the pool snapshot's clock runs about a day behind, which trips Cloudflare on some sites; resync the clock after each reset (planned fix).

- **Azure CLI login expired** (`! az login`): VMs cannot be deallocated until then (they stay busy instead).
- **AWS quota requests pending** (us-west-2): SageMaker 1x ml.g6.2xlarge training, EC2 8 vCPU G-family.
- **Finding in an older harness:** `scripts/androidworld/local_sealed_aw_e.sh` cold-boots without rebuilding per-task
  reset snapshots, so those runs may have had no per-task reset.
