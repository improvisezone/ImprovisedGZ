# Tool Recipes (how *we* use the deciphering lab for GZ)

The machine-readable catalog of tools (versions, sources, install commands, checks, licenses) lives
in [`../../tools/tools.json`](../../tools/tools.json) with human instructions in
[`../../tools/README.md`](../../tools/README.md). Audit the machine with:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\tools-status.ps1
```

This folder holds **recipes**: exact filters, settings, and steps we used with each tool on GZ.
Add a page as soon as a tool is first used in a real experiment.

## Recipe index

| Tool | Recipe page | Status | Used for |
|---|---|---|---|
| Process Monitor | [`procmon.md`](procmon.md) (planned) | Not written | Discovering VFS paths and `dropzone` reads at runtime |
| RenderDoc | [`renderdoc.md`](renderdoc.md) (planned) | Not written | Verifying GPU texture formats, mips, meshes, shaders |
| Ghidra | [`ghidra.md`](ghidra.md) (planned) | Not written | Static RE of `GenerationZero_F.exe`, hash/type functions, AI logic |
| x64dbg | [`x64dbg.md`](x64dbg.md) (planned) | Not written | Dynamic breakpoints and buffer dumps |
| ImHex | [`imhex.md`](imhex.md) (planned) | Not written | Hex survey + `.hexpat` patterns for TAB/ADF/RTPC/textures |
| Kaitai Struct | [`kaitai.md`](kaitai.md) (planned) | Not written | Compiling/validating `.ksy` specs (DECA support specs + ours) |
| Texconv/Texdiag | [`texconv.md`](texconv.md) (planned) | Not written | DDS/BC inspection, conversion, mip checks |
| Cheat Engine | [`cheat-engine.md`](cheat-engine.md) (planned) | Not written | Offline-only runtime value/struct discovery |
| DECA | [`deca.md`](deca.md) (planned) | Not written | Extraction, cross-checking, GLTF/image export |
| Blender | [`blender.md`](blender.md) (planned) | Not written | GLTF import/export, mesh/skeleton inspection |

## Quick reference (to be expanded into recipe pages once verified)

### Process Monitor

1. Run as administrator. Filter: `Process Name is GenerationZero_F.exe`.
2. Also add filter `Path contains dropzone` when testing mods.
3. Capture: launch GZ → main menu → load dedicated test save → quit.
4. Save CSV to `captures\procmon\<label>-<buildid>.csv` (git-ignored).
5. Later: `gzmod trace import <csv>` to extract unique VFS paths and reads from `dropzone`.

### RenderDoc

1. Launch RenderDoc → **Launch Application** → `E:\SteamLibrary\steamapps\common\GenerationZero\GenerationZero_F.exe`.
2. Capture a frame at the main menu or test save (dedicated test save only).
3. Inspect **Texture Viewer** (format, mips), **Mesh Viewer** (vertex layout), **Pipeline State**.
4. Save capture to `captures\renderdoc\<label>-<buildid>.rdc` (git-ignored).
5. Record findings in `docs/formats/` (actual pixel formats, mip chains, binding names).

### Ghidra

1. JDK 21 must be installed and set as `JAVA_HOME` (or Ghidra's launch script finds it).
2. Create a project outside git (`captures\ghidra\`). Import `GenerationZero_F.exe`; default options.
3. Apply known strings from `ModdingDecaArc\deca-main\resources\deca\ghidra_strings\gz.txt`.
4. Put reusable headless scripts in `tools\ghidra_scripts\`; record analysis steps in `docs\tools\ghidra.md`.
5. Candidate targets: archive/TAB loader, hash32/type-id functions, ADF parser/type registry,
   texture format switch, Havok AI behavior tree loader.

### ImHex

- Survey: open the file, check magic, entropy, and strings; create a `.hexpat` under
  `docs\formats\patterns\` once structure is known.
- Never open files straight from the game install for editing; work on copies in `labs\` or `extracted\`.

### x64dbg

- Use on a dedicated offline test save; note module base/ASLR and build ID.
- Set breakpoints on functions identified in Ghidra; dump buffers into `captures\x64dbg\`.
- Save the database (`.dd64`) under `captures\x64dbg\` and summarize findings in `docs\research\`.

### Cheat Engine (offline only)

- For stat/AI value discovery: scan, find the address, use "find what accesses this address".
- Never use in co-op/online sessions; never ship tables/scripts to users.

## Rules for tool usage

- **No game files leave the machine**, and nothing derived from the game is pasted into online tools.
- Record tool version + build ID with every finding.
- Install/update tools only from official sources; update `tools/tools.json` when versions change.
- Keep big captures in `captures/` (git-ignored); put only concise findings in docs.
