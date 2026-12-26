# Example Built-in Mods: FOV Unlock and Dynamic HUD

- **Status:** Built but not runtime-tested (written 2026-12-22)
- **Game build:** `17040772` (Steam)
- **Mod folders:** `ModDev\mods\fov_unlock` and `ModDev\mods\dynamic_hud`

These are built-in loader features, written as example mods for the GZ Mod
Loader. Both use `mod.json` with a `"builtin"` id and deploy no game files.

## FOV Unlock

`fov_unlock` locks the camera FOV to one chosen angle (60-140 degrees) at
all times, including jog, sprint, crouch, prone, iron sight, scope, third
person, and vehicle.

- MinHook detours the settings getter `0x140B58810` to record the game's
  real `GameFOV` setting (`edx == 0x38`) as the base for the viewmodel FOV.
  While the feature is on, it returns the F8 slider value for `GameFOV`.
- Three camera FOV result methods are detoured: `0x1405A7370` and
  `0x1405A7530` (world FOV and foreground/viewmodel FOV pair) and
  `0x14060E820` (single world FOV). After each original call, the world FOV
  output is replaced with the chosen FOV. The first-person foreground/viewmodel
  FOV is fixed at `42 * chosen / base` degrees, so the weapon view does not
  zoom on ADS.
- The camera update methods also get their output forced after the original call
  (`[arg3]` world FOV radians, `[arg3+4]` first-person foreground FOV), so a camera
  params reset cannot revert the FOV for a frame (loader 0.9.63).
- Three per-frame camera update methods are also detoured: `0x1405AC460`
  (first person), `0x140619940` (third person) and `0x1405ADC20` (vehicle).
  The hooks write the chosen FOV into the camera state field before the original
  update runs and keep that value in place while enabled (re-applied every
  frame). The saved base values are restored only when the mod is turned off.
  This makes the F8 slider change the visible FOV on the next frame, removes the
  state jump, and stops other camera paths from briefly reading the default FOV.
- The FOV lock eases every FOV change with a time-based filter (**FOV
  transition s** in F8, 0.00-0.50, default 0.12; 0 = instant). All override
  points write the eased value, so slider moves and state changes do not snap.
- The FOV is constant in every state. Camera states whose
  `UseGameSettingsWorldFov` flag is set get their `WorldFOV` offset field set
  to 0, so jog, sprint, crouch and prone offsets cannot change the FOV. The
  fixed ADS/scope FOV (45/40 degrees) still cannot lower the world FOV; the
  scope lens shader is unchanged.
- The camera manager commit detour (`CamMgrCommitDetour` in
  `gz_vehicle_fpv.cpp`) calls `FovOnCameraCommit(camMgr)` before the game
  commit. It writes the chosen world FOV (radians) into `camMgr+0x5F0`, which
  the commit sends to the renderer. This is the last FOV write before the
  render, so camera manager transitions and clamps cannot snap or reset it
  (loader 0.9.215).
- The renderer FOV setter `0x1400AB730` is also detoured (loader 0.9.217).
  This function sets the renderer FOV fields `+0x588` and `+0x58C`. The camera
  manager commit calls it, and a second camera path (`0x140CE4A72`) also calls
  it. While FOV Unlock is ON, the hook replaces the incoming FOV with the
  eased chosen FOV (radians), so every path that sends a FOV to the renderer
  uses the chosen constant value.
- All other setting indexes call the original getter.

How to use:

1. Start the game with the loader DLL installed.
2. Press **F8**.
3. Tick **FOV Unlock (Example)** in the mod list.
4. Move the **FOV degrees** slider in the same window.
5. Adjust **FOV transition s** to set how slowly the FOV eases (0 = instant).
6. Untick the mod to restore the game setting.

## Scope lens view (removed)

