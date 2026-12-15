"""Жадный метод: каждые сутки берётся самый дешёвый допустимый набор блюд.

Нужен как базовый метод для сравнения с динамическим программированием.
"""
from __future__ import annotations

import numpy as np

from .base import MenuResult, MenuTask, Method


class GreedyMenuMethod(Method):
    name = "greedy"

    def solve(self, task: MenuTask) -> MenuResult:
        costs = np.asarray(task.day_costs, dtype=float)
        same = np.asarray(task.same, dtype=bool)
        T, K = costs.shape
        seq: list[int] = []
        total = 0.0
        for d in range(T):
            row = costs[d].copy()
            if task.window >= 1 and d >= 1:
                row[same[seq[d - 1]]] = np.inf
            if task.window >= 2 and d >= 2:
                row[same[seq[d - 2]]] = np.inf
            k = int(np.argmin(row))
            if not np.isfinite(row[k]):
                return MenuResult("infeasible", seq, float("inf"), d)
            seq.append(k)
            total += float(row[k])
        return MenuResult("optimal", seq, total, T)
