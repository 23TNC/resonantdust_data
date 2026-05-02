# AGENT.md

## Purpose
Static/local game data: card definitions and recipe definitions loaded by the TypeScript client at startup.

## Directory layout

    data/cards/      — card definition JSON files (discipline, faculty, requisites, revery, soul, tile)
    data/recipes/    — recipe definition JSON files (basic.json, etc.)
    data/aspects.json — master list of all aspect names and descriptions
    data/flags.json  — card flag definitions
    data/bootstrap/  — server bootstrap data (not client-facing)

## Card definitions
Loaded by `bootstrapCardDefinitions()` via `pixijs/src/definitions/CardDefinitions.ts`.
Each card has: `id`, `card_type`, `category`, `definition_id`, `name`, `description`, optional `aspects`, style fields.
Packed into `packed_definition` u16: `[card_type:u4][category:u4][definition_id:u8]`.

## Recipe definitions
Loaded by `bootstrapRecipeDefinitions()` via `pixijs/src/definitions/RecipeDefinitions.ts`.
Files in `data/recipes/` are loaded in alphabetical order; recipe `index` values (u16, used on the wire in `Action.recipe`) are assigned globally across files in that order.

**Recipe fields:** `id` (string), `type`, `tile?`, `catalysts?`, `reagents?`, `products?`, `style?`, `duration`

**Recipe types:** `top_stack`, `bottom_stack`, `both_stack`, `on_create`, `explicit`

### Entity format

An entity is one of:

| Form | Meaning |
|------|---------|
| `"defId"` | Card id leaf, qty=1 |
| `["defId", qty]` | Card id leaf with explicit qty — use for card ids |
| `["aspect", qty]` | Aspect leaf — use for aspect names (keys in `data/aspects.json`) |
| `[A, [wa, wb], C]` | OR — give A with weight wa, C with weight wb. A and C may be bare strings or entity arrays. Weights default to `[1, 1]` if `[]` is given. |
| `[A, B]` | AND — both required |
| `[]` | Empty — always satisfied |

The OR vs leaf distinction is determined by the middle element: if `raw[1]` is an array whose elements are all numbers (including `[]`), it is treated as OR weights.  Otherwise `["defId", qty]` is a leaf.

**`catalysts` and `reagents`** are each an **array of entities** (the array itself, not a single entity). An array with one entity is the common case: `["corpus"]` = one corpus card required.

**`tile`** is a single entity.

### Products

`products` is an object whose keys are targets and values are **arrays of entities**:

```json
"products": {
  "owner": [entity, ...],
  "root":  [entity, ...],
  "world": [entity, ...]
}
```

- `owner` — produced cards go to the action owner's panel.
- `root` — produced cards go to the root card's panel.
- `world` — produced cards go to the world (placement TBD).

For OR nodes inside a product entity, `[wa, wb]` are the random-selection weights (wa chance for A, wb chance for C).

### Duration

Fixed seconds: `30`

Conditional list — first match wins:
```json
[[20, ["fleeting", 4]], [15, ["fleeting", 3]], 10]
```
Each entry is either `[seconds, entity]` (use seconds if entity conditions are met) or a bare `seconds` number (unconditional catch-all).  Always put the bare number last.

**Style:** `["ltr"|"rtl", leftColor, rightColor]` — colors are hex strings or `"default"` (use card's title color).

## Aspects
`data/aspects.json` is the master catalog of all aspect names in the game. Card definitions reference these names in their `aspects` field.

The recipe matching pool counts **1 per card per aspect key** (not per aspect value). A card with `"corpus": 2` contributes 1 to the `corpus` pool slot, not 2. A recipe requiring `["corpus", 2]` therefore needs two separate corpus cards, not one card with corpus value ≥ 2. This mirrors the server's `build_card_pool`.

## Conventions
- Keep data files declarative; transformation logic belongs in TypeScript modules, not JSON.
- Preserve stable `id` values — they are referenced by server reducers, recipe validation, and debug data.
- Recipe index order is determined by filename sort order; inserting a new file can shift all subsequent indices and break saved server actions.
- Prefer additive changes; avoid renaming or removing IDs that may already be live in a running server.

## Pitfalls
- Duplicate `id` values within or across files cause nondeterministic lookup (last-write wins by load order).
- Changing recipe file sort order or inserting files before existing ones shifts all recipe indices, invalidating live `Action.recipe` values in the server DB.
- Aspect names in recipe entities must exactly match keys in `data/aspects.json` and the card definition `aspects` fields.
