# Build symbols and address overrides

- **Status:** Active (written 2026-12-24)
- **Game build:** `17040772` (Steam and Microsoft Store)
- **Loader version:** `0.9.125`

## What it is

Every game address the loader uses is a named symbol in one table per build:

- `apps/gz-mod-loader/src/gz_symbols_17040772.inl` — one row per symbol:
  `GZ_SYMBOL("name", steam_rva, store_rva)`. `0` means the Store address is not
  known yet. The values are RVA-style linked addresses (for example
  `0x142ADEA38`), not full pointers; the loader adds the module offset.
- `apps/gz-mod-loader/src/gz_build.cpp/.hpp` — loads the table at startup,
  right after build detection and before any feature `Init()`, and applies the
  optional JSON overlay for the active build.
- `apps/gz-mod-loader/src/gz_engine.cpp/.hpp` — shared engine helpers:
  `IsReadable`, `IsExecutable`, `ReadBytes`, `WriteBytes`, `Read`, `Write`,
  `ReadPtr`, `BytesMatch`, `ValidateCode` and `CallVfunc`. Features use these
  instead of their own copies of `SafeRead` / `MemOk` / `BytesEqual`.

Feature files no longer hold hex addresses. They hold macros such as
`kSteamNetPlayerMgr` that call `gz::build::Steam("net_player_manager")` or
`gz::build::Store(...)`.

## Override an address without a rebuild (game update)

Create a JSON file for the active build:

```text
ModDev\builds\177040772\steam.json      (Steam build)
ModDev\builds\177040772\store.json      (Microsoft Store build)
```

```json
{
  "build": "17040772",
  "symbols": {
    "net_player_manager": "0x142ADEA38",
    "fov_result_first_person": "0x1405A7370",
    "new_symbol_name": "0x140123450"
  }
}
```

Rules:

- Keys are the symbol names from `gz_symbols_17040772.inl`.
- Values are RVA-style linked addresses in hex (`0x...`) or decimal.
- An entry replaces the compiled-in value for that build column only
  (`steam.json` does not change the Store column).
- A key that is not in the table adds a new symbol.
- When the loader starts it logs
  `Build symbols: N override(s) from builds\17040772\steam.json`.
- An unknown symbol name logs `Build symbols: unknown symbol 'name'` and
  returns 0, so the feature disables itself instead of calling a bad address.

## Log lines that show a changed build

`gz::engine::ValidateCode(name, addr, prologue, size)` logs one clear line:

```text
build changed: fov.settings_get_int at 0x140b58810 prologue mismatch
build changed: fov.settings_get_int is not executable at 0x0
```

Features also log their own `... disabled: address check failed` line, as before.

## Add a new symbol

1. Add the entry to `gz_symbols_17040772.inl` with `GZ_SYMBOL("name", steam,
   store)`.
2. Use `gz::build::Steam("name")` / `gz::build::Store("name")` (or `Rva` for
   the active build) and add `offset` as before.
3. For a new build id, add `gz_symbols_<build>.inl` and a branch in
   `gz::build::Init`.

## Test

`gz_symbols_test` (target in `apps/gz-mod-loader/CMakeLists.txt`) checks the
table, the Steam/Store columns, the module offset, unknown symbols, and the
JSON overlay for both builds without the game.
