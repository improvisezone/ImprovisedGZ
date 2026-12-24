# Decompilation coverage and exact replicas (build 17040772)

- **Date:** 2026-12-20
- **Game build ID:** `17040772` (Steam)
- **Tools:** `apps/gz-asset-studio/examples/decompile_audit.py`, `bulk_decode.py`,
  `gz_decompile.py`, `gz_scripts.py`, `gz_pack.py`, DECA b616, GZ Asset Studio 0.9.0
- **Goal:** every unpacked file type has a readable form; script and data types have a near-exact,
  editable replica where the format allows it.
- **Hypothesis:** ADF, RTPC, DDSC, GraphLib and text files cover most of the build; the remaining
  containers (SARC, TAG0, GFX, RIFF/FEV, OBC, GDC) can be decoded to readable indexes/summaries and
  edited as raw bytes.

## Census result

`decompile_audit.py` classified all **89,154** files in `extracted/game-unpacked/_manifest.tsv`
(77 extensions, 78 extension + DECA type rows): **0 unknown**.

| Decoder kind | Files | Readable form | Edit form |
|---|---:|---|---|
| ADF data (`adf`, `adf0`, `adf5`, tunec/attribsc family, `.mdic`, `.streampatch`, `.effc`, `.trim`, `.vmodc`, ...) | 21,640 | DECA exact ADF text | value edits compile back (gz_pack); ADFB sub-instances are read-only (622/622 decode) |
| Models (`modelc`, `meshc`, `hrmeshc`) | 20,467 | GLTF folder via ApexPredator (`.modelc`, `.meshc`); raw buffers/JSON for `.hrmeshc` | view/export; hex edit or external authoring tool |
| Textures (`ddsc`, `dds`, `bmp`) | 16,955 | image decode to PNG | image editor; DDSC recompiles back (BC1–BC5, RGBA8, RG8, R8, RGBA16F) |
| Havok TAG0 (`ban`, `bsk`, `pfs`, `pfxc`, `tag0`, `brd`, `physicsc`) | 8,582 | TAG0 summary: header, SDK version, sections, Havok classes, printable names; `.ban` also animation viewer | summary read-only; hex edit |
| SARC archives | 7,552 | archive header + full entry table (index, kind, offset, length, path) | entry index/extract; hex edit |
| RTPC data (`rtpc`, `epe`, `blo`, `afsmb`, `asb`, 78 `.bin`) | 6,618 | DECA exact RTPC text | property value edits compile back (gz_pack) |
| Text (`txt`, `.fmod_sbankc`, JSON pretty-print) | 4,505 | plain text / pretty JSON | text editor |
| Audio (`fsb5c`) | 1,789 | WAV via vgmstream | view/export WAV; hex edit |
| OBC occluder tables | 636 | version, row count and 20 float32 values per row | summary/table read-only; hex edit |
| Scripts (`.graphc`) | 157 | readable graph listing + exact JSON replica + exact ADF dump | exact ADF dump compiles value edits back (gz_pack) |
| RIFF/FEV containers (`riff`) | 132 | RIFF form, chunk tree, FSB5 offsets, strings | chunk summary; hex edit (`.riff` banks open in the Sound viewer) |
| Scaleform GFX/CFX | 82 | header, frame info, tags, exported names/ActionScript names, external images, strings | summary read-only; hex edit or Flash/GFX tool |
| FMOD banks (`.fmod_bankc`) | 38 | bank stream list + WAV decode | pick stream, view/export WAV; hex edit |
| GDC/DECA global container (`gdc/global.gdc.DECA`) | 1 | header words, strings | summary read-only; hex edit |
| **Total** | **89,154** | | |

Exact text writers cover **49,253** files (ADF/ADF0/ADF5 values, RTPC values, DDSC images, script
ADF dumps, text). **622 of 622** ADFB sub-instances decode to an exact read-only dump after the
last 15 type layouts were recovered from raw data; none use a generic summary. The remaining
**39,279** files have a readable view and/or media viewer plus raw hex editing.

Generated machine-readable table: `decoded/decompile_coverage.tsv` (local, git-ignored; regenerate
with `decompile_audit.py --out decoded\decompile_coverage.tsv`).

## What changed

- `gz_decompile.py` (new): classifies every extension/DECA type and produces readable text for
  SARC, TAG0/Havok, RIFF/FEV, Scaleform GFX/CFX (Kaitai parser + fallback), OBC, GDC/DECA, text
  (JSON pretty-print) and a generic binary summary fallback.
- `gz_scripts.py`: exact per-value parsing (hashes, raw numbers/strings/vectors/bytecode), graph-level
  event/variable summary, and `decode_graph_json` exact JSON replica. Every `.graphc` now decodes to
  `.txt` + `.json` + `.adf.txt` (exact editable replica).
