"""Независимая проверка ограничений: пересчёт по рецептам, а не по выводу ЛП."""
from __future__ import annotations

import math
from typing import Dict, List

from .model import (SLOT_RU, SLOTS, STORAGE, STORAGE_RU, Check, DayPlan, Problem,
                    PurchaseLine)

TOL = 1e-6


def day_nutrients(problem: Problem, dish_ids, scales, supp_g):
    """Нутриенты суток на человека и ккал по приёмам пищи (пересчёт по рецептам)."""
    by_id = {d.id: d for d in problem.dishes}
    total = [0.0, 0.0, 0.0, 0.0]
    slot_kcal = []
    for did, s in zip(dish_ids, scales):
        k_slot = 0.0
        for pid, g in by_id[did].ingredients.items():
            v = problem.products[pid].per_100g() * g * s / 100.0
            for i in range(4):
                total[i] += v[i]
            k_slot += v[0]
        slot_kcal.append(k_slot)
    for pid, g in supp_g.items():
        v = problem.products[pid].per_100g() * g / 100.0
        for i in range(4):
            total[i] += v[i]
    return dict(zip(("kcal", "protein", "fat", "carbs"), total)), tuple(slot_kcal)


def day_cost(problem: Problem, dish_ids, scales, supp_g, prices) -> float:
    by_id = {d.id: d for d in problem.dishes}
    cost = 0.0
    for did, s in zip(dish_ids, scales):
        for pid, g in by_id[did].ingredients.items():
            cost += g * s / 1000.0 * prices[pid]
    for pid, g in supp_g.items():
        cost += g / 1000.0 * prices[pid]
    return cost


def run_checks(problem: Problem, days: List[DayPlan], purchase: List[PurchaseLine],
               criterion: float, storage_used: Dict[str, float]) -> List[Check]:
    nm = problem.norms
    by_id = {d.id: d for d in problem.dishes}
    checks: List[Check] = []

    # C1: ровно одно блюдо на приём пищи в сутки, слот блюда совпадает
    c1 = all(len(d.dish_ids) == 3 and
             all(by_id[x].slot == s for x, s in zip(d.dish_ids, SLOTS)) for d in days)
    checks.append(Check("C1", "Одно блюдо на каждый приём пищи каждых суток", c1,
                        len(days), problem.days, "сут."))

    # C2: разнообразие - минимальный интервал между повторами блюда
    min_gap = math.inf
    for si in range(3):
        last: Dict[str, int] = {}
        for d in days:
            did = d.dish_ids[si]
            if did in last:
                min_gap = min(min_gap, d.day - last[did])
            last[did] = d.day
    need_gap = problem.variety_window + 1
    checks.append(Check("C2", f"Блюдо в приёме пищи не повторяется чаще чем раз в {need_gap} сут.",
                        min_gap >= need_gap, (min_gap if math.isfinite(min_gap) else 0),
                        need_gap, "сут."))

    # C3: срок годности - последние сутки использования продукта <= shelf_days
    worst_margin = math.inf
    worst_name = ""
    last_use: Dict[str, int] = {}
    for d in days:
        used = set()
        for did in d.dish_ids:
            used.update(by_id[did].ingredients)
        used.update(p for p, g in d.supplements_g.items() if g > 1e-9)
        for pid in used:
            last_use[pid] = max(last_use.get(pid, 0), d.day)
    for pid, lu in last_use.items():
        margin = problem.products[pid].shelf_days - lu
        if margin < worst_margin:
            worst_margin, worst_name = margin, pid
    checks.append(Check("C3", "Срок годности: продукт используется не позже shelf_days"
                        + (f" (минимальный запас: {worst_name})" if worst_name else ""),
                        worst_margin >= 0, worst_margin if math.isfinite(worst_margin) else 0,
                        0, "сут."))

    # C4: суточные нормы
    def span(key):
        vals = [d.nutrients[key] for d in days]
        return min(vals), max(vals)
    kmin, kmax = span("kcal"); pmin, _ = span("protein")
    fmin, fmax = span("fat"); cmin, _ = span("carbs")
    checks += [
        Check("C4a", "Калорийность суток не меньше нормы", kmin >= nm.kcal_min - TOL, kmin, nm.kcal_min, "ккал"),
        Check("C4b", "Калорийность суток не больше нормы", kmax <= nm.kcal_max + TOL, kmax, nm.kcal_max, "ккал"),
        Check("C4c", "Белки не меньше нормы", pmin >= nm.protein_min - TOL, pmin, nm.protein_min, "г"),
        Check("C4d", "Жиры не меньше нормы", fmin >= nm.fat_min - TOL, fmin, nm.fat_min, "г"),
        Check("C4e", "Жиры не больше нормы", fmax <= nm.fat_max + TOL, fmax, nm.fat_max, "г"),
        Check("C4f", "Углеводы не меньше нормы", cmin >= nm.carbs_min - TOL, cmin, nm.carbs_min, "г"),
    ]

    # C5: доля калорий каждого приёма пищи
    need5 = nm.slot_kcal_share_min * nm.kcal_min
    worst5 = min(k for d in days for k in d.slot_kcal)
    checks.append(Check("C5", "Каждый приём пищи даёт не меньше заданной доли суточных калорий",
                        worst5 >= need5 - TOL, worst5, need5, "ккал"))

    # C6: границы множителей порций
    smin = min(s for d in days for s in d.scales)
    smax = max(s for d in days for s in d.scales)
    checks.append(Check("C6", "Множители порций в пределах [scale_min, scale_max]",
                        smin >= nm.scale_min - TOL and smax <= nm.scale_max + TOL,
                        smin if smin < nm.scale_min - TOL else smax,
                        nm.scale_min if smin < nm.scale_min - TOL else nm.scale_max, ""))

    # C7: закупка покрывает потребность
    short = min((l.bought_kg - l.need_kg for l in purchase), default=0.0)
    checks.append(Check("C7", "Закуплено не меньше потребности (с резервом) по каждому продукту",
                        short >= -TOL, short, 0.0, "кг"))

    # C8: бюджет
    checks.append(Check("C8", "Стоимость закупки не превышает бюджет", criterion <= problem.budget + TOL,
                        criterion, problem.budget, "EUR"))

    # C9: ёмкость складов
    for cls in STORAGE:
        used, cap = storage_used.get(cls, 0.0), problem.storage_l[cls]
        checks.append(Check(f"C9{cls[0]}", f"Объём закупки влезает: {STORAGE_RU[cls]}",
                            used <= cap + TOL, used, cap, "л"))
    return checks
