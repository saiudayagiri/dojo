"""The rules. Each one looks at the repository state and, when it applies,
returns a short tip: what is wrong, the exact command, and nothing else.

Rules never run git commands that change anything. They only suggest.
"""
from __future__ import annotations

import fnmatch
import os
import re

from . import gitstate

HOUR = 3600
DAY = 24 * HOUR

# rule name -> one line shown by `dojo rules`
RULES = {
    "conflict": "A merge or rebase stopped on conflicting files",
    "finish-operation": "A rebase, merge or cherry-pick is waiting to be finished",
    "secret-file": "A file that looks like a secret is staged for commit",
    "push-failed": "The last `git push` failed",
    "detached-head": "You are not on any branch",
    "commit-on-main": "Your own commits are sitting on the default branch",
    "branch-first": "You are editing files on the default branch",
    "diverged": "Your branch and its pushed copy have gone separate ways",
    "pull-needed": "The remote copy of this branch has commits you lack",
    "sync-main": "Your default branch is behind the project's",
    "behind-base": "Your branch is behind the project's default branch",
    "merge-on-branch": "The branch has merge commits in a project that rebases",
    "long-subject": "The last commit message has a long first line",
    "add-upstream": "The project's own repository is not set up as a remote",
    "unpushed": "The branch exists only on your computer",
    "stale-fetch": "You have not fetched from the project in a while",
}

# These speak up at once; the rest keep a gap between each other.
URGENT = ("conflict", "finish-operation", "secret-file", "push-failed", "long-subject")

SECRET_PATTERNS = (".env", ".env.*", "*.pem", "*.p12", "*.pfx", "*.keystore", "id_rsa",
                   "id_dsa", "id_ecdsa", "id_ed25519", "credentials.json",
                   "service-account*.json", "*.tfstate", ".npmrc", ".pypirc", ".netrc")
SECRET_ALLOW = (".env.example", ".env.sample", ".env.template", ".env.dist")

GIT_CMD = re.compile(
    r"^\s*(?:command\s+)?git\s+(?:-[Cc]\s+\S+\s+|--?[A-Za-z][\w-]*(?:=\S+)?\s+)*([a-z][a-z-]*)\b(.*)$",
    re.S)


class Tip:
    def __init__(self, rule, key, message, commands=(), cooldown=30 * 60):
        self.rule = rule
        self.key = rule + ":" + key
        self.message = message
        self.commands = list(commands)     # (command, note) pairs
        self.cooldown = cooldown
        self.urgent = rule in URGENT


class Last:
    """The command the person just ran, as reported by the shell hook."""

    def __init__(self, cmd="", exit_code=0):
        self.cmd = cmd or ""
        self.exit_code = exit_code
        self.sub, self.args = None, []
        match = GIT_CMD.match(self.cmd.split("&&")[-1].split(";")[-1])
        if match:
            self.sub = match.group(1)
            self.args = match.group(2).split()

    def is_git(self, sub):
        return self.sub == sub


def clean(text, limit=80):
    """Names come from the repository, so strip anything a terminal would act on."""
    text = "".join(ch for ch in str(text) if ch.isprintable())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _names(paths, most=3):
    shown = ", ".join(clean(p, 50) for p in paths[:most])
    extra = len(paths) - most
    return shown + (" and %d more" % extra if extra > 0 else "")


def _plural(n, word):
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


def _continue_cmd(op):
    return {"rebase": "git rebase --continue", "merge": "git commit",
            "cherry-pick": "git cherry-pick --continue", "revert": "git revert --continue",
            "am": "git am --continue"}.get(op, "git status")


def _abort_cmd(op):
    return {"rebase": "git rebase --abort", "merge": "git merge --abort",
            "cherry-pick": "git cherry-pick --abort", "revert": "git revert --abort",
            "am": "git am --abort"}.get(op, "git status")


# --- the rules, most urgent first -------------------------------------------

def conflict(st, last):
    if not st.unmerged:
        return None
    paths = sorted(p for _, p in st.unmerged)
    op = st.op or "merge"
    return Tip("conflict", op + ":" + ",".join(paths),
               "Conflict in %s: %s. Git could not combine both versions, so you choose."
               % (_plural(len(paths), "file"), _names(paths)),
               [("dojo explain", "see both sides in plain words"),
                ("git add <file>", "after you fix each file and remove the <<<<<<< ======= >>>>>>> lines"),
                (_continue_cmd(op), "when every file is added"),
                (_abort_cmd(op), "to give up and go back to before")])


def finish_operation(st, last):
    if st.unmerged or st.op in (None, "bisect"):
        return None
    return Tip("finish-operation", st.op,
               "A %s is still in progress and nothing is left to resolve." % st.op,
               [(_continue_cmd(st.op), "to finish it"),
                (_abort_cmd(st.op), "to cancel it")])


