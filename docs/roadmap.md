# Roadmap

## Done

- **Specification foundation.** Pydantic models for workflows: states, events,
  transitions, actors, typed variables and rules, stored as JSON with a
  published JSON Schema.
- **Deterministic engine.** Validation with stable issue codes and fix hints,
  reachability and dead-end analysis, simulation with guards, actor
  permissions and rule invariants, transition-coverage test scenarios,
  Mermaid export and structural diffs.
- **Interfaces.** A command-line tool, a FastAPI backend and an MCP server,
  all built on the same engine functions.
- **AI engineering.** A LangGraph assistant that drafts a specification,
  validates it and repairs it with the validator's feedback, plus an
  evaluation harness that scores it on benchmark cases.
- **Visual editor.** A React Flow editor with live validation, simulation,
  the assistant and export.

## Next

- **Decision tables.** Model rules such as pricing or eligibility as tables
  (in the spirit of DMN) and check them for gaps and overlaps.
- **Code generation checks.** Generate a test suite from the scenarios that
  an agent's implementation must pass.
- **Hierarchical states.** Nested and parallel states for larger workflows.
- **Collaboration.** Version history and review of specification changes,
  using the existing structural diff.
