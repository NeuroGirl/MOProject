"""Ввод данных: чтение JSON/CSV, валидация с понятными сообщениями об ошибках."""
from __future__ import annotations

import csv
import json
import os
from dataclasses import asdict
from typing import Any, Dict, List

from .errors import InputError
from .model import (PRICE_PRINCIPLES, SLOTS, STORAGE, Dish, Norms, Problem,
                    Product)

TOP_KEYS = {"crew", "weeks", "budget", "price_principle", "variety_window", "reserve",
            "norms", "storage_l", "products_file", "dishes_file"}
REQUIRED_KEYS = ("crew", "weeks", "budget")
MAX_CREW, MAX_WEEKS = 1000, 8
DEFAULT_STORAGE = {"dry": 1500.0, "chilled": 500.0, "frozen": 500.0}


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _number(raw: dict, key: str, errors: List[str], *, lo=None, hi=None,
            integer=False, default=None, where="") -> Any:
    name = f"{where}{key}"
    if key not in raw:
        if default is None:
            errors.append(f"Поле '{name}' обязательно, но отсутствует")
        return default
    v = raw[key]
    if integer:
        if isinstance(v, bool) or not isinstance(v, int):
            errors.append(f"Поле '{name}': ожидается целое число, получено {v!r}")
            return default
    elif not _is_num(v):
        errors.append(f"Поле '{name}': ожидается число, получено {v!r}")
        return default
    if lo is not None and v < lo:
        errors.append(f"Поле '{name}': значение {v} меньше допустимого минимума {lo}")
        return default
    if hi is not None and v > hi:
        errors.append(f"Поле '{name}': значение {v} больше допустимого максимума {hi}")
        return default
    return v


# ----------------------------------------------------------------- справочники
def load_products(path: str, errors: List[str]) -> Dict[str, Product]:
    products: Dict[str, Product] = {}
    cols = ["id", "name", "storage", "kcal", "protein", "fat", "carbs", "price_mean",
            "price_max", "shelf_days", "pack_kg", "volume_l_per_kg"]
    try:
        with open(path, encoding="utf-8", newline="") as f:
            rd = csv.DictReader(f)
            missing = [c for c in cols if c not in (rd.fieldnames or [])]
            if missing:
                errors.append(f"Файл {path}: нет столбцов {', '.join(missing)}")
                return products
            for ln, row in enumerate(rd, start=2):
                pid = (row["id"] or "").strip()
                try:
                    num = {c: float(row[c]) for c in cols[3:]}
                except (TypeError, ValueError):
                    errors.append(f"Файл {path}, строка {ln} (продукт '{pid}'): нечисловое значение")
                    continue
                if row["storage"] not in STORAGE:
                    errors.append(f"Файл {path}, строка {ln}: storage '{row['storage']}' "
                                  f"не из {STORAGE}")
                    continue
                if pid in products:
                    errors.append(f"Файл {path}, строка {ln}: повторный id '{pid}'")
                    continue
                if min(num.values()) < 0 or num["pack_kg"] <= 0 or num["shelf_days"] < 1:
                    errors.append(f"Файл {path}, строка {ln} ('{pid}'): отрицательные значения, "
                                  f"pack_kg<=0 или shelf_days<1")
                    continue
                if num["price_max"] < num["price_mean"]:
                    errors.append(f"Файл {path}, строка {ln} ('{pid}'): price_max < price_mean")
                    continue
                products[pid] = Product(pid, row["name"], row["storage"],
                                        num["kcal"], num["protein"], num["fat"], num["carbs"],
                                        num["price_mean"], num["price_max"],
                                        int(num["shelf_days"]), num["pack_kg"],
                                        num["volume_l_per_kg"])
    except OSError as e:
        errors.append(f"Не удалось прочитать файл продуктов {path}: {e.strerror or e}")
    if not products and not errors:
        errors.append(f"Файл {path}: нет ни одного продукта")
    return products


def load_dishes(path: str, products: Dict[str, Product], errors: List[str]):
    dishes: List[Dish] = []
    supplements: Dict[str, float] = {}
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    except OSError as e:
        errors.append(f"Не удалось прочитать файл блюд {path}: {e.strerror or e}")
        return dishes, supplements
    except json.JSONDecodeError as e:
        errors.append(f"Файл {path} не является корректным JSON: {e}")
        return dishes, supplements

    seen = set()
    for i, d in enumerate(raw.get("dishes", [])):
        did = d.get("id", f"#{i}")
        if did in seen:
            errors.append(f"Блюдо '{did}': повторный id")
            continue
        seen.add(did)
        if d.get("slot") not in SLOTS:
            errors.append(f"Блюдо '{did}': slot должен быть одним из {SLOTS}")
            continue
        ing = d.get("ingredients")
        if not isinstance(ing, dict) or not ing:
            errors.append(f"Блюдо '{did}': нужен непустой словарь ingredients")
            continue
        bad = False
        for pid, g in ing.items():
            if pid not in products:
                errors.append(f"Блюдо '{did}': неизвестный продукт '{pid}'")
                bad = True
            elif not _is_num(g) or g <= 0:
                errors.append(f"Блюдо '{did}': масса '{pid}' должна быть числом > 0, получено {g!r}")
                bad = True
        if not bad:
            dishes.append(Dish(did, d.get("name", did), d["slot"],
                               {k: float(v) for k, v in ing.items()}))
    for slot in SLOTS:
        if not any(d.slot == slot for d in dishes):
            errors.append(f"Нет ни одного блюда для приёма пищи '{slot}'")
    for pid, g in (raw.get("supplements") or {}).items():
        if pid not in products:
            errors.append(f"Добавка: неизвестный продукт '{pid}'")
        elif not _is_num(g) or g < 0:
            errors.append(f"Добавка '{pid}': максимум должен быть числом >= 0, получено {g!r}")
        else:
            supplements[pid] = float(g)
    return dishes, supplements


