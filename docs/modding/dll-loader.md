# Inside the ImprovisedGZ Loader DLL

- **Status:** Active (written 2026-12-22)
- **Game build:** `17040772` (Steam; some Store addresses exist)
- **Loader version:** `0.9.217`

The loader is an opt-in proxy DLL named `xinput9_1_0.dll` in the game folder.
Windows loads it early because the game imports XInput. The DLL forwards real
XInput calls to the system DLL, then installs its own hooks and overlay.

## 1. Source files

| File | Role |
|---|---|
| `src/main.cpp` | `DllMain`, XInput proxy exports, startup mod sync; logs loader version `0.9.217` |
| `src/gz_mods.cpp/.hpp` | Scan/deploy/undeploy folder, zip and built-in mods |
| `src/overlay.cpp/.hpp` | MinHook WndProc + render flip hooks, ImGui UI, hotkeys |
| `src/gz_plugins.cpp/.hpp` | Plugin loader for folder mods with an `entry` DLL (API v1) |
| `include/gzmod/gzmod_api.h` | Versioned C plugin API header (see section 10) |
| `plugins/god_mode/god_mode.cpp` | `god_mode` plugin DLL (`ModDev\mods\god_mode\bin\gzmod_god_mode.dll`) |
| `plugins/stash_per_base/stash_per_base.cpp` | `stash_per_base` (Disable Stash) plugin DLL (`ModDev\mods\stash_per_base\bin\gzmod_stash_per_base.dll`): hides the shared stash via getter hook while ON |
| `src/gz_ai.cpp/.hpp` | Built-in `ai_adventurers` feature (about 12,900 lines); shared spawn/raycast helpers for `loot_scatter` |
| `src/gz_loot_scatter.cpp/.hpp` | Built-in `loot_scatter` feature: extra loose loot items next to real loot, at POIs and around the player |
| `src/gz_loot_items.hpp` | Generated item spawn tag table for `loot_scatter` (`labs/gen_loot_items.py`, 454 tags) |
| `src/gz_vault.cpp/.hpp` | Built-in `vault` feature: vault obstacles, holster, head bob |
| `src/gz_shader_fx.cpp/.hpp` | Built-in `wind_shockwave` + `shader_tuner` features (VS/PS b13 constant buffers) |
| `src/gz_debug_visuals.cpp/.hpp` | Built-in `debug_visuals` feature (F11): ImGui in-world perception overlay (vision cones, hearing rings, line of sight, markers) |
| `src/gz_build.cpp/.hpp`, `src/gz_symbols_17040772.inl` | Named build symbol table + JSON address overlay (section 11) |
| `src/gz_engine.cpp/.hpp` | Shared memory/page/byte/symbol-check helpers, `CallVfunc` |
| `src/log.cpp/.hpp` | Append-only log at `ModDev\logs\mod-loader.log` |
| `src/gz_weapon_catalog.hpp` | Weapon tag/item ids used by AI peers |
| `src/gz_cloth_catalog.hpp` | Clothing part ids used by AI peers |
| `xinput9_1_0.def` | Exports `XInputGetState` and `XInputSetState` |
| `deps/` | Dear ImGui 1.92.7, MinHook, miniz 3.1.0, imgui-cmake |

## 2. Startup sequence

### 2.1 `DllMain`

`main.cpp` does this on `DLL_PROCESS_ATTACH`:

1. Check `GetModuleHandleW(L"GenerationZero_F.exe")`. If it is not the game
   process, do nothing.
2. `Store().Init()` finds the game folder from the running exe, sets
   `ModDev\logs\mod-loader.log`, loads state, and scans `ModDev\mods`.
