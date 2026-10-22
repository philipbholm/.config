---
name: coding-standards
description: Apply work-repository coding standards before recommending a design, changing code, or reviewing code. Load only the references relevant to the behavior and affected consumers.
---

# Apply coding standards

These are the shared engineering and review standards for work repositories.
They define shared requirements. Repository context selects each service's
architecture, APIs, and local conventions; registries-specific mechanisms
below apply only to registries. A conflict in a security or data invariant
needs resolution, not an exemption inferred from nearby code.

Before reviewing code, read
[Review quality](/Users/philip/.config/skills.work/coding-standards/references/review-quality.md).

## Select the references

Apply the baseline below to every code change. Before recommending a design,
changing code, or performing a review pass, read every reference whose condition
matches the behavior, inputs, or affected consumers, not just the edited paths.
Include test-only changes and revisit the selection when the scope changes. Inspect
callers and data flow before excluding a topic whose relevance is unclear.

| Condition | Reference |
|-----------|-----------|
| TypeScript types, schemas, validation, or configuration parsing | [TypeScript and validation](references/typescript.md) |
| Services, handlers, use cases, APIs, events, or persistence | [Backend and architecture](references/backend.md) |
| UI components, hooks, forms, translations, styles, accessibility, or client state | [Frontend](references/frontend.md) |
| Authorization, tenant scope, sensitive data, audit, deletion, trust boundaries, configuration, dependencies, or external data sharing | [Security and privacy](references/security-and-privacy.md) |
| Application behavior, data formats, mutations, failures, concurrency, migrations, compatibility, or shutdown | [Correctness and reliability](references/correctness-and-reliability.md) |
| Application behavior, tests, or stories, including assessing missing coverage | [Testing](references/testing.md) |
| CI, deployment, infrastructure, scripts, or source-processing services | [Infrastructure](references/infrastructure.md) |
| Registry analysis definitions, datasets, aggregates, or dashboard result rendering | [Registry analytics](references/registry-analytics.md) |
| AI prompts, tool schemas, tool execution, or model conversation history | [Agent tools](references/agent-tools.md) |

Before planning PR scope or reviewing PR titles and descriptions, load
`write-pr`. Before reviewing commit-message style, load `write-commit`.

## Review scope

Self-review the final diff for every implementation. That is sufficient for
mechanical renames, test readability, and small presentation changes with no
changed security or data contract. Use `code-review` for substantial behavior
changes, authorization, tenant isolation, sensitive data handling, migrations,
or when the user requests an independent review. An explicit review request
still follows its requested review workflow. Apply this rule to PR creation and
spec implementation as well as ordinary edits.

## Engineering baseline

- Security, privacy, test coverage, and test quality do not bend for incomplete
  features. Put incomplete work behind a feature flag.
- Fix the root cause and strengthen the test, type, lint rule, or harness that
  could have caught the failure. Do not normalize flaky tests, recurring errors,
  or known anti-patterns as background noise.

## Security and data baseline

- Enforce authorization on the server before any protected data access or side
  effect. Frontend visibility and masking are usability controls, not security.
- Do not put patient data, credentials, tokens, or secrets in application logs,
  error messages, analytics, tracing, metrics labels, URLs, or source maps.
- Secrets stay outside source, generated artifacts, logs, client bundles, and
  test fixtures.
- Validate domain invariants in the application layer so every transport and
  ingestion path receives the same protection.

## Design baseline

Before recommending a use-case shape, name, migration, test helper, or UI
interaction, inspect two or three comparable examples in the affected service
when available. Show the closest example and explain any proposed departure.
If no comparable example exists, say so. Compare with another service, such as
studies, when the task calls for that comparison.

For Registries design recommendations and implementation, use
[Registries examples](references/registries-examples.md) to locate relevant
patterns in the current checkout. Compare the final code with the selected
examples too, including shared behavior already supplied by their dependencies.
A design question needs this comparison, not a full diff review.

- Prefer concrete code. Duplicate code once before you share it. Introduce a
  helper, constant, props object or abstraction only when a third real case
  establishes a shared shape and sharing it makes the code easier to maintain.
  This threshold applies within a file too. A private same-file function that
  moves a branch out of the high-level flow is a readability extraction, not
  sharing, and needs no third case. Existing shared components need no three
  callers. Three cases permit abstraction; they do not require it. Remove
  middle layers that only rename or delegate a call.
- Place behavior and data with the domain concept that owns them. Keep display
  formatting and presentation sorting in the frontend.

## Code style and organization

- Choose descriptive domain names. Avoid generic `data`, `info`, and `item`, and
  spell words out instead of inventing abbreviations.
- Use named arguments when adjacent identifiers or options are easy to swap.
- Name lookup maps `valueByKey`, using the domain nouns. Keep an operation's
  name consistent across layers unless a real domain distinction requires a
  different name.
- Name functions for their result or action: `get` guarantees a result, `find`
  may return none, `resolve` transforms, and `check` answers a boolean.
- Name conversion functions `sourceToTarget`. New application-owned boolean
  props start with `is` or `has`; preserve library and generated API names.
- Prefer early returns and a flat main path. Extract a branch when its body hides
  the high-level flow.
- New general files use kebab-case. Hooks and GraphQL operations follow their
  established repository naming conventions.
- Use the repository path alias for deep imports. Import source modules directly
  and do not create barrel files for application code.
- Remove dead code, unused dependencies, abandoned files, debug output, and
  scaffolding before review.
- Do not add a helper, interface, wrapper, dependency, or abstraction for one
  hypothetical consumer.
- Write a value where it is used. A long class string, props object or literal
  that is used once stays inline; length alone is no reason for a constant.
- Follow nearby conventions for the order of declarations within a file.
- Inline a props type unless it is shared, semantically meaningful, or too large
  to read at the function boundary.
- A file that becomes difficult to navigate should split along cohesive
  responsibilities, not an arbitrary line count.