The old scope lens effect and the alternating FOV split are removed. The split
changed the world FOV every other frame and made the game flicker while aiming.
The `shader_tuner` FXAA pass no longer touches the scope, and the F8 menu has no
scope lens sliders. The FOV lock now holds one steady FOV while aiming.

A new scope lens view will use the scope lens mesh material (shader
`1010_window`, materials `scope_lens_rear_01` and `scope_revolver_01_lensfront`)
with a separate low-resolution world render to a texture. That work is in
research (see the notes in the changelog).

## Dynamic HUD

`dynamic_hud` hides HUD elements while their game values are not changing.

- MinHook detours the two HUD property setters `0x1415D7410` and
  `0x1415FC670` to read property names and their value structs.
- Each property keeps one value signature per setter (`A` / `B`), because the
  game writes some properties from both setters with different value types
  (for example `m_PlayerName` alternates type 0 and type 6). `ComputeSig` masks
  the GFxValue flag bits from the type (low 5 bits) and hashes only the type
  for strings, arrays and objects (loader 0.9.68).
- When a mapped HUD value changes, the matching element timer is reset.
- Elements stay visible for the timeout (F8 slider, 0.5-8 s, default 1.5 s),
  then their Scaleform clip `visible` is set to false and `alpha` to 0. After
  each set, the loader reads both values back with `MovieRoot` slot `+0x190`
  (`0x1415DD0C0`) and logs the read values and any `MISMATCH`.
- While all mapped elements are idle, the whole HUD is hidden by setting the
  `MCI_HudParent` movie clip `visible` to false and `alpha` to 0 on the HUD
  roots, and shown again when an element becomes active. This only runs while
  the game's `hud` UI state is 1 (gameplay). The loader does not change the
  `hud` UI state (`0x97B511F1`): the game shows the Windows cursor when that
  state is 0, so clearing it showed the cursor over gameplay (loader 0.9.70).
  The `pause_menu_group` state (`0x4077B90F`) is still read for logs. Hidden
  clip flags and the root hide are re-applied every 100 ms.
- The loader logs every candidate HUD movie root with its context, setter,
  pointer and current UI states, then probes each root for `MCI_HudParent` and
  health clip values. UI state changes (`hud`, `pause_menu_group`) are logged
  at each transition.
- The HUD `MovieRoot` is captured from the setter context:
  `[[ctx+8]+0x18]` is `GFx::AS3::MovieRoot*`. The pointer at `[MovieRoot+0x50]`
  is a VM sub-object and must not be used as the movie root.
- `SetVariable(path + ".alpha", GFxValue number)` is called through
  `MovieRoot` vtable slot `+0x188` (`0x1415FF360`). The path must use a root
  prefix (`_root.`, `root.`, `_level0.` or `stage.`); the loader tries these
  prefixes in order and keeps the first that works (`Dynamic HUD: path prefix
  works: "..."`). A plain path is resolved from the VM global object and fails
  to find `MCI_HudParent`.
- The loader keeps up to 64 HUD movie root candidates and re-probes them every
  2 s. Clip flags are applied to every root that exposes `MCI_HudParent`. The
  first working root is locked (`Dynamic HUD: HUD movie root locked`); if it
  stops accepting sets, the lock moves to a working root.
- A `CHUDUI` destructor detour (`0x140C16C20`) clears the cached and locked
  movie roots; the lock also clears on OFF and ON.
- All 26 clip paths are under `MCI_HudParent` in the main HUD GFx file
  (`00000000ddd7f9d7.gfx`); the lock-on path is `MCI_FieldC.CI_TargetLockOn`
  (the earlier `MCI_TargetLockOn` name did not exist).
- The pause menu hides the HUD by setting the `hud` UI visibility state to 0;
  Dynamic HUD uses this same state for its all-idle root hide and does not
  change the pause menu.

Mapped properties include health, stamina, stance, equipment, compass,
mission/tutorial, stealth, encumbrance, interact prompt, crosshair/reticle,
charge, heat, vehicle, vision/gasmask, POI, player names, meta progression,
rival, damage over time, damage direction, lock-on, and heart rate.

