# Editing shaders (HLSL → DXBC → shader bundle mod)

- **Status:** Active (tool tested on build `17040772`; in-game load of an edited bundle from `dropzone` verified 2026-12-22)
- **Date:** 2026-12-21
- **Game build ID(s):** `17040772`

Generation Zero's `Shaders_F.shader_bundle` contains **compiled DirectX shaders (DXBC)**. The game
is a DirectX 11 game and cannot load GLSL. The editable source form is HLSL; the tool converts
HLSL to DXBC with Microsoft `fxc` and rebuilds the bundle.

Tool: `ModDev\tools\shader_bundle.py` (run with any Python 3.10+).

## 1. List the shaders

```bash
cd ModDev
python tools\shader_bundle.py list ..\Shaders_F.shader_bundle --filter terrain
```

`--json` gives full data. Stages: `vs` (vertex), `ps` (pixel/fragment), `cs` (compute), `gs`
(geometry), `hs` (hull), `ds` (domain). There are 1,494 shaders on build `17040772`.

## 2. Extract and decompile

```bash
python tools\shader_bundle.py extract ..\Shaders_F.shader_bundle extracted\shader_work
```

- All shaders are written to `extracted\shader_work\<Stage>\<index>_<name>.dxbc`.
- Each one is decompiled to `<...>.hlsl`; the pristine copy is `<...>.hlsl.orig`.
- `manifest.json` lists every shader.
- Filters: `--stage ps`, `--name window` (substring), `--jobs 8`.
- Re-running skips existing files. Use `--force` to redo.

A full decompile of the 1,494 shaders writes into `ModDev\extracted\shader_work` (git-ignored).
Log: `ModDev\logs\shader_extract.log`. Shaders that the
decompiler cannot handle have no `.hlsl` and a `.error.txt` instead; their original `.dxbc` still
builds unchanged.

How many decompiled files compile as-is with `fxc` (checked on build `17040772`):

| Stage | Compile as-is |
|---|---|
| Vertex (`vs_5_0`) | 316 / 358 |
| Pixel (`ps_5_0`) | 800 / 1014 |
| Compute (`cs_5_0`) | 0 / 67 |
| Geometry, Hull, Domain (`gs`/`hs`/`ds`) | 0 / 55 |
| **Total** | **1116 / 1494** |

Vertex and pixel shaders are the practical starting point. Compute, geometry, hull and domain
shaders use decompiler stubs (structured buffers, tessellation attributes, compute declarations)
that need manual repair before `fxc` accepts them.

## 3. Edit a shader

Open a `.hlsl` file in any text editor. Example: `FragmentShaders\0571_grass.hlsl` is a small
pixel shader. Change

```hlsl
o0.xyz = r0.xyz;
```

to

```hlsl
o0.xyz = float3(1,0,1);
```

to write magenta grass. Pick a shader that writes visible color. For example
`0000_volumetricterrainprezdetail.hlsl` is a depth pre-pass shader (it writes `float4(0,0,0,0)`);
its color output does not show on screen, so it cannot be used as a visual test.

Keep the shader signature the same as the original. The decompiler often declares inputs as
`float4` even when the original shader (and its vertex shader) used only `xy` or `xyz`. A wider
input mask can break DirectX shader linkage and crash the game at startup. `build` now checks the
input and output signatures against the original shader and stops if they differ (use
`--allow-signature-change` only if you know the change is safe). Example: for `0571_grass`, change
`float4 v1 : TEXCOORD0` to `float2 v1 : TEXCOORD0` because the grass vertex shader outputs only
`xy` for TEXCOORD0.

Simple shaders decompile cleanly and compile back. Complex shaders contain decompiler stubs marked
`// Known bad code for instruction` (for example `vertex_buffer`, `int8`, or
`ld_structured_indexable(...)`) and will not compile until those lines are fixed or rewritten. The
build stops and prints the exact `fxc` errors if a shader does not compile.

You can also replace a `.dxbc` file directly with any valid DXBC blob for the same stage
(`vs_5_0` etc.); `build` will use it.

## 4. Build the new bundle and make a mod

```bash
python tools\shader_bundle.py build extracted\shader_work ^
    -o extracted\my_shaders.shader_bundle ^
    --mod my_shader_mod --title "My Shader Mod" --description "What it changes."
```

- `build` compiles every `.hlsl` that differs from its `.hlsl.orig`, updates the shader data hash,
  and rebuilds `Shaders_F.shader_bundle`. Unchanged shaders are kept byte-for-byte.
