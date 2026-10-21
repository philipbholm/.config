---
name: worktree
description: Coordinate branch ownership before editing a Ledidi checkout, and create, enter, or remove Ledidi worktrees.
---

# Ledidi worktrees

Use the harness-neutral scripts. Worktrees live at
`<repo>/.worktrees/<name>` for Claude Code, Codex, and Cursor Agent.

## Create or enter

Every change happens in a worktree. The main checkout stays on `master` for
the user.

1. Inspect `git status` and `git worktree list`. Uncommitted changes in the
   current checkout may be the work the user means; stop and ask before moving
   that work.
2. Look for an existing worktree that belongs to the work: a branch or
   directory name matching the task, ticket or PR (`gh pr view <number>
   --json headRefName` gives a PR's branch). When one exists, continue there.
3. Otherwise choose one short kebab-case name for both branch and directory.
   Use `numeric-summary-family`, not a `feat/` or `worktree-` prefix. Stop and
   ask when that directory already exists.
4. Run `dev worktree create <name> <branch>`. It fetches origin; a new branch
   starts at `origin/master`, and a branch that exists only on origin tracks
   it. It also writes the Ledidi agent context and runs `dev stack prepare`,
   so the backend and frontend suites run and `dev stack up` starts the
   browser stack without installs.
5. The checkout is ready when `dev worktree create` exits 0, or when
   `dev stack prepare` exits 0 in it. On exit 1 the worktree exists but is not
   ready: fix the reported error and rerun `dev stack prepare` there before
   changing code. An existing worktree found in step 2 gets `dev stack prepare`
   too when its tests or generated code are missing.
6. Continue from the printed path. For browser verification, load `dev-stack`.

Report the worktree name, path, and branch after creation.

## Branch ownership

Before writing in an existing checkout, check available session activity for
another writer or active tests. Keep one writer per branch. Coordinate through
the harness's session messaging when available; otherwise ask only when an
active ownership conflict prevents safe progress. Separate worktrees support
independent branches, not concurrent rewrites of the same branch. Record the
chosen branch and checkout in the session handoff. This is coordination guidance,
not an enforced lock. Record starting HEAD and existing task-owned changes.
Before implementing shared behavior, inspect known related branches or PRs
that touch it and identify which branch owns the change. Before committing,
recheck HEAD and inspect intervening changes from another session.

Fetch and settle any requested restack before expensive final verification.
Another session's commit or rebase requires inspecting the intervening changes
before reusing check results.

## Teardown

Load `cleanup-dev` before removing a worktree or its stack, including after a
PR merges. That skill owns eligibility, numbered approval for other candidates,
safe teardown, and leftover stack resources. For a single-worktree teardown,
keep its inventory scoped to that worktree and its resources.

When a session ends with services running, report the stack and ports.
