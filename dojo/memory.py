"""What dojo has already said, so it does not repeat itself, plus the on/off
switch and muted rules. One small JSON file per user."""
from __future__ import annotations

import json
import os
import tempfile
import time

KEEP_SECONDS = 14 * 24 * 3600
GAP_SECONDS = 90
LAST_KEY = "_last"


def state_dir():
    override = os.environ.get("DOJO_STATE_DIR")
    if override:
        return override
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_STATE_HOME") or os.path.join(
            os.path.expanduser("~"), ".local", "state")
    return os.path.join(base, "dojo")


def _path():
    return os.path.join(state_dir(), "state.json")


def load():
    try:
        with open(_path(), encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            data.setdefault("off", False)
            data.setdefault("muted", [])
            data.setdefault("seen", {})
            return data
    except (OSError, ValueError):
        pass
    return {"off": False, "muted": [], "seen": {}}


def save(data):
    folder = state_dir()
    try:
        os.makedirs(folder, exist_ok=True)
        handle, temp = tempfile.mkstemp(dir=folder, prefix=".state-")
        with os.fdopen(handle, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        os.replace(temp, _path())
    except OSError:
        pass


def choose(data, repo, tips, now=None):
    """Pick the one tip to show now, or None.

    A tip is shown once when its situation appears, then stays quiet for its
    cooldown. When the situation goes away it is forgotten, so it speaks again
    straight away if the same thing happens later. Returns (tip, changed).
    """
    now = time.time() if now is None else now
    seen = data["seen"].get(repo, {})
    active = {tip.key for tip in tips}
    kept = {key: when for key, when in seen.items() if key in active}
    changed = len(kept) != len([key for key in seen if key != LAST_KEY])

    # Non-urgent tips also keep a gap between each other, so a repository with
    # several things to say does not say them on consecutive prompts.
    last_any = seen.get(LAST_KEY)
    if last_any is not None:
        kept[LAST_KEY] = last_any
    breathing = last_any is not None and now - last_any < GAP_SECONDS

    chosen = None
    for tip in tips:
        if breathing and not tip.urgent:
            continue
        shown_at = kept.get(tip.key)
        if shown_at is None or now - shown_at >= tip.cooldown:
            chosen = tip
            break
    if chosen:
        kept[chosen.key] = now
        kept[LAST_KEY] = now
        changed = True
    elif not active and LAST_KEY in kept and now - kept[LAST_KEY] >= GAP_SECONDS:
        del kept[LAST_KEY]
        changed = True
    if changed:
        if kept:
            data["seen"][repo] = kept
        else:
            data["seen"].pop(repo, None)
        for name in list(data["seen"]):
            entries = data["seen"][name]
            if all(now - when > KEEP_SECONDS for when in entries.values()):
                del data["seen"][name]
    return chosen, changed