- `gz_pack.py`: fixed ADF string patching. The writer now keeps the stored absolute string offset
  metadata unchanged and writes in place, allowing same-length or shorter strings and rejecting
  longer strings. Previously a string edit rewrote the offset field and produced a corrupt value.
- `gz_decompile.py` / `gz_backends.py`: load ADF typedefs embedded in `GenerationZero_F.exe`
  (`exe_adf_types`) and merge them into the DECA type map (`exe_types_added=638`). Add
  `recovered_adf_types()` with synthetic typedefs for the last 15 ADFB types, reconstructed from
  the raw `global.gdc.DECA` layouts (descriptor offsets, element strides, scalar ranges). Original
  member names were not stored; recovered members use positional names (`f_<hex offset>`) with
  descriptive names for array/string fields. `labs/gz_unpack_all.py::_adfb_sizes` also uses the
  recovered struct sizes. This fixes `EDecaMissingAdfType` for all ADFB types (622/622 decode).
- `vendor/deca/fast_file.py`: fixed `ff_read_strz` bounds check (`pos < n_buffer` before indexing).
  An out-of-range string offset in an embedded exe ADF caused an access violation during the scan.
- `labs/gz_unpack_all.py`: extract ADFB nodes from the parent container at `parent_offset` with the
  typedef struct size (fallback: gap to next sibling); added `--file-type` filter so only `adfb`
  files can be re-extracted without touching the full 89k-file manifest. Manifest keeps all rows.
- `gz_asset_studio.py` selftest: added checks for script listing/JSON, script edit round trip,
  SARC/RIFF/GFX/TAG0/OBC/GDC/text/generic decoders, and `.sattribsc` ADFB decode.
- `gz_backends.py`: added `DecaText.node_file_type`, `node_kind`, `dump_auto` (type-based ADF/RTPC
  selection so `.bin` RTPC/ADFB files and all data extensions decode by their real type), and a clear
  rejection for compiling ADFB sub-instances.
- `gz_asset_studio.py` 0.9.0: `.graphc` opens with a view selector (**Readable graph** /
  **Exact editable ADF data** with Compile buttons); `.sarc`, `.gfx`, `.obc`, `.deca`, RIFF banks and
  unknown binaries get readable views; `.bin`/data files are routed by DECA file type; ADFB dumps are
  read-only; `.riff` FMOD banks open in the Sound viewer (56 streams found in the sampled bank,
  first stream decoded to 1.12 s WAV at 48 kHz stereo).
- `bulk_decode.py`: new categories `data` (exact ADF/RTPC text, fallback summary if DECA type is
  missing), `sarc`, `riff`, `gfx`, `tag0`, `obc`, `gdc`, `text`; script category now writes three
  files per graph; resumable manifest unchanged.
- `decompile_audit.py` (new): coverage census by extension + DECA type.
- `.gitignore`: `/decoded/` added so decoded game data is never staged.

## Verification evidence

- `py_compile` passed for `gz_scripts.py`, `gz_decompile.py`, `gz_backends.py`, `gz_pack.py`,
  `gz_asset_studio.py`, `bulk_decode.py`, `decompile_audit.py`.
- `bulk_decode.py --what scripts --force`: `ok=157 skip=0 error=0`, elapsed 18.1 s; 471 outputs
  under `decoded/scripts/` (txt + json + adf.txt for each graph).
- Script exact edit on `graphs/host_only_oncreate.graphc`: same-length string edit compiled (1 op)
  and re-decoded with the new text; shorter string edit compiled and re-decoded; longer string
  rejected (`PackError: String too long ... 24 bytes, room for 19 bytes`); untouched graph compiled
  with 0 ops; existing connection `EndNodeId` edit compiled (1 op).
- `DecaText.dump_auto`: `settings/factions.bin` → RTPC 15,653 chars; `settings/charactertypes.bin`
  → RTPC 30,930 chars; `settings/buildcostdata.bin` → ADFB 269,916 chars (read-only dump).
- ADFB extraction and decode: `labs/gz_unpack_all.py --file-type adfb` rewrote all 622 ADFB files from
  the parent `gdc/global.gdc.DECA` at `parent_offset` (type struct size). All 622 extracted slices
  match the parent bytes at their offset; total 9,068,112 bytes (previously each file was a
  ~15.5 MB copy of the whole parent). Manifest keeps 89,154 rows.
