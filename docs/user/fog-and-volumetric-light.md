# Clearer fog and visual tuning mod

- **Status:** v0.6 built and deployed; the running game loaded the modded
  `base.environc` values from `dropzone` (checked in game memory, 2026-12-24);
  v0.6 in-game look not yet seen by the user
- **Date:** 2026-12-24
- **Game build ID(s):** `17040772`
- **Mod folder:** `ModDev\mods\clear_fog` (title "Clearer Fog + Visual Tuning", v0.6)
- **Tool:** `ModDev\tools\make_clear_fog_mod.py`

## What causes the haze

The environment is a stack of ADF parameter files (`*.environc`):

- `environment/base.environc` is always active. It holds the main haze:
  `VolumeFogIntensity` 18-45, `VolumeFogRange` 70, `VolumeFogNoiseIntensity` 1.3,
  `HDRFogMultiplier` 1.0 and `VolumetricLightIntensityScale` 0.06-0.50.
- `environment/fog.environc` is the global fog layer. It adds `FogDistanceStart`
  100 m in daytime, `FogPollution` 0.1, `FogHeightDensity` and more volumetric fog
  (`VolumeFogIntensity` up to 2, `VolumeFogRange` up to 168, noise up to 1.9).
- `environment/weather/rain.environc`, `post_rain_fog.environc`, `fog_thick.environc`,
  `snow.environc` and `overcast.environc` are weather layers. `fog_thick` is very thick:
  its `VolumeFogIntensity` reaches 200, so it dominates the haze when active.
  `weathersettings.bin` (RTPC) turns these on with weights (for example
  `overcast` 0.8, `fog_thick` 1.0, `post_rain_fog` 1.0 after rain).

`environment/presets/production-lighting.environc` has `VolumeFogIntensity` 0 and
is not changed.

## What the mod changes (current values, v0.6)

All edits scale or replace float values in place. Array sizes do not change, so
the ADF layout and pointer relocation chain stay intact. Each file is decoded
again after the edit to check the new values.

| File | Parameter | Original | v0.6 |
|---|---|---|---|
| `environment/base.environc` | `HDRFogMultiplier` | 1.0 | 0.10 |
| | `VolumeFogIntensity` | 17.99 / 45.23 / 44.92 / 18.06 | x0.05 (0.90 / 2.26 / 2.25 / 0.90) |
| | `VolumeFogNoiseIntensity` | 1.3 | 0.325 (x0.25) |
| | `VolumeFogRange` | 70 | 30 |
| | `VolumetricLightIntensityScale` | 0.061 / 0.504 / 0.501 / 0.063 | x1.5, max 0.9 |
| | `SSAORange` | 2000 | 2500 |
| | `SkyOcclusionIntensity` | 0.3004 | 0.5 |
| | `ColorTint` | 1 / 1 / 1 | 1.07 / 1.0 / 0.91 (warm grade) |
| | `FogAwayColor` / `FogTowardsColor` | blue-grey | R x1.08, G x1.02, B x0.86 |
| | `HDREmissiveEffectsMultiplier` | 100 | 150 (brighter lamps and glow) |
| | `CloudShadowIntensity` | 1 | 0.7 (softer cloud shadows) |
| | `CloudTranslucencyMultiplier` | 5 | 9 |
| | `WaterMinReflection` | 0 | 0.05 |
| | `WaterReflectionDisturbanceMod` | 0.2 | 0.18 (soft, realistic reflections) |
| | `BloomSecondaryLighten` | 0.0088 | 0.005 |
| | GI bounce General/Terrain/Foliage/Bark/Prop/BuildingJC3/CarPaintMM | 1 | 1.5 |
| | GI bounce Destruction/GeneralJC3 | 1 | 1.4 |
| `environment/fog.environc` | `FogDistanceStart` | 100 and 185.76 at daytime keys | 800 and 950 |
| | `FogPollution` | 0.1 | 0.005 (x0.05) |
| | `FogHeightDensity` | max 0.0025 | x0.15 |
| | `VolumeFogIntensity` | max 2.0 | x0.12 |
| | `VolumeFogRange` | 82.38 / 168.46 | x0.25 (20.6 / 42.1) |
| | `VolumeFogNoiseIntensity` | 1.9 / 1.2 / 0.15 | x0.2 |
| | `SSAORadius` / `Power` / `BlurAmount` | 0.08 / 1.5 / 0.35 | 0.12 / 1.9 / 0.5 |
| | `SSAODepthFade` / `RejectDiff` | 0.75 / 1.0 | 0.85 / 0.9 |
| | `SkyLightingSaturation` | 0.3 | 0.6 |
| | `U2ToeStrength` / `U2ToeNumerator` | 1.1 / 0.12 | 0.7 / 0.22 (lifted shadows) |
| | `ExposureSpeedUp` / `ExposureSpeedDown` | 0.65 | 1.2 |
| | `FogAwayColor` / `FogTowardsColor` | blue-grey | R x1.08, G x1.02, B x0.86 |
| | `BloomLighten` / `BloomThreshold` | 0.24 / 0.23, 3.0 / 4.7 | x0.5 (0.12 / 0.115), x1.15 (3.45 / 5.4) |
| | GI bounce Bark/Foliage/General/CarPaintMM | 1 | 1.5 |
| | GI bounce BuildingJC3 / GeneralJC3 / Destruction / Terrain | 0.5 / 0.2 / 0.2 / 0.6 | 1.1 / 0.6 / 0.6 / 1.1 |
| | `GISkyVsBounceRatio` | 0.3 | 0.6 |
| `environment/weather/fog_thick.environc` | `VolumeFogIntensity` | 5..200 | 0.15..6 (x0.03) |
| | `VolumeFogRange` / `HeightFalloff` | 70 / 2 | 20 / 6 |
| | `VolumeFogNoiseIntensity` | 1.0 | 0.2 |
| | `VolumetricLightIntensityScale` | 0.163..1.0 | x1.5, max 0.9 |
| | `FogAwayColor` / `FogTowardsColor` | blue-grey | R x1.08, G x1.02, B x0.86 |
| `environment/weather/overcast.environc` | `FogAwayColor` / `FogTowardsColor` | blue-grey | R x1.08, G x1.02, B x0.86 |
| `environment/weather/rain.environc` | `VolumeFogIntensity` / `NoiseIntensity` | 1.17..20.16 / 1.30 | x0.08 / x0.2 |
| `environment/weather/post_rain_fog.environc` | `VolumeFogIntensity` | 5..52.39 | 0.2..2.1 (x0.04) |
| | `VolumeFogRange` | 80 | 22 |
| | `VolumetricLightIntensityScale` | 0.135..1.0 | x1.4, max 0.9 |
| `environment/weather/snow.environc` | `VolumeFogIntensity` / `NoiseIntensity` | 0.247..25 / 1.30 | x0.08 / x0.2 |

