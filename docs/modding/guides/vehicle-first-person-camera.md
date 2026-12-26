# Built-in Mod: Vehicle First-Person Camera

- **Status:** Active (written 2026-12-24)
- **Game build:** `17040772` (Steam)
- **Built-in id:** `vehicle_fpv`
- **Mod folder:** `ModDev/mods/vehicle_fpv/mod.json`

## What it does

Generation Zero already has a first-person vehicle camera: the camera object
`VehicleDriving` in `local_player_character.epe`, with the
`FirstPersonVehicleCameraModifier` update `0x1405ADC20`. Bikes and vehicles
start in a third-person chase camera. The game's own `VEHICLE_CAM` action
(default key `C`) switches to the first-person vehicle camera and stores the
choice in the saved player profile field `VehiclePreferedCameraThirdPerson`.

This mod makes the camera stay in first person while it is enabled. If the game
is using a third-person vehicle camera, the mod sends the `VEHICLE_CAM` key
once. The game then uses its own first-person vehicle camera, so there is no
custom camera matrix and no game file or archive change.

## How it works

1. The game uses three third-person vehicle camera objects:
   `SharedThirdPersonBikeCamera`, `SharedThirdPersonVehicleCamera` and the
   truck camera `SharedThirdPersonCamera`. Their input modifiers use
   `ChaseCameraModifierParams` (`tp_bike_chase_camera.ctunec`,
   `tp_atv_chase_camera.ctunec`, `tp_truck_chase_camera.ctunec`).
   These modifiers are C++ class `CChaseCameraModifier` (Steam vtable
   `0x141BE21C8`); the per-frame update is `0x1405ABB90`.
2. The loader hooks `0x1405ABB90` (prologue checked at load:
   `48 8B C4 4C 89 40 18 48 89 50 10 55 56 57 41 54 41 55 41 56 41 57`).
   Each call means the player is in a vehicle third-person camera.
3. While the mod is on and the game window is in front, the detour sends one
   `C` key press with `SendInput`. A 1500 ms cooldown stops double presses
   while the game blends cameras. A gap of 800 ms or more between chase camera
   calls resets the cooldown, so the next vehicle entry or manual switch to
   third person switches back at once.
4. The vehicle first-person camera update `0x1405ADC20` is already detoured
   in `gz_fov.cpp`; the mod uses it only to log that the first-person vehicle
   camera is active. The chase camera update stops being called after the
   switch, so no more keys are sent.

## Use

- Enable **Vehicle First-Person Camera** in the F8 mod menu (or in the desktop
  Mod Manager). The state is the `enabled` flag in `ModDev/state/mods.json`.
- Enter a bike or vehicle. The camera switches to first person.
- Untick the mod in F8 to allow the third-person camera again.
- The F8 menu shows the feature state in the built-in feature settings block.

## Log lines (`ModDev/logs/loader.log`)

- `Vehicle first-person camera hook on`
- `Vehicle First-Person Camera ON` / `OFF`
- `Vehicle first-person camera: chase camera seen, sent VEHICLE_CAM key (default C)`
- `Vehicle first-person camera: first-person vehicle camera active`
- `Vehicle first-person camera hook disabled: address check failed` if the
  prologue does not match (game update).

## Camera override gate (loader 0.9.87)

The render camera override in `gz_lean.cpp` calls
`VehicleFpvApplyRenderMatrix` every frame. It now acts only when the game HUD
property `m_PlayerIsInVehicle` is 1. The HUD setter detours record this value
always (`DynamicHudPlayerInVehicle()` in `gz_dynamic_hud.cpp`), also when
Dynamic HUD itself is off. The old distance check (camera 1.25-25 m from the
rider eye) stays as a second gate.

Reason: 0.9.86 logs showed the override firing on foot at `dist=1.26..5.23`
after the player left a bike, because the on-foot camera can sit 1.2 m or more
from the computed eye. That moved the rendered camera every frame and made the
view jump and stick. With the vehicle gate the override is off on foot.

If the log never shows the vehicle gate working after entry, check the line
`Dynamic HUD: prop changed m_PlayerIsInVehicle ...` in the log.

## Smooth riding camera (loader 0.9.88)

The override blends its camera offset with an exponential ease (rate 14/s,
about 0.2 s) instead of applying it in one frame. The rider eye point is
low-pass filtered (rate 30/s) so bike bob, jumps or a single bad frame do not
move the view sharply. A jump of more than 8 m in one frame (respawn or
teleport) restarts the filter at the new point. When the override turns off
(leaving the vehicle, the game using its own first-person vehicle camera, or
the distance gate closing) the last offset fades to zero, so the view eases
back to the game camera. A 0.5 m hysteresis on the 1.25 m minimum distance
stops the blend from flickering near the threshold.

