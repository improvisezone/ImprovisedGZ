# Shader bundle (`Shaders_F.shader_bundle`)

- **Status:** Verified reader + byte-exact writer (build `17040772`)
- **Date:** 2026-12-21
- **Game build ID(s):** `17040772`
- **Confidence:** `[C]` layout, hashes and byte-exact round-trip checked on the shipped file; `[V]` edited bundle loads from `dropzone` in game (2026-12-22, magenta foliage test)
- **Tool:** `tools/shader_bundle.py` (stdlib Python; uses `fxc` and a DXBC decompiler only for source conversion)

## Summary

`Shaders_F.shader_bundle` (15,149,666 bytes) is an **ADF version 4** file (magic ` FDA`), not a
custom shader container. Its single root instance `ShaderLibrary` holds six arrays of `Shader`
records. Each record has a name, two 32-bit hashes and a compiled DirectX shader blob (`DXBC`,
Shader Model 5.0, compiled by "Microsoft HLSL Shader Compiler 10.1" / shadercompile 35.0.0).

The game runs DirectX 11 on Windows, so the shaders are **DXBC bytecode, not GLSL**. The native
editable source form is HLSL. `tools/shader_bundle.py` decompiles each blob to HLSL, recompiles
edited HLSL with `fxc`, and rebuilds the ADF file.

## Counts on build `17040772`

| Stage array | Profile | Count |
|---|---|---|
| `VertexShaders` | `vs_5_0` | 358 |
| `FragmentShaders` | `ps_5_0` | 1014 |
| `ComputeShaders` | `cs_5_0` | 67 |
| `GeometryShaders` | `gs_5_0` | 11 |
| `HullShaders` | `hs_5_0` | 11 |
| `DomainShaders` | `ds_5_0` | 33 |
| **Total** | | **1494** |

1,284 unique shader names and 1,226 unique blobs (some blobs are identical between shaders, but each
shader keeps its own copy of the bytes).

## ADF wrapper

Little-endian. Offsets inside the data region are relative to `base = instance data offset`
(`0x78` on this file).

### Header (at 0)

| Offset | Size | Type | Meaning |
|---|---|---|---|
| 0x00 | 4 | char[4] | magic ` FDA` (`20 46 44 41`) |
| 0x04 | 4 | u32 | ADF version = 4 |
| 0x08 | 4 | u32 | instance count = 1 |
| 0x0C | 4 | u32 | instance table offset (file-relative) |
| 0x10 | 4 | u32 | typedef count = 4 |
| 0x14 | 4 | u32 | typedef table offset |
| 0x18 | 4 | u32 | string-hash count = 0 |
| 0x1C | 4 | u32 | string-hash table offset = 0 |
| 0x20 | 4 | u32 | name-table count = 15 |
| 0x24 | 4 | u32 | name-table offset |
| 0x28 | 4 | u32 | total file size |
| 0x2C | 20 | u32[5] | unknown (0, 1, 0, 0, 0) |
| 0x40 | var | strz | comment: `shader_library_format.adf in shadercompile 35.0.0` |
| end of comment | pad | — | zero/unknown padding up to the instance data offset |

### Instance table

One 24-byte entry: `name_hash` u32 (`0xd57d3306`), `type_hash` u32 (`0xf2923b32` = `ShaderLibrary`),
`offset` u32 (= `base`), `size` u32 (data-region length), `name_index` u64 (name table index 0 =
`ShaderLibrary`).

### Inline data region (at `base`)

| Offset (rel) | Size | Field |
|---|---|---|
| 0x00 | 8 | `Name` pointer slot: `{u32 str_offset, u32 next_delta}` → `Shaders_F.shader_bundle` |
| 0x08 | 8 | `BuildTime` pointer slot: `{u32 str_offset, u32 next_delta}` → `17/01 2025 12:34:19` |
| 0x10 | 6×16 | six array headers, one per stage in the order above |

Each array header is a pointer slot plus a count: `{u32 rel_offset, u32 next_delta, u32 count, u32 pad(=0)}`.
The array points at a contiguous list of `count` 40-byte `Shader` records. Array order in the file is:
root struct, root strings, Vertex array, Vertex shader data, Fragment array, Fragment shader data,
Compute array, …, Domain shader data.

### Pointer relocation chain

The ADF v4 loader does **not** relocate pointers from the typedef table. It walks a sparse linked
list stored in the second `u32` of every pointer slot:

