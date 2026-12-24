# Weapon parts, attachments and crafting — findings (build 17040772)

- **Date:** 2026-12-20
- **Build ID:** `17040772`
- **Tools:** unpacked game files (`extracted/game-unpacked`), DECA `core.db` (`cache/deca-work/gz`), `apps/gz-asset-studio/gz_rtpc.py` (new full RTPC reader/writer), `labs/adfb_loot.py`, `labs/verify_rtpc.py`
- **Mod builder:** `apps/gz-asset-studio/examples/build_weapon_parts_mod.py` → mod `ModDev/mods/weapon_parts_crafting`
- **Status:** data findings `[C]` confirmed from game files; in-game crafting station behaviour `[V]` to check.

## Goal

Turn the separate weapon part models the game already has (sights, muzzle devices,
magazines, vision modules) into broadly obtainable items with a crafting path and keep
attachment installation working through the game's own inventory UI.

## What the game already has

- **Attachment entities:** 35 dirs under `editor/entities/weapon_attachments/attachment_*`
  (175 `.epe`, 5 quality tiers each) with tuning `.wmodtunec` (`WeaponModTuningSettings`:
  noise / muzzle velocity / spread / recoil / wobble / first shot / magazine size / damage
  multipliers) and models. `[C]`
- **Equipment item records:** `CEquipmentItem` nodes in `global/equipment/*_equipment.blo`.
  `slot_type = weapon_attachable`; `category` values relevant to attachments:
  `2` sights, `5` vision modules, `12` muzzle, `13` magazines. Each record already carries
  `recipe` (`0x26b82335`, e.g. `adhesive 3, rubber 6, aluminium 1, tungsten 1`),
  `item_id` (`0xb9b9819e`), `display_name`, `icon`, `quality`, `name`, `content_key`,
  `crafting_category` (`0xf461c40d`, 0 for direct-craft items) and `_object_id`.
  Categories `1` (ammo), `15` (consumables/keys) and `23` (weapon augments, a separate
  station system in `augment_equipment.blo`) also have `weapon_attachable`, but are not
  gun parts. `[C]`
- **Attachment part totals (cats 2, 5, 12, 13)** across all equipment files:
  252 item records = 56 distinct `item_id`s × quality tiers: 95 sights, 75 muzzle,
  75 magazines, 7 vision modules. DLC parts live in `soviet_equipment.blo`,
  `us_weapons_equipment.blo`, `island01_equipment.blo`. `[C]`
- **Crafting list:** `global/equipment/crafting_equipment.blo` (237 `CEquipmentItem`
  records). Direct-craft items are plain copies of item records with a `recipe` and
  `crafting_category = 0` (e.g. experimental ammo); schematic entries use
  `0xef0f9377` + `crafting_category 2..14` and `category 17`. Attachment items had
  **no** entry in `crafting_equipment.blo` (0 of 252 names present), so parts could not
  be crafted. `[C]`
- **Loot tables:** `settings/all_loot_crates.lootcrates` (type hash `0x5edd698f`,
  `LootCrate` / `LootGroup` / `LootEntry` structures) already list 90 sight/muzzle
  attachment entries (18 current part families × 5 tiers) inside the military/civilian
  weapon and equipment box tables, plus extended magazines and vision modules
  (e.g. `equipmentbox military (region)_*` 156 entries, `weaponsbox military (region)_*`
  151 entries, `equipmentbox civilian (region)_*` 69, `weaponsbox civilian (region)_*` 59).
  So the base game already drops the current parts in boxes. `[C]`
- **Parts not in any loot table:** 45 of the basegame sight/muzzle records (generic
  `equipment_silencer_01_q1..q5`, `attachment_muzzle_extension_handgun_01/hunting_01`,
  old sight variants such as `equipment_sight_rifle_red_dot_01`, `sight_rifle_scope_1-4x_*`,
  `equipment_sight_rifle_illum_iron_*`, etc.) appear in equipment files but in no
  `LootEntry`. The loot dump has no entry names for them at all. `[C]`
