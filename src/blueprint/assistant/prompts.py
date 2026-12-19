"""Prompts for drafting and repairing specifications."""

from __future__ import annotations

import json
from typing import Any

from blueprint.engine.validation import ValidationReport

SYSTEM_PROMPT = """\
You are a software analyst who writes Blueprint workflow specifications.
Reply with a single JSON object and nothing else.

Format:
{
  "id": "snake_case_id",
  "name": "Human readable name",
  "description": "One or two sentences.",
  "initial_state": "<state id>",
  "states": [{"id": "...", "name": "...", "description": "...", "terminal": false}],
  "events": [{"id": "...", "description": "..."}],
  "transitions": [{"id": "...", "source": "<state>", "target": "<state>",
                   "event": "<event>", "actor": "<actor>", "guard": "<expression>"}],
  "actors": [{"id": "...", "name": "..."}],
  "variables": [{"id": "...", "type": "number" | "boolean" | "string", "default": ...}],
  "rules": [{"id": "...", "condition": "<expression>", "states": ["<state>", ...]}]
}

Requirements:
- Every id is lowercase snake_case and unique within its list.
- Transitions only reference declared states, events and actors.
- Mark end states with "terminal": true; terminal states have no outgoing transitions.
- Every state is reachable from the initial state, every non-terminal state has a way out,
  and a terminal state can be reached from every state.
- If two transitions share a source state and an event, give them mutually exclusive guards.
- Guards and rule conditions are boolean expressions over declared variables only, using
  numbers, 'strings', true/false, comparisons (== != < <= > >=), and/or/not, + - * / %
  and `x in ['a', 'b']`. No function calls, attributes or indexing.
- Rules are invariants that must hold in the listed states (all states if the list is empty).
- Leave "actor" and "guard" out when they do not apply. Do not add other fields.
"""


def draft_prompt(requirements: str, base_spec: dict[str, Any] | None, feedback: str) -> str:
    parts = [f"Requirements:\n{requirements.strip()}"]
    if base_spec is not None:
        parts.append(
            "Start from this existing specification and change only what the requirements "
            f"and feedback ask for:\n{json.dumps(base_spec, indent=2)}"
        )
    if feedback.strip():
        parts.append(f"Reviewer feedback to address:\n{feedback.strip()}")
    parts.append("Write the complete specification as JSON.")
    return "\n\n".join(parts)


def repair_prompt(previous_reply: str, report: ValidationReport) -> str:
    problems = "\n".join(
        f"- [{issue.severity}] {issue.code} at {issue.path or 'document'}: {issue.message}"
        + (f" Hint: {issue.hint}" if issue.hint else "")
        for issue in report.issues
        if issue.severity != "info"
    )
    return (
        "The Blueprint validator found problems in your specification:\n"
        f"{problems}\n\n"
        "Fix every problem and reply with the complete corrected specification as JSON.\n"
        f"Your previous answer was:\n{previous_reply}"
    )
