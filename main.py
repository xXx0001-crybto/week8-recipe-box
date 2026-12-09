"""Recipe Box — starter app for Week 8.

A tiny FastAPI service for recipes and tags, with a static frontend. Use it as the
playground for concurrent multi-agent work and a generator-critic loop.

Run:
    pip install -r requirements.txt
    uvicorn main:app --reload
    # open http://localhost:8000/
Test:
    pytest
"""
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

BASE = Path(__file__).parent
DB_PATH = BASE / "recipes.db"

app = FastAPI(title="Recipe Box")


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with closing(get_db()) as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS recipes (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                title       TEXT NOT NULL,
                ingredients TEXT NOT NULL,  -- JSON list of strings
                tags        TEXT NOT NULL   -- JSON list of strings
            )"""
        )
        conn.commit()


init_db()


class RecipeIn(BaseModel):
    title: str
    ingredients: list[str] = []
    tags: list[str] = []


def _row_to_recipe(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "ingredients": json.loads(row["ingredients"]),
        "tags": json.loads(row["tags"]),
    }


@app.get("/")
def index():
    return FileResponse(BASE / "static" / "index.html")


@app.post("/recipes")
def create_recipe(recipe: RecipeIn):
    with closing(get_db()) as conn:
        cur = conn.execute(
            "INSERT INTO recipes (title, ingredients, tags) VALUES (?, ?, ?)",
            (recipe.title, json.dumps(recipe.ingredients), json.dumps(recipe.tags)),
        )
        conn.commit()
        rid = cur.lastrowid
    return {"id": rid, **recipe.model_dump()}


@app.get("/recipes")
def list_recipes(tag: str | None = None):
    """List recipes, optionally filtered by tag (``GET /recipes?tag=breakfast``).

    Tag matching is case-insensitive and ignores surrounding whitespace, so
    ``?tag= Breakfast `` matches a recipe tagged "breakfast". A missing or empty
    (or whitespace-only) ``tag`` means no filter. An unknown tag returns ``[]``.
    The filter runs in Python because tags are stored as a JSON list.
    """
    with closing(get_db()) as conn:
        rows = conn.execute("SELECT * FROM recipes ORDER BY id").fetchall()
    recipes = [_row_to_recipe(r) for r in rows]
    wanted = tag.strip().casefold() if tag else ""
    if not wanted:
        return recipes
    return [
        rec for rec in recipes
        if any(t.strip().casefold() == wanted for t in rec["tags"])
    ]


@app.get("/recipes/{recipe_id}")
def get_recipe(recipe_id: int):
    with closing(get_db()) as conn:
        row = conn.execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="unknown recipe")
    return _row_to_recipe(row)


@app.get("/shopping-list")
def shopping_list(ids: str = ""):
    """Merge the ingredients of several recipes into one de-duplicated list.

    Query: ``ids`` is a comma-separated list of recipe ids, e.g. ``?ids=1,2,3``.
    Spaces and empty parts are ignored; a repeated id counts once.

    Response: ``{"recipe_ids": [...], "items": [...]}``. ``recipe_ids`` are the
    unique ids in the order given; ``items`` are the ingredients in first-seen
    order (recipes in id order given, ingredients in stored order). Items are
    de-duplicated case-insensitively ignoring surrounding whitespace; the first
    spelling is kept, trimmed. Blank ingredients are skipped. Recipes with no
    ingredients are fine.

    Errors: 422 if ``ids`` is missing/empty or any part is not an integer;
    404 naming every unknown id.
    """
    parts = [p.strip() for p in ids.split(",") if p.strip()]
    if not parts:
        raise HTTPException(status_code=422, detail="ids is required, e.g. ?ids=1,2,3")
    bad = [p for p in parts if not p.lstrip("+-").isdigit() or not p.isascii()]
    if bad:
        raise HTTPException(
            status_code=422,
            detail=f"ids must be comma-separated integers; invalid: {', '.join(bad)}",
        )
    recipe_ids = list(dict.fromkeys(int(p) for p in parts))
    with closing(get_db()) as conn:
        found = {}
        for rid in recipe_ids:
            row = conn.execute("SELECT * FROM recipes WHERE id = ?", (rid,)).fetchone()
            if row is not None:
                found[rid] = _row_to_recipe(row)
    missing = [rid for rid in recipe_ids if rid not in found]
    if missing:
        raise HTTPException(
            status_code=404,
            detail=f"unknown recipe id(s): {', '.join(map(str, missing))}",
        )
    seen = set()
    items = []
    for rid in recipe_ids:
        for ing in found[rid]["ingredients"]:
            name = ing.strip()
            key = name.lower()
            if name and key not in seen:
                seen.add(key)
                items.append(name)
    return {"recipe_ids": recipe_ids, "items": items}
