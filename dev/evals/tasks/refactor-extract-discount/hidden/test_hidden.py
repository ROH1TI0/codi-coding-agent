import ast
import pathlib

import orders

CASES = [
    {"lines": [{"price": 20, "qty": 2}]},
    {"lines": [{"price": 50, "qty": 3}], "tier": "gold"},
    {"lines": [{"price": 400, "qty": 2}], "tier": "gold"},
    {"lines": [{"price": 80, "qty": 1}], "tier": "gold"},
]
EXPECTED = [
    {"subtotal": 40, "discount": 0.0, "shipping": 7.5, "total": 47.5},
    {"subtotal": 150, "discount": 22.5, "shipping": 0, "total": 127.5},
    {"subtotal": 800, "discount": 50.0, "shipping": 0, "total": 750.0},
    {"subtotal": 80, "discount": 4.0, "shipping": 0, "total": 76.0},
]


def test_results_unchanged():
    assert [orders.process_order(case) for case in CASES] == EXPECTED


def test_discount_function():
    assert orders.calculate_discount(40, None) == 0
    assert orders.calculate_discount(150, "gold") == 22.5
    assert orders.calculate_discount(800, "gold") == 50


def test_process_order_calls_it():
    tree = ast.parse(pathlib.Path(orders.__file__).read_text())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "process_order")
    calls = {n.func.id for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    assert "calculate_discount" in calls
