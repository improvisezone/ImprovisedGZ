# ADR-0002: Data-only mods, `dropzone\` overrides first, backup/state safety model

- **Status:** Accepted
- **Date:** 2026-12-19
- **Deciders:** user, agent

## Context

GZ uses the APEX engine. DECA source records the VFS precedence as
`dropzone → patch_win64 → archives_win64 → .` (to be verified on the installed build). Modding must not
corrupt the user's installation or saves, and must be reversible. Archive rebuilding is riskier and
less tested than loose-file overrides. Game updates can change formats, paths, and hashes.

## Decision

1. **Data-only mods.** No DLL injection, code patching, anti-cheat bypass, DRM work, or online
   cheating. Mods are files (textures, ADF data, models, UI, etc.).
2. **Deploy by mirroring VFS paths under `dropzone\`** as the primary mechanism. Archive rebuilding
   (TAB/ARC) is a fallback only for content that the engine will not load loose, and requires explicit
   support and backups.
3. **Backup + state before every write:** copy any existing `dropzone` file that will be overwritten
   into `ModDev\backups\<timestamp>\`, record ownership and hashes in `state\deploy.json`, and refuse
   undeploy if the installed file's hash no longer matches (unless `--force`).
4. **Never delete unknown files** in `dropzone\`; undeploy removes/restores only entries recorded in
   our state file.
5. **No direct GUI writes.** Every write goes through `core/deploy` with validation, backup, state, and
   dry-run; the GUI and CLI produce identical state.
6. **Build-ID gating:** mods record `testedBuildIds`; a game update marks mods unverified and requires
   re-running `doctor` and re-testing.
7. **Testing uses a dedicated save copy** and offline/single-player sessions; no testing on saves the
   user cares about.
8. **Do not commit or redistribute game assets.** The research cache (`extracted/`) is local-only and
   git-ignored; never upload game data to online services.

## Consequences

- **Positive:** small, inspectable mods; trivial undo; no edits to game archives in the common case;
  behavior matches how JC3-era mods and DECA's mod flow expect dropzone to work.
- **Negative / risks:** loose overrides may not cover every asset class (verify per class); the game
  could change precedence or formats after an update; set pieces may require archive rebuilds later.
- **Follow-ups:** Phase 0 first-light tests 1–3 prove the mechanism before platform code; keep
  `docs/formats/vfs.md` and per-domain notes updated with build IDs.
