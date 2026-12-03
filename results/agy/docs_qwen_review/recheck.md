VERDICT: needs changes — Findings 1, 2, 4, 7 and the `FB3` identification in Finding 3 are fixed with no major new problems, but `README.md` still claims all 14 candidates were trained from the new data (the unfixed half of Finding 3).

| previous # | fixed? | note |
|---|---|---|
| 1 | Yes | The bullet under `Results` explains that a few runs hit the step limit while still passing, reconciling `124 / 150` (`Results`) with `120 / 148` (`How the outcomes moved`). |
| 2 | Yes | `README.md` now says `none met the bar to replace Main on apps it had never seen`, removing the contradiction with `FB1` and `FB3` solving more unseen tasks than Main. |
| 3 | Partially | `FB3` is now named (`Main and that model (FB3)`), and the 15th run (`Qwen`) is separated, but `README.md` still says `Fourteen candidates were trained from that data`, which conflicts with `R0` and `R0b` being no-new-data controls in `docs/rounds.md`. |
| 4 | Yes | `docs/rounds.md` now says `kept untouched until FB3 (then also used for Qwen), reported separately`. |
| 7 | Yes | Added a `Terms` table defining all four test sets, grading methods, `False "done"`, and `FB1`/`FB3`, and clarified the earlier Qwen comparison on AndroidControl/AndroidWorld (`16 vs 15 of 116`). |

No new problems found that would really confuse a reader.
