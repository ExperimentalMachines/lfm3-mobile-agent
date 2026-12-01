VERDICT: readable — All of the previous numerical mismatches, missing denominators, and unexplained terms are resolved, and the text contains no new confusing problems.

| item | fixed? | note |
|---|---|---|
| Previous #3 | yes | [docs/round15_fb3_report.md](file:///Users/alpha/lfm3-android/docs/round15_fb3_report.md) now notes that 3 of Main's and 1 of FB3's solved step-limit runs are excluded, matching `164 − 3 = 161` and `127 − 1 = 126`. |
| Previous #4 | yes | Not in the pasted excerpt, but verified in [docs/rounds.md](file:///Users/alpha/lfm3-android/docs/rounds.md#L62): the Round 15 row now states `none; tested on held-out apps (below)` and `more than Main for every candidate (FB3: 73 vs 44 of 219)`. |
| Previous #5 | yes | `R0b`, `RL1b`, `round 1, variants A and B`, and `AndroidWorld` are now defined in `Candidates and results`, and FB1 now says `examples` instead of `rows`. |
| Previous #6 | yes | `R0: 9 vs 11 of 69` and `round 1: 39 vs 25 of 85 (practice-pool test)` now include denominators. |
| Previous #10 | yes | The sample breakdown `(32 Main, 28 FB3)` and `60 sampled runs of both models` now identify which models were sampled. |
| New #1 | yes | [README.md](file:///Users/alpha/lfm3-android/README.md) now distinguishes `stock apps with exact checkers` from `283 new open-source apps graded by an AI judge where no checker exists`. |
| New #2 | yes | [docs/rounds.md](file:///Users/alpha/lfm3-android/docs/rounds.md) now says `39 vs 25 of 85 (practice-pool test)`. |
| New #3 | yes | [docs/evaluation.md](file:///Users/alpha/lfm3-android/docs/evaluation.md) now matches `docs/rounds.md` by distinguishing early Colab GPU runs from later Mac Metal runs and spelling out `8-bit (Q8_0)`. |
| New #4 | partly | `In 4 of the same 60 typing steps` ties back to the row above, though that row says `60 sampled runs` rather than `60 typing steps` (leaving unstated whether all 60 runs had a typing step). |
| New #5 | yes | [docs/round15_fb3_report.md](file:///Users/alpha/lfm3-android/docs/round15_fb3_report.md) now explains `120 fresh tasks, so 240 runs` and `42 of 240 runs`. |
| New #6 | partly | [eval/pool/README.md](file:///Users/alpha/lfm3-android/eval/pool/README.md) now explains `adb (Android's debug bridge)` and `the AndroidWorld benchmark`, but still writes `the phone app` instead of `the on-device helper app` (which sounds like the stock Phone app right after listing stock apps). |

No new problems found that would confuse a reader.
