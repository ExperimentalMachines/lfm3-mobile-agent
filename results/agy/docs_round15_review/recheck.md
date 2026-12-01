VERDICT: needs changes — The edits fixed most of the structure, jargon, and consistency issues, but one numerical mismatch (#3) remains unfixed, three items (#5, #6, #10) are only partly fixed, item #4 was outside the provided excerpt, and a few small factual/clarity slips remain.

| previous # | fixed? (yes/partly/no) | remaining issue, if any |
|---|---|---|
| 1 | yes | — |
| 2 | yes | — |
| 3 | no | Still says `Main 149 of 161, FB3 100 of 126` without explaining why the denominators differ from the `124 + 40 = 164` and `87 + 40 = 127` step-limit totals above. |
| 4 | no | The "All rounds" table earlier in `docs/rounds.md` was not included in the revised excerpt, so this fix cannot be verified here. |
| 5 | partly | `R0`, `C`, `FD1`, `RL1`, `FB1–FB3`, and `FB2` are defined, but `R0b`, `RL1b`, `round 1, variants A, B`, and `AndroidWorld` are still unexplained, and `FB1` still says `9 % new, more varied practice rows` ("rows" instead of examples). |
| 6 | partly | `219` total, `15 vs 15 of 80`, and `60 vs 46 of 219` are fixed, but `round 1: 39 vs 25 (pool test)` and `R0: 9 vs 11` still omit the task-count denominator (`of N`). |
| 7 | yes | — |
| 8 | yes | — |
| 9 | yes | — |
| 10 | partly | `intents` was replaced with `step-by-step notes` and `16 times` was clarified, but the table still does not say which model(s) the 60 sampled runs came from. |
| 11 | yes | — |
| 12 | yes | — |
| 13 | yes | — |
| 14 | yes | — |
| 15 | yes | — |

| # | file / section | problem | exact current text (short quote) | suggested rewrite |
|---|---|---|---|---|
| 1 | `README.md` / What we tried after the main model | inaccurate / unclear | `on 283 new open-source apps as well as stock ones, with every attempt checked.` | `on stock apps with exact checkers and 283 new open-source apps (graded by an AI judge where no checker existed).` |
| 2 | `docs/rounds.md` / Candidates and results | unexplained jargon | `round 1: 39 vs 25 (pool test)` | `round 1: 39 vs 25 of <N> (practice-pool test)` |
| 3 | `docs/evaluation.md` / Round 15 app tests | inconsistent with `docs/rounds.md` | `**How a run works:** the Mac's 3 emulators, llama.cpp on Metal, Q8_0 model files` | `**How a run works:** early runs used a Colab GPU; later runs used the Mac's 3 emulators with llama.cpp on Metal and 8-bit quantized (Q8_0) model files` |
| 4 | `docs/round15_fb3_report.md` / Failure map | unclear unit | `4 of 60 typing steps ("Expires" -> "Expir"); not addressed` | `4 of the 60 sampled runs had dropped characters while typing ("Expires" -> "Expir"); not addressed` (or state the true typing-step count if not 60) |
| 5 | `docs/round15_fb3_report.md` / Failure map | unclear count | `A/B (Main, insert vs replace, 120 fresh tasks) stopped at 42 / 240 episodes: **no result**.` | `A/B (Main, insert vs replace on 120 fresh tasks = 240 paired episodes) stopped at 42 of 240: **no result**.` |
| 6 | `eval/pool/README.md` / Running & Typing setting | unexplained jargon | `The adb device:` and `like AndroidWorld and the phone app.` | `Android emulator control (via adb):` and `like the AndroidWorld benchmark and the on-device helper app.` |
