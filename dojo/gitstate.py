"""Read where a repository stands right now. Local only: nothing here talks to
the network or changes the repository."""
from __future__ import annotations

import os
import subprocess
import time

from . import config as config_mod


def find_root(start):
    """Nearest parent folder that holds a `.git`, or None."""
    here = os.path.abspath(start)
    while True:
        if os.path.exists(os.path.join(here, ".git")):
            return here
        parent = os.path.dirname(here)
        if parent == here:
            return None
        here = parent


def git(root, *args, timeout=4):
    """Run a git command, return its output, or None if it failed."""
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", LC_ALL="C", GIT_TERMINAL_PROMPT="0")
    try:
        done = subprocess.run(["git", "-C", root] + list(args), capture_output=True,
                              text=True, errors="replace", timeout=timeout, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return done.stdout


def _git_dir(root):
    dot = os.path.join(root, ".git")
    if os.path.isdir(dot):
        return dot
    try:
        with open(dot, encoding="utf-8", errors="replace") as fh:
            first = fh.readline().strip()
    except OSError:
        return None
    if not first.startswith("gitdir:"):
        return None
    return os.path.normpath(os.path.join(root, first[len("gitdir:"):].strip()))


def _unquote(path):
    if len(path) >= 2 and path.startswith('"') and path.endswith('"'):
        return path[1:-1]
    return path


def normalize_url(url):
    """Make two spellings of the same remote compare equal."""
    if not url:
        return ""
    url = url.strip().lower()
    for prefix in ("https://", "http://", "ssh://", "git://"):
        if url.startswith(prefix):
            url = url[len(prefix):]
            break
    if "@" in url.split("/")[0]:
        url = url.split("@", 1)[1]
    url = url.replace(":", "/", 1) if ":" in url.split("/")[0] else url
    url = url.rstrip("/")
    if url.endswith(".git"):
        url = url[:-4]
    return url


class State:
    def __init__(self):
        self.root = None
        self.git_dir = None
        self.cfg = None
        self.initial = False        # no commits yet
        self.branch = None          # None when detached
        self.head = None
        self.detached = False
        self.tracking = None        # e.g. "origin/fix-x"
        self.ahead = 0              # versus tracking
        self.behind = 0
        self.staged = []
        self.unstaged = []
        self.unmerged = []          # (code, path), code like "UU"
        self.op = None              # rebase | merge | cherry-pick | revert | am | bisect
        self.op_branch = None       # branch being rebased
        self.remotes = {}           # name -> url
        self.refs = {}              # full ref name -> commit
        self.default = None         # default branch name
        self.base_remote = None
        self.base = None            # e.g. "upstream/main"
        self.base_oid = None
        self.base_ahead = 0         # commits here that the base lacks
        self.base_behind = 0        # commits the base has that we lack
        self.fetch_age_days = None

    @property
    def on_default(self):
        return self.branch is not None and self.branch == self.default

    @property
    def dirty(self):
        return bool(self.staged or self.unstaged)

    @property
    def protected(self):
        """Should the default branch be kept free of the contributor's own work?"""
        if self.cfg.protect_default is not None:
            return self.cfg.protect_default
        return "upstream" in self.remotes or self.cfg.from_file


def _parse_status(st, text):
    for line in text.splitlines():
        if line.startswith("# branch.oid "):
            oid = line.split(" ", 2)[2]
            st.initial = oid == "(initial)"
            st.head = None if st.initial else oid
        elif line.startswith("# branch.head "):
            name = line.split(" ", 2)[2]
            st.detached = name == "(detached)"
            st.branch = None if st.detached else name
        elif line.startswith("# branch.upstream "):
            st.tracking = line.split(" ", 2)[2]
        elif line.startswith("# branch.ab "):
            parts = line.split()
            try:
                st.ahead, st.behind = int(parts[2]), abs(int(parts[3]))
            except (IndexError, ValueError):
                pass
        elif line.startswith("1 ") or line.startswith("2 "):
            fields = line.split(" ", 9 if line[0] == "2" else 8)
            xy, path = fields[1], _unquote(fields[-1].split("\t")[0])
            if xy[0] != ".":
                st.staged.append(path)
            if xy[1] != ".":
                st.unstaged.append(path)
        elif line.startswith("u "):
            fields = line.split(" ", 10)
            st.unmerged.append((fields[1], _unquote(fields[-1])))


def _detect_op(st):
    gd = st.git_dir
    for folder in ("rebase-merge", "rebase-apply"):
        path = os.path.join(gd, folder)
        if os.path.isdir(path):
            st.op = "am" if os.path.exists(os.path.join(path, "applying")) else "rebase"
            try:
                with open(os.path.join(path, "head-name"), encoding="utf-8") as fh:
                    name = fh.read().strip()
                if name.startswith("refs/heads/"):
                    st.op_branch = name[len("refs/heads/"):]
            except OSError:
                pass
            return
    for marker, op in (("MERGE_HEAD", "merge"), ("CHERRY_PICK_HEAD", "cherry-pick"),
                       ("REVERT_HEAD", "revert"), ("BISECT_LOG", "bisect")):
        if os.path.exists(os.path.join(gd, marker)):
            st.op = op
            return


def _pick_base(st):
    cfg = st.cfg
    if cfg.base_remote and cfg.base_remote in st.remotes:
        st.base_remote = cfg.base_remote
    elif "upstream" in st.remotes:
        st.base_remote = "upstream"
    elif "origin" in st.remotes:
        st.base_remote = "origin"
    elif len(st.remotes) == 1:
        st.base_remote = next(iter(st.remotes))

    remote_prefix = "refs/remotes/%s/" % st.base_remote if st.base_remote else None
    if cfg.default_branch:
        st.default = cfg.default_branch
    else:
        head_target = st.symrefs.get(remote_prefix + "HEAD") if remote_prefix else None
        if head_target and head_target.startswith(remote_prefix):
            st.default = head_target[len(remote_prefix):]
        else:
            for name in ("main", "master"):
                if remote_prefix and remote_prefix + name in st.refs:
                    st.default = name
                    break
            else:
                for name in ("main", "master"):
                    if "refs/heads/" + name in st.refs:
                        st.default = name
                        break
    if st.default and remote_prefix and remote_prefix + st.default in st.refs:
        st.base = "%s/%s" % (st.base_remote, st.default)
        st.base_oid = st.refs[remote_prefix + st.default]


def read(cwd):
    """Everything the rules need, or None when `cwd` is not inside a usable repo."""
    root = find_root(cwd)
    if not root:
        return None
    st = State()
    st.root = root
    st.git_dir = _git_dir(root)
    if not st.git_dir:
        return None

    status = git(root, "status", "--porcelain=v2", "--branch", "--untracked-files=no")
    if status is None:
        return None
    _parse_status(st, status)

    git_cfg = {}
    listing = git(root, "config", "--get-regexp", r"^(remote\..*\.url|dojo\..*)$") or ""
    for line in listing.splitlines():
        key, _, value = line.partition(" ")
        if key.startswith("remote.") and key.endswith(".url"):
            st.remotes[key[len("remote."):-len(".url")]] = value
        elif key.startswith("dojo."):
            git_cfg[key[len("dojo."):]] = value
    st.cfg = config_mod.load(root, git_cfg)

    st.symrefs = {}
    listing = git(root, "for-each-ref", "--format=%(refname)\t%(objectname)\t%(symref)",
                  "refs/heads", "refs/remotes") or ""
    for line in listing.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            st.refs[parts[0]] = parts[1]
            if len(parts) > 2 and parts[2]:
                st.symrefs[parts[0]] = parts[2]

    _detect_op(st)
    _pick_base(st)

    if st.base and st.head and st.base_oid != st.head:
        counts = git(root, "rev-list", "--left-right", "--count", st.base + "...HEAD")
        if counts:
            try:
                left, right = counts.split()
                st.base_behind, st.base_ahead = int(left), int(right)
            except ValueError:
                pass

    try:
        age = time.time() - os.path.getmtime(os.path.join(st.git_dir, "FETCH_HEAD"))
        st.fetch_age_days = age / 86400.0
    except OSError:
        pass
    return st


def overlap_with_base(st, limit=400):
    """Files changed both on this branch and on the base since they split."""
    mine = git(st.root, "diff", "--name-only", st.base + "...HEAD")
    theirs = git(st.root, "diff", "--name-only", "HEAD..." + st.base)
    if mine is None or theirs is None:
        return []
    mine_set = set(mine.splitlines()[:limit])
    return [path for path in theirs.splitlines() if path in mine_set]


def merge_commits_on_branch(st):
    out = git(st.root, "rev-list", "--merges", "--count", st.base + "..HEAD")
    try:
        return int(out.strip()) if out else 0
    except ValueError:
        return 0


def last_subject(st):
    out = git(st.root, "log", "-1", "--format=%s")
    return out.rstrip("\n") if out else ""
