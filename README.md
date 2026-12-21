# Blueprint

[![CI](https://github.com/KarouROk/Blueprint/actions/workflows/ci.yml/badge.svg)](https://github.com/KarouROk/Blueprint/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-1c3fa8)
[![License: PolyForm Noncommercial](https://img.shields.io/badge/license-PolyForm%20Noncommercial-1c3fa8)](LICENSE)

**Turn business rules into a checked contract that people and AI coding agents share.**

Blueprint describes a workflow (an order, a subscription, an approval, a support
ticket) as a structured specification: who can do what, in which state, under
which conditions. A deterministic engine checks it, flags invalid transitions and
unreachable states, simulates it and generates test scenarios. Agents read the
verified contract over MCP instead of guessing from long prompts, and every pull
request that changes a workflow is checked before it merges.

It works two ways:

- **Locally, for free.** A visual editor, CLI, REST API and MCP server on a folder
  of JSON files. No account needed.
- **Hosted, for teams.** Sign-in, shared workspaces, invitations, a version kept
  on every save, the assistant included, and a per-seat Team plan through Stripe.
  It runs on one container and a Supabase project ([deploy it](#deploy-for-a-team)).

![The Blueprint editor simulating an order and refund workflow](docs/images/editor-simulation.png)

## Why Blueprint?

AI coding agents struggle when business logic is buried in scattered docs or long,
ambiguous prompts. The result is hallucinated edge cases, broken workflows and the
same rule implemented three different ways. Blueprint gives humans and agents a
single source of truth: you describe the actors, states, events and rules of a
workflow once, Blueprint checks that description with deterministic code, and
agents read the verified contract through MCP instead of guessing.

Language models are welcome to help write a specification, but they never decide
whether it is correct. That is the engine's job.

## Features

- **Specification format.** Workflows as JSON state machines: states, events,
  transitions, actors, typed variables, guards and invariants. Defined with
  Pydantic and published as a JSON Schema ([format](docs/spec-format.md)).
- **Safe guard language.** Guards such as `refund_amount > 0 and refund_amount <= order_total`
  are parsed and type-checked against the declared variables, never `eval`ed.
- **Deterministic validation.** Stable issue codes with paths and fix hints:
  unknown references, invalid guards, ambiguous transitions, transitions out of
  final states, unreachable states, dead ends and more.
- **Simulation.** Replay events with data and actors, see which events are allowed
  next, and catch rule violations along the way.
- **Test scenarios.** Paths through the workflow that cover every reachable
  transition, ready to turn into tests.
- **Visual editor.** Build workflows as a graph, with live validation, a step-by-step
  simulator on the canvas, layouts, undo and redo, export, and light and dark themes.
- **MCP server.** Lets coding agents list, read, validate, simulate and save
  specifications, and refuses to save one that has errors.
- **AI assistant.** A LangGraph loop drafts a specification from plain English, then
  validates it and repairs it with the engine's feedback. It works with any
  OpenAI-compatible model, including a local Ollama.
- **Evaluation harness.** Scores the assistant on benchmark cases for validity and
  coverage of the expected states and transitions.
- **Dashboard and templates.** All workflows at a glance with shape previews,
  plus five validated templates to start from.
- **Reviewable AI drafts.** The assistant streams its progress and shows its draft
  as a diff on the canvas; nothing changes until you apply it.
- **Pull request check.** A GitHub Action that validates changed specifications,
  annotates problems on the diff and keeps one summary comment up to date.
- **Teams and billing.** Hosted mode adds sign-in by email link or GitHub,
  organisations, one-time invitation links and Stripe subscriptions per seat.

![Problems found in a draft specification, highlighted on the canvas](docs/images/editor-problems.png)

![The workflow dashboard with the template gallery](docs/images/dashboard.png)

## Quick start

You need [uv](https://docs.astral.sh/uv/) and, for the editor, Node.js 22.

```bash
git clone https://github.com/KarouROk/Blueprint.git
cd Blueprint
uv sync
```

Build the editor once, then start the server:

```bash
(cd frontend && npm ci && npm run build)
uv run blueprint serve
```

Open http://127.0.0.1:8000. The `specs/` folder contains two examples: a valid
order and refund workflow, and a subscription draft with deliberate mistakes.

Or run everything in Docker:

```bash
docker build -t blueprint .
docker run --rm -p 8000:8000 blueprint
```

## Command line

```console
$ uv run blueprint validate specs/subscription_draft.json
specs/subscription_draft.json is invalid: 5 error(s), 3 warning(s), 0 note(s)
severity  code                      where                  message
error     UNKNOWN_ACTOR             transitions[8].actor   Transition 'resume' names unknown actor
                                                           'customr'.
                                                           Did you mean 'customer'?
warning   UNREACHABLE_STATE         states[4]              State 'paused' can never be reached from
                                                           the initial state.
...

$ uv run blueprint simulate specs/order_refund.json \
    -e payment_succeeded,ship,deliver,request_refund \
    --context '{"order_total": 120, "days_since_delivery": 3}'
...
All events were applied. Final state: refund_requested
Next possible events: reject_refund
```

`validate` exits with status 1 when it finds errors (or warnings, with `--strict`),
so it can gate a CI pipeline. Add `--json` for machine-readable output. Run
`blueprint --help` to see every command: `review`, `scenarios`, `mermaid`, `diff`, `schema`,
`serve`, `mcp`, `generate` and `eval`.

## Check pull requests

Add Blueprint to a repository's GitHub Actions and every pull request that changes a
workflow specification gets checked: problems are annotated on the diff, the
pull request gets one summary comment that stays up to date, and the check fails
when a specification has errors.

```yaml
- uses: actions/checkout@v7
  with:
    fetch-depth: 0
- uses: KarouROk/Blueprint@main
  with:
    paths: specs
```

Run the same review locally with `blueprint review --base origin/main`. See
[docs/pr-check.md](docs/pr-check.md).

## Use it from an AI coding agent

Blueprint speaks the [Model Context Protocol](https://modelcontextprotocol.io).
Add it to any MCP client's configuration:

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

The agent gets these tools: `list_specs`, `get_spec`, `validate_spec`, `save_spec`,
`allowed_events`, `simulate`, `generate_test_scenarios` and `export_mermaid`. It
also gets each specification as a resource and an `implement_workflow` prompt that
asks it to implement a specification and test it with the generated scenarios.

## AI assistant

The assistant is off until you name a model. Copy `.env.example` to `.env` and set:

```bash
BLUEPRINT_LLM_MODEL=gpt-4.1-mini
BLUEPRINT_LLM_API_KEY=...            # not needed for a local model
# BLUEPRINT_LLM_BASE_URL=http://localhost:11434/v1   # for Ollama
```

Then use the Assistant tab in the editor, or the terminal:

```bash
uv run blueprint generate "Customers book a table, the restaurant confirms or declines..."
uv run blueprint eval            # score the assistant on evals/cases.json
```

## How it works

```text
 Visual editor (Next.js)    CLI     AI coding agents
          |                  |            |
     FastAPI API             |       MCP server
          \__________________|____________/
                             |
          Deterministic engine: validate, simulate,
          scenarios, diff, Mermaid export
                             |
          Specification models (Pydantic) + safe expressions

 LangGraph assistant: draft with a model -> validate with the engine -> repair
```

Every interface calls the same engine functions, so a rule is never implemented
twice. More detail in [docs/architecture.md](docs/architecture.md).

## Tech stack

- **Backend:** Python 3.11, Pydantic, FastAPI, Typer and Rich, the MCP Python SDK,
  LangGraph and httpx
- **Frontend:** React, TypeScript, Next.js and React Flow, with dagre and d3-force
  for layouts
- **Quality:** pytest (95% coverage), ruff, mypy in strict mode, ESLint, Node's test
  runner, GitHub Actions, Dependabot and Docker

## Development

```bash
uv run pytest                       # Python tests
uv run ruff check && uv run mypy src tests
```

For the editor, start the API, then the Next.js dev server, which forwards `/api`
calls to it:

```bash
uv run blueprint serve
cd frontend && npm run dev          # http://localhost:3000
npm test && npm run lint && npm run typecheck
```

## Project structure

```text
src/blueprint/
  spec/          specification models, expression language, file loading
  engine/        validation, graph analysis, simulation, scenarios, export, diff
  api/           FastAPI app and routes
  assistant/     LangGraph assistant and model client
  mcp_server.py  MCP tools for coding agents
  cli.py         the `blueprint` command
frontend/        Next.js + React Flow editor
specs/           example specifications
evals/           benchmark cases for the assistant
tests/           pytest suite
docs/            architecture, specification format, roadmap
```

## Deploy for a team

Hosted mode needs three things, all of which have a free tier to start:

1. **A Supabase project** for sign-in and Postgres. Use the transaction pooler
   connection string (port 6543): on the free plan the direct host only answers
   over IPv6. Create the tables with `blueprint db migrate` or `supabase db push`.
2. **A container host** for the Docker image (Render, Fly.io, Railway, Cloud Run
   or a VM). It serves the API, the editor and the landing page from one port.
3. **Optionally, Stripe** for the paid Team plan. Without Stripe keys a hosted
   server has no plans and no limits, which suits a company running it for itself.

Then set the environment variables and point your domain at it:

```bash
BLUEPRINT_DATABASE_URL='postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres'
BLUEPRINT_SUPABASE_URL=https://<ref>.supabase.co
BLUEPRINT_SUPABASE_PUBLISHABLE_KEY=<publishable key>
BLUEPRINT_PUBLIC_URL=https://blueprint.example.com
```

[docs/hosting.md](docs/hosting.md) walks through every step: the Supabase
settings, sign-in redirects and the GitHub provider, the container, Stripe
products and webhooks, and a checklist to confirm it all works.

## Security

Locally, Blueprint binds to 127.0.0.1, never executes expressions, keeps
files inside the workspace and serves the editor with a strict Content Security
Policy. In hosted mode every request carries a Supabase access token that the
server verifies, and every query is scoped to an organisation the user belongs to. See [SECURITY.md](SECURITY.md).

## Roadmap

Decision tables, generated test suites for agent implementations and hierarchical
states are next. See [docs/roadmap.md](docs/roadmap.md).

## License

Copyright © 2026 Karan Yadav. Blueprint is source-available under the
[PolyForm Noncommercial License 1.0.0](LICENSE).

- **Free for noncommercial use.** Personal projects, study, research, hobby work,
  and use by schools, charities, public research and government bodies are all
  allowed. You can modify the code and share it under the same terms.
- **Commercial use needs a paid license.** If a company uses Blueprint, or anyone
  uses it to make money (in a product, a paid service, internal business tools or
  client work), get a commercial license first.

For a commercial license, contact me through my
[GitHub profile](https://github.com/KarouROk).
