# Plugin Mod: Disable Stash (stash_per_base)

- **Status:** Built; not yet runtime-tested in game (written 2026-12-26)
- **Game build:** `17040772` (Steam only)
- **Mod folder:** `ModDev\mods\stash_per_base` (`title`: "Disable Stash")
- **Plugin source:** `apps/gz-mod-loader/plugins/stash_per_base/stash_per_base.cpp`
- **Built-in id:** `stash_per_base`
- **Plugin DLL:** `ModDev\mods\stash_per_base\bin\gzmod_stash_per_base.dll`

While the mod is ON in the F8 menu, the shared account stash (Plundra /
`SafehouseStorage`) reads as an empty list. The player can only use items found
in the world or carried on the character. Turn the mod OFF to use the stash
again.

## Why the saved stash stays untouched

The plugin never writes to the save profile. It does not swap, clear or copy the
`SafehouseStorage` vector in the profile (`slot + 0x808 + 0xB0`).

Instead it detours the stash list getter `0x1407248F0`:

```text
sub rsp,0x28; mov rcx,[rcx]; call 0x140AB86A0; add rax,0xB0; add rsp,0x28; ret
```

That getter takes a pointer to a profile slot pointer and returns
`&profile->SafehouseStorage` (a `std::vector<OwnedEquipment5>` header:
begin at `+0xB0`, end at `+0xB8`, capacity at `+0xC0`). The storage UI, item
list selection and gameplay item helpers call it. While the mod is ON the
detour returns a pointer to the plugin's own empty vector header. While OFF it
calls the real getter through the MinHook trampoline.

Consequences:

- **Saved account stash untouched:** saves serialize the profile vector
  directly, not this getter. The real vector on disk and in memory is unchanged.
  If the game autosaves while the mod is ON, the save still contains all stash
  items.
- **Original list restored when OFF:** the list was never changed; turning OFF
  simply routes the getter back to the real vector.
- **Items moved into the stash while OFF are kept:** while OFF the game writes
  to the real profile vector as normal. The plugin takes no snapshot and keeps
  no copy that could be restored over newer data, so items stored while OFF
  appear again after any ON/OFF toggle.
- **No game files are deployed.** The loader still owns the F8 switch and the
  mod state (`state\mods.json` / built-in list).

## Limits

- While ON, the UI sees an empty stash. If something writes into the hidden
  list while ON, those entries are dropped on the next OFF transition (and the
  log says so); the real stash is never modified.
- The stash storage level, safehouse unlocks and the physical storage box are
  unchanged.
- Single-player/offline only; no co-op sync guarantees.

## Validation and logging

On load the plugin checks `api->build == GZMOD_BUILD_STEAM` and validates the
getter prologue (`48 83 EC 28 48 8B 09 E8`). The hook is created from the first
frame callback. Log lines in `ModDev\logs\mod-loader.log`:

```text
StashPerBase ready
StashPerBase: stash getter hook on at 0x1407248F0
StashPerBase ON: shared stash reads empty (saved stash untouched)
StashPerBase OFF: shared stash visible again (real saved stash untouched)
```

## Test checklist

1. Restart the game (plugins load on the first rendered frame).
2. Enable **Disable Stash** in the F8 menu. Open the safehouse storage box:
   the stash must show no items, and taking stash items must not work.
3. Turn the mod OFF. The full original stash list must appear again.
4. Turn it OFF, put a new item into the stash, turn it ON, then OFF. The new
   item must still be in the stash.
5. Save and reload with the mod ON. The saved stash must still hold all items.

## Build

```bash
cd ModDev
cmake --build apps/gz-mod-loader/build --config Release --target gzmod_stash_per_base
```

The POST_BUILD step copies `gzmod_stash_per_base.dll` to
`ModDev\mods\stash_per_base\bin`. Do not overwrite the DLL while the game is
running.
