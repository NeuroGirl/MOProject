"""Командная строка. Коды возврата: 0 - решение допустимо, 2 - ошибка входа,
3 - допустимого решения нет или нарушены ограничения (например, бюджет)."""
from __future__ import annotations

import argparse
import sys

from .data_io import load_problem
from .errors import InputError
from .planner import MENU_METHODS, solve
from .report import format_journal, write_outputs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="provisioning",
                                 description="Оптимальная закупка провизии для рейса")
    ap.add_argument("--input", default="data/example_input.json", help="входной JSON")
    ap.add_argument("--output-dir", default="output", help="куда писать журнал и таблицы")
    ap.add_argument("--planner", choices=sorted(MENU_METHODS), default="bellman")
    ap.add_argument("--plot", action="store_true", help="сохранить график result.png")
    ap.add_argument("--quiet", action="store_true", help="печатать только итоговую строку")
    ap.add_argument("--web", action="store_true", help="запустить веб-интерфейс")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=5000)
    args = ap.parse_args(argv)

    if args.web:
        from .web import create_app
        create_app(args.input).run(host=args.host, port=args.port)
        return 0

    try:
        problem = load_problem(args.input)
    except InputError as e:
        print(e, file=sys.stderr)
        return 2

    sol = solve(problem, args.planner)
    files = write_outputs(sol, args.output_dir)
    if args.plot and sol.days:
        import os
        from .plots import make_plot_png
        path = os.path.join(args.output_dir, "result.png")
        with open(path, "wb") as f:
            f.write(make_plot_png(sol))
        files.append(path)

    if not args.quiet:
        print(format_journal(sol))
        print("\nФайлы: " + ", ".join(files))
    if sol.status == "infeasible":
        print(f"РЕЗУЛЬТАТ: {sol.message}", file=sys.stderr)
        return 3
    print(f"КРИТЕРИЙ: {sol.criterion:.2f} RUB (бюджет {problem.budget:.2f} RUB) - статус: {sol.status}")
    return 0 if sol.ok else 3


if __name__ == "__main__":
    sys.exit(main())
