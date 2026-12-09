# Blueprint

**AI Engineering Workbench for Specification-Driven Software Development**

Blueprint is an AI developer tool built around a simple idea: AI coding agents should work from explicit, machine-readable descriptions of software behaviour instead of relying only on large, informal prompts.

Blueprint aims to let developers define workflows and business behaviour as structured specifications, validate those specifications with deterministic Python logic, and expose the resulting contracts and operations to AI coding agents through standard interfaces.

> **Development status: initial repository scaffold.** The repository currently contains Python packaging, a minimal importable package, a smoke test and project documentation. Specification models, validation, simulation, APIs, MCP tools, agent workflows, evaluations and the frontend have not been implemented.

## The problem

AI coding agents can produce code quickly, but they often work from requirements expressed as natural-language prompts, tickets and scattered documentation. Important details can be ambiguous or omitted: valid states, allowed transitions, permissions, business rules, invariants and edge cases.

This creates a gap between what a developer intends and what an agent implements. A fluent explanation from an LLM is not proof that a workflow is logically consistent or that an implementation respects its requirements.

Blueprint aims to provide a structured contract between software requirements and AI-assisted implementation:

1. Developers define or review a machine-readable specification.
2. Blueprint checks its structure and supported behavioural rules deterministically.
3. Developers and agents can inspect the specification, validate changes and simulate workflows through stable interfaces.
4. An optional AI layer helps draft or refine specifications and coordinate tool calls, but it cannot replace the deterministic checks or approve its own output.

## Product direction

Blueprint is intended to become an **AI developer tool and specification layer for agentic software engineering**. Its central value is not another chatbot or autonomous code generator. It is the reliable context and verification layer that an AI coding workflow can use before and during implementation.

The long-term objectives are to:

- Represent actors, states, transitions, events, business rules, invariants, preconditions and postconditions in a versionable specification format.
- Parse and validate specifications against a canonical schema.
- Detect invalid transitions, broken references, unreachable states and supported logical inconsistencies.
- Simulate workflow traces and explain accepted or rejected transitions.
- Expose specification, validation and simulation capabilities through an API and MCP tools.
- Optionally use an agent workflow to turn natural-language requirements into draft specifications, ask for missing information and iterate against deterministic validation results.
- Evaluate AI-assisted specification tasks using repeatable datasets, expected outcomes and regression tests.
- Eventually provide a visual editor for inspecting and maintaining specifications.

These are product goals, not current capabilities of this scaffold.

## Intended users and use cases

Blueprint is primarily intended for:

- **AI engineers and AI developer-tool builders** integrating coding agents into software workflows.
- **Backend and software engineers** who need precise, testable descriptions of stateful business behaviour.
- **Teams using AI coding agents** that want agents to inspect an approved contract rather than infer requirements from prompts alone.

Illustrative future use cases:

- Define the lifecycle of an order, payment, booking or refund as states and transitions.
- Ask an agent to prepare a draft specification from a requirement, then review and validate it before accepting it.
- Give a coding agent structured access to the approved specification through MCP tools.
- Ask Blueprint to validate a proposed change and return machine-readable findings.
- Simulate an event sequence to check whether a workflow reaches an expected state.
- Run a repeatable evaluation set to compare how reliably different agent workflows produce valid specifications.

## Core engineering principles

### Deterministic core, probabilistic assistant

The specification parser, validation rules and simulator must be ordinary, testable Python code. Their results must not depend on an LLM, network call or model provider.

An LLM may help interpret ambiguous requirements, draft a candidate specification, suggest a repair or explain a finding. The deterministic core remains the authority for supported structural and behavioural checks.

### Agents use the same public operations as other clients

The future API and MCP server should call the same application/service layer. MCP must not contain a second implementation of validation rules. This keeps direct Python calls, HTTP requests and agent tool calls consistent.

### Human review for specification changes

An agent-generated specification should be treated as a proposal. It must pass deterministic checks and be reviewable by a developer before it becomes an accepted project contract. Early agent integration should be read-only or draft-only rather than allowing an agent to silently change an approved specification.

### Evaluation is part of AI engineering

Agent behaviour should be tested against a controlled set of tasks and expected outcomes. Evaluation should distinguish at least schema validity, deterministic validation outcome, task completion and tool-use behaviour. A model's natural-language confidence is not an evaluation metric.

## Planned architecture

