"""Оркестрация решения: ЛП суток -> схема Беллмана по дням -> закупка -> проверка.

Блоки соответствуют схеме решения:
  1) таблица стоимости суток c_d(k) (ЛП, симплекс) с учётом сроков годности;
  2) выбор последовательности наборов блюд (Беллман / жадный);
  3) агрегирование в список закупки с округлением до упаковок;
  4) независимая проверка ограничений.
"""
from __future__ import annotations

import itertools
import math
import time
from typing import Dict, FrozenSet, List, Tuple

import numpy as np

from .checks import day_cost, day_nutrients, run_checks
from .diet_lp import DietLPBuilder
from .methods import (BellmanMenuMethod, GreedyMenuMethod, LPResult, MenuTask, Method,
                      SimplexMethod)
from .model import SLOTS, STORAGE, DayPlan, Problem, PurchaseLine, Solution

MENU_METHODS = {"bellman": BellmanMenuMethod, "greedy": GreedyMenuMethod}


def solve(problem: Problem, planner: str = "bellman", lp_method: Method | None = None) -> Solution:
    if planner not in MENU_METHODS:
        raise ValueError(f"Неизвестный метод меню '{planner}'. Допустимо: {sorted(MENU_METHODS)}")
    t0 = time.perf_counter()
    lp = lp_method or SimplexMethod()
    menu_method = MENU_METHODS[planner]()
    prices = problem.prices()
    builder = DietLPBuilder(problem, prices)

    by_slot = problem.dishes_by_slot()
    triples = list(itertools.product(*[range(len(x)) for x in by_slot]))
    K = len(triples)
    same = np.zeros((K, K), dtype=bool)
    for si in range(3):
        arr = np.array([t[si] for t in triples])
        same |= arr[:, None] == arr[None, :]

    stats = {"lp_solved": 0, "lp_pivots": 0}
    cache: Dict[FrozenSet[str], Tuple[np.ndarray, list]] = {}

    def regime_table(unavail: FrozenSet[str]):
        """Стоимости всех наборов блюд, если продукты из unavail уже испорчены."""
        if unavail in cache:
            return cache[unavail]
        supp_ids = [pid for pid in problem.supplements if pid not in unavail]
        costs = np.full(K, np.inf)
        sols: list = [None] * K
        for ti, t in enumerate(triples):
            dishes = [by_slot[s][t[s]] for s in range(3)]
            if any(pid in unavail for d in dishes for pid in d.ingredients):
                continue
            res: LPResult = lp.solve(builder.build(dishes, supp_ids))
            stats["lp_solved"] += 1
            stats["lp_pivots"] += res.iterations
            if res.status == "optimal":
                costs[ti] = res.value
                sols[ti] = (res.x, supp_ids)
        cache[unavail] = (costs, sols)
        return cache[unavail]

    day_regimes = []
    for d in range(1, problem.days + 1):
        unavail = frozenset(pid for pid, p in problem.products.items() if p.shelf_days < d)
        day_regimes.append(unavail)
    day_costs = np.vstack([regime_table(r)[0] for r in day_regimes])

    res = menu_method.solve(MenuTask(day_costs, same, problem.variety_window))
    stats["dp_iterations"] = res.iterations
    if res.status != "optimal":
        stats["time_s"] = time.perf_counter() - t0
        return Solution("infeasible",
                        "Допустимого меню не существует при заданных нормах, сроках годности и "
                        "правиле разнообразия (ослабьте variety_window или нормы, "
                        "либо добавьте блюда с долгим сроком хранения).",
                        problem, stats=stats, planner=planner)

    # ---- восстановление планов суток
    days: List[DayPlan] = []
    for d, k in enumerate(res.sequence, start=1):
        x, supp_ids = regime_table(day_regimes[d - 1])[1][k]
        t = triples[k]
        dishes = [by_slot[s][t[s]] for s in range(3)]
        scales = tuple(float(v) for v in x[:3])
        supp = {pid: float(g) for pid, g in zip(supp_ids, x[3:]) if g > 1e-9}
        ids = tuple(dd.id for dd in dishes)
        nut, slot_kcal = day_nutrients(problem, ids, scales, supp)
        days.append(DayPlan(d, ids, scales, supp, nut, slot_kcal,
                            day_cost(problem, ids, scales, supp, prices)))

    # ---- закупка
    need_g: Dict[str, float] = {}
    by_id = {d.id: d for d in problem.dishes}
    for dp in days:
        for did, s in zip(dp.dish_ids, dp.scales):
            for pid, g in by_id[did].ingredients.items():
                need_g[pid] = need_g.get(pid, 0.0) + g * s
        for pid, g in dp.supplements_g.items():
            need_g[pid] = need_g.get(pid, 0.0) + g
    k_scale = problem.crew * (1.0 + problem.reserve) / 1000.0
    purchase: List[PurchaseLine] = []
    storage_used = {c: 0.0 for c in STORAGE}
    price_sel = prices
    for pid in sorted(need_g):
        p = problem.products[pid]
        need_kg = need_g[pid] * k_scale
        packs = max(1, math.ceil(need_kg / p.pack_kg - 1e-9))
        bought = packs * p.pack_kg
        purchase.append(PurchaseLine(pid, need_kg, packs, bought, bought * price_sel[pid]))
        storage_used[p.storage] += bought * p.volume_l_per_kg

    def total_at(principle: str) -> float:
        pr = problem.prices(principle)
        return sum(l.bought_kg * pr[l.product_id] for l in purchase)

    criterion = sum(l.cost for l in purchase)
    sol = Solution("ok", "", problem, days, purchase, criterion,
                   cost_fractional=res.value * problem.crew * (1.0 + problem.reserve),
                   cost_at_mean=total_at("mean"), cost_at_worst=total_at("guaranteed"),
                   storage_used_l=storage_used, planner=planner)
    sol.checks = run_checks(problem, days, purchase, criterion, storage_used)
    failed = [c for c in sol.checks if not c.ok]
    if not failed:
        sol.message = "Все жёсткие ограничения выполнены."
    else:
        codes = {c.code for c in failed}
        if codes == {"C8"}:
            sol.status = "budget_exceeded"
            sol.message = (f"Бюджет {problem.budget:.2f} EUR недостаточен: минимальная найденная "
                           f"стоимость закупки {criterion:.2f} EUR.")
        elif codes <= {"C9d", "C9c", "C9f", "C8"} and any(c.startswith("C9") for c in codes):
            sol.status = "storage_exceeded"
            sol.message = "Закупка не помещается на складах: " + ", ".join(
                f"{c.text.split(': ')[1]} ({c.actual:.0f} л > {c.limit:.0f} л)"
                for c in failed if c.code.startswith("C9"))
            if "C8" in codes:
                sol.message += f"; также превышен бюджет ({criterion:.2f} > {problem.budget:.2f} EUR)."
        else:
            sol.status = "constraints_violated"
            sol.message = "Нарушены ограничения: " + ", ".join(sorted(codes))
    stats["time_s"] = time.perf_counter() - t0
    stats["lp_regimes"] = len(cache)
    sol.stats = stats
    return sol