- An 8-byte pointer slot holds `{u32 rel_offset, u32 next_delta}`, where `next_delta` is the byte
distance from this slot to the next pointer slot in the payload. A delta of `0` ends the chain.
- The `u32` placed right after the payload (outside the instance `size`) is the start word
  `first_slot_offset + 4`, so `4` because the first slot (root `Name`) is at rel offset `0`. The
  loader starts at `current = 0`, adds this word, and relocates the slot at `current - 4`.
- Slots in order: root `Name` (0x00), `BuildTime` (0x08), six array headers (0x10…0x60), then for
each shader record its `Name` slot (+0x08) and `BinaryData` slot (+0x18).
- Examples: root `Name` → `BuildTime` delta `8`; each stage array header → next array delta `0x10`;
  last array (DomainShaders) → first shader `Name` slot delta `0x48`; a shader's `Name` slot → its
  `BinaryData` slot delta `0x10`; its `BinaryData` slot → the next record's `Name` slot delta `0x18`.
  The last record of the last stage has delta `0`. The old “flag” values on the last record of each
  stage are simply larger deltas to the next stage's first `Name` slot (for example VS `0x1021a0`).
- This chain must be recomputed whenever any string or blob changes size. Keeping the old deltas
  corrupts pointer relocation and crashes the game at startup before the overlay appears.

### Shader record (40 bytes)

| Offset | Size | Field |
|---|---|---|
| 0x00 | 8 | `NameHash`: `{u32 hash32(name), u32 0}` |
| 0x08 | 8 | `Name` pointer slot: `{u32 rel_offset, u32 next_delta}` → NUL-terminated string |
| 0x10 | 8 | `DataHash`: `{u32 adler32(blob) \& 0x7fffffff, u32 0}` |
| 0x18 | 16 | `BinaryData` header: `{u32 rel_offset, u32 next_delta, u32 length, u32 0}` |

- `NameHash` is the Avalanche/Jenkins 32-bit string hash (`deca.hashes.hash32_func`) of the lowercase
  name. The name string hashes to the same value.
- `DataHash` is `zlib.adler32(blob) & 0x7fffffff`.
- The first two words of `BinaryData` are a pointer slot (see the relocation chain above): the second
  word is usually `0x18`; the last record of each stage array carries larger deltas to the next
  stage's first `Name` slot (`0x1021a0`, `0xc71c08`, `0x71fc0`, `0x6598`, `0xd7c8`, `0x0`).
- Identical **name strings** are deduplicated: every later shader with the same name points at the
  first copy's string offset. Identical **blobs** are not deduplicated; each record has its own copy.

### Alignment and padding

- Root strings, array starts, name strings and blobs are 8-byte aligned (relative to `base`, which is
  8-byte aligned).
- After the data region comes the relocation start word `04 00 00 00`, then zero padding to the
  8-byte aligned instance table. The instance `size` is the payload length and excludes the start
  word and padding.
- The trailing blocks (instance table, typedef blob, name table) contain no absolute offsets that
  depend on the shader data; the four header offsets (instance/typedef/name-table/total size),
  the instance `offset`/`size` fields, and the relocation chain deltas change when shader blobs
  change size.

### Name table

15 entries, same strings as the ADF type definition: `ShaderLibrary`, `Name`, `BuildTime`,
`VertexShaders`, `FragmentShaders`, `ComputeShaders`, `GeometryShaders`, `HullShaders`,
`DomainShaders`, `A[Shader]`, `Shader`, `NameHash`, `DataHash`, `BinaryData`, `A[uint8]`.

## DXBC shaders

Each blob starts with `DXBC` and contains `RDEF`, `ISGN`, `OSGN`, `SHEX`/`SHDR`, `STAT` chunks.
The `SHEX` (or `SHDR`) chunk holds the 32-bit version token at chunk data + 0:

- bits 16–31: program type (`0` pixel, `1` vertex, `2` geometry, `3` hull, `4` domain, `5` compute)
- bits 4–7: major (5), bits 0–3: minor (0)

The version token is used to choose the `fxc` profile (`vs_5_0`, `ps_5_0`, etc.) when recompiling.

## Parser / writer status

- **Reader:** `tools/shader_bundle.py` (`Bundle`) — parses header, root, all stage arrays and blobs.
  `list --json` dumps name, hashes, size and profile per shader.
- **Writer:** `tools/shader_bundle.py` (`build_bundle`) — rebuilds the ADF file from a template and
  the shader list, including the pointer relocation chain and start word. Unchanged input
  round-trips **byte-identically** (verified: 15,149,666 bytes, SHA-256
  `86e55531f22e626f9d5ac99faf43540ce4693aa43103af5cf51e7c8bde21aabe` for both original and rebuilt
  file on build `17040772`). A size-changing rebuild (grass 2,848→2,912 bytes, file 15,149,682
  bytes) has all 2,996 chain slots visited in order and each target resolves to the expected
  string/blob.
