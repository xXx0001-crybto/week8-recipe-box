from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def _mk(title, ingredients=None):
    body = {"title": title}
    if ingredients is not None:
        body["ingredients"] = ingredients
    return client.post("/recipes", json=body).json()["id"]


def test_shopping_list_merges_in_first_seen_order():
    a = _mk("A", ["flour", "milk"])
    b = _mk("B", ["eggs", "milk", "sugar"])
    r = client.get(f"/shopping-list?ids={a},{b}")
    assert r.status_code == 200
    assert r.json() == {"recipe_ids": [a, b], "items": ["flour", "milk", "eggs", "sugar"]}


def test_shopping_list_dedupes_case_and_whitespace_keeping_first_spelling():
    a = _mk("A", ["Flour", "  Milk "])
    b = _mk("B", [" flour ", "MILK", "Salt"])
    r = client.get(f"/shopping-list?ids={a},{b}")
    assert r.json()["items"] == ["Flour", "Milk", "Salt"]


def test_shopping_list_ignores_spaces_and_empty_parts():
    a = _mk("A", ["x1"])
    b = _mk("B", ["y1"])
    r = client.get(f"/shopping-list?ids=, {a} ,,{b},")
    assert r.status_code == 200
    assert r.json() == {"recipe_ids": [a, b], "items": ["x1", "y1"]}


def test_shopping_list_duplicate_id_counts_once():
    a = _mk("A", ["flour"])
    r = client.get(f"/shopping-list?ids={a},{a}")
    assert r.json() == {"recipe_ids": [a], "items": ["flour"]}


def test_shopping_list_non_integer_id_422():
    a = _mk("A", ["flour"])
    r = client.get(f"/shopping-list?ids={a},abc")
    assert r.status_code == 422
    assert "abc" in r.json()["detail"]


def test_shopping_list_unknown_ids_404_names_them():
    a = _mk("A", ["flour"])
    r = client.get(f"/shopping-list?ids={a},987654,987655")
    assert r.status_code == 404
    assert "987654" in r.json()["detail"] and "987655" in r.json()["detail"]


def test_shopping_list_missing_or_empty_ids_422():
    assert client.get("/shopping-list").status_code == 422
    assert client.get("/shopping-list?ids=").status_code == 422
    assert client.get("/shopping-list?ids=,, ,").status_code == 422


def test_shopping_list_recipe_without_ingredients():
    a = _mk("Empty")
    b = _mk("B", ["rice"])
    r = client.get(f"/shopping-list?ids={a},{b}")
    assert r.status_code == 200
    assert r.json()["items"] == ["rice"]
    assert client.get(f"/shopping-list?ids={a}").json() == {"recipe_ids": [a], "items": []}
