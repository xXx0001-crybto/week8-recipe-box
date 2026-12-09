import pytest
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def _make(ingredients):
    r = client.post("/recipes", json={"title": "Scale me", "ingredients": ingredients, "tags": ["t"]})
    return r.json()["id"]


def _scaled(ingredients, factor):
    rid = _make(ingredients)
    r = client.get(f"/recipes/{rid}/scaled", params={"factor": factor})
    assert r.status_code == 200
    return r.json()


def test_scaling_basic_double():
    data = _scaled(["200 g flour", "2 eggs", "1.5 cups milk"], 2)
    assert data["ingredients"] == ["400 g flour", "4 eggs", "3 cups milk"]
    assert data["title"] == "Scale me"
    assert data["tags"] == ["t"]


def test_scaling_halve_and_decimals():
    data = _scaled(["1 egg", "1.5 cups milk", "3 tbsp oil"], 0.5)
    assert data["ingredients"] == ["1/2 egg", "3/4 cups milk", "1 1/2 tbsp oil"]


def test_scaling_fractions_and_mixed():
    data = _scaled(["1/2 cup sugar", "1 1/2 cups milk"], 2)
    assert data["ingredients"] == ["1 cup sugar", "3 cups milk"]


def test_scaling_no_space_unit():
    assert _scaled(["200g flour"], 3)["ingredients"] == ["600g flour"]


def test_scaling_range():
    assert _scaled(["2-3 cloves garlic"], 2)["ingredients"] == ["4-6 cloves garlic"]


def test_scaling_unparseable_unchanged():
    items = ["salt to taste", "a pinch of pepper", "", "Juice of 2 lemons"]
    data = _scaled(items, 4)
    assert data["ingredients"] == items
    assert [n["index"] for n in data["notes"]] == [0, 1, 2, 3]
    assert {n["status"] for n in data["notes"]} == {"unscaled"}


def test_scaling_factor_one_identity():
    items = ["200 g flour", "salt", "1/3 cup sugar", "1/4 tsp salt", "1.5 cups milk",
             "\u00bd cup oil", "1\u00bd cups x", "2 - 3 eggs", "1,5 kg", "0.333 g"]
    data = _scaled(items, 1)
    assert data["ingredients"] == items
    assert data["notes"] == [{"index": 1, "ingredient": "salt", "status": "unscaled"},
                             {"index": 8, "ingredient": "1,5 kg", "status": "unscaled"}]


def test_scaling_rounding():
    assert _scaled(["1 cup rice"], 0.333)["ingredients"] == ["1/3 cup rice"]
    assert _scaled(["1 cup rice"], 0.55)["ingredients"] == ["0.55 cup rice"]
    assert _scaled(["100 g rice"], 1.234)["ingredients"] == ["123.4 g rice"]


def test_scaling_does_not_modify_stored_recipe():
    rid = _make(["100 g butter"])
    client.get(f"/recipes/{rid}/scaled", params={"factor": 5})
    assert client.get(f"/recipes/{rid}").json()["ingredients"] == ["100 g butter"]


def test_scaling_unknown_recipe_404():
    assert client.get("/recipes/99999/scaled", params={"factor": 2}).status_code == 404


@pytest.mark.parametrize("factor", ["0", "-1", "abc", "nan", "inf", "100000"])
def test_scaling_invalid_factor_422(factor):
    rid = _make(["1 egg"])
    assert client.get(f"/recipes/{rid}/scaled", params={"factor": factor}).status_code == 422


def test_scaling_missing_factor_422():
    rid = _make(["1 egg"])
    assert client.get(f"/recipes/{rid}/scaled").status_code == 422


def test_scaling_zero_denominator_unchanged():
    assert _scaled(["1/0 cup mystery"], 2)["ingredients"] == ["1/0 cup mystery"]


def test_scaling_fraction_output():
    data = _scaled(["1/3 cup sugar", "1/4 tsp salt", "1/3 cup oil", "1 cup flour"], 2)
    assert data["ingredients"] == ["2/3 cup sugar", "1/2 tsp salt", "2/3 cup oil", "2 cup flour"]
    assert _scaled(["1/3 cup sugar"], 1.5)["ingredients"] == ["1/2 cup sugar"]
    assert _scaled(["1 cup flour"], 2.5)["ingredients"] == ["2 1/2 cup flour"]
    assert _scaled(["3 eggs"], 1 / 3)["ingredients"] == ["1 eggs"]  # no pluralisation


def test_scaling_unicode_fractions():
    data = _scaled(["\u00bd cup milk", "1\u00bd cups flour", "1 \u00be tsp salt", "\u2153 cup"], 2)
    assert data["ingredients"] == ["1 cup milk", "3 cups flour", "3 1/2 tsp salt", "2/3 cup"]
    assert data["notes"] == []


