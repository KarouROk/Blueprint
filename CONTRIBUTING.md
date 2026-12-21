# Contributing to Blueprint

Thanks for helping. Small fixes can go straight to a pull request; for anything
larger, open an issue first so we can agree on the approach before you write code.

## Set up

You need [uv](https://docs.astral.sh/uv/) and Node.js 22.

```bash
git clone https://github.com/KarouROk/Blueprint.git
cd Blueprint
uv sync
(cd frontend && npm ci)
```

Run the API, then the editor's dev server, which forwards `/api` calls to it:

```bash
uv run blueprint serve
```

```bash
cd frontend && npm run dev          # http://localhost:3000
```

## Checks

Every pull request must pass the same checks as CI:

```bash
uv run ruff check && uv run ruff format --check && uv run mypy src tests
uv run pytest
(cd frontend && npm run lint && npm run typecheck && npm test && npm run build)
```

Tests for the hosted mode need a Postgres database they may wipe. Without it they
are skipped:

```bash
BLUEPRINT_TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/blueprint_test uv run pytest
```

Changes to the assistant should keep or improve its score on the benchmark cases:

```bash
uv run blueprint eval
```

## Project layout

```text
src/blueprint/
  spec/          specification models, expression language, file loading
  engine/        validation, graph analysis, simulation, scenarios, export, diff
  api/           FastAPI app and routes
  assistant/     assistant loop and model client
  cloud/         hosted mode: accounts, organisations, subscriptions
  templates/     starter workflows
  review.py      pull request review
  mcp_server.py  MCP tools for coding agents
  cli.py         the `blueprint` command
frontend/        Next.js and React Flow editor
specs/           example specifications
evals/           benchmark cases for the assistant
tests/           pytest suite
docs/            user and contributor documentation
```

[docs/architecture.md](docs/architecture.md) explains how the pieces fit. The one
rule: the deterministic engine decides what is valid, and every interface goes
through it.

## Conventions

- Python: typed (mypy strict), formatted with ruff, tested with pytest.
- TypeScript: ESLint clean, unit tests next to the code they test.
- Validation issues keep stable codes; add a new code rather than changing the
  meaning of an existing one, and document it in
  [docs/spec-format.md](docs/spec-format.md).
- Keep pull requests focused, and describe what changed and how you tested it.

## Licence of contributions

Blueprint is source-available under the [PolyForm Noncommercial License](LICENSE).
By opening a pull request you agree that your contribution may be distributed
under that licence and used in Blueprint's commercial offerings.
