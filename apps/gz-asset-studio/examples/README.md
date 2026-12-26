# Example mods (data-only)

These examples use the ImprovisedGZ Studio recompiler (`gz_pack.py`) to change
basic AI and companion attributes. The builder decodes the readable ADF text
from the unpacked game files, edits only the listed values, compiles the file
back to the original binary format and stores it as a normal mod in
`ModDev\mods\<name>\` (mod.json + files\<game path>).

| Mod folder | Game file(s) | Attribute change |
|---|---|---|
| `example_companion_medic` | `ai/tuning/companion.aitunec` | Companion heals more: `heal_amount` 25 -> 100, `heal_cooldown` 1.0 -> 0.5, `heal_duration` 8.0 -> 4.0, `heal_threshold` 60.0 -> 85.0 |
| `example_scout_damage_x2` | `ai/tuning/scout.aitunec` | Scout damage x2: `machine_damage_multiplier` 1.0 -> 2.0 |
| `example_hunter_jumps` | `ai/tuning/hunter_class_a..d.aitunec` | Hunters never use melee jump attacks: all three `melee_jump_attack_chance_*` values -> 0.0 |
| `example_rc_signal_range_x2` | `ai/tuning/rc_tick.aitunec` | Remote control signal range x2: `maximum_signal_range` 300 -> 600, `warning_signal_range` 250 -> 500 |

Each example uses different game files, so all four can be enabled together.
Deploy them only into `dropzone\` through the Mod Manager (Enable / Disable).
The game archives are never changed.

## Smarter Machines mod

`build_ai_sharpened_mod.py` builds `ModDev\mods\ai_sharpened` (data-only). It changes the 28 enemy
machine tuning files (`ai/tuning/*.aitunec`, companion and RC tuning untouched) without changing
damage, health, speed or jump attacks:

- `Machine_Settings.check_last_seen_heard` x1.5 (machines remember last seen/heard positions longer).
- `Machine_Settings.ranged_weapon_aim_prediction_multiplier` +0.15, capped at 1.0 (better lead on moving targets).
- `Machine_Settings.melee_weapon_cooldown` and `support_weapon_cooldown` x0.85 (positive values only).
- `WolfSettings.chance_reposition` 0.2 -> 0.3 (wolf classes only).
- `HarvesterSettings.reinforce_delay` x0.8 (harvester classes only).
- `DreadnoughtAttackSettings.attack_cooldown` x0.85 (dreadnought classes only).

It conflicts with `example_hunter_jumps` (hunter files) and `example_scout_damage_x2` (scout file);
disable those before enabling this mod. Rebuild with:

```
cache\venv-deca\Scripts\python.exe apps\gz-asset-studio\examples\build_ai_sharpened_mod.py
```

Rebuild the examples at any time with:

```
cache\venv-deca\Scripts\python.exe apps\gz-asset-studio\examples\build_example_mods.py
```

Or click **Add Example Mods** in the Mod Manager window of ImprovisedGZ Studio.

## Debug visuals (built-in DLL feature, replaces `debug_gizmos`)

The old data-only `debug_gizmos` mod (66 camera/character tuning files with debug-draw flags
set to 1) did not draw anything visible in the retail renderer. It was removed, together with
its builder script `build_debug_gizmos_mod.py`, its mod folder and its dropzone files.

Debug visuals are now a built-in loader feature: `ModDev\mods\debug_visuals` with
`"builtin": "debug_visuals"`. Press **F11** in game to toggle the overlay (F8 menu has the
options). It shows machine markers, vision cones and hearing rings from the game perception
data, line of sight to the player and human AI peer markers. Guide:
`docs/user/debug-visuals.md`. Research notes: `docs/research/debug-gizmos-17040772.md`.

## Friendly robot faction mod

`build_friendly_robot_mod.py` builds the larger `gz_friendly_robot_faction` mod (data-only):

- Every enemy machine loadout (`editor/entities/characters/machines/<type>/<loadout>.epe`, 83 files) gets its root `faction` changed from FNIX (2) or Soviet (5) to Player (0). Player is friendly to the player and hostile only to FNIX (`settings/factions.bin`), so wild machines spawn friendly.
- Red eye / optic light colours in those entity files become green `[0.07, 0.78, 0.12]`; the orange optic-lens light (skirmisher / scout / wolf / harvester) becomes green too. Three pest files without matching values are skipped.
- Each compiled file is decoded again and checked before it is stored. Rebuild or refresh with:

```
cache\venv-deca\Scripts\python.exe apps\gz-asset-studio\examples\build_friendly_robot_mod.py
```

Enable it in the Mod Manager (deploys to `dropzone\`). Details and evidence: `docs/research/friendly-robot-faction-17040772.md`.

## Weapon parts crafting mod

`build_weapon_parts_mod.py` builds `ModDev\mods\weapon_parts_crafting` (data-only). It reads all
`global/equipment/*_equipment.blo`, clones every `weapon_attachable` attachment item record
(sights, muzzle devices, magazines, vision modules; 252 records = 56 parts × quality tiers)
and appends it to `global/equipment/crafting_equipment.blo` so every part is craftable at the
crafting station with its original recipe. The file is written with the full RTPC writer
(`gz_rtpc.py`) because new nodes and strings are added. Base game loot tables already drop the
current attachments in weapon/equipment boxes; loot tables themselves live in the
`gdc/global.gdc.DECA` ADFB sub-instance and are not edited. The native inventory attachment UI is
unchanged. Rebuild with:

```
cache\venv-deca\Scripts\python.exe apps\gz-asset-studio\examples\build_weapon_parts_mod.py
```

Details: `docs/research/weapon-parts-17040772.md`; user guide: `docs/user/weapon-parts-crafting.md`.
