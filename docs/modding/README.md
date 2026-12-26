# Generation Zero Modding Guide

- **Status:** Active (written 2026-12-22, updated 2026-12-26)
- **Game build:** `17040772` (Steam, `GenerationZero_F.exe` SHA-256 `f8db1f45...80a4`)
- **Loader version covered:** `0.9.217`
- **Audience:** mod authors and reverse-engineering beginners

This section collects what we learned while building ImprovisedGZ Studio, the
ImprovisedGZ Loader DLL, God Mode and the AI Adventurers companion mod. It explains
how to make the same kinds of mods yourself.

Read the safety rules first. Then pick a path.

## Safety rules (read first)

1. **Work only in single-player / offline.** The DLL and built-in features are
   for offline use. Do not use them in co-op or online play.
2. **Treat the game install as read-only.** Data mods deploy only to
   `<Game>\dropzone\`. Never edit `archives_win64\` or game executables.
3. **Close the game before you install or replace the loader DLL.** Check that
   `GenerationZero` is not running.
4. **Keep backups.** The mod managers back up files they replace. The loader DLL
   install backs up an existing `xinput9_1_0.dll` to `ModDev\backups` and records
   state in `ModDev\state\overlay_dll.json`.
5. **Never commit or upload game assets.** Unpacked files, textures, models,
   scripts and logs belong in git-ignored folders only.
6. **Test on a dedicated save.** A crash or bad write can damage a save.
7. **Game updates move addresses.** Every hard-coded address applies to build
   `17040772` only. Always validate addresses and bytes at load time.

## Start here

| If you want to... | Read this |
|---|---|
| Set up the tools, build the loader, install it, find the log | [`getting-started.md`](getting-started.md) |
| Change game data or assets with `dropzone` files | [`data-mods.md`](data-mods.md) |
| Write a plugin DLL with the loader API | [`plugin-api.md`](plugin-api.md) |
| Follow safe modding practices (validation, hooks, undo, sharing) | [`best-practices.md`](best-practices.md) |
| Understand the DLL loader and its hooks | [`dll-loader.md`](dll-loader.md) |
| Build your own built-in DLL feature (worked example) | [`guides/creating-a-dll-feature.md`](guides/creating-a-dll-feature.md) |
| Build or change an AI companion NPC (deep guide) | [`guides/creating-an-ai-peer.md`](guides/creating-an-ai-peer.md) |
| Use or change the Hunger & Fatigue survival mod | [`guides/hunger-and-fatigue.md`](guides/hunger-and-fatigue.md) |
| Disable the shared account stash (Disable Stash plugin) | [`guides/disable-stash.md`](guides/disable-stash.md) |
| Spawn and drive a rowboat on the water (Rowboat mod) | [`guides/rowboat.md`](guides/rowboat.md) |
| Use or change the Vaulting mod | [`guides/vaulting.md`](guides/vaulting.md) |
| Use or change the Vehicle First-Person Camera mod | [`guides/vehicle-first-person-camera.md`](guides/vehicle-first-person-camera.md) |
| Find a function, offset or vtable in the game exe | [`reverse-engineering.md`](reverse-engineering.md) |
| Look up a verified address or struct offset | [`reference/steam-17040772.md`](reference/steam-17040772.md) |
| Search the full hex address dictionary (CSV, by system and feature) | [`reference/addresses-17040772.csv`](reference/addresses-17040772.csv), guide in [`reference/README.md`](reference/README.md) |
| Override an address for a game update, or read the build symbol table | [`reference/symbols.md`](reference/symbols.md) |
| Read file format specifications (TAB/ARC, `.graphc`, shader bundle) | [`../formats/README.md`](../formats/README.md) |
| Unpack and decode the game files with ImprovisedGZ Studio | see the package README (`Decompile All...`) |
| Fix a failed build, missing mod, crash or bad log | [`troubleshooting.md`](troubleshooting.md) |

## How the pieces fit together

```text
GenerationZero_F.exe
  |
  +-- dropzone\                 loose files that override archives
  |     ^
  |     | deploy/undeploy + backups
  |     |
  |   ImprovisedGZ Studio / ImprovisedGZ Loader (F8 menu)
  |     ^
  |     |
  |   ModDev\mods\<name>\mod.json + files\
  |
  +-- xinput9_1_0.dll           proxy DLL (ImprovisedGZ Loader)
        |
        +-- mod store           deploy data mods, load built-in flags
        +-- overlay             ImGui menu on the game D3D11 swap chain
        +-- gz_cheats.cpp       built-in god_mode (F6)
        +-- gz_ai.cpp           built-in ai_adventurers (AI peers)
        |
        +-- ModDev\logs\mod-loader.log
        +-- ModDev\state\mods.json        shared mod state (desktop + F8 menu)
