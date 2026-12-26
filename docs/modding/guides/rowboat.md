# Mod: Rowboat (spawnable, drivable boat)

- **Status:** Built; **not yet runtime-tested in game** (written 2026-12-26)
- **Game build:** `17040772` (Steam only)
- **Mod folder:** `ModDev\mods\rowboat` (`title`: "Rowboat (enable, restart, then F7)")
- **Plugin source:** `apps/gz-mod-loader/plugins/boat/boat.cpp`
- **Plugin DLL:** `ModDev\mods\rowboat\bin\gz_boat.dll`
- **Data files:** built by `tools/make_rowboat_mod.py` into `ModDev\mods\rowboat\files\`

The game has no boat vehicle. `editor/entities/vehicles/` holds only land
vehicles (bikes, truck, RC car) and `spawn_vehicle_defs.bin` lists only bikes
and truck variants. The engine has boat classes (`CBoat`, `CSeaVehicle`) but
no entity uses them, so this mod does not build a `CBoat` vehicle. Instead it
spawns a floating prop (`CRigidObject`) with the game's own rowboat model and
moves it with the game's rigid-object matrix setter while the player rides it.

## How to use

1. Deploy the plugin DLL: build target `gzmod_boat` (see Build below). The mod
   folder must also hold `files\` (run `tools/make_rowboat_mod.py`).
2. Start the game with the dropzone launch option (see
   `apps/gz-mod-loader/README.md`).
3. Open the F8 menu and tick **Rowboat (enable, restart, then F7)**. This
   deploys the two data files into `dropzone\` and saves the mod state.
4. **Restart the game.** Spawn definitions load at game start, so the new
   `boat_rowboat` definition is only known after a restart. The plugin itself
   loads on the first rendered frame.
5. In game, stand on a shore (or a bridge / dock) and look at open water:
   - **F7** – spawn a rowboat on the first open water point 3–30 m in
     front of the player (search step 1 m), at sea level.
   - **F** – board the boat when within 6 m, or leave it (the player is put in
     the water 1.8 m to the right of the boat).
   - **W / S** – throttle forward / reverse (reverse is slower).
   - **A / D** – steer left / right.
   - **Left Shift** (with W) – faster (8.5 m/s instead of 5.1 m/s).
6. Log lines are in `ModDev\logs\mod-loader.log` and start with `Rowboat:`.

Only one boat exists at a time. The boat is a runtime object: it is not
saved, and it is gone after a level change or restart. Single-player/offline
only.

## Data files

`tools\make_rowboat_mod.py` builds two RTPC files from the unpacked game files
and checks the result (67 defs before -> 61 after, entity props):

| File in `mods\rowboat\files\` | Change |
|---|---|
| `settings\spawn_defs\spawn_vehicle_defs.bin` | Adds node `boat_rowboat` (clone of a bike def, 8 props) to the vehicle list node `0x0b621fb6`: `debug='Vehicles'`, `tags='boat_rowboat,vehicle,boat'`, title `'Rowboat'`, `select=100`, `entity='editor\entities\vehicles\02_sea\boat_rowboat\boat_rowboat.ee'`. List count 60 -> 61. |
| `editor\entities\vehicles\02_sea\boat_rowboat\boat_rowboat.epe` | `CRigidObject` entity copied from `civilian_01_radio_01.epe`: `filename` = hash of `models/manmade/buildings/civilian/harbour/harbour_01_row_boat_01_orange.modelc`, `static_pathfinding=0`. Only the `SPhysicsParams` child is kept; `enable_buoyancy=1`, `floating_bobble=1`, `override_gravity=1`, `gravity=0`. The radio interaction children (loot graph, POI, triggers, outline, look-at) are removed. |

The spawn definition `entity` path uses the `.ee` suffix; the real archive file
is the `.epe` file above (same mapping as the loot and bike defs).

## Plugin mechanism (Steam 17040772)

| Step | Game code used | Address |
|---|---|---|
| Read local player position and yaw | `net_player_manager` slot -> `+0x68` local net player -> `+0x150` character -> world matrix at `+0x3AA8` (fallback: `+0x140` -> `CPlayer` `+0xF8`) | `0x142ADEA38` |
| Spawn | `spawn_system_slot` -> `ParseTags("boat_rowboat")` -> `GetRes` -> `SpawnEntity(spawnId, mat, 0x37C, cb)` | `0x142ABED20`, `0x140B67C70`, `0x140B53BA0`, `0x140B83D90` |
| Find the boat object | spawn callback gives the object list (16-byte entries: `obj` at `+0`, `ctrl` at `+8`); the plugin checks `obj`, `obj-8`, `ctrl`, `ctrl-8` for vtable `0x141C61A50` (`CRigidObject`) | `0x141C61A50` |
| Move the boat | `CRigidObject` vtable slot 61 (`rcx`=object, `rdx`=mat4x4); called every frame with the integrated pose (Y = 1024.0 + 0.05 + small bob) | `0x140A2E4E0` |
| Keep the player on the boat | `CCharacter::SetTransform(char+8, mat)` plus the character physics proxy `char+0x33A0` with `physics_set_transform`; wanted velocity at proxy `+0x4C` set to 0 | `0x14062D190`, `0x1402403B0` |
| Water / land check | `physics_raycast` down from Y 1054 to 984 (same ray request/filter setup as `gz_ai.cpp`), ignoring the local character. Water: no hit, or hit below Y 1023.5 (seabed), or a flat plane at the water line (hit in 1023.5–1024.35 and a second ray 1.2 m over hits at the same Y ±0.04 = water surface). Otherwise land | `0x140213F10`, `0x142A35DA0` |

- Matrix layout is the same as `BuildYawMatrix` in `gz_ai.cpp`: row-major,
  translation in `f[12..14]`, forward = `(f[8], 0, f[10])`. At yaw 0 forward
  is `(0, 0, -1)`; more yaw turns left, so **A** adds yaw and **D** subtracts.
- Boat motion: acceleration 4.5 m/s^2 (1.4x with Shift), max 8.5 m/s forward
  (5.1 m/s without Shift), 3.0 m/s reverse; linear and quadratic water drag;
  turn rate 1.05 rad/s scaled by speed; steering flips in reverse.
- Shore and beaching: at the next position the plugin probes the ground.
  - Water: move, float at Y 1024.05.
  - Low shore with a ground hit up to Y 1024.55 (beach, sand): move onto it,
    set hull Y to the ground + 0.05, limit speed to 3.0 m/s and lose 4.5 m/s^2
    (ground friction), so the boat slides up the beach and stops. Reverse (S)
    moves it back into the water.
  - Higher ground (rock, dock, building, steep shore) or a ray that does not
    run: the boat stops (speed 0) and keeps its position.
  - A boat left on a beach stays resting on the ground; the bob is off on land.
- Sea level Y = `1024.0` (placed rowboat and sailboat world `.blo` matrices).
  The mod assumes the same sea level on every map.
- Hotkeys only act when a window of the game process is in front. F7 and F are
  edge-triggered (press once).
- Address checks on load: the vtable slot 61 pointer must equal the resolved
  `0x140A2E4E0`; `physics_set_transform` is checked against prologue
  `48 89 5C 24 18 57 48 83 EC 70 48 8B 05`; the spawn, character and ray
  function addresses must be executable and the manager slots readable.

## Limits and risks (not yet tested in game)

- Never run in game yet. The following are unverified: that `SpawnEntity`
  spawns the new `boat_rowboat` `CRigidObject` definition; that the spawned
  object pointer matches `CRigidObject` vtable `0x141C61A50`; that vtable slot
  61 accepts our matrix every frame; that the local character stays in the
  boat with `SetTransform` (the player controller also runs its own move step
  each frame, so the camera may shake or the character may slide; the player
  is placed again every frame); and that no drowning/swim damage applies at
  sea level.
- The boat does not block shots, robots or other physics in a vehicle-like
  way; it is a floating prop with buoyancy, not a `CVehicle`.
- Beaching is scripted: the hull follows the ground height and loses speed by
  ground friction. It does not tilt on the beach and does not use Havok
  collision, so the shore never pushes or damages the boat.
- In game (2026-12-26) the mod was enabled inside a running game, so the
  `boat_rowboat` tag was not loaded; F7 logged `tag boat_rowboat not found`.
  A full game restart after enabling is required. The first water check (fixed
  4.5 m ahead) also logged `no open water` at the shore; it now scans 3–30 m.
- Only one boat; the boat is not saved and does not survive a level change.
- The 60 original vehicle definitions are copied unchanged into the mod file.
  If a future game update changes `spawn_vehicle_defs.bin`, rebuild the mod
  with `tools/make_rowboat_mod.py`.
- Steam build only. Store build has no addresses in the plugin.

## Validation and logging

On load the plugin logs `Rowboat ready (Steam 17040772)` (or
`Rowboat: game address check failed ...; plugin idle`). Then:

```text
Rowboat: ON - F7 spawn boat, F board/leave, W/S move, A/D steer, Shift faster
Rowboat: spawn result spawnId=XXXXXXXX obj=0x... ctrl=0x... rigid=0x... called=1
Rowboat: spawned (press F near it to board) at=(x, 1024.0, z) yaw=0.00 speed=0.00
Rowboat: boarded at=... yaw=... speed=0.00
Rowboat: left at=... yaw=... speed=0.00
Rowboat: boat already exists (press F near it to board) at=...
Rowboat: no open water within 30 m in front of the player (face the water and press F7)
Rowboat: tag boat_rowboat not found (parse=0). Enable the Rowboat mod in F8, then fully restart the game (spawn definitions load at start).
```

If the tag line appears, the game was started before the mod was enabled:
quit the game fully and start it again.

## Test checklist

1. Enable the mod in F8, check that `dropzone\settings\spawn_defs\spawn_vehicle_defs.bin`
   and `dropzone\editor\entities\vehicles\02_sea\boat_rowboat\boat_rowboat.epe`
   exist, then restart the game.
2. Check the log for `Plugins: loaded rowboat` and `Rowboat ready`.
3. Stand at the shore, look at open water and press F7. The log must show the
   spawn result with `rigid=` non-null. The boat must be visible on the water.
   If the log says `tag boat_rowboat not found`, the game was not restarted.
4. Press F near the boat. The player must stay on the boat. Drive with W/A/S/D
   and Shift; the boat must move on the water and turn in the right direction.
   Drive at a low beach: the boat must slide up a little and stop. Drive at a
   rock or steep shore: the boat must stop at once.
5. Press F to leave; the player must stand in the water next to the boat.
   Press F7 again: the log must say the boat already exists.
6. Change level or restart: the boat must be gone and F7 must spawn a new one.

## Build

```bash
cd ModDev
python tools/make_rowboat_mod.py --no-deploy
cmake --build apps/gz-mod-loader/build --config Release --target gzmod_boat
```

The POST_BUILD step copies `gz_boat.dll` to `ModDev\mods\rowboat\bin`.
Do not overwrite the DLL while the game is running.