3. `Store().SyncAtStartup()` re-applies enabled data mods to `dropzone\`.
4. `OverlayInitHooks()` installs the overlay and initializes all features.

`DllMain` must stay short. Do not do heavy work there. Game calls happen later
on the render thread from `AiOnFrame()` / `CheatsOnFrame()`.

### 2.2 Build detection and base offset

`OverlayInitHooks()` reads the module base of `GenerationZero_F.exe` and computes:

```cpp
uintptr_t offset = base - 0x140000000ULL;
```

It detects the build by checking the string `"Avalanche Engine"` at:

| Build | Address |
|---|---|
| Steam | `0x141b60a40` |
| Store | `0x141c1fbe0` |

If neither string matches, the loader logs `Sanity check failed: unknown
Generation Zero version` and installs nothing.

All feature addresses are then `hard_coded_address + offset`.

### 2.3 Base hooks (`overlay.cpp`)

| Hook | Purpose |
|---|---|
| `WndProc` (`Steam 0x1400a4b40`, `Store 0x1400a3430`) | Key handling, ImGui input, track left mouse for player firing fallback |
| Graphics flip (`Steam 0x141784320`, `Store 0x14181a860`) | Render ImGui, run `CheatsOnFrame()` and `AiOnFrame()` every frame |

The flip hook receives a render parameter struct. The loader reads the D3D11
device context and swap chain from it:

```cpp
#pragma pack(push, 1)
struct InternalRenderStruct
{
    char _pad[0x8020];
    ID3D11DeviceContext* m_deviceContext;
};
struct RenderParams
{
    InternalRenderStruct* internalStruct;
    void* unknown1;
    void* unknown2;
    void* unknown3;
    IDXGISwapChain* swapChain;
};
#pragma pack(pop)
```

The overlay saves and restores the game's render target and viewport around
ImGui drawing, then calls the original flip function.

### 2.4 Hotkeys

| Key | Handler |
|---|---|
| F8 | Toggle overlay window |
| F6 | Toggle `god_mode` built-in mod |
| F9 | Request one AI peer spawn (`ai_adventurers`) |
| F11 | Toggle `debug_visuals` built-in mod |

Key handling ignores key repeat with `(lParam & 0x40000000) == 0`. When the menu
is visible, game input is swallowed and the cursor is shown. F10 was used in
old tests; Windows sends F10 as `WM_SYSKEYDOWN`, not `WM_KEYDOWN`. Avoid F10 for
hotkeys.

## 3. Mod store

`ModStore` does four jobs:

1. **Scan** `ModDev\mods` for folder mods and zip mods.
2. **Deploy** a mod: copy files to `dropzone\`, back up any existing file,
   record SHA-256 and backup path.
3. **Undeploy** a mod: restore backups or delete files recorded for that mod.
4. **Sync** at startup: force all enabled mods into `dropzone\`.

Built-in mods are not deployed. `LoadState()` reads `mod.json` `"builtin"` keys
from every folder mod and loads the shared state file `state\mods.json` (the
same file the desktop Mod Manager uses); the enabled builtin ids go into
`m_builtinOn`. Features check them with:

```cpp
if (!Store().IsBuiltinEnabled("ai_adventurers"))
    return;
