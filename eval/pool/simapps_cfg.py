"""Simulated-app names and ports (no task code here, so pool_env.py can import it). See simapps_base.py."""
EMU_HOST = "10.0.2.2"      # the host machine, as seen from the Android emulator
SIMAPPS = {                # key -> launcher label (what open_app uses), port, split
    "shop": {"label": "Cartwheel", "port": 18501, "split": "train"},
    "travel": {"label": "Wayfare", "port": 18502, "split": "train"},
    "food": {"label": "Forkful", "port": 18503, "split": "heldout_app"},
    "chat": {"label": "Huddle", "port": 18504, "split": "train"},      # messaging + meetings
    "dating": {"label": "Kindred", "port": 18505, "split": "train"},   # dating
}
# SIMAPPS_PORT_OFFSET (env): this runner uses its OWN servers at port + offset (one set per emulator on a host, so
# concurrent tasks never share an app's data; added 2026-11-29 after concurrent runs reset each other's servers).
# Start them with scripts/training/r15/simapps_up.sh <offset>. The host-wide lock in simapps_base still applies per port.
import os as _os  # noqa: E402
_OFF = int(_os.environ.get("SIMAPPS_PORT_OFFSET", "0") or 0)
for _v in SIMAPPS.values():
    _v["port"] += _OFF
SIM_LABELS = {v["label"]: k for k, v in SIMAPPS.items()}


def emu_url(app, path="/"):
    return f"http://{EMU_HOST}:{SIMAPPS[app]['port']}{path}"