```

There are two mod types:

- **Data mods** put files in `<Game>\dropzone\<VFS path>`. The game reads them
  when it starts with the `--vfs-fs dropzone ...` launch option. Examples:
  tuning values, scripts, textures, shaders.
- **Built-in mods** have `"builtin": "<id>"` in `mod.json` and no files. The DLL
  checks `Store().IsBuiltinEnabled("<id>")` every frame and runs its own code.
  Examples: `god_mode`, `ai_adventurers`.

The F8 menu and the desktop Mod Manager keep separate state files. Use one
manager for a mod at a time.

## What we know about the game

- **Engine:** Avalanche APEX. The game executable is a 64-bit Windows PE
  (`GenerationZero_F.exe`, image base `0x140000000`, about 43 MiB).
- **No scripting VM.** Generation Zero has no Lua/Python/JS runtime. Its "scripts"
  are GraphLib 0.31.0.5 node graphs stored as ADF (`.graphc`, 157 files). They
  are data, not code.
- **No human combat AI.** Machines have `ai\tuning\*.aitunec` brains. Humans
  have models, rigs, animations and player controllers, but no human combat
  brain. A human fighter mod must write the brain in the DLL.
- **Multiplayer is co-op, max 4 players.** `CNetworkPlayerManager` stores one
  local player plus 3 remote entries. The list is inline in the manager object
  and cannot be enlarged with a simple count write.
- **World simulation follows players in that list.** The game streams and runs
  machine AI around players registered in `CNetworkPlayerManager`. A hidden
  player entity is not enough: robots stay dormant around it.
- **Player character entity:** `tp_player_character.epe` already has the
  third-person animation layers (`animation_layer_0..5`), skeleton, inventory
  and `CCharacter`. Spawn that entity through `CPlayerSpawnManager::SpawnPlayer`
  and you get a real player body.
- **HUD marker display is separate from the player list.** The HUD marker draw
  (`0x140C23EF0`) skips entries whose `CNetworkPlayer::m_isLocal` byte
  (`+0x130`) is nonzero, but the rest of the game expects peers to have
  `m_isLocal == 0`. The fix is to change that byte only during the HUD call.
- **Data formats:** 89,154 unpacked files, 77 extensions, all classified.
  ImprovisedGZ Studio 1.0.0 has a `Decompile All...` window that unpacks and
  decodes everything from the game install into readable files, with no game
  files or DECA database needed.

## Conventions used in these docs

- `Steam` means the Steam build; `Store` means the Microsoft Store build.
- Addresses like `0x1409F3B80` are **RVA-style absolute addresses for build
  17040772 at base `0x140000000`**. Add the module base offset if the exe loads
  elsewhere (`offset = actual_base - 0x140000000`).
- `+0x130` means a byte/field offset from the start of the named object.
- **[C]** = confirmed in code, disassembly or a run log. **[V]** = verify before
  relying on it.
- Code snippets are extracts. The complete working code is in
  `apps/gz-mod-loader/src/`.
