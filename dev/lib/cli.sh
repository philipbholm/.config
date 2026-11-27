#!/bin/bash
set -euo pipefail

dev_cli_error() {
    echo "Error: $1. See dev --help." >&2
    exit 2
}

dev_help_if_requested() {
    local topic=$1
    shift
    local argument
    for argument in "$@"; do
        case "$argument" in
            --) return 0 ;;
            --help|-h) dev_help "$topic"; exit 0 ;;
        esac
    done
}

dev_help() {
    case "$1" in
        dev)
            cat <<'HELP'
Usage: dev <thing> <action> [arguments]

  worktree create <name> <branch> [start-point]  Create a checkout ready for tests
  worktree destroy                            Delete this worktree and its stack data
  workspace prepare <workspace> ...           Install dependencies and generate types
  story <slot>                                Start Storybook for a checkout slot
  test e2e [--shell] -- [arguments]            Run registries E2E with this stack's URLs
  stack up [services...]                      Start this checkout's services
  stack down                                  Stop services; keep databases
  stack destroy [--yes]                       Delete services, databases and slot
  stack list                                  List running stacks across checkouts
  stack expose                                Publish this stack through public tunnels
  legacy up                                   Start the legacy CORE app offline for this checkout
  legacy down                                 Stop the legacy services; keep the database
  legacy ps | logs <service>                  Show legacy services or one service's log
  legacy restart <service...>                 Restart legacy services
  legacy python | psql                        Run the legacy Python harness or psql on its database
  legacy destroy                              Stop the services and drop the legacy database
  context render [--all-worktrees]             Render this checkout's agent instructions
  context show                               Show checkout, ports and agent instruction paths
  context check                              Check rendered context and shared skill links
  session search [text] [--repo path]          Search local Claude Code and Codex user messages
  agent-config apply --profile work           Apply work configuration to installed agents
  browser launch-debug                        Launch the separate debug browser on :9222

Use dev <thing> --help or dev <thing> <action> --help for details.
Help never starts services, installs dependencies, or writes configuration.
HELP
            ;;
        legacy)
            cat <<'HELP'
Usage: dev legacy <action> [arguments]

Run the legacy CORE app from this checkout without AWS. The Python services,
the frontend and the codelist service are the checkout's own code. S3, SQS and
SSM are a local moto server. The Java project and user services, Cognito and
LaunchDarkly are fakes in ~/.config/dev/legacy. One legacy stack runs at a
time: the ports are fixed.

  up        Install what is missing, start codelist through dev stack, then
            moto, the fake Java server, CDE, stats, async_import, the import
            worker and the frontend. Prints the URL to open.
  down      Stop the legacy services. The database and the codelist service stay.
  setup     Install Python and frontend dependencies and generate the codelist
            gRPC client, without starting anything.
  ps        Show which legacy services run.
  logs <service>
            Print the end of a log: moto, shim, cde, stats, async_import,
            worker or frontend. shim-calls lists every fake Java call.
  restart <service> ...
            Restart the named services.
  python [arguments]
            Run the legacy Python environment, with the API harness in
            ~/.config/dev/legacy/harness importable as legacy_api.
  psql [arguments]
            Open psql on this checkout's legacy database.
  destroy   Stop the services, drop the legacy database and delete its state.
HELP
            ;;
        story)
            cat <<'HELP'
Usage: dev story <slot>
       story <slot>

Start registries Storybook in the checkout assigned to slot 1-9. Slot 0 uses
the main checkout. Missing frontend dependencies are prepared on the first run.
The default port is 6009 plus the slot; an occupied port advances to the next
free port. Storybook stays in the foreground, and Ctrl-C stops it.
HELP
            ;;
        worktree|worktree-create|worktree-destroy)
            cat <<'HELP'
Usage: dev worktree create <name> <branch> [start-point]
       dev worktree destroy

Create fetches origin and places the checkout in <repo>/.worktrees/<name>.
Existing local branches keep their commits, a branch that exists only on
origin tracks it, and a new branch starts at start-point or origin's default
branch (origin/master). Without an origin remote, a new branch starts at HEAD.
A Ledidi checkout receives AGENTS.md and then runs dev stack prepare, so its
tests run at once and dev stack up starts the browser stack without installs.
When prepare fails, the worktree exists and the command exits 1.

Destroy acts on the current worktree. It removes the checkout and its stack,
including its databases and saved port slot. The Git branch remains.
It refuses the main checkout and worktrees with uncommitted changes.
HELP
            ;;
        workspace|workspace-prepare)
            cat <<'HELP'
Usage: dev workspace prepare <workspace> [workspace ...]

A workspace is a directory with its own package.json, such as services/registries.
Paths are relative to the checkout root. Only named workspaces are prepared.
Install with npm ci when a lockfile exists, otherwise npm install without a
lockfile. Then run each selected workspace's generate script, if present.
No services are started. With no workspace arguments, nothing is prepared.
HELP
            ;;
        test)
            cat <<'HELP'
Usage: dev test e2e [--shell] -- [Playwright arguments]

Start registries, codelist, patient-bff, the shared S3 mock and their
dependencies. Check GraphQL readiness and run the registries package's
test:e2e script. --shell selects test:e2e:shell. Arguments after -- go to
Playwright unchanged. Browser requests and fixture setup use this checkout's
API URL, codelist gRPC address (E2E_CODELIST_API_ADDRESS) and patient-bff URL
(PATIENT_BFF_URL), overriding inherited variables. Survey code links come from
registries, so registries must have started with this stack's patient-bff URL. Preview ports are 3004 and (with --shell) 3010 plus
the stack slot offset. Occupied preview ports fail before frontend startup.
Prepare frontend dependencies first with dev workspace prepare; this command
does not install packages. All three agent harnesses use the same command.
HELP
            ;;
        stack)
            cat <<'HELP'
