"""Export a specification as a Mermaid state diagram.

Mermaid renders natively in GitHub, GitLab and most documentation tools, so a
spec can be pasted into a README or a pull request description as a diagram.
"""

from __future__ import annotations

from blueprint.spec.models import WorkflowSpec

_ESCAPES = {":": "#58;", ";": "#59;", "<": "#lt;", ">": "#gt;", '"': "#quot;"}


def to_mermaid(spec: WorkflowSpec, *, show_guards: bool = True) -> str:
    """Return the Mermaid ``stateDiagram-v2`` source for ``spec``."""
    lines = ["stateDiagram-v2", "    direction LR"]
    for state in spec.states:
        if state.name:
            lines.append(f'    state "{_escape(state.name)}" as {state.id}')
    lines.append(f"    [*] --> {spec.initial_state}")
    for transition in spec.transitions:
        label = transition.event
        if show_guards and transition.guard:
            label += f" [{transition.guard}]"
        lines.append(f"    {transition.source} --> {transition.target} : {_escape(label)}")
    lines.extend(f"    {state.id} --> [*]" for state in spec.states if state.terminal)
    return "\n".join(lines) + "\n"


def _escape(text: str) -> str:
    return "".join(_ESCAPES.get(char, char) for char in text)