The design separates the specification engine from transport, agent orchestration and user interfaces.

```text
 Requirement / existing specification
                |
                v
       Optional AI drafting layer
       (future, provider-neutral)
                |
                v
       Candidate specification
                |
                v
     Pydantic schema / parser
                |
                v
       Deterministic core
       - structural checks
       - rule and invariant checks
       - reachability analysis
       - workflow simulation
                |
                v
       Application service layer
          /             \
         v               v
    FastAPI API       MCP server
         |               |
         v               v
   Web client       AI coding agents
   (future)         / agent workflow
                         |
                         v
                 Evaluation harness
                 (fixtures and tests)
```

This is a target architecture, not an implemented system. The initial implementation should remain a single Python package. The deterministic core should be usable without FastAPI, MCP, React, LangGraph or an external model.

## Planned technology stack

| Area | Technology | Planned role |
|---|---|---|
| Runtime | Python 3.11 | Core engine, backend and agent integration |
| Project management | uv | Python version, environment, dependencies and lockfile |
| Data modelling | Pydantic | Canonical specification and tool input/output schemas |
| Testing | pytest | Unit, integration and regression tests |
| API | FastAPI | HTTP access to specification operations |
| Agent protocol | MCP | Structured access for compatible AI coding agents |
| Agent orchestration | LangGraph (optional) | Multi-step drafting, validation and clarification workflow |
| LLM integration | Provider SDK or LangChain where justified | Model calls; keep provider details outside the core |
| AI evaluation | pytest plus a small versioned task/fixture dataset initially | Repeatable checks of agent outputs and tool workflows |
| Frontend | TypeScript, React, Next.js | Future web application, after learning the fundamentals |
| Workflow visualisation | React Flow | Future visual specification editor |
| Version control | Git / GitHub | Source history, issues and collaboration |

The current scaffold intentionally installs no runtime dependencies. `pytest` is the only development dependency. Pydantic, FastAPI, an MCP SDK and any LLM framework should be added only when their corresponding milestone is implemented. LangGraph is optional; do not add both LangGraph and LangChain by default if a simpler provider SDK is sufficient. PostgreSQL, Docker and deployment infrastructure are deferred until a concrete requirement exists.

## Repository layout

```text
Blueprint/
├── README.md
├── pyproject.toml
├── uv.lock                 # generated by uv sync and committed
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

The `src` layout separates importable application code from tests and project tooling. The initial test is a package-import/version smoke test; it does not test product functionality.

## Getting started

Requirements: macOS, Linux or Windows; Git; and [uv](https://docs.astral.sh/uv/).

On macOS with Homebrew:

```bash
brew install uv
```

Alternatively, follow the [official uv installation guide](https://docs.astral.sh/uv/getting-started/installation/).

From the repository root:

```bash
# Install the Python version pinned by this repository.
uv python install 3.11

# Create/update .venv, resolve dependencies and generate uv.lock.
uv sync

# Run the test suite.
uv run pytest

# Confirm the package can be imported.
uv run python -c "import blueprint; print(blueprint.__version__)"
```

Commit `uv.lock` after the first successful `uv sync` so subsequent installs use the same resolved dependency versions.

## Development principles

- Keep domain concepts explicit and specification semantics documented.
- Keep validation and simulation deterministic and independent from LLMs.
- Treat model output as untrusted input: parse it, validate it and require review before acceptance.
- Give agents narrow, typed tools with structured results rather than unrestricted access to internal code.
- Make API and MCP adapters call the same application operations.
- Build a small evaluation set before claiming an agent workflow is reliable.
- Test core behaviour independently from HTTP, UI and agent frameworks.
- Prefer readable code and justified dependencies over premature abstractions.
- Update the README and roadmap whenever implementation status changes; never describe planned functionality as shipped.

## Roadmap

The roadmap is milestone-based, not date-based. Each phase has a definition of done. Build a dependable specification engine before introducing model orchestration or a visual interface.

See **[docs/roadmap.md](docs/roadmap.md)** for implementation milestones and acceptance criteria.

## Current status

**In progress — repository scaffold only.** The project has Python packaging, a minimal package, one smoke test and documentation. It does not yet model specifications, parse JSON/YAML, validate workflows, detect unreachable states, simulate events, expose an API or MCP server, call an LLM, run an agent workflow, include an AI evaluation harness or provide a frontend.
