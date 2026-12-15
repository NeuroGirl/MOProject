"""Ошибки входных данных, коды возврата CLI, веб-интерфейс."""
import json
import os

import pytest

from src.provisioning.cli import main
from src.provisioning.data_io import load_problem, parse_input
from src.provisioning.errors import InputError

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def test_negative_crew_names_the_field():
    with pytest.raises(InputError) as e:
        load_problem(os.path.join(DATA, "bad_input_negative_crew.json"))
    assert any("'crew'" in m and "минимум" in m for m in e.value.errors)


def test_many_errors_are_all_reported():
    with pytest.raises(InputError) as e:
        load_problem(os.path.join(DATA, "bad_input_many_errors.json"))
    text = str(e.value)
    for field in ("'crew'", "'weeks'", "'budget'", "'price_principle'", "'variety_window'", "'weight'"):
        assert field in text


def test_missing_required_field_and_bad_json(tmp_path):
    with pytest.raises(InputError) as e:
        parse_input({"weeks": 2, "budget": 100}, DATA)
    assert any("'crew' обязательно" in m for m in e.value.errors)
    bad = tmp_path / "x.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(InputError) as e2:
        load_problem(str(bad))
    assert "JSON" in str(e2.value)


def test_unknown_product_in_dishes(tmp_path):
    dishes = json.load(open(os.path.join(DATA, "dishes.json"), encoding="utf-8"))
    dishes["dishes"][0]["ingredients"]["unobtainium"] = 10
    (tmp_path / "dishes.json").write_text(json.dumps(dishes), encoding="utf-8")
    (tmp_path / "products.csv").write_text(open(os.path.join(DATA, "products.csv"), encoding="utf-8").read(),
                                          encoding="utf-8")
    with pytest.raises(InputError) as e:
        parse_input({"crew": 5, "weeks": 1, "budget": 100}, str(tmp_path))
    assert any("unobtainium" in m for m in e.value.errors)


def test_cli_exit_codes(tmp_path, capsys):
    out = str(tmp_path / "out")
    assert main(["--input", os.path.join(DATA, "example_input.json"), "--output-dir", out, "--quiet"]) == 0
    assert "КРИТЕРИЙ" in capsys.readouterr().out
    assert os.path.exists(os.path.join(out, "journal.txt"))
    assert main(["--input", os.path.join(DATA, "bad_input_negative_crew.json"), "--output-dir", out]) == 2
    assert "crew" in capsys.readouterr().err
    tiny = tmp_path / "tiny.json"
    raw = json.load(open(os.path.join(DATA, "example_input.json"), encoding="utf-8"))
    raw.update(budget=10.0, products_file=os.path.join(DATA, "products.csv"),
               dishes_file=os.path.join(DATA, "dishes.json"))
    tiny.write_text(json.dumps(raw), encoding="utf-8")
    assert main(["--input", str(tiny), "--output-dir", out, "--quiet"]) == 3


def test_web_form_roundtrip():
    from src.provisioning.web import create_app
    client = create_app(os.path.join(DATA, "example_input.json")).test_client()
    assert client.get("/").status_code == 200
    r = client.post("/", data={"crew": "6", "weeks": "1", "budget": "400", "price_principle": "mean",
                               "variety_window": "1", "reserve": "0.1",
                               "s_dry": "1500", "s_chilled": "500", "s_frozen": "500"})
    html = r.get_data(as_text=True)
    assert r.status_code == 200 and "Критерий" in html and "Список закупки" in html
    r2 = client.post("/", data={"crew": "-1", "weeks": "1", "budget": "400", "price_principle": "mean",
                                "variety_window": "1", "reserve": "0.1",
                                "s_dry": "1", "s_chilled": "1", "s_frozen": "1"})
    assert "Ошибка входных данных" in r2.get_data(as_text=True)
