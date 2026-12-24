# Friendly robot faction mod — findings (build 17040772)

- **Date:** 2026-12-19
- **Build ID:** `17040772`
- **Tools:** unpacked game files (`extracted/game-unpacked`), DECA `core.db` (`cache/deca-work/gz`), GZ Asset Studio packer (`gz_pack.py`, `gz_backends.py`)
- **Mod builder:** `apps/gz-asset-studio/examples/build_friendly_robot_mod.py`

## Goal

Add a friendly robot faction that spawns in the world and give the robots green glowing eyes instead of red.

## Evidence

### Factions (`settings/factions.bin`, RTPC dump)

The faction table has ids and relations. `FNIX` id = 2, `Player` id = 0, `Soviet` id = 5 (other ids: Civilian 1, Neutral -1, None, Resistance, Resistance_Neutral, Animal -1).

| Faction | Hostile to |
|---|---|
| FNIX (2) | Civilian, None, Player, Resistance, Soviet |
| Player (0) | FNIX only |

So a machine with root faction `0` (Player) is friendly to the player and fights FNIX. The game already does this at runtime: `graphs/enemy_set_faction.graphc` (`SETFACTION` with `FACTION_ROBOT`, events `[RECEIVE] Set Player Faction` / `[RECEIVE] Set Machine Faction`) is attached to machine entities, and `graphs/set_faction_player.graphc` sets the player faction when the `is_hacked` blackboard value is set (hacked / companion machines). The companion entity `editor/entities/characters/machines/companion/comp_load01.epe` also has root `faction = 0`.

Enemy machine loadouts (`.epe`, RTPC) have root `"faction"` at the top of the file (8-space indented property):

- hunter / skirmisher / scout / harvester / dreadnought / pest: `faction = 2` (FNIX)
- wolf / lynx / firebird: `faction = 5` (Soviet)

Some `.epe` files also contain nested `"faction" = 0` values on components (12-16 space indent). Those are not the character root and are left unchanged.

### Eye / optic light colours (same `.epe` files)

Machines store their glowing eye/optic light colour as an RTPC `vec3` property named `"color"` near `"Emissive"`:

| Machines | Colour (R,G,B) | Count |
|---|---|---|
| hunter (all classes, incl. `_green`), `hunt_base_control` | 0.776, 0.039, 0.039 | 3 |
| dreadnought (all classes, `drea_control`) | 0.866, 0.078, 0.078 | 9-10 |
| lynx (all classes) | 0.776, 0.012, 0.027 | 1 |
| scout (all classes) | 0.404, 0.031, 0.031 | 5 |
| firebird (all classes, `firebird_control`, `classr1`) | 1.0, 0.0, 0.0 (vec3); one `1.0, 0.0, 0.016, 1.0` vec4 in `classr1` | 2-3 |
| pest (all classes, `pest_control`) | 1.0, 0.0, 0.0 | 3 |
| skirmisher / harvester / wolf | orange lens light 0.776, 0.471, 0.098 (diffuse texture `skirmisher_lens_01_alpha_dif.tga`) | 2-11 |

The wolf/lynx/firebird eye mesh uses `wolf_details_dif.ddsc` / `lynx_class_a_dif.ddsc` / `firebird_class_a_dif.ddsc`; `wolf_details_dif.ddsc` has a few red eye pixels (27) but editing it is skipped because its top mips are not in the `.ddsc`.

## Mod built

`mods/gz_friendly_robot_faction/`:

- 80 machine entity files under `editor/entities/characters/machines/<type>/<loadout>.epe`: root `faction` 2/5 -> 0 (Player), red and orange-lens light colours -> green `[0.07, 0.78, 0.12]` (vec4 keeps alpha 1).
- 3 pest files are skipped because they have no matching values (`pest_classc_gnome_friendly.epe`, `pest_classe1_load02.epe`, `pest_classx_load01.epe`): their root is already non-hostile (gnome/friendly variants) or has no red light colour.
- The wolf eye diffuse texture `wolf_details_dif.ddsc` is **not** edited: its 512x256 stored mip is only a lower mip (header full size is 4096x2048 with no `.atx` files extracted), so `gz_pack.ddsc_compile` would upscale it and clear the ATX flag. The green colour comes from the light colour instead.

Each compiled file is decoded again and checked (root faction is 0, old light colours are gone, green light colours are present) before it is stored. Deploy only through the Mod Manager (`dropzone\`), never by changing `archives_win64`.

## Open questions / not verified in game

- The game was not launched with the mod deployed. In-game checks still needed: do machines spawn friendly, do they attack FNIX, and do all machine classes show green eyes?
- A true new spawner faction was not added; the mod uses the existing world spawns with the Player faction.
- The `*_green.epe` loadout variants still had red lights; the mod makes them green too.
