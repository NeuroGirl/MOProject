"""Единый интерфейс методов: Method.solve(task) -> result.

Задача нижнего уровня (LPTask) решается симплекс-методом,
задача верхнего уровня (MenuTask) - схемой Беллмана или жадным методом.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, List, Optional

import numpy as np


@dataclass
class LPTask:
    """min c.x  при  A_ub x <= b_ub,  lower <= x <= upper."""
    c: np.ndarray
    A_ub: np.ndarray
    b_ub: np.ndarray
    lower: np.ndarray
    upper: np.ndarray


@dataclass
class LPResult:
    status: str                 # optimal | infeasible | unbounded | iteration_limit
    x: Optional[np.ndarray]
    value: float
    iterations: int


@dataclass
class MenuTask:
    """Многоэтапная задача выбора меню.

    day_costs[d, k] - стоимость суток d при наборе блюд k (inf - недопустимо);
    same[k1, k2]    - True, если наборы k1 и k2 содержат одно и то же блюдо
                      в одном и том же приёме пищи;
    window          - 0, 1 или 2: блюдо не повторяется в одном приёме пищи
                      в течение window предыдущих суток.
    """
    day_costs: np.ndarray
    same: np.ndarray
    window: int


@dataclass
class MenuResult:
    status: str                 # optimal | infeasible
    sequence: List[int] = field(default_factory=list)
    value: float = float("inf")
    iterations: int = 0


class Method(ABC):
    """Общий интерфейс всех методов оптимизации в проекте."""

    name: str = "method"

    @abstractmethod
    def solve(self, task: Any) -> Any:
        """Решить задачу и вернуть результат."""