```

`state\mods.json` is JSON, version 2:

```json
{
  "version": 2,
  "mods": {
    "god_mode": { "enabled": true, "builtin": "god_mode", "files": {} },
    "example_scout_damage_x2": {
      "enabled": true,
      "files": {
        "ai/tuning/scout.aitunec": {
          "hash": "<sha256>",
          "backup": "backups/...",
          "size": 6120,
          "deployed_at": "2026-12-19T13:33:13",
          "src_size": 6120,
          "src_mtime": "<FILETIME ticks>",
          "dst_size": 6120,
          "dst_mtime": "<FILETIME ticks>"
        }
      }
    }
  }
}
```

If `mods.json` does not exist, the loader reads the old files
`state\ingame_mods.txt` and `state\deploy.json` once and writes `mods.json`. It
writes the file with a temp file and `MoveFileExW` replace. The desktop app uses
the same temp-file replace.

The four optional stamp fields are the fast-startup cache. On deploy, the
loader records the mod source size and mtime and the dropzone file size and
mtime (zip mods use the entry size and CRC plus the zip file stamp). At the
next start, `DeployMod` skips a file when its source and target stamps still
match the record: no file read and no hash. If any stamp differs, it reads and
hashes the file and repairs or redeploys it as before. `UndeployMod` uses the
target stamp for the modified-file check and hashes only when the stamp
changed. Records without stamps (legacy or desktop-written) take the slow
hash path once and get stamps on the next deploy.

Encoding details and layout rules are in [`data-mods.md`](data-mods.md).

## 4. Built-in feature: God Mode

`gz_cheats.cpp` is the simplest complete feature. Use it as a template.

1. `CheatsInit(offset, steam)` locates:
   - `CNetworkPlayerManager` instance slot: Steam `0x142adea38`, Store `0x142bec088`.
   - `CDamageable::SetInvulnerable`: Steam `0x1406e3b00`, Store `0x1406e3710`.
   - `CDamageable::IsInvulnerable`: Steam `0x1406db850`, Store `0x1406db460`.
2. `GetPlayerDamageable()`:
   - reads manager pointer from slot,
   - reads local `CNetworkPlayer*` at manager `+0x68`,
   - reads character at `CNetworkPlayer+0x150`,
   - returns the character pointer (CCharacter starts with CDamageable).
3. `CheatsOnFrame()` runs every rendered frame:
   - If `god_mode` is on, calls `SetInvulnerable(dmg, true, 0xffffff)` on first
     use, after respawn, and whenever `IsInvulnerable` returns false.
   - If `god_mode` is off and it was applied, clears invulnerability.
4. Logs only on state changes and on set failure.

Patterns to copy:

- `SafeReadPtr` uses `__try/__except` and rejects pointers below `0x10000`.
- `MemoryOk` checks `VirtualQuery` state/protection; executable check accepts
  only `PAGE_EXECUTE*` pages.
- Do not cache a character pointer across respawns; read it again each frame.

## 4b. Built-in feature: Debug Visuals (F11)

`gz_debug_visuals.cpp` draws an in-world overlay while `debug_visuals` is
enabled. It uses `ImGui::GetBackgroundDrawList()` inside `RenderUI()` (after
`ImGui::NewFrame`, before `ImGui::Render`) and does not touch game state.

- **Camera:** read `CGameCameraManager` from the slot (Steam `0x142ABDBA0`,
  Store `0x142BCB150`), view matrix at `+0x530` (16 floats row-major; rows 0..2
  are right/up/forward, row 3 is the camera position) and the vertical world
  FOV at `+0x5F0` (loader 0.9.121: the value is a vertical angle, for example
  1.134 rad = 65 deg for GameFOV 52 + first-person offset). FOV values over 6
  are treated as degrees; an invalid FOV falls back to 60 deg vertical.
  Projection uses `tanV = tan(fov / 2)` for up and
  `tanH = tanV * screenWidth / screenHeight` for right.
- **Machine data:** `AiCollectDebugMachines` calls the same animal population
  scan as the AI peers (`ScanMachines`), reads forward from the character
  world matrix (`+0x3AA8`), health (`+0x294`) and max health (`+0x210`), sorts
  by distance and caps at 32 machines inside max distance + 5 m. The scan and
  line-of-sight rays run every 150 ms in `DebugVisualsOnFrame()`; human peers
  (`AiCollectDebugPeers`, from `g_peers`) every 500 ms.
- **Line of sight:** `AiDebugLineClear` calls `StrictRay` with the machine
  character ignored. Hits in the last 7% of the line count as clear (player
  body at the end point). Result: 1 clear, 0 blocked, -1 unknown. Only the
  nearest 12 machines get a ray per scan.
- **Perception values:** hard-coded base species constants taken from
  `settings/hp_settings/animal_senses.bin` (sheet `species_data`): vision
  standing 30/80 m and 45/90 deg, hearing standing 10/20 m. The runtime species
  is not identified, so all machines use the base values; labels say `Machine`.
- **Controls:** F11 calls `ToggleDebugVisuals()` (`Store().SetEnabled`), the F8
  section toggles options and saves `state\debug_visuals.txt`, the hint adds
  `(F11): Debug visuals ON/OFF`.

Guide: [`../user/debug-visuals.md`](../user/debug-visuals.md).

## 5. Built-in feature: AI Adventurers

`gz_ai.cpp` is a large feature that spawns 4 emulated remote players as
autonomous companions/enemies. Full architecture and build-along guide:
[`guides/creating-an-ai-peer.md`](guides/creating-an-ai-peer.md).

Summary of its runtime pieces:

- **Spawning:** creates a `CNetworkPlayer` entry with `AddPlayer`, sets peer id
  and guid, then calls `CPlayerSpawnManager::SpawnPlayer` with a remote player
  entity (`tp_player_character`).
- **Network emulation:** hooks `CNetworkPlayerManager::FindPlayer` so hidden
  peers resolve by peer id; creates/applies peer network components; feeds
  appearance, animation state, aim ray, input and weapon state.
- **Movement:** uses the game character move step with Havok proxy, with a
  ground-ray fallback when the proxy does not move.
- **Combat:** real spawned weapon items on the peer hotbar, real
  `CBulletWeaponBase` fire, traveling peer bullets checked against the world
  with `CPhysicsSystem::Raycast`, real damage via `CAnimalHealth::ApplyDamage`
  for robots and `CDamageable::SetHealth` for the player (after god-mode
  invulnerability check).
- **AI:** perception scan of machine populations, line of sight, robot-first
  targeting, objectives (robots, kill site, loot container, base/control
  point, player hunt), cover, healing, respawn, relocation.
- **HUD:** hook on coop marker draw to hide AI peer markers while peers stay
  registered as players so machine AI runs around them.

### MinHook hooks installed by AI Adventurers (Steam)

| Address | Function | Detour |
|---|---|---|
| `0x1409ed860` | Player spawn entity-loaded event | Log spawn/load, local body hide |
| `0x1408CD2E0` | `CAnimalHealth::ApplyDamage` | Record real robot damage events |
| `0x14074CAD0` | `CBulletWeaponBase::Fire` (full path, vtable slot 44) | Record real gunfire events |
| `0x1409F3B80` | `CNetworkPlayerManager::FindPlayer` | Resolve hidden peers by peer id |
| `0x140C23EF0` | Coop HUD marker update | Hide markers for AI peers |
| `0x14072E060` | Weapon local-player control check | Return 0 for peer weapons so remote aim ray is used |

Each hook is installed once after validating the address with `MemOk` and the
prologue bytes with `BytesMatch`. A failed hook logs a line and leaves the
game running without that hook.

### MinHook hook installed by Ballistics (Steam)

| Address | Function | Detour |
|---|---|---|
| `0x140724c00` | `CBulletWeaponBase` fire ray prep (vtable slot `0x1A8`) | After the original fills the shot matrix, rotate the local-player shot direction by the calibrated drop at the physics-ray hit range |

The shot matrix out pointer (`rdx`) has row 0 at `+0x00`, row 1 at `+0x10`,
the shot direction at `+0x20` and the aim point at `+0x30`. `gz_ballistics.cpp`
checks the local player equipment slots (`char + 0x2C98`, 8 slots of `0x58`) so
only your weapon changes. The mod uses `AiWeaponKindForItem` and
`AiBallisticRayDistance` from `gz_ai.cpp`; the drop solver is a small RK4
integrator with gravity and quadratic drag, see
[`../user/ballistics.md`](../user/ballistics.md).

## 5.1 Built-in feature: Loot Scatter

`gz_loot_scatter.cpp` runs from `FlipCallback()` every rendered frame while the
`loot_scatter` built-in mod is enabled. It places one real loose loot item
every 1.5 s. Items are real world pickup entities with models and an interact
pickup, not loot containers and not inventory item entities. The item list is
`src/gz_loot_items.hpp` (generated by `labs/gen_loot_items.py` from
`settings/spawn_defs`, build `17040772`, 19 tags). The generator keeps only
templates whose `.epe` has `CRigidObject`, `COutline` and a
`graphs/interact_loot*` pickup graph:

- consumables: world pickup prop tags (`prop` tag in `spawn_prop_defs.bin`:
  `equipment_consumable_firstaid_simple/standard/advanced_01_prop`,
  `equipment_consumable_adrenaline_01_prop`, `equipment_apple_prop`,
  `equipment_consumable_food_semla_01_prop`),
- lure radios and boombox: `civilian_01_radio_01`, `civilian_01_radio_03`,
  `boombox_01` (world pickup props in `spawn_prop_defs.bin`),
- twigs (`loot_spawned_item_twigg_01-04`) and crafting resources
  (`loot_spawned_resource_*`) from `spawn_loot_defs.bin`.

Weapons, attachments, sights and optics are not used: `spawn_sight_defs.bin`,
`spawn_equipment_defs.bin` and `spawn_player_weapon_defs.bin` point to
inventory item prefabs with no world model or pickup graph (spawned as
`CWeaponModItem`, `CBulletWeaponBase`, `CScopeItem`, `CSilencerItem`), so they
cannot be seen or picked up in the world.

Algorithm (0.9.98):

- One spawn tick per 1.5 s. Skip until the player transform is valid (not
  `(0, 0, 0)` during level load).
- 80% of ticks (when any exist) pick a real `CLootCrate` within 100 m of the
  player via `AiLootCollectCrates` (world network list, crate position at
  `+0x100`) and try a point 0.9-2.4 m from it on the same floor (ground within
  2.5 m of the crate height). Spots right on items spawned by this feature are
  skipped as anchors. This puts items next to real loot and inside buildings.
  In tests so far the scan returned 0 containers.
- Fallback when no real crate is near the player: 40% of ticks pick a random
  POI from `kRestAnchors` (91 safehouse/house/camp/bunker hints in
  `gz_house_points.hpp`) within 100 m of the player and try a point 2.5-14 m
  from it; the rest try an 8-26 m ring around the player, so most items land
  close to the player.
- Up to 12 candidates per tick. A candidate is rejected when it is closer than
  8 m to the player, closer than 2.5 m to a remembered item, or has no valid
  spot from `AiLootFindSpot`.
- `AiLootFindSpot` (geometry box test, sized for small item models): ground via
  `FindGroundY`; ground at four points 0.3 m around the spot within 0.3 m of
  the spot height (flat surface, no slope or stair); no ceiling or roof hit
  below 1.8 m above the ground; 8 rays fired inward from 0.55 m around the
  spot at heights 0.2, 0.6 and 1.1 m must all be clear. Geometry anywhere in
  that box rejects the spot, and the inward rays also catch a center that is
  already inside a wall or prop.
- `AiLootSpawnTag` resolves the tag with `ParseTags`/`GetRes` to a spawn id and
  calls `CSpawnSystem::SpawnEntity`. `OnWeaponSpawnCb` logs each spawned item
  (`Loot scatter spawn: item=...`) and does not bind it to an AI peer.
- A fixed 512-entry ring remembers item x/z positions. Logs: `Loot scatter:
item=... mode=crate|poi|ring ...` for each item, a 30 s summary with the
anchor count (`anchors=usable/total`), and `Loot scatter: on/off`.

## 6. Safe-call helpers

The loader uses three levels of protection:

```cpp
// Read bytes without crashing on a bad pointer.
bool SafeRead(uintptr_t addr, void* out, size_t n);
// Write bytes and verify.
bool SafeWrite(uintptr_t addr, const void* in, size_t n);
// Query memory protection. needExec=true requires PAGE_EXECUTE*.
bool MemOk(uintptr_t addr, bool needExec);
// Compare bytes to a known prologue.
bool BytesMatch(uintptr_t addr, const uint8_t* bytes, size_t n);
```

For direct game calls, wrap in `__try/__except` and return a failure value:

```cpp
__try {
    result = g_spawnPlayer(mgr, peerId, mat, 0xFFFFFFFFu);
} __except (EXCEPTION_EXECUTE_HANDLER) {
    result = -1;
}
```

After every write that changes game state, read the value back and log it. If
the read back does not match, stop and undo when possible.

## 7. Logging

Use `LogLine(std::string)` with a stable tag prefix. The log is the only
practical way to debug a running game. Suggested prefixes:

| Prefix | Meaning |
|---|---|
| `AI peer registered:` | Peer body found in network player list |
| `AI remote spawn:` | Spawn manager call and result |
| `AI peer list:` | Network player list edits |
| `AI peer engage:` | Target acquired |
| `AI peer fire:` | Weapon fire attempt and result |
| `AI peer hurt:` | Peer took damage |
| `AI peer relocate:` | Peer teleported to stay near player |
| `AI peer respawn:` | Downed peer revived |
| `AI peer marker:` | HUD marker hiding |
| `God mode` / `Hotkey F6` | Built-in cheat state |

Keep noisy per-frame logs rate-limited. The log grows quickly during combat.

## 8. Adding a built-in feature

Step-by-step worked example:
[`guides/creating-a-dll-feature.md`](guides/creating-a-dll-feature.md).

Checklist:

1. Add `ModDev\mods\<id>\mod.json` with `"builtin": "<id>"`.
2. Add `src/gz_<feature>.hpp` and `.cpp`.
3. Add the `.cpp` to `CMakeLists.txt` target sources.
4. Add `Init(offset, steam)` called from `OverlayInitHooks()` after build
   detection.
5. Add `OnFrame()` called from `FlipCallback()` every rendered frame.
6. Add hotkey handling in `WndProc()` if needed.
7. Validate all addresses and bytes. Log once on success and failure.
8. Build target `xinput9_1_0`. Test offline.

## 9. Build and dependencies

`CMakeLists.txt` links `imgui`, `minhook`, `miniz`, `d3d11`, `dxgi`, `dxguid`,
`user32`, `gdi32`, `bcrypt`. It copies the DLL to `apps/gz-mod-loader/dist`
after build. It does **not** install into the game folder; use the GUI button
or copy manually while the game is closed.

## 10. Plugin API (v1)

Full API reference and a minimal plugin example: [`plugin-api.md`](plugin-api.md).
The header is shipped in the package as `docs/modding/reference/gzmod_api.h`.

A folder mod can contain its own DLL. `mod.json` needs `"entry": "bin/<name>.dll"`
(keep `"builtin"` or use the folder name as the mod id). The loader reads
`entry` in `ScanMods()`, loads every plugin DLL on the first rendered frame (not
from `DllMain`, so `LoadLibrary` is safe), and calls the exported
`GzModLoad(const GzModApi*)`. The plugin returns 1 to accept the API; any other
value makes the loader unload it. An optional `GzModUnload()` export runs at
game exit. Zip mods cannot ship plugins.

`GzModApi` (`include/gzmod/gzmod_api.h`, `GZMOD_API_VERSION 1`):

| Field | Use |
|---|---|
| `struct_size`, `api_version` | Check both before using any field |
| `build` | `GZMOD_BUILD_STEAM` (1) or `GZMOD_BUILD_STORE` (2) |
| `module_base`, `module_offset` | Real load base of the exe and `base - 0x140000000` |
| `mod_id` | Folder name of the mod in `ModDev\mods` |
| `log(msg)` | Writes one line to `ModDev\logs\mod-loader.log` |
| `is_enabled(mod_id)` | 1 when the mod is enabled in the F8 menu (built-in id or folder name) |
| `resolve(rva)` | `rva + module_offset` for RVA-style addresses |
| `mem_readable`, `mem_executable` | `VirtualQuery` checks |
| `mem_read`, `mem_write` | Exception-guarded copies; return 1 on success |
| `hook_create`, `hook_enable`, `hook_disable` | MinHook wrappers; the original runs through the saved pointer |
| `add_frame_callback(fn, user)` | Runs `fn` once per rendered frame; handle >= 0 or -1 |

Frame callbacks run from `FlipCallback()` before the loader menu. A callback that
raises an exception is logged and disabled. `Plugins:` log lines show load,
reject and unload events.

Example: `plugins/god_mode/god_mode.cpp` is the old built-in God Mode moved to a
plugin. It calls only the API: `resolve` for the addresses, `mem_readable` /
`mem_executable` for the build check, `add_frame_callback` for the per-frame
invulnerability logic, and `is_enabled(mod_id)` for the F6/F8 switch.

Build: target `gzmod_god_mode` writes `dist/plugins/gzmod_god_mode.dll` and
copies it to `ModDev\mods\god_mode\bin\gzmod_god_mode.dll`.

## 11. Build symbols and engine helpers

Game addresses are no longer literals in feature files. They live in one table
per build, `src/gz_symbols_17040772.inl`:

```cpp
GZ_SYMBOL("net_player_manager", 0x142ADEA38ULL, 0x142BEC088ULL)
```

Columns are Steam and Microsoft Store RVA-style addresses (0 = unknown). Values
are named keys; for example `net_player_manager`, `game_camera_manager`,
`fov_result_first_person`, `engine_version_string`, `render_flip`, `wndproc`.

- `gz::build::Init(base, offset, build, moddev)` runs in `OverlayInitHooks()`
  right after build detection and before any feature `Init()`.
- `gz::build::Steam("name")` / `Store("name")` return the RVA for one build
  column; `Rva("name")` returns the active build column; `Address("name")`
  returns `Rva + module_offset`. Unknown names log
  `Build symbols: unknown symbol 'name'` and return 0.
- Feature files use macros such as
  `#define kSteamNetMgr (gz::build::Steam("net_player_manager"))`, so existing
  `kSteamX + offset` code keeps working.
