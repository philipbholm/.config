# Dev Scripts

Development commands for checkouts, package workspaces, stacks and agent tooling.

## Available Commands

Start with `dev --help`. Commands follow `dev <thing> <action>`; each group and
action supports `--help` without installing dependencies, starting services,
writing configuration, or removing data. The help text owns command usage.

A **checkout** is the main Git checkout or a worktree. A **workspace** is a
directory with its own `package.json`. A **stack** is the checkout's service processes
and their saved state.

There is no lint/build/test wrapper here. The monorepo's own `lefthook.yml` gates all six workspaces (services/registries, services/patient-bff, apps/registries-frontend, apps/patient-frontend, apps/shell, packages/components) on commit; for ad-hoc runs, call the underlying commands (`npm run build-ts`, `npx vitest run`, `npx biome check`) from the workspace you changed.

The [dev-stack skill](../skills.work/dev-stack/SKILL.md) owns the setup policy
and the recipes for GraphQL, proto, Prisma, and dependency changes.

`dev context render` updates only the current Ledidi checkout. Use
`--all-worktrees` to update the main checkout and all registered worktrees.
It also writes each checkout's `.watchmanconfig`, which git ignores through
`.git/info/exclude`. Every checkout skips its `node_modules` folders, and the
main checkout also skips `.worktrees` and `.claude/worktrees`. Watchman watches
each worktree as its own root. Without that, Watchman answers for a worktree
from the main checkout's watch, which skips the worktrees, and jest finds no
tests there. `dev worktree destroy` removes the worktree's watch.
`dev agent-config apply --profile work` selects machine-wide work configuration
explicitly; it is independent of repository context rendering.

`dev context show` reports the command's checkout, branch, saved stack slot,
rendered endpoints, and installed instruction and skill paths. It shows disk
state; an existing conversation may still carry earlier instructions.
`dev context check` checks the current Ledidi checkout's two rendered files,
global instruction links, shared skill installations, and explicit skill/document
references. It returns 1 for stale or broken context without repairing it.
Use `dev context render` to refresh rendered instructions after inspecting a failure.

`dev session search` searches user messages in local Claude Code and Codex logs.
It includes archived Codex sessions and worktrees, skips injected context and
sub-agent prompts, and collapses identical conversation copies across harnesses.
Results include the session ID, timestamp, recorded branch, checkout, and a
transcript path with a line number. `--branch` uses recorded metadata and excludes
messages where the branch was not recorded. `--ticket` matches a number or slug
in the user message; it does not query the tracker. Date filters are inclusive.

```bash
dev session search 'dashboard' --repo ~/work/ledidi-monorepo --since 2026-09-01
dev session search --ticket 42 --harness codex --json
dev context show --json
dev context check
```

All commands are available to Claude Code, Codex, Cursor Agent, and terminals
through the installed `dev` entrypoint. Session search reads Claude Code and
Codex formats only; Cursor transcript parsing is not supported. Historical
conversation text is evidence, not current instructions or authorization.
The search is local and creates no transcript cache.

Validate setup scope without installing dependencies or starting services:

```bash
node --test dev/tests/*.test.mjs
python3 -B dev/tests/session-search.test.py
python3 -B dev/tests/stack.test.py
python3 -B dev/tests/test-e2e.test.py
python3 -B dev/tests/node-version.test.py
```

## Node versions

Every npm, npx and service command that `dev` runs in a workspace gets that
workspace's Node version first on `PATH`. The rest of the `dev` run keeps the
caller's `PATH`, so `dev test e2e --shell` runs registries on Node 26 and
Playwright on Node 24. `lib/node_version.py` chooses the version, and
`lib/node.sh` calls it from the shell scripts:

1. The requirement is the workspace's `.nvmrc`, else `engines.node` in its
   `package.json`. `apps/shell` has neither and uses the requirement of
   `apps/registries-frontend`. Other workspaces without one keep the `PATH` node.
2. The version is the highest one under `~/.nvm/versions/node` that satisfies
   the requirement (`~24.22.1`, `>=26.13.0`, `^24.1.0`, `24`, `24.x`, exact
   versions, `||` and space-separated comparators).
3. When none satisfies it, `nvm install` installs one (`~24.22.1` installs
   `24.22`, `>=26.13.0` installs `26`). When nvm is missing or fails, the
   command stops and names the workspace, the requirement and the install command.

Each workspace logs one line, for example
`apps/registries-frontend: Node v24.22.1 for ~24.22.1 (package.json engines)`.

## `dev legacy` — Legacy CORE app without AWS

`dev legacy up`, run inside a Ledidi checkout, starts the legacy CORE app
offline: the checkout's Python services, import worker, frontend and codelist
service, with moto for S3, SQS and SSM. The Java project and user services,
Cognito and LaunchDarkly are fakes in `dev/legacy/`. `dev legacy --help` lists
the actions, and the `legacy-stack` skill covers testing with it.

The ports are fixed (frontend 3000, fake Java 5601, moto 5600, CDE 6969, stats
6970, `async_import` 6971), so one legacy stack runs at a time. Each checkout
has its own database, `legacy_core_<checkout name>`, and its state in
`~/work/.dev-stacks/<checkout name>/legacy`. The Python environment is shared
in `~/work/.dev-stacks/.legacy-venv`.

