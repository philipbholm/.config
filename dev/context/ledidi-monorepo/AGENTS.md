# AGENTS.md

Guidance for agents working in the Ledidi monorepo.

## Project Overview

Medical registry platform. Each service/app has its own `package.json`.

| Path | Description |
|------|-------------|
| `apps/registries-frontend/` | Registries frontend (React 19 + Vite) |
| `services/registries/` | Registries backend (PostgreSQL, GraphQL + gRPC) |
| `services/codelist/` | Code list service (PostgreSQL, gRPC only) |
| `packages/` | Shared libraries (@ledidi-as scope) |

Default focus is `services/registries` and `apps/registries-frontend` unless I
say otherwise. Include affected consumers when inspecting, regenerating,
fixing compatibility, and verifying a shared change. Unrelated product changes
in sibling apps need their own task.

### Terminology

- **Ledidi Trials** is the product; **study/studies** names its domain objects
  and backend service. Trials uses the shell app as its frontend.
- **John** is the AI agent that analyses tenders for Ledidi.

## Ports (Worktree-Specific)

This is one of many parallel worktrees. Each runs its services as processes on
this Mac with its own ports and its own databases in the shared PostgreSQL.

| Service | URL |
|---------|-----|
| Frontend | http://localhost:{{FRONTEND_PORT}}/en/registries |
| Registries (GraphQL) | http://localhost:{{REGISTRIES_PORT}}/graphql |
| Registries (gRPC) | localhost:{{REGISTRIES_GRPC_PORT}} |
| Codelist (gRPC) | localhost:{{CODELIST_GRPC_PORT}} |
| Shell | http://localhost:{{SHELL_PORT}}/en |
| Patient frontend | http://localhost:{{PATIENT_FRONTEND_PORT}} |
| patient-bff | http://localhost:{{PATIENT_BFF_PORT}} |
| PostgreSQL (shared) | localhost:{{POSTGRES_PORT}}; `dev stack psql` opens this checkout's database |

These ports belong to this worktree alone, and they are correct as listed. When
one doesn't respond, the dev stack is what needs attention — the standard
ports (3003, 4006) belong to other stacks, and editing hardcoded URLs, env
files, or configs to reach a service breaks the worktree instead of fixing it.

## Read the applicable context

Before exploring code, read `.scratch/agents/domain.md` and follow its domain
documentation pointers when present. Before editing or reviewing an affected
path, read the `AGENTS.md` and `CLAUDE.md` files along that path, including their
conditional references. These filenames carry shared project guidance for
Claude Code, Codex, and Cursor; read a referenced local skill by file path when
the harness does not discover it automatically.

Make every change in a worktree. Before editing, load `worktree`: it finds an
existing worktree for the work or creates one from `origin/master`, and it
owns the branch ownership check.

Load `coding-standards` before design recommendations, implementation, or review.
Select its references by behavior and affected consumers, and revisit them when
scope changes. Before handing off, check the final diff against those rules and
the selected checks.

For setup commands or workflow instructions in nested context, read
[Context precedence](/Users/philip/.config/dev/context/ledidi-monorepo/context-precedence.md).
It identifies legacy instructions superseded by the shared workflows.

## Workflow skills

Use `dev --help` to discover development commands and their scope.
Use `dev context show` to inspect the current checkout and instruction paths,
and `dev context check` to detect stale context or broken skill links.
Use `dev session search --help` to find earlier Claude Code or Codex conversations
for this repository.

Load the matching shared skill before acting:

| Request | Skill |
|---------|-------|
| Create or open a pull request | `create-pr` |
| Make a PR green; keep fixing and monitoring PR checks | `finish-pr` |
| Split a PR, restack dependent PRs, or change a PR's base branch | `restack-pr` |
| Assess review feedback or implement its fixes | `address-feedback` |
| Preview or deploy a registries production release | `registry-release` |
| Clean up stale worktrees or dev stacks | `cleanup-dev` |
| Run checks, investigate check or hook failures, commit, or push | `verify-change` |
| Recommend a design, change code, or review code | `coding-standards` |
| Edit an existing checkout; create, enter, or remove a worktree | `worktree` |
| Prepare dependencies; operate the stack; run Playwright or verify in a browser, including after a rebase | `dev-stack` |
| Seed a demo registry | `seed-registry` |
| Run or test the legacy CORE app (`legacy/`, `apps/legacy-frontend`) locally | `legacy-stack` |
| Write, change, or review a Registries URS (`verification/registries/urs/`) | Read `services/registries/.claude/skills/prepare-urs/SKILL.md` |

For Registries PR titles, bodies, risk labels, and commit format, follow
[Work pull requests](/Users/philip/.config/skills.work/write-pr/references/work.md).

### Commands

Use the maintained `package.json` script for generation, migrations, builds,
and tests; pass supported arguments through that script. Read the script in
the affected workspace instead of copying a tool command from old context.
Use `dev` commands for worktrees and local stacks. When no package script
exists for an operation, follow the owning workflow's command.

### User Instructions

| When user says | What it means |
|----------------|---------------|
| "save to vault" | Write a markdown file to `/Users/philip/vaults/work/dev` |

### Verification and delivery

`verify-change` distinguishes follow-up edits from branch verification and owns
reuse of check results and push-hook exceptions. `coding-standards` selects
self-review or independent review by the affected behavior. `worktree` owns
coordination with other sessions writing the branch; `dev-stack` owns test
concurrency. Creating, pushing, or restacking a draft returns with the available
CI state unless I request monitoring through `finish-pr`.

### Service setup

`dev worktree create` prepares the new worktree for the backend and frontend
suites. Entering a worktree, rebasing, committing, and pushing do not by
themselves require dependency setup or service startup.

### Feature flags

When a feature is missing despite an enabled flag, read
[Feature-flag diagnosis](/Users/philip/.config/dev/context/ledidi-monorepo/feature-flags.md)
before changing code.

### Datadog

Open a Datadog link and confirm it returns results before putting it in a
comment, PR, or report. These URLs are easy to construct plausibly and wrong; a
link showing nothing costs more than no link.
