"""Подзадача одних суток: ЛП по размерам порций и добавкам.

Переменные x = (s_breakfast, s_lunch, s_dinner, u_1..u_K):
s - множитель порции блюда (безразмерный), u - добавка в граммах на человека.
Критерий - стоимость суток на человека (EUR).
"""
from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

import numpy as np

from .methods.base import LPTask
from .model import Dish, Problem


class DietLPBuilder:
    def __init__(self, problem: Problem, prices: Dict[str, float]):
        self.p = problem
        self.prices = prices
        self._dish_cache: Dict[str, Tuple[np.ndarray, float]] = {}

    def dish_coeffs(self, dish: Dish) -> Tuple[np.ndarray, float]:
        """Нутриенты (4) и стоимость (EUR) одной порции блюда при множителе 1."""
        if dish.id not in self._dish_cache:
            nut = np.zeros(4)
            cost = 0.0
            for pid, g in dish.ingredients.items():
                nut += g / 100.0 * self.p.products[pid].per_100g()
                cost += g / 1000.0 * self.prices[pid]
            self._dish_cache[dish.id] = (nut, cost)
        return self._dish_cache[dish.id]

    def build(self, triple: Sequence[Dish], supp_ids: List[str]) -> LPTask:
        nm = self.p.norms
        nvar = 3 + len(supp_ids)
        N = np.zeros((4, nvar))                  # вклад переменных в [ккал, белки, жиры, углеводы]
        c = np.zeros(nvar)
        for j, dish in enumerate(triple):
            nut, cost = self.dish_coeffs(dish)
            N[:, j] = nut
            c[j] = cost
        for k, pid in enumerate(supp_ids):
            N[:, 3 + k] = self.p.products[pid].per_100g() / 100.0
            c[3 + k] = self.prices[pid] / 1000.0

        rows, rhs = [], []
        def add(row, b):
            rows.append(row); rhs.append(b)

        add(N[0], nm.kcal_max)                   # C4: ккал <= max
        add(-N[0], -nm.kcal_min)                 # C4: ккал >= min
        add(-N[1], -nm.protein_min)              # C4: белки >= min
        add(N[2], nm.fat_max)                    # C4: жиры <= max
        add(-N[2], -nm.fat_min)                  # C4: жиры >= min
        add(-N[3], -nm.carbs_min)                # C4: углеводы >= min
        for j in range(3):                       # C5: доля калорий приёма пищи
            row = np.zeros(nvar)
            row[j] = -N[0, j]
            add(row, -nm.slot_kcal_share_min * nm.kcal_min)

        lower = np.concatenate([np.full(3, nm.scale_min), np.zeros(len(supp_ids))])
        upper = np.concatenate([np.full(3, nm.scale_max),
                                [self.p.supplements[pid] for pid in supp_ids]])
        return LPTask(c, np.array(rows), np.array(rhs), lower, upper)
