# Blueprint

**A specification layer for AI-assisted software development.**

Blueprint is an experimental developer tool for describing how software should behave, checking those descriptions with deterministic code, and making them available to AI coding agents.

The idea is simple: give developers and coding agents something more reliable than a long prompt or scattered documentation. A specification should make the important rules explicit, and Blueprint should be able to check them.

> **Status:** starter repository only. The Python package, project configuration, initial smoke test and roadmap are in place. Specification models, validation, simulation, APIs, MCP tools, AI workflows and the frontend are not implemented yet.

## What Blueprint is meant to do

- Describe workflows using actors, states, transitions, events and business rules.
- Validate specifications and report issues such as invalid transitions or unreachable states.
- Simulate workflows to see how they behave.
- Expose the same capabilities through an API and tools for AI coding agents.
- Eventually use an LLM to draft or refine specifications, with deterministic validation and human review.

The first example will be an order and refund workflow. The longer-term direction also includes decision tables and other kinds of structured business rules.

**Why Blueprint ?**

AI coding agents struggle when business logic is buried in scattered docs or long, ambiguous prompts—often resulting in hallucinated edge cases, broken workflows, and duplicated rules across your codebase. Blueprint solves this by giving both humans and AI agents a single, deterministic source of truth. Instead of hoping an LLM remembers your system's constraints, you define explicit actors, states, and transitions in a structured specification, validate the logic with deterministic Python code before writing application logic, and expose those verified rules directly to your coding agents via APIs and MCP.

## How it fits together

```text
Requirements
     |
     v
Optional AI assistant ---- drafts a specification
     |                              |
     +------------------------------+
                    |
                    v
          Structured specification
                    |
                    v
          Deterministic Python core
             /              \
            v                v
       FastAPI API        MCP tools
            |                |
         Apps          AI coding agents
```

The AI layer is optional. It can help create or explain a specification, but it should not decide whether that specification is valid. That is the job of the Python core. API and MCP interfaces should also use the same underlying operations rather than implementing the rules twice.

## Planned stack

- **Backend:** Python 3.11, Pydantic, FastAPI, pytest
- **AI tooling:** MCP, LangGraph (when a multi-step agent workflow is useful), an LLM provider SDK
- **Frontend, later:** TypeScript, React, Next.js, React Flow
- **Project tools:** uv and Git

Only pytest is installed as a development dependency at this stage. The other technologies will be added when the project reaches the relevant milestone. PostgreSQL and Docker are also deferred until there is a clear need for them.

## Getting started

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run these commands from the repository root:

```bash
uv python install 3.11
uv sync
uv run pytest
```

To check that the package imports:

```bash
uv run python -c "import blueprint; print(blueprint.__version__)"
```

`uv sync` creates the local environment and generates `uv.lock`. Commit that lockfile to keep dependency versions reproducible.

## Project structure

```text
Blueprint/
├── README.md
├── pyproject.toml
├── .python-version
├── .gitignore
├── src/
│   └── blueprint/
│       └── __init__.py
├── tests/
│   └── test_package.py
└── docs/
    └── roadmap.md
```

## Roadmap

The development plan is in [docs/roadmap.md](docs/roadmap.md). It covers the specification model, deterministic engine, API and MCP integration, AI evaluation, agent workflow and—after learning the frontend stack—the visual editor.

## Status

Get the Python foundation in place, then build and understand the specification model before adding frameworks or AI integrations. Keep the core small, testable and independent of any particular LLM provider.