Usage: dev stack <action> [arguments]

Services run as processes on this Mac. All checkouts share one PostgreSQL on
localhost:5432, one MySQL on localhost:3336 (for admin), one admin mock on
ports 4054 and 50004 (for registries), one S3 mock on ports 9090 and 9191, and
one mock Helsenorge OIDC IdP on port 9443 (for patient-bff).

  up [--slot N] [--all] [services...]
      Start services and wait until they are ready. Services: registries,
      registries-frontend, codelist, spicedb, auth, admin, local-file-server,
      studies, shell, patient-bff, patient-frontend, s3mock for the shared S3
      mock, and postgres for the database alone. A service starts the services
      it needs: shell starts the whole Trials, settings and internal-admin
      stack, patient-bff starts registries and mock-helsenorge-oidc, and
      patient-frontend starts patient-bff. --all starts every service and
      s3mock. No services means registries and
      registries-frontend; file uploads and exports also need s3mock. The
      first start for a set of migrations builds a template database; later
      checkouts copy it with the Analysis test registry already seeded. The
      first admin start seeds the test users, customers and workspaces. Also
      writes services/registries/.env.test.local for the backend suite. Needs
      brew install mysql@8.0 go authzed/tap/spicedb authzed/tap/zed for the
      Trials services. The first s3mock start downloads the S3Mock jar and a
      Java runtime, both checked against pinned SHA-256 sums.
      --slot selects worktree slot 1-9.
  prepare  Make this checkout ready for tests without starting services: start
      PostgreSQL, write services/registries/.env.test.local, install
      registries and registries-frontend dependencies from the cache, and run
      their generate scripts. dev worktree create runs it for Ledidi.
  down     Stop this checkout's services; keep its databases. stop is an alias.
      The shared services and mocks, including the S3 files, keep running.
  destroy [--yes]
      Stop the services and delete this checkout's databases and slot.
      Prompts in a terminal; requires --yes for non-interactive execution.
  list     List running stacks across checkouts; works outside a repository.
  ps       Show this checkout's services and the shared mocks, with ports and logs.
  logs [-f] [-n N] [services...]
      Print service logs; -f follows them. s3mock and mock-helsenorge-oidc
      print the shared mock logs.
  restart [services...]
      Restart services; no services means the running ones. s3mock and
      mock-helsenorge-oidc restart the shared mock for every checkout.
  psql [--test] [psql arguments]
      Open this checkout's database, or its test database with --test.
  reap [--dry-run]
      Stop stacks idle for two hours, and delete the stack data and databases
      of checkouts that no longer exist, plus unused template databases.
      A launch agent runs this every 15 minutes.
  expose   Publish this stack's frontend and API through public tunnels.
HELP
            ;;
        stack-expose)
            cat <<'HELP'
Usage: dev stack expose

Expose this checkout's frontend and API to the public internet through
Cloudflare tunnels. Requires a running stack and cloudflared.
Restarts registries and the frontend with tunnel URLs while running; restores
their configuration when stopped. Keep this command running; Ctrl-C closes it.
HELP
            ;;
        context|context-render)
            cat <<'HELP'
Usage: dev context render [--all-worktrees]
       dev context show [--json]
       dev context check

Render AGENTS.md from the Ledidi template with stack ports. Also install the
post-checkout hook that renders AGENTS.md into each new worktree, whichever
tool creates it.
Each checkout also gets a .watchmanconfig that skips its node_modules folders;
the main checkout's also skips the worktree folders. Watchman watches each
worktree as its own root, so jest finds the worktree's tests.
By default, update only the current Ledidi checkout. --all-worktrees updates
the main checkout and all registered Ledidi worktrees. Starts no services.
Show reports the command's actual checkout and installed instruction/skill paths.
Check reports stale rendered files and broken shared links; exit 1 means a problem.
Show and check do not rewrite context, install skills, or start services.
HELP
            ;;
        session)
            cat <<'HELP'
Usage: dev session search [text] [--repo path] [--branch name] [--ticket id]
                          [--since YYYY-MM-DD] [--until YYYY-MM-DD]
                          [--harness all|claude|codex] [--limit N] [--json]

Search local user messages for the current repository, including worktrees and
archived Codex sessions. No network access. Use search --help for filter details.
The command runs from Claude Code, Codex, Cursor Agent, or a terminal; it reads
Claude Code and Codex transcript formats only.
HELP
            ;;
        agent-config|agent-config-apply)
            cat <<'HELP'
Usage: dev agent-config apply --profile work

Merge tracked base configuration with work overlays and replace the installed
Claude, Codex and Cursor configuration files. Keep changed regular files as
.bak backups. The work profile must be selected explicitly.
HELP
            ;;
        browser|browser-launch-debug)
            cat <<'HELP'
Usage: dev browser launch-debug

Launch Chrome (or Brave) with a separate persistent debug profile on :9222.
Leave an existing listener running. BROWSER_APP can select another Chromium binary.
This is not the in-app browser and does not use your regular browser profile.
HELP
            ;;
        *) dev_cli_error "unknown help topic: $1" ;;
    esac
}
