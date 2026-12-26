# ImprovisedGZ Studio 1.0.0

Standalone desktop viewer, editor and **all-in-one decompiler** for Generation
Zero files. Point it at a game install and **Decompile All...** unpacks the game
archives and writes readable files (PNG textures, WAV sounds, GLTF models, text
game data and scripts). The app ships no game files: everything is read from the
user's own game install.

It recompiles edited values and images back to game formats, has a Mod Manager
with safe deploy to `dropzone` (including example attribute mods), and a local
AI assistant (Ollama) that reads the selected file and can put edits into the
editor.

Run: `dist\ImprovisedGZStudio.exe` — one self-contained exe with the app, the
bundled data, ApexPredator and the loader DLL inside (or `python gz_asset_studio.py`).

## Decompile All (portable decompiler)

Click **Decompile All...** in the top bar. It needs only the linked game folder
(the folder with `GenerationZero_F.exe` and `archives_win64`). No DECA work
database, no `extracted\game-unpacked` folder and no pre-decoded files are
needed.

1. Pick an output folder. The layout is:
   - `<out>\unpacked\` - raw game files with their VFS paths
   - `<out>\decoded\scripts|textures|sounds|models|data|sarc|riff|gfx|tag0|obc|gdc|text\` - readable files
   - `<out>\decoded\decode_manifest.tsv` - finished rows (the run is resumable)
2. Tick the file types you want and click **Start Decompile**.
3. **Use Unpacked Folder in Main Window** opens the raw files for preview and
   editing. **Open Output Folder** / **Open Unpacked Folder** open Explorer.

The run is resumable and can be stopped at any time. Models take the longest
(hours for all files). Each category can be run on its own.

| Output | From | Form |
|---|---|---|
| `scripts\**\*.graphc.txt` + `.json` + `.adf.txt` | `graphs\*.graphc` | readable graph listing, exact JSON replica, exact ADF dump |
| `textures\**\*.png` | `*.ddsc` | PNG image |
| `sounds\**\*.wav` | `*.fsb5c` | WAV sound (needs vgmstream-cli or ffmpeg) |
| `models\<file>\**\*.gltf` | `*.modelc`, `*.meshc` | GLTF model with textures (uses the bundled ApexPredator) |
| `data\**\*.txt` | ADF / ADFB / RTPC data | exact DECA-style text dump |
| `sarc\`, `riff\`, `gfx\`, `tag0\`, `obc\`, `gdc\` | those containers | readable summary text |
| `text\**` | `*.txt`, JSON, text assets | plain text / pretty JSON |

How it works without the game files or the DECA database:

- `resources\gz_vfs_index.tsv.gz` (about 1.5 MB) lists every unpacked file
  (VFS path, DECA type, size) and the archive offset slices that hold its bytes.
  `gz_unpack.py` reads those slices from `<Game>\archives_win64` and from the
  unarchived files in the game folder (for example `Shaders_F.shader_bundle`).
  SARC containers are decompressed (AAF/zlib) on the way.
- `resources\gz_adf_types.pkl.gz` holds the ADF type definitions (schema).
- `resources\gz_strings.jsonl.gz` holds hash-to-name tables for readable values.
- `gz_plain.py` decodes ADF, ADFB and RTPC directly from raw bytes with the
  vendored DECA parsers, the bundled schema and the typedefs embedded in
  `GenerationZero_F.exe`.
- `gz_decompile_all.py` runs unpack + decode with progress, resume and stop.

These three resource files hold names, schemas and offsets only. They contain
no game content. Rebuild them from a machine with the DECA database:

```
cache\venv-deca\Scripts\python.exe apps\gz-asset-studio\examples\build_portable_index.py
```

Command line (same engine):

```
python gz_decompile_all.py --game "<Game folder>" --out "<output folder>" --what all
python gz_decompile_all.py --what textures --filter ui --limit 20
python gz_decompile_all.py --unpack-only
```

Viewing without the DECA database: when `ModDev\cache\deca-work\gz` is absent,
the main window still decodes ADF, ADFB, RTPC and `.graphc` files from the raw
file with the bundled schema (read-only). Editing values and compiling back to
game binaries still needs the DECA database; textures, models, sounds and text
editing work without it.

Sound decoding needs `vgmstream-cli` or `ffmpeg` installed on the machine
(`winget install vgmstream.vgmstream` or `winget install Gyan.FFmpeg`). Models
need `ApexPredator.exe`, `hashes.db` and `modules` in `apexpredator\` next to the
exe. The single-file `dist\ImprovisedGZStudio.exe` has them inside; in a source tree
they are found in `tools\apexpredator`.

Use **Game Folder...** to link the Generation Zero install folder (the folder with
`GenerationZero_F.exe` and `archives_win64`). The linked path is saved in
`%APPDATA%\ImprovisedGZStudio\config.json`; it does not depend on where the app is
installed. The Mod Manager then uses `<Game>\ModDev\mods` and
`<Game>\dropzone`.

It finds these automatically, or uses the linked game folder:
- the unpacked files: `extracted\game-unpacked` (choose any folder with Open Folder...)
- the DECA database: `cache\deca-work\gz` (for readable data dumps)
- the game archives: `archives_win64` (for conversions)
- ApexPredator: `tools\apexpredator` or the copy in the dist folder
- ModDev folder and game folder (for mods and dropzone)
- vgmstream-cli (winget), ffmpeg (winget) for sound
- Ollama (installed, or set `OLLAMA_EXE` / `OLLAMA_MODELS`)

## File types

| Files | Viewer / editor |
|---|---|
| `.ddsc`, `.dds`, `.png`, `.jpg`, `.bmp` | Texture preview and image edits. Save as PNG or DDS. For `.ddsc`: **Save As DDSC...** and **Overwrite Original** recompile the edited image back to `.ddsc` (BC1, BC2, BC3, BC4, BC5, RGBA8, RG8, R8, RGBA16F; BC7 and cubemaps are not supported). |
| `.gltf`, `.glb` | Shaded model preview with Blender. Export GLTF or GLB. Open in Blender. |
| `.modelc`, `.meshc` | Converted to GLTF and previewed. Export GLTF or GLB (single file with geometry and textures inside). Open in Blender. |
| `.graphc` | Script graph with a view drop-down: **Node graph editor** (canvas: add/delete nodes and connections, edit values and strings, compile the whole graph), **Readable graph** (nodes, values, pin connections) and **Exact editable ADF data** (DECA dump; value and existing-connection edits compile back). See **Scripts** below. |
| `.ban` | Animation viewer: skeleton preview (GIF), duration, frames, channels, bones. Choose skeleton, open in Blender to play, save GLTF. |
| `.fsb5c` (sound) | Sound viewer: decodes to WAV with vgmstream, shows the waveform, Play/Stop, Export WAV. Also `.wav`, `.ogg`, `.mp3`, `.flac` (ffmpeg for non-WAV). |
| `.fmod_bankc`, `.riff` (FMOD bank) | Sound viewer for FMOD Studio banks (`.riff` files that hold an FSB5 sample bank): lists every sound in the bank by name and length (pick one in the drop-down), decodes the chosen sound to WAV with vgmstream, shows the waveform, Play/Stop, Export WAV (file name = sound name). Other `.riff` files show the RIFF/FEV chunk summary. |
| `.adf`, `.modelc`, `.meshc`, `.hrmeshc`, `.mdic`, `.effc`, `.trim`, `.vmodc`, `.streampatch`, `*tunec`, `*attribsc`, `.shader_bundle`, `.bin` (data) | Exact text dump (ADF or RTPC) chosen by the real DECA file type. Edit values, then **Compile & Save As...** or **Compile & Overwrite Original** writes a real game binary. Files with DECA type `adfb` (sub-instances of `gdc/global.gdc.DECA`, e.g. `.sattribsc`) show a read-only exact dump. ADF typedefs embedded in `GenerationZero_F.exe` are loaded automatically, so `.sattribsc`, `.wtunec`, `.bmp_datac` and most ADFB files decode; 60 ADFB files whose type is not defined anywhere show a generic summary. Hex editor for raw bytes. |
| `.rtpc`, `.epe`, `.blo`, `.afsmb`, `.asb` | Readable text dump (RTPC) from DECA. Edit property values, then compile to a real `.rtpc` binary. Hex editor for raw bytes. |
| `.ban`, `.bsk`, `.pfs`, `.pfxc`, `.tag0`, `.brd`, `.physicsc` | Havok TAG0 summary: header, SDK version, sections, Havok classes, names. Save as text. (`.ban` also opens the animation viewer.) |
| `.sarc` | SARC archive summary: header and full entry table (index, kind, offset, length, path). Save as text. |
| `.gfx`, `.cfx` | Scaleform GFX summary: tags, exported/ActionScript names, external images, strings. Save as text. |
| `.obc` | OBC occluder table: version, row count, 20 float32 values per row. Save as text. |
| `.deca`, `.gdc` | Global data container summary: header words and strings. Save as text. |
| `.riff` | RIFF/FEV chunk tree, FSB5 offsets, strings; bank files open in the Sound viewer. |
| `.txt`, `.tsv`, `.csv`, `.json`, `.xml`, `.md`, `.ini`, `.cfg`, `.log`, `.yaml`, `.yml` | Text editor. Save and Save As (`.bak` copy on Save). |
| All other files | Hex viewer and byte editor: set byte, find text, Save, Save As. |

## Recompile / repack (Compile buttons)

No public tool can write these game formats, so the app has its own packers
(`gz_pack.py`). They are patch based: the original file is the base, and only
the values you changed are written back at their original offsets.

- **ADF** (`.graphc`, `*.tunec`, `.effc`, `.modelc`, ...): edit numbers, floats,
  enums (number or member name), bitfields (0/1), string hashes (hash number in
  hex), strings (same length or shorter), primitive array items, and fields of
  existing connections.
- **RTPC** (`.rtpc`, `.epe`, `.blo`, `.afsmb`, `.asb`): edit the value after
  `=`: u32, f32, vec/mat, strings (same length or shorter), object ids, events,
  and array items (array length must stay the same). Node and property names
  and the line structure must not change.
- **Textures** (`.ddsc`): edit the image, then compile. The original size, DXGI
  format, header flags and stored mip levels are kept. If the original texture
  keeps its big mips in separate `.atx` files (flag 1), the compiled `.ddsc`
  gets the complete mip chain inside the file and the ATX flag is cleared.
- **Compile & Save As...** writes the compiled binary to a path you choose.
- **Compile & Overwrite Original** makes a `.bak` copy of the unpacked file and
  writes the compiled binary there. Then select the file in the main window and
  use **Add Selected File** in the Mod Organizer to copy it into a mod, and
  **Deploy Mod** to put it in `dropzone`.
- `.graphc` graphs use a separate structural writer (`gz_graph.py`): the **Node graph editor** adds
  and removes nodes, connections and values and compiles the whole graph, so strings can grow and
  the node array can change size.
- Not supported: adding/removing properties, fields or array items in other ADF files,
  or graph connections in the patch-based **Exact editable ADF data** view; pointer values; compiling ADFB sub-instances (DECA type
  `adfb`, 622 files, including `.sattribsc` and some `*tunec`/`.bin` under
  `editor\entities`); Havok TAG0 files (`.ban`, `.bsk`, ...); SARC/GFX/OBC/GDC
  writing; mesh geometry; BC7 textures. Game archives (`archives_win64`) are
  never changed; mods only deploy to `dropzone`.

## Scripts (`.graphc`)

Generation Zero has no text scripting language. Its scripts are GraphLib 0.31.0.5
node graphs stored as ADF files (`.graphc`): nodes with class names
(`ONEVENT`, `SENDEVENT`, `CHECKTRIGGER`, `ENABLEOBJECT`, `SETFACTION`, ...), values
and pin connections. `gz_scripts.py` decodes each graph to readable text:

```
[node 2] ONEVENT
    NAME = "[RECEIVE] Set Player Faction"
    EXPOSE = true
    RECEIVED -> node 1:SETFACTION.ENABLE
