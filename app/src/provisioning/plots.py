"""График результата: накопленные расходы по суткам и структура закупки."""
from __future__ import annotations

import io

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .model import Solution  # noqa: E402


def make_plot_png(sol: Solution) -> bytes:
    p = sol.problem
    k = p.crew * (1 + p.reserve)
    cum, run = [], 0.0
    for d in sol.days:
        run += d.cost_person * k
        cum.append(run)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4), dpi=110)
    ax1.plot([d.day for d in sol.days], cum, marker="o", ms=3, label="накопленная стоимость потребления")
    ax1.axhline(p.budget, color="crimson", ls="--", label="бюджет")
    ax1.set_xlabel("сутки рейса"); ax1.set_ylabel("EUR"); ax1.grid(alpha=.3); ax1.legend()
    ax1.set_title("Расходы по суткам")
    top = sorted(sol.purchase, key=lambda l: -l.cost)[:10][::-1]
    ax2.barh([p.products[l.product_id].name for l in top], [l.cost for l in top], color="#3b7dd8")
    ax2.set_xlabel("EUR"); ax2.set_title("Топ-10 продуктов по стоимости закупки"); ax2.grid(alpha=.3, axis="x")
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()
