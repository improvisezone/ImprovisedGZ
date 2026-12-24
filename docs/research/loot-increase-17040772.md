# Increasing loot in the world — what can be changed (build 17040772)

- **Date:** 2026-12-24
- **Build ID:** `17040772`
- **Tools:** unpacked game files (`extracted/game-unpacked`), `apps/gz-asset-studio/gz_rtpc.py`, `labs/dumps/loot_crates.txt`, `tools/apexpredator/hashes.db`
- **Status:** data findings `[C]` confirmed from game files; in-game behaviour `[V]` not tested. The DLL feature `loot_scatter` was added on 2026-12-24 (loader 0.9.94, tuned in 0.9.95, switched to loose items in 0.9.96) for route 2; see the last section.

## Question

Can we increase the number and amount of lootable items and scattered items in the world?

## Where loot comes from

| Layer | File | Content | Editable today? |
|---|---|---|---|
| World spawns and tables | `settings/all_loot_crates.lootcrates` (ADFB type `0x5edd698f`, embedded in `gdc/global.gdc.DECA` at `0x99f118`) | 39,483 `LootSpawn` (world position + table), 281 `LootCrate` tables (12,048 `LootGroup`, 29,487 `LootEntry`), 3,891 `LootItem`, 483 `LootPoint` | Read only. No writer for the ADFB/GDC container. |
| Container templates | `editor/entities/loot/loot_containers/*.epe` (192 RTPC files) | `CLootCrate` (table name + `CLootModifier` children) | **Yes.** RTPC; `gz_rtpc.py` reads and writes it. Dropzone path override. |
| Global loot system | `locations/global/loot_system.blo` (RTPC) | `CLootSystem` (`player_drop_container`, two floats 2.0 and 200.0) and one `SLootTable` with `spawn_tags = weapon` | Yes (RTPC), meaning of the floats unknown. |
| Skill loot modifiers | `global/global.blo` (RTPC) | 11 `CLootModifier` nodes (`salvage_add_bunker_key`, `harvester_add_q4_rifle`, `[skill] salvage level 01/02`) and 9 `SAddForcedExtraItemToTable` nodes | Yes (RTPC). Specific events, not a global multiplier. |

## Container template modifiers (`*.epe`)

Each container template holds one `CLootCrate` with a table name (e.g.
`[table] backpack (region)_11315262375050870784`) and 3 to 80 `CLootModifier` children.
Each `CLootModifier` has a condition child and an action child. Node classes found
across all 192 loot templates:

| Node class | Meaning | Values seen in base game |
|---|---|---|
| `SModifySpawnTagMinMaxAmount` | Scale min and max amount of a `spawn_tag` (two f32 + tag string) | Only `-1.0`, `-0.75`, `-0.4`, `0.0` (reduce or remove). No positive values exist in the base game. |
| `SModifySpawnTagWeight` | Scale spawn weight of a `spawn_tag` | Negative (e.g. `0.0`, `-0.8`) |
| `SModifyLootTableWeight` | Scale chance of a subtable | Negative (e.g. `-0.5`, `-0.8`) |
| `SModifyLootTableState` | Enable or disable a subtable | `0` / `1` |
| `SRemoveItemFromLootTable` | Remove an item from a table | — |
| Conditions | `SRegionCondition`, `SRandomCondition` (chance e.g. `0.15`), `SInventoryAmountCondition`, `SSkillLevelCondition`, `SPlayerLevelCondition`, `SContentKeyCondition`, `SMissionObjectiveCondition` | — |

The `SModifySpawnTagMinMaxAmount` node looks like the count lever: the two floats
appear to be fractional changes to the min and max amount. Positive values are not
used by the base game, so `+1.0` (double) is a reasonable guess but is `[V]` untested.

Big common templates: `loot_container_backpack.epe` (59 modifiers), `loot_container_backpack_full.epe`,
`loot_container_equipmentbox_military.epe` (80), `loot_container_equipmentbox_civilian.epe`,
`loot_container_weaponsbox_military.epe`, `loot_container_weaponsbox_civilian.epe`,
ammobox and corpse templates, `loot_container_fnix_equipmentbox.epe`.

## Loose / scattered world items

- `editor/entities/loot/loot_spawned_item/*.epe` and `loot_spawned_resource/*.epe` use
  `CProceduralSpawnObject` with `spawn_tag` (e.g. `loot_spawned_item_twigg_01`) and a
  `SProceduralSpawnRegionRestriction` (`location_forest_r4_h001`). They are spawn
  templates, not placement lists.
- World placement of loose loot and containers is in the `LootSpawn` / `LootPoint`
  arrays of `all_loot_crates.lootcrates` (read only today).
