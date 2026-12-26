# Debug Visuals (built-in mod `debug_visuals`, F11)

- **Status:** written 2026-12-24, not yet checked in the running game
- **Game build:** Steam `17040772`
- **Loader version:** `0.9.121` or newer (0.9.116-0.9.120 read the FOV as
  horizontal, so the overlay was pulled toward the screen center)
- **Revert path:** press F11 (off), or open F8 and clear the Debug visuals
  checkbox, or set `builtin` off by unticking **Debug Visuals (F11)** in the F8
  mod list. No game files are deployed.

## Turn it on and off

- Press **F11** in game. The bottom-left hint shows
  `(F11): Debug visuals ON/OFF`.
- **F8** opens the mod menu. The **Debug Visuals (F11)** section has the same
  ON/OFF checkbox, option toggles and a max distance slider.
- The state is saved in `ModDev\state\mods.json`
  (the `enabled` flag of `debug_visuals`). Options are saved in
  `ModDev\state\debug_visuals.txt`. The mod is enabled by default after the
  loader update.

## What it shows

| Item | Color | Meaning |
|---|---|---|
| Machine marker | white / yellow / red | square at the machine with distance, state and health bar |
| Outer vision cone | dim orange | 80 m, +-90 deg: score reaches 0 here (standing player, base species) |
| Inner vision cone | bright orange | 30 m, +-45 deg: full score inside |
| Hearing rings | blue | 20 m outer, 10 m inner (standing player, off by default) |
| Line of sight | green / red / grey | clear / blocked / unknown line from machine eye to your head |
| Human marker | cyan | AI peer from `ai_adventurers` with peer id and distance |

Cone state text:

- `IN CONE`: your position is inside the vision cone and the line of sight is
  not blocked.
- `OUT`: you are outside the cone or past 80 m.
- `BLOCKED`: the cone covers you but the physics ray to your head hits
  something (cover).

The game uses a score between 0 and 1, not a hard switch, so `IN CONE` means
"the machine can score you here", not "the machine has detected you". Occlusion,
stance, movement, species multipliers and awareness state still decide the real
detection.

## Ranges (from the game data)

Source: `settings/hp_settings/animal_senses.bin` (XLSBook), sheet
`species_data`, base species column. Distance is the player distance where the
score changes; `zero` = score 0, `one` = full score.

| Sense | Stance | Full score (`one`) | Score 0 (`zero`) |
|---|---|---|---|
| Vision | standing | 30 m, +-45 deg | 80 m, +-90 deg |
| Vision | crouch | 10 m | 35 m |
| Vision | run | 50 m | 110 m |
| Vision | prone | 5 m | 15 m |
| Hearing | standing | 10 m | 20 m |
| Hearing | crouch | 5 m | 10 m |
| Hearing | run | 15 m | 30 m |
| Hearing | prone | 0 m | 5 m |

Species multipliers are in the same sheet (for example scout class A is 1.4x:
112 m / 42 m vision). The overlay draws the base values only because the
running species of a machine cannot be read yet. Human AI peers are not shown
with perception cones.

## F8 options

- **Vision cones**, **Hearing rings**, **Line of sight to player**,
  **Labels and health**, **Human NPC markers**: on/off.
- **Max distance m**: 30-300 (default 150). Machines and peers past this
  distance are not drawn and not scanned.

## Files

- `apps/gz-mod-loader/src/gz_debug_visuals.cpp/.hpp`: overlay, camera read,
  options file, F8 UI.
- `apps/gz-mod-loader/src/gz_ai.cpp/.hpp`: `AiCollectDebugMachines`,
  `AiCollectDebugPeers`, `AiDebugLineClear` (helpers on the game animal
  population scan and physics ray).
- `mods/debug_visuals/mod.json`: built-in mod manifest.
- Log lines in `ModDev\logs\mod-loader.log`: `Debug visuals ready (...)`,
  `Debug visuals: camera ok, fov ... deg ...`, `Hotkey F11: Debug visuals ON/OFF`.

## If nothing appears

1. Check the log for `Debug visuals ready`. If it says `camera manager slot is
   not readable`, the loader did not find the game build offsets.
2. Check for `Debug visuals: camera ok`. If it is missing, the camera pointer or
   matrix at `CGameCameraManager + 0x530` did not validate; the overlay stays
   hidden until a valid camera exists (in game, not main menu).
3. Check that the loader version is `0.9.121` in the log (`ImprovisedGZ Loader
   0.9.121 starting`) and that `xinput9_1_0.dll` in the game folder is the new
   file (SHA-256 `e0fc7a2b4e...` as recorded in `state\overlay_dll.json`).
4. Make sure the old data mod is gone: the `ModDev\mods\debug_gizmos` folder
   and its `debug_gizmos` entry in `state\mods.json` are removed.

## Uninstall

Close the game. Untick **Debug Visuals (F11)** in the F8 mod list, or set the
`debug_visuals` entry in `ModDev\state\mods.json` to `"enabled": false`. To remove the
loader too, use **Remove In-Game Menu** in ImprovisedGZ Studio. No dropzone files
were deployed for this feature.
