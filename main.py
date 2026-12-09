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
import math
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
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
def list_recipes():
    with closing(get_db()) as conn:
        rows = conn.execute("SELECT * FROM recipes ORDER BY id").fetchall()
    return [_row_to_recipe(r) for r in rows]


@app.get("/recipes/{recipe_id}")
def get_recipe(recipe_id: int):
    with closing(get_db()) as conn:
        row = conn.execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="unknown recipe")
    return _row_to_recipe(row)


# --- Ingredient scaling -------------------------------------------------------------
# Only the LEADING quantity of an ingredient line is scaled ("3 x 100 g" -> "6 x 100 g",
# "Juice of 2 lemons" has no leading quantity). The response's `notes` list flags lines
# that need a human look, by index: status "unscaled" (no leading quantity) or "partial"
# (leading quantity scaled but more digits remain, e.g. "1 cup (240 ml)", "3 x 100 g").
# Follow-ups: descending ranges ("5 to 3") are scaled but not flagged, and "1 to 2-inch
# piece" scales the second number although it is a size.
# Known limitations: no pluralisation ("3 eggs" x 1/3 ->
# "1 eggs"), no unit conversion, decimal commas ("1,5 kg") and scientific notation
# ("1e3 g") are treated as unparseable and left unscaled.
_UNICODE_FRACS = {"\u00bd": 1 / 2, "\u2153": 1 / 3, "\u2154": 2 / 3, "\u00bc": 1 / 4,
                  "\u00be": 3 / 4, "\u215b": 1 / 8, "\u215c": 3 / 8, "\u215d": 5 / 8,
                  "\u215e": 7 / 8}
_UF = "[" + "".join(_UNICODE_FRACS) + "]"
# Number forms, longest first: "1 1/2", "1 1/2" with unicode ("1\u00bd", "1 \u00bd"),
# "1/2", "\u00bd", decimal, integer.
_NUM = rf"\d+\s*{_UF}|\d+\s+\d+/\d+|\d+/\d+|{_UF}|\d+(?:\.\d+)?|\.\d+"
# Leading number or range ("2-3", "1 - 2", "2 to 3", "2 or 3"; en dash allowed; the
# separator is kept verbatim).
# It may be followed by whitespace, the end, or letters starting a unit ("200g"), but not
# by exponent notation ("1e3") or other punctuation/digits ("1,5").
_QTY_RE = re.compile(
    rf"^(\s*)({_NUM})(?:(\s*[-\u2013]\s*|\s+(?:to|or)\s+)({_NUM}))?(?![eE][+-]?\d)(?=\s|$|[A-Za-z]+(?!\d))"
)
# Fractions of one that are output as fractions rather than decimals.
_FRACS = [(0, ""), (1 / 8, "1/8"), (1 / 4, "1/4"), (1 / 3, "1/3"), (3 / 8, "3/8"),
          (1 / 2, "1/2"), (5 / 8, "5/8"), (2 / 3, "2/3"), (3 / 4, "3/4"), (7 / 8, "7/8")]
_FRAC_TOL = 0.02  # max relative error when snapping to a fraction


def _parse_num(text: str) -> float | None:
    """Parse one number token ("1 1/2", "1\u00bd", "0.5", ...); None if invalid."""
    total = 0.0
    for ch, val in _UNICODE_FRACS.items():
        if ch in text:
            total += val
            text = text.replace(ch, " ")
    try:
        for part in text.split():
            if "/" in part:
                n, d = part.split("/")
                total += int(n) / int(d)
            else:
                total += float(part)
    except (ZeroDivisionError, ValueError):
        return None
    return total


def _fmt(x: float) -> str:
    """Format a scaled quantity.

    Below 10, a value within 2% (relative) of a common kitchen fraction or whole number
    prints as a fraction or mixed number ("1/3", "2 1/2"). Everything else is a decimal
    with at most 2 places and no trailing zeros; a nonzero value that would round to 0
    keeps 2 significant digits.
    """
    if x == 0:
        return "0"  # zero stays zero; handled before the relative-error division below
    if x < 10:
        best = None
        for whole in (int(x), int(x) + 1):
            for val, text in _FRACS:
                target = whole + val
                err = abs(x - target) / x
                if target > 0 and err <= _FRAC_TOL and (best is None or err < best[0]):
                    best = (err, " ".join(p for p in (str(whole) if whole else "", text) if p))
        if best:
            return best[1]
    places = 2
    if 0 < x < 0.01:
        places = 2 - math.floor(math.log10(x))
    # Format first, then strip trailing zeros ("2.50" -> "2.5", "3.00" -> "3").
    out = f"{x:.{places}f}"
    return out.rstrip("0").rstrip(".") if "." in out else out


def scale_ingredient(text: str, factor: float) -> tuple[str, str | None]:
    """Scale the leading quantity (number, fraction, mixed number or range such as
    "2-3", "2 to 3", "2 or 3") of an ingredient line, keeping the rest of the line and
    the range's separator and spacing. Returns (new_text, status): status is None when
    the line is fully scaled, "unscaled" when it has no parseable leading quantity (text
    returned as is), "partial" when digits remain after the leading quantity (e.g.
    "(240 ml)"). Factor 1 returns the text unchanged."""
    m = _QTY_RE.match(text)
    if not m:
        return text, "unscaled"
    lead, first, sep, second = m.groups()
    lo = _parse_num(first)
    hi = _parse_num(second) if second else None
    if lo is None or (second and hi is None):
        return text, "unscaled"
    rest = text[m.end():]
    status = "partial" if re.search(rf"\d|{_UF}", rest) else None
    if factor == 1:
        return text, status
    out = lead + _fmt(lo * factor)
    if hi is not None:
        out += sep + _fmt(hi * factor)
    return out + rest, status


@app.get("/recipes/{recipe_id}/scaled")
def get_scaled_recipe(recipe_id: int, factor: float = Query(gt=0, le=1000)):
    recipe = get_recipe(recipe_id)
    scaled, notes = [], []
    for i, line in enumerate(recipe["ingredients"]):
        new, status = scale_ingredient(line, factor)
        scaled.append(new)
        if status:
            notes.append({"index": i, "ingredient": line, "status": status})
    recipe["ingredients"] = scaled
    recipe["notes"] = notes
    recipe["factor"] = factor
    return recipe
