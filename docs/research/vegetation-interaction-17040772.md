# Vegetation interaction volumes, gunshots and explosions

- **Status:** Research (data findings confirmed; in-game behavior unverified)
- **Date:** 2026-12-22
- **Game build ID(s):** `17040772`
- **Tools:** DECA DB export (`labs/gz_extract.py`), raw string scans of unpacked files and `GenerationZero_F.exe`
- **Question:** Can gunshot or explosion effect data create a vegetation interaction volume, so that grass bends away from a blast?

## Result

**No, not through the effect data.** The `.effc` particle effects and the explosive impact entity
prefabs do not create or reference a vegetation interaction volume. The engine has its own
vegetation interaction system, and some object prefabs use it, but blast data does not feed it.

## Evidence

### `.effc` effect files are particle runtime data

- Dumped `effects/destruction/explosion_template.effc` and
  `effects/weapons/impacts/impact_rpg7_veg_grass.effc` with DECA. Their root type is `RuntimeEffect`
  with emitter templates, emitters, modifiers, timelines, instantiators and `SpecialEffects`.
- The only special effect in `explosion_template.effc` references `textures/decals/explosion_dif.ddsc`
  (a decal). There is no object, volume or vegetation class in the file.
- Raw scan of all 1,600 unpacked `effects/**/*.effc` files for
  `VegInteraction|VegetationInteraction|InteractionVolume|veg_int` found only the texture
  `effects/textures/t_shockwave_pulse_dif.ddsc` (used by `concussion_pulse*.effc` particles). No
  vegetation interaction reference was found.

### Explosive impact prefabs use `CForcePulse`, not `CVegInteractionObject`

Dumped these `.epe` files:

- `editor/entities/ammo/equipment_ammo_grenade_launcher_02_explosive_impact.epe`
- `editor/entities/ammo/equipment_ammo_launcher_explosive_impact.epe`
- `editor/entities/ammo/equipment_ammo_arrow_explosive_01_impact.epe`
- `editor/entities/ammo/equipment_ammo_shock_pulse_contact_fire_variant.epe`

The first three contain `CForcePulse`, `CCreationTrigger`, `CGameObjectDespawnObject` and
`CMaterialEffectTable`. They do **not** contain `CVegInteractionObject`. Sample bullet impact prefabs
(`equipment_ammo_762_*_impact.epe`, `equipment_ammo_9mm_*_impact.epe`) also do not contain it.

### `CVegInteractionObject` exists on some objects

- `equipment_ammo_shock_pulse_contact_fire_variant.epe` has a `CVegInteractionObject` component
  with `enabled = 1` and a `world` matrix with `20` scale. It also has `CForcePulse` and
  `CEffectPointEmitter`.
- `building_resistance_explosive_barrel_01_thrown.epe` likewise has `CVegInteractionObject`.
- The component data in these prefabs has no radius, shape or strength field: only a transform and
  an enabled flag. Shape selection is engine-side.

### Engine has a shockwave vegetation interaction texture

`GenerationZero_F.exe` contains these strings together:

- `VegInteractionVolume`
- `VegIntRecovery`
- `textures/system/veg_int_box.ddsc`
- `textures/system/veg_int_shockwave.ddsc`

It also contains the C++ class names `CRenderBlockVegInteractionVolume`,
`CRenderBlockVegIntReCenter`, `CRenderBlockTypeVegInteractionVolume` and
`CVegetationInteraction`. This suggests the engine may create a shockwave vegetation interaction
itself for gameplay explosions, independent of `.effc` data. That path was not traced in code and is
unverified in game.

## Follow-ups

- `[V]` Grenades and RPG explosions do **not** bend grass in game (tested 2026-12-22). Ammo impact
  prefabs have no `CVegInteractionObject`, and the engine does not create the shockwave volume for
  them on its own. Machine prefabs and `explosions/fnix_artillery_shell_impact.epe` do have a
  `CVegInteractionObject` (machines use it to push grass while they stand or move).
- Data-only experiment (deployed 2026-12-22): `mods/veg_blast_bend`, built by
  `tools/make_veg_blast_bend_mod.py`, copies the `CVegInteractionObject` node from
  `explosions/fnix_artillery_shell_impact.epe` into all 77 `editor/entities/ammo/*_impact*.epe`
  prefabs that lack it (37 with `CForcePulse`, scale 20.0; 40 bullet impacts, scale 3.0). Each new
  node gets a new numeric node name hash and a new `_object_id`. The mod is deployed to `dropzone`.
  In-game result: `[V]` not yet tested. A static volume has no radius or strength field; scale and
  entity lifetime are the only controls.
- Magenta leftover (fixed 2026-12-22): `dropzone/Shaders_F.shader_bundle` still held the
  magenta test bundle after `shader_test_magenta` was removed from `deploy.json`, so the game
  stayed magenta with no mod enabled. Restored the original root `Shaders_F.shader_bundle`
  (SHA-256 `86e55531...`) over the dropzone copy.
- v0.2 in-game result: `[V]` no grass bend seen on bullets or explosions, but the magenta shader
  bundle was still overriding `dropzone` during that test, so the result is not clean. The
  component property `0x3a50b497` is the interaction mode: 1 = box (machines and buildings,
  proven to bend grass), 2 = shockwave (only the artillery and shock-pulse prefabs). v0.2 used
  mode 2 (copied from the artillery prefab).
- Mod v0.3 (2026-12-22): same prefab and tuning set as v0.2, but the added component uses the
  box mode (1) like machines, with scale 15.0 for explosive impacts and 4.0 for bullet impacts.
  In-game result: `[?]`.
- v0.3 in-game result: `[V]` still no grass bend on gunshots, though wind waving works. Next
  approach: edit the foliage vertex shaders directly (wind-style displacement) and feed radial
  shockwave rings from the loader DLL (`mods/shader_fx` + built-ins `wind_shockwave` and
  `shader_tuner`, loader 0.9.53). See `docs/user/shaders.md` section 6. In-game result: `[?]`.
- Mod v0.2 (deployed 2026-12-22) covers all bullet types, including enemy bullets:
  - Every `*_impact*.epe` under `editor/entities` (112 prefabs: 63 explosion with scale 20.0,
    49 bullet with scale 3.0), including the existing machine weapon impacts
    (`machine_ammo_hunt_shotgun_impact`, `machine_ammo_hunt_sniper_impact`,
    `machine_ammo_skirm_smg_contaminated_impact`, etc.).
  - Enemy bullet ammo tunings (`.ammotunec`) with an empty `hit_entity_spawn_tag` now spawn
    `equipment_ammo_556_beta_01_q6_impact` on hit (18 files: hunter machinegun, skirmisher
    SMG/shotgun, wolf gatling, lynx MG, companion SMG/shotgun, dreadnought cannon/sniper, and
    turret AP/FMJ/lowquality rounds). All player ammo tunings already had a tag.
  - `hit_entity_spawn_tag` is an empty string with no room in place, so
    `make_veg_blast_bend_mod.py` grows the ADF payload by one string, shifts the trailing
    sections, updates the header offsets and the instance size, and repoints the pointer slot
    (`0x48`). Output parses with DECA `Adf` and shows the new tag.
