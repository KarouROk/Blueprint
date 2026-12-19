"""Tests for the guard and rule expression language."""

from __future__ import annotations

import pytest

from blueprint.spec.expressions import (
    EvaluationError,
    ExpressionError,
    Value,
    ValueType,
    check_expression,
    evaluate_expression,
    referenced_variables,
)

VARIABLES: dict[str, ValueType] = {
    "amount": "number",
    "total": "number",
    "country": "string",
    "vip": "boolean",
}
CONTEXT: dict[str, Value] = {"amount": 40, "total": 100, "country": "CH", "vip": False}


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("amount <= total", True),
        ("amount > 0 and amount <= total", True),
        ("0 < amount < 30", False),
        ("amount * 2 + 20 == total", True),
        ("total % 3", 1),
        ("total / 8", 12.5),
        ("-amount < 0", True),
        ("not vip", True),
        ("vip or amount > 10", True),
        ("country in ['CH', 'FR']", True),
        ("country not in ('CH',)", False),
        ('country == "CH" and true', True),
        ("false", False),
    ],
)
def test_evaluates_supported_syntax(source: str, expected: Value) -> None:
    expected_type: ValueType = "boolean" if isinstance(expected, bool) else "number"
    check_expression(source, VARIABLES, expected=expected_type)
    assert evaluate_expression(source, CONTEXT) == expected


@pytest.mark.parametrize(
    "source",
    [
        "__import__('os').system('echo hacked')",
        "amount.__class__",
        "open('/etc/passwd')",
        "[1, 2][0] == 1",
        "(lambda: True)()",
        "amount ** 2 > 1",
        "amount if vip else total",
        "{'a': 1}",
        "[x for x in [1]]",
        "amount := 3",
        "f'{amount}' == '40'",
        "b'bytes' == b'bytes'",
    ],
)
def test_rejects_unsafe_or_unsupported_syntax(source: str) -> None:
    with pytest.raises(ExpressionError):
        check_expression(source, VARIABLES)
    with pytest.raises(ExpressionError):
        evaluate_expression(source, CONTEXT)


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("missing > 1", "unknown variable 'missing'"),
        ("amount == 'CH'", "cannot compare number with string"),
        ("country < 'D'", "ordering comparisons need numbers"),
        ("amount and vip", "must be boolean"),
        ("not amount", "must be boolean"),
        ("country + 1 == 2", "arithmetic operands must be number"),
        ("country in ['CH', 3]", "must be string"),
        ("amount in total", "list literal"),
        ("amount + 1", "must be a boolean"),
    ],
)
def test_reports_type_errors(source: str, message: str) -> None:
    with pytest.raises(ExpressionError, match=message):
        check_expression(source, VARIABLES)


@pytest.mark.parametrize("source", ["", "   ", "amount >", "amount <= total)", "a\x00"])
def test_rejects_invalid_text(source: str) -> None:
    with pytest.raises(ExpressionError):
        check_expression(source, VARIABLES)


def test_limits_length_and_complexity() -> None:
    with pytest.raises(ExpressionError, match="longer than"):
        check_expression("amount > " + "1" * 600, VARIABLES)
    with pytest.raises(ExpressionError, match="too complex"):
        check_expression(" and ".join(["vip"] * 60), VARIABLES)


def test_runtime_errors_are_reported() -> None:
    with pytest.raises(EvaluationError, match="division by zero"):
        evaluate_expression("total / (amount - 40) > 1", CONTEXT)
    with pytest.raises(EvaluationError, match="no value for variable"):
        evaluate_expression("unknown > 1", CONTEXT)
    with pytest.raises(EvaluationError, match="expected a number"):
        evaluate_expression("country * 1000000000 == 1", CONTEXT)


def test_lists_referenced_variables() -> None:
    assert referenced_variables("amount <= total and not vip or true") == {"amount", "total", "vip"}
