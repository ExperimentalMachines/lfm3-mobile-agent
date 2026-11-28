# Round 15 cross-check (agy, gemini-3.8-flash-high, 2026-11-29): each finding verified against the code

Brief: `PROMPT_r15_crosscheck.md` (+ the code bundled inline). Answer: `r15_crosscheck.md` (cut off by agy's quota after
the findings table). Verdict text overstated the impact; the table below is what holds.

| Finding | Verified? | Action |
|---|---|---|
| `run_recovery.py`: params compare includes keys `setup()` adds (people, who, truth, t0) | **Yes**: 10 jobs skipped as "params differ" | Compare only the generated keys; workers restarted |
| Replayed steps have no image/text, so the row builder would drop recovery episodes | **Yes** (builder had no recovery path yet) | `data/round15_rows.py`: recovery rows = steps after the mistake; tested: round-1 counts unchanged + 74 recovery rows |
| `run_recovery.py` screen match keeps the status bar (builder crops it) | **Yes** | Crop the top 4 %, as the builder does |
| `chrome_urls` stops at the first non-empty history, before the new URL is committed | **Yes** | Poll until the task's own URL appears (or 20 s); tested with a fake device |
| Calculator checks read only the last number ("570 is 15 times 38" fails) | **Yes** | `answer_has`: the wanted number appears and every other number is an operand; 11/11 cases |
| `HabitCheck` uses UTC midnight; local-midnight writes would fail | **Not in our setup**: every emulator runs UTC; the 3 recorded failures were real mistakes | Keep in mind for other time zones |
| `HabitCheck` "wrong" scans all history | **No effect**: no seeded repetitions | None |
| `input_text` always presses Enter | **Intended**: matches AndroidWorld's `input_text` (`android_world/env/actuation.py:105`) | None |
| Fork rows matched by image diff only | **No**: forks need the same action prefix from the same seeded start | None |
| Back step after a dropped detour keeps the detour in its history | **Intended**: that row is a recovery ("go back after a wrong turn") | None |
| `resolve_label("Google")` returns None | **No**: exact label match runs first | None |
| `device.py` log dir may not exist | Yes (low) | `os.makedirs("logs")` |
| `DeviceName` has no setup | **No effect**: default name (`sdk_gphone64_*`) is not in the target list | None |
| Contacts last-10-digit phone check passes an appended number | **Covered**: the exact layer has that near-miss (`tasks.py`, "new number appended to the old") | None |
| `validate.py` uses scripted (not UI) positives | Yes (known) | Real successes are audited by reviewers; UI positives are a possible addition |