# ------------------------------------------------------------------- вход
def parse_input(raw: Any, base_dir: str = ".") -> Problem:
    errors: List[str] = []
    if not isinstance(raw, dict):
        raise InputError(["Входные данные должны быть JSON-объектом"])
    for k in raw:
        if k not in TOP_KEYS:
            errors.append(f"Неизвестное поле '{k}'. Допустимые: {', '.join(sorted(TOP_KEYS))}")

    crew = _number(raw, "crew", errors, lo=1, hi=MAX_CREW, integer=True)
    weeks = _number(raw, "weeks", errors, lo=1, hi=MAX_WEEKS, integer=True)
    budget = _number(raw, "budget", errors, lo=0.01)
    window = _number(raw, "variety_window", errors, lo=0, hi=2, integer=True, default=2)
    reserve = _number(raw, "reserve", errors, lo=0.0, hi=0.5, default=0.10)

    principle = raw.get("price_principle", "mean")
    if principle not in PRICE_PRINCIPLES:
        errors.append(f"Поле 'price_principle': допустимо {PRICE_PRINCIPLES}, получено {principle!r}")
        principle = "mean"

    # нормы
    nraw = raw.get("norms", {})
    norms = Norms()
    if not isinstance(nraw, dict):
        errors.append("Поле 'norms' должно быть объектом")
    else:
        vals = asdict(norms)
        for k in nraw:
            if k not in vals:
                errors.append(f"Поле 'norms.{k}' неизвестно. Допустимые: {', '.join(vals)}")
        for k, dv in vals.items():
            if k in nraw:
                v = _number(nraw, k, errors, lo=0.0, default=dv, where="norms.")
                vals[k] = v
        if not any(k.startswith("norms") or "'norms." in k for k in errors):
            n = Norms(**vals)
            if n.kcal_min > n.kcal_max:
                errors.append("norms: kcal_min больше kcal_max")
            if n.fat_min > n.fat_max:
                errors.append("norms: fat_min больше fat_max")
            if n.scale_min > n.scale_max:
                errors.append("norms: scale_min больше scale_max")
            if n.slot_kcal_share_min > 1 / 3:
                errors.append("norms: slot_kcal_share_min не может превышать 1/3")
            norms = n

    # склад
    sraw = raw.get("storage_l", DEFAULT_STORAGE)
    storage_l = dict(DEFAULT_STORAGE)
    if not isinstance(sraw, dict):
        errors.append("Поле 'storage_l' должно быть объектом {dry, chilled, frozen}")
    else:
        for k in sraw:
            if k not in STORAGE:
                errors.append(f"Поле 'storage_l.{k}' неизвестно. Допустимо: {STORAGE}")
        for k in STORAGE:
            if k in sraw:
                v = _number(sraw, k, errors, lo=0.0, default=storage_l[k], where="storage_l.")
                storage_l[k] = float(v)

    # справочники
    pfile = raw.get("products_file", "products.csv")
    dfile = raw.get("dishes_file", "dishes.json")
    if not isinstance(pfile, str) or not isinstance(dfile, str):
        errors.append("Поля 'products_file' и 'dishes_file' должны быть строками-путями")
        raise InputError(errors)
    products = load_products(os.path.join(base_dir, pfile), errors)
    dishes, supplements = ([], {})
    if products:
        dishes, supplements = load_dishes(os.path.join(base_dir, dfile), products, errors)

    if errors:
        raise InputError(errors)
    return Problem(crew=crew, weeks=weeks, budget=float(budget), price_principle=principle,
                   variety_window=window, reserve=float(reserve), norms=norms,
                   storage_l=storage_l, products=products, dishes=dishes,
                   supplements=supplements)


def load_problem(path: str) -> Problem:
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    except OSError as e:
        raise InputError([f"Не удалось прочитать файл {path}: {e.strerror or e}"])
    except json.JSONDecodeError as e:
        raise InputError([f"Файл {path} не является корректным JSON: {e}"])
    return parse_input(raw, os.path.dirname(os.path.abspath(path)))
