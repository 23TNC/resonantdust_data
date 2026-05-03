# data/cards/

Card definition files. Each file is consumed by both the SpacetimeDB server
(Rust) and the pixijs client.

## File format

Every `*.json` file in this directory is a top-level **array of bucket
objects**. Each bucket pins one `(card_type, category)` pair and lists the
cards belonging to it:

```json
[
  {
    "card_type": "discipline",
    "category": "default",
    "cards": {
      "attack": [ "Attack",
        ["#E67E7E", "#ecd6aa", "#0b1426"],
        [["combat", 3], ["chaos", 1]]
      ],
      "work":   [ "Work",
        ["#97e3a7", "#ecd6aa", "#0b1426"],
        [["labor", 3], ["craft", 2], ["order", 1]]
      ]
    }
  },
  // … more buckets …
]
```

### Bucket fields

| Field | Type | Notes |
| --- | --- | --- |
| `card_type` | string | Must match a key in [`../card_types.json`](../card_types.json)'s `types` map (singular form). Resolves to the `u4` `card_type` half of `packed_definition`. |
| `category` | string | Must match a key in `card_types.json`'s `categories` map. Currently only `"default"` exists. Resolves to the `u4` `card_category` half. |
| `cards` | object | Map from card-key (string) → card spec (3-tuple array). |

### Card spec

Each value in the `cards` map is a 3-element JSON array:

```
[ display_name, style, aspects ]
```

- **`display_name`** (string): rendered name, e.g. `"Attack"`. Title case
  is conventional.
- **`style`** (`[string, string, string]`): three CSS hex colors
  (`#RRGGBB`, lowercase or uppercase, exactly 6 hex digits). Validated at
  registry build — invalid hex produces a stored registry error. Used by
  the renderer; the server doesn't otherwise interpret them.
- **`aspects`** (array of `[name, value]` pairs): the aspect contributions
  this card provides. Each `name` must be declared in
  [`../aspects.json`](../aspects.json) — unknown aspects are a build-time
  error. Values are signed 32-bit integers (typically small positive
  numbers; nothing currently uses negatives).

### Card key → `definition_id`

The map key (`"attack"`, `"work"`, etc.) is the **programmatic id** of the
card. It also determines the on-wire `definition_id` field of
`packed_definition`:

- `definition_id = 1 + position-of-key-in-cards-object`
- `definition_id` is `u8`, so a single bucket holds at most 255 cards
  (`0` is the sentinel "no card").
- **Insertion order matters.** `serde_json` is configured with the
  `preserve_order` feature so JSON object key order is the assignment
  order. Reordering keys, removing a key, or inserting in the middle
  shifts the ids of subsequent cards in the bucket — anything that
  persisted a `packed_definition` referencing a shifted card will then
  resolve to the wrong card.

### `packed_definition` layout

Each card resolves to a `u16` `packed_definition` of:

```
bits 15..12 : card_type    (u4, from card_types.json)
bits 11..8  : card_category (u4, from card_types.json)
bits  7..0  : definition_id (u8, 1-based position in this bucket)
```

This is what gets stored on the `Card` table row.

## Conventions

- **Card keys**: lowercase `snake_case` (`"log"`, `"corpus"`,
  `"woodcutting_axe"` if it ever exists). Stable across renames of the
  display `name`.
- **Display names**: title case (`"Log"`, `"Corpus"`).
- **Style**: 7-character `#RRGGBB`. Validator is strict — `#fff`
  shorthand is rejected.
- **Aspects**: every aspect referenced must already exist in
  `aspects.json`. Adding an aspect to a card without adding it to the
  catalog is a build error.
- **Cross-bucket key uniqueness**: not enforced by schema, but
  recommended. Recipe products use bare card keys (`"fatigue"`); when two
  buckets share a key, `find_packed_by_key` returns the lower
  `(type_id, category_id)` match — which is fine if intended but a
  silent surprise if not.

## Pitfalls

- **Bucket type/category name mismatch with `card_types.json`**: silently
  skipped. The whole bucket disappears from the registry. If a card
  "doesn't decode," check that the bucket's `card_type` is the singular
  form declared in `card_types.json`.
- **Definition_id stability**: don't reorder card keys mid-development if
  any prior data referenced positions. For greenfield projects this is
  fine; for anything in flight, append new cards to the end.
- **Definition_id overflow**: a single bucket can't hold more than 255
  cards (registry build errors out). If you ever approach that, split
  into a second bucket of a sub-category — the bit layout supports 16
  categories per type.
- **Aspect typos**: now hard build errors. The error message names the
  file, card key, and unknown aspect — fix `aspects.json` or the typo.
- **Color validation**: `"red"`, `"#fff"`, `"FFFFFF"` (no `#`) all fail.
  Always full `#RRGGBB`.

## Loader

- **Server**: [`definitions.rs`](../../spacetime/server/spacetimedb/src/definitions.rs)
  — `build_cards` / `parse_card`. New files MUST be added to the
  `CARDS_FILES` const tuple.
- **Client**: TBD (pixijs).

## Adding a new card

1. Pick the right bucket in an existing file, or add a new bucket.
2. Append a new entry to the `cards` map. Append, don't insert
   mid-object — preserves existing `definition_id`s.
3. Make sure every aspect named in the new card's aspect list exists in
   `aspects.json`. Add it there first if not.
4. If it's a new file, add `("cards/NN.json", include_str!("../data/cards/NN.json"))`
   to `CARDS_FILES` in [`definitions.rs`](../../spacetime/server/spacetimedb/src/definitions.rs).

## Adding a new card type

1. Add a new entry to `card_types.json`'s `types` map. Pick an unused id
   in `[0, 0xF]`.
2. Decide visibility (public/private) and shape (rect/hex) — see
   `_rules` / `_comment` in `card_types.json`.
3. Create or extend a bucket in `cards/*.json` whose `card_type` matches
   the new singular name.
