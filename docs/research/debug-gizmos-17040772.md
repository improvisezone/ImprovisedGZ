# Developer debug gizmos in the game files (build 17040772)

- **Status:** research note, 2026-12-19
- **Game build:** Steam build id 17040772
- **Tools:** DECA ADF dump + `gz_backends.DecaText`, `gz_pack` recompiler, GZ Asset Studio 0.7.0

## What is in the files

A content scan of `settings/`, `global/`, `editor/`, `graphs/`, `ai/`, `gdc/` (4,377 files)
plus game-exe string checks found these data-level debug-draw switches:

| File(s) | Field | Base value | Notes |
|---|---|---|---|
| `editor/entities/cameras/**/*.ctunec` (47 files with `DrawDebug`, 32 with `CollisionDrawDebug`) | `DrawDebug`, `CollisionDrawDebug` (uint08) | mostly 0; `DrawDebug` = 1 in 1 file, `CollisionDrawDebug` = 1 in 5 files | Camera modifier and camera collision debug draw. |
| `editor/entities/hp_characters/main_characters/elmer/elmer_aiming.atunec` | `DebugDraw` (uint08) | 0 | Aiming / IK debug lines. |
| `editor/entities/hp_characters/main_characters/elmer/elmer_custom_movement.cmtunec` | `DrawDebugLines` (uint32) | 0 on all 4 states | Air movement debug lines. |

Other debug content found:

- `editor/entities/ammo/*.epe` and some destroyed-building `.epe` files contain
  `CDebugTextObject` entities named `DebugText` (texts like `AoE 0`), already `enabled = 1`
  in the base game. They are debug text labels, not draw switches.
- `settings/camera_debugger.bin` (RTPC) defines debug camera modes (`DebugCam1`,
  `DebugCam2`, `FreeFly`, `MovieCam`, `SoakFly`, `scripts/camera/debug_cam.xpy`).
- `settings/keymap_keyboard_justedit.bin` has keys `DEBUG_DECREE`, `DEBUG_INCREE`,
  `DEBUG_STEP`.
- `graphs/debug_log_print.graphc` and 30+ graphs contain `DEBUGLOG` nodes.
- Exe strings: `Z_DEBUG_VISUALIZATION` (render pass name), `CDebugRenderer_Update`,
  `Debug HUD`, `Debug Display`, `debugtools_devkeys`, `debug_measure_tool`,
  `debug_game`, `debug_camera_*` (special cameras, `debugtools\specialcameras.cpp`),
  Havok `hkDebugDisplay` / `hkVisualDebugger` / `hkaiNavMeshDebugUtils` / `hkGizmoAttribute`.
  These are engine code, not toggles stored in data files.

## Outcome (2026-12-24): data mod did not work, replaced by DLL overlay

The data-only mod (`build_debug_gizmos_mod.py`, 66 files, 78 flags set 0 -> 1) was built,
deployed and enabled, but it produced no visible debug drawing in the retail renderer. The
flags appear to need an engine-side debug render toggle. The mod, its dropzone files, its
state lines and the builder script were removed.

Working debug visuals are now a built-in loader DLL feature, `debug_visuals`: presses F11
toggles an ImGui overlay with machine markers, vision cones and hearing rings from
`settings/hp_settings/animal_senses.bin` (sheet `species_data`), line of sight to the player
and human AI peer markers. See `docs/user/debug-visuals.md`.

## Open questions / not verified

- The overlay was not checked in the running game (agent cannot see the live render).
  Check `ModDev\logs\mod-loader.log` for `Debug visuals: camera ok, fov .. deg ..`; if the
  camera matrix or FOV offset differs, the overlay stays hidden and the offsets need work.
- Runtime species identification (to pick per-species range multipliers such as scout 1.4x)
  and hiding the overlay while the game menu is open are not done yet.
- Loader 0.9.121: the FOV at `CGameCameraManager + 0x5F0` is vertical (65 deg
  read for GameFOV 52 + first-person offset), not horizontal. The first version
  treated it as horizontal, which scaled the overlay by 0.5625x toward the
  screen center at 16:9. Projection now uses the vertical tangent and
  `tanH = tanV * width / height`.
