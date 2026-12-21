# Architecture

Blueprint has one rule: **the deterministic engine decides.** Every interface,
including the language model assistant, goes through the same Python
functions, and nothing is valid until the engine says so.

```mermaid
flowchart TD
    UI[Visual editor<br/>Next.js + React Flow] -->|HTTP| API[FastAPI backend]
    CLI[Command line<br/>Typer] --> Engine
    Agent[AI coding agent] -->|MCP| MCP[MCP server]
    API --> Engine
    MCP --> Engine
    API --> Assistant[LangGraph assistant]
    Assistant -->|draft| LLM[(Any OpenAI-compatible model)]
    Assistant -->|check| Engine
    Engine[Deterministic engine<br/>validate, simulate, scenarios, diff, export]
    Engine --> Spec[Specification models<br/>Pydantic + safe expressions]
    API --> Workspace[(Workspace<br/>JSON files, or Postgres<br/>when hosted)]
    MCP --> Workspace
```

## Packages

| Path | Responsibility |
| --- | --- |
| `src/blueprint/spec/` | Pydantic models, the guard expression language and file loading. |
| `src/blueprint/engine/` | Pure functions: validation, graph analysis, simulation, scenarios, Mermaid export and diff. No I/O. |
| `src/blueprint/workspace.py` | Safe storage of specifications as JSON files in a folder. |
| `src/blueprint/api/` | The FastAPI app: routes, request limits and security headers. Serves the built editor. |
| `src/blueprint/store.py` | The storage interface shared by local files and the hosted database. |
| `src/blueprint/templates/` | The starter workflows shown in the template gallery, and their shape previews (`preview.py`). |
| `src/blueprint/review.py` | The pull request review: which specifications changed, what broke and what was fixed. |
| `src/blueprint/cloud/` | Hosted mode: token verification, organisations and members in Postgres, and subscriptions. |
| `src/blueprint/mcp_server.py` | MCP tools, a resource and a prompt for coding agents. |
| `src/blueprint/assistant/` | The LangGraph draft, validate and repair loop and the model client. |
| `src/blueprint/evaluation.py` | Scores the assistant against `evals/cases.json`. |
| `src/blueprint/cli.py` | The `blueprint` command. |
| `frontend/` | The visual editor: Next.js, React and TypeScript, with React Flow for the graph. Built as a static export. |

## Validation

Validation runs in two stages. Pydantic first checks the shape of the document
(types, identifiers, unknown fields); its errors become `SCHEMA_ERROR` issues
instead of exceptions, so clients always receive a report. Then a list of
small check functions inspects the meaning of the specification: references,
expressions, terminal states, ambiguous transitions, reachability and unused
declarations. Each check yields issues with a code, a severity, a JSON path,
the element concerned and a hint on how to fix it.

Reachability ignores guards, so it over-approximates: if the engine says a
state is unreachable, it really is.

## The assistant loop

```mermaid
flowchart LR
    Start([Requirements]) --> Draft[Draft with the model]
    Draft --> Validate[Validate with the engine]
    Validate -->|errors and attempts left| Draft
    Validate -->|valid or out of attempts| End([Best draft + report])
```

The model only ever proposes. The engine's report is fed back as the repair
prompt, the best draft is kept, and a person applies it in the editor or
confirms it in the terminal.
