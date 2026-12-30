"""The longer explanation behind each tip, shown by `dojo why <rule>`."""

LESSONS = {
    "conflict": """
Two people changed the same lines, and git will not guess whose version wins.

Git writes both versions into the file between marker lines:

    <<<<<<< (first version)
    ...
    =======
    ...
    >>>>>>> (second version)

Which side is "yours" depends on what you were doing:
  - during a MERGE, the top part is your branch and the bottom is the branch coming in.
  - during a REBASE it is the other way round: the top is the project's code,
    and the bottom is your own commit being replayed on top of it.

To fix a file: edit it until it reads the way the final code should, delete the
three marker lines, save, and run `git add <file>`. When every file is added,
run `git rebase --continue` (or `git commit` for a merge).

Nothing is lost if you get stuck: `git rebase --abort` or `git merge --abort`
puts everything back to how it was before you started.

`dojo explain` walks through each conflict in the current repository.
""",
    "finish-operation": """
A rebase, merge or cherry-pick works in steps and pauses when it needs you.
Until you finish or cancel it, git is in a half-way state: your branch name is
not shown, and most other commands will behave strangely.

Finish it with the `--continue` command for that operation (for a merge, a
plain `git commit`). Cancel it with `--abort`, which restores the state from
before the operation began.
""",
    "secret-file": """
Files like `.env`, private keys and credential files hold passwords and tokens.
Once such a file is in a commit and pushed, anyone can read it, and deleting it
later does not remove it from history. Bots scan public repositories for
exactly these files within minutes.

Take the file out of the commit with `git restore --staged <file>` (the file
itself stays on your disk) and list it in `.gitignore`.

If a secret was already pushed, treat it as leaked: change the password or
revoke the token. Rewriting history is not enough.
""",
    "push-failed": """
The usual reasons a push fails:

1. You pushed to the project's own repository. Contributors cannot write
   there. Push to your fork (`origin`) and open a pull request.

2. The remote branch has commits you do not have. Either someone else pushed,
   or you rewrote your own history with a rebase or `--amend`.
     - Someone else pushed: `git pull --rebase`, then push again.
     - You rebased or amended: `git push --force-with-lease`.

Use `--force-with-lease`, never plain `--force`. It refuses to overwrite
commits you have not seen, so you cannot wipe out someone else's work by
accident. And never force-push a shared branch such as main.
""",
    "detached-head": """
Normally you are "on a branch": new commits are added to it and the branch name
moves along. A detached HEAD means you checked out one specific commit (or a
tag, or a remote branch) directly. You can look around and even commit, but no
branch name points at those commits, so they are easy to lose when you switch
away.

To go back: `git switch -`.
To keep what you did here: `git switch -c <new-branch-name>`.
""",
    "commit-on-main": """
In a fork-and-pull-request workflow, your `main` should always be an exact copy
of the project's `main`. Your work lives on other branches, one per pull
request.

If you commit on `main`:
  - every later branch you make from it carries those commits too,
  - your `main` can no longer be updated with a simple fast-forward,
  - a pull request from `main` cannot be kept separate from your next one.

The fix loses nothing. `git switch -c <name>` makes a new branch that has your
commits. `git branch -f main upstream/main` then moves your `main` back to
where the project is. Your commits stay safe on the new branch.
""",
    "branch-first": """
Before you change anything, make a branch from an up-to-date `main`:

    git switch main
    git pull --ff-only upstream main
    git switch -c fix-typo-in-readme

One branch per pull request. That keeps unrelated changes apart, lets
maintainers review and merge them independently, and keeps your `main` clean.

If you already started editing on `main`, no harm done: `git switch -c <name>`
takes the uncommitted changes with you.
""",
    "diverged": """
Your branch and the copy on the remote each have commits the other lacks.
There are two very different causes, with different fixes:

  - You rewrote your own commits (rebase, `--amend`, squash). The old versions
    are still on the remote. Replace them: `git push --force-with-lease`.

  - Someone else pushed to the same branch. Get their commits under yours:
    `git pull --rebase`, then `git push`.

If you are unsure which it is, run `git log --oneline --graph HEAD @{u}` and
look at who wrote the commits on the remote side.
""",
    "pull-needed": """
The remote copy of this branch moved forward and you have nothing new of your
own, so catching up is trivial: `git pull --ff-only` moves your branch to match.

`--ff-only` means "only do this if no merge is needed". If it refuses, your
branch has its own commits and you need a rebase instead.
""",
    "sync-main": """
Your fork does not update itself. The project's `main` keeps moving, and your
local `main` stays where it was when you last pulled.

A branch made from an old `main` starts out behind, which means more conflicts
later. So update first:

    git switch main
    git pull --ff-only upstream main
    git push origin main        (optional: updates your fork on GitHub too)
""",
    "behind-base": """
While you worked, the project moved on. That is normal. It matters when the
project changed the same files as you, because the longer you wait, the bigger
the conflict gets.

A rebase takes your commits off, moves your branch to the project's latest
commit, and replays your commits on top:

    git fetch upstream
    git rebase upstream/main

If a commit does not apply cleanly, git pauses for you to resolve the conflict.
`git rebase --abort` undoes the whole thing at any point.

A rebase rewrites your commits, so if the branch was already pushed you must
update the remote copy with `git push --force-with-lease`. That is fine on
your own pull-request branch. Do not rebase a branch other people work on.
""",
    "merge-on-branch": """
Running `git pull` or `git merge main` on your branch creates merge commits
("Merge branch 'main' into ..."). Some projects want a straight line of
commits and will ask you to remove them.

`git rebase upstream/main` replays only your own commits on top of the latest
project code, and the merge commits disappear. Afterwards update the pushed
branch with `git push --force-with-lease`.
""",
    "long-subject": """
A commit message has a short first line (the subject), a blank line, and then
as much detail as you like. The subject shows up in `git log --oneline`, in
GitHub's commit list and in email, and long ones get cut off.

Write the subject as an instruction: "Fix crash when the list is empty", not
"fixed stuff". Explain why in the body.

`git commit --amend` lets you reword the last commit. Do that before pushing.
""",
    "add-upstream": """
A fork has two remotes that matter:

    origin    your fork, where you push
    upstream  the project's own repository, where new work arrives

Cloning your fork gives you only `origin`. Without `upstream` you cannot see
what changed in the project, so your branches start from old code.

    git remote add upstream <project-url>
    git fetch upstream
""",
    "unpushed": """
Commits live only on your computer until you push. `git push -u origin
<branch>` uploads the branch to your fork and, because of `-u`, remembers the
link, so later a plain `git push` is enough.

After the first push, GitHub shows a link to open a pull request.
""",
    "stale-fetch": """
Git never contacts the server on its own. Everything you see about the remote
(`upstream/main`, "your branch is up to date") is a snapshot from your last
fetch.

`git fetch upstream` refreshes that snapshot. It only downloads. It never
changes your branches or your files, so it is always safe to run.
""",
}
