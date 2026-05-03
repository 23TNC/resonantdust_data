# data/recipes/

Recipe definitions. Each file is a top-level array of recipe records,
loaded by both the SpacetimeDB server and the pixijs client.

A recipe describes: **what shape of card configuration triggers it, what
it consumes, what it produces, and how long it takes**. The server matches
recipes against submitted stacks and freshly-created cards; matched
recipes start `Action`s that complete after the recipe's duration.

## Recipe record

```json
{
  "id": "woodcutting",
  "type": "top_stack",
  "slots": [
    [["labor", 1], [], ["wood", 1]],
    ["corpus"]
  ],
  "reagents": [1],
  "products": {
    "root_panel": ["fatigue"],
    "actor_panel": [["log", [4, 1], "vigor"]]
  },
  "duration": 30,
  "style": ["rtl", "#ecd6aa", "#9b927d"]
}
```

### Required fields

| Field | Type | Notes |
| --- | --- | --- |
| `id` | string | Unique across **all** recipe files. Used as the human-readable handle; the on-wire `Action.recipe` is the registry's numeric index, but ids are how recipes are referred to in source. |
| `type` | string | One of `"top_stack"`, `"bottom_stack"`, `"on_create"`. See *Trigger types* below. |
| `slots` | array | Slot list. Slot 1 is the actor; subsequent slots fill outward along the matched branch. Empty for `on_create`. See *Entity grammar* for what each entry can be. |
| `reagents` | array | 1-indexed slot positions consumed on completion. `0` means "the chain root" (only meaningful when `root` is set, or for `on_create` where actor == root). Slot 1 is the actor. |
| `products` | object | Map from **target** (`"root_panel"` or `"actor_panel"`) to an array of output entities. One output card per top-level entity in the array — `WeightedOr` entities pick one alternative. |
| `duration` | number or array | Fixed seconds, or a conditional list. See *Duration*. |

### Optional fields

| Field | Type | Notes |
| --- | --- | --- |
| `root` | entity | For `on_create`: the entity the actor card must satisfy. For `top_stack` / `bottom_stack`: an optional precondition on the chain root (`chain[0]`). When `root` is set, the actor's slot window is forced to start at `chain[1]+`; unset, the actor can start at `chain[0]`. |
| `style` | array | Client-side rendering hints (the server ignores this entirely — pass-through field). |

## Trigger types

| `type` | Fired by | Chain shape passed to matcher |
| --- | --- | --- |
| `top_stack` | `submit_inventory_stacks` | `[root, stack_up[0], stack_up[1], …]` |
| `bottom_stack` | `submit_inventory_stacks` | `[root, stack_down[0], stack_down[1], …]` |
| `on_create` | `insert_card_row` (every card creation, including products from completing actions) | `[new_card]` — the actor is also the root |

Stack-type recipes match by sliding the actor along the chain trying each
position; first position where every slot fills wins. `on_create` matches
the recipe's `root` entity directly against the new card.

## Entity grammar

An **entity** is a condition tree. Used both for slot constraints (does
this card fit?) and for product selection (which card to produce).

| Form | Meaning | Example |
| --- | --- | --- |
| `"key"` | Card with this programmatic key (e.g. `"corpus"`) | `"corpus"` |
| `[name, n]` | Aspect check: `aspect[name] >= n` | `["combat", 3]` |
| `[A, B]` | AND — both must match | `[["labor", 1], "axe"]` |
| `[A, [], B]` | OR — either matches | `[["labor", 1], [], ["wood", 1]]` |
| `[A, [w1, w2], B]` | Weighted OR — pick A with weight w1 or B with weight w2. Used in `products`; in `slots` it's treated as an unweighted OR (slots care whether a card matches, not which alternative was picked). | `["log", [4, 1], "vigor"]` |
| `[X]` | Degenerate one-element wrapper, unwraps to `X`. The most common form for single-entity slots. | `["corpus"]` → `"corpus"` |

### Disambiguation rules

- **`[s, n]` vs `[A, B]`**: if the second element is a number, it's an
  aspect check. Otherwise it's an AND.
- **`[A, M, B]` (3-tuple)**: if `M` is `[]` it's OR, if `M` is `[w1, w2]`
  (two numbers) it's WeightedOr. Anything else is a parser error.

### Aspect names

Every aspect-name string must exist in
[`../aspects.json`](../aspects.json). Names are translated to numeric
`AspectId`s at recipe-registry build time; an unknown name is a hard
build error and the registry refuses to load.

### Card-key strings in products

Bare card-key strings (`"fatigue"`, `"log"`) resolve to a
`packed_definition` via `find_packed_by_key` — the first match across
all `(type, category)` buckets in registry-sorted order. This is
unambiguous as long as keys are globally unique; if two types share a
key, the lower type-id wins. If you need a specific type, either rename
one or wait for the `"type/key"` form to land in the parser.

## Duration

Two shapes:

```json
"duration": 30
```

Fixed: 30 seconds.

```json
"duration": [
  [20, [["fleeting", 4]]],
  [15, [["fleeting", 3]]],
  [10, [["fleeting", 2]]],
  5
]
```

