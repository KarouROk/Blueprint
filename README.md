# Blueprint

[![CI](https://github.com/KarouROk/Blueprint/actions/workflows/ci.yml/badge.svg)](https://github.com/KarouROk/Blueprint/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-1c3fa8)
[![License: PolyForm Noncommercial](https://img.shields.io/badge/license-PolyForm%20Noncommercial-1c3fa8)](LICENSE)

**Turn business rules into a checked contract that people and AI coding agents share.**

Blueprint describes a workflow (an order, a subscription, an approval, a support
ticket) as a structured specification: who can do what, in which state, under
which conditions. A deterministic engine checks it, simulates it and generates
test scenarios. Coding agents read the verified contract over MCP instead of
guessing from long prompts, and every pull request that changes a workflow is
checked before it merges.

[Documentation](docs/) · [Specification format](docs/spec-format.md) ·
[Pull request check](docs/pr-check.md) · [Roadmap](docs/roadmap.md) ·
[Security](SECURITY.md)

![The Blueprint editor simulating an order and refund workflow](docs/images/editor-simulation.png)

## Why Blueprint

AI coding agents struggle when business logic is buried in scattered docs and
ambiguous prompts: they invent edge cases, break workflows and implement the same
rule three different ways. Blueprint gives your team and your agents one source of
truth. Describe the actors, states, events and rules once; Blueprint checks the
description with deterministic code, and agents build against a contract that is
known to be correct.

Language models can help write a specification, but they never decide whether it
is correct. That is the engine's job.

## How teams use it

1. **Describe the workflow** in the visual editor, start from a template, or let
   the assistant draft it from plain English and review its changes as a diff.
2. **Check it.** Validation flags unknown references, invalid guards, ambiguous
   transitions, unreachable states and dead ends, each with a fix hint.
3. **Hand it to your agents.** Through MCP they read the specification, ask which
   events are allowed, simulate paths and fetch generated test scenarios.
4. **Guard every change.** The GitHub Action reviews pull requests that touch a
   workflow and fails the check when one has errors.

![Problems found in a draft specification, highlighted on the canvas](docs/images/editor-problems.png)

## Features

- **Visual editor.** Build workflows as a graph with live validation, a
  step-by-step simulator on the canvas, automatic layouts, undo and redo, export,
  and light and dark themes.
- **Dashboard and templates.** All workflows at a glance with shape previews, and
  validated templates for orders, billing, approvals, support and onboarding.
- **Deterministic validation.** Stable issue codes with paths and fix hints.
  Guards such as `refund_amount > 0 and refund_amount <= order_total` are parsed
  and type-checked, never executed.
- **Simulation and test scenarios.** Replay events with data and actors, and get
  paths that cover every reachable transition, ready to turn into tests.
- **AI assistant.** Drafts a specification from a description, checks it with the
  engine and repairs it until it is valid. Drafts are shown as a diff and change
  nothing until you apply them. Works with any OpenAI-compatible model, including
  a local one.
- **MCP server.** Lets coding agents list, read, validate, simulate and save
  specifications, and refuses to save one with errors.
- **Pull request check.** Annotates problems on the diff and keeps one summary
  comment up to date.
- **Teams.** The hosted version adds sign-in, shared workspaces, invitations and a
  saved version for every change.

![The workflow dashboard with the template gallery](docs/images/dashboard.png)

## Get started

Run Blueprint locally with Docker:

```bash
docker build -t blueprint https://github.com/KarouROk/Blueprint.git
```

```bash
docker run --rm -p 8000:8000 blueprint
```

Then open http://127.0.0.1:8000/app/. Two examples are included: a valid order
and refund workflow, and a subscription draft with deliberate mistakes.

To run from source you need [uv](https://docs.astral.sh/uv/) and Node.js 22:

```bash
git clone https://github.com/KarouROk/Blueprint.git
cd Blueprint
uv sync
(cd frontend && npm ci && npm run build)
uv run blueprint serve
```

## Command line

```console
$ blueprint validate specs/subscription_draft.json
specs/subscription_draft.json is invalid: 5 error(s), 3 warning(s), 0 note(s)
severity  code                      where                  message
error     UNKNOWN_ACTOR             transitions[8].actor   Transition 'resume' names unknown actor
                                                           'customr'.
                                                           Did you mean 'customer'?
warning   UNREACHABLE_STATE         states[4]              State 'paused' can never be reached from
                                                           the initial state.
...

$ blueprint simulate specs/order_refund.json \
    -e payment_succeeded,ship,deliver,request_refund \
    --context '{"order_total": 120, "days_since_delivery": 3}'
...
All events were applied. Final state: refund_requested
Next possible events: reject_refund
```

From a source checkout, prefix commands with `uv run`. `validate` exits with status 1 when it finds errors (or warnings, with
`--strict`), and `--json` gives machine-readable output. Run `blueprint --help`
for every command: `review`, `scenarios`, `mermaid`, `diff`, `schema`, `serve`,
`mcp` and `generate`.

## Check pull requests

```yaml
- uses: actions/checkout@v7
  with:
    fetch-depth: 0
- uses: KarouROk/Blueprint@v1.0.0
  with:
    paths: specs
```

Every pull request that changes a specification gets its problems annotated on
the diff and one summary comment. Run the same review locally with
`blueprint review --base origin/main`. See [docs/pr-check.md](docs/pr-check.md).

## Connect your coding agent

Add Blueprint to any MCP client:

```json
{
  "mcpServers": {
    "blueprint": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/Blueprint", "blueprint", "mcp", "--workspace", "specs"]
    }
  }
}
```

Agents get the tools `list_specs`, `get_spec`, `validate_spec`, `save_spec`,
`allowed_events`, `simulate`, `generate_test_scenarios` and `export_mermaid`,
every specification as a resource, and an `implement_workflow` prompt that asks
them to implement a specification and test it with the generated scenarios.

## AI assistant

The assistant is off until you choose a model. Copy `.env.example` to `.env` and
set:

```bash
BLUEPRINT_LLM_MODEL=gpt-4.1-mini
BLUEPRINT_LLM_API_KEY=...            # not needed for a local model
# BLUEPRINT_LLM_BASE_URL=http://localhost:11434/v1   # for Ollama
```

Then use the Assistant tab in the editor, or the terminal:

```bash
blueprint generate "Customers book a table, the restaurant confirms or declines..."
```

## Blueprint for teams

The local version is free for non-commercial use. A hosted version for teams,
with shared workspaces, invitations, version history and the assistant included,
is in early access: join the waitlist from the product page that `blueprint serve`
shows at `/`.

## Contributing

Bug reports and ideas are welcome in
[issues](https://github.com/KarouROk/Blueprint/issues). To work on the code, see
[CONTRIBUTING.md](CONTRIBUTING.md) and [docs/architecture.md](docs/architecture.md).

## Security

Please report vulnerabilities privately, as described in [SECURITY.md](SECURITY.md).

## License

Copyright © 2026 Karan Yadav. Blueprint is source-available under the
[PolyForm Noncommercial License 1.0.0](LICENSE). For commercial use, open an
issue to get in touch.
