# Scope lens second scene pass — approach notes (2026-12-24)

Goal: render a second, low-resolution world scene pass (zoomed view) into a
texture, and sample that texture in the scope lens material (`1010_window`) at
`t60` on the real lens meshes (`scope_lens_rear_01`,
`scope_revolver_01_lensfront`, both `LensOcclusion = 1`, render block `Window`).
The wide view stays on screen and does not alternate FOV, so there is no
flicker.

These notes are research only. None of the approaches is implemented or tested
in game yet.

## What the engine already has

The engine (`GenerationZero_F.exe`, build 17040772) has a built-in secondary
view pass:

- `CSceneCapturePass` vtable `0x141b92390`. The graphics engine constructor
  allocates `0xaf0` bytes for it at `0x1401b5a30` (vtable store at
  `0x1401b5a6c`) and keeps it as a normal render pass.
- Methods on its vtable: `0x1401ac400` (per-frame setup, reads game config and
  copies render targets at `pass+0xab0` / `pass+0xab8`), `0x1401b9870`
  (execute/collect), `0x1401a4430` (capture render), `0x14186af0` (destroy).
- `0x1401b1db0` (resource setup) gets the pass shader `SceneCapturePostProcess`
  (`pass+0xa10`) and creates the SRV `ScreenSpaceTex` (`pass+0xa00`). The pass
  also holds targets `SSReflectionErosion_3x3` and `SSReflectionDilation_3x3`.
- `0x1401a6c80` records a command named `RP_DOWNSAMPLE_SCENE_CAPTURE` on the
  render context (`context+0x2c0`). Pass name `SCENE_CAPTURE` is in the pass
  name table at `0x1401b044b`.
- `CRenderBlockSceneCapture` vtable `0x141b8d258`. Created in engine init at
  `0x1401b2365` (`engine+0xac0`), method `[vtable+0x70]` is called with
  `[0x14299d248]+0x1c90` as the name object.
- Engine singleton globals: `0x14299d248` (engine object), `0x14299d250`.
- Known frame hooks: flip hook `0x141784320` (device context + swap chain);
  render submit wrapper `0x14011eb70`, called at `0x1407745bc` in a frame render
  loop; camera matrix push `0x140127d90` with callers `0x140622c0f` and
  `0x14063b472`; FOV output hook already in `gz_fov.cpp`.
- Shader register `t60` is free for an SRV; game shaders use at most `t49`.

Probe tool: `ModDev/labs/scene_capture_probe.py` (run from the game root with
Python 3).

## Probe run result (2026-12-24, loader 0.9.142, game run by user)

All four probe hooks installed cleanly (`hook ready`, no prologue mismatch).
Log facts from `ModDev/logs/mod-loader.log`:

- The real `CSceneCapturePass` object is `pass=...8EE90800` (setup hook only
  fires for this class). The earlier `pass=...8EE82800` lines are other
  render passes that share the base `exec`/`render` methods.
- `0x1401b9870` and `0x1401a4430` are base `CRenderPass` methods, shared by
  several passes. The counts include all passes, so they do not prove that the
  scene capture pass itself ran.
- Unique scene capture evidence: `setup` (`0x1401ac400`) and `downsample cmd`
  (`0x1401a6c80`) counts are equal and grow all the time (`down=setup`, about
  100 per second), not only while aiming. The pass runs during normal play.
- Scoped pass fields: `flags90=0x5A88`, `cfgA=1`, `cfgB=1`; `srv` at
  `pass+0xa00` is a valid pointer, `shader` at `pass+0xa10` is valid, `rtA`
  (`pass+0xab0`), `rtB` (`pass+0xab8`) and `a40` are valid.
- The SRV at `pass+0xa00` is an engine RHI resource handle, not a raw
  `ID3D11ShaderResourceView`. The probe SRV desc read failed (`0x1417a7a30`
  creates an engine handle with name suffix `.vb`, not a D3D view).
- `CRenderBlockSceneCapture` object exists at `engine+0xac0`, but there is no
  evidence that any material uses it.

Conclusion: Approach 1 has a running engine pass to take the view from, but
the next step is to resolve `pass+0xa00` to a D3D11 texture/SRV (or hook the
pass render target during `0x1401ac400`/`0x1401a4430`), then bind it at
`t60`. Approach 5 (material render block) is still unproven. No zoom code was
built in 0.9.142; the user saw normal scope behaviour because the build only
logs.

## Prototype status (loader 0.9.142)

A logging probe is now in the loader (`src/gz_scope_probe.cpp`). It does not
change game behaviour. It hooks the scene capture pass functions and the
downsample command and writes `ScopeProbe:` lines to the loader log (`ModDev/logs/mod-loader.log`):