Conditional: each entry is `[seconds, condition]`. Conditions are
evaluated against the **aspect pool** of the action's claimed cards
(sum of every claimed card's aspect contributions). The first matching
entry wins. The trailing **bare number** is the fallback if no condition
matches — it's required, not optional.

`Card`-form entities don't apply to an aspect pool and never satisfy
duration conditions. Use aspect entities for duration conditions.

## Reagent indexing

Reagents are positions to consume on completion. Indexing rules:

- **`0`** — the chain root.
  - For `on_create`: the actor card itself (it's both root and actor).
  - For `top_stack` / `bottom_stack` recipes whose `root` field is set:
    `chain[0]`.
  - For stack recipes **without** a `root` field: currently a no-op (the
    chain root isn't claimed). To consume the chain root in a non-rooted
    stack recipe, you currently need to also list it via slot 1 — or
    wait for the matcher fix that claims `chain[0]` whenever `0` is in
    `reagents`.
- **`N >= 1`** — slot N (1-indexed). Slot 1 is the actor.
- Indices that exceed the slot list at completion time are silently
  skipped.

## Product targets

| Target | Resolves to |
| --- | --- |
| `"root_panel"` | The inventory panel of the chain root's holder (`claimed_cards[0].macro_zone`). For unrooted stack recipes whose actor sits at `chain[0]`, this collapses to the actor's panel. |
| `"actor_panel"` | The inventory panel of the actor's holder (`actor.macro_zone`). |

For inventory-only POC where every claimed card is in the same player's
inventory, both targets resolve to the same panel.

Each entry in a target's array produces **one output card**. To produce
multiple cards of the same type, list it multiple times. To produce one
of several alternatives, use a `WeightedOr`.

## Worked examples (from `01.json`)

### `corpus_stacked` — top-stack consumption

```json
{
  "id": "corpus_stacked",
  "type": "top_stack",
  "slots": [["corpus"], ["corpus"]],
  "reagents": [1],
  "products": { "root_panel": ["fatigue"] },
  "duration": 10
}
```

Two corpus cards stacked → 10 second action → produces a fatigue card to
the root's panel, consumes the actor (slot 1, the lower corpus). The
upper corpus survives.

### `woodcutting` — OR-aspect slot, weighted product

```json
{
  "id": "woodcutting",
  "type": "top_stack",
  "slots": [
    [["labor", 1], [], ["wood", 1]],
    ["corpus"]
  ],
  "reagents": [1],
  "products": {
    "root_panel": ["fatigue"],
    "actor_panel": [["log", [4, 1], "vigor"]]
  },
  "duration": 30
}
```

Slot 1 (the actor): a card with either labor ≥ 1 OR wood ≥ 1 aspect.
Slot 2: a corpus. 30 second duration. Produces a fatigue card to the
root's panel and (4:1 weighted) either a log or a vigor to the actor's
panel. Consumes slot 1 (the actor card).

### `fatigue` — on_create cascade

```json
{
  "id": "fatigue",
  "type": "on_create",
  "root": ["fatigue"],
  "reagents": [0],
  "products": { "actor_panel": ["corpus"] },
  "duration": 30
}
```

Triggers when a fatigue card is created (e.g. the product of
`corpus_stacked`). 30 seconds later, produces a corpus to the same
panel and consumes the fatigue itself. Closes the
`corpus_stacked → fatigue → corpus` loop.

### `fleeting` — conditional duration

```json
{
  "id": "fleeting",
  "type": "on_create",
  "root": [["fleeting", 1]],
  "reagents": [0],
  "duration": [
    [20, [["fleeting", 4]]],
    [15, [["fleeting", 3]]],
    [10, [["fleeting", 2]]],
    5
  ]
}
```

Triggers on any new card with the `fleeting` aspect. Duration scales
with the fleeting value: 20s if ≥4, 15s if ≥3, 10s if ≥2, fallback 5s.
Consumes the card on completion (no products = the card just expires).

## Conventions

- **`id`** is `lowercase_snake_case`, descriptive of the recipe's
  effect.
- **Slot wrapping**: every slot uses the `[entity]` form even for a
  single string entity (`["corpus"]` not just `"corpus"`). Consistent
  visual shape.
- **Conditional duration ordering**: write cases from highest threshold
  to lowest, with the fallback last. The matcher walks them in order
  and takes the first that satisfies.
- **`reagents: [1]` is the most common shape** — most recipes consume
  the actor and leave the rest of the stack alone.

## Pitfalls

- **Duplicate `id` across files**: hard build error.
- **Unknown aspect name in any entity**: hard build error at registry
  load.
- **Missing fallback in conditional duration**: build error. The
  trailing bare number is required.
- **Reagent 0 in a `top_stack` / `bottom_stack` recipe without `root`**:
  currently a silent no-op. Either set `root`, or list slot 1 (the
  actor) in `reagents` instead — they're equivalent for non-rooted
  stack matches that fire at `actor_pos = 0`.
- **Bare card-key collisions in products**: if `"fatigue"` ever exists
  in two different `(type, category)` buckets, products will resolve to
  the lower type-id. Today no clashes exist, but worth knowing.
- **No priority field yet**: when multiple recipes match the same
  stack, the first in registry-declaration order wins. If you need
  control, declare the higher-priority recipe earlier in the file (or
  wait for an explicit `priority` field to land).

## Loader

[`definitions.rs`](../../spacetime/server/spacetimedb/src/definitions.rs)
— `build_recipes`, `parse_entity`, `parse_duration`. New files MUST be
added to the `RECIPES_FILES` const tuple.

## Adding a new recipe

1. Pick the file (or add a new one).
2. Append the recipe record. Don't insert mid-file — `index` is
   declaration order, and other code may eventually reference recipes
   by index.
3. Confirm every aspect name in entities exists in `aspects.json`.
4. Confirm every card key in `products` exists in `cards/*.json`.
5. If a new file: add it to `RECIPES_FILES` in `definitions.rs`.