def secret_file(st, last):
    hits = []
    for path in st.staged:
        name = os.path.basename(path).lower()
        if name in SECRET_ALLOW:
            continue
        if any(fnmatch.fnmatch(name, pattern) for pattern in SECRET_PATTERNS):
            hits.append(path)
    if not hits:
        return None
    return Tip("secret-file", ",".join(sorted(hits)),
               "%s looks like a secrets file and is about to be committed. Once pushed, "
               "it is public for good." % _names(hits),
               [("git restore --staged %s" % _quote(hits[0]), "take it out of the commit"),
                ("echo %s >> .gitignore" % _quote(os.path.basename(hits[0])),
                 "so git stops offering it")])


def push_failed(st, last):
    if not last.is_git("push") or last.exit_code == 0:
        return None
    words = [a for a in last.args if not a.startswith("-")]
    remote = words[0] if words else None
    branch = clean(st.branch or "my-change")
    origin = gitstate.normalize_url(st.remotes.get("origin"))
    upstream = gitstate.normalize_url(st.cfg.upstream_url or st.remotes.get("upstream"))
    target = gitstate.normalize_url(st.remotes.get(remote or "origin"))

    if upstream and target == upstream and origin and origin != upstream:
        return Tip("push-failed", "upstream",
                   "That push went to the project's own repository, where contributors "
                   "cannot write. Push to your fork and open a pull request from there.",
                   [("git push -u origin %s" % branch, "")], cooldown=0)
    if upstream and origin == upstream and target == upstream:
        return Tip("push-failed", "no-fork",
                   "`origin` is the project's own repository, and you likely cannot write "
                   "to it. Fork it on GitHub, then point `origin` at your fork.",
                   [("git remote rename origin upstream", "keep the project as `upstream`"),
                    ("git remote add origin <your-fork-url>", ""),
                    ("git push -u origin %s" % branch, "")], cooldown=0)
    if st.on_default and st.protected:
        return Tip("push-failed", "default",
                   "The push failed, and you are on %s. Pull requests come from a branch, "
                   "not from %s." % (st.default, st.default),
                   [("git switch -c my-change", "your commits come along"),
                    ("git push -u origin my-change", "")], cooldown=0)
    return Tip("push-failed", "rejected",
               "The push failed. If the message said \"rejected\" or \"fetch first\", the "
               "remote has commits that you do not.",
               [("git push --force-with-lease", "if you just rebased or amended this branch"),
                ("git pull --rebase", "if someone else pushed to it; then push again")],
               cooldown=0)


def detached_head(st, last):
    if not st.detached or st.op or st.initial:
        return None
    return Tip("detached-head", st.head or "",
               "You are not on any branch (detached HEAD). Commits made here are easy to lose.",
               [("git switch -", "go back to the branch you were on"),
                ("git switch -c my-change", "or keep working here on a new branch")])


def commit_on_main(st, last):
    if not (st.on_default and st.protected and st.base and st.base_ahead > 0) or st.op:
        return None
    return Tip("commit-on-main", st.head or "",
               "%s has %s of your own. Pull requests need them on a separate branch."
               % (st.default, _plural(st.base_ahead, "commit")),
               [("git switch -c my-change", "pick a name; the commits come along"),
                ("git branch -f %s %s" % (st.default, st.base),
                 "then put %s back where the project is" % st.default)])


def branch_first(st, last):
    if not (st.on_default and st.protected and st.dirty) or st.op:
        return None
    behind = ""
    if st.base and st.base_behind > 0:
        behind = " (%s is also %s behind %s; update it first if you can.)" % (
            st.default, _plural(st.base_behind, "commit"), st.base)
    return Tip("branch-first", "dirty",
               "You are changing files on %s. Do the work on a branch made from %s.%s"
               % (st.default, st.default, behind),
               [("git switch -c my-change", "pick a name; your changes come along")])


def diverged(st, last):
    if st.op or not st.tracking or not (st.ahead > 0 and st.behind > 0):
        return None
    return Tip("diverged", "%s:%d:%d" % (st.branch, st.ahead, st.behind),
               "%s and %s have gone separate ways: %s only here, %s only there."
               % (clean(st.branch), clean(st.tracking), _plural(st.ahead, "commit"),
                  _plural(st.behind, "commit")),
               [("git push --force-with-lease", "if you just rebased or amended"),
                ("git pull --rebase", "if someone else pushed to this branch")])


def pull_needed(st, last):
    if st.op or not st.tracking or st.ahead != 0 or st.behind == 0:
        return None
    if st.dirty and st.on_default and st.protected:
        return None
    return Tip("pull-needed", "%s:%d" % (st.branch, st.behind),
               "%s has %s that you do not have yet."
               % (clean(st.tracking), _plural(st.behind, "new commit")),
               [("git pull --ff-only", "")], cooldown=2 * HOUR)


def sync_main(st, last):
    if not (st.on_default and st.protected and st.base) or st.op or st.dirty:
        return None
    if st.base_ahead != 0 or st.base_behind == 0 or st.tracking == st.base:
        return None
    return Tip("sync-main", st.base_oid or "",
               "Your %s is %s behind %s. Update it before you start a new branch."
               % (st.default, _plural(st.base_behind, "commit"), st.base),
               [("git pull --ff-only %s %s" % (st.base_remote, st.default), "")],
               cooldown=2 * HOUR)


