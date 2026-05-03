# data/

Shared game data — JSON files read by **both** the SpacetimeDB server (Rust)
and the pixijs client (TypeScript). Anything that defines what cards are,
which recipes exist, or what aspects mean lives here.

## Build pipeline

Two consumers, two delivery mechanisms — both view the same files:

- **Server**: [`spacetime/compose.yml`](../spacetime/compose.yml) mounts
  `../data` (this directory) at `/workspace/server/spacetimedb/data` inside
  the build container. The Rust module embeds files at compile time via
  `include_str!("../data/...")` — see
  [`spacetime/server/spacetimedb/src/definitions.rs`](../spacetime/server/spacetimedb/src/definitions.rs).
  For host-side `cargo` builds (outside the container), create a symlink at
  `spacetime/server/spacetimedb/data` → `../../../data` so the same paths
  resolve.
- **Client**: this directory is symlinked into the pixijs project so the
  client reads the same JSON at runtime.

A change to any file here ships to both halves. They MUST agree on schema.

## Files

| File | Status | Purpose |
| --- | --- | --- |
| [`card_types.json`](card_types.json) | live | `card_type` and `card_category` id registry. Authoritative source for the type-name → id mapping baked into `packed_definition`. Visibility / shape rules live in `_rules`. |
| [`aspects.json`](aspects.json) | live | Aspect catalog — the tags placed on cards (`labor`, `combat`, `fleeting`, …) grouped by domain. Server assigns 1-indexed `AspectId`s in JSON insertion order across groups. |
| [`cards/*.json`](cards/) | live | Card definitions. See [`cards/AGENT.md`](cards/AGENT.md). |
| [`recipes/*.json`](recipes/) | live | Recipe definitions. See [`recipes/AGENT.md`](recipes/AGENT.md). |
| [`flags.json`](flags.json) | **stale** | Documents a `Card.flags u16` field that was consolidated into `micro_zone`'s low 2 bits. The `stack_state` section is still semantically correct but the bit positions and the existence of a separate `flags` field are not. Either rewrite to describe `micro_zone[1..0]` or delete. |
| [`bootstrap/bootstrap.json`](bootstrap/bootstrap.json) | future | Seed data for server bootstrap (`player1/human` at world (0,0,32)). The Rust server doesn't load this yet; intended for a future `init` reducer. |

## Conventions across all files

- **Valid JSON, no comments.** JSON-with-comments is not valid JSON. Use
  `_comment` keys (or `_rules`, `_notes`, etc.) for inline documentation
  — both the server's `json_id_map` parser and the recipe parser skip
  any key beginning with `_`.
- **Type and category names are singular** (`"discipline"`, not
  `"disciplines"`). The bucket-name field in `cards/*.json` MUST match
  the key in `card_types.json`'s `types` map exactly (case-sensitive). A
  silent mismatch causes the bucket to be skipped at registry build with
  no error — you'll only notice when a card "fails to decode" at runtime.
- **Reserved keys**: anything beginning with `_` is parser-skipped.
  `_reserved_*` slots in `card_types.json` reserve numeric ids for future
  types; they don't register as real types and bucket names like
  `"_reserved_1"` will never resolve.
- **1-based external ids, 0 reserved as sentinel.** `definition_id` and
  `AspectId` are both 1-indexed; a 0 in either context means "no
  card / no aspect". Don't reorder JSON object keys casually — the
  position determines the id.
- **Adding a new file requires updating the loader.** The server can't
  glob `include_str!`; each new `cards/NN.json` or `recipes/NN.json`
  needs a corresponding tuple appended to `CARDS_FILES` /
  `RECIPES_FILES` in [`definitions.rs`](../spacetime/server/spacetimedb/src/definitions.rs).
  Forgetting this is a "my file isn't loading" first-suspect.

## Failure modes

- **Server**: a malformed file fails the registry build. The server's
  `OnceLock<Result<…, String>>` cells store the error and every lookup
  returns it — the module doesn't crash, but recipes/cards just won't
  resolve. Check the server logs / first-call error message.
- **Client**: TBD — depends on the pixijs loader's error handling.
- **Cross-side schema drift**: nothing enforces server and client agree
  on what they're reading. If you add a field that the server uses but
  the client doesn't (or vice versa), you'll find out at integration
  time. Worth a thought before adding fields.

## Where parsing lives

- Server: [`spacetime/server/spacetimedb/src/definitions.rs`](../spacetime/server/spacetimedb/src/definitions.rs)
  — `build_aspects`, `build_cards`, `build_recipes`, `parse_entity`,
  `parse_duration`, `json_id_map`. All `Result`-returning; failures
  propagate via the registry's stored error.
- Client: pixijs project (location varies — check the data/ symlink in
  pixijs).
