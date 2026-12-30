"""Project settings: a flat `.dojo.toml` in the repo, overridden by `git config dojo.*`.

Everything read here ends up inside commands we suggest to a beginner, and the
file can arrive with any branch they check out. So every value is validated,
and anything that does not look like a plain name or URL is dropped.
"""
from __future__ import annotations

import os
import re

FILE_NAME = ".dojo.toml"

SAFE_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$")
SAFE_URL = re.compile(r"^(https://|ssh://|git@)[A-Za-z0-9][A-Za-z0-9._:/@~-]{1,200}$")


class Config:
    def __init__(self):
        self.default_branch = None    # "main", "master", ...
        self.base_remote = None       # remote that holds the real project
        self.upstream_url = None      # URL of the real project
        self.update_style = None      # "rebase" | "merge"
        self.subject_max = 72         # longest commit subject line
        self.behind_warn = 20         # commits behind before we speak up
        self.stale_days = 5           # days without a fetch before we speak up
        self.protect_default = None   # True: never work on the default branch
        self.mute = []                # rule names switched off for this project
        self.from_file = False        # a .dojo.toml was found

    def set(self, key, value):
        key = key.lower().replace("-", "").replace("_", "")
        if key in ("defaultbranch", "baseremote"):
            if isinstance(value, str) and SAFE_REF.match(value) and ".." not in value:
                setattr(self, "default_branch" if key == "defaultbranch" else "base_remote", value)
        elif key == "upstreamurl":
            if isinstance(value, str) and SAFE_URL.match(value):
                self.upstream_url = value
        elif key == "updatestyle":
            if value in ("rebase", "merge"):
                self.update_style = value
        elif key in ("subjectmax", "behindwarn", "staledays"):
            number = _to_int(value)
            if number is not None and 1 <= number <= 10000:
                name = {"subjectmax": "subject_max", "behindwarn": "behind_warn",
                        "staledays": "stale_days"}[key]
                setattr(self, name, number)
        elif key == "protectdefault":
            flag = _to_bool(value)
            if flag is not None:
                self.protect_default = flag
        elif key == "mute":
            items = value if isinstance(value, list) else str(value).replace(",", " ").split()
            self.mute = [i for i in items if isinstance(i, str) and SAFE_REF.match(i)]


def _to_int(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def _to_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        low = value.strip().lower()
        if low in ("true", "yes", "on", "1"):
            return True
        if low in ("false", "no", "off", "0"):
            return False
    return None


def _strip_comment(line):
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#":
            return line[:i]
    return line


def _parse_value(raw):
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
        return raw[1:-1]
    if raw.startswith("[") and raw.endswith("]"):
        items = [_parse_value(part) for part in raw[1:-1].split(",") if part.strip()]
        return [i for i in items if isinstance(i, str)]
    if raw in ("true", "false"):
        return raw == "true"
    if raw.lstrip("-").isdigit():
        return int(raw)
    return raw


def parse_flat_toml(text):
    """`key = value` lines only: strings, whole numbers, true/false, lists of strings."""
    out = {}
    for line in text.splitlines():
        line = _strip_comment(line).strip()
        if not line or line.startswith("[") or "=" not in line:
            continue
        key, _, raw = line.partition("=")
        key = key.strip()
        if key:
            out[key] = _parse_value(raw)
    return out


def load(root, git_config=None):
    """Read `.dojo.toml` from the repo root, then apply `dojo.*` git config on top."""
    cfg = Config()
    path = os.path.join(root, FILE_NAME)
    try:
        if os.path.isfile(path) and os.path.getsize(path) < 20000:
            with open(path, encoding="utf-8", errors="replace") as fh:
                for key, value in parse_flat_toml(fh.read()).items():
                    cfg.set(key, value)
            cfg.from_file = True
    except OSError:
        pass
    for key, value in (git_config or {}).items():
        cfg.set(key, value)
    return cfg
