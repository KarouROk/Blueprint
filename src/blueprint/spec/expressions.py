"""A small, safe expression language for guards and rules.

Expressions use a familiar Python-like syntax::

    refund_amount > 0 and refund_amount <= order_total
    country in ["CH", "FR"] and not flagged

They are parsed with :mod:`ast` and then interpreted by walking the tree. Only a
short whitelist of node types is accepted and nothing is ever handed to
``eval``: function calls, attribute access, indexing, lambdas and imports are
all rejected. This keeps specifications written by people or language models
safe to check and to run.

Three value types exist: ``number``, ``boolean`` and ``string``.
"""

from __future__ import annotations

import ast
import keyword
import operator
from collections.abc import Callable, Mapping
from functools import lru_cache
from typing import Any, Literal

ValueType = Literal["number", "boolean", "string"]
Value = bool | int | float | str

MAX_EXPRESSION_LENGTH = 500
MAX_EXPRESSION_NODES = 100

# Python keywords cannot be used as names inside an expression, and
# ``true``/``false`` are the language's boolean literals.
RESERVED_NAMES = frozenset(keyword.kwlist) | {"true", "false"}

_ARITHMETIC: dict[type[ast.operator], Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
}

_ORDERING: dict[type[ast.cmpop], Callable[[Any, Any], bool]] = {
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}

_EQUALITY: dict[type[ast.cmpop], Callable[[Any, Any], bool]] = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
}


class ExpressionError(ValueError):
    """The expression is malformed, uses unsupported syntax or is ill-typed."""


class EvaluationError(ValueError):
    """A well-formed expression could not be evaluated, e.g. a division by zero."""


def type_of(value: object) -> ValueType | None:
    """Return the expression type of a Python value, or ``None`` if unsupported."""
    # bool is a subclass of int, so it has to be tested first.
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int | float):
        return "number"
    if isinstance(value, str):
        return "string"
    return None


@lru_cache(maxsize=1024)
def parse_expression(source: str) -> ast.expr:
    """Parse ``source`` into a syntax tree without evaluating anything.

    Raises:
        ExpressionError: if the text is too long, too complex or not valid syntax.
    """
    if not source.strip():
        raise ExpressionError("expression is empty")
    if len(source) > MAX_EXPRESSION_LENGTH:
        raise ExpressionError(f"expression is longer than {MAX_EXPRESSION_LENGTH} characters")
    try:
        tree = ast.parse(source.strip(), mode="eval")
    except (SyntaxError, ValueError, RecursionError, MemoryError) as error:
        raise ExpressionError(f"invalid syntax in '{source}'") from error
    if sum(1 for _ in ast.walk(tree)) > MAX_EXPRESSION_NODES:
        raise ExpressionError("expression is too complex")
    return tree.body


def check_expression(
    source: str,
    variables: Mapping[str, ValueType],
    expected: ValueType = "boolean",
) -> None:
    """Check that an expression only uses known variables and has the expected type.

    Raises:
        ExpressionError: describing the first problem found.
    """
    actual = _infer(parse_expression(source), variables)
    if actual != expected:
        raise ExpressionError(f"expression must be a {expected}, but '{source}' is a {actual}")


def referenced_variables(source: str) -> set[str]:
    """Return the variable names an expression reads (literals excluded)."""
    node = parse_expression(source)
    return {
        child.id
        for child in ast.walk(node)
        if isinstance(child, ast.Name) and child.id not in RESERVED_NAMES
    }


def evaluate_expression(source: str, context: Mapping[str, Value]) -> Value:
    """Evaluate an expression against concrete variable values.

    Raises:
        ExpressionError: if the expression uses unsupported syntax.
        EvaluationError: if a value is missing or an operation fails at runtime.
    """
    return _evaluate(parse_expression(source), context)


# --------------------------------------------------------------------------- #
# Type inference: also acts as the syntax whitelist.
# --------------------------------------------------------------------------- #


def _infer(node: ast.expr, variables: Mapping[str, ValueType]) -> ValueType:
    match node:
        case ast.Constant(value=bool()):
            return "boolean"
        case ast.Constant(value=int() | float()):
            return "number"
        case ast.Constant(value=str()):
            return "string"
        case ast.Name(id="true" | "false"):
            return "boolean"
        case ast.Name(id=name):
            if name not in variables:
                raise ExpressionError(f"unknown variable '{name}'")
            return variables[name]
        case ast.UnaryOp(op=ast.Not(), operand=operand):
            _expect(operand, "boolean", variables, "the operand of 'not'")
            return "boolean"
        case ast.UnaryOp(op=ast.USub() | ast.UAdd(), operand=operand):
            _expect(operand, "number", variables, "a signed value")
            return "number"
        case ast.BoolOp(values=values):
            for item in values:
                _expect(item, "boolean", variables, "each side of 'and' / 'or'")
            return "boolean"
        case ast.BinOp(left=left, op=op, right=right) if type(op) in _ARITHMETIC:
            _expect(left, "number", variables, "arithmetic operands")
            _expect(right, "number", variables, "arithmetic operands")
            return "number"
        case ast.Compare(left=left, ops=ops, comparators=comparators):
            operands = [left, *comparators]
            for comparison, lhs, rhs in zip(ops, operands, operands[1:], strict=False):
                _check_comparison(comparison, lhs, rhs, variables)
            return "boolean"
    raise ExpressionError(f"unsupported syntax: {ast.unparse(node)}")


