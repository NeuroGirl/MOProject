"""Тесты решения целиком: допустимость, цепочка сходится, ограничения проверены независимо."""
import os

import pytest

from src.provisioning.data_io import load_problem
from src.provisioning.planner import solve

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


@pytest.fixture(scope="module")
def problem():
    p = load_problem(os.path.join(DATA, "example_input.json"))
    p.weeks = 1
    return p


def test_solution_is_feasible(problem):
    sol = solve(problem)
    assert sol.status == "ok"
    assert all(c.ok for c in sol.checks)
    assert sol.criterion <= problem.budget
    assert len(sol.days) == 7


def test_criterion_consistent_with_purchase(problem):
    sol = solve(problem)
    assert sol.criterion == pytest.approx(sum(l.cost for l in sol.purchase))
    # округление до упаковок не может удешевить закупку
    assert sol.criterion >= sol.cost_fractional - 1e-9
    # наихудшие цены не дешевле средних
    assert sol.cost_at_worst >= sol.cost_at_mean


def test_bellman_not_worse_than_greedy_on_real_data(problem):
    dp, gr = solve(problem, "bellman"), solve(problem, "greedy")
    assert dp.cost_fractional <= gr.cost_fractional + 1e-6


def test_variety_rule_respected(problem):
    sol = solve(problem)
    for si in range(3):
        for a, b in zip(sol.days, sol.days[1:]):
            assert a.dish_ids[si] != b.dish_ids[si]


def test_shelf_life_respected():
    p = load_problem(os.path.join(DATA, "example_input.json"))
    p.weeks = 4
    p.budget = 500000.0
    sol = solve(p)
    assert sol.status == "ok"
    by_id = {d.id: d for d in p.dishes}
    for d in sol.days:
        for did in d.dish_ids:
            for pid in by_id[did].ingredients:
                assert p.products[pid].shelf_days >= d.day


def test_tiny_budget_reported_not_hidden(problem):
    problem.budget = 50.0
    try:
        sol = solve(problem)
    finally:
        problem.budget = 1200.0
    assert sol.status == "budget_exceeded"
    assert any(c.code == "C8" and not c.ok for c in sol.checks)


def test_guaranteed_principle_costs_more(problem):
    mean = solve(problem)
    problem.price_principle = "guaranteed"
    try:
        worst = solve(problem)
    finally:
        problem.price_principle = "mean"
    assert worst.criterion >= mean.criterion
    # ДП минимизирует стоимость ДО округления до упаковок; после округления возможен
    # разброс не более суммы стоимостей упаковок, поэтому сравниваем с таким допуском
    slack = sum(problem.products[l.product_id].pack_kg * problem.products[l.product_id].price_max
                for l in mean.purchase + worst.purchase)
    assert worst.criterion <= mean.cost_at_worst + slack
