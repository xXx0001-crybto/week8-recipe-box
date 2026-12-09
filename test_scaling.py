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
    assert data["ingredients"] == ["0.5 egg", "0.75 cups milk", "1.5 tbsp oil"]


def test_scaling_fractions_and_mixed():
    data = _scaled(["1/2 cup sugar", "1 1/2 cups milk"], 2)
    assert data["ingredients"] == ["1 cup sugar", "3 cups milk"]


def test_scaling_no_space_unit():
    assert _scaled(["200g flour"], 3)["ingredients"] == ["600g flour"]


def test_scaling_range():
    assert _scaled(["2-3 cloves garlic"], 2)["ingredients"] == ["4-6 cloves garlic"]


def test_scaling_unparseable_unchanged():
    items = ["salt to taste", "a pinch of pepper", "", "Juice of 2 lemons"]
    assert _scaled(items, 4)["ingredients"] == items


def test_scaling_factor_one_identity():
    items = ["200 g flour", "salt"]
    assert _scaled(items, 1)["ingredients"] == items


def test_scaling_rounding():
    assert _scaled(["1 cup rice"], 0.333)["ingredients"] == ["0.33 cup rice"]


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
