# ImprovisedGZ

Mod loader and asset studio for **Generation Zero** (Avalanche APEX engine, game build `17040772`).

- **ImprovisedGZ Loader `0.9.217`**: opt-in proxy DLL (`xinput9_1_0.dll`) with an
  in-game mod menu (F8) and built-in features.
- **ImprovisedGZ Studio `1.0.0`**: desktop viewer, editor, Mod Manager and
  `Decompile All...` unpacker/decoder in one executable.

This package contains no game files. The tools read the game from your own install.

## Requirements

- Windows 10 or 11, 64-bit.
- Generation Zero, game build `17040772`. Game updates can move addresses; check the
  loader log after an update.
- Steam launch option for data mods (see below).

## Install

1. Extract this folder anywhere, for example `D:\ImprovisedGZ`.
2. Close Generation Zero.
3. Run `Install GZ Mods.cmd` and select your game folder (the folder with
   `GenerationZero_F.exe` and `archives_win64`).
4. Set this launch option in Steam (Generation Zero > Properties > Launch options):

   ```text
   --vfs-fs dropzone --vfs-archive archives_win64/initial --vfs-archive archives_win64/supplemental --vfs-archive archives_win64/optional --vfs-fs .
   ```

   The game reads `dropzone\` only with this option. Without it, data mods do nothing.
   Built-in features (F6, F8) work without it. `Start Game with Mods.cmd` starts the game
   with these options.

The installer copies the loader DLL to the game folder, copies the built-in mods to
`<Game>\ModDev\mods`, creates `<Game>\ModDev\{logs,state,backups}` and `<Game>\dropzone`,
and links ImprovisedGZ Studio to the game folder. Existing files with the same name are
backed up first. Game archives are never changed.

## Use

- **In game:** press **F8** to open the mod menu, **F6** for God Mode, **F9** to spawn an
  AI Adventurer, **F11** for Debug Visuals. Tick a mod to enable it. Some mods apply after
  a game restart.
- **ImprovisedGZ Studio:** run `ImprovisedGZStudio\ImprovisedGZStudio.exe`. Use
  **Game Folder...** to change the linked game folder, **Mods...** for the Mod Manager,
  and **Decompile All...** to unpack `archives_win64` into readable scripts, textures,
  sounds, models and data. No game files or DECA database are needed.
- **Log:** `<Game>\ModDev\logs\mod-loader.log`.

Optional tools, installed separately: `vgmstream-cli` or `ffmpeg` for sound preview,
Ollama for the AI assistant (`OLLAMA_EXE` and `OLLAMA_MODELS` set the paths).

## Included mods (off until enabled)

| Mod | Feature |
|---|---|
| `ai_adventurers` | AI Adventurers (F9 spawns an AI test human) |
| `ballistics` | Bullet drop and drag |
| `debug_visuals` | Debug Visuals (F11 perception overlay) |
| `dynamic_hud` | Dynamic HUD (F8 timeout slider) |
| `fov_unlock` | FOV Unlock (60-140 degrees) |
| `god_mode` | God Mode (F6 toggle) |
| `hunger_fatigue` | Hunger & Fatigue meters |
| `lean` | Lean (Q/E camera lean) |
| `loot_scatter` | Extra loose pickup items in the world |
| `shader_tuner` | Shader Tuner sliders (needs `shader_fx`) |
| `stash_per_base` | Disable Stash (hides the shared stash while on) |
| `vault` | Vaulting (V) |
| `vehicle_fpv` | Vehicle First-Person Camera |
| `wind_shockwave` | Wind Shockwave slider (needs `shader_fx`) |

Mod on/off state is shared between the F8 menu and the Studio Mod Manager in
`<Game>\ModDev\state\mods.json`.

## Package layout

| Path | Contents |
|---|---|
| `ImprovisedGZStudio\ImprovisedGZStudio.exe` | ImprovisedGZ Studio, single executable |
| `loader\xinput9_1_0.dll` | ImprovisedGZ Loader |
| `ModDev\mods\` | Built-in loader mods |
| `docs\` | User guides, modding guides, plugin API, best practices, address table and format specs |
| `THIRD_PARTY_NOTICES.md` | Credits and license notes |
| `Install GZ Mods.cmd`, `install.ps1` | Installer |
| `Start Game with Mods.cmd`, `start-game.ps1` | Optional launcher with the VFS options |

## Build from source

`ImprovisedGZStudio\ImprovisedGZStudio.exe` is attached to GitHub Releases and is not tracked in git.
The studio source is in `apps\gz-asset-studio\`; the loader DLL is in `loader\`. Rebuild the exe with:

```powershell
powershell -ExecutionPolicy Bypass -File build-studio.ps1
```

The script creates `.venv-studio`, installs `apps\gz-asset-studio\requirements.txt`, and runs PyInstaller
with `ImprovisedGZStudio.spec`. It needs Python 3.12 and ApexPredator (`ApexPredator.exe`, `hashes.db`,
`modules\`) in `tools\apexpredator\`, or pass `-ApexPredatorDir <path>`. See
`apps\gz-asset-studio\README.md` for details.

## Remove

- Disable mods in the F8 menu or the Studio Mod Manager, or click **Remove In-Game Menu**
  in the Studio Mod Manager to restore or delete `<Game>\xinput9_1_0.dll`.
- Backups are in `<Game>\ModDev\backups\`.
- To remove everything, disable all mods, remove the in-game menu, then delete
  `<Game>\ModDev` and `<Game>\xinput9_1_0.dll`.

## Docs and credits

Start with [`docs/README.md`](docs/README.md). Third-party credits and licenses are in
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md). This project code is MIT licensed; see
[`LICENSE`](LICENSE).

Single-player/offline use only. Do not include game files or game-derived data in mod
packages you share.
