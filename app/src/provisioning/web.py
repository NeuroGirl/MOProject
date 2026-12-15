"""Минимальный веб-интерфейс (Flask): форма параметров рейса и страница результата."""
from __future__ import annotations

import base64
import copy
import json
import os

from flask import Flask, render_template_string, request

from .data_io import parse_input
from .errors import InputError
from .model import SLOT_RU, STORAGE, STORAGE_RU
from .planner import solve
from .plots import make_plot_png
from .report import STATUS_RU

PAGE = """<!doctype html><html lang="ru"><head><meta charset="utf-8">
<title>Провизия для рейса</title>
<style>
 body{font-family:system-ui,sans-serif;max-width:1000px;margin:24px auto;padding:0 12px;color:#1d2530}
 h1{font-size:22px} fieldset{border:1px solid #cbd3dd;border-radius:8px;margin-bottom:14px}
 label{display:inline-block;margin:6px 14px 6px 0;font-size:14px} input,select{padding:4px}
 button{background:#1f5fbf;color:#fff;border:0;padding:8px 18px;border-radius:6px;font-size:15px;cursor:pointer}
 table{border-collapse:collapse;width:100%;font-size:13px;margin:8px 0 18px}
 th,td{border:1px solid #d5dbe3;padding:4px 7px;text-align:left} th{background:#eef2f7}
 .ok{color:#17803d;font-weight:600}.bad{color:#c62828;font-weight:600}
 .err{background:#fdecea;border:1px solid #e57373;padding:8px 12px;border-radius:6px}
 .box{background:#f3f7fd;border-radius:8px;padding:10px 14px;margin:12px 0}
</style></head><body>
<h1>Оптимальная закупка провизии для рейса</h1>
<form method="post"><fieldset><legend>Параметры рейса</legend>
 <label>Экипаж, чел. <input type="number" name="crew" min="1" max="300" value="{{f.crew}}"></label>
 <label>Недель <input type="number" name="weeks" min="1" max="26" value="{{f.weeks}}"></label>
 <label>Бюджет, RUB <input type="number" step="any" name="budget" value="{{f.budget}}"></label>
 <label>Цены
  <select name="price_principle">
   <option value="mean" {{'selected' if f.price_principle=='mean'}}>средние</option>
   <option value="guaranteed" {{'selected' if f.price_principle=='guaranteed'}}>гарантированный результат (наихудшие)</option>
  </select></label>
 <label>Разнообразие (окно, сут.)
  <select name="variety_window">{% for w in (0,1,2) %}<option value="{{w}}" {{'selected' if f.variety_window==w}}>{{w}}</option>{% endfor %}</select></label>
 <label>Резерв <input type="number" step="0.01" name="reserve" min="0" max="0.5" value="{{f.reserve}}"></label><br>
 <label>Сухой склад, л <input type="number" name="s_dry" value="{{f.storage_l.dry}}"></label>
 <label>Холодильник, л <input type="number" name="s_chilled" value="{{f.storage_l.chilled}}"></label>
 <label>Морозильник, л <input type="number" name="s_frozen" value="{{f.storage_l.frozen}}"></label>
</fieldset><button type="submit">Рассчитать</button></form>

{% if errors %}<div class="err"><b>Ошибка входных данных:</b><ul>{% for e in errors %}<li>{{e}}</li>{% endfor %}</ul></div>{% endif %}
{% if sol %}
<div class="box"><b>Статус:</b> <span class="{{'ok' if sol.ok else 'bad'}}">{{status_ru}}</span><br>{{sol.message}}
{% if sol.days %}<br><b>Критерий (стоимость закупки):</b> {{'%.2f'|format(sol.criterion)}} RUB из {{'%.2f'|format(sol.problem.budget)}} RUB
 · по средним ценам {{'%.2f'|format(sol.cost_at_mean)}}, по наихудшим {{'%.2f'|format(sol.cost_at_worst)}} RUB
 · {{'%.2f'|format(sol.stats.time_s)}} с, пивотов {{sol.stats.lp_pivots}}, шагов ДП {{sol.stats.dp_iterations}}{% endif %}</div>
{% if plot %}<img alt="график" style="max-width:100%" src="data:image/png;base64,{{plot}}">{% endif %}
{% if sol.days %}
<h3>Меню</h3><table><tr><th>Сутки</th><th>Завтрак</th><th>Обед</th><th>Ужин</th><th>Добавки, г/чел.</th><th>ккал</th><th>Б/Ж/У, г</th></tr>
{% for d in sol.days %}<tr><td>{{d.day}}</td>{% for i in d.dish_ids %}<td>{{dn[i]}} ×{{'%.2f'|format(d.scales[loop.index0])}}</td>{% endfor %}
<td>{% for k,v in d.supplements_g.items() %}{{pn[k]}} {{'%.0f'|format(v)}}{{', ' if not loop.last}}{% endfor %}</td>
<td>{{'%.0f'|format(d.nutrients.kcal)}}</td><td>{{'%.0f'|format(d.nutrients.protein)}}/{{'%.0f'|format(d.nutrients.fat)}}/{{'%.0f'|format(d.nutrients.carbs)}}</td></tr>{% endfor %}</table>
<h3>Список закупки</h3><table><tr><th>Продукт</th><th>Нужно, кг</th><th>Упаковок</th><th>Куплено, кг</th><th>RUB</th></tr>
{% for l in purchase %}<tr><td>{{pn[l.product_id]}}</td><td>{{'%.2f'|format(l.need_kg)}}</td><td>{{l.packs}}</td><td>{{'%.2f'|format(l.bought_kg)}}</td><td>{{'%.2f'|format(l.cost)}}</td></tr>{% endfor %}</table>
<h3>Проверка ограничений</h3><table><tr><th>Код</th><th>Ограничение</th><th>Факт</th><th>Предел</th><th></th></tr>
{% for c in sol.checks %}<tr><td>{{c.code}}</td><td>{{c.text}}</td><td>{{'%.2f'|format(c.actual)}} {{c.unit}}</td><td>{{'%.2f'|format(c.limit)}} {{c.unit}}</td><td class="{{'ok' if c.ok else 'bad'}}">{{'OK' if c.ok else 'НАРУШЕНО'}}</td></tr>{% endfor %}</table>
{% endif %}{% endif %}
</body></html>"""


