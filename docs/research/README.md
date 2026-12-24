# Research Notes

Dated, build-id-tagged records of what we tried, what we observed, and what we still do not know.
Negative results and dead ends belong here too.

- **Status:** Active (updated 2026-12-22; game build 17040772 installed)
- **Template:** [`../_templates/research-note.md`](../_templates/research-note.md)
- **Modding guides:** start at [`../modding/README.md`](../modding/README.md)

## Naming convention

```text
research/
  baseline-<buildid>.md            # Phase 0.2 install baseline
  inventory-<buildid>.md           # Phase 0.4 domain inventory from DECA
  first-light-override-<buildid>.md
  <topic>-<buildid>.md             # experiments, e.g. adf-serializer-<buildid>.md
  <topic>-<buildid>-02.md          # follow-up on the same build
  general-<topic>.md               # build-independent notes (e.g. tool usage → docs/tools/)
```

Build ID comes from `E:\SteamLibrary\steamapps\appmanifest_473810.acf` (`buildid`).

## Planned notes

| File | What it records | Status |
|---|---|---|
| [`baseline-17040772.md`](baseline-17040772.md) | Install paths, exe/archive hashes, drive layout, dropzone/patch existence, save/config location | Written 2026-12-19 (Phase 0.2) |
| [`decompile-coverage-17040772.md`](decompile-coverage-17040772.md) | Census of all 89,154 unpacked files: decoder kind, readable form, exact editable form, gaps | Written 2026-12-20 |
| [`weapon-parts-17040772.md`](weapon-parts-17040772.md) | Weapon attachment items, loot tables (embedded ADFB, read-only), crafting list edit, `gz_rtpc` writer | Written 2026-12-20 |
| [`loot-increase-17040772.md`](loot-increase-17040772.md) | Levers for more loot in the world: container `.epe` loot modifiers (editable RTPC), embedded loot spawn tables (read-only), DLL option | Written 2026-12-24 |
| [`vegetation-interaction-17040772.md`](vegetation-interaction-17040772.md) | Whether gunshot/explosion effect data can create a vegetation interaction volume (result: no; engine has `veg_int_shockwave`) | Written 2026-12-22 |
| [`autonomous-human-ai-plan.md`](autonomous-human-ai-plan.md) | Plan and full experiment log for autonomous human AI characters (AI Adventurers) through loader 0.9.50 | Active; verified in game through 0.9.46, 0.9.47-0.9.50 built/runtime test pending |
| [`fmod-bank-audio.md`](fmod-bank-audio.md) | How to cut the FSB5 out of `*.fmod_bankc` and decode its streams to WAV with vgmstream | Written 2026-12-19 |
| [`first-launch-17040772.md`](first-launch-17040772.md) | First launch via Steam to main menu; clean exit; confirms `dropzone\`/`patch_win64\` not created | Written 2026-12-19 (Phase 0.1) |
| `inventory-<buildid>.md` | Candidate texture, weapon, model, character, AI assets and their VFS paths/types | Planned (Phase 0.4) |
| `first-light-override-<buildid>.md` | No-op / observable dropzone override proof and undo | Planned (Phase 0.5) |
| `vfs-precedence-<buildid>.md` | Exact load order experiments (dropzone vs patch_win64 vs archives) | Planned |
| `texture-roundtrip-<buildid>.md` | Decode → edit → encode fidelity, mips, formats | Planned (M3) |
| `adf-roundtrip-<buildid>.md` | ADF parsing/serialization results per type | Planned (M4) |
| `model-import-feasibility-<buildid>.md` | What it takes to replace a model | Planned (M5) |
| `character-skeleton-<buildid>.md` | Skeleton/GLTF quality, outfit composition | Planned (M6) |
| `ai-behaviors-<buildid>.md` | AI tuning parameters, behavior tree / navmesh go-no-go | Planned (M7) |

## Rules

1. One note per experiment/topic; include date, game build ID, tool + version, hypothesis, steps,
   result, evidence (paths, hashes, log excerpts), follow-ups.
2. Keep evidence small and text-based (hash prefixes, hex dumps of synthetic/reduced examples, log lines).
   Never paste large game data or commit extracted assets.
3. If a note leads to a durable format rule, move the rule into `../formats/` and link the note as
   evidence.
4. Mark unverified statements `[V]` with the build ID needed to check them.