## `dev stack` — Unified Dev Stack Manager

Run registries Playwright tests through `dev test e2e`:

```bash
dev test e2e --shell -- dashboard/dashboard.spec.tsx --workers=1
dev test e2e -- --project=chromium
```

Prepare frontend dependencies first (`apps/registries-frontend`, and `apps/shell`
for shell tests). The command starts registries, codelist, patient-bff and the
S3 mock, supplies matching URLs to the browser and fixture setup, and checks
GraphQL before frontend startup. Preview ports must be free; `dev test --help`
lists their allocation.

| Variable | Value for slot N |
|----------|------------------|
| `E2E_API_URL` | `http://localhost:4006+N00/graphql` |
| `E2E_CODELIST_API_ADDRESS` | `localhost:50005+N00` |
| `PATIENT_BFF_URL` | `http://localhost:4010+N00` |
| `FRONTEND_BASE_URL` | `http://localhost:3004+N00`, or `3010+N00` with `--shell` |

The survey specs open the code link that registries returns, and registries
builds that link from its `PATIENT_BFF_PUBLIC_URL`. The stack sets it to the
slot's patient-bff, so a registries process started before patient-bff joined
the stack links to `localhost:4010` until it restarts.

`dev stack` runs a checkout's services as processes on this Mac. No Docker is
involved. `dev stack --help` lists the actions.

### Shared services

| Service | Where | Started by |
|---------|-------|------------|
| PostgreSQL 17 (Homebrew `postgresql@17`) | localhost:5432, data in `~/work/.dev-stacks/.shared/postgres` | the first `dev stack up` |
| Admin mock (`dev/admin-mock`) | GraphQL :4054, gRPC :50004 | `dev stack up` of registries |
| S3 mock (Adobe S3Mock 5.2.3) | HTTP :9090, HTTPS :9191, files in `~/work/.dev-stacks/.shared/s3mock/data` | `dev stack up s3mock` |
| Mock Helsenorge OIDC IdP (`services/patient-bff/mock-idp`) | HTTPS :9443 | `dev stack up` of patient-bff |

They keep running until the machine restarts; `dev stack down` leaves them
running. The PostgreSQL cluster runs with
`fsync`, `synchronous_commit` and `full_page_writes` off: its data is
disposable, and migrations and test resets run faster without them. Text
sorts with the ICU locale `en-US-u-ka-shifted`, which ignores punctuation like
the glibc `en_US.utf8` that CI and the tests expect.

### Per-checkout services

| Service | Base port | Command it runs |
|---------|-----------|-----------------|
| `registries` | GraphQL 4006, gRPC 50006 | the steps of `npm run dev` in `services/registries`, started directly |
| `registries-frontend` | 3003 | `npm run generate`, then `vite dev --config vite.config.stack.ts` |
| `codelist` | GraphQL 4005, gRPC 50005 | `npm run dev` in `services/codelist` |
| `patient-bff` | 4010 | `npm run dev` in `services/patient-bff`; starts registries first |
| `patient-frontend` | 3015 | `npm run generate`, then `vite dev --config vite.config.stack.ts`; starts patient-bff first |

The stack changes how the registries services and the two Vite frontends
run, without changing a tracked file:

- `registries` runs generate and migrate, then starts the `generate:watch` and
  `dev:watch` nodemon commands from `package.json` directly, with no `npm`
  process waiting above each one. The server restarts when `src` changes and
  once after each schema-triggered generate; the generated code that a test
  run rewrites no longer restarts it. When the registries `dev`,
  `generate:watch` or `dev:watch` scripts change shape, the stack falls back
  to `npm run dev`.
- `registries-frontend` and `patient-frontend` load `vite.config.stack.ts`,
  which the stack writes next to each `vite.config.ts` and lists in
  `.git/info/exclude`. It is the
  repository's config without `vite-plugin-checker`, whose `tsc --watch`
  used about 1.2 GB per stack. Type errors no longer appear in the browser
  overlay; `npx tsc --noEmit` and the pre-push hook report them.

The main checkout uses slot 0 and the base ports. A worktree gets slot 1-9 and
adds `slot × 100` to every port. The environment comes from the service's
`environment:` list in the checkout's `docker-compose.yml`, with hosts, ports
and database names replaced by this checkout's values. Logs, pid files and
the slot live in `~/work/.dev-stacks/<checkout-id>/`.

### Databases and test data

Each checkout owns `registries_<id>`, `registries_test_<id>` and, when codelist
or patient-bff runs, `codelist_<id>` or `patient_bff_<id>`, where `<id>` is the
checkout ID with `-` replaced by `_`. patient-bff migrates its database itself
when it starts.

A new checkout's database is copied from a template. The template's name holds
a hash of `services/registries/prisma/migrations`:

1. `registries_seed_<hash>` holds the migrations plus the Analysis test
   registry. A copy takes about a second.
