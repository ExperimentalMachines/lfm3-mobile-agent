# Candidate apps: trial on a live emulator

Run on 2026-11-29 (06:07 PST) on `emulator-5572` (read-only `ma-pool` instance). Shortlist: [candidate_apps.md](candidate_apps.md).

| Device | Value |
|---|---|
| Image | Android 13 (API 33), google_apis, `arm64-v8a`, root via `su 0` |
| Screen | 1080x2400, 420 dpi |
| Clock | UTC, device date 2026-11-28 (the snapshot clock) |

Method for each app:
1. Download the APK from the official F-Droid repo into `data/pool_apks_r2/` (gitignored). Each sha256 matched the F-Droid `index-v2.json` entry.
2. `adb install`, then launch through the resolved launcher activity.
3. Walk the first-run screens with screenshots and uiautomator dumps.
4. Create one item through the UI and read it back with `sqlite3` as root.

All four apps were uninstalled afterwards, and `/sdcard/AnkiDroid` was removed.

## Verdict

| App | Go / no-go |
|---|---|
| AnkiDroid | **Go, with conditions.** Read state through the content provider, or from a copy, or after force-stop. Never open the live file. Seed data through the provider. |
| Simple Time Tracker | **Go.** No first-run screens. Plain Room tables that can be read while the app runs. |
| MedTimer | **Go.** The intro and two warning cards can be skipped with 3 prefs plus `pm grant`. Plain Room tables. |
| Cavity | **Go.** No first-run screens. Plain Room tables. Each bottle chains region, wine, bottle, grape and history rows. |

## AnkiDroid (`com.ichi2.anki`)

| Item | Finding |
|---|---|
| APK version + sha256 | 2.25.3 (versionCode 225033003, arm64-v8a build). `55410a07397a0e15e7096e61dde41ca03ab88ebf38754cff0cdf00ad91b7b258`. https://f-droid.org/repo/com.ichi2.anki_225033003.apk |
| Install ok | Yes. Launcher activity: `com.ichi2.anki/.IntentHandler`, which opens `.DeckPicker` |
| First-run steps | 1) "Study less / Remember more" intro with **Get started** and **Sync from AnkiWeb**. 2) "AnkiDroid needs some permissions": an **All files access** switch; Continue stays disabled until it is granted. No notification prompt appeared, and none came back on relaunch |
| How to automate them | Verified after `pm clear`: (a) `appops set --uid com.ichi2.anki MANAGE_EXTERNAL_STORAGE allow`. (b) As root, write `shared_prefs/com.ichi2.anki_preferences.xml` with `<boolean name="IntroductionSlidesShown" value="true"/>`, then chown it to the app uid. (c) Launch. The app goes straight to DeckPicker ("Collection is empty"). Note that `pm clear` resets the appop, so (a) must come after it |
| DB path | `/storage/emulated/0/AnkiDroid/collection.anki2` (the `deckPath` pref; FUSE storage). WAL mode with **exclusive locking**: there is no `-shm` file while the app runs |
| Key tables | `decks(id, name)`: sub-decks are joined by `0x1f`, e.g. `Spanish\x1fVerbs`. `notes(id, mid, tags, flds, sfld)`: `flds` is `0x1f`-separated (`hablar\x1fto speak`) and `tags` is space-padded (` verbs `). `cards(nid, did, ord, queue, type, due, ivl, flags)`. `notetypes(id, name)`. `deck_config` (options in protobuf). The trial note created exactly one `notes` row and one `cards` row with `did` = the Verbs deck |
| Content provider | `content query --uri content://com.ichi2.anki.flashcards/{decks,notes,models}` works from the plain `adb shell`. `decks` returns each deck's options as JSON (`new.perDay` and so on). `content insert` of a deck and a note, and `content update` of a card's `deck_id`, all worked, so the provider is a usable seeding route |
| Blocker 1: live file | **Do not open the live collection with `sqlite3` while AnkiDroid runs.** In the trial, one root read of the live file succeeded. After it the `-wal` file was gone, and every later app write failed with `BackendDbException ... disk I/O error` (extended code 778) until a force-stop. A second read attempt got `database is locked`. Safe options, all verified: force-stop and then read; `cp collection.anki2*` to `/data/local/tmp` and read the copy; or use the provider |
| Blocker 2: collation | **The `unicase` collation is missing from the device's `sqlite3` (3.32.2).** `select * from tags` fails ("no query solution"). `count(*)` on `decks`, `ORDER BY name`, and `name='X'` all fail ("no such collation sequence"). `name COLLATE BINARY = 'X'` works. Read tags from `notes.tags` |
| Blocker 3: writes | **`INSERT` into `decks`, `notetypes` or `tags` fails** for the same collation reason. `UPDATE` on `notes` and `cards` works. Seed through the provider, or build the collection on the Mac with Python's `create_collation('unicase', ...)` and push it |
| Task ideas (exact checks) | 1) Create deck `Spanish::Verbs` and add a Basic note `hablar`/`to speak` in it: `decks.name COLLATE BINARY='Spanish'\|\|char(31)\|\|'Verbs'`, `notes.flds`, and `cards.did` = that deck. 2) Tag every note in the seeded deck `Biology` with `exam`: `' exam '` appears in `notes.tags` for exactly those notes. 3) Suspend the card whose front is `mitochondria`: `cards.queue=-1` for that card only. 4) Move all cards of seeded deck `Inbox` into `Biology` (`cards.did`), or flag a card red (`cards.flags&7=1`). Alternative: set `Biology`'s new cards/day to 5, checked through the provider's options JSON (`new.perDay=5`); presets are shared between decks, so the seed must give `Biology` its own preset |

