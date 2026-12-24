# Format Census — current build

- **Status:** Draft — working table below; the verified build census is in
  [`../research/decompile-coverage-17040772.md`](../research/decompile-coverage-17040772.md) and
  the generated `decoded/decompile_coverage.tsv` (78 extension + DECA type rows, 0 unknown).
- **Date:** 2026-12-20
- **Game build ID:** `17040772` (manifest `appmanifest_704270.acf`; expected `473810` absent)
- **Tool/version:** DECA b616; `apps/gz-asset-studio/examples/decompile_audit.py`, `gz_decompile.py`

Readable reader + writer status for the live build: see the coverage research note. Verified format
specs written so far: [`graphc.md`](graphc.md) (GraphLib 0.31.0.5 scripts).

## Working table (from DECA source — unverified against the live build)

| Ext / magic | Expected content | DECA status | Our reader | Our writer | Spec | Confidence |
|---|---|---|---|---|---|---|
| `.tab` / `.arc` | Archive index + data | Read; basic rebuild | Planned M1 | Fallback only | TBD | [C] DECA docs |
| `.adf` | Typed property graph | Parsed, partial types | Planned M4 | Planned M4 | TBD | [C] DECA docs |
| `.rtpc` | Property container / strings | Parsed | Later | Later | TBD | [C] DECA docs |
| `.avtx`, `.atx`, `.ddsc`, `.hmddsc` | Textures (DDS/BC family) | PNG/DDS export, `image_import` | Planned M3 | Planned M3 | TBD | [C] DECA source |
| `.modelc`, `.meshc`, `.hrmeshc` | Models (ADF-based geometry) | GLTF export (materials incomplete) | Planned M5 | Research | TBD | [C] DECA source |
| `.skeleton` | Havok skeleton | Partial (`Deca3dHkSkeleton`) | Research M6 | Research | TBD | [V] |
| `.ban` | Animation bank? | None | Research | Research | TBD | [V] exe strings |
| `.brdd` | Ragdoll params? | None | Research | Research | TBD | [V] exe strings |
| `.navmeshc` | Havok AI navmesh tile | None | Research M7 | Research | TBD | [V] old path list |
| Havok AI behavior | Behavior trees (`hkaiBehavior`) | None | Research M7 | Research | TBD | [V] exe strings |
| `.cfx` | Scaleform UI (GFX) | Extractable; FFDec | Later | Later | TBD | [C] DECA docs |
| `.ogg`, `.fsb5`, `.riff` | Audio | Extractable | Out of v1 scope | Out of scope | TBD | [C] DECA docs |
| `.aaf`, `.sarc` | Compressed single file / archive | Read | Later | No | TBD | [C] DECA docs |
| `.gfx`, `world.bin` | Shaders / world data | Partial (Kaitai specs exist) | Out of v1 scope | No | TBD | [C] DECA support |

## Census procedure (to run on the real install)

1. Enumerate all files in `archives_win64\{initial,supplemental,optional}` (`.arc`/`.tab` pairs) and any
   loose `patch_win64` content; record sizes and SHA-256 of archive files.
2. List VFS entries through DECA or our reader; group by extension; count per extension and per archive.
3. For each unknown/unparsed extension, take the smallest sample and run the triage ladder (`AGENTS.md`
   §6.8): magic, `file`, entropy, strings, DECA attempt, Ghidra/x64dbg.
4. Record every extension here, including unknown ones; link to its spec/research note.
5. Re-run after every game update; diff the table against the previous build ID.

> Historical hints (2019-era resource lists) mention: `.ee` entity files under
> `editor/entities/...`, `models/characters/humans/...`, `ai/tiles/*.navmeshc`,
> `animations/ragdoll/ragdoll_params.brdd`, `.skeleton`, `.ban`, `.hkx`. These may not exist in the
> current build — verify, do not assume.
