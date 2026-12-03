"""Spike: CVXPY + Clarabel install and solve on this platform (ADR-004, ADR-023).

Run in a throwaway environment, e.g.:
    uv run --isolated --python 3.12 --with cvxpy --with clarabel --with numpy \
        python experiments/spikes/cvxpy_spike.py

Uses a synthetic, seeded covariance matrix (not market data). Checks:
1. Clarabel is an installed solver.
2. Fully-invested min-variance (no other constraints) matches the closed form
   w* = S^-1 1 / (1' S^-1 1) to 1e-6.
3. A long-only, capped problem solves to optimality and satisfies its constraints.
"""

from __future__ import annotations

import json
import platform
import sys
import time

import cvxpy as cp
import numpy as np


def main() -> int:
    rng = np.random.default_rng(487)
    n = 25
    a = rng.normal(size=(n, 3 * n))
    sigma = a @ a.T / (3 * n) + 1e-3 * np.eye(n)  # synthetic SPD matrix

    w = cp.Variable(n)
    t0 = time.perf_counter()
    unconstrained = cp.Problem(cp.Minimize(cp.quad_form(w, sigma)), [cp.sum(w) == 1])
    unconstrained.solve(solver=cp.CLARABEL)
    t_unc = time.perf_counter() - t0
    ones = np.ones(n)
    inv = np.linalg.solve(sigma, ones)
    closed = inv / ones.dot(inv)
    err = float(np.max(np.abs(w.value - closed)))

    w2 = cp.Variable(n)
    t0 = time.perf_counter()
    capped = cp.Problem(
        cp.Minimize(cp.quad_form(w2, sigma)), [cp.sum(w2) == 1, w2 >= 0, w2 <= 0.10]
    )
    capped.solve(solver=cp.CLARABEL)
    t_cap = time.perf_counter() - t0
    v = w2.value
    result = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "cvxpy": cp.__version__,
        "installed_solvers": cp.installed_solvers(),
        "unconstrained_status": unconstrained.status,
        "closed_form_max_abs_error": err,
        "closed_form_ok": err < 1e-6,
        "capped_status": capped.status,
        "capped_sum": float(v.sum()),
        "capped_min": float(v.min()),
        "capped_max": float(v.max()),
        "capped_constraints_ok": bool(
            abs(v.sum() - 1) < 1e-7 and v.min() > -1e-7 and v.max() < 0.10 + 1e-7
        ),
        "solve_seconds": {"unconstrained": round(t_unc, 4), "capped": round(t_cap, 4)},
    }
    sys.stdout.write(json.dumps(result, indent=2) + "\n")
    return 0 if result["closed_form_ok"] and result["capped_constraints_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
