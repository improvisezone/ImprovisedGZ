# Troubleshooting and Recovery

- **Status:** Active (written 2026-12-22)
- **Loader:** `0.9.50`
- **Log:** `ModDev\logs\mod-loader.log`

## 1. First checks for any problem

1. Is the game closed when you install the DLL? Check:
   ```bash
   tasklist | grep -qi GenerationZero && echo RUNNING || echo CLOSED
   ```
2. Does `<Game>\xinput9_1_0.dll` exist and match the built hash?
   ```bash
   sha256sum ./xinput9_1_0.dll ModDev/apps/gz-mod-loader/build/Release/xinput9_1_0.dll
   ```
3. Does `ModDev\logs\mod-loader.log` start with the expected version line?
   ```bash
   grep -n "ImprovisedGZ Loader .* starting" ModDev/logs/mod-loader.log | tail -3
   ```
4. Read the last lines before a crash. The last log line is usually the step
   that failed.
5. Check that the test was offline/single-player and on a test save.

## 2. Loader DLL does not load

| Symptom | Cause | Fix |
|---|---|---|
| No `ImprovisedGZ Loader ... starting` line | DLL not in game folder, wrong name, or game not started | Copy to `<Game>\xinput9_1_0.dll` next to `GenerationZero_F.exe` |
| Log line missing, exe is not game | `DllMain` exits unless process module is `GenerationZero_F.exe` | Make sure the DLL is loaded by the game, not a tool |
| `Sanity check failed: unknown Generation Zero version` | Game updated; build addresses changed | Rebuild addresses with the RE guide; do not force hook |
| `Overlay hooks failed - in-game menu is not available` | WndProc/flip hook or MinHook failed | Check log for WndProc/flip message; game update likely changed addresses |
| `Hooks installed (Steam build)` but no F8 menu | Overlay init failed after hook install (D3D11 swap chain) | Check log for `Overlay initialized` and D3D errors |
| Controller stopped working | XInput proxy did not load real system DLL | Check `EnsureRealXinput`; remove DLL to confirm |

The DLL forwards `XInputGetState` and `XInputSetState` to
`C:\Windows\System32\xinput9_1_0.dll`. Do not rename the real system DLL.

## 3. Data mods do nothing

| Check | Detail |
|---|---|
| Steam launch option | Needed: see [`getting-started.md`](getting-started.md) section 3.3 |
| Log warning | `WARNING: game started without --vfs-fs dropzone` means the option is missing |
| Mod layout | `ModDev\mods\<name>\mod.json` + `files\<VFS path>` |
| VFS path | Path must match the unpacked game path with forward slashes (for example `ai/tuning/scout.aitunec`) |
| Mod enabled | Enabled in F8 menu or desktop manager (both write `state\mods.json`) |
| Restart | Files that load at startup need a game restart after enabling |
| Conflict | Log says `Conflict: <mod> already uses <path>` |
| Changed file | Disable refuses if a deployed file changed after deploy; restore or force |
| Wrong manager | If desktop and F8 managers both used, disable in the other one first |
| Zip layout | `mod.json` + `files\...` entries, or raw VFS tree |
| Unsupported format | ADFB read-only, BC7 textures, mesh geometry, etc. cannot be compiled |

Check the log for `Enabled`, `Disabled`, `Conflict`, `Backup failed`,
`Missing mod file`, or `Cannot extract from zip`.

## 4. Built-in mod is off or will not toggle

- Built-in mod needs `"builtin": "<id>"` in `mod.json`.
- The desktop Mod Manager cannot enable built-in mods; use F8 or a hotkey.
- Built-in state is the `enabled` flag for the mod in `ModDev\state\mods.json`
  (shared with the desktop Mod Manager).
- If you edited `mod.json` while the game is running, press **F8 > Reload
  list** (or restart) to rescan.

## 5. God Mode problems

| Symptom | Cause | Fix |
|---|---|---|
| `God mode disabled: game address check failed` | Address invalid for game build | Re-find addresses, update table |
| F6 does nothing | `god_mode` mod folder missing or game window not focused | Check `ModDev\mods\god_mode\mod.json`; focus game |
| God Mode shows ON but player takes damage | Character was respawned/changed and log shows no reapply | Check `God mode ready`; read `GetPlayerDamageable` path; log pointer changes |
| Cannot turn off | Player pointer changed between frames | Disable feature or restart; log `God Mode OFF` |

