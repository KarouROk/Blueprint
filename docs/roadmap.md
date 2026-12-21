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
- **Dashboard and templates.** A list of workflows with shape previews and
  five validated starting points.
- **Reviewable AI drafts.** The assistant streams its progress and shows
  its draft as a diff on the canvas before anything is applied.
- **Pull request check.** A GitHub Action and `blueprint review` that
  validate changed specifications, annotate the diff and comment a summary.
- **Accounts and teams.** A hosted mode on Supabase with sign-in,
  organisations, invitations and a version saved on every change.
- **Billing.** Stripe Checkout and customer portal for a per-seat Team plan,
  with webhooks that keep each organisation's plan and seat count in step.

## Next

- **Decision tables.** Model rules such as pricing or eligibility as tables
  (in the spirit of DMN) and check them for gaps and overlaps.
- **Code generation checks.** Generate a test suite from the scenarios that
  an agent's implementation must pass.
- **Hierarchical states.** Nested and parallel states for larger workflows.
- **Version history.** Browse and restore the versions hosted mode already
  saves, and review them with the existing structural diff.