## Simple Time Tracker (`com.razeeman.util.simpletimetracker`)

| Item | Finding |
|---|---|
| APK version + sha256 | 1.61 (versionCode 153, no native code). `48aa2573f7e1784d1cd8573c349d13065f3b6bc3d37d332782cafc969c21fa8e`. https://f-droid.org/repo/com.razeeman.util.simpletimetracker_153.apk |
| Install ok | Yes. Launcher activity: `com.razeeman.util.simpletimetracker/com.example.util.simpletimetracker.ui.MainActivity` (the class namespace differs from the package) |
| First-run steps | None. The app opens on the Timers tab with a hint card and the tiles Pomodoro / Add / Default. Starting a timer did not ask for notification permission |
| How to automate them | Nothing is required. To be safe, `pm grant ... POST_NOTIFICATIONS`. Settings live in `shared_prefs/prefs_simple_time_tracker.xml` and keys are written only when changed, so a missing key means the default |
| DB path | `/data/data/com.razeeman.util.simpletimetracker/databases/simpleTimeTrackerDB`. Room in WAL mode with normal locking; it can be read while the app runs, as with the current pool apps |
| Key tables | `recordTypes(id, name, color, icon, hidden, note)`. `categories(id, name)`. `recordTypeCategory(record_type_id, category_id)`. `records(type_id, time_started, time_ended, comment)` in epoch ms. `runningRecords(id, time_started, comment)`. `recordTags`, `recordToRecordTag`, `recordTypeGoals(owner_id, owner_type, range, type, goalType, value, days_of_week)`. The trial created activity `Reading` in a new category `Leisure` (one row in each table plus the link row), a timed record, and a manual 30-min record with comment `chapter 3` |
| Blockers | None for state. Two caveats. (1) **Times keep seconds**: the manual record's start and end kept the seconds of "now" (27 s and 42 s), so check times at minute resolution (±1 min). Device time is UTC. (2) **While a timer runs, `uiautomator dump` fails** with "could not get idle state", because the running card ticks every second. This matters only to setup scripts that use dumps; the agent works from screenshots |
| Task ideas (exact checks) | 1) Create activity `Reading` in a new category `Leisure`: a `recordTypes` row, a `categories` row, and the `recordTypeCategory` link. 2) Add a manual `Work` record yesterday 09:00–11:30 with comment `report`: a `records` row for that `type_id`, with start and end matching at the minute and `comment='report'`. 3) Set a daily 2 h goal on `Exercise`: a `recordTypeGoals` row with `owner_id` = Exercise and `value=7200` (verify the `range`/`type` enum values with one UI run). 4) Archive the seeded activity `Gaming` (`recordTypes.hidden=1`), or start tracking `Reading` (a `runningRecords` row whose id is Reading's) |

## MedTimer (`com.futsch1.medtimer`)

| Item | Finding |
|---|---|
| APK version + sha256 | 1.26.5 (versionCode 192, universal). `236fd1e8370bfea66443b0e07b0035677538d4c7a222f9f66eb7e951bd663dc3`. https://f-droid.org/repo/com.futsch1.medtimer_192.apk |
| Install ok | Yes. Launcher activity: `com.futsch1.medtimer/.MainActivity`, which shows `.MedTimerAppIntro` on first run |
| First-run steps | 1) Intro slides ("Welcome to MedTimer!", "Set up your first reminder", "Overview", …) with SKIP and NEXT. 2) NEXT on the first slide opens the system **notification permission** dialog; the intro stays there until it is granted. 3) The Overview then shows two cards: "Battery optimization is enabled" (OK) and "Exact reminders are disabled" (Enable / OK) |
| How to automate them | Verified after `pm clear`: (a) `pm grant com.futsch1.medtimer android.permission.POST_NOTIFICATIONS`. (b) As root, write `shared_prefs/com.futsch1.medtimer_preferences.xml` with the booleans `intro_shown`, `battery_warning_dismissed` and `exact_reminders_warning_shown` all `true`. (c) chown the file to the app uid and `chcon` it to the label of `/data/data/com.futsch1.medtimer`. (d) Launch. The app goes straight to a clean Overview. `restorecon` gives a plain `s0` label without the app's categories, so `chcon` to the directory's label is the safer step |
| DB path | `/data/data/com.futsch1.medtimer/databases/medTimer`. Room in WAL mode; it can be read while the app runs |
| Key tables | `Medicine(medicineId, medicineName, amount REAL, unit, refillSizes JSON, notes, expirationDate, …)`. `Reminder(reminderId, medicineRelId, timeInMinutes, amount TEXT, days JSON, consecutiveDays, pauseDays, active, …)`. `ReminderEvent`, `Tag`, `MedicineToTag`. The trial created `Ibuprofen` with stock `20` (`amount=20.0`) and an 08:30 reminder for 1 (`timeInMinutes=510`, `amount='1'`) |
| Blockers | None for state. Caveats: (1) **`days` is a Mon..Sun JSON list of active flags, and a new daily reminder stores all `false`.** Unchecking Sunday gave `[true,true,true,true,true,true,false]`, so a checker must treat all-false and all-true as "every day". (2) The UI is Compose, so the dumps have no resource-ids (texts are present); this does not matter for screenshot agents. (3) Events (`ReminderEvent`) appear only when a reminder fires, so "mark as taken" tasks need seeded events |
| Task ideas (exact checks) | 1) Add medicine `Ibuprofen` with 20 in stock: a `Medicine` row with `amount=20`. 2) Add an 08:30 reminder for 1 pill: `timeInMinutes=510`, `amount='1'`, linked by `medicineRelId`. 3) Limit the seeded reminder to Mon–Fri: `days='[true,true,true,true,true,false,false]'`. 4) Make it cyclic, 21 days on and 7 off: `consecutiveDays=21`, `pauseDays=7` (columns seen, UI path not yet run). Alternative: set a refill size of 30 (`refillSizes`; encoding to confirm) |