The debug line shows the current `blend` value (0.00 to 1.00).

## Steady riding gate (loader 0.9.89)

The render override gate now uses `CChaseCameraModifier::Update`
(`0x1405ABB90`, prologue checked at load) as the main signal. That update runs
once per frame while the player is in a vehicle third-person chase camera.
The detour only records the time of the last call (atomic). The override acts
while that time is fresh (120 ms). The HUD property `m_PlayerIsInVehicle` is
only the fallback when the hook is not available, held for 120 ms against
short blips.

Reason: the 0.9.88 log shows the HUD gate blipping during a ride (blend fell
to 0.22 and rose again). Each close showed the game chase camera; each open
snapped back to the rider eye. With the per-frame chase camera signal the
gate stays on for the whole ride.

Log lines to check: `Vehicle FPV: chase camera hook on`,
`Vehicle FPV: chase camera update seen`, and `Vehicle FPV gate: ON/OFF`.
The gate line shows `chase=`, `chaseAge=`, `hud=`, `dist=` and `blend=`.

## Private first-person input state (loader 0.9.113)

The first-person camera update (0x1405AC460) takes a camera input state in
`arg2` (about 0x74 bytes: camera base 4x4 at +0x00, position offset at +0x40,
look orientation at +0x4c). On foot the game fills it for the first-person
camera; while riding it holds the bike camera data. Since 0.9.113 the on-foot
state is copied on foot, and the riding call runs on a private copy: base 4x4 =
local player transform, offset = on-foot value, look = bike camera look (mouse).
The update no longer writes the bike camera's shared state. The matrix read
from the camera object (+0x88) is relative to the camera base, so the commit
hook multiplies it with the local player transform (world = local * player).

### Input state fields (0x1405AC460 disassembly)

- `arg2` +0x00..0x3f: camera base 4x4. +0x40..0x48: local position offset in
  base space (height). +0x4c/+0x50/+0x54: look yaw/pitch/roll. The update
  writes +0x44 (collision pull-in) and +0x4c.. (clamped angles) back.
- The output matrix (camera +0x88) row 3 = `base 3x3 * offset` + a term from
  the orientation struct, so height depends on the base matrix and the offset.
- Orientation may come from the state +0x4c or, when the modifier flag
  [modifier+0x10]->[+0xcc] is 0, from the camera frame context (arg4) +0x4c..
  plus the base forward yaw. While riding arg4 is the bike camera frame.
- Since 0.9.115 the riding path overwrites row 3 of the computed matrix with
  the on-foot camera row 3 (the character head position, about 1.60 m).

## Camera manager commit (loader 0.9.111)

0.9.93 did not change the view: its 0x1406266D0 setter hook never replaced a
matrix (the log has no `camera matrix replaced` line). The chase modifier
does not push a matrix at all; the camera manager keeps the final world view
matrix at `camMgr+0x530` and commits it once per frame in 0x14063B0D0 (engine
render callback 0x14084BA30), which copies it to the renderer (0x140127D90) and
to the property store (0xffb4b4b2).

`gz_vehicle_fpv.cpp` now hooks the commit function. While the mod is on and the
chase camera update ran within 150 ms, the first-person matrix from this frame
is copied into `camMgr+0x530` before the commit. The renderer camera matrix hook
(0x140127D90) is not used by this feature.

Log lines to check: `camera manager commit hook on`, `using the game's normal
first-person camera while riding`, and `view matrix set to first-person (cam X
Y Z, third-person was X Y Z)` (5 times per ride).

## Camera manager matrix replacement (loader 0.9.93)

The 0.9.92 test log shows the on-foot first-person camera ran while riding with
no fault, but the view stayed third person. The bike camera object has more
modifiers after the chase modifier (`ThirdPersonBikeFraming`,
`ThirdPersonBikeAngleLimits`, `ThirdPersonBikeCameraCollision`, ...). They run
after `ChaseCamUpdateDetour` and send their own third-person matrix to the camera
manager, so the first-person push was overwritten in the same frame.

`gz_vehicle_fpv.cpp` now also hooks the camera manager property setter
(`0x1406266D0`). While the mod is on and the chase camera update ran within
150 ms, every 4x4 (`size == 0x40`) matrix sent to the camera manager is replaced
with the first-person matrix computed in this frame. The push from the
first-person camera object itself is skipped (it is already the same matrix).
The game camera manager therefore keeps the first-person matrix whatever bike
modifier sends last. The renderer camera matrix is still not changed.

Log lines to check: `camera manager setter hook on`,
`using the game's normal first-person camera while riding`, and
`camera matrix replaced with the first-person matrix` (once per ride).

