#!/usr/bin/env python3
"""
gen-ids.py — Generate stable ID mappings for recipes and cards.

Produces:
  recipes/id.json  { "<recipe-id>": <stable-int>, ... }
  cards/id.json    { "<card_type>": { "<category>": { "<key>": <definition_id>, ... } } }

Both recipe and card IDs are assigned once and never reassigned. Adding or
reordering entries does not change existing IDs. Removed entries are kept as
reserved tombstones so their IDs are never recycled.

Card definition_ids are u8 (1–255) scoped per card_type; 0 is reserved as
sentinel. The server combines a card's definition_id with its bucket's type
and category at build time to produce the packed_definition wire format.

Run before `spacetime build`.
"""

import json
import sys
from pathlib import Path


def load_json(path: Path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: dict):
    sorted_data = dict(sorted(data.items(), key=lambda kv: kv[1]))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(sorted_data, f, indent=2)
        f.write("\n")


def next_id(existing: dict) -> int:
    return max(existing.values(), default=0) + 1


# ── Recipes ────────────────────────────────────────────────────────────────────

def gen_recipe_ids(data_dir: Path) -> bool:
    recipes_dir = data_dir / "recipes"
    id_path = recipes_dir / "id.json"

    existing: dict = load_json(id_path) if id_path.exists() else {}

    # Collect all recipe ids in file order, detect duplicates.
    seen: dict[str, str] = {}   # recipe_id -> source filename
    ordered: list[str] = []
    errors: list[str] = []

    for recipe_file in sorted(recipes_dir.glob("*.json")):
        if recipe_file.name == "id.json":
            continue
        try:
            recipes = load_json(recipe_file)
        except json.JSONDecodeError as e:
            errors.append(f"{recipe_file.name}: JSON parse error: {e}")
            continue
        if not isinstance(recipes, list):
            errors.append(f"{recipe_file.name}: expected a top-level array")
            continue
        for recipe in recipes:
            rid = recipe.get("id")
            if not rid:
                errors.append(f"{recipe_file.name}: recipe missing 'id' field: {recipe!r}")
                continue
            if rid in seen:
                errors.append(
                    f"Duplicate recipe id '{rid}' in {recipe_file.name}"
                    f" (first seen in {seen[rid]})"
                )
            else:
                seen[rid] = recipe_file.name
                ordered.append(rid)

    if errors:
        for e in errors:
            print(f"  ERROR: {e}", file=sys.stderr)
        return False

    result: dict = dict(existing)
    nid = next_id(result)
    added: list[tuple[str, int]] = []

    for rid in ordered:
        if rid not in result:
            result[rid] = nid
            added.append((rid, nid))
            nid += 1

    removed = [k for k in existing if k not in seen]
    for r in removed:
        print(f"  WARNING: recipe '{r}' (id={existing[r]}) no longer in source — ID reserved")

    save_json(id_path, result)
    print(f"  {len(seen)} active, {len(added)} new, {len(removed)} removed")
    for rid, i in added:
        print(f"    + {rid} = {i}")
    return True


# ── Cards ──────────────────────────────────────────────────────────────────────

MAX_DEFINITION_ID = 255  # u8; 0 is sentinel


def gen_card_ids(data_dir: Path) -> bool:
    cards_dir = data_dir / "cards"
    id_path = cards_dir / "id.json"

    existing: dict = load_json(id_path) if id_path.exists() else {}

    # Collect cards grouped by (type, category), checking for duplicate keys globally.
    by_type_cat: dict[tuple[str, str], list[str]] = {}
    all_keys: dict[str, tuple[str, str]] = {}  # key -> (type, category) for duplicate check
    errors: list[str] = []

    for card_file in sorted(cards_dir.glob("*.json")):
        if card_file.name == "id.json":
            continue
        try:
            buckets = load_json(card_file)
        except json.JSONDecodeError as e:
            errors.append(f"{card_file.name}: JSON parse error: {e}")
            continue
        if not isinstance(buckets, list):
            errors.append(f"{card_file.name}: expected a top-level array")
            continue
        for bucket in buckets:
            type_name = bucket.get("card_type")
            category_name = bucket.get("category", "default")
            if not type_name:
                continue
            cards_obj = bucket.get("cards", {})
            if not isinstance(cards_obj, dict):
                errors.append(f"{card_file.name}: 'cards' is not an object")
                continue
            for key in cards_obj:
                if key in all_keys:
                    prev = all_keys[key]
                    errors.append(
                        f"Duplicate card key '{key}' in {card_file.name}"
                        f" (first seen under '{prev[0]}/{prev[1]}')"
                    )
                else:
                    all_keys[key] = (type_name, category_name)
                    by_type_cat.setdefault((type_name, category_name), []).append(key)

    if errors:
        for e in errors:
            print(f"  ERROR: {e}", file=sys.stderr)
        return False

    result: dict = {}
    n_active = n_added = n_removed = 0

    for (type_name, category_name) in sorted(by_type_cat):
        keys = by_type_cat[(type_name, category_name)]
        cat_existing = existing.get(type_name, {}).get(category_name, {})
        cat_result = dict(cat_existing)
        nid = next_id(cat_result)

        for key in keys:
            if key not in cat_result:
                if nid > MAX_DEFINITION_ID:
                    print(
                        f"  ERROR: '{type_name}/{category_name}' definition_id {nid} exceeds u8 max ({MAX_DEFINITION_ID})",
                        file=sys.stderr,
                    )
                    return False
                cat_result[key] = nid
                print(f"    + {type_name}/{category_name}/{key} = {nid}")
                n_added += 1
                nid += 1

        removed = [k for k in cat_existing if k not in set(keys)]
        for r in removed:
            print(f"  WARNING: '{type_name}/{category_name}/{r}' (id={cat_existing[r]}) no longer in source — ID reserved")
        n_removed += len(removed)
        n_active += len(keys)

        result.setdefault(type_name, {})[category_name] = dict(
            sorted(cat_result.items(), key=lambda kv: kv[1])
        )

    # Preserve tombstoned types/categories entirely.
    for type_name, cats in existing.items():
        for category_name, entries in cats.items():
            if type_name not in result or category_name not in result.get(type_name, {}):
                print(f"  WARNING: '{type_name}/{category_name}' no longer in source — IDs reserved")
                result.setdefault(type_name, {})[category_name] = entries

    with open(id_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
        f.write("\n")

    print(f"  {n_active} active, {n_added} new, {n_removed} removed")
    return True


# ── Entry point ────────────────────────────────────────────────────────────────

def main():
    script_dir = Path(__file__).parent.resolve()
    data_dir = (script_dir).resolve()

    if not data_dir.exists():
        print(f"ERROR: data directory not found: {data_dir}", file=sys.stderr)
        sys.exit(1)

    ok = True

    print("Recipes:")
    if not gen_recipe_ids(data_dir):
        ok = False

    print("Cards:")
    if not gen_card_ids(data_dir):
        ok = False

    if not ok:
        sys.exit(1)

    print("Done.")


if __name__ == "__main__":
    main()
