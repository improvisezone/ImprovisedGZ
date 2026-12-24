# <FORMAT NAME> (`.ext`)

- **Status:** Draft
- **Date:** YYYY-MM-DD
- **Game build ID(s):** `<buildid>`
- **Confidence:** `[C]`/`[V]` summary
- **Related research:** `../research/<note>.md`
- **Patterns / specs:** `patterns/<name>.hexpat`, `<name>.ksy`

## Summary

One paragraph: what this format stores, where it appears, which engine systems use it.

## Container & identification

- Magic bytes / signature:
- Possible extensions / VFS paths:
- Endianness / alignment:
- Compression / obfuscation:
- Nesting (archives, ADF types, etc.):

## Header layout

| Offset | Size | Type | Name | Meaning | Notes |
|---|---|---|---|---|---|
| 0x00 | 4 | char[4] | magic | ... | ... |

## Structures

Use tables per structure; document field names, constants, flags, enum values and hashing.

```c
// Optional annotated pseudo-C / Kaitai excerpt
struct Header {
    uint32_t magic;
    ...
};
```

## Type IDs / enumerations

| ID / hash | Name | Meaning | Notes |
|---|---|---|---|

## Worked example

Tiny synthetic or reduced example showing annotated bytes and field values.

```text
00000000  00 01 02 ...  |....|
```

## Parser / writer status

- Our reader: `<path>` — status
- Our writer: `<path>` — status (round-trip tests?)
- DECA cross-check: yes/no, notes
- Samples tested: count, pass/fail

## Known limitations & open questions

- `[V]` ...
- `[?]` ...

## Validation

| Test / sample | Build | Expected | Observed | Status |
|---|---|---|---|---|
