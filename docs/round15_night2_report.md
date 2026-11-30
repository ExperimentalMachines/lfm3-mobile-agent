# Round 15, night 2 report (2026-11-30, Asia/Manila)

Every number and decision below is logged, with times, in
[the preregistration](preregistrations/round-15-verified-own-rollouts.md) (entries from 2026-11-29 22:15 on).

## Bottom line

- **No model trained tonight beats Main.** Every fine-tune on our collected data (pool tasks or new apps; teacher or
  Main's own successes) and both RL runs on Main's own attempts scored at or below Main on apps it never saw, mostly
  by stopping too early.
- **The infrastructure for broad app coverage works:** 500 F-Droid apps outside AndroidWorld and our pool selected,
  684 tasks on 171 apps, a judge calibrated against exact checkers, ~1,100 episodes collected on 16 emulators.
- **Three measurement bugs were found and fixed** that had made earlier comparisons look worse or better than they were.

## Results (new held-out apps: MedTimer, Cavity, Forkful, Kayak/OSM; 69 tasks; all served the same way)

| Model | New rows | Teacher share | Solved (Main 11) | Only it / only Main | False "done" (Main 14) |
|---|---|---|---|---|---|
| R0: Main's own original rows only | 0 | 0 % | 9 | 2 / 4 | 12 |
| R0b: same, lr 2e-5 | 0 | 0 % | 8 | 0 / 3 | 13 |
| C: round 3 (pool rows) | 1,633 | 38 % | 8 | 2 / 5 | 13 |
| FD1: new-app rows, all sources | 733 | 66 % | **5** (p = 0.031) | 0 / 6 | 16 |
| FD1-own: Main's own new-app successes | 245 | 0 % | **4** (p = 0.016) | 0 / 7 | **27** |
| FD1-nodone: FD1-own without "done" rows | 163 | 0 % | 7 | 0 / 4 | 21 |
| RL1: outcome-reward RL on Main's own attempts (gentle) | 3,918 steps | 0 % | 10 | 0 / 1 | 19 |
| RL1b: the same, 5x stronger update | 3,918 steps | 0 % | **6** (p = 0.062) | 0 / 5 | 19 |

- **AndroidControl** (C): within noise of Main (0.315 vs 0.311 overall; premature "done" 5.5 % = Main).
- **AndroidWorld** (C): run invalid, emulator display froze (97 of 99 episodes one unchanged screen). FD1's run was
  stopped after 10 clean episodes once held-out 2 failed.

## What we learned

| Finding | Evidence | Consequence |
|---|---|---|
| Training on successes teaches stopping on unseen apps | FD1-own: false "done" 14 -> 27; without its "done" rows 21 | Removing "done" rows halves the damage but does not remove it |
| No LoRA fine-tune tonight beat Main on unseen apps | Best is R0 (no new data) at 9 vs 11; the rest 4-8 | At this scale, extra SFT costs more than it adds; the next lever is not another SFT mix |
| Teacher demonstrations hurt more than they help a 2B model | R0 9, C 8, FD1 5 as the teacher share rises | Teachers best used to find solvable tasks or as continuations, not as bulk demonstrations |
| Serving path matters | Main on the Mac (Metal) 13 vs Colab (CUDA) 11 on the same 69 tasks | Always compare against Main served the same way (`heldout2/main_cuda`) |
| AndroidWorld runs can fail silently | C's run: 0/116 with a frozen display; setup checks passed | `analysis/aw_screen_check.py` before any AndroidWorld number |
| Training/serving parity is fine | C's PyTorch weights vs its served file: both 70 % on its own rows, 88 % agreement | Not a cause |
| Inference-time guards were already tried | Rounds 5-14 (`docs/rounds.md`): loop guards, done check, stop-DPO, own-history RL gave no gain | Not repeated |

## What was built

- **App coverage:** `eval/pool/tasks_fdroid.py` (install per episode, app-data + whole-device diffs), tour
  (`fdroid_tour.py`), task proposals by Claude Haiku from first screens (`analysis/fdroid_propose.py`),
  `data/fdroid/tasks.json` (684 tasks, 171 apps).
- **Judge:** `analysis/fdroid_judge.py`, blinded (never sees the agent's claims); precision 0.967 / recall 0.906 on
  63 checker-labelled pool episodes. Runs as Haiku subagents (the Anthropic API key has no credit).
- **Collection so far:** ~1,100 episodes, 990+ judged; 218+ tasks on 135+ apps solved by someone; Main 23 %, MAI-UI
  50 %, Gemini Hydrogen 72 % on the episodes judged.
- **Checks:** whole-device side-effect diff in every episode, AndroidWorld screen-validity check, cross-host skip lists.

## Compute (14:20): everything is off

| Resource | State |
|---|---|
| Colab | no session; 41.05 units left |
| Azure (5 VMs) | deallocated, disks kept |
| EC2 pool host | stopped, volume kept; new public IP on restart (update `logs/r15_cloud.env`, the Azure tunnels and the security group) |
| Mac | pool emulators and the EC2 tunnel loop stopped; Main's local llama-server left up (idle) |

All rollouts were synced to the Mac before shutdown (app coverage: 1,349 episodes across 8 folders).

## Needs your decision

1. **Anthropic API credit**: the judge runs as Haiku subagents; with API credit it would run as a script at well
   under $1 per 1,000 episodes.
2. **Direction**: tonight's evidence says another SFT mix will not move Main. Options, in my order: (a) RL with
   negative signal on Main's own attempts (the judged failures are the signal SFT never uses), at a scale of thousands
   of verified episodes; (b) keep collecting Main's own attempts now (cheap) so (a) has data; (c) stop and keep Main.
3. **Azure**: `! az login` lets me deallocate the 5 idle Azure VMs.
4. **Gemini rows**: 40 of FD1's 733 rows came from Gemini Hydrogen (tagged); FD1 is not used.

## If you choose RL (option a): what it would take

| Item | Estimate |
|---|---|
| Tasks with learning signal | 44 pool task types where Main succeeds 15-85 % (exact checkers, instant reward); 91 more where it almost never succeeds give mostly zero-reward groups |
| Risk | the 44 are dominated by Settings, Chrome, Contacts, Clock: the apps where variant B memorized layouts. App-coverage tasks would widen this but need the judge for rewards (automatic only with API credit) |
| One iteration | 44 x 3 instances x 4 samples = 528 episodes (~95 min on 14 emulators) + ~15 min training + ~10 min convert/serve on an A100 |
| Budget | 50.75 Colab units = about 2-3 iterations on an A100 |
| Expected effect | small: round 14's semi-online RL "barely moved"; the most likely gain is fewer false "done" (the failures carry that signal), not new app skills |

Update 14:20: run on the existing data instead (no new collection): RL1 10/69, RL1b 6/69. RL on pool-app attempts
does not transfer to unseen apps either; stopped.

## The owner's goal, item by item (both nights)

| Asked for | Done | Evidence |
|---|---|---|
| More held-out apps than the original two | Yes: 5 apps + 4 websites held out (Catima, openScale, MedTimer, Cavity, Forkful; eBay, Kayak, OpenStreetMap, Vimeo); held-out 2 = 69 tasks. Also 171 F-Droid apps no adopted model trained on (Main 23 % judged) | `eval/pool/registry.py` splits; `results/round15/heldout2/` |
| Diverse apps beyond the training apps | Yes: 189 distinct apps in 6,354 episodes; simulated shopping (Cartwheel), flights + hotels (Wayfare), messaging + meetings (Huddle), dating (Kindred), food (Forkful, held out); real sites (amazon, booking.com, Google Flights, YouTube, Maps, ...); 684 tasks on 171 F-Droid apps | `data/fdroid/tasks.json`, `eval/pool/tasks_sim_*.py` |
| Diverse tasks, complex multi-step | Yes: 866 task types; median 13 steps, 90th percentile 25 | rollouts |
| Device sizes, layouts | Yes: 7 profiles (720x1600, dense, font 1.3, dark, small + dark, system dialogs); 2,790 episodes on a non-default profile | `eval/pool/device.py` PROFILES |
| Launchers, wallpapers | **No**: open_app works on any launcher, but launcher and wallpaper were never varied | gap |
| Literature | Yes | `results/round15/literature_generalization.md` |
| agy reviews of plan and implementation | Yes | `results/agy/r15_*`, `results/round15/review/agy_levers_2026-11-30.md` |
| Haiku sampling | Yes: row reviews and the blinded judge (precision 0.967, recall 0.906) | `results/round15/review/`, `results/fdroid/` |
| Online RL | Yes: RL1, RL1b (both at or below Main) | above |
| Shut off unused compute | Yes, everything off at 14:20 | above |
| A model that beats Main on held-out apps | **No**: 8 candidates, best 10 vs 11 | above |
| "Reduce the apps we already train on, if overfitting" | **Not tested**: every candidate continued Main (a LoRA on top); none retrained from the base model with less of the original apps | the one untested route: ~1,250 steps (~2.7 h on an A100, inside the 41 units left) |