```

Open a `.graphc` in the main window. Pick a view in the drop-down:

- **Node graph editor** (default) — a node canvas with values and connections. Click a node to
  edit its values in the side panel. Drag nodes to move them. Click an output pin (blue, right
  edge) then an input pin (green, left edge) to add a connection; Esc cancels. Select a node or
  a connection line and press Delete (or use the side panel buttons) to remove it. Use **- / + /
  Fit** or Ctrl+wheel to zoom, middle-drag or scroll bars to pan, **Center Sel.** to center the
  selected node. The **Find** box searches class, node id (`#16`), values and pins; Enter, **Next**
  and **Prev** jump to matches. **Nodes...** opens a searchable list of all nodes to jump to.
  **Add Node...**
  inserts any of the 162 node classes from `resources/graphc_catalog.json`, with the usual
  values, default values, enum/hash choices and pin names found in the shipped graphs; search it
  by class, value, pin or type, optionally sorted by use count. **Apply
  Values** stores edits. **Compile & Save As...** / **Compile & Overwrite Original** (top bar)
  validate and write the whole graph with `gz_graph.serialize`; the overwrite makes a `.bak`
  copy. Strings can be longer, and nodes/connections can be added or removed.
- **Readable graph** — the listing above, with header, events, variables and connections.
- **Exact editable ADF data** — the DECA ADF text dump. Edit values or existing
  connection fields, then **Compile & Save As...** or **Compile & Overwrite Original**.
  The compiled graph can be copied into a mod.