How to use:

1. Press **F8** and tick **Dynamic HUD (Example)**.
2. Wait for HUD values to change; each element fades back in for the timeout.
3. Adjust **Dynamic HUD timeout s** if needed.
4. Untick the mod to restore all managed clips to alpha 1.

## Lean and Freelook

`lean` rolls the first-person camera and HUD viewmodel left or right while a
key is held, and gives freelook while the freelook key is held. Default keys:
**Q** (lean left), **E** (lean right) and **Alt** (freelook).

- Freelook turns the rendered world camera with the mouse while the key is
  held: `WM_INPUT` raw mouse movement goes into `g_freeYaw` / `g_freePitch`
  (negative sign: mouse right turns right, mouse down looks down; 0.0025 rad
  per count, limits 120 degrees yaw and 60 degrees pitch) and the
  message is swallowed so the game does not turn the character. Freelook is
  only active when the `hud` UI state is 1 and `pause_menu_group` is 0
  (`DynamicHudInGameplay`). On release the offset eases back to center.
- Freelook rotates the world camera matrix in the renderer camera hook
  (`0x140127D90`) with `ApplyYawPitch`; the game camera object and player aim
  are not changed.

- The first-person camera update detour (`0x1405AC460`, already hooked for FOV)
  calls `LeanApplyFirstPersonCamera(self, arg4)` after the original call.
- The camera update writes the final view matrix to `self+0x88` and
  `arg4+0x140` (row-major; rows 0..2 are right, up, forward; floats 12..14 are
  the position). Lean rolls rows 0 and 1 around the forward axis (max 14 degrees)
  and moves the position up to 0.35 m along the right axis.
- The original also sends the matrix to the camera manager via `0x1406266D0`
  with the property hash at `self+0xC8`. Lean sends the leaned matrix again so
  the game camera manager uses it.
- The lean amount is smoothed every frame from the key state
  (`GetAsyncKeyState`), so keyboard keys and mouse buttons work.
- In the F8 menu, click **Lean left key**, **Lean right key** or
  **Freelook key**, then press a keyboard key or mouse button. Esc cancels;
  F6/F8/F9 are reserved hotkeys. Bindings are saved in `ModDev\state\lean.txt`.
- The world camera matrix goes to the renderer through `0x140127D90`
  (`mov rcx,[rcx+0x5c8]; jmp 0x1400AB750`, MinHook detour). Lean passes a rolled
  copy of this camera view matrix, so the rendered world camera rolls too.
- The camera object matrix roll (`self+0x88` / `arg4+0x140`) rolls the HUD
  viewmodel only; both rolls use the same lean amount.

## Limits

- Steam build `17040772` only; both features check their target bytes first
  and log if an address does not match.
- Dynamic HUD relies on HUD clip instance names and paths extracted from the
  HUD GFx file; the see-through behavior is not verified in a running game yet.
  Check `ModDev\logs\mod-loader.log` for `Dynamic HUD ready`,
  `Dynamic HUD: path prefix works`, `Dynamic HUD: HUD movie root locked`,
  `Dynamic HUD: candidate root`, `Dynamic HUD: probe root`,
  `Dynamic HUD: UI state hud=`, `Dynamic HUD: state activeMask=`,
  `Dynamic HUD: clip ... root=`, `Dynamic HUD: verify hidden root=`,
  `Dynamic HUD: HUD hidden via UI state`, `Dynamic HUD: HUD shown via UI state`,
  `FOV unlock camera update hooks on`,
  `FOV camera update lock first-person: ...`, and `FOV unlock ready`.
- The alpha-only approach avoids overriding the game's own `visible` logic,
  but a HUD script that animates the same parent clip's alpha directly could
  still conflict. Test each HUD element in play and report any element that
  stays hidden or stays visible.
