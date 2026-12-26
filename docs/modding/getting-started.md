# Getting Started: Install, Build, Logs

- **Status:** Active (written 2026-12-22, updated 2026-12-26)
- **Game build:** `17040772` (Steam)
- **Loader version:** `0.9.217`

## 1. Install from the package

The release package has the installer, the loader DLL, the built-in mods and
ImprovisedGZ Studio. It needs no Python and no compiler.

1. Extract the package anywhere.
2. Close Generation Zero.
3. Run `Install GZ Mods.cmd` and select the game folder (the folder with
   `GenerationZero_F.exe` and `archives_win64`).
4. Set the Steam launch option in section 3 for data mods.

The installer backs up any file it replaces and links ImprovisedGZ Studio to
the game folder in `%APPDATA%\ImprovisedGZStudio\config.json`.

## 2. Folder layout (source tree)

All paths below are relative to the game root. The game root is the folder
that holds `GenerationZero_F.exe`. Nothing in the tools assumes a fixed drive.

| Path | What it is |
|---|---|
| `GenerationZero_F.exe` | The game. Never edit it. |
| `archives_win64\` | Game archives. Never edit them. |
| `dropzone\` | Loose-file override folder. Data mods live here. |
| `xinput9_1_0.dll` | The installed ImprovisedGZ Loader proxy DLL (optional). |
| `ModDev\` | Source repository: code, docs, scripts, mods and state. |
| `ModDev\apps\gz-mod-loader\` | C++ loader DLL source. |
| `ModDev\apps\gz-asset-studio\` | Python studio source and Mod Manager. |
| `ModDev\mods\<name>\mod.json` | A folder mod. |
| `ModDev\mods\<name>.zip` | A zip mod. |
| `ModDev\state\` | Deploy and install state. Not in git. |
| `ModDev\backups\` | Backups of replaced files. Not in git. |
| `ModDev\logs\mod-loader.log` | Loader log. The main debugging tool. |
| `ModDev\extracted\`, `ModDev\decoded\` | Local unpacked/decoded data. Never commit. |

## 3. Steam launch option for data mods

Data mods in `dropzone\` are ignored unless the game starts with the dropzone
VFS option. In Steam: **Generation Zero > Properties > Launch options**:

```text
--vfs-fs dropzone --vfs-archive archives_win64/initial --vfs-archive archives_win64/supplemental --vfs-archive archives_win64/optional --vfs-fs .
```

The loader checks its own command line. If the option is missing, the log has a
`WARNING: game started without --vfs-fs dropzone` line and the F8 menu shows the
fix. Built-in features (God Mode, AI Adventurers) still work without it.

## 4. Build from source (optional)

### 4.1 Loader DLL

Needs Visual Studio 2022 with the C++ desktop workload and its bundled CMake.
From `ModDev\apps\gz-mod-loader`:

```bash
cmake -S . -B build -G "Visual Studio 17 2022" -A x64
cmake --build build --config Release --target xinput9_1_0
```

Build output: `build\Release\xinput9_1_0.dll` and a copy in `dist\xinput9_1_0.dll`.
The LNK4098 warning about `LIBCMT` is expected. The `gz_store_test` target is a
console test for the mod store; it does not need the game.

**Close the game first.** Install the DLL to the game root as `xinput9_1_0.dll`.
The installer, and **Mod Manager > Install In-Game Menu...** in ImprovisedGZ
Studio, back up an existing DLL and update `ModDev\state\overlay_dll.json`.

### 4.2 Studio and CLI tools

The studio is pure Python 3.10+ with Tkinter. Run `python gz_asset_studio.py`
from `ModDev\apps\gz-asset-studio`, or build the single-file executable with
PyInstaller (`python -m PyInstaller --noconfirm ImprovisedGZStudio.spec`).
The spec needs `ApexPredator` in `tools\apexpredator\` and the built loader DLL.

## 5. First launch checks

Start the game in single-player and open the log:

```bash
tail -f ModDev/logs/mod-loader.log
```

Expected first lines:

```text
ImprovisedGZ Loader 0.9.217 starting
dropzone is mounted by launch options
Hooks installed (Steam build)
Overlay initialized (hwnd=...)
God mode ready (Steam build)
...
```

Useful keys:

| Key | Action |
|---|---|
| F8 | Open/close the mod menu. Toggles data/built-in mods. |
| F6 | Toggle God Mode (`god_mode` built-in mod). |
| F9 | Spawn one missing AI peer when `ai_adventurers` is on. |

## 6. Two ways to make a mod

### 6.1 Data mod (no C++)

1. Make a folder `ModDev\mods\<name>\`.
2. Add `mod.json` with `name`, `title`, `version`, `author`, `description`.
3. Put modified files under `ModDev\mods\<name>\files\<VFS path>`.
4. Enable the mod in ImprovisedGZ Studio or the F8 menu.
5. Restart the game (data files load at startup).

Details: [`data-mods.md`](data-mods.md).

### 6.2 Built-in mod (DLL feature)

1. Make `ModDev\mods\<name>\mod.json` with `"builtin": "<id>"`.
2. Write C++ in `apps\gz-mod-loader\src\`.
3. Call your feature from the per-frame hook (`overlay.cpp` or `gz_ai.cpp`).
4. Build, install the DLL while the game is closed, restart.
5. Toggle the built-in mod in F8 (or with your own hotkey).

Details: [`dll-loader.md`](dll-loader.md) and
[`guides/creating-a-dll-feature.md`](guides/creating-a-dll-feature.md).

## 7. Testing loop that works

1. Edit code or mod files.
2. For a DLL change: build, close game, copy DLL, start game.
3. Start a dedicated save.
4. Trigger the feature.
5. Read the log for your own tagged lines.
6. If it crashed: find the last log line. That is usually the failing call.
7. Fix the cause. Do not weaken safety checks to hide the failure.

Logs are appended. The start of each run is marked by the version line, for
example `ImprovisedGZ Loader 0.9.217 starting`.

## 8. Hard-won rules

- **Check every game address at load.** Use `MemOk` and, for hooked or called
  functions, `BytesMatch` with a short prologue signature. Log a clear message
  when the bytes do not match and disable that feature.
- **Wrap game calls and memory access.** Use `__try/__except` for calls that
  can fault. Use `SafeRead`/`SafeWrite` for memory.
- **Never write game code from a data mod.** Data mods stay files. Runtime
  changes belong in the DLL.
- **Wait for async objects.** Entity spawn is asynchronous. Poll the network
  player list and log state before you use a new character pointer.
- **Keep file writes reversible.** Back up before overwrite. Record hashes.
  Never delete unknown files in `dropzone\`.
- **Do not trust one pointer.** Validate vtable or class before you write into
  an object. A bad pointer in the character tick crashes the game.
- **Both managers share `state\mods.json`.** Desktop and in-game menu read and
  write the same state file (old `state\deploy.json` and `state\ingame_mods.txt`
  migrate once). Refresh the desktop app after a change in the F8 menu.
