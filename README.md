# dojo

Git tips for open-source contributors, at the moment they are needed.

**Website:** https://saiudayagiri.github.io/dojo/

dojo sits in your terminal. After each command it looks at your repository and,
only when something is off, prints one short tip with the exact command to run.

```
% echo "fix" >> cart.py
dojo ▸ You are changing files on main. Do the work on a branch made from main.
       git switch -c my-change   # pick a name; your changes come along
       more: dojo why branch-first
```

It **only reads** your repository and **suggests** commands. It never runs
them, never contacts the network, and stays silent when all is well.

## Install

Needs git and Python 3.8 or newer. Works in zsh and bash (macOS, Linux, and Git
Bash on Windows).

```sh
git clone https://github.com/saiudayagiri/dojo ~/.dojo
~/.dojo/install.sh --hook
```

Open a new terminal. That's it. Without `--hook` the installer only adds the
`dojo` command and shows the one line to put in your shell startup file
yourself:

```sh
eval "$(dojo init zsh)"     # or: dojo init bash
```

## What it notices

| Rule | When it speaks |
| --- | --- |
| `conflict` | A merge or rebase stopped on conflicting files |
| `finish-operation` | A rebase, merge or cherry-pick is waiting to be finished |
| `secret-file` | A `.env`, private key or credentials file is staged |
| `push-failed` | The last `git push` failed (wrong remote, no fork, rejected) |
| `detached-head` | You are not on any branch |
| `commit-on-main` | Your own commits are sitting on the default branch |
| `branch-first` | You are editing files on the default branch |
| `diverged` | Your branch and its pushed copy have gone separate ways |
| `pull-needed` | The remote copy of this branch has commits you lack |
| `sync-main` | Your default branch is behind the project's |
| `behind-base` | The project changed files you also changed, or you are far behind |
| `merge-on-branch` | Merge commits on a branch, in a project that rebases |
| `long-subject` | The commit you just made has a long first line |
| `add-upstream` | The project's own repository is not set up as a remote |
| `unpushed` | The branch exists only on your computer |
| `stale-fetch` | You have not fetched in days |

The two "stay off main" rules apply only where they make sense: in a repository
that has an `upstream` remote (a fork) or a `.dojo.toml`. In your own solo
project you can work on main in peace.

## Commands

```
dojo status            every tip that applies right now
dojo explain [file]    walk through the current conflicts
dojo why <rule>        the longer lesson behind a tip
dojo rules             list all rules
dojo mute <rule>       stop one rule everywhere      (dojo unmute <rule>)
dojo off | on          silence or wake dojo
```

### Conflicts

`dojo explain` shows each conflict as two labelled sides, tells you which side
is yours (it swaps between merge and rebase, which trips everyone up), and
shows what each side changed since the common starting point:

```
cart.py  (both sides changed this file)
  Conflict 1 of 1, at line 1
    TOP = the code you are rebasing onto (upstream/main)
      def total(items):
          return round(sum(items), 2)
    BOTTOM = your own commit from discount, being replayed
      def total(items, discount=0):
          return sum(items) - discount
  Both sides started from the same code. Since then (- removed, + added):
    TOP changed
      -    return sum(items)
      +    return round(sum(items), 2)
    BOTTOM changed
      -def total(items):
      -    return sum(items)
      +def total(items, discount=0):
      +    return sum(items) - discount
```

All of that comes straight from git, so it is always accurate.

`dojo explain --ai` additionally asks a model running on your own computer
through [Ollama](https://ollama.com) for a plain-words summary. This is
experimental: small models (4B and under) often describe the sides wrongly, so
it is off by default and labelled as a guess. Use a larger code model if you
have the memory, e.g. `DOJO_MODEL=qwen2.5-coder:7b dojo explain --ai`.

## How it stays quiet

- One tip at a time, the most urgent first.
- A tip is shown once when its situation appears, then waits (30 minutes to a
  day, depending on the rule) before reminding you.
- Fix the problem and the tip is forgotten, so it speaks again if it recurs.
- Non-urgent tips keep at least 90 seconds between each other.
- `dojo mute <rule>` or `dojo off` if you have had enough.

## For maintainers

Add a `.dojo.toml` to your project so every contributor's dojo knows your
conventions. See [.dojo.toml.example](.dojo.toml.example). All keys are optional:

```toml
default_branch = "main"
upstream_url = "https://github.com/your-org/your-project.git"
update_style = "rebase"      # or "merge"
subject_max = 72
```

Values are validated before they appear in any suggested command, so a
`.dojo.toml` from an untrusted branch cannot smuggle in shell code.

Contributors can override any key for one repository without touching the
file, for example `git config dojo.protectDefault false`.

## Not yet

- fish and PowerShell hooks (the `dojo` commands themselves work anywhere).
- Tips before a command runs. Today dojo speaks after the fact; blocking a bad
  push needs git hooks.

## Development

```sh
python3 -m unittest discover -s tests
```

The tests build real throwaway repositories (project, fork, clone) for each
situation and check what dojo says. No dependencies beyond Python and git.

MIT licensed.
