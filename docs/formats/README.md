# Format Specifications

One document per file format or container. A spec must let someone reimplement the parser without
reading our source code. **Verified against a real game build ID** before its status becomes Verified.

## Format index

See [`index.md`](index.md) for the extension/magic census and per-format status. The detailed format
files are created as we reverse-engineer them:

| Format | Spec file | Reader | Writer | Status |
|---|---|---|---|---|
| TAB / ARC archives | `tab-arc.md` | — | — | Not started |
| Shader bundle (`Shaders_F.shader_bundle`, ADF v4 + DXBC) | [`shader-bundle.md`](shader-bundle.md) | `tools/shader_bundle.py` | `tools/shader_bundle.py` | Verified byte-exact on build `17040772` (in-game load `[V]`) |
| VFS load order (not a file format) | `vfs.md` (planned M1) | n/a | n/a | Not started |
| ADF property graphs | `adf.md` (planned M4) | — | — | Not started |
| RTPC | `rtpc.md` (later) | — | — | Not started |
| Textures (AVTX/ATX/DDSC/HMDDSC) | `textures.md` (planned M3) | — | — | Not started |
| Models (modelc/meshc/hrmeshc) | `modelc.md` (planned M5) | — | — | Not started |
| Skeletons / Havok | `skeleton.md` (planned M6) | — | — | Not started |
| AI behavior / navmesh | `ai.md` (planned M7) | — | — | Not started |
| CFX UI | `cfx.md` (later) | — | — | Not started |
| Audio (FSB5/OGG/RIFF) | `audio.md` (later) | — | — | Not started |

## Required contents of a format spec

1. Title, status, date, game build ID(s), confidence summary.
2. Magic bytes, endianness, alignment, container nesting.
3. Header layout and struct tables (offset, size, type, name, meaning, notes).
4. Field/flag enumerations, type ID tables, hash functions used.
5. Compression/encoding details (with examples).
6. Worked example: tiny hex dump with annotations (synthetic or redacted, no game assets).
7. Parser/writer status in `core` and known limitations.
8. Validation: samples tested, pass counts, DECA cross-check notes.
9. Open questions and `[V]` items.

Use `../_templates/format-spec.md` as the starting point. Also consider writing an ImHex pattern
(`*.hexpat`) or Kaitai spec (`*.ksy`) when the structure stabilizes; keep them next to the spec.
