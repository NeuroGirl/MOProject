"""Модель задачи: множества, параметры, нормы питания.

Единицы: масса сырья в граммах на человека (блюда, добавки) и в кг (закупка),
деньги в EUR, объём в литрах, нутриенты: ккал и граммы на человека в сутки.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Tuple

import numpy as np

SLOTS: Tuple[str, ...] = ("breakfast", "lunch", "dinner")
SLOT_RU = {"breakfast": "завтрак", "lunch": "обед", "dinner": "ужин"}
STORAGE: Tuple[str, ...] = ("dry", "chilled", "frozen")
STORAGE_RU = {"dry": "сухой склад", "chilled": "холодильник", "frozen": "морозильник"}
NUTRIENTS: Tuple[str, ...] = ("kcal", "protein", "fat", "carbs")
PRICE_PRINCIPLES = ("mean", "guaranteed")


@dataclass(frozen=True)
class Product:
    id: str
    name: str
    storage: str
    kcal: float          # на 100 г
    protein: float       # г на 100 г
    fat: float
    carbs: float
    price_mean: float    # EUR/кг, среднее
    price_max: float     # EUR/кг, наихудшее значение диапазона
    shelf_days: int      # сколько суток продукт пригоден к использованию
    pack_kg: float       # размер минимальной упаковки, кг
    volume_l_per_kg: float

    def per_100g(self) -> np.ndarray:
        return np.array([self.kcal, self.protein, self.fat, self.carbs], dtype=float)


@dataclass(frozen=True)
class Dish:
    id: str
    name: str
    slot: str
    ingredients: Dict[str, float]  # product_id -> граммы сырья на порцию


@dataclass(frozen=True)
class Norms:
    """Суточные нормы на одного человека и границы порций."""
    kcal_min: float = 2800.0
    kcal_max: float = 3400.0
    protein_min: float = 90.0
    fat_min: float = 70.0
    fat_max: float = 120.0
    carbs_min: float = 350.0
    slot_kcal_share_min: float = 0.15
    scale_min: float = 0.6
    scale_max: float = 1.5


@dataclass
class Problem:
    crew: int
    weeks: int
    budget: float
    price_principle: str
    variety_window: int
    reserve: float
    norms: Norms
    storage_l: Dict[str, float]
    products: Dict[str, Product]
    dishes: List[Dish]
    supplements: Dict[str, float]   # product_id -> максимум г на человека в сутки

    @property
    def days(self) -> int:
        return 7 * self.weeks

    def prices(self, principle: str | None = None) -> Dict[str, float]:
        principle = principle or self.price_principle
        if principle == "guaranteed":
            return {pid: p.price_max for pid, p in self.products.items()}
        return {pid: p.price_mean for pid, p in self.products.items()}

    def dishes_by_slot(self) -> List[List[Dish]]:
        return [[d for d in self.dishes if d.slot == s] for s in SLOTS]


@dataclass
class DayPlan:
    day: int                                  # 1..T
    dish_ids: Tuple[str, str, str]            # завтрак, обед, ужин
    scales: Tuple[float, float, float]        # множители порций
    supplements_g: Dict[str, float]           # г на человека
    nutrients: Dict[str, float]               # на человека за сутки
    slot_kcal: Tuple[float, float, float]
    cost_person: float                        # EUR на человека в сутки


@dataclass
class PurchaseLine:
    product_id: str
    need_kg: float       # потребность с резервом
    packs: int
    bought_kg: float
    cost: float          # EUR при ценах выбранного принципа


@dataclass
class Check:
    code: str
    text: str
    ok: bool
    actual: float
    limit: float
    unit: str = ""


@dataclass
class Solution:
    status: str                                  # ok | budget_exceeded | storage_exceeded | constraints_violated | infeasible
    message: str
    problem: Problem
    days: List[DayPlan] = field(default_factory=list)
    purchase: List[PurchaseLine] = field(default_factory=list)
    criterion: float = float("nan")              # стоимость закупки (с упаковками), EUR
    cost_fractional: float = float("nan")        # оптимум ДП до округления упаковок
    cost_at_mean: float = float("nan")
    cost_at_worst: float = float("nan")
    storage_used_l: Dict[str, float] = field(default_factory=dict)
    checks: List[Check] = field(default_factory=list)
    stats: Dict[str, float] = field(default_factory=dict)
    planner: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "ok"
