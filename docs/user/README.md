# User Documentation

Guides for mod authors using the GUI and CLI. **Status:** planned; populated from M2 onward.

| Guide | Status | Covers |
|---|---|---|
| `install-and-safety.md` | Planned (M2) | Requirements, where everything lives, backup/undeploy safety, tested build IDs |
| `gui-tour.md` | Planned (M2) | Home/Doctor, VFS Explorer, previewers, Mod Manager |
| `cli-cookbook.md` | Planned (M1) | `gzmod` commands with copy-paste examples |
| `recovery.md` | Planned (M2) | Undeploy, restore backups, repair after game updates, Steam verify interplay |
| `textures.md` | Planned (M3) | Find a texture, edit it, preview, deploy, verify |
| `weapons.md` | Planned (M4) | Find weapon data, tune a stat safely, diff, deploy |
| [`weapon-parts-crafting.md`](weapon-parts-crafting.md) | Written 2026-12-20 | Weapon Parts Crafting mod: craft all sights, muzzle devices, magazines, vision modules; enable/disable |
| [`ballistics.md`](ballistics.md) | Written 2026-12-23 | Ballistics built-in mod: bullet drop, drag, zero range and caliber table; F8 drop strength |
| [`debug-visuals.md`](debug-visuals.md) | Written 2026-12-24 (not checked in game) | Debug Visuals built-in mod: F11 overlay, machine vision cones and hearing rings, line of sight, human peer markers, F8 options |
| [`loot-scatter.md`](loot-scatter.md) | Written 2026-12-24, updated 0.9.98 (untested in game) | Loot Scatter built-in mod: extra loose world pickup items (consumables, lure radios, twigs, resources) next to real loot, at POIs and near the player; F8 toggle |
| [`shaders.md`](shaders.md) | Written 2026-12-21 | Decompile `Shaders_F.shader_bundle` to HLSL, recompile edited shaders, package as a mod |
| `models.md` | Planned (M5) | Preview/export models, model replacement workflow and limits |
| `characters.md` | Planned (M6) | Appearance, outfits/parts, stats; rig/animation limits |
| `ai.md` | Covered by modding guides (2026-12-22) | AI tuning data plus DLL-driven NPC peers; see below |

## Loader DLL and AI companion guides

The hands-on guides for the in-game loader DLL and AI Adventurers live in
[`../modding/`](../modding/README.md):

- [`modding/getting-started.md`](../modding/getting-started.md) — setup, build, install, logs
- [`modding/data-mods.md`](../modding/data-mods.md) — data and zip mods
- [`modding/dll-loader.md`](../modding/dll-loader.md) — loader internals and built-in features
- [`modding/guides/creating-a-dll-feature.md`](../modding/guides/creating-a-dll-feature.md) — hook and hotkey walkthrough
- [`modding/guides/creating-an-ai-peer.md`](../modding/guides/creating-an-ai-peer.md) — AI peer companion guide
- [`modding/reference/steam-17040772.md`](../modding/reference/steam-17040772.md) — addresses and offsets
- [`modding/reference/addresses-17040772.csv`](../modding/reference/addresses-17040772.csv) — hex address dictionary of pointers, functions and vtables by system
- [`../apps/gz-asset-studio/README.md`](../../apps/gz-asset-studio/README.md) — GZ Asset Studio: browse, edit and `Decompile All...` game files to readable formats
- [`modding/troubleshooting.md`](../modding/troubleshooting.md) — fixes and recovery

The AI tuning data files (`ai/tuning/*.aitunec`) can still be edited through
data mods; the AI Adventurers companion itself is a built-in DLL feature and
has no human combat AI tuning file.

GZ Asset Studio (desktop app and bundled exe) is documented in
[`../apps/gz-asset-studio/README.md`](../../apps/gz-asset-studio/README.md). Version
1.0.0 includes `Decompile All...`, which unpacks `archives_win64` and writes
readable scripts, textures, sounds, models and data without a DECA database.

Every guide must list the game build IDs it was tested against and include a revert path.
