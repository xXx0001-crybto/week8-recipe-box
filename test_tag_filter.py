import uuid

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def _uid():
    return uuid.uuid4().hex[:10]


def _make(title, tags=None):
    body = {"title": title}
    if tags is not None:
        body["tags"] = tags
    r = client.post("/recipes", json=body)
    assert r.status_code == 200
    return r.json()["id"]


def _ids(params):
    r = client.get("/recipes", params=params)
    assert r.status_code == 200
    return [rec["id"] for rec in r.json()]


def test_tag_filter_match():
    t = "brk-" + _uid()
    a = _make("A", [t])
    b = _make("B", ["other-" + _uid()])
    ids = _ids({"tag": t})
    assert ids == [a]
    assert b not in ids


def test_tag_filter_no_match_returns_empty_list():
    assert _ids({"tag": "nope-" + _uid()}) == []


def test_tag_filter_case_and_whitespace_insensitive():
    t = "brk-" + _uid()
    a = _make("A", [t])
    assert _ids({"tag": t.upper()}) == [a]
    assert _ids({"tag": f"  {t.upper()} "}) == [a]


def test_tag_filter_empty_tag_means_no_filter():
    a = _make("A", ["x-" + _uid()])
    b = _make("B")
    unfiltered = [r["id"] for r in client.get("/recipes").json()]
    assert _ids({"tag": ""}) == unfiltered
    assert _ids({"tag": "   "}) == unfiltered
    assert a in unfiltered and b in unfiltered


def test_tag_filter_recipe_with_several_tags():
    t1, t2 = "t1-" + _uid(), "t2-" + _uid()
    a = _make("Multi", [t1, t2, "common-" + _uid()])
    b = _make("Single", [t2])
    assert _ids({"tag": t1}) == [a]
    assert _ids({"tag": t2}) == [a, b]


def test_tag_filter_recipes_without_tags():
    t = "t-" + _uid()
    untagged = _make("Untagged")
    tagged = _make("Tagged", [t])
    ids = _ids({"tag": t})
    assert untagged not in ids
    assert ids == [tagged]
    assert untagged in [r["id"] for r in client.get("/recipes").json()]