- `ScopeProbe: <name> hook ready at <addr>` or `prologue mismatch` for each
  of the four hooks (`pass_setup`, `pass_exec`, `pass_render`,
  `downsample_cmd`).
- `ScopeProbe: setup call #n scoped=x pass=...` and `ScopeProbe: setup ...`
  with pass fields and the SRV size/format at `pass+0xa00`.
- `ScopeProbe: exec call #n scoped=x` (pass execute), `capture render #n`,
  `downsample cmd #n`.
- `ScopeProbe: status scoped=x ... setup=N exec=N execScoped=N render=N down=N`
  on the first scoped frame and every 2 s while scoped, plus
  `ScopeProbe: engine=... captureBlock=...`.

Decision rule after one test run:

- If `exec` / `render` counts grow while `scoped=1`: the engine scene capture
  pass runs during scoped aim. Use Approach 1: bind the SRV at `pass+0xa00`
  at `t60` in the lens shader and make the capture camera zoom.
- If the counts stay 0 while scoped: force the pass on (set the pass enable
  flag or call setup/execute) or use Approach 5 (render block) if the
  render block object is active; else use Approach 2 (second world render).

Lens material render block test: the lens materials use `RenderBlockId`
`Window`. The engine also creates `CRenderBlockSceneCapture` at engine init
(`engine+0xac0`, vtable `0x141b8d258`), but its name is hard-coded in the
engine and no material in the unpacked game files uses a scene capture
render block. The probe logs the `captureBlock` pointer; a material-side
test needs the render block name/hash that the engine matches against
`RenderBlockId` (not found yet). Treat Approach 5 as not viable until that
name is known.

## Approach 1 — Reuse the engine's own `CSceneCapturePass` output (first pick)

Idea: the engine already renders a second camera view each time the scene
capture pass runs. Get its output SRV (`pass+0xa00`, named `ScreenSpaceTex`)
and bind it at `t60` for the lens mesh, so the lens shows the engine's scene
capture instead of the backbuffer crop. If needed, force the pass on while
aiming (hook setup `0x1401ac400` to keep the enable flag set) and force the
zoom FOV only while its execute function `0x1401b9870` / `0x1401a4430` runs.

- How to get the pass: hook `0x1401ac400` to capture `rcx` (the pass object),
  or scan the engine object for the vtable pointer `0x141b92390`. Its
  `this` pointer is stable for the whole process.
- How to get the texture: after resource setup, the SRV is at `pass+0xa00`.
  Check `GetDesc()` of `ID3D11ShaderResourceView` to confirm the size (may be
  screen sized; if so, do a cheap downsample or use it as is).
- Zoom control: the capture pass uses the game camera. While scoped, override
  `SelectedDegrees` so the game camera is at the zoom FOV only during the
  capture execute call. The wide screen pass is already done before or after
  that call, so the main screen is not affected.
- Main screen compatibility: the lens shader `1010_window` already samples
  `BackBufferTexture` at `t1` for refraction. Add a branch on
  `LensOcclusion` (or the lens material flag) to sample `t60` (scene capture)
  inside the lens area and keep the backbuffer sample for the lens glass
  effects. No FOV change on the main render, so no flicker.
- Risks: the pass may only run when a game feature asks for it (e.g. photo
  mode/CCTV type effects); it may render at a different camera or be skipped
  when off-screen. Then hook its execute gate to force it on, or set the engine
  config byte that `0x1401ac400` checks (`engine+0x1338` points to an object
  with `+0xbb1` flag).
- Effort: medium. Highest payoff because the view matrix, culling and command
  recording are all engine native.

## Approach 2 — Second world render via re-entering the frame render (zoom FOV, low-res RT)

Idea: after the main wide frame is rendered, call the engine's world render
submission again in the same frame, with the FOV hook forced to the zoom value
and all color render targets redirected to a small offscreen texture (e.g.
640x360). Then bind that texture at `t60` and let the lens sample it. Only run
while `FovIsScoped()` is true.

- Entry point candidates: the frame loop function containing `0x1407745bc`
  (which calls the submit wrapper `0x14011eb70`), or a captured pointer from a
  hook on `0x14011eb70` / `0x1407745bc`. Call it from the flip hook after the
  first submit, inside the same device context.
- RT redirection: hook `ID3D11DeviceContext::OMSetRenderTargets`,
  `OMSetRenderTargetsAndUnorderedAccessViews`, `ClearRenderTargetView` and
  `RSSetViewports` (vtable hooks on the context) and, only during the second
  call, swap the first color target for our texture and clear it. Keep the
  depth target so depth tests work. Restore state afterwards.
- FOV: `gz_fov.cpp` already owns the FOV override; use a thread-local
  "second pass" flag so only the second submit gets the zoom FOV, and keep the
  lens shader sampling our texture.
