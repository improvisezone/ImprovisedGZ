# Reference: Build 17040772 Address Dictionary

- **Status:** Active (written 2026-12-24)
- **Game build:** `17040772` (Steam; Store column where known)
- **Loader source:** `0.9.106` (git `apps/gz-mod-loader/src/`)
- **Files:** [`addresses-17040772.csv`](addresses-17040772.csv) (machine-readable
  dictionary), [`steam-17040772.md`](steam-17040772.md) (struct offsets,
  prologues, constants and notes)

## What this is

`addresses-17040772.csv` lists every hex address referenced by the loader
source and the documentation, sorted by system and feature. Use it to find a
pointer, singleton slot, function, vtable or code reference for a mod. Use
[`steam-17040772.md`](steam-17040772.md) for field offsets inside objects.

All addresses are absolute for image base `0x140000000`. At runtime add
`offset = moduleBase - 0x140000000`. The `rva` column is the address minus the
image base. Addresses apply to build `17040772` only; validate each address
and its prologue bytes at load time.

## Columns

| Column | Meaning |
|---|---|
| `address` | Steam address (`0x14xxxxxxx`) for build 17040772 |
| `rva` | Address minus image base `0x140000000` |
| `store_address` | Microsoft Store counterpart from loader source, if known |
| `kind` | `function`, `slot` (global singleton pointer), `dword` (global value), `vtable`, `string`, or `code_ref` (instruction or call site inside another function) |
| `system` | Top-level area, for example `Combat & Weapons` |
| `feature` | Sub-area inside the system, for example `Fire path` |
| `symbol` | Class, function or role name (our name when the game name is unknown) |
| `runtime_use` | `yes` = called, hooked or read by the loader at runtime; `ref` = reference only (recipe, disassembly or research note) |
| `description` | What the item does and the facts that matter (args, offsets, prologue notes) |
| `used_by` | Loader source file and/or document that uses or records it |
| `confidence` | `C` = confirmed in loader source, disassembly or a run log; `V` = verify before relying on it |

## Coverage by system

| System | Rows |
|---|---:|
| Network & Coop | 41 |
| Physics | 21 |
| Items, Inventory & Loot | 20 |
| Combat & Weapons | 17 |
| Spawning & Entities | 17 |
| Camera & View | 14 |
| AI & Population | 14 |
| Character & Movement | 13 |
| HUD & UI | 13 |
| Survival & Save | 6 |
| Damage & Health | 6 |
| Loader & Overlay | 3 |
| Audio | 2 |

Total: 187 rows (205 Steam and Store addresses). 95 rows are used at runtime
by the loader.

## How to update

1. Add or change the address data in `tools/build_address_dictionary.py` (curated
   rows) and in `steam-17040772.md` if offsets or prologues changed.
2. Run `python tools/build_address_dictionary.py`. The script regenerates the
   CSV and scans `apps/gz-mod-loader/src/` and `docs/` for hex addresses.
3. Run `python tools/build_address_dictionary.py --check`. It fails when the
   source or docs contain an address that is not in the dictionary.
4. Keep game assets out of the CSV: addresses, names and short descriptions
   only.
