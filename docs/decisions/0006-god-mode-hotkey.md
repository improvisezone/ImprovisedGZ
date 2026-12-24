# ADR-0006: God Mode built-in mod with F6 hotkey

- **Status:** Accepted (user request, 2026-12-19)
- **Date:** 2026-12-19
- **Deciders:** user, agent

## Context

The user asked for a god mode mod with a keybinding toggle. A data-only mod
cannot toggle invulnerability with a key, because GZ has no script runtime and
no data setting for player invulnerability. The opt-in in-game loader DLL
(ADR-0003) already runs inside the game process and renders an ImGui overlay.

## Decision

1. **Built-in mod.** `ModDev/mods/god_mode/mod.json` has `"builtin":
   "god_mode"` and no `files/` folder. The loader lists it as **God Mode (F6)**
   in the F8 menu. Enabling it saves `enabled god_mode` in
   `ModDev/state/ingame_mods.txt`; no files are copied to `dropzone`.
2. **Hotkey.** In game, **F6** toggles the same switch. The bottom-left hint
   shows `(F6) God Mode: ON/OFF` (green when on). The F8 menu checkbox works
   too.
3. **How it works.** `src/gz_cheats.cpp` reads the local player through the
   game's `CNetworkPlayerManager` instance pointer, local player offset `0x68`
   and character pointer offset `0x150`, then calls the game's own
   `CDamageable::SetInvulnerable(player, enabled, 0xffffff)` and
   `IsInvulnerable`. It applies once when entering game, again after a respawn
   or character change (pointer change), and calls `SetInvulnerable(false)` on
   disable if it was applied. Addresses are the Steam and Microsoft Store
   addresses from the MIT `gz-console-thingy` project; at load the DLL checks
   the memory is committed/executable and disables the feature with a log line
   if the game version does not match. The existing "Avalanche Engine" string
   check still guards the build.
4. **Scope/safety.** Single-player/offline use only; not for co-op play. The
   DLL still never changes game archives, never patches game code, and every
   data-file change still goes through backup/state/hash rules.
5. **Desktop Mod Manager.** Python `ModStore` reads `builtin` from `mod.json`,
   lists the mod with a note, and refuses to deploy it (the toggle lives in the
   in-game menu).

## Consequences

- The loader DLL now changes runtime player state (invulnerability flag via the
  game's own function). This is an opt-in built-in feature of the loader, in
  addition to ADR-0003's dropzone loading.
- The tests cover the mod store side (`ScanMods`, enable/disable, startup sync)
  but not the game memory side. Log lines `God Mode ready (...)`,
  `God Mode ON: local player is invulnerable` and `God Mode OFF` help verify in
  game. The in-game effect was not checked by the agent.

## UI mods (future)

The user also wants UI mods at some point. Not built now. Starting points for
research are in `docs/research/ui-mods-notes.md`.
