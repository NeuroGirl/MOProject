"""Схема динамического программирования Беллмана по суткам.

Этап d - сутки d. Состояние - пара наборов блюд (d-2, d-1): этого достаточно,
чтобы проверить запрет повтора блюда в течение окна до 2 суток.
Уравнение: V_d(b, c) = c_d(c) + min_a { V_{d-1}(a, b) : допустимо(a, b, c) }.
"""
from __future__ import annotations

import numpy as np

from .base import MenuResult, MenuTask, Method

INF = np.inf


class BellmanMenuMethod(Method):
    name = "bellman"

    def solve(self, task: MenuTask) -> MenuResult:
        costs = np.asarray(task.day_costs, dtype=float)
        T, K = costs.shape
        S = K + 1                                  # индекс K - "до начала рейса"
        allowed = ~np.asarray(task.same, dtype=bool)

        def pad(mat, enabled):
            full = np.ones((S, S), dtype=bool)
            if enabled:
                full[:K, :K] = mat
            return full

        # аддитивные маски штрафов: 0 - допустимо, inf - запрещено
        pen1 = np.where(pad(allowed, task.window >= 1), 0.0, INF)   # смежные сутки
        pen2 = np.where(pad(allowed, task.window >= 2), 0.0, INF)   # через сутки

        V = np.full((S, S), INF)
        V[K, :K] = costs[0]
        iterations = int(np.isfinite(costs[0]).sum())
        backptr = []

        for d in range(1, T):
            W = np.full((S, S), INF)
            bp = np.zeros((S, S), dtype=np.int32)
            cols = np.arange(S)
            for c in range(K):
                cc = costs[d, c]
                if not np.isfinite(cc):
                    continue
                M = V + pen2[:, c][:, None] + pen1[:, c][None, :]
                a_best = M.argmin(axis=0)
                vals = M[a_best, cols]
                W[:, c] = vals + cc
                bp[:, c] = a_best
                iterations += 1
            V = W
            backptr.append(bp)

        flat = int(np.argmin(V))
        a, b = divmod(flat, S)
        best = float(V[a, b])
        if not np.isfinite(best):
            return MenuResult("infeasible", [], INF, iterations)

        seq = [0] * T
        seq[T - 1] = b
        if T >= 2:
            seq[T - 2] = a
        for d in range(T - 1, 1, -1):               # d >= 2: x_{d-2} из указателя этапа d
            seq[d - 2] = int(backptr[d - 1][seq[d - 1], seq[d]])
        return MenuResult("optimal", seq, best, iterations)
