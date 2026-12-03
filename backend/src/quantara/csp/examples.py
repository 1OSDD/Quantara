"""Lecture CSPs for the lab explorer and tests (references/Weeks 12-13 CSP deck).

- map colouring of Australia (p17, FC trace p55-57, AC trace p78-84)
- the 4-houses puzzle (p58-64)
- N-queens (4-queens trace p66-77)
"""

from __future__ import annotations

import itertools

from quantara.csp.core import CSP, Binary, Constraint, Unary, Value


def _num(v: Value) -> int:
    if not isinstance(v, int):
        raise TypeError("integer value expected")
    return v


def four_houses() -> CSP:
    """CSP p58-59: families A-D in houses 1-4."""
    v = ["A", "B", "C", "D"]
    cons: list[Constraint] = [
        Unary("C", lambda c: c != 4, "C does not live in 4"),
        Unary("D", lambda d: d != 2, "D does not live in 2"),
        Binary("A", "B", lambda a, b: _num(b) == _num(a) + 1, "B = A + 1"),
        Binary("B", "D", lambda b, d: _num(d) < _num(b), "D < B"),
        Binary("B", "C", lambda b, c: abs(_num(b) - _num(c)) > 1, "|B - C| > 1"),
        Binary("A", "C", lambda a, c: a != c, "A != C"),
        Binary("A", "D", lambda a, d: a != d, "A != D"),
        Binary("C", "D", lambda c, d: c != d, "C != D"),
    ]
    return CSP(v, {x: [1, 2, 3, 4] for x in v}, cons)


AUSTRALIA: dict[str, list[str]] = {
    "WA": ["NT", "SA"],
    "NT": ["WA", "SA", "Q"],
    "SA": ["WA", "NT", "Q", "NSW", "V"],
    "Q": ["NT", "SA", "NSW"],
    "NSW": ["Q", "SA", "V"],
    "V": ["SA", "NSW"],
    "T": [],
}


def australia() -> CSP:
    """CSP p17: colour each region red, green or blue so that neighbours differ."""
    edges = sorted({(min(a, b), max(a, b)) for a, ns in AUSTRALIA.items() for b in ns})
    cons: list[Constraint] = [Binary(a, b, lambda x, y: x != y, f"{a} != {b}") for a, b in edges]
    return CSP(list(AUSTRALIA), {x: ["red", "green", "blue"] for x in AUSTRALIA}, cons)


def queens(n: int) -> CSP:
    """N-queens with one queen per column; Q_i is the row of the queen in column i."""
    if not 1 <= n <= 12:
        raise ValueError("n must be between 1 and 12")
    v = [f"Q{i + 1}" for i in range(n)]
    cons: list[Constraint] = []
    for i, j in itertools.combinations(range(n), 2):
        d = j - i

        def ok(a: Value, b: Value, d: int = d) -> bool:
            return a != b and abs(_num(a) - _num(b)) != d

        cons.append(Binary(v[i], v[j], ok, f"{v[i]} and {v[j]} do not attack"))
    return CSP(v, {x: list(range(1, n + 1)) for x in v}, cons)


EXAMPLES = {"four_houses": four_houses, "australia": australia}