## Normal first-person camera while riding (loader 0.9.92)

The 0.9.91 log shows the game ignored the synthetic `VEHICLE_CAM` key: 44
attempts (`scancode SendInput` and window key messages) ran from 22:41:14 to
22:42:18 and the game never switched to its first-person vehicle camera. The
key-send code is removed.

The mod now makes the game render its **normal first-person camera** while
riding:

1. `gz_fov.cpp` hooks the on-foot first-person camera update
   (`CFirstPersonCameraModifier::Update`, `0x1405AC460`) and remembers the
   camera object it is called with (`FovFirstPersonCameraAvailable()`). The
   player must have been on foot once since the game started.
2. `gz_vehicle_fpv.cpp` hooks the chase camera update (`0x1405ABB90`). While
   the mod is on, the detour runs the normal chase update, then calls the
   on-foot first-person camera update (`FovRunFirstPersonCamera`) with the same
   camera frame context of the chase call (`arg2` camera input state, `arg3`
   FOV out, `arg4` render out). That update reads the local player pose and aim
   itself, so it computes the standard first-person view at the rider head with
   mouse look. The call is guarded with SEH; a fault disables the feature and
   logs `first-person camera call faulted (feature off)`.
3. The first-person matrix (`camera object + 0x88`) is sent to the game camera
   manager with `LeanPushCameraMatrix(activeCameraObj, matrix)` under the chase
   camera object's property hash (`0x1406266D0`), the same push the active
   camera update does. The game camera manager renders this matrix. The
   renderer camera matrix (`gz_lean.cpp` render hook) is not changed by this
   feature.

## Render override removed (loader 0.9.91)

The render camera matrix override was removed (0.9.85-0.90). Logs showed it
fought the game camera: it flipped on and off near the chase camera distance
and trailed the rider. `gz_lean.cpp` no longer calls it.

The mod now only switches the game to its own first-person vehicle camera:

1. Hook `CChaseCameraModifier::Update` (`0x1405ABB90`) as in 0.9.82. A call
   means the vehicle third-person chase camera is active.
2. In `VehicleFpvOnFrame`, while the mod is on, the F8 menu is closed, the
   game window is in front and the chase camera was seen within 150 ms, send
   the `VEHICLE_CAM` action (default key C):
   - attempts 1, 3, ... use `SendInput` with `KEYEVENTF_SCANCODE` (hardware
     scan code);
   - attempts 2, 4, ... post `WM_KEYDOWN`/`WM_KEYUP` `C` to the game window.
   Retry every 1500 ms while the chase camera still updates. A gap of 800 ms
   with no chase update (new vehicle entry or manual switch) resets the
   cooldown.
3. The game switches to its own first-person vehicle camera (`0x1405ADC20`,
   detoured in `gz_fov.cpp`). `FovVehicleCameraActive()` reports that state;
   the chase camera update stops, so no more keys are sent.

The 0.9.82 log shows the old virtual-key-only key press did not switch the
camera (`sent VEHICLE_CAM key` repeated with no vehicle camera update).

Log lines: `Vehicle first-person camera: chase camera hook on`,
`chase camera update seen`, `sent VEHICLE_CAM key C (scancode SendInput|window
key message, attempt N, sent|failed)`, `native first-person vehicle camera
active` and `... off`.

## No distance gate, no eye filter (loader 0.9.90; override removed in 0.9.91)

The 0.9.89 log shows the game camera from 4.27 m down to 0.71 m from the
rider eye while riding. That is at the old 0.75 m gate limit, so the gate
flipped ON and OFF each frame and the view popped. The eye low-pass filter
also added a lag that grows with speed.

The distance gate is removed. While in a vehicle the rendered camera position
is the rider eye (player transform + 1.59 m up, 0.06 m forward) every frame,
with no filter. The blend runs only on vehicle enter and exit. Rotation still
comes from the game chase camera (mouse look).

## Limits and things to check in game

- **Not yet checked in game.** The hook, prologue check and DLL build were
  verified offline only.
- The sent key is the default `VEHICLE_CAM` binding `C`
  (`settings/keymap_keyboard_justedit.bin`). If `VEHICLE_CAM` is rebound in
  the game settings, the mod cannot trigger the toggle.
- The input is sent with `SendInput`; if the game ignores synthetic keyboard
  input, the log shows repeated `chase camera seen, sent VEHICLE_CAM key`
  lines without a following `first-person vehicle camera active` line.
- Single-player/offline only. No save file is edited; the game itself saves
  the camera preference when it handles the key.

## Camera position while riding (loader 0.9.117)

