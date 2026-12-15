"""Исключения приложения."""
from __future__ import annotations


class InputError(Exception):
    """Недопустимые входные данные. Хранит список понятных сообщений."""

    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__(str(self))

    def __str__(self) -> str:
        lines = "\n".join(f" - {e}" for e in self.errors)
        return f"Ошибка входных данных ({len(self.errors)}):\n{lines}"
