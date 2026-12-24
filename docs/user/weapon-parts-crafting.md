# Weapon Parts Crafting mod

**Mod folder:** `ModDev\mods\weapon_parts_crafting`
**Game build tested on:** data verified against `17040772`; in-game behaviour `[V]` (not yet tested in game)

## What it does

Adds every weapon attachment item in the game to the crafting station's craftable list,
each with its original material recipe and quality tiers:

- 95 sight items (19 sight families × 5 tiers)
- 75 muzzle items (silencers, compensators, chokes, barrel extensions; 15 families)
- 75 extended magazine items (15 families)
- 7 vision modules (attach to scopes)

Total: 252 item records = 56 distinct parts. Recipes, icons, names and attach slots are
the original game values; only the crafting list
(`global/equipment/crafting_equipment.blo`) is overridden.

Attachment installation and gun building still use the game's own inventory UI (open the
weapon's attachment slot / right-click the attachment in the inventory). This mod does
not add a new UI.

## Loot

The base game's own loot tables (weapon / equipment boxes, military and civilian) already
drop the current attachment families. The 45 legacy part records that have no loot entry
(generic silencer, handgun/hunting muzzle extensions, old sight variants) become
obtainable through this crafting list. The loot tables themselves were not modified: they
live inside `gdc/global.gdc.DECA` and cannot be overridden as loose files.

## Enable / disable

1. Open GZ Asset Studio (or the Mod Manager) and find **Weapon Parts Crafting** in the
   Mod Manager list.
2. Click **Enable** (deploys `global/equipment/crafting_equipment.blo` into `dropzone\`).
3. Start the game and open a crafting station; the attachment recipes appear alongside
   the existing craftable items.
4. To remove: **Disable** the mod in the Mod Manager (restores/removes the `dropzone\`
   file). The game archives are never changed.

## Rebuild from game files

```
cache\venv-deca\Scripts\python.exe apps\gz-asset-studio\examples\build_weapon_parts_mod.py
```

The builder reads the unpacked game files, appends the attachment item records to a copy
of `crafting_equipment.blo`, re-parses the result to check the items are present, and
writes the mod folder.

## Files in the mod

```
mods/weapon_parts_crafting/
  mod.json
  files/global/equipment/crafting_equipment.blo
```

## Notes and limits

- Single-player / offline only; no co-op sync guarantees.
- If a game update changes `crafting_equipment.blo`, rebuild the mod from the new game
  files.
- Research and evidence: `docs/research/weapon-parts-17040772.md`.