The first-person camera base is the rider world transform:
`CCharacter::m_worldMatrix` at `+0x3AA8` (net manager `+0x68` -> network player
`+0x150` -> character), with the CPlayer transform as fallback. While riding
the CPlayer transform stays at the mount point; the character world matrix
follows the bike. The on-foot head offset (camera row 3, about `0 1.61 0`) is
added to that base, so the camera sits at the rider head over the handlebars.
Log line once per ride: `rider transform character ok X Y Z, player ok X Y Z`.

## Rider body hidden while riding (loader 0.9.118)

The one-foot character matrix and the CPlayer transform are the same while
riding (log 12:38:54: `character 3566.39 1043.19 2325.26, player 3566.43
1043.19 2325.25`); the camera at that point is at the bike and looks over its
handlebars. The third-person character body was rendered around the camera and
blocked the view. While the riding first-person camera runs, the mod calls
`CCharacter::SetVisible(char, false)` (`0x14062D7C0`, character = network
manager `+0x68` -> network player `+0x150`). When the chase camera stops or
the mod is turned off, `SetVisible(char, true)` shows the body again.

## Bike world matrix as camera base (loader 0.9.123)

The chase camera target is the rider (`[ctx+0x118]` vtable +0xd8 matrix times
`[holder+0x40]` = CCharacter+8, vtable +0x100). That is the character point,
about 4.5 m behind the bike, so the first-person view sat behind the bike.

The game's own `FirstPersonVehicleCameraModifier` gets the bike from the local
player: `0x1405FD040` = `[0x142ADEA38]` network manager `+0x68` -> network
player `+0x140` (CPlayer+0x10) -> `[CPlayer+0x68]` = CVehicle. The CVehicle
4x4 world matrix is at `CVehicle+0x3F8` (getter vtable slot 191 `0x140D1EC60`,
setter slot 192 `0x140D3B170`). Vehicle vtables: CVehicle `0x141CFFB00`,
CLandVehicle `0x141D01E90`, CMotorBike `0x141D03010`.

`FovReadVehicleMatrix` in `gz_fov.cpp` reads that matrix and checks the vtable.
`FovReadRiderTransform` uses it first, then the character matrix, then the
CPlayer transform. While riding, the log shows one line:

`Vehicle first-person camera: base bike ok X Y Z, character X Y Z, player X Y Z`

## Local vehicle lookup (loader 0.9.124)

The game's own `FirstPersonVehicleCameraModifier` does not read the bike
transform: `0x1405FD040` returns the local CCharacter (`CCharacter+0x3C28` =
CPlayer), the same point as the chase target. The vehicle pointer is not in the
camera code paths.

While riding, `FovReadVehicleMatrix` finds the local bike by scanning private
readable memory around the local character (about +/- 512 MB, at most 512 MB)
for an object whose first word is a known vehicle vtable (CVehicle
`0x141CFFB00`, CLandVehicle `0x141D01E90`, CMotorBike `0x141D03010`) and whose
4x4 world matrix at `+0x3F8` is closest to the character (within 80 m). The
address is cached and checked each frame; a failed scan retries at most every
2 s. The riding camera base and the last-frame override both use that matrix.

## Incremental vehicle scan (loader 0.9.126)

The first whole-memory scan ran inside the chase camera update and made the
frame take longer than the 150 ms chase-active window, so the commit hook
skipped the first-person matrix and the view stayed third person. The scan is
now incremental (2 MB per call). The vehicle matrix reader also accepts
column-major matrices. The commit hook is the last write before the game copies
`camMgr+0x530` to the renderer; the bike third-person modifiers compute the
game view before it and are replaced at that point.

## Short spring arm (loader 0.9.127)

The chase camera update (0x1405ABB90) adds its smoothed spring arm
(`self+0x40`, spring helper 0x140589140) to the camera state arm vector
`a2+0x58..0x60` (call 0x140393FA0, z at `a2+0x60`). The camera sits `arm`
metres behind the framing pivot `a2+0x40..0x48` (0.55 up, 0.25 forward).
The detour sets `a2+0x60` to 0.05 and the pivot height to 1.45 after the
original update. `CChaseCameraModifier::Update` params (`[self+0x10]` -> ptr)
fields: +0xb4/+0xb8 mouse smoothing, +0xbc ground height, +0xc0 min arm,
+0xc4 max arm, +0xc8 use flag, +0xcc and +0xdc spring configs.
The commit override in `camMgr+0x530` did not affect the rendered view and is
left inert.

## Camera slightly forward (loader 0.9.131)

The arm value is now -0.15 instead of 0.05. A negative arm puts the camera
0.20 m forward of the pivot (over the handlebars), so the handlebars are
closer to the bottom of the view. Pivot height stays 1.45. Tune `kArmShort`
in `gz_vehicle_fpv.cpp` to move the camera more or less forward.
