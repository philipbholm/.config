---
name: legacy-stack
description: Run the legacy CORE app (legacy/ledidi-python and apps/legacy-frontend) on this Mac without AWS and test it end to end. Use when a task needs the legacy app in a browser, a legacy import or CDE call exercised for real, or legacy data checked in PostgreSQL.
---

# Legacy stack

`dev legacy up`, run inside the checkout under test, starts the legacy app
offline and prints the URL to open. `dev legacy --help` lists the other
actions. The first run installs Python and frontend dependencies and takes
several minutes.

## What is real

| Part | Runs as |
|------|---------|
| CDE, stats, `async_import`, the `async_service` import worker, file service | The checkout's Python code |
| Legacy frontend | The checkout's code, webpack dev server on port 3000 |
| Codelist service | The checkout's code, through `dev stack up codelist` |
| PostgreSQL | Local database `legacy_core_<checkout name>` |
| S3, SQS, SSM | moto server |
| Java project and user services | Fake, `~/.config/dev/legacy/shim.py` |
| Cognito | Locally signed tokens; every user has every permission |
| LaunchDarkly | Stub, `~/.config/dev/legacy/frontend/launchdarkly-stub.js` |

State every fake that the tested behavior passes through in the report. A
change in `legacy/ledidi-java` cannot be tested with this stack.

## Drive the app

Open `http://localhost:3000/offline-shell?path=/projects`. The page signs in
as `offline-user` and holds the app in an iframe with id `app`. Add
`&user=<name>` for another user.

In a browser tool, evaluate `~/.config/dev/legacy/frontend/browser-helper.js`
once per page load. It defines `T`: `T.open(path)`, `T.text()`,
`T.click(text)`, `T.upload(name, content)`, `T.pick(index, option)` for the
react-select dropdowns, and `T.net()`, which lists the requests the app sent
with their bodies and responses. Read `T.net()` after doing an action once in
the browser to learn a request's exact shape, then repeat variations through
the harness.

`dev legacy python` runs Python with `legacy_api` importable
(`~/.config/dev/legacy/harness/legacy_api.py`): `call` posts to CDE, stats,
`async_import` or the fake Java server with a valid token; `run_import`
uploads a file, starts an import and returns each transaction's final
response; `query` runs SQL.

Create a project through the fake Java server; `codelistEnabled` gives it a
codelist key:

```bash
dev legacy python -m legacy_api java \
  '{"method":"addProject","project":{"projectName":"Test"},"codelistEnabled":true}' /project_service
```

A "replace all" import in the browser is the fastest way to get variables and
entries into an empty project.

## Verify in the database

`dev legacy psql` opens the legacy database. Entries live in one table per
dataset, `datasettypedynamic_active_<id>`, with `_history_` and `_audit_`
siblings; `legacy_api.main_entry_table(project_id)` returns the main one. A
series has its own table, named by `dbTableName` in `datasettype.metadatajson`.
Import results are in `async_transactions.response_json`. Codelist records are
in the `codelists` table of the codelist service's database, stored as
plaintext with an `-encrypted` suffix.

## When a page or call fails

Find the cause in this order; the first three are faults of the stack, not of
the code under test.

1. **Fake Java shape.** `dev legacy logs shim-calls` marks a method the fake
   does not implement as `UNKNOWN`; it got an empty success response. Read the
   frontend's parser for that method under `apps/legacy-frontend/src/api`, add
   the method to `fake_java` in `shim.py`, then `dev legacy restart shim`.
   A crash in a parser for a known method means the fake's fields are wrong.
2. **Missing table or column.** `~/.config/dev/legacy/schema.sql` was
   converted from `legacy/ledidi-infrastructure/db/seed/schema_state.sql`, not
   produced by migrations, and it carries no column defaults. Fix the table in
   `schema.sql` and in the running database.
3. **Missing SSM parameter.** A `ParameterNotFound` in a service log means
   `seed_moto.py` needs the parameter.
4. Otherwise read `dev legacy logs <service>` and treat the failure as real.

To test a missing OAuth scope, write a part of the scope name into
`~/work/.dev-stacks/<checkout name>/legacy/denied-oauth-scopes` and restart
`shim` and the calling service. To test the codelist service being down, run
`dev stack down`, then `dev stack up codelist` afterwards.

## Finish

`dev legacy up` writes three files into the checkout and lists them in
`.git/info/exclude`: `apps/legacy-frontend/.envs/.env.offline` and the two
generated `codelist_pb2*.py` files. Leave them; they never show in
`git status`.

Report the running services and ports when the session ends with the stack up,
or stop it with `dev legacy down`.