def create_app(input_path: str = "data/example_input.json") -> Flask:
    app = Flask(__name__)
    input_path = os.path.abspath(input_path)
    base_dir = os.path.dirname(input_path)
    with open(input_path, encoding="utf-8") as fh:
        defaults = json.load(fh)
    defaults.setdefault("storage_l", {"dry": 90000.0, "chilled": 60000.0, "frozen": 100000.0})
    defaults.setdefault("price_principle", "mean")
    defaults.setdefault("variety_window", 2)
    defaults.setdefault("reserve", 0.1)

    def _num(s, integer=False):
        s = (s or "").strip().replace(",", ".")
        try:
            v = float(s)
        except ValueError:
            return s            # нечисловое - отдаём валидатору, он назовёт поле
        return int(v) if integer and v == int(v) else v

    @app.route("/", methods=["GET", "POST"])
    def index():
        form = copy.deepcopy(defaults)
        ctx = {"errors": None, "sol": None, "plot": None}
        if request.method == "POST":
            r = request.form
            form.update({
                "crew": _num(r.get("crew"), True), "weeks": _num(r.get("weeks"), True),
                "budget": _num(r.get("budget")), "price_principle": r.get("price_principle", "mean"),
                "variety_window": _num(r.get("variety_window"), True),
                "reserve": _num(r.get("reserve")),
                "storage_l": {c: _num(r.get(f"s_{c}")) for c in STORAGE},
            })
            try:
                problem = parse_input(form, base_dir)
                sol = solve(problem)
                ctx["sol"] = sol
                if sol.days:
                    ctx["plot"] = base64.b64encode(make_plot_png(sol)).decode()
            except InputError as e:
                ctx["errors"] = e.errors
        if ctx["sol"] is not None:
            p = ctx["sol"].problem
            ctx.update(dn={d.id: d.name for d in p.dishes}, pn={k: v.name for k, v in p.products.items()},
                       purchase=sorted(ctx["sol"].purchase, key=lambda l: -l.cost),
                       status_ru=STATUS_RU.get(ctx["sol"].status, ctx["sol"].status))
        return render_template_string(PAGE, f=form, **ctx)

    return app