- Runtime override without a rebuild:
  `ModDev\\builds\\177040772\\steam.json` or `store.json`,
  `{"symbols": {"name": "0x14..."}}`. The loader logs the override count. Full
guide: [`reference/symbols.md`](reference/symbols.md).

`gz::engine` (`src/gz_engine.cpp`) holds the shared safe helpers that features
used to copy:

| Helper | Use |
|---|---|
| `IsReadable(addr)`, `IsExecutable(addr)` | `VirtualQuery` checks, reject addresses below `0x10000` |
| `ReadBytes`, `WriteBytes`, `Read<T>`, `Write<T>`, `ReadPtr` | Exception-guarded copies |
| `BytesMatch(addr, want, n)` | Guarded byte compare (up to 256 bytes) |
| `ValidateCode(name, addr, prologue, n)` | Executable check + prologue compare; logs `build changed: <name> ...` |
| `CallVfunc<Fn>(obj, byteSlot, args...)` | Reads the vtable, checks the slot is executable, calls it; returns false on a bad object or slot |

Feature files keep their local names (`MemExecutable`, `BytesEqual`, `MemOk`,
`SafeRead`, `SafeWrite`) as one-line wrappers over `gz::engine`. `gz_fov` uses
`ValidateCode` for its settings getter.

Test: `gz_symbols_test` checks the table, both columns, the module offset,
unknown names and the JSON overlay for Steam and Store.

Third-party licenses: ImGui (MIT), MinHook (BSD 2-Clause), miniz (MIT). Hook
addresses for overlay start from the MIT `gz-console-thingy` project; all new
addresses were found from the game exe (see [`reverse-engineering.md`](reverse-engineering.md)).
