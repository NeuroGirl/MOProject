"""Симплекс-метод (двухфазный, табличный, правило Бланда) - собственная реализация.

Решает min c.x при A x <= b, lower <= x <= upper. Границы приводятся
подстановкой x = lower + x' и дополнительными строками x' <= upper - lower.
Правило Бланда гарантирует отсутствие зацикливания при вырожденности.
"""
from __future__ import annotations

import numpy as np

from .base import LPResult, LPTask, Method


class SimplexMethod(Method):
    name = "simplex"

    def __init__(self, tol: float = 1e-9, max_iter: int = 5000):
        self.tol = tol
        self.max_iter = max_iter

    # ------------------------------------------------------------------ API
    def solve(self, task: LPTask) -> LPResult:
        c = np.asarray(task.c, dtype=float)
        A = np.asarray(task.A_ub, dtype=float)
        b = np.asarray(task.b_ub, dtype=float)
        lo = np.asarray(task.lower, dtype=float)
        hi = np.asarray(task.upper, dtype=float)
        n = len(c)

        if np.any(hi < lo - self.tol):
            return LPResult("infeasible", None, float("inf"), 0)

        b_shift = b - A @ lo
        finite = np.isfinite(hi)
        if finite.any():
            U = np.eye(n)[finite]
            A = np.vstack([A, U])
            b_shift = np.concatenate([b_shift, (hi - lo)[finite]])

        status, xp, iters = self._two_phase(c, A, b_shift)
        if status != "optimal":
            return LPResult(status, None, float("inf"), iters)
        x = lo + xp
        return LPResult("optimal", x, float(c @ x), iters)

    # ------------------------------------------------------------ internals
    def _pivot(self, T: np.ndarray, r: int, col: int) -> None:
        T[r] = T[r] / T[r, col]
        f = T[:, col].copy()
        f[r] = 0.0
        T -= np.outer(f, T[r])

    def _iterate(self, T, basis, m, ncols, iters):
        """Итерации симплекса над столбцами 0..ncols-1. Возвращает (статус, iters)."""
        tol = self.tol
        while True:
            row = T[m, :ncols]
            cand = np.nonzero(row < -tol)[0]
            if cand.size == 0:
                return "optimal", iters
            col = int(cand[0])                      # правило Бланда: наименьший индекс
            colv = T[:m, col]
            pos = colv > tol
            if not pos.any():
                return "unbounded", iters
            ratios = np.full(m, np.inf)
            ratios[pos] = T[:m, -1][pos] / colv[pos]
            rmin = ratios.min()
            ties = np.nonzero(ratios <= rmin + 1e-12)[0]
            r = int(min(ties, key=lambda i: basis[i]))
            self._pivot(T, r, col)
            basis[r] = col
            iters += 1
            if iters > self.max_iter:
                return "iteration_limit", iters

    def _two_phase(self, c, A, b):
        tol = self.tol
        m, n = A.shape
        neg = b < 0
        sign = np.where(neg, -1.0, 1.0)
        art_rows = np.nonzero(neg)[0]
        k = len(art_rows)
        total = n + m + k
        T = np.zeros((m + 1, total + 1))
        T[:m, :n] = A * sign[:, None]
        T[:m, n:n + m] = np.diag(sign)
        for j, i in enumerate(art_rows):
            T[i, n + m + j] = 1.0
        T[:m, -1] = b * sign
        basis = list(range(n, n + m))
        for j, i in enumerate(art_rows):
            basis[i] = n + m + j

        iters = 0
        if k:
            # Фаза 1: min сумма искусственных переменных
            T[m, n + m:total] = 1.0
            for i in art_rows:
                T[m] -= T[i]
            status, iters = self._iterate(T, basis, m, total, iters)
            if status == "iteration_limit":
                return status, None, iters
            if -T[m, -1] > 1e-7:
                return "infeasible", None, iters
            # вывод искусственных переменных из базиса
            keep_rows = list(range(m))
            for i in range(m):
                if basis[i] >= n + m:
                    nz = np.nonzero(np.abs(T[i, :n + m]) > tol)[0]
                    if nz.size:
                        self._pivot(T, i, int(nz[0]))
                        basis[i] = int(nz[0])
                        iters += 1
                    else:
                        keep_rows.remove(i)        # линейно зависимая строка
            rows = keep_rows + [m]
            T = np.delete(T[rows], np.s_[n + m:total], axis=1)
            basis = [basis[i] for i in keep_rows]
            m = len(keep_rows)
        else:
            T = T[:, :n + m + 1]

        # Фаза 2: исходный критерий
        cfull = np.concatenate([c, np.zeros(m if k == 0 else T.shape[1] - 1 - n)])
        T[m, :] = 0.0
        T[m, :len(cfull)] = cfull
        for i, bi in enumerate(basis):
            if cfull[bi] != 0.0:
                T[m] -= cfull[bi] * T[i]
        ncols = T.shape[1] - 1
        status, iters = self._iterate(T, basis, m, ncols, iters)
        if status != "optimal":
            return status, None, iters
        x = np.zeros(n)
        for i, bi in enumerate(basis):
            if bi < n:
                x[bi] = T[i, -1]
        return "optimal", np.maximum(x, 0.0), iters