2. Without it, `registries_tpl_<hash>` holds the migrations only. The first
   checkout with that hash builds it, seeds its own copy through
   `~/work/scripts/create-registry.ts`, then saves the result as
   `registries_seed_<hash>` for the next checkout.

`dev stack up` and `dev stack prepare` write `services/registries/.env.test.local`,
so `npm run test` in `services/registries` uses `registries_test_<id>`.

### Dependencies

`dev stack up` compares each service's `node_modules/.package-lock.json` with
its `package-lock.json` and installs only when they differ. Installs are
cached in `~/work/.dev-stacks/.shared/node_modules`, keyed by the lockfile
hash, and copied with an APFS directory clone, which takes about a second:

| The checkout has | `dev stack up` does |
|------------------|---------------------|
| `node_modules` matching the lockfile | nothing |
| no `node_modules`, and a cache entry for the lockfile | clones the cache entry |
| no `node_modules`, and no cache entry for the lockfile | clones the newest cache entry, then `npm install` adds the packages that differ |
| `node_modules` for another lockfile | `npm install` adds the packages that differ |

`npm ci` runs only when that `npm install` fails or leaves the tree different
from the lockfile. `dev stack up` restores `package-lock.json` if `npm install`
rewrote it. Each service runs `npm run generate` itself when it starts.

`dev stack prepare` does the same installs for registries and
registries-frontend without starting them, then runs their generate scripts
and starts PostgreSQL. `dev worktree create` runs it, so a new Ledidi worktree
runs both suites at once.

### Automatic cleanup

The launch agent `com.philip.dev-stack-reap` runs `dev stack reap` every 15
minutes and logs to `~/work/.dev-stacks/.shared/reap.log`. It:

- stops a stack that has had no open connection on its frontend or GraphQL
  port for two hours (`DEV_STACK_IDLE_SECONDS` overrides the limit);
- removes the stack state and databases of checkouts that no longer exist;
- drops template databases that no checkout's migrations use;
- removes cached `node_modules` that no checkout's lockfile uses, keeping the
  newest per workspace.

`dev stack reap --dry-run` prints what it would do.

### S3 mock

Registries stores uploaded files, exports and imports in S3, and the browser
uploads to presigned URLs on `localhost:9090`. Neither `dev stack up` nor
registries starts the S3 mock; start it with `dev stack up s3mock` before a
file upload, export or import journey. `dev test e2e` starts it.

The mock runs the S3Mock jar from Maven Central on a Temurin 25 Java runtime
from Adoptium. The first start downloads both into
`~/work/.dev-stacks/.shared/s3mock` and refuses a file whose SHA-256 differs
from the sum pinned in `lib/stack.py`. It creates the buckets listed in the
`s3mock` service of the checkout's `docker-compose.yml`, keeps its files
across restarts, and logs to `~/work/.dev-stacks/.shared/s3mock.log`.

### Patient services

`patient-bff` runs per checkout on port 4010 plus the slot offset, against the
slot's registries gRPC port and its own `patient_bff_<id>` database. Its
environment is the `patient-bff` service of `docker-compose.yml`, overlaid with
`docker-compose.e2e-patient.yml` and `mock-idp/e2e-patient-bff.env`: the local
Helsenorge client-assertion signer replaces AWS KMS, so no AWS login is needed.

patient-bff reads the Helsenorge OIDC discovery document when it boots, so the
stack first starts the mock IdP from `services/patient-bff/mock-idp` of the
starting checkout on `https://localhost:9443`. One mock serves every slot, and
it logs to `~/work/.dev-stacks/.shared/mock-helsenorge-oidc.log`. The mock only
accepts the callback `http://localhost:4010/uthopp/callback`, so a Helsenorge
login (`/uthopp`) completes only on slot 0. Survey code links (`/code/start`)
work on every slot.

`patient-frontend` runs per checkout on port 3015 plus the slot offset. Its
environment is the `patient-frontend` service of `docker-compose.yml`, with
`VITE_API_BASE_URL` and `VITE_GRAPHQL_URI` pointed at the slot's patient-bff.
The browser calls patient-bff directly, and patient-bff allows the patient
frontend's origin and sends patients back to it.

`dev stack up --all` starts every per-checkout service and the S3 mock: the
Trials stack behind the shell, registries and its frontend, codelist, and both
patient services.

## Installation and compatibility

Both profiles link `~/bin/dev` to `dev/dev.sh`. Browser tooling is available on
personal machines too; the work profile installs Ledidi's stack dependencies.
Add new actions to the dispatcher and its help instead of creating another
top-level command. Scripts work in non-interactive shells for all three agents.

The terminal aliases `wt-up`, `wt-down`, `setup-stack`, `tunnel`, `sync-context`,
`sync-agent-configs`, and `browser` remain wrappers. Their help is safe too.
The old `dev start` alias now follows `dev stack up`, including readiness,
seeding and context updates; there is only one startup workflow.

Existing stack directories and saved slots retain their values.

Harness notification hooks remain separate: `claude-notify.sh`,
`codex-notify.sh`, and `cursor-notify.sh`. `mcp-datadog.sh` and `admin-mock/`
keep their integration-specific names. `python3 dev/claude-usage.py --help`
describes the Claude-only usage viewer.