God Mode sets `CDamageable::SetInvulnerable` with flags `0xFFFFFF` and checks
`IsInvulnerable` every frame. It also blocks peer damage through the same
invulnerability check.

## 6. AI Adventurers problems

### No peers spawn

Check the log for these lines in order:

1. `AI adventurers disabled: game address check failed` -> build/address issue.
2. `AI ambient spawn: peerSlot=1 ... call=ok active=0 target=4` -> spawn call
   accepted.
3. `AI remote net player: created ... playerCount 1 -> 2` -> network entry
   added.
4. `AI remote spawn: SpawnPlayer(peer=1) ret=1` -> spawn accepted.
5. `AI peer registered: peer=1 ...` -> character exists.
6. `AI ambient spawn: ... active=3 target=4` then `AI peer list: peer=1 moved
   out ...` for the 4th peer.

Common causes:

| Symptom | Cause | Fix |
|---|---|---|
| No `AI ambient spawn` line | `ai_adventurers` builtin off; no local player; loading busy | Enable in F8; load a save; wait 5 s after load |
| `AI ambient spawn: no verified ground` | Terrain/raycast found no point 300-900 m away | Retry runs every 4 s; try open area |
| `AI remote net player: player list is full (4 players)` | Trying to add 5th entry | Free a list slot first (4th peer logic) |
| `AI peer list: list full and no ready peer` | All peers still loading | Wait; spawn retries after 4 s |
| `AI remote spawn: player spawn manager is busy loading` | Previous spawn/level load still running | Wait up to 15 s |
| `AI remote spawn: SpawnPlayer ... ret=0` | Spawn refused | Check network entry fields and `LogNetState` |
| `AI peer registered` but invisible | Appearance/desc not applied, base body replaced, or component owner wrong | Check `AI peer appearance` lines; verify `parts` > 0 and local/peer pointers differ |

### Peer is invisible or a floating backpack

- Check `AI peer appearance: peer=N descCopy=ok apply=ok parts=12`.
- `descCopy=failed` or `deferred: component owner does not match` means the
  per-player component was not made correctly.
- Old bug: randomizing type 0 base head/body items made the body invisible.
  Keep base items; only swap outer clothing with matching categories.
- 0.9.50+: after setup every peer leaves the network player list
  (`AI peer marker: peer=N removed from network player list ...`), so no coop
  slot is used. Machine AI around peers is kept active by the world-anchor
  hooks; check `AI aggro: world anchor hooks on (4/4; peers stay out of player
  list)` and `AI aggro: peer=N is nearest world anchor ...`. If those hooks
  fail, robots near peers can stay dormant and not fight back. The HUD marker
  hook stays only as a fallback for the short spawn window.

### Peers do not move

- Check whether the game proxy moves: log `useFallback` state, `pfxSpeed`, and
  `AI peer tick` lines.
- Proxy path requires `PfxSetTransform` (`0x1402403B0`) before `CharMoveStep`
  (`0x14061E450`) and reading back via `PfxGetTransform` (`0x14022A5A0`).
- If `useFallback` is on, movement is the ray/A* fallback. Validate raycast
  setup (vtables, ray vector at `+0x0C`, filter object).
- Frame ray budget exhausted -> checks fail -> peer appears stuck. Keep caches
  and throttles; do not add uncached rays.

### Peers shoot through walls or hit nothing

- Check raycast setup and strict result handling.
- Only `kRayClear` may permit line of sight/aim/bullet travel. `kRayUnknown`
  must block.
- Peer bullet step ray uses `Reason=wall/unknown_ray` logs; check them.
- Peer weapon needs `WeaponLocalControlDetour` returning 0 so the remote aim ray
  is used; otherwise bullets follow the weapon object's default direction.
- Verify aim ray fields: `netComp+0x2B0` origin, `+0x2BC` point, `+0x2F0` valid.

### Peers cannot damage robots, or robots ignore them

- Robot damage path: `CAnimalHealth::ApplyDamage` (`0x1408CD2E0`), health at
  `animal+0xE0`. Check `AI peer bullet hit ... hp=...->...` lines.
- Robots fight back only when the peer is in the network player list. Check
  peers are in list (3 of 4). Hiding peers from the list stops machine AI
  around them.
