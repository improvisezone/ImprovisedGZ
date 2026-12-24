# ADR-0003: Opt-in in-game mod menu DLL (GZ Mod Loader)

- **Status:** Accepted (user decision, 2026-12-19)
- **Date:** 2026-12-19
- **Deciders:** user, agent
- **Supersedes in part:** ADR-0002 item 1 (data-only mods) for the opt-in in-game menu only

## Context

The user asked for basic attribute example mods and a UI mod manager inside the game,
and then chose to build a DLL that loads mods directly into the game instead of keeping
data-only tooling only. Generation Zero has no official mod API. The open-source
gz-console-thingy project (MIT) shows that a proxy `xinput9_1_0.dll` in the game folder
can load at start, hook the game's WndProc and graphics flip, and draw an ImGui overlay.

## Decision

1. **The in-game menu is an opt-in DLL**: `apps/gz-mod-loader` builds
   `dist/xinput9_1_0.dll` (GZ Mod Loader). The desktop Mod Manager installs or removes it
   with explicit user confirmation. An existing file is backed up to `ModDev\backups`
   and recorded in `state/overlay_dll.json`.
2. **Mod files stay data-only.** The DLL does not patch game code, bypass anti-cheat, or
   touch game archives. It reads `ModDev\mods\<name>\{mod.json, files\}` and copies enabled
   mod files into `dropzone\` at game start, with the same backup / state / hash rules as
   the desktop Mod Manager (state in `ModDev\state\ingame_mods.txt`). Unknown dropzone
   files are never deleted; a file changed after deploy is not removed.
3. **In-game UI**: press **F8** to open the Mod Loader window. It lists mods with
   enable/disable checkboxes, descriptions and file lists. Changes to AI tuning files
   apply after the game restarts.
4. **Safety limits stay:** no cheating in online/co-op, no DRM work, no game asset
   redistribution. The DLL is built for the current Steam and Microsoft Store layouts
   (addresses from gz-console-thingy, checked by the "Avalanche Engine" string at load).
   A game update can break the overlay; the log is `ModDev\logs\mod-loader.log`.
5. **Removal**: "Remove In-Game Menu" in the desktop Mod Manager restores the backed-up
   file or deletes the DLL, and removes the state record.

## Consequences

- The game folder now contains one extra file (`xinput9_1_0.dll`) while the menu is
  installed. Steam "verify files" does not know about it; remove it with the desktop
  button before troubleshooting.
- Games updates may change the hook addresses; rebuild/update the loader then.
- The desktop Mod Manager and the in-game menu keep separate toggle lists
  (`state/deploy.json` vs `state/ingame_mods.txt`). Use one manager for a mod; if you
  switch, disable mods in the other manager first.
- The DLL forwards `XInputGetState` / `XInputSetState` to the real system
  `xinput9_1_0.dll`, so controllers keep working.
