"""Command line entry point."""
from __future__ import annotations

import os
import sys

from . import __version__

HELP = """dojo %s - git tips for contributors, at the moment they are needed

  dojo status            every tip that applies to this repository right now
  dojo explain [file]    walk through the current merge/rebase conflicts
                         (--ai adds a guess from a local Ollama model)
  dojo why <rule>        the longer lesson behind a tip
  dojo rules             list all rules

  dojo mute <rule>       stop one rule everywhere     (dojo unmute <rule>)
  dojo off | on          silence or wake dojo
  dojo init zsh|bash     print the shell hook; add to your shell startup file:
                           eval "$(dojo init zsh)"

dojo only reads your repository and suggests commands. It never runs them.
""" % __version__

COLOURS = {"bold": "1", "dim": "2", "cyan": "36", "yellow": "33", "green": "32"}


def _use_colour():
    return sys.stdout.isatty() and not os.environ.get("NO_COLOR") \
        and os.environ.get("TERM") != "dumb"


def paint(text, colour):
    if not _use_colour():
        return text
    return "\033[%sm%s\033[0m" % (COLOURS[colour], text)


def out(text=""):
    sys.stdout.write(text + "\n")


def show_tip(tip, hint=True):
    out(paint("dojo", "green") + paint(" ▸ ", "dim") + tip.message)
    width = max([len(cmd) for cmd, _ in tip.commands] + [0])
    for cmd, note in tip.commands:
        line = "       " + paint(cmd.ljust(width), "bold")
        if note:
            line += paint("   # " + note, "dim")
        out(line.rstrip())
    if hint:
        out(paint("       more: dojo why %s" % tip.rule, "dim"))


def _option(args, name, default=None):
    if name in args:
        index = args.index(name)
        if index + 1 < len(args):
            return args[index + 1]
    return default


def cmd_check(args):
    """Called by the shell hook. Must be fast, quiet, and never fail loudly."""
    if os.environ.get("DOJO_OFF"):
        return 0
    from . import gitstate
    if not gitstate.find_root(os.getcwd()):
        return 0
    from . import memory, rules
    data = memory.load()
    if data.get("off"):
        return 0
    st = gitstate.read(os.getcwd())
    if st is None:
        return 0
    try:
        exit_code = int(_option(args, "--exit", "0"))
    except ValueError:
        exit_code = 0
    last = rules.Last(_option(args, "--cmd", ""), exit_code)
    tips = rules.evaluate(st, last, data.get("muted", ()))
    tip, changed = memory.choose(data, st.root, tips)
    if changed:
        memory.save(data)
    if tip:
        show_tip(tip)
    return 0


def cmd_status(args):
    from . import gitstate, memory, rules
    st = gitstate.read(os.getcwd())
    if st is None:
        out("Not inside a git repository.")
        return 1
    data = memory.load()
    where = rules.clean(st.branch or "(no branch)")
    base = " | project: %s" % st.base if st.base else ""
    out(paint("%s" % where, "bold") + base)
    tips = rules.evaluate(st, rules.Last(), data.get("muted", ()))
    if not tips:
        out("Nothing to fix. You are in good shape.")
    for tip in tips:
        out("")
        show_tip(tip)
    if data.get("off"):
        out("")
        out(paint("(dojo is off, so it stays silent after commands. `dojo on` wakes it.)", "dim"))
    return 0


def cmd_explain(args):
    from . import explain, gitstate
    st = gitstate.read(os.getcwd())
    if st is None:
        out("Not inside a git repository.")
        return 1
    files = [os.path.relpath(os.path.abspath(a), st.root) for a in args if not a.startswith("-")]
    explain.run(st, files, out, paint, use_ai="--ai" in args)
    return 0


def cmd_why(args):
    from .lessons import LESSONS
    from .rules import RULES
    if not args or args[0] not in LESSONS:
        out("Usage: dojo why <rule>   Rules: " + ", ".join(RULES))
        return 1
    out(paint("%s: %s" % (args[0], RULES[args[0]]), "bold"))
    out(LESSONS[args[0]].rstrip())
    return 0


def cmd_rules(args):
    from . import memory
    from .rules import RULES
    muted = set(memory.load().get("muted", ()))
    for name, about in RULES.items():
        out("  %-17s %s%s" % (name, about, "   [muted]" if name in muted else ""))
    return 0


def cmd_mute(args, mute=True):
    from . import memory
    from .rules import RULES
    if not args or args[0] not in RULES:
        out("Usage: dojo %s <rule>   Rules: %s" % ("mute" if mute else "unmute", ", ".join(RULES)))
        return 1
    data = memory.load()
    muted = set(data.get("muted", ()))
    (muted.add if mute else muted.discard)(args[0])
    data["muted"] = sorted(muted)
    memory.save(data)
    out("%s %s." % ("Muted" if mute else "Unmuted", args[0]))
    return 0


def cmd_switch(off):
    from . import memory
    data = memory.load()
    data["off"] = off
    memory.save(data)
    out("dojo is off. `dojo on` wakes it." if off else "dojo is on.")
    return 0


def cmd_init(args):
    from .shell import SNIPPETS
    if not args or args[0] not in SNIPPETS:
        out("Usage: dojo init zsh|bash")
        return 1
    sys.stdout.write(SNIPPETS[args[0]])
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    name, args = (argv[0], argv[1:]) if argv else ("help", [])
    try:
        if name == "check":
            return cmd_check(args)
        if name == "status":
            return cmd_status(args)
        if name == "explain":
            return cmd_explain(args)
        if name == "why":
            return cmd_why(args)
        if name == "rules":
            return cmd_rules(args)
        if name == "mute":
            return cmd_mute(args, True)
        if name == "unmute":
            return cmd_mute(args, False)
        if name in ("on", "off"):
            return cmd_switch(name == "off")
        if name == "init":
            return cmd_init(args)
        if name in ("version", "--version", "-V"):
            out("dojo " + __version__)
            return 0
    except KeyboardInterrupt:
        return 130
    except Exception:
        # A helper must never break the prompt it sits in.
        if name != "check" or os.environ.get("DOJO_DEBUG"):
            raise
        return 0
    out(HELP.rstrip())
    return 0 if name in ("help", "--help", "-h") else 1