- Re-entrancy: the render function may update game state, submit command
  lists, or rely on per-frame arrays; guard against double-present and skip
  UI/post effects that should not run twice. Start by calling only the world
  pass chunk, not the whole frame function.
- Cost: one extra scene render per scoped frame. Mitigate by updating the
  lens texture at half rate or every few frames (Approach 6).
- Risks: high (engine state and command list lifetime), but it uses the exact
  same draw code, so visuals match the game.

## Approach 3 — Invert the passes: native zoom on screen, low-res wide pass outside the lens

Idea: do not lock the FOV while scoped. Let the base game render its normal
zoomed scope view to the screen every frame (one stable FOV, no flicker). The
lens already samples the backbuffer at `t1`, so the lens shows the native zoom
view. For the area outside the lens, draw the wide view from a second low-res
render at the wide FOV (same re-entry mechanism as Approach 2, or the scene
capture pass from Approach 1 with wide FOV).

- Pros: lens view uses the game's native zoom camera, weapon sway, animation
  and scope reticle logic; only the outside region needs a second pass.
- Cons: needs a fullscreen composite outside the lens; FOV handling differs
  from the current "FOV lock always wide" design.
- Effort: medium-high. Good plan B if Approach 1 cannot be activated.

## Approach 4 — Capture and replay the scene command list into a low-res RT

Idea: wrap the D3D11 context or intercept `ExecuteCommandLists` /
`ID3D11Device::CreateDeferredContext` during the world pass. Record the
draw calls and constant buffer updates that draw the world. Replay that list
into the low-res RT with the camera view-projection matrices replaced (the
camera matrix push function `0x140127d90` and the constant buffer hooks can
supply the original and the zoomed matrices). Skip UI, particles and
post-processing on replay.

- Pros: no engine function re-entry; crisp second view; works with any FOV.
- Cons: many D3D calls to track (render targets, input layouts, shaders,
  buffers, state), large implementation. Replay needs the same state block as
  the original draw. Best as fallback if engine re-entry proves unstable.
- Effort: high.

## Approach 5 — Use the engine `RenderBlockSceneCapture` for the lens material

Idea: the engine also has a render block object `CRenderBlockSceneCapture`
(created at `0x1401b2365`, stored at `engine+0xac0`). If this block is
registered by name or hash in the render block list, a mod that sets the scope
lens material `RenderBlockId` to that block could let the engine render the
capture natively into the lens material, with no loader render code.

- What to check: which name/hash `[0x14299d248]+0x1c90` refers to, whether it
  matches a material render block, and which shader/texture it uses. Look for
  a scene-capture render block in the render block registry next to `Window`.
- Pros: zero custom rendering code if it works; the material path is already
  moddable (`modelc` files can be patched).
- Cons: unknown whether the block is selectable by mods or hard-coded to a
  game feature; may not zoom or may need camera setup.
- Effort: low to test (inspect the name object and patch one material dump).

## Approach 6 — Low-rate cached second pass (variant for any approach above)

Idea: render the zoom pass every 2nd to 4th frame (or on a 10-15 Hz timer) and
keep the last result in a persistent texture. The main view is always wide, so
the screen never flickers; only the lens content updates at a lower rate.
Also lets the loader skip the extra pass when nothing changed (no scope aim).

- Combine with Approach 1, 2 or 3. Removes most of the frame-time cost.
- Risk: slight lens lag when turning fast. Acceptable for a scope view.

## Approach 7 — Depth-reprojected lens zoom (fallback, no second render)

Idea: keep one world render. In the `1010_window` shader, sample the scene
color and depth with a UV offset around the lens centre computed from the
depth difference (enlarged crop with depth-aware reprojection) and fill
disoccluded pixels from a cached lens texture from previous frames.

- Pros: no engine calls, no second pass, no flicker by construction.
- Cons: not a true second view. Missing content outside the wide FOV stays
  missing, parallax errors near geometry edges, ghosting from temporal fill.
  Only a fallback.

## Recommended order

1. Test Approach 5 quickly (one material patch, check block name).
2. Prototype Approach 1 (capture `CSceneCapturePass` instance, log when
   `0x1401ac400` / `0x1401b9870` run while scoped, inspect `pass+0xa00` SRV
   size, bind it at `t60` in the lens shader).
3. If the scene capture pass cannot be driven, build Approach 2 with Approach
   6 (half-rate) and the inverse variant Approach 3 as a fallback.
4. Keep Approach 7 only as a stopgap if none of the above works.

All runtime addresses are for build 17040772 (Steam). Re-check them after a
game update with `ModDev/labs/scene_capture_probe.py`.