Runtime sliders for AO, GI, saturation, contrast and texture sharpen are in the
F8 menu (`shader_tuner` built-in, needs the `shader_fx` shader bundle).

Why these values:

- Lower `VolumeFogIntensity`, `VolumeFogRange`, `VolumeFogNoiseIntensity` and
  `HDRFogMultiplier` cut the thick haze and the noise pattern in it.
- Larger `FogDistanceStart` makes the fog start farther from the player in
  daytime. Lower `FogPollution` cuts the grey pollution tint.
- Higher `VolumetricLightIntensityScale` keeps light shafts visible after the
  fog is thinner.
- Weather layers are thinned so rain, post-rain and thick fog events stay
  atmospheric without whiting out the world.
- Warm `ColorTint` and fog colors remove the blue-grey cast. Lifted tonemap toe
  (`U2ToeStrength`/`U2ToeNumerator`) gets detail back in the dark shadows.
- Stronger AO and GI bounce give more depth and brighter indirect light.
  Higher `HDREmissiveEffectsMultiplier` makes lamps and lights glow more.
- v0.6 puddle fix: v0.5 used a very low reflection disturbance (0.06) and a high
  minimum reflection (0.15) plus a 250 emissive multiplier. The reflection got
  too crisp for the low-resolution screen-space reflection buffer, so bright
  pixels flickered as the camera moved. v0.6 uses 0.18 disturbance and 0.05
  minimum reflection, a lower emissive multiplier (150) and calmer AO values.

## Use and tuning

- The mod is deployed to `dropzone\environment\` (7 files). Restart the game or
  reload the level so the environment files are read again. The `clear_fog` mod
  has `"enabled": true` in the shared `state\mods.json`.
- Disable `clear_fog` in ImprovisedGZ Studio > Mods... to restore the original look.
- To change the strength, edit the values in `RULES` in
  `tools\make_clear_fog_mod.py` and run it again from `ModDev`:

```bash
python tools\make_clear_fog_mod.py
```

- If the world is now too clear, raise `VolumeFogIntensity` scale in `base`
  (for example 0.05 to 0.15) and in `fog_thick` (0.03 to 0.1), or raise
  `HDRFogMultiplier` to 0.25.
- If the warm grade is too strong, lower `ColorTint` (for example 1.04 / 1.0 / 0.95).
- Version history: v0.4 added subtle tuning that the user could not see in game.
  v0.5 makes the same effects clearly visible. v0.3 and v0.5 cut the fog to the
  current values. v0.6 calms the water reflections, glow and AO to stop the
  shimmer on puddles and wet ground.
- If puddles still shimmer after v0.6, set the AO values to the original
  (`SSAORadius` 0.08, `SSAOPower` 1.5, `SSAOBlurAmount` 0.35, `SSAODepthFade`
  0.75, `SSAORejectDiff` 1.0, `SSAORange` 2000) and test again.
- In-game check (2026-12-24): a memory scan of the running game found the
  modded `base.environc` arrays (`VolumeFogIntensity` 2.16 / 5.43 / 5.39 / 2.17
  and `VolumeFogNoiseIntensity` 0.455) in the game process, and not the original
  17.99 / 45.23 / 44.92 / 18.06 array. The game did load the dropzone override.

## Notes

- The `.environc` files are ADF v4. The tool finds the float array offset from
  the DECA readable dump (`Values: ... Data Offset`), checks that the raw bytes
  match the dump values, writes the new floats, then decodes the file again.
- File sizes stay the same, so only value bytes change.