The bulk decoder writes three files for each graph under
`decoded\scripts\graphs\`: `<name>.graphc.txt` (listing), `<name>.graphc.json` (exact
structured replica with every node, value, raw hash/number/string/vector/bytecode and
connection), and `<name>.graphc.adf.txt` (exact editable ADF dump). All 157 graphs are
decoded. This is a readable decode of the node graph, not original source code; there
is no script VM or compiler for a new text language. See
`docs\formats\graphc.md` for the full GraphLib 0.31.0.5 spec.

## Bulk decoder (`examples\bulk_decode.py`)

Decodes game files into plain formats under `ModDev\decoded`:

| `--what` | Input | Output | Count |
|---|---|---|---|
| `scripts` | `graphs\*.graphc` | `decoded\scripts\graphs\*.graphc.{txt,json,adf.txt}` | 157 |
| `textures` | `*.ddsc` | `decoded\textures\**\*.png` | 16,949 |
| `sounds` | `*.fsb5c` | `decoded\sounds\**\*.wav` | 1,789 |
| `models` | `*.modelc`, `*.meshc` | `decoded\models\<file>\**\*.gltf` | 15,904 |
| `data` | ADF/RTPC data files (all extensions, by DECA type) | `decoded\data\**\*.txt` exact ADF/RTPC dump (fallback summary if the DECA type is missing) | 28,258 |
| `sarc` | `*.sarc` | `decoded\sarc\**\*.txt` archive index | 7,552 |
| `riff` | `*.riff` | `decoded\riff\**\*.txt` chunk summary | 132 |
| `gfx` | `*.gfx`, `*.cfx` | `decoded\gfx\**\*.txt` tag summary | 82 |
| `tag0` | `*.ban`, `*.bsk`, `*.pfs`, `*.pfxc`, `*.tag0`, `*.brd`, `*.physicsc` | `decoded\tag0\**\*.txt` Havok summary | 8,582 |
| `obc` | `*.obc` | `decoded\obc\**\*.txt` float table | 636 |
| `gdc` | `*.deca`, `*.gdc` | `decoded\gdc\**\*.txt` header/string summary | 1 |
| `text` | `*.txt`, `*.json`, `*.fmod_sbankc` | `decoded\text\**` plain text / pretty JSON | 4,505 |

```
cache\venv-deca\Scripts\python.exe apps\gz-asset-studio\examples\bulk_decode.py --what scripts
cache\venv-deca\Scripts\python.exe apps\gz-asset-studio\examples\bulk_decode.py --what all
```

Options: `--limit N` (test a few), `--filter text` (only matching paths), `--force`
(redo), `--stats` (counts only), `--out DIR`. Finished rows go to
`decoded\decode_manifest.tsv`; the run is resumable and skips files already done.
Errors are recorded in the manifest and do not stop the run.

Notes: `.riff` files are FMOD FEV banks with an FSB5 sample bank; the Sound viewer
decodes their streams, and bulk `riff` writes the readable chunk summary. `.hrmeshc`
files (4,563) are raw mesh buffers; ApexPredator writes JSON and buffers for them,
not GLTF. Textures take about 1-3 s each and models about 1-3 s each, so a full
texture or model run takes hours; run it in the background or with
`--filter`/`--limit`.

Coverage audit: `examples\decompile_audit.py` reads the unpacked manifest and
`gz_decompile.classify` and prints one row per extension + DECA type (count, decoder
kind, readable form, edit form). `--out decoded\decompile_coverage.tsv` writes the
table; `--only-missing` lists rows with no exact writer. Current result: 89,154
files, 77 extensions, 0 unknown. See `docs\research\decompile-coverage-17040772.md`.

Vendored DECA patch: `vendor\deca\db_types.py` opens the SQLite database with
`check_same_thread=False`. The app decodes each opened file on a new worker
thread. Without this patch, the second readable file opened in a session failed
with a SQLite thread error and showed "Cannot decode this file to readable text".
All DECA calls are serialized by one lock (`gz_backends._deca_lock`).

## Mod Manager (Mods... button)

- Mods are stored in `ModDev\mods\<name>\`: `mod.json` (title, version, author,
  description) and `files\<VFS path>`.
- **Built-in mods**: a folder mod with `"builtin"` in `mod.json` (for example
  `ModDev\mods\god_mode`, title **God Mode (F6)**) is an in-game loader feature
  with no files to deploy. It is listed in the Mod Manager with a note; enable it
  in the in-game F8 menu or press **F6** in game. The desktop Enable button
  refuses it with a message.
- **Zip mods**: a `.zip` file in `ModDev\mods\` is a mod too (read-only, listed
  as `Zip mod`). Two layouts are accepted: (A) `mod.json` at the zip root plus
  `files\<VFS path>` entries (same as a folder mod), or (B) no `mod.json`: every
  entry is a VFS path (`graphs\...`, `textures\...`, `ai\...`, `editor\...`) like a
  game data folder. `__MACOSX`, `.DS_Store` and `.bak` entries are skipped. The
  zip name (without `.zip`) is the mod name. Enable/disable works like folder mods
  with the same backups, hashes and conflict rules. Zip mods cannot be edited in
  the app; change the zip and click Refresh.
- The Mod Manager window lists each mod with its state: `disabled` or `enabled`
  (in `dropzone`). Select a mod to see its title, description, files and log.
- **Required Steam launch option:** the game reads `dropzone\` only when Steam
  launches Generation Zero with
  `--vfs-fs dropzone --vfs-archive archives_win64/initial --vfs-archive archives_win64/supplemental --vfs-archive archives_win64/optional --vfs-fs .`
  (Generation Zero > Properties > Launch options). Without it, deployed files are
  present but the game ignores them. The in-game menu (F8) shows a warning when
  the option is missing.
- **Enable (Deploy)** copies the mod files to `<Game>\dropzone\<VFS path>`.
  Existing dropzone files are backed up to `ModDev\backups\<time>-<mod>\` first.
  Ownership, hashes, backup paths and the enabled flag go to
  `ModDev\state\mods.json` (shared with the in-game F8 menu). Old
  `state\deploy.json` and `state\ingame_mods.txt` files are migrated once.
- **Disable (Undeploy)** restores backups or removes only files recorded in the
  state. It refuses if a deployed file was changed, unless you confirm force.
- **Enable All / Disable All** enable or disable every mod in the list. Mods that
  conflict on the same file are skipped and the reason is written to the log.
- **New Mod...** creates a mod. Select a file in the main window, select a mod,
  then **Add Selected File** copies it into the mod with its game path.
- **Add Example Mods** rebuilds the four example attribute mods (see below) into
  `ModDev\mods` and shows them in the list.
- **Install In-Game Menu...** copies the ImprovisedGZ Loader DLL (`xinput9_1_0.dll`)
  into the game folder (existing file backed up to `ModDev\backups`, state in
  `state\overlay_dll.json`). **Remove In-Game Menu** restores or deletes it.
  Close the game first. The header shows the menu DLL state.
- Unknown files in `dropzone` are never deleted. Two enabled mods cannot own
  the same file at the same time. Game archives are never modified.

## Example mods (basic attribute controls)

The example mods are built by `gz_examples.py` with the recompiler (`gz_pack.py`).
Each one edits a few values in `ai/tuning/*.aitunec`, checks the compiled binary
by decoding it again, and stores a normal mod. Each example changes different
files, so all four can be enabled together.

| Mod | Attribute change |
|---|---|
| `example_companion_medic` | Companion heal: amount 25 -> 100, cooldown 1.0 -> 0.5 s, duration 8.0 -> 4.0 s, threshold 60.0 -> 85.0. |
| `example_scout_damage_x2` | Scout machine damage: `machine_damage_multiplier` 1.0 -> 2.0. |
| `example_hunter_jumps` | Hunter classes A-D: all three melee jump attack chances -> 0.0. |
| `example_rc_signal_range_x2` | Remote control signal: `maximum_signal_range` 300 -> 600, `warning_signal_range` 250 -> 500. |

Source and details: `examples\README.md`. Rebuild from a console:
`cache\venv-deca\Scripts\python.exe apps\gz-asset-studio\examples\build_example_mods.py`.

These mods are data-only (`dropzone` overrides). To manage them inside the game,
install the optional **ImprovisedGZ Loader** DLL with **Install In-Game Menu...** and
press **F8** in game (see below).

## In-game mod menu (ImprovisedGZ Loader DLL)

The in-game menu is a separate opt-in DLL built in `apps\gz-mod-loader`
(`dist\xinput9_1_0.dll`, packed inside `dist\ImprovisedGZStudio.exe` at build time).

- Press **F8** in game to open or close it. The bottom-left hint lines are
  hidden by default; tick **Show key hint bar** or **Show Ballistics status
  line** in the F8 menu to show them (saved in `ModDev\state\overlay_ui.txt`).
- It lists every mod in `ModDev\mods` with an On checkbox, title, file count,
  description and file list. Ticking a mod copies its files into `dropzone`
  (with backup) and records it in `ModDev\state\mods.json`; unticking
  restores/removes only its files. AI tuning changes apply after a game restart.
- Enabled mods are re-applied to `dropzone` at game start.
- The DLL and the desktop Mod Manager share `state\mods.json`: a mod enabled in
  one manager shows as enabled in the other. Close and reopen the desktop app
  (or click Refresh) to see a change made in the F8 menu.
- Built for the current Steam / Microsoft Store game layout; a game update can
  break it. Log: `ModDev\logs\mod-loader.log`. Source and build steps:
  `apps\gz-mod-loader\README.md`. Decision record: `docs\decisions\0003`.
- It does not change game archives and never patches game code. Removing it
  restores the game folder to its earlier state.

## AI Assistant (AI Assist button)

- Uses a local Ollama model (default: `qwen3:4b-instruct-2507-q4_K_M`, about
  2.5 GB; you can choose another in the drop-down).
- **Start Ollama** starts the local server with `OLLAMA_MODELS` set.
- With **Attach selected file** on, the model receives the file name, path,
  size and the readable text / hex bytes shown in the editor.
- **Explain file** asks what the format means and what can be changed. You can
  also type any question.
- **Apply last answer to editor** puts the last fenced `text` code block from
  the answer into the open readable/text editor. The file on disk is not
  changed; review it and save yourself.
- The model runs on this computer. Nothing is sent online.

## Zip mod example

A zip mod for a script change:

```
my_script_mod.zip
  graphs/enemy_set_faction.graphc
```

Or with metadata:

```
my_script_mod.zip
  mod.json                 {"title": "My Script Mod", "version": "1.0"}
  files/graphs/enemy_set_faction.graphc
  files/textures/...ddsc
```

Copy the zip into `ModDev\mods\`, then enable it in the desktop Mod Manager or in
the in-game menu (F8). Folder mods and zip mods cannot share the same name; the
folder mod wins and the zip is skipped.

## Checks

`ImprovisedGZStudio.exe --selftest out.json` runs without a window and checks:
texture decode, ADF and RTPC dumps, recompiling edits back to ADF, RTPC, DDSC
and scripts (string edit round trip), structure-edit rejection, script listing
and JSON replica, readable decoders (SARC, TAG0, RIFF, GFX, OBC, GDC, text,
generic fallback), ADFB `.sattribsc` decode through the exe typedefs, model and
animation conversion, animation GIF preview, sound decode, the portable
decompiler (bundled VFS index, archive extraction, ADF dump from raw bytes,
readable output for data, texture, script and sound), mod organizer paths,
and Ollama presence.

## Build

```
cache\venv-deca\Scripts\python.exe -m PyInstaller --noconfirm ImprovisedGZStudio.spec
```

The spec builds one packed file, `dist\ImprovisedGZStudio.exe`. It puts
`tools\apexpredator\{ApexPredator.exe,hashes.db,modules}`,
`apps\gz-mod-loader\dist\xinput9_1_0.dll`, `vendor\deca` and `resources` inside
the exe. The exe unpacks them to a temporary folder at start. Build the loader
DLL first so the newest DLL goes in.