- Peer faction is `-1` (None), which is hostile to FNIX and others. If you
  change faction to 0, robots may ignore peers; to 2, FNIX treats them as
  friendly.
- Robot target scans need the reserve world slot (`0x142ABEED8`).
  Check `AI perception: reserve world not found` or `reserve slot not valid`.

### Peers ignore the player, or attack the player too early

- Robot priority rule in `RefreshPeerTarget`: if any robot is valid, select
  robot; player only when no robot valid.
- Objective priority: robot goals (`2`, `3`) beat `hunt_player`; a
  `hunt_player` goal cancels when any robot is near.
- If peers never attack player, check player is alive, within 450 m, and
  visible/heard (150 m sight/45 m hearing; 110 m with gunfire), and that
  `playerValid` is true.

### 4th peer missing or list errors

- Check `AI peer list: peer=1 moved out ... count=4->3` and then
  `AI remote net player: created ... playerCount 3 -> 4`.
- Only 4 entries exist (local + 3 remote). `FreeNetPlayerListSlotForPeer` needs
  one ready active peer with `descApplied && netComp && peerComp`. If none is
  ready, the spawn retries later.
- Do not write `playerCount = 5`; the array is inline and the next field is the
  local player pointer.

### Peer markers visible

- Check `AI peer marker: HUD marker hook on (peers stay in network player list)`.
- If it says `HUD marker address not valid (bytes mismatch)` or `hook failed`,
  the build changed or you are on the Store build (no verified HUD address).
- Markers for the one peer out of the list do not exist; markers for in-list
  peers are skipped only while the HUD call runs.

### Peers far from player or missing after fast travel

- Log `AI peer relocate: peer=... new=... distPlayer=...`.
- Relocate triggers past 900 m with a 2 s cooldown, including downed peers.
- If no verified ground is found, relocation waits and retries; spawn/respawn
  tries random points plus fixed rings 400/650/850/900 m.
- After a level change, all peers reset and respawn 6 s later; check
  `AI remote: level changed, AI peer state reset` line.

## 7. Game crash right after a mod action

1. Find the last log line. That is the failing step.
2. Common crash causes we already fixed (do not reintroduce):
   - Writing peer inventory lists that the game already fills.
   - Passing a null weapon controller to equipment assign.
   - Writing a spawned world weapon object pointer into an equipment slot.
   - Invalid vtable/ray setup or wrong ray vector offset.
   - Calling game functions without `__try/__except` or pointer validation.
3. Remove `xinput9_1_0.dll` from the game folder to get a clean game, or use
   **Remove In-Game Menu** in ImprovisedGZ Studio. Close the game first.
4. Check `ModDev\backups` for any data files that need restore.
5. If the save is affected, use a backup save. Test on a dedicated save.
6. Compare the DLL hash with `state\overlay_dll.json` to confirm what was
   installed.

## 8. Rebuild and recovery steps

### Remove the loader DLL

Close game, then delete `<Game>\xinput9_1_0.dll`. If a backup exists in
`ModDev\backups`, restore it. Delete or clear `ModDev\state\overlay_dll.json`
only through the GUI remove action (it tracks backups).

### Revert a data mod

- Use the F8 menu checkbox or desktop Mod Manager **Disable** to restore
  backups/remove deployed files.
- If a file was modified after deploy and disable refuses, inspect the file and
  restore the backup manually from `ModDev\backups\<time>-...`.
- Never delete unknown files in `dropzone\`.

### Reset all mod state

1. Close the game.
2. Disable mods in the in-game menu before removing the DLL (or manually remove
   deployed files recorded in `state\mods.json`).
3. Remove the DLL.
4. Check `dropzone\` against `ModDev\backups`.
5. Steam **Verify integrity of game files** can replace modified game files, but
   do not rely on it while mods are active. Our tools never modify archives or
   the game executable.

### Game update

1. Start the game and read the log for `Sanity check failed`, `bytes mismatch`,
   `address not valid` or `hook failed`.
2. The loader disables only the failing feature. Do not force hooks on a new
   build.
3. Re-find addresses with [`reverse-engineering.md`](reverse-engineering.md),
   update the tables and prologues, rebuild and test.
4. Data mods may also need re-testing if a patch changes formats or paths.
