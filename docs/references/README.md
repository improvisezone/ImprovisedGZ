# References

Shared reference material for the project. **Status:** scaffolded; populated as facts are verified.

## Planned pages

| Page | Status | Contents |
|---|---|---|
| `glossary.md` | Planned | VFS, ADF, AMF, RTPC, TAB/ARC, dropzone, patch_win64, ADF type id, build ID, etc. |
| `hash-algorithms.md` | Planned (M1) | Path/string hashes, type hashes, hash32 details + test vectors |
| `vfs-load-order.md` | Planned (M1) | Verified precedence `dropzone → patch_win64 → archives_win64 → .`; how loose overrides resolve |
| `game-layout.md` | Planned (Phase 0) | Install directories, executables, save/config/log locations per build |
| `build-ids.md` | Planned (Phase 0) | Steam build ID log, exe/archive hashes, known mod compatibility per build |
| `external-links.md` | Planned | DECA, Kaitai, HavokLib, ApexLib, Gibbed, community resources |
| `credits.md` | Planned | Attribution for tools/research (mirrors `THIRD_PARTY_NOTICES.md`) |

## Known facts (from local DECA source; re-verify on install)

- **Engine:** Avalanche APEX (Generation Zero).
- **Archive locations (expected):** `archives_win64\{initial,supplemental,optional}` with `.arc` + `.tab` pairs.
- **VFS order recorded in DECA notes:** `--vfs-fs dropzone --vfs-archive patch_win64
  --vfs-archive archives_win64 --vfs-fs .`
  → `dropzone\` loose files override `patch_win64`, which overrides `archives_win64`.
- **Steam app IDs:** expected `473810`; live manifest on this machine is `appmanifest_704270.acf` (`appid 704270`), `installdir GenerationZero`, build id `17040772`. Resolve installs by folder/exe, not app id alone.
- **Main exe:** `GenerationZero_F.exe`, 45,367,024 bytes, SHA-256 `F8DB1F45...ECA80A4` (build `17040772`).
- **Installed archives (build `17040772`):** `archives_win64\{initial,supplemental,optional}`, 162 `.arc`/`.tab` files, 64.77 GiB; `dropzone\` and `patch_win64\` absent at baseline.
- **DECA formats with existing support:** TAB/ARC, AAF, SARC, AVTX/ATX/DDSC/HMDDSC, ADF (partial),
  RTPC, OGG, CFX (extract), OBC, RIFF, FSB5, RBMDL, TAG0, BTC; GLTF export for modelc/meshc/hrmeshc;
  `image_import` for textures.
- **Historical (2019-era) resource hints — do not assume current build:**
  `models/characters/humans/...`, `editor/entities/weapons/...`, `ai/tiles/*.navmeshc`,
  `animations/ragdoll/ragdoll_params.brdd`, `.skeleton`, `.ban`, `ui/*.gfx`.
- **Havok AI:** exe strings reference `hkaiBehavior`, `CAiExternalBehaviorTreeEntity`,
  `CExternalBehaviorTree`, `CAiExternalBehaviorTreeEntity`; behavior trees are not parsed by DECA.
- **Ghidra source checkout:** `E:\Ghidra\ghidra-master` (Ghidra 12.0 DEV, requires JDK 21; not a built release).

## Where facts belong

- Verified technical rules → `../formats/` (with build ID).
- Process / how-we-found-it → `../research/` (dated note).
- Decisions → `../decisions/` (ADR).
- Quick definitions/links shared across docs → this folder.
