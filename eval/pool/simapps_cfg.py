"""Simulated-app names and ports (no task code here, so pool_env.py can import it). See simapps_base.py."""
EMU_HOST = "10.0.2.2"      # the host machine, as seen from the Android emulator
SIMAPPS = {                # key -> launcher label (what open_app uses), port, split
    "shop": {"label": "Cartwheel", "port": 18501, "split": "train"},
    "travel": {"label": "Wayfare", "port": 18502, "split": "train"},
    "food": {"label": "Forkful", "port": 18503, "split": "heldout_app"},
}
SIM_LABELS = {v["label"]: k for k, v in SIMAPPS.items()}


def emu_url(app, path="/"):
    return f"http://{EMU_HOST}:{SIMAPPS[app]['port']}{path}"