- **Attachments already install through the game's own inventory weapon attachment UI**
  (`weapon_attachable` slot, `attach_muzzle` tags, `.wmodtune`). No custom UI is needed
  to build a gun from parts. `[C]` (data), `[V]` (exact menu wording).

## Loot table edit limitation (negative result)

`settings/all_loot_crates.lootcrates` is **not** a standalone RTPC file in the VFS:
DECA resolves it to an ADFB sub-instance (`file_sub_type 0x5edd698f`) embedded in
`gdc/global.gdc.DECA` (root instance offset `0x0099f118`). The on-disk
`settings/all_loot_crates.lootcrates` (5,264,528 bytes, `DEADBEEF` container) is not the
buffer the VFS uses. The ADFB data is read through recovered typedefs
(`gz_decompile.recovered_adf_types()`: `LootCrate` 80 bytes, `LootGroup` 80, `LootEntry`
64, `LootSpawn` 32, `LootPoint` 24, `LootItem` 72, `lootcrates` 72) and has no writer in
the workspace; loose-file `dropzone` overrides cannot target a sub-instance inside
`global.gdc.DECA`. **No loot-table entries were added by this mod.** The loot data was
only read to verify what the base game already drops.

## What the mod does

`build_weapon_parts_mod.py` writes `mods/weapon_parts_crafting/`:

- Reads `global/equipment/crafting_equipment.blo` and all `global/equipment/*_equipment.blo`.
- For every `CEquipmentItem` with `slot_type = weapon_attachable` and category in
  `{2, 5, 12, 13}` that is not yet in the crafting list, clones the original record
  (48 properties, same `name`, `item_id`, `display_name`, `icon`, `recipe`, `quality`,
  `category`, `content_tag`) and appends it to the crafting list root.
- Gives each clone a fresh `_object_id` (objid) above the current maximum so it does not
  collide with the original record in its own equipment file.
- Result: 252 records added (56 distinct parts, 75 magazines, 75 muzzle, 95 sights,
  7 vision modules); crafting list grows from 237 to 489 `CEquipmentItem` records,
  file 177,208 → 516,891 bytes.

## RTPC reader/writer (`gz_rtpc.py`)

`gz_pack.rtpc_compile` only patches values in place and needs existing strings to fit.
Adding loot/crafting records needs new nodes and new strings, so `gz_rtpc.py` was added:
full RTPC v3 parser + serializer (`Rtpc`, `Node`, `Prop`; property types 0–16; writer lays
blocks pre-order and appends data blobs with offsets fixed up). Verified by:

- Tree equality on round-trip for `weaponbox_soviet.epe` (10,364 → 12,569 bytes) and
  `crafting_equipment.blo` (177,208 → 246,649 bytes).
- DECA `RtpcVisitorDumpToString` re-dump of the reserialized bytes equals the original
  dump with offsets stripped (`labs/verify_rtpc.py`): `weaponbox_soviet.epe`,
  `loot_container_equipmentbox_military.epe`, `global/equipment/crafting_equipment.blo`.
- The built mod file re-parses with `gz_rtpc` (489 items) and DECA's RTPC dumper
  (27,239 dump lines; recipe string `adhesive 3, rubber 6, aluminium 1, tungsten 1`
  present for `attachment_muzzle_silencer_shotgun_01_q5`).

## Open items / next steps

- `[V]` Does the crafting station show the added attachment entries (tab grouping by
  `category` / `crafting_category = 0`, station availability)? In-game test needed.
- `[V]` Do legacy records not in loot (e.g. `equipment_silencer_01_*`) attach correctly
  to weapons in the inventory? They are `weapon_attachable` with valid tuning paths.
- Loot additions for the 45 legacy records need an ADFB writer for
  `gdc/global.gdc.DECA` (or a global.gdc patch feature in the loader DLL); nothing was
  changed there.
- A custom right-click "build weapon" menu would need the inventory UI / equip API in
  `apps/gz-mod-loader`; not attempted here. The native inventory attachment UI remains
  the attach path.
