# Specification format

A specification is a JSON document describing one workflow as a state machine.
`blueprint schema` prints the full JSON Schema.

```json
{
  "id": "order_refund",
  "name": "Order and refund",
  "initial_state": "pending_payment",
  "states": [
    { "id": "pending_payment", "name": "Pending payment" },
    { "id": "paid" },
    { "id": "refunded", "terminal": true }
  ],
  "events": [{ "id": "payment_succeeded" }, { "id": "approve_refund" }],
  "actors": [{ "id": "support_agent" }],
  "variables": [{ "id": "refund_amount", "type": "number", "default": 0 }],
  "transitions": [
    { "id": "confirm_payment", "source": "pending_payment", "target": "paid", "event": "payment_succeeded" },
    {
      "id": "approve_refund",
      "source": "paid",
      "target": "refunded",
      "event": "approve_refund",
      "actor": "support_agent",
      "guard": "refund_amount > 0"
    }
  ],
  "rules": [{ "id": "positive_refund", "condition": "refund_amount >= 0" }]
}
```

| Field | Meaning |
| --- | --- |
| `states` | Where the workflow can be. `terminal` states end it. |
| `events` | What can happen. Each transition is triggered by one event. |
| `transitions` | Moves from `source` to `target` on `event`, optionally limited to an `actor` and a `guard`. |
| `actors` | Who may trigger transitions. A transition without an actor can be triggered by anyone. |
| `variables` | Typed data (`number`, `boolean` or `string`) that guards and rules read. |
| `rules` | Conditions that must hold whenever the workflow is in the listed `states` (all states if empty). |
| `layout` | Positions used by the visual editor. Ignored by the engine. |

Ids are snake_case: `^[a-z][a-z0-9_]*$`, at most 64 characters.

## Expressions

Guards and rule conditions use a small, safe expression language that looks
like Python and is type-checked against the declared variables:

- literals: numbers, `"strings"`, `true`, `false`
- comparisons: `==`, `!=`, `<`, `<=`, `>`, `>=`, including chains like `0 < x <= 10`
- membership in a literal list: `country in ["CH", "FR"]`
- logic: `and`, `or`, `not`
- arithmetic on numbers: `+`, `-`, `*`, `/`, `%`

Anything else, such as function calls or attribute access, is rejected.

## Issue codes

| Code | Severity | Meaning |
| --- | --- | --- |
| `SCHEMA_ERROR` | error | The document does not match the format. |
| `DUPLICATE_ID` | error | Two elements of the same kind share an id. |
| `UNKNOWN_INITIAL_STATE` | error | The initial state is not declared. |
| `UNKNOWN_STATE`, `UNKNOWN_EVENT`, `UNKNOWN_ACTOR` | error | A transition or rule refers to something undeclared. |
| `INVALID_EXPRESSION` | error | A guard or rule does not parse or type-check. |
| `TRANSITION_FROM_TERMINAL` | error | A transition leaves a terminal state. |
| `AMBIGUOUS_TRANSITIONS` | error | One event can fire several transitions from the same state. |
| `NO_TERMINAL_STATE` | warning | The workflow can never end. |
| `UNREACHABLE_STATE` | warning | No path leads to the state from the initial state. |
| `DEAD_END_STATE` | warning | A non-terminal state has no way out. |
| `NO_PATH_TO_TERMINAL` | warning | From this state the workflow can never finish. |
| `UNUSED_EVENT` | warning | An event is declared but never used. |
| `UNUSED_ACTOR`, `UNUSED_VARIABLE` | info | Declared but never referenced. |