## Cavity (`com.louis.app.cavity`)

| Item | Finding |
|---|---|
| APK version + sha256 | 1.11.1 (versionCode 43, universal). `a28683eac7747bde81a36186842c45a9f59c203cd3dd6370d03f40ebef2ae05b`. https://f-droid.org/repo/com.louis.app.cavity_43.apk |
| Install ok | Yes. Launcher activity: `com.louis.app.cavity/.ui.ActivityMain` |
| First-run steps | None. The app opens on "Add a wine to start managing your stock" with ADD WINE and a FAB. No account prompt, and nothing new on relaunch |
| How to automate them | Nothing is required. The account sign-in is only in the drawer (cloud backup) and is optional |
| DB path | `/data/data/com.louis.app.cavity/databases/cavity.db`. Room in WAL mode; it can be read while the app runs |
| Key tables | `county(id, name, pref_order)`. `wine(id, name, naming, color, cuvee, is_organic, county_id, hidden)`: `naming` is the appellation and `color` is a text enum (`RED`). `bottle(id, wine_id, vintage, apogee, price, currency, bottle_size, buy_date, consumed, storage_location, …)`. `grape(id, name)`. `q_grape(bottle_id, grape_id, percentage)`. `history_entry(date, bottle_id, type, comment)`. Also `friend`, `friend_history_entry_xref`, `tasting`, `tag`, `tag_bottle_xref`, `review`, `f_review`. The trial created region `Bordeaux` → red wine `Les Fiefs` (Pauillac) → a 2018 bottle at 25 € (`bottle_size='NORMAL'` = 75 cl, apogee 2031) with Merlot at 100 %, plus one `history_entry` (`type=1`) |
| Blockers | None for state. Caveats: (1) **Appellation is required**; the wine form rejects an empty one ("Required field."). (2) The grape list starts empty, so tasks must create grapes or the seed must add them. (3) Some a11y labels are wrong (the grape and review add buttons are labelled "Add region"), which does not matter for screenshots. (4) Adding a bottle is a 4-step pager (dates/price → grapes → reviews → other info), and the apogee picker keeps its own value when the vintage changes |
| Task ideas (exact checks) | 1) Add red wine `Les Fiefs` (appellation `Pauillac`) in a new region `Bordeaux`: a `county` row, plus a `wine` row with `color='RED'` and that `county_id`. 2) Add a 2018 bottle of the seeded wine at 25, 75 cl: a `bottle` row with `vintage=2018`, `price=25.0`, `bottle_size='NORMAL'`. 3) That bottle with 60 % Merlot and 40 % Cabernet Sauvignon: two `q_grape` rows (60/40) linked to those `grape` names. 4) Give the seeded 2015 bottle to friend `Alice`: `bottle.consumed=1` plus a `history_entry` linked to `Alice` through `friend_history_entry_xref` (this UI path was not run; confirm the `type` value). Alternative: set the apogee of a seeded bottle to 2030 (`bottle.apogee=2030`) |

## Setup summary for a pool script

| App | Setup steps (after install) |
|---|---|
| AnkiDroid | `appops set --uid com.ichi2.anki MANAGE_EXTERNAL_STORAGE allow`; write the pref `IntroductionSlidesShown=true`; seed with `content insert` to `content://com.ichi2.anki.flashcards/{decks,notes}`; check by provider, or by force-stop plus `sqlite3 ... COLLATE BINARY` |
| Simple Time Tracker | `pm grant POST_NOTIFICATIONS` (optional); seed with `app_db_write` |
| MedTimer | `pm grant POST_NOTIFICATIONS`; write the 3 prefs above; seed with `app_db_write` |
| Cavity | Nothing; seed with `app_db_write` |

Snapshot note: these installs vanish when the read-only instance is relaunched. For pool use, the apps and their first-run prefs need to be baked into `pool_base` (see `eval/pool/setup_pool_avd.py`).