def test_scaling_scientific_and_decimal_comma_unscaled():
    items = ["1e3 g salt", "1E-3 g salt", "1,5 kg potatoes"]
    data = _scaled(items, 2)
    assert data["ingredients"] == items
    assert len(data["notes"]) == 3


def test_scaling_unit_attached():
    assert _scaled(["2tbsp oil", "200g flour"], 2)["ingredients"] == ["4tbsp oil", "400g flour"]


def test_scaling_tiny_result_not_zero():
    assert _scaled(["1 tsp salt"], 0.001)["ingredients"] == ["0.001 tsp salt"]
    assert _scaled(["1 tsp salt"], 0.004)["ingredients"] == ["0.004 tsp salt"]


def test_scaling_x_multiplier_line():
    assert _scaled(["3 x 100 g chocolate"], 2)["ingredients"] == ["6 x 100 g chocolate"]


def test_scaling_range_styles():
    data = _scaled(["1/2-1 tsp salt", "1 - 2 cups milk", "2\u20133 eggs"], 2)
    assert data["ingredients"] == ["1-2 tsp salt", "2 - 4 cups milk", "4\u20136 eggs"]


def test_scaling_factor_bounds_and_field():
    rid = _make(["1 g salt"])
    r = client.get(f"/recipes/{rid}/scaled", params={"factor": 1000})
    assert r.status_code == 200
    assert r.json()["ingredients"] == ["1000 g salt"]
    assert r.json()["factor"] == 1000
    assert client.get(f"/recipes/{rid}/scaled", params={"factor": 1000.01}).status_code == 422


def test_scaling_large_values_decimal():
    assert _scaled(["250 g flour"], 1.33)["ingredients"] == ["332.5 g flour"]


def test_scaling_word_ranges():
    data = _scaled(["2 to 3 cups flour", "1 or 2 eggs", "1/2 to 1 tsp salt"], 2)
    assert data["ingredients"] == ["4 to 6 cups flour", "2 or 4 eggs", "1 to 2 tsp salt"]
    assert data["notes"] == []


def test_scaling_partial_notes():
    data = _scaled(["1 cup (240 ml) milk", "3 x 100 g chocolate", "2 eggs"], 2)
    assert data["ingredients"] == ["2 cup (240 ml) milk", "6 x 100 g chocolate", "4 eggs"]
    assert data["notes"] == [
        {"index": 0, "ingredient": "1 cup (240 ml) milk", "status": "partial"},
        {"index": 1, "ingredient": "3 x 100 g chocolate", "status": "partial"},
    ]


def test_scaling_notes_duplicates_and_empty():
    data = _scaled(["salt", "salt", "", "2 eggs", "Salt"], 2)
    assert [(n["index"], n["ingredient"]) for n in data["notes"]] == [
        (0, "salt"), (1, "salt"), (2, ""), (4, "Salt")]


def test_scaling_relative_snapping():
    assert _scaled(["1 cup"], 0.12)["ingredients"] == ["0.12 cup"]
    assert _scaled(["1 cup"], 0.3)["ingredients"] == ["0.3 cup"]
    assert _scaled(["1 cup"], 0.125)["ingredients"] == ["1/8 cup"]
    assert _scaled(["1 cup"], 0.124)["ingredients"] == ["1/8 cup"]


def test_scaling_long_string_regression():
    line = "1 " + "a" * 200_000
    assert _scaled([line], 2)["ingredients"] == ["2 " + "a" * 200_000]
    junk = "1" + " " * 200_000 + "-"
    assert _scaled([junk], 2)["notes"] is not None


def test_scaling_zero_quantities():
    data = _scaled(["0 cups flour", "0-1 cups milk", "1 to 0 cups oil", "0 to 2 eggs",
                    "0.0 g salt", "0/5 cup sugar"], 2)
    assert data["ingredients"] == ["0 cups flour", "0-2 cups milk", "2 to 0 cups oil",
                                   "0 to 4 eggs", "0 g salt", "0 cup sugar"]
    assert data["notes"] == []


def test_scaling_zero_quantity_api_returns_200():
    rid = _make(["0 cups flour"])
    r = client.get(f"/recipes/{rid}/scaled", params={"factor": 2})
    assert r.status_code == 200
    assert r.json()["ingredients"] == ["0 cups flour"]


def test_scaling_fractional_range_and_factor_one():
    assert _scaled(["1/2 to 1 cup milk"], 2)["ingredients"] == ["1 to 2 cup milk"]
    assert _scaled(["1/2 to 1 cup milk", "2 or 3 eggs", "1/2-1 tsp"], 1)["ingredients"] == [
        "1/2 to 1 cup milk", "2 or 3 eggs", "1/2-1 tsp"]
