# ADR-0005: Zip mods, decoded scripts and bulk asset decode

- **Status:** Accepted
- **Date:** 2026-12-19
- **Deciders:** user, agent

## Context

The user asked that model files decode to models, textures and sounds; that scripts
decode to code; and that mods load directly from a zip of scripts and assets, like
STALKER Anomaly or Fallout mods.

Findings on the current build (Steam build 17040772):

- Generation Zero has **no text scripting language**. Scripts are GraphLib 0.31.0.5
  node graphs stored as ADF (`.graphc`, 157 files under `graphs/`). Each graph is an
  instance `Graph` with `Nodes` (class names such as `ONEVENT`, `SENDEVENT`,
  `CHECKTRIGGER`, `ENABLEOBJECT`, `SETFACTION`, `WAITFORDURATION`, `EXPRESSION`
  with a string expression like `x + 1`, and `BYTECODE` bytes), values and pin
  connections. There are no `.lua`, `.py`, `.js` or `.cfx` script files.
- Unpacked inventory (89,154 files): 9,070 `.modelc`, 6,834 `.meshc`, 4,563
  `.hrmeshc`, 16,949 `.ddsc`, 1,789 `.fsb5c`, 132 `.riff` (Wwise FEV events, not
  audio), 157 `.graphc`.
- ApexPredator converts `.modelc` and `.meshc` to GLTF (one process call each, about
  1.5-3 s). `.hrmeshc` exports as JSON plus raw buffers, not GLTF.
- There is no script VM or script compiler for GZ. A Papyrus/GSC-style text script
  runtime would be a large research project.

## Decision

1. **Decode scripts to readable graph listings.** `apps/gz-asset-studio/gz_scripts.py`
   parses the DECA ADF dump of a `.graphc` and writes a readable listing of nodes,
   values and connections (`[node N] CLASS`, `KEY = VALUE`, `PIN -> node ID:CLASS.PIN`).
   GZ Asset Studio opens `.graphc` files in this view. This is a readable decode, not
   original source code; there is no compile back. All 157 graphs are decoded under
   `ModDev/decoded/scripts/`.
2. **Bulk asset decoder.** `apps/gz-asset-studio/examples/bulk_decode.py` decodes
   unpacked files to `ModDev/decoded`:
   - `scripts` `.graphc` -> text listing
   - `textures` `.ddsc` -> PNG
   - `sounds` `.fsb5c` -> WAV (vgmstream)
   - `models` `.modelc`, `.meshc` -> GLTF folder via ApexPredator

   It is resumable via `decoded/decode_manifest.tsv`, supports `--what`, `--limit`,
   `--filter`, `--force`, `--stats` and `--out`. Output is local and git-ignored; it
   contains game-derived data and must never be committed or uploaded.
3. **Zip mods.** A zip in `ModDev/mods/<name>.zip` is a mod. Two layouts:
   - A: `mod.json` at root + `files/<VFS path>` entries (same as a folder mod);
   - B: raw VFS tree (no `mod.json`); every entry is a dropzone path.
   `__MACOSX`, `.DS_Store` and `.bak` are skipped; unsafe paths (`..`, drive letters)
   are skipped. The desktop Mod Manager (`gz_mods.py`, `zipfile`) and the in-game DLL
   (`gz_mods.cpp`, vendored miniz 3.1.0, MIT) read zip entries directly and deploy
   them under the same rules: backup existing dropzone files, record hash/backup in
   state, refuse conflicts and changed files, never modify archives. Zip mods are
   read-only in the managers. The DLL's own `mods` listing includes zip mods; the
   folder mod wins if a folder and a zip share a name.
4. **Script runtime is out of scope for now.** Mods can ship existing `.graphc`
   files (replacement or new graph assets) inside zip or folder mods. A custom text
   script language and VM is not provided and is listed as future research.

## Consequences

- Users can drop a `.zip` of scripts/assets into `ModDev/mods` and toggle it in the
  desktop Mod Manager or the in-game F8 menu, as with other mod managers.
- Zip mods need a rebuild/restart of the game (DLL re-applies enabled mods at start).
- Full texture (~16,949) and model (~15,904) decode runs take several hours; the
  command and resume manifest are ready. The first run decoded all scripts and all
  `.fsb5c` sounds; textures and models were verified on samples only.
- `gz-mod-loader` now includes miniz (MIT) in `deps/miniz`; license kept with source.
