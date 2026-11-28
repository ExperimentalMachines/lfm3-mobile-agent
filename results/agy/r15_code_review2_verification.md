# agy code review 2 (2026-11-29, tonight's recovery/dedup/profile code): each finding checked

| Finding | Verified? | Action |
|---|---|---|
| Dedup clusters taps across instances with different goals (same position, different item) | **Yes** | Taps/long-presses now include the goal in the cluster key; other steps still collapse (round-1: 801 -> 613 rows at N=2, was 470) |
| Profiles (night/font/density) break the settings checkers | **No**: `settings_dark_theme`, `settings_multi_dark_timeout`, `settings_font_size` reset those values in their own setup, which runs after the profile; other templates keep them unchanged in the post-setup baseline | None |
| Scroll swipes centre -> screen edge, no duration | **Intended**: identical to AndroidWorld's executor (`actuation.py` scroll), so training and evaluation gestures match | None |
| Replay screen check (72x160, diff <= 5) can miss hidden-state drift | Possible (small toggles, focus) | Kept; continuations are only used when the exact checker verifies the final state, so a drifted replay cannot produce a wrong success row; noted as a limit |
| `to_exec` drops coordinates for `input_text` | **No**: our `input_text` has no coordinates (types into the focused field) | None |
| `rt.APPS` may differ from the pool's app list | **No**: both are `sorted(LABELS, key=str.lower)` (`run_pool.py:43`) | None |
| `positive(None, ...)` for teacher answers | Builds run without error on all answer templates | None |
