"""Tool declarations and safe execution of model-requested calls."""
from __future__ import annotations

import ast
import operator
from typing import Any, Callable

from google.genai import types
from pydantic import BaseModel, ConfigDict, Field, ValidationError

ORDERS = {  # synthetic demo data
    "A100": {"status": "shipped", "message": "Your parcel left the warehouse on Monday"},
    "B200": {"status": "processing", "message": "We are packing your order now"},
}
_OPS: dict[type, Callable[..., float]] = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.USub: operator.neg,
}


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class WordCountArgs(_Args):
    text: str = Field(max_length=5000, description="Text whose words are counted")


class CalculatorArgs(_Args):
    expression: str = Field(max_length=100, description="Arithmetic using + - * / and brackets")


class OrderArgs(_Args):
    order_id: str = Field(max_length=20, description="Order id such as A100")


def word_count(args: WordCountArgs) -> dict[str, Any]:
    return {"count": len(args.text.split())}


def _evaluate(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and type(node.value) in (int, float) and abs(node.value) <= 1e12:
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_evaluate(node.left), _evaluate(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_evaluate(node.operand))
    raise ValueError("only numbers and + - * / are allowed")


def calculator(args: CalculatorArgs) -> dict[str, Any]:
    return {"value": _evaluate(ast.parse(args.expression, mode="eval").body)}


def get_order_status(args: OrderArgs) -> dict[str, Any]:
    order = ORDERS.get(args.order_id.upper())
    if order is None:
        raise KeyError(f"unknown order {args.order_id}")
    return dict(order)


TOOLS: dict[str, tuple[type[_Args], Callable[[Any], dict[str, Any]], str]] = {
    "word_count": (WordCountArgs, word_count, "Count the words in a text."),
    "calculator": (CalculatorArgs, calculator, "Evaluate an arithmetic expression."),
    "get_order_status": (OrderArgs, get_order_status, "Look up the status of an order."),
}


def declarations() -> list[types.FunctionDeclaration]:
    return [types.FunctionDeclaration(name=name, description=desc,
                                      parameters_json_schema=model.model_json_schema())
            for name, (model, _, desc) in TOOLS.items()]


def execute(name: str, args: dict[str, Any] | None) -> dict[str, Any]:
    """Run one call. Errors are returned to the model instead of raised."""
    if name not in TOOLS:
        return {"error": f"unknown tool {name!r}"}
    model, function, _ = TOOLS[name]
    try:
        return {"result": function(model.model_validate(args or {}))}
    except ValidationError as exc:
        return {"error": f"invalid arguments: {exc.errors()[0]['msg']}"}
    except (ValueError, KeyError, SyntaxError, ZeroDivisionError, OverflowError, RecursionError) as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}