def _expect(
    node: ast.expr, expected: ValueType, variables: Mapping[str, ValueType], role: str
) -> None:
    actual = _infer(node, variables)
    if actual != expected:
        raise ExpressionError(f"{role} must be {expected}, got {actual} in '{ast.unparse(node)}'")


def _check_comparison(
    op: ast.cmpop, lhs: ast.expr, rhs: ast.expr, variables: Mapping[str, ValueType]
) -> None:
    left_type = _infer(lhs, variables)
    if isinstance(op, ast.In | ast.NotIn):
        if not isinstance(rhs, ast.List | ast.Tuple):
            raise ExpressionError("'in' must be followed by a list literal such as ['a', 'b']")
        for item in rhs.elts:
            _expect(item, left_type, variables, f"items compared with '{ast.unparse(lhs)}'")
        return
    right_type = _infer(rhs, variables)
    if type(op) in _ORDERING and (left_type, right_type) != ("number", "number"):
        raise ExpressionError(
            f"ordering comparisons need numbers, got {left_type} and {right_type}"
            f" in '{ast.unparse(lhs)} ... {ast.unparse(rhs)}'"
        )
    if left_type != right_type:
        raise ExpressionError(f"cannot compare {left_type} with {right_type}")


# --------------------------------------------------------------------------- #
# Evaluation
# --------------------------------------------------------------------------- #


def _evaluate(node: ast.expr, context: Mapping[str, Value]) -> Value:
    match node:
        case ast.Constant(value=bool() | int() | float() | str() as literal):
            return literal
        case ast.Name(id="true"):
            return True
        case ast.Name(id="false"):
            return False
        case ast.Name(id=name):
            if name not in context:
                raise EvaluationError(f"no value for variable '{name}'")
            return context[name]
        case ast.UnaryOp(op=ast.Not(), operand=operand):
            return not _evaluate(operand, context)
        case ast.UnaryOp(op=ast.USub() | ast.UAdd() as op, operand=operand):
            number = _number(_evaluate(operand, context))
            return -number if isinstance(op, ast.USub) else number
        case ast.BoolOp(op=ast.And(), values=values):
            return all(_evaluate(value, context) for value in values)
        case ast.BoolOp(op=ast.Or(), values=values):
            return any(_evaluate(value, context) for value in values)
        case ast.BinOp(left=left, op=op, right=right) if type(op) in _ARITHMETIC:
            lhs = _number(_evaluate(left, context))
            rhs = _number(_evaluate(right, context))
            try:
                return _ARITHMETIC[type(op)](lhs, rhs)  # type: ignore[no-any-return]
            except ZeroDivisionError as error:
                raise EvaluationError(f"division by zero in '{ast.unparse(node)}'") from error
        case ast.Compare(left=left, ops=ops, comparators=comparators):
            previous: Any = _evaluate(left, context)
            for comparison, comparator in zip(ops, comparators, strict=True):
                current = _evaluate_operand(comparator, context)
                if not _compare(comparison, previous, current):
                    return False
                previous = current
            return True
    raise ExpressionError(f"unsupported syntax: {ast.unparse(node)}")


def _evaluate_operand(node: ast.expr, context: Mapping[str, Value]) -> Any:
    """Evaluate a comparison operand; list literals are only valid on the right of 'in'."""
    if isinstance(node, ast.List | ast.Tuple):
        return [_evaluate(item, context) for item in node.elts]
    return _evaluate(node, context)


def _compare(op: ast.cmpop, lhs: Any, rhs: Any) -> bool:
    try:
        if isinstance(op, ast.In):
            return bool(lhs in rhs)
        if isinstance(op, ast.NotIn):
            return bool(lhs not in rhs)
        if type(op) in _ORDERING:
            return _ORDERING[type(op)](_number(lhs), _number(rhs))
        if type(op) in _EQUALITY:
            return _EQUALITY[type(op)](lhs, rhs)
    except TypeError as error:
        raise EvaluationError(f"cannot compare {lhs!r} with {rhs!r}") from error
    raise ExpressionError(f"unsupported comparison operator {type(op).__name__}")


def _number(value: object) -> int | float:
    # Refusing anything but real numbers also blocks tricks such as "a" * 10**9.
    if type_of(value) != "number":
        raise EvaluationError(f"expected a number, got {value!r}")
    return value  # type: ignore[return-value]