- **Limits:** shaders cannot be added or removed, and names cannot be renamed (fixed array counts and
  name/typedef tables are copied from the template). Only blob bytes and sizes are variable.
- **Recompiled shader check:** `data_hash` is recomputed and the rebuilt file re-parses with both the
  tool and DECA `Adf` (`tests`: `volumetricterrainprezdetail`, unchanged recompile produced the same
  548-byte blob; edited output produced a valid 548-byte blob, DataHash updated).
- **Cross-check:** DECA `ff_adf.Adf` parses the original and a rebuilt bundle (1 instance, 358 VS,
  1014 FS, blobs intact).

## Decompiler notes

- `tools/shader_bundle.py extract` runs `HLSLDecompiler` (etnlgd fork of 3Dmigoto's cmd_Decompiler,
  v0.2) on each blob, falling back to 3Dmigoto `cmd_Decompiler` 1.3.16 if needed. Both are
  external tools in `tools/vendor/` and are not redistributed.
- The decompiler emits valid HLSL for simple shaders (for example the 17-line
  `volumetricterrainprezdetail`), but complex shaders contain `// Known bad code for instruction` or
  `// 3Dmigoto declarations` stubs (`ld_structured_indexable`, `vertex_buffer`, `int8`) that **do not
  compile** with `fxc` until fixed by hand. This is a limit of the current decompiler, not of the
  bundle format. On build `17040772` all 1,494 blobs decompiled (0 failures); 1,116 of the 1,494
  decompiled files compile back as-is with `fxc` (VS 316/358, PS 800/1014, CS 0/67, GS/HS/DS 0/55).
- `build` compiles any `.hlsl` that differs from its pristine `.hlsl.orig`, with
  `fxc /T <profile> /E main /Fo out.dxbc`. A failing shader stops the build and lists the errors;
  `--allow-original` keeps failing shaders unchanged.
- The raw `.dxbc` file next to a shader can also be replaced directly (e.g. with a blob from another
  compiler); the tool checks the stage and rebuilds the bundle.

## Worked offsets (build `17040772`)

| Item | Value |
|---|---|
| Base (data region start) | `0x78` |
| VertexShaders array | rel `0xA0`, 358 records |
| FragmentShaders array | rel `0x105A18`, 1014 records |
| ComputeShaders array | rel `0xD81478`, 67 records |
| GeometryShaders array | rel `0xDF3E98`, 11 records |
| HullShaders array | rel `0xDFA5D0`, 11 records |
| DomainShaders array | rel `0xE07F38`, 33 records |
| Instance table | `0xE72770` |
| Typedef table | `0xE72788` |
| Name table | `0xE729A8` |
| Total size | `0xE72A62` |

First shader `vs_5_0 terrainnear`: name at rel `0x3890`, blob at rel `0x38A0` (7,804 bytes),
`NameHash 0x2543C01F`, `DataHash 0x37BE0524`.

## Open questions

- ~~Does the game load `dropzone\Shaders_F.shader_bundle` as an override of the root file when
  launched with the VFS option?~~ Resolved: yes. On 2026-12-22, `mods/shader_test_magenta` (rebuilt
  bundle in `dropzone`) made tree leaves and ground foliage magenta in game. The `grass` shader
  (`0571_grass`) does not draw the world grass; grass models use material block `VegetationFoliage`
  and the `vegetationfoliage*` shaders (`vegetationfoliage`, `vegetationfoliagenodiscard`,
  `vegetationfoliagenodiscardtransmission`, `vegetationfoliagetransmission`).
- `[C]` Foliage vertex shaders already read vegetation interaction textures (`InteractionTexture1`,
  `InteractionTexture2`, `UseInteractionDisp`, `UseInteractionFlattening`). The grass model
  material enables `UseInteractionDisplacement` and `UseInteractionFlattening`.
- ~~Meaning of the `BinaryData` second word and the non-`0x18` values on the last record of each
  stage array.~~ Resolved: it is the `next_delta` of the pointer relocation chain (see above).
- `[?]` Whether the engine checks `DataHash` at load; the tool always recomputes it.
- `[?]` Which shaders correspond to visible effects in game; names are descriptive
  (`terrainnear`, `vegetationbark`, `window`, …).