def behind_base(st, last):
    if st.op or st.detached or st.on_default or not st.base or st.base_behind == 0:
        return None
    shared = gitstate.overlap_with_base(st)
    if not shared and st.base_behind < st.cfg.behind_warn:
        return None
    merge = st.cfg.update_style == "merge"
    update = "git merge %s" % st.base if merge else "git rebase %s" % st.base
    if shared:
        message = ("%s changed %s since you branched (%s) that you also changed. "
                   "Catch up now, while it is small." % (
                       st.base, _plural(len(shared), "file"), _names(shared)))
    else:
        message = "%s is %s behind %s." % (clean(st.branch),
                                           _plural(st.base_behind, "commit"), st.base)
    commands = []
    if st.dirty:
        commands.append(("git stash", "set your unfinished changes aside first"))
    commands.append((update, ""))
    if st.dirty:
        commands.append(("git stash pop", "bring them back"))
    if st.tracking and not merge:
        commands.append(("git push --force-with-lease", "the branch is already pushed, so update it"))
    return Tip("behind-base", "%s:%s" % (st.branch, st.base_oid), message, commands,
               cooldown=4 * HOUR)


def merge_on_branch(st, last):
    if st.cfg.update_style != "rebase" or st.op or st.detached or st.on_default:
        return None
    if not st.base or st.base_ahead == 0:
        return None
    merges = gitstate.merge_commits_on_branch(st)
    if not merges:
        return None
    return Tip("merge-on-branch", "%s:%d" % (st.branch, merges),
               "This branch has %s. This project keeps history in a straight line "
               "and asks for a rebase instead." % _plural(merges, "merge commit"),
               [("git rebase %s" % st.base, "replays your commits and drops the merges")],
               cooldown=DAY)


def long_subject(st, last):
    if not last.is_git("commit") or last.exit_code != 0 or st.op:
        return None
    subject = gitstate.last_subject(st)
    if len(subject) <= st.cfg.subject_max:
        return None
    return Tip("long-subject", st.head or "",
               "The first line of that commit message is %d characters. Keep it under %d, "
               "then a blank line, then the details."
               % (len(subject), st.cfg.subject_max),
               [("git commit --amend", "reword it; fine as long as it is not pushed yet")])


def add_upstream(st, last):
    url = st.cfg.upstream_url
    if not url or "origin" not in st.remotes:
        return None
    wanted = gitstate.normalize_url(url)
    if any(gitstate.normalize_url(u) == wanted for u in st.remotes.values()):
        return None
    name = "upstream" if "upstream" not in st.remotes else "project"
    return Tip("add-upstream", wanted,
               "This copy only knows about your fork. Add the project's own repository "
               "so you can keep up with it.",
               [("git remote add %s %s" % (name, url), ""),
                ("git fetch %s" % name, "")], cooldown=DAY)


def unpushed(st, last):
    if st.op or st.detached or st.on_default or st.tracking or "origin" not in st.remotes:
        return None
    if not st.base or st.base_ahead == 0 or st.dirty:
        return None
    return Tip("unpushed", st.branch,
               "%s has %s that %s only on this computer."
               % (clean(st.branch), _plural(st.base_ahead, "commit"),
                  "exists" if st.base_ahead == 1 else "exist"),
               [("git push -u origin %s" % clean(st.branch),
                 "when you are ready to share or open a pull request")], cooldown=DAY)


def stale_fetch(st, last):
    if st.op or not st.base_remote or st.fetch_age_days is None:
        return None
    if st.fetch_age_days < st.cfg.stale_days:
        return None
    return Tip("stale-fetch", st.base_remote,
               "You last fetched %d days ago, so what you see of the project may be old."
               % int(st.fetch_age_days),
               [("git fetch %s" % st.base_remote, "downloads news, changes nothing of yours")],
               cooldown=DAY)


ORDER = (conflict, finish_operation, secret_file, push_failed, detached_head,
         commit_on_main, branch_first, diverged, pull_needed, sync_main, behind_base,
         merge_on_branch, long_subject, add_upstream, unpushed, stale_fetch)


def _quote(path):
    path = clean(path, 200)
    if re.match(r"^[A-Za-z0-9._/@%+=:,-]+$", path):
        return path
    return "'" + path.replace("'", "'\\''") + "'"


def evaluate(st, last=None, muted=()):
    """Every tip that applies right now, most urgent first."""
    if st is None or st.initial:
        return []
    last = last or Last()
    skip = set(muted) | set(st.cfg.mute)
    tips = []
    for rule in ORDER:
        try:
            tip = rule(st, last)
        except Exception:
            if os.environ.get("DOJO_DEBUG"):
                raise
            tip = None
        if tip and tip.rule not in skip:
            tips.append(tip)
    return tips