- `--allow-original` keeps shaders whose HLSL fails to compile instead of stopping the build.
- `--mod NAME` creates `ModDev\mods\NAME\` with `mod.json` and `files\Shaders_F.shader_bundle`.
- Without edits, the rebuilt bundle is byte-identical to the original.

## 5. Enable the mod in game

1. Start Generation Zero through Steam with this launch option (game Properties > Launch options):
   `--vfs-fs dropzone --vfs-archive archives_win64/initial --vfs-archive archives_win64/supplemental --vfs-archive archives_win64/optional --vfs-fs .`
2. In `ImprovisedGZStudio.exe`, open **Mods...**, select `my_shader_mod`, click **Enable** (or copy
   `ModDev\mods\my_shader_mod\files\Shaders_F.shader_bundle` to
   `<Game>\dropzone\Shaders_F.shader_bundle`; make a backup first).
3. Start the game and look for the change. The game reads the loose root file through the VFS; the
   `dropzone` folder has higher priority than the game folder. This override is verified in game
   (2026-12-22): the `mods\shader_test_magenta` bundle loaded from `dropzone`.
4. To remove the mod, click **Disable** in Mods... (or delete the `dropzone` copy). The original
   `Shaders_F.shader_bundle` in the game folder is never modified by this workflow.

### Earlier test deployment (2026-12-22)

Note: the current deployed bundle is `shader_fx` (section 6). The history below is the earlier
magenta test, kept as a record of the verified `dropzone` override.

`shader_test_magenta` is deployed. It changes the `grass` pixel shader (`0571_grass`) and the four
`vegetationfoliage*` GBuffer pixel shaders (`vegetationfoliage`,
`vegetationfoliagenodiscard`, `vegetationfoliagenodiscardtransmission`,
`vegetationfoliagetransmission`) to magenta.
The first version changed `volumetricterrainprezdetail`, which is a depth pre-pass shader and
cannot show color; that edit was reverted. Two earlier startup crashes were caused by rebuild
bugs, not by the shader edits:

1. The first grass build declared `TEXCOORD0` as `xyzw` while the grass vertex shader outputs `xy`.
   Fixed by using `float2 v1 : TEXCOORD0`; `build` now rejects signature changes.
2. Any rebuild where a blob or string changed size crashed the game at startup. ADF v4 stores
   pointers as a sparse relocation chain: the second `u32` of every pointer slot is the byte delta
   to the next slot, and the `u32` right after the payload (the old "pad" word) is the start offset
   `first_slot + 4`. The builder now recomputes the whole chain whenever layout changes. The old
   builder reused the template deltas, so unchanged-size rebuilds worked while any layout change
   corrupted pointer relocation.

The fixed grass-only bundle started the game on 2026-12-22, but grass was not magenta. Model data
shows why the `grass` shader is not the world grass: grass models (for example
`models/hp_vegetation/z00/underbrush/grass_high_01.modelc`) have RenderBlockId `VegetationFoliage`,
so the engine draws them with the `vegetationfoliage*` shaders. The current test bundle changes
both the `grass` PS and the four `vegetationfoliage*` GBuffer PS shaders. For these shaders only
`TEXCOORD1` (`v2`) and `TEXCOORD4` (`v5`) are `float3`; the other inputs are `float4`.

`dropzone\Shaders_F.shader_bundle` matches the mod file: 15,148,714 bytes, SHA-256
`8536e5e95fb4f0bf4f7c4b7ff9aa6505196b59a9260dff031533755ad805d948` (5 changed shaders). State is in
`state\mods.json` under mod `shader_test_magenta`. To remove it, use **Disable** in Mods... or run
`ModStore('.').undeploy_mod('shader_test_magenta')`. The loader log shows "dropzone is mounted by
launch options".

**Verified 2026-12-22:** the game started with this bundle, and tree leaves and ground foliage were
magenta in game. The `dropzone` override works, and the `vegetationfoliage*` pixel shaders are the
visible foliage color. The `grass` pixel shader is not used by the world grass models.

## 6. Shader FX mod: wind shockwaves and AO/GI tuner

`ModDev\tools\make_shader_fx_mod.py` builds `mods\shader_fx`, a single shader bundle
(`Shaders_F.shader_bundle`) for two loader built-ins. It resets every `.hlsl` from its `.hlsl.orig`
copy and patches the foliage VS, tuner PS, snow coverage PS and the foliage/bark parallax shaders:

- **Foliage shockwaves (19 vertex shaders):** all `vegetationfoliage*` VS 0036-0054:
  base, billboard, hwinstanced, instanced (structured buffer), prez, gersm, shadow, velocity
  and osnormalmap variants. Each gets
  `cbuffer ShockConstants : register(b13)` and a `GzShockOffset()` helper. The instanced
  variants (0040, 0041, 0044, 0047, 0050, 0053) first get their broken decompiler
  StructuredBuffer loads repaired (`fix_structured_buffers`, real indexed reads of t1/t4). Before the
  view-projection multiply the world position gets a radial ring push in world XZ plus a small
  downward bend, weighted by the wind weight `v0.w`. The ring expands with age like a wind gust:
  `ring = exp(-((dist - (baseRadius + speed*age)) / width)^2)`, `amp = strength * (1 - age/duration)`.
- **AO/GI tuner (4 of the pixel shaders):** `0852_ssao` and `0863_ssao_nvidia` (the NVIDIA SSAO
  variant, same code and inputs) get `cbuffer ShaderTuner : register(b13)` and
  scale the AO radius (`Tuner0.y`), the final AO (`Tuner0.x`) and the AO curve gamma
  (`Tuner5.y`, neutral 1). `0854_ssao_apply` applies the same AO curve gamma where AO is applied.
  `0158_gionly` scales the GI output (`Tuner0.z`). `Tuner0.w` is the bound flag: with no DLL buffer
  bound all reads are zero, so the shaders use neutral 1.0 values.
- **Composite bloom (1 pixel shader):** `0098_compositebloom` scales the summed bloom
  (`Tuner5.x`, neutral 1, 0 turns bloom off).
- **Bark parallax (3 pixel shaders):** `0030_vegetationbarklayered` and
  `0031_vegetationbarklayeredoverlay` get the tuner buffer and a single-step parallax on the
  layered UV (`r3.zw`). The height map value (0..1) shifts the layered albedo, normal and gloss
  lookups along the tangent-space view direction (inputs `v3..v5` tangent basis, `v6.xyz` world
  position). `0028_vegetationbark` gets the same parallax on the bark UV (`v1.xy`); it has no
  height map, so the bark diffuse luminance is used as a stand-in height (bright ridges shift
  more than dark crevices). `Tuner4.w` is the depth in UV units (0 = off; `0028` uses depth x 2)
  and `Tuner6` is the camera world position + valid flag. The loader fills it from the render
  camera matrix (true view position, from the Lean camera hook); if no matrix is seen yet it
  falls back to player feet + 1.55 m. Input masks for `v3..v5` stay at xyz (7).
- **Foliage and haybale parallax (5 pixel shaders):** `0036_vegetationfoliage`,
  `0039_vegetationfoliagenodiscard`, `0040_vegetationfoliagenodiscardtransmission`,
  `0041_vegetationfoliageobjectspacenormalmap` and `0048_vegetationfoliagetransmission` get
  steep parallax mapping (6 layers) on the diffuse UV (`v1.0xy`). These shaders draw the
  `VegetationFoliage` materials, including the round straw/hay bales and grass/leaf foliage.
  Height comes from the diffuse luminance; the diffuse, normal and property maps sample the
  shifted UV. The UV shift is capped at 0.010 (1% of the texture) so the lookup cannot walk
  into the next atlas cell of the hay/straw bale atlases (cells are 0.25 x 0.5 UV). A cutout
  guard keeps the plain UV when the diffuse alpha at the start, middle or end of the offset is
  not opaque (alpha < 0.99): leaf, grass and bush cards use alpha as a cutout mask, so a
  shifted lookup would cross the leaf edge and move the cutout shape (speckled leaves and
  wrong normal/property map). Fully opaque textures (hay/straw bales) still get parallax. The
  same `Bark parallax depth` slider drives it (`Tuner4.w`, 0 = off).
- **Post-process grade + sharpen (1 pixel shader):** `0138_fxaa` gets the same tuner buffer and,
  before its output write, applies an unsharp mask from 4 neighbour samples (`Tuner1.z` sharpen),
  saturation (`Tuner1.x`) and contrast around 0.5 (`Tuner1.y`). It also adds clarity (wide-radius
  local contrast, `Tuner4.z`), shadow lift (raises dark areas, `Tuner4.x`) and split toning (cool
  shadows, warm highlights, `Tuner4.y`). Neutral = sat 1, contrast 1, sharpen/clarity/lift/split
  tone 0. This pass only runs when FXAA is on in the game graphics settings.
- **Low-fatigue bloom pulse (same `0138_fxaa` pass):** `Tuner1.w` = bloom pulse strength
  (0 = off). When it is above 0.001, the shader samples 8 neighbours (3 and 6 pixels out),
  takes the part above 0.4 and adds it back, scaled by `Tuner1.w * 1.3`. The loader sets it
  from `SurvivalGetBloomPulse()` (Hunger & Fatigue mod, below 40 Fatigue, pulsing every 1.6 s).
  Runs also when `shader_tuner` is off (the other tuner inputs stay neutral then).
- **Snow coverage (64 deferred lighting pixel shaders):** limits ground snow
  to part of the map in snow weather. The snow block samples a world-space
  noise mask (about 900 m regions plus medium and small patches) and scales the
  snow blend weight by it. F8 slider `Snow coverage` 0.05-1.00: 1.00 is the
  whole map (original look), 0.4 puts snow only in some regions and patches.
  Value is `Tuner5.z` (v[22]); 0 or no tuner buffer = unchanged full-map snow.
  Patches all deferred lighting variants (base, edge, full, nogi, nolocallight,
  indoor and `*tunable*`).
- **Grass height variance (19 foliage vertex shaders):** every patched foliage VS
  also gets `GzGrassHeightScale(instanceXZ)` and multiplies its local vertex height
  (Y) before the instance transform, so clumps keep their base at the ground.
  The seed is the instance world XZ (instanced and hwinstanced variants) or the
  object origin (base and billboard variants). Scale = `1 + (hash * 2 - 1) * ShockTime.z`.
  F8 slider `Grass height variance` 0-0.80 (default 0.35, about +/-35%); 0 = off.
  Applied to the color, shadow, prez, RSM and velocity variants together.
- **Grass LOD range (loader D3D11 hook):** F8 slider `Grass draw distance scale`
  1.00-3.00 (default 2.00). The loader DLL hooks the D3D11 context `Map`, `Unmap`
  and `UpdateSubresource` (MinHook) and scales the 16 `m_Range0..3` floats of
  128-byte constant buffers that look like the vegetation compute-shader `LayerData`
  buffer (CS b2 of `0032_vegsysupdateinstances`). 1.00 = game default; higher
  keeps grass (and other vegetation) visible further. The buffer is recognized by
  its shape (ranges > 1, end-fade values in 0..2), because no editable data file
  for the ranges was found. **Not verified in game:** if the buffer is not
  recognized nothing changes; check `logs\mod-loader.log` for
  `Veg range hook: Map/Unmap/UpdateSubresource detours active` and
  `Veg range hook: LayerData ranges x...`.
- **Scope lens (`1010_window`):** when `LensOcclusion > 0.5` the lens samples the
  loader screen copy (t60, wide world before glass) with a UV zoom around the screen
  centre. The loader DLL grades that sample and writes it to the lens output, so the
  engine fog/tint on the lens is replaced. `Tuner2` = zoom (1..8, default 4), brightness
  (gain), saturation, contrast. `Tuner3` = tint RGB (1/1/1 neutral), vignette (0..0.5,
  darkens toward the edge). F8 controls: `Scope lens zoom`, `Scope lens brightness`,
  `Scope lens saturation`, `Scope lens contrast`, `Scope lens tint R/G/B`,
  `Scope lens vignette`. Values are saved in `ModDev\state\shader_tuner.txt`
  (23 old fields + 8 lens fields). The zoom is digital zoom of the wide frame, not a
  second render.

`ShockConstants` layout (272 bytes): `float4 ShockTime` (x = time s, y = master strength),
`float4 ShockA[8]` (centre xyz, start time), `float4 ShockB[8]` (base radius, strength m, speed
m/s, duration s). `ShaderTuner` layout (96 bytes): `float4 Tuner0` (x = AO strength, y = AO radius
scale, z = GI strength, w = 1 when bound), `float4 Tuner1` (x = saturation, y = contrast,
z = sharpness, w = low-fatigue bloom pulse strength), `float4 Tuner2` (x = scope lens zoom, y = brightness,
z = saturation, w = contrast), `float4 Tuner3` (x/y/z = scope lens tint RGB, w = scope lens vignette),
`float4 Tuner4` (x = shadow lift, y = split tone, z = clarity, w = unused),
`float4 Tuner5` (x = bloom strength, y = AO curve gamma, z = unused, w = unused),
`float4 Tuner6` (x..z = camera world xyz, w = 1 when the loader has a camera position).

The loader DLL (0.9.60, `src\gz_shader_fx.cpp`) fills both buffers and binds them at slot 13 of
each stage every frame. Gunshots log `Shader FX: gunshot kind=... pos=... aim=...` (first 12)
and active rings log `Shader FX: N active shock(s)` (max 1 per second, first 60) to
`logs\mod-loader.log` to check the event path:

- `wind_shockwave` (built-in): adds a muzzle ring on every `CBulletWeaponBase::Fire` (player, AI
  peers and other/machine shooters), a small ring at the local player's aim point, and a slow
  1.3 s pulse around up to 4 machines within 90 m of the player every 1.1 s. F8 slider:
  `Shockwave strength` 0-3 (default 1).
- `shader_tuner` (built-in): F8 sliders `AO strength` 0-2, `AO radius scale` 0.2-3,
  `AO curve (gamma)` 0.3-2.5, `GI strength` 0-3, `Saturation` 0-1.5, `Contrast` 0.6-1.4,
  `Texture sharpen` 0-1, `Clarity` 0-1, `Shadow lift` 0-0.3, `Split tone` 0-1 and
  `Bloom strength` 0-3, plus a reset button. `Bark parallax (trees)` checkbox and
  `Bark parallax depth` 0-0.10 are at the top of the Shader FX settings, above `Reload shaders`
  (the checkbox sets 0.025, unticking sets 0). The depth also controls the foliage and
  hay/straw bale parallax. Also `Grass height variance` 0-0.80 and
  `Grass draw distance scale` 1.00-3.00 (both need the Shader FX bundle plus DLL 0.9.159).
  Values are saved to
  `ModDev\state\shader_tuner.txt` on every change and on game exit, and loaded again at game
  start (18 values: old 12- or 17-value files still load and the missing new values get
  neutral defaults). 0 turns AO, GI, sharpen, clarity, parallax, shadow lift, split tone or
  bloom off; 1 is the game default for AO, GI, AO curve and bloom.
- **Reload shaders button (F8):** re-syncs enabled mod files to `dropzone`, re-reads
  `shader_tuner.txt` and rebinds the b13 buffers. Log: `Shader FX: shader settings re-read from
  file, b13 will be rebound` and `Shader FX: b13 buffers bound`. Changed shader bundle code
  still needs a level reload or a game restart (the game loads shaders at level load).

Deployed 2026-12-24 to `dropzone\Shaders_F.shader_bundle` (15,527,818 bytes, SHA-256
`e44697ef282acd87d1375c422ec691bcafce2acbdf2c30e581c665d23acce336`, 92 changed shaders:
19 foliage VS with shockwave + grass height variance, 64 deferred lighting PS with snow coverage,
and the tuner shaders). `1010_window` is no longer patched: its test patch sampled the loader
lens texture `t60`, which is black while the scope probe second frame pass is off, so the scope
view showed a black circle. The original window shader is back (normal back-buffer sample). Loader DLL 0.9.159 (1,272,832 bytes, SHA-256
`22eea475c8fab0ecbc796e6dc7bc27fe21444fbb533d7c058fc65e05d4e4bb60`) is installed at the
game root; the previous DLL is backed up in
`backups\20261224-205246-overlay-dll-0.9.158\xinput9_1_0.dll`. The built-ins are enabled in
`state\mods.json`. `state\shader_tuner.txt` now holds 23 values (the last two are grass height
variance and vegetation range scale); older files load with defaults 0.35 and 2.00.

Notes and limits:

- In-game behavior of the shockwave bend and the AO/GI sliders is **not verified** yet (build and
  bundle checks pass; the game was not running). Check `logs\mod-loader.log` for
  `Shader FX ready`, `Shader FX: b13 buffers bound`, `Shader FX: gunshot ...` and
  `Shader FX: N active shock(s)` after firing. v0.1 missed the instanced grass shaders; v0.2
  (DLL 0.9.55) patches all 19 foliage VS variants, including the structured-buffer instanced
  ones that grass likely uses.
- The shadow VS variants 0048/0049/0050 compile with the same output semantics but fxc
  repacks one output register; the script checks that only the register/mask changed and passes
  `--allow-signature-change`.
- AO radius scaling also changes the SSAO sample scaling term; use small changes and test.
- Only one `dropzone\Shaders_F.shader_bundle` can be active. Put future shader edits into
  `make_shader_fx_mod.py` or swap the whole bundle mod.

## Safety and limits

- The game install (root `Shaders_F.shader_bundle`, archives, exe) is not edited by the tool.
- Adding or removing shaders or renaming them is not supported; the bundle array layout is fixed.
- A wrong or crashing shader can crash or black-screen the game. Disable the mod to recover.
- Never upload game shader data or extracted files to online services. The decompiler runs locally
  from `ModDev\tools\vendor\hlsl_decompiler` (HLSLDecompiler, etnlgd/AndresTraks fork of 3Dmigoto's
  decompiler) and `tools\vendor\3dmigoto_decompiler` (3Dmigoto 1.3.16). `fxc.exe` comes from the
  Windows SDK installed with Visual Studio.