- ADFB decode after loading the 638 extra typedefs embedded in `GenerationZero_F.exe` plus the 15
  recovered typedefs: **622 of 622** ADFB files decode with no `EDecaMissingAdfType` errors,
  including **all 313 `.sattribsc`** (`StatusAttributes` with `HealthBonus`, `ArmorParams`, ...),
  108/108 `.wtunec`, 37/37 `.bmp_datac`, 21/21 XLSBook, 12/12 ControlPointSaveData12, all 19
  `.meleetunec`, 11 `.turtunec`, 11 `.mdpc`, 5 `.blurtunec`, 2 `.heattunec`, 2 `.smarttunec`,
  1 `.chargetunec`, 3 `.bpgtunec`, and the six settings files (`animal_groups`, `machine_organs`,
  `disableatdistance`, `location_summary`, `lootcrates`, `machineinterests`). Dump checks for all
  15 new types passed; outputs range from 6,000 chars (small `.turtunec`) to 162M chars
  (`lootcrates`, large nested spawn/crate tree).
- Recovered ADFB typedef check: a headless script decoded all 622 ADFB nodes through
  `DecaText` (`recovered_types_added=75`) with 0 failures; representative dumps for all 15
  recovered types contained the expected structures/values (e.g. `meleetunec` keyframes,
  `mdpc` `machine_ammo_skirm_smg`, `machine_organs` `comp_load01`, `animal_groups` positions,
  `location_summary` `location_island01_n*`, `lootcrates` table names).
- App view check (Tk `mainloop` with `App.show_file`): 17/17 views passed — `.graphc` readable and
  exact ADF views with compile-button state, `.sattribsc` read-only ADFB dump, SARC, GFX, OBC, GDC,
  RTPC compile, `.riff` bank sound view (56 streams), non-bank RIFF chunks, unknown binary summary.
- `--selftest`: exit 0, `ok: true`. New checks all true: script listing + JSON (177 nodes, 376
  connections), script string edit compile/re-decode, SARC, RIFF, GFX, TAG0, OBC, GDC, text, generic
  fallback, and `.sattribsc` ADFB decode (`adfb_exe_types_added=638`).
- Sample decoders: SARC index 158,983 chars; RIFF/FEV chunk tree 23,399 chars; GFX summary 12,269
  chars (61 tags); TAG0 `.ban` summary 8,537 chars (Havok SDK 2016.01.00); OBC 1 row; GDC summary
  53,004 chars; RIFF bank 56 streams, first decoded to 1.12 s WAV.
- `bulk_decode.py --what data --filter ai/tuning --limit 2` wrote exact ADF dumps for
  `companion.aitunec` (38,551 bytes) and `dreadnought_class_a.aitunec` (38,646 bytes).
- `bulk_decode.py --what <category> --limit 1 --force` for `sarc`, `riff`, `gfx`, `tag0`, `obc`,
  `gdc`, `text`: `ok=1 error=0` for each; `gdc/global.gdc.DECA` summary is 53,004 bytes.


## Known gaps and open questions

- **ADFB sub-instances** (`*.sattribsc`, some `*.tunec`, `.bin` with DECA type `adfb`, 622 files)
  live inside the global data container (`gdc/global.gdc.DECA`). The extractor reads them from
  the parent at `parent_offset` with the typedef struct size (`labs/gz_unpack_all.py --file-type
  adfb`); all 622 decode (including all 313 `.sattribsc`). The 15 types with no stored typedef in
  the exe/DB/scanned ADF files now use synthetic typedefs recovered from raw data; original
  member names for those types are not recoverable and use positional names (`f_<hex offset>`).
  These very large settings dumps (`lootcrates` 162M chars, `disableatdistance` 69M chars,
  `machineinterests` 43M chars) are read-only; patching the parent container is not implemented. [V]
- **ADFB data beyond the struct:** ADFB structs can hold absolute offsets into the parent
  container for strings and arrays (for example `equipment.bin`, `bmp_datac`). The extracted file
  contains the fixed struct bytes at the right offset; decode in the app/bulk tools reads the full
  parent buffer, so it still resolves those external strings/arrays. [V]
- **Models:** `.hrmeshc` (4,563) is not GLTF via ApexPredator; model import/authoring is not
  implemented. Model files are readable as exact ADF dumps but not recompiled by the model flow.
  [V]
- **SARC** has a reader/index and extraction helper, no structural repack writer. [V]
- **TAG0/Havok** has a container/name summary only; no Havok binary serializer. [V]
- **GFX/CFX** has a readable tag/string summary; no SWF/GFX writer. [V]
- **OBC, GDC, RIFF/FEV event chunks** are readable, not structurally editable. [V]
- **Textures:** BC7 and cubemaps/volume textures are not supported for recompiling. [V]
- Full `bulk_decode.py --what data|tag0|riff|gfx|obc|gdc|sarc` runs are implemented and
  resumable, but only samples were run in this session; full texture/model decode remains the
  multi-hour job noted in ADR-0005. [V]
- No game behavior test was run in this session; edits were verified by compiling and decoding
  again (round-trip), not in-game.
