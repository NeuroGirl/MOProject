"""Вывод результата: журнал расчёта, CSV, JSON."""
from __future__ import annotations

import csv
import json
import os
from typing import List

from .model import SLOT_RU, STORAGE, STORAGE_RU, Solution

STATUS_RU = {
    "ok": "допустимое решение найдено",
    "budget_exceeded": "бюджет превышен",
    "storage_exceeded": "склады переполнены",
    "constraints_violated": "нарушены ограничения",
    "infeasible": "допустимого решения нет",
}


def _dish_name(sol: Solution, did: str) -> str:
    return next(d.name for d in sol.problem.dishes if d.id == did)


def _pname(sol: Solution, pid: str) -> str:
    return sol.problem.products[pid].name


def format_journal(sol: Solution) -> str:
    p = sol.problem
    L: List[str] = []
    add = L.append
    add("=" * 72)
    add("ЖУРНАЛ РАСЧЁТА: закупка провизии для рейса")
    add("=" * 72)
    add(f"Экипаж: {p.crew} чел. | Рейс: {p.weeks} нед. ({p.days} сут.) | Бюджет: {p.budget:.2f} RUB")
    add(f"Принцип по ценам: {p.price_principle} | Окно разнообразия: {p.variety_window} | "
        f"Резерв: {p.reserve:.0%} | Метод меню: {sol.planner}")
    add(f"Статус: {STATUS_RU.get(sol.status, sol.status)}")
    if sol.message:
        add(sol.message)
    if sol.status == "infeasible":
        _stats(sol, L)
        return "\n".join(L)

    add("")
    add(f"КРИТЕРИЙ (стоимость закупки с упаковками): {sol.criterion:.2f} RUB")
    add(f"  до округления до упаковок (оптимум ДП): {sol.cost_fractional:.2f} RUB")
    add(f"  то же меню по средним ценам: {sol.cost_at_mean:.2f} RUB | по наихудшим ценам: "
        f"{sol.cost_at_worst:.2f} RUB")
    add(f"  остаток бюджета: {p.budget - sol.criterion:.2f} RUB")

    add("")
    add("ПЕРЕМЕННЫЕ РЕШЕНИЯ: меню по суткам (множители порций; добавки, г/чел.)")
    for d in sol.days:
        names = " | ".join(f"{SLOT_RU[s][0].upper()}: {_dish_name(sol, i)} x{k:.2f}"
                           for s, i, k in zip(("breakfast", "lunch", "dinner"), d.dish_ids, d.scales))
        supp = ", ".join(f"{_pname(sol, k)} {v:.0f}" for k, v in d.supplements_g.items()) or "-"
        add(f"  Сутки {d.day:>2}: {names}")
        add(f"            добавки: {supp}")
        add(f"            {d.nutrients['kcal']:.0f} ккал, Б {d.nutrients['protein']:.0f}, "
            f"Ж {d.nutrients['fat']:.0f}, У {d.nutrients['carbs']:.0f}; {d.cost_person:.2f} RUB/чел.")

    add("")
    add("ПЕРЕМЕННЫЕ РЕШЕНИЯ: список закупки")
    add(f"  {'Продукт':<30}{'нужно, кг':>10}{'упаковок':>10}{'куплено, кг':>13}{'RUB':>10}")
    for l in sorted(sol.purchase, key=lambda x: -x.cost):
        add(f"  {_pname(sol, l.product_id):<30}{l.need_kg:>10.2f}{l.packs:>10d}{l.bought_kg:>13.2f}{l.cost:>10.2f}")

    add("")
    add("ПРОВЕРКА ОГРАНИЧЕНИЙ")
    for c in sol.checks:
        mark = "OK " if c.ok else "НАРУШЕНО"
        add(f"  [{mark}] {c.code}: {c.text}: факт {c.actual:.2f} / предел {c.limit:.2f} {c.unit}")
    add("")
    add("ЗАГРУЗКА СКЛАДОВ")
    for cls in STORAGE:
        add(f"  {STORAGE_RU[cls]}: {sol.storage_used_l.get(cls, 0):.0f} из {p.storage_l[cls]:.0f} л")
    _stats(sol, L)
    return "\n".join(L)


def _stats(sol: Solution, L: List[str]) -> None:
    s = sol.stats
    L.append("")
    L.append("СТАТИСТИКА")
    L.append(f"  Время расчёта: {s.get('time_s', 0):.3f} с")
    L.append(f"  Итерации: симплекс-пивотов {s.get('lp_pivots', 0)} (решено ЛП: {s.get('lp_solved', 0)}), "
             f"шагов ДП {s.get('dp_iterations', 0)}")


def solution_to_dict(sol: Solution) -> dict:
    p = sol.problem
    return {
        "status": sol.status, "message": sol.message, "planner": sol.planner,
        "criterion_rub": sol.criterion, "cost_fractional_rub": sol.cost_fractional,
        "cost_at_mean_rub": sol.cost_at_mean, "cost_at_worst_rub": sol.cost_at_worst,
        "input": {"crew": p.crew, "weeks": p.weeks, "budget": p.budget,
                  "price_principle": p.price_principle, "variety_window": p.variety_window,
                  "reserve": p.reserve},
        "days": [{"day": d.day, "dishes": list(d.dish_ids), "scales": list(d.scales),
                  "supplements_g": d.supplements_g, "nutrients": d.nutrients,
                  "cost_person_rub": d.cost_person} for d in sol.days],
        "purchase": [{"product": l.product_id, "need_kg": l.need_kg, "packs": l.packs,
                      "bought_kg": l.bought_kg, "cost_rub": l.cost} for l in sol.purchase],
        "storage_used_l": sol.storage_used_l,
        "checks": [{"code": c.code, "text": c.text, "ok": bool(c.ok), "actual": float(c.actual),
                    "limit": float(c.limit), "unit": c.unit} for c in sol.checks],
        "stats": {k: float(v) for k, v in sol.stats.items()},
    }


def write_outputs(sol: Solution, outdir: str) -> List[str]:
    os.makedirs(outdir, exist_ok=True)
    written = []

    def path(name):
        full = os.path.join(outdir, name)
        written.append(full)
        return full

    with open(path("journal.txt"), "w", encoding="utf-8") as f:
        f.write(format_journal(sol) + "\n")
    with open(path("result.json"), "w", encoding="utf-8") as f:
        json.dump(solution_to_dict(sol), f, ensure_ascii=False, indent=2)
    if sol.days:
        with open(path("menu.csv"), "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["day", "breakfast", "lunch", "dinner", "scale_b", "scale_l", "scale_d",
                        "supplements", "kcal", "protein", "fat", "carbs", "cost_person_rub"])
            for d in sol.days:
                w.writerow([d.day, *[_dish_name(sol, i) for i in d.dish_ids],
                            *[f"{s:.3f}" for s in d.scales],
                            "; ".join(f"{k}={v:.1f}" for k, v in d.supplements_g.items()),
                            f"{d.nutrients['kcal']:.0f}", f"{d.nutrients['protein']:.1f}",
                            f"{d.nutrients['fat']:.1f}", f"{d.nutrients['carbs']:.1f}",
                            f"{d.cost_person:.3f}"])
        with open(path("purchase.csv"), "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["product_id", "product", "need_kg", "packs", "pack_kg", "bought_kg", "cost_rub"])
            for l in sol.purchase:
                pr = sol.problem.products[l.product_id]
                w.writerow([l.product_id, pr.name, f"{l.need_kg:.3f}", l.packs, pr.pack_kg,
                            f"{l.bought_kg:.3f}", f"{l.cost:.2f}"])
    return written
