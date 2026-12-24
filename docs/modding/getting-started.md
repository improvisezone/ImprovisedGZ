# Getting Started: Tools, Build, Install, Logs

- **Status:** Active (written 2026-12-22)
- **Game build:** `17040772` (Steam)
- **Loader version:** `0.9.130`

## 1. Folder layout

All paths below are relative to the game root. The game root is the folder that
holds `GenerationZero_F.exe` (for example `D:\SteamLibrary\steamapps\common\GenerationZero`).
Paths on your computer can differ; nothing in the tools assumes a fixed drive.

| Path | What it is |
|---|---|
| `GenerationZero_F.exe` | The game. Never edit it. |
| `archives_win64\` | Game archives. Never edit them. |
| `dropzone\` | Loose-file override folder. Data mods live here. |
| `xinput9_1_0.dll` | The installed GZ Mod Loader proxy DLL (optional). |
| `ModDev\` | Git repo for code, docs, scripts, mods and state. |
| `ModDev\apps\gz-mod-loader\` | C++ loader DLL source. |
| `ModDev\apps\gz-asset-studio\` | Python viewer/editor and Mod Manager. |
| `ModDev\mods\<name>\mod.json` | A folder mod. |
| `ModDev\mods\<name>.zip` | A zip mod. |
| `ModDev\state\` | Deploy and install state. Not in git. |
| `ModDev\backups\` | Backups of replaced files. Not in git. |
| `ModDev\logs\mod-loader.log` | Loader log. The main debugging tool. |
| `ModDev\cache\`, `ModDev\extracted\`, `ModDev\decoded\` | Local research data. Never commit. |

## 2. Prerequisites

| Job | Tools |
|---|---|
| Build the loader DLL | Visual Studio 2022 with C++ desktop workload; bundled CMake |
| Run GZ Asset Studio | `ModDev\cache\venv-deca\Scripts\python.exe` or the built exe in `dist\GZAssetStudio\GZAssetStudio.exe` |
| Edit and compile game data | GZ Asset Studio + unpacked files in `ModDev\extracted\game-unpacked` + DECA database in `ModDev\cache\deca-work\gz` |
| Reverse engineering | Ghidra, Python venv (`pefile`, `capstone`), the helper scripts in `ModDev\cache\tmp\` (`gzre.py`, `clsre.py`) |
| Runtime testing | Generation Zero, single-player test save |

Paths on this computer (examples; yours can differ):

- CMake: the `cmake.exe` inside your Visual Studio 2022 install (for example
  `...\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe`)
- Python venv: `ModDev\cache\venv-deca\Scripts\python.exe`
- Game root: the folder with `GenerationZero_F.exe` (the kit installer finds it
  from Steam, or you pick it in the folder dialog)

## 3. First run: build and install the loader

### 3.1 Build

Open Git Bash in `ModDev\apps\gz-mod-loader` and run:

```bash
cmake -S . -B build -G "Visual Studio 17 2022" -A x64
cmake --build build --config Release --target xinput9_1_0
```

Build output: `build\Release\xinput9_1_0.dll` and a copy in `dist\xinput9_1_0.dll`.
A successful build ends with `xinput9_1_0.vcxproj -> ...\Release\xinput9_1_0.dll`.
The LNK4098 warning about `LIBCMT` is expected.

Other targets:

- `gz_store_test`: console test for the mod store (folder/zip/built-in deploy
  logic). It does not need the game.

### 3.2 Install the DLL

**Close the game first.** Check from Git Bash:

```bash
if tasklist | grep -qi GenerationZero; then echo GAME_RUNNING; else echo GAME_CLOSED; fi
```

Install paths (two copies must match):

```bash
cp -f ModDev/apps/gz-mod-loader/build/Release/xinput9_1_0.dll ./xinput9_1_0.dll
cp -f ModDev/apps/gz-mod-loader/build/Release/xinput9_1_0.dll \
  ModDev/apps/gz-asset-studio/dist/GZAssetStudio/_internal/gz-mod-loader/xinput9_1_0.dll
sha256sum ./xinput9_1_0.dll
```

The desktop GUI also has **Mod Manager > Install In-Game Menu...** and
**Remove In-Game Menu**. Those buttons back up an existing DLL and update
`ModDev\state\overlay_dll.json`.

### 3.3 Steam launch option for data mods

Data mods in `dropzone\` are ignored unless the game starts with the dropzone
VFS option. In Steam: **Generation Zero > Properties > Launch options**:

```text
--vfs-fs dropzone --vfs-archive archives_win64/initial --vfs-archive archives_win64/supplemental --vfs-archive archives_win64/optional --vfs-fs .
```

The loader checks its own command line. If the option is missing, the log has a
`WARNING: game started without --vfs-fs dropzone` line and the F8 menu shows the
fix. Built-in features (God Mode, AI Adventurers) still work without it.

### 3.4 First launch checks

Start the game in single-player and open the log:

```bash
tail -f ModDev/logs/mod-loader.log
```

Expected first lines:

```text
GZ Mod Loader 0.9.50 starting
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

## 4. Two ways to make a mod

### 4.1 Data mod (no C++)

1. Make a folder `ModDev\mods\<name>\`.
2. Add `mod.json` with `name`, `title`, `version`, `author`, `description`.
3. Put modified files under `ModDev\mods\<name>\files\<VFS path>`.
4. Enable the mod in GZ Asset Studio or the F8 menu.
5. Restart the game (data files load at startup).

Details: [`data-mods.md`](data-mods.md).

### 4.2 Built-in mod (DLL feature)

1. Make `ModDev\mods\<name>\mod.json` with `"builtin": "<id>"`.
2. Write C++ in `apps\gz-mod-loader\src\`.
3. Call your feature from the per-frame hook (`overlay.cpp` or `gz_ai.cpp`).
4. Build, install the DLL while the game is closed, restart.
5. Toggle the built-in mod in F8 (or with your own hotkey).

Details: [`dll-loader.md`](dll-loader.md) and
[`guides/creating-a-dll-feature.md`](guides/creating-a-dll-feature.md).

## 5. Testing loop that works

1. Edit code or mod files.
2. For a DLL change: build, close game, copy DLL, start game.
3. Start a dedicated save.
4. Trigger the feature.
5. Read the log for your own tagged lines.
6. If it crashed: find the last log line. That is usually the failing call.
7. Fix the cause. Do not weaken safety checks to hide the failure.

Logs are appended. The start of each run is marked by the version line, for
example `GZ Mod Loader 0.9.50 starting`.

## 6. Hard-won rules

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