- Engine strings show runtime classes `CAutomaticLoot`, `CLootCrateSpawnPoint`,
  `CLootCrateSpawnPointGroup`, `CRequestAddItemsToLootCrate`, `m_MaxWeightLootCrate`.

## Two possible routes

1. **Data-only, items per container (available now):** override container `.epe` files in
   dropzone and raise amounts/chances with `SModifySpawnTagMinMaxAmount` positive values,
   `SModifySpawnTagWeight` / `SModifyLootTableWeight` / `SRandomCondition` changes, or
   switch on extra subtables with `SModifyLootTableState`. This changes every container
   of that type in the world, not the number of containers.
2. **More spawn points / new scattered items (blocked data-only):** needs a writer for
   the ADFB instance in `gdc/global.gdc.DECA`, or a loader DLL feature. The loader already
   has `CLootSystem` (`0x142ADBC48`), `CLootCrate` vtable (`0x141C26F18`) and a working
   `CRequestDropItem` call (`0x140788000`) used by the AI peer drop (`DropPeerLootCrate`),
   so a built-in feature could add crates at runtime. That is new DLL work.

## Route 2 built-in: `loot_scatter` (loader 0.9.98)

- `settings/spawn_defs/spawn_loot_defs.bin` (RTPC) lists the loot container spawn
  tags and their `.ee` templates. Tags found: `loot_container_backpack`,
  `loot_container_backpack_full`, `backpack_4cloth`, `equipmentbox_01`,
  `equipmentbox_civilian`, `equipmentbox_civilian_2thread`,
  `equipmentbox_military`, `equipmentbox_small`, `equipmentbox_soviet`,
  `weaponsbox_civilian`, `weaponsbox_military`, `weaponsbox_soviet`,
  `weaponsbox_procedural_mission`, `loot_container_suitcase_01/02`,
  `loot_container_car_hood_01/02`, all `ammobox_*` / `soviet_ammobox_*` tags,
  `player_drop_container`, and the corpse/bounty/arrow/special tags. [C]
- The same `ParseTags` -> `GetRes` -> `spawnId = def[2]` -> `CSpawnSystem::SpawnEntity`
  path already spawned real ammo boxes on AI peer death (`DropPeerAmmoBox`). [C]
- `apps/gz-mod-loader/src/gz_loot_scatter.cpp` scatters one loose loot item
  every 1.5 s. The generated table `apps/gz-mod-loader/src/gz_loot_items.hpp`
  has 19 real world pickup tags (`labs/gen_loot_items.py`): consumables from
  `spawn_prop_defs.bin` (`prop` tag: first aid kits, adrenaline, apple, semla),
  lure radios and boombox (`civilian_01_radio_01/03`, `boombox_01`), twigs and
  crafting resources from `spawn_loot_defs.bin` (`loot_spawned_item_twigg_*`,
  `loot_spawned_resource_*`). The generator keeps only templates whose `.epe`
  has `CRigidObject`, `COutline` and a `graphs/interact_loot*` pickup graph. [C]
- Weapons, attachments, sights and optics are not scattered: their prefabs
  (`spawn_player_weapon_defs.bin`, `spawn_sight_defs.bin`,
  `spawn_equipment_defs.bin`) are inventory item entities (`CBulletWeaponBase`,
  `CWeaponModItem`, `CScopeItem`, `CSilencerItem`) with no world model and no
  pickup graph. Spawned with 0.9.96 the callback returned these objects, but
  the player saw none of the 169 items spawned in a test run. [V]
- Anchors: real `CLootCrate` from the world network list (`AiLootCollectCrates`,
  100 m range, 0.9-2.4 m offset, same floor; the scan returned 0 containers in
  tests so far), POIs (`kRestAnchors`, 91 hints, 100 m range, 2.5-14 m offset),
  or an 8-26 m ring around the player. Geometry check (`AiLootFindSpot`): flat
  ground at four points 0.3 m around the spot, no ceiling below 1.8 m, and 8
  inward rays from 0.55 m around the spot at heights 0.2/0.6/1.1 m must be
  clear. Spacing memory 2.5 m (512 points). [V] In-game visibility and pickup
  of the 0.9.98 world pickup items are untested.

## Open items

- `[V]` Does a positive `SModifySpawnTagMinMaxAmount` value raise the amount?
- `[V]` Do container `.epe` overrides in dropzone load and apply to placed containers?
- Unknown: meaning of `CLootSystem` floats 2.0 and 200.0; shape of `SModifySpawnTagMinMaxAmount` wildcard tags.
