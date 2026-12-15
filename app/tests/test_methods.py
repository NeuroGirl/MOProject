"""Тесты методов: известный ответ малого примера, сверка с независимым методом."""
import itertools

import numpy as np
import pytest
from scipy.optimize import linprog   # только для сверки

from src.provisioning.methods import (BellmanMenuMethod, GreedyMenuMethod, LPTask, MenuTask,
                                  SimplexMethod)


def test_simplex_known_answer():
    # max 3x+5y: x<=4, 2y<=12, 3x+2y<=18  ->  x=2, y=6, F=36 (классический пример)
    task = LPTask(c=np.array([-3.0, -5.0]), A_ub=np.array([[3.0, 2.0]]), b_ub=np.array([18.0]),
                  lower=np.zeros(2), upper=np.array([4.0, 6.0]))
    r = SimplexMethod().solve(task)
    assert r.status == "optimal"
    assert r.x == pytest.approx([2.0, 6.0])
    assert r.value == pytest.approx(-36.0)


def test_simplex_phase1_ge_constraint():
    # min 2x+3y: x+y>=4, x+3y>=6  -> (3,1), F=9
    task = LPTask(c=np.array([2.0, 3.0]), A_ub=np.array([[-1.0, -1.0], [-1.0, -3.0]]),
                  b_ub=np.array([-4.0, -6.0]), lower=np.zeros(2), upper=np.full(2, np.inf))
    r = SimplexMethod().solve(task)
    assert r.status == "optimal" and r.value == pytest.approx(9.0)
    assert r.x == pytest.approx([3.0, 1.0])


def test_simplex_infeasible_and_unbounded():
    inf = LPTask(np.array([1.0]), np.array([[-1.0]]), np.array([-5.0]),
                 np.zeros(1), np.array([2.0]))            # x>=5 и x<=2
    assert SimplexMethod().solve(inf).status == "infeasible"
    unb = LPTask(np.array([-1.0]), np.array([[-1.0]]), np.array([0.0]),
                 np.zeros(1), np.array([np.inf]))
    assert SimplexMethod().solve(unb).status == "unbounded"


def test_simplex_matches_scipy_on_random_lps():
    rng = np.random.default_rng(42)
    for _ in range(80):
        n, m = int(rng.integers(2, 7)), int(rng.integers(1, 8))
        A, b, c = rng.normal(size=(m, n)), rng.normal(size=m) * 2 + 1, rng.normal(size=n)
        lo = rng.uniform(0, 1, n)
        hi = lo + rng.uniform(0.5, 4, n)
        mine = SimplexMethod().solve(LPTask(c, A, b, lo, hi))
        ref = linprog(c, A_ub=A, b_ub=b, bounds=list(zip(lo, hi)), method="highs")
        if ref.status == 2:
            assert mine.status == "infeasible"
        else:
            assert mine.status == "optimal" and mine.value == pytest.approx(ref.fun, abs=1e-6)


def _brute(costs, same, window):
    T, K = costs.shape
    best = np.inf
    for seq in itertools.product(range(K), repeat=T):
        ok = all(not (window >= 1 and d >= 1 and same[seq[d - 1], seq[d]]) and
                 not (window >= 2 and d >= 2 and same[seq[d - 2], seq[d]]) for d in range(T))
        if ok:
            best = min(best, sum(costs[d, seq[d]] for d in range(T)))
    return best


@pytest.mark.parametrize("window", [0, 1, 2])
def test_bellman_equals_bruteforce(window):
    rng = np.random.default_rng(window + 7)
    for _ in range(15):
        T, K = 5, 4
        costs = rng.uniform(1, 5, (T, K))
        costs[rng.random((T, K)) < 0.15] = np.inf
        same = rng.random((K, K)) < 0.4
        same = same | same.T | np.eye(K, dtype=bool)
        res = BellmanMenuMethod().solve(MenuTask(costs, same, window))
        expected = _brute(costs, same, window)
        if np.isinf(expected):
            assert res.status == "infeasible"
        else:
            assert res.status == "optimal" and res.value == pytest.approx(expected)
            seq = res.sequence                                    # восстановленный путь допустим
            assert sum(costs[d, seq[d]] for d in range(T)) == pytest.approx(res.value)
            for d in range(1, T):
                if window >= 1:
                    assert not same[seq[d - 1], seq[d]]
                if window >= 2 and d >= 2:
                    assert not same[seq[d - 2], seq[d]]


def test_bellman_not_worse_than_greedy():
    rng = np.random.default_rng(3)
    for _ in range(20):
        costs = rng.uniform(1, 5, (8, 6))
        same = np.eye(6, dtype=bool)
        dp = BellmanMenuMethod().solve(MenuTask(costs, same, 1))
        gr = GreedyMenuMethod().solve(MenuTask(costs, same, 1))
        assert dp.value <= gr.value + 1e-9
