"""All pool task templates in one place (round 15 overnight): the original pool (tasks.py, incl. new task types added
there) plus the separate modules for new offline apps, websites and simulated apps, which are merged in only if they
import cleanly. Their SPEC entries are merged into tasks.SPEC so the exact-change layer (full_check) applies to them.
Runners and the row builder import TEMPLATES / BY_NAME from here."""
import importlib
import sys

import tasks

TEMPLATES = list(tasks.TEMPLATES)
LOADED = ["tasks"]
for mod, tlist, spec in [("tasks_apps2", "APPS2_TEMPLATES", "APPS2_SPEC"), ("tasks_apps3", "APPS3_TEMPLATES", "APPS3_SPEC"),
                         ("tasks_web", "WEB_TEMPLATES", "WEB_SPEC"),
                         ("tasks_sim_shop", "SHOP_TEMPLATES", None), ("tasks_sim_travel", "TRAVEL_TEMPLATES", None),
                         ("tasks_sim_food", "FOOD_TEMPLATES", None), ("tasks_sim_chat", "CHAT_TEMPLATES", None),
                         ("tasks_sim_dating", "DATING_TEMPLATES", None), ("tasks_fdroid", "FDROID_TEMPLATES", None)]:
    try:
        m = importlib.import_module(mod)
    except ModuleNotFoundError:
        continue
    except Exception as e:  # a broken module must not take the pool down; it is reported and skipped
        print(f"registry: skipped {mod}: {type(e).__name__}: {e}", file=sys.stderr)
        continue
    new = [t if not isinstance(t, type) else t() for t in getattr(m, tlist, [])]
    TEMPLATES += new
    if spec and hasattr(m, spec):
        tasks.SPEC.update(getattr(m, spec))
    for t in new:  # simulated-app / web tasks touch no device state unless they say so
        tasks.SPEC.setdefault(t.name, (set(), None))
    LOADED.append(mod)
names = [t.name for t in TEMPLATES]
assert len(names) == len(set(names)), f"duplicate template names: {sorted(n for n in names if names.count(n) > 1)}"
BY_NAME = {t.name: t for t in TEMPLATES}
