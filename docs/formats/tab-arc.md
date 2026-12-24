# TAB / ARC archive (`.tab`, `.arc`)

- **Status:** Draft (reader spec verified against live build metadata; writer not implemented)
- **Date:** 2026-12-19
- **Game build ID(s):** `17040772`
- **Confidence:** `[C]` header/entry layout verified on all 81 TAB files (52,624 entries); `[V]` writer/padding rules
- **Related research:** [`../research/baseline-17040772.md`](../research/baseline-17040772.md)
- **Patterns / specs:** none yet (planned ImHex pattern / Kaitai struct)

## Summary

Generation Zero ships all game data inside paired `.tab` (index) and `.arc` (data) files under
`archives_win64\{initial,supplemental,optional}\`. Each `.tab` file is a header plus a flat array of
12-byte entries. Each entry names a payload by its 32-bit VFS path hash and points into the sibling
`.arc` file (same basename) at a byte offset and length.

On build `17040772` this layout is the **TAB version 3** format (header version fields `2, 1`,
alignment `2048`), matching DECA's `TabFileV3` reader. Payloads are stored as raw file bytes (no
per-entry compression); all entries on this build have `size_c == size_u` and entries are padded to
2048-byte alignment.

## Container & identification

- **Magic bytes:** `TAB\0` (`54 41 42 00`) at offset 0 of `.tab`.
- **Possible extensions / VFS paths:** `archives_win64\initial\game*.tab` + `.arc` (22 pairs),
  `archives_win64\supplemental\game*.tab` + `.arc` (45 pairs), `archives_win64\optional\game*.tab`
  + `.arc` (14 pairs) on build `17040772`.
- **Endianness:** little-endian.
- **Alignment:** entry payload offsets in `.arc` are 2048-byte aligned on this build; `.arc` size is
  padded to a 2048-byte boundary.
- **Compression / obfuscation:** none at the TAB/ARC container level on this build. Nested file
  formats (ADF, RTPC, textures, etc.) may carry their own compression.
- **Nesting:** TAB lists entries; ARC is the flat backing store. Files inside ARC can themselves be
  nested containers or engine formats (see [`index.md`](index.md)).

## Header layout

`.tab` header (12 bytes, TAB v3):

| Offset | Size | Type | Name | Meaning | Notes |
|---|---|---|---|---|---|
| 0x00 | 4 | char[4] | magic | `TAB\0` | Asserted by DECA |
| 0x04 | 2 | u16 | version_a | `2` on build `17040772` | DECA calls this `ver_0` |
| 0x06 | 2 | u16 | version_b | `1` on build `17040772` | DECA calls this `ver_1` |
| 0x08 | 4 | u32 | alignment | `2048` on build `17040772` | DECA accepts `2048` or `4096` for v3 |

Immediately after the header follows the entry table to end of file. There is no explicit entry
count in v3; count is derived from file length:

```text
entry_count = (tab_file_size - 12) / 12
```

Every `.tab` observed on build `17040772` satisfies `(size - 12) % 12 == 0`.

## Structures

### Entry (TAB v3, 12 bytes)

| Offset | Size | Type | Name | Meaning | Notes |
|---|---|---|---|---|---|
| 0x00 | 4 | u32 | path_hash | 32-bit Jenkins hash (hashlittle2) of the VFS path | `[C]` DECA `hash32_func`; resolve names via DECA/our hash table |
| 0x04 | 4 | u32 | offset | Absolute byte offset in sibling `.arc` | 2048-byte aligned on this build |
| 0x08 | 4 | u32 | size_c | Payload byte length | Equals uncompressed size; no compression bits in v3 |

For v3 DECA treats `offset` as an absolute `.arc` offset (not block-table indexed), sets
`size_u = size_c`, `file_block_index = None`, `compression_type = 0 (none)`,
`compression_flags = 0`.

```c
struct TabHeaderV3 {          // 12 bytes
    char     magic[4];        // "TAB\0"
    uint16_t version_a;       // 2
    uint16_t version_b;       // 1
    uint32_t alignment;       // 2048 (or 4096)
};

