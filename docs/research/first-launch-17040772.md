# First launch to main menu (Phase 0.1)

- **Status:** Draft
- **Date:** 2026-12-19
- **Game build ID:** `17040772` (manifest `appmanifest_704270.acf`, appid `704270`)
- **Tool/version:** Steam URI `steam://rungameid/704270`; PowerShell screen capture
- **Related:** [`baseline-17040772.md`](baseline-17040772.md), `AGENTS.md` §5 Step 0.1

## Hypothesis

Launching Generation Zero once through Steam should reach the main menu, create the user
cache/config folders, and reveal whether `dropzone\` and `patch_win64\` ship or are auto-created.

## Steps

1. Started Steam URI `steam://rungameid/704270`.
2. Waited for `GenerationZero_F.exe` to appear (PID present within ~9 s).
3. Waited ~25 s and captured the primary screen to verify the main menu was reached.
4. Checked for `dropzone\`, `patch_win64\`, and new files under the user data folder.
5. Closed the main window (`CloseMainWindow`) and waited 6 s.

## Result

- Main menu reached: screen showed `CONTINUE`, `SELECT WORLD & CHARACTER`, `MULTIPLAYER`,
  `SETTINGS`, `DOWNLOADABLE CONTENT`, `CREDITS - DEVELOPMENT TEAM`.
- Process: window title `Generation Zero`, responding, ~2.3 GB working set at menu.
- Closed cleanly: process exited; no crash prompt.
- `dropzone\` **does not exist** before or after launch.
- `patch_win64\` **does not exist** before or after launch.
- `%USERPROFILE%\Documents\Avalanche Studios\GenerationZero\` updated:
  - `Cache\cache.bin` (600 bytes) and `Cache\184238849` (~1.37 MB), timestamps 2026-12-19 09:28.
  - `Saves\<steamid64>\` files updated 2026-12-19 09:28 (redacted; no save contents copied).

## Evidence

- Screenshot (local, git-ignored): `labs\gz-first-launch.png` — not committed.
- Baseline hashes/paths: [`baseline-17040772.md`](baseline-17040772.md).

## Conclusion

- `[C]` The install launches to the main menu through Steam under app id `704270` and exits cleanly.
- `[C]` `dropzone\` and `patch_win64\` are **not shipped and not auto-created** on first launch in
  build `17040772`.
- `[V]` Whether the engine reads a manually created `dropzone\` folder is the next test (Phase 0.5).

## Follow-ups

- [ ] Create `dropzone\` and run first-light tests 1-3 (no-op override, observable override, undo),
      recording results in `first-light-override-17040772.md`.
- [ ] Do not assume `patch_win64\` exists; test whether creating it has any effect (low priority).