struct TabEntryV3 {           // 12 bytes, repeats until EOF
    uint32_t path_hash;
    uint32_t offset;
    uint32_t size_c;          // == size_u
};
```

### Payload layout in `.arc`

- Byte range `[offset, offset + size_c)` holds the raw file payload.
- Entries do not overlap. Offsets are sorted ascending across the entry table.
- Gaps between payloads (and trailing bytes) exist to satisfy 2048-byte alignment; the content of
  padding bytes is not interpreted by DECA (`[V]` whether the engine requires zero padding).
- `.arc` files have no header of their own; offset 0 is the first payload.

### Path hashing (`path_hash`)

- DECA's `hash32_func` implements Bob Jenkins' `hashlittle2` over the path bytes with `initval=0`
  and returns the primary `c` word (see DECA `python/deca/deca/hashes.py`).
- VFS paths are normalized to forward slashes and are lower-case in DECA's naming database.
- Exact normalization rules for hashing (case, trailing slash, leading slash) still need a
  round-trip test against extracted names (`[V]` until `gzmod hash` is cross-checked).

## Type IDs / enumerations

There is no type field in TAB v3 entries. File type is determined from payload magic bytes and/or
path extension by DECA / our core (see [`index.md`](index.md)).

| Header tuple (`version_a, version_b, alignment`) | Format | Status |
|---|---|---|
| `2, 1, 2048` or `2, 1, 4096` | TAB v3 (used by GZ build `17040772`) | Observed on all 81 `.tab` files |
| `2, 1, 4096` with extra header fields | TAB v4 (DECA reader) | Not observed on this build |
| `3, 1, 4096` with file/block counts | TAB v5 (DECA reader) | Not observed on this build |

## Worked example

Synthetic two-entry TAB v3 (`alignment = 2048`) and a tiny ARC. Payload sizes are exaggerated only
for illustration; second offset is aligned up to 2048.

```text
TAB (36 bytes):
00000000  54 41 42 00 02 00 01 00 00 08 00 00   |TAB.............|
0000000C  11 11 11 11 00 00 00 00 10 00 00 00   |................|  entry 0: hash 0x11111111, off 0, size 16
00000018  22 22 22 22 00 08 00 00 20 00 00 00   |"""".... .......|  entry 1: hash 0x22222222, off 2048, size 32

ARC (2080 bytes):
- bytes 0..15:     payload for entry 0 (16 bytes)
- bytes 16..2047:  padding
- bytes 2048..2079: payload for entry 1 (32 bytes)
```

## Parser / writer status

- **Our reader:** planned `packages/core/archive` (M1) - not yet implemented.
- **Our writer:** fallback only (not planned for v1 delivery; dropzone overrides are primary).
- **DECA cross-check:** `TabFileV3` parsed all 81 `.tab` files headlessly; entry counts and sizes
  match ARC file sizes (no overlap; max end equals ARC length).
- **Samples tested:** 81 TAB/ARC pairs on build `17040772`; 52,624 entries; total declared payload
  size 69,515,049,422 bytes (about 64.74 GiB).

## Known limitations & open questions

- `[V]` Writer: exact padding byte values, alignment edge cases for the final entry, and whether the
  game's loader requires sorted offsets.
- `[V]` Whether any archive on another build uses TAB v4/v5 or compression; parser must detect
  version fields and fail cleanly for unknown versions.
- `[V]` Path hash normalization details until verified with a known VFS path (e.g. `hash32("...")`
  equals the entry hash).
- `[?]` Some entries may be duplicate hashes or have no known path name; DECA reports unmatched
  hashes. Record count after fresh inventory.

## Validation

| Test / sample | Build | Expected | Observed | Status |
|---|---|---|---|---|
| All `.tab` files header magic + version tuple | `17040772` | `TAB\0`, `2,1,2048` | 81/81 match | pass |
| TAB entry count derived from size | `17040772` | integer `(size-12)/12` | 81/81 integral (52,624 entries) | pass |
| Payload bounds within `.arc` | `17040772` | no entry exceeds ARC size | no mismatches | pass |
| Entry offset alignment | `17040772` | 2048-aligned | all entries aligned | pass |
| Total payload size vs ARC set | `17040772` | <= 64.77 GiB archive total | 64.74 GiB declared payload | pass |
