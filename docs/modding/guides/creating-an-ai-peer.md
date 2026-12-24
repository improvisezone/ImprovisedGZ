# Build-Along Guide: An Autonomous AI Peer Companion

- **Status:** Active (written 2026-12-22)
- **Game build:** `17040772` (Steam)
- **Reference code:** `apps/gz-mod-loader/src/gz_ai.cpp` (loader `0.9.50`)
- **Full history:** [`../../research/autonomous-human-ai-plan.md`](../../research/autonomous-human-ai-plan.md)

This guide explains how the `ai_adventurers` built-in mod works and how to build
a similar NPC mod from scratch. It covers the real game systems we call, the
order of operations, the hard limits and the failure modes we hit.

## 1. What an AI peer is

The mod does not use NPC entities or fake damage. Each peer is a **real remote
player entity**:

- a `CNetworkPlayer` entry in `CNetworkPlayerManager`,
- a `CPlayer` and `CCharacter` spawned by `CPlayerSpawnManager::SpawnPlayer`,
- real `tp_player_character` body, animations and skeleton,
- real spawned weapon items and real `CBulletWeaponBase` fire,
- damage through the game's own damage functions,
- movement through the game's character move step and Havok proxy.

The mod supplies the brain: perception, target selection, objectives, aim,
trigger control, movement decisions, cover, respawn and HUD marker hiding.

## 2. Why a data-only mod cannot do this

- There is no human combat AI tuning file. `ai\tuning\*.aitunec` is for
  machines and the RC companion only.
- There is no script VM. GraphLib `.graphc` graphs run on game events and
  cannot drive a new character brain.
- Human NPC entities (`editor\entities\characters\human\npcs\`) use idle/search
  machine behavior trees and have no combat logic.
- Spawning and owning a character requires runtime pointers, hooks and
  per-frame updates.

So the mod is a built-in DLL feature plus an empty marker `mod.json`.

## 3. The hard limits

### 3.1 Team size and the player list

`CNetworkPlayerManager` holds 4 entries:

```text
+0x40  remotePlayers[4]   (slot 0 is the local player entry)
+0x60  playerCount (int, 1..4)
+0x68  local player pointer
```

`AddPlayer` refuses when `playerCount == 4`. The array is inline next to the
count, so you cannot enlarge it with a simple write. The list includes the
local player: **local + 3 remote peers max**.

`SpawnPlayer` needs a network player with matching peer id in that list during
the spawn call. The entity-loaded handler looks up the guid and builds the
`CPlayer`/`CCharacter` for that network player.

Our solution for 7 peers (`kMaxAiPeers = 7`):

1. A new peer spawns into a free list slot (count goes up by 1).
2. If no slot is free, `FreeNetPlayerListSlotForPeer` moves one ready
   peer out of the list. The moved peer stays alive and the DLL keeps driving
   it. `FindPlayerDetour` still resolves it by peer id.
3. After setup, `HidePeerFromNetPlayerList` removes every peer from the
   list (each peer needs `descApplied`, `netComp`, `peerComp` and 2.5 s), so
   the next peer reuses the slot.

Result: 4 active peers; all peers end up out of the network player list (no
co-op slot). The world-anchor hooks in section 3.3 keep machine AI active
around them.

### 3.2 HUD markers

The coop HUD marker update (`0x140C23EF0`) loops the network player list and
draws a distance marker for every remote player (`m_isLocal +0x130 == 0`).
Removing peers from the list hides markers but also stops machine AI around
them (the bug fixed in 0.9.47).

During the short spawn window before a peer leaves the list, the HUD could
draw its marker. The MinHook detour on `0x140C23EF0` hides it:

```cpp
void __fastcall HudMarkersDetour(void* hud, float unk)
{
    // For each active peer: if m_isLocal == 0, save it and write 1.
    // g_hudMarkersOrig(hud, unk);
    // Restore the saved byte for each peer.
}
```

Never leave `m_isLocal = 1` outside this call. Other game systems use it to
pick the peer id and local-player behavior; permanent changes break network
state. After setup the peers are out of the list, so no marker is drawn.

### 3.3 World anchors for machine AI without a player-list slot

Machine groups and their AI use the `CNetworkPlayerManager` list for player
proximity checks. A hidden peer can still be targeted and hurt by a robot
when that robot's AI is already active, but far groups are marked as far from
all players (`CAnimalGroup+0x381`) and removed from the active update list,
so they stay dormant.

To make the reserve world simulate around peers without keeping them in the
list (Steam build, hooked with prologue byte checks):

| Address | Function | Detour effect |
|---|---|---|
| `0x1408D3C20` | Min squared horizontal distance to any network player | Calls original, then returns the smaller distance to any active peer position (no list change) |
| `0x14090E1A0` | `CBtUpdateInterval::Update` (behavior-tree update interval from nearest player distance) | Adds active peers to the manager list only during the call, restores after |
| `0x1408DF380` | Interest spawn-node picker (minimum distance from players) | Same temporary list injection during the call |
| `0x1408D2300` | Random population/group spawn picker (minimum distance from players) | Same temporary list injection during the call |

The temporary injection fills free list slots (at most 3 with the local
player) and rotates the start peer so every active peer is considered over
several calls. Peers are out of the list at all other times. The nearest
distance hook also affects the game's machine-group active/far check
(`0x14090FBF0`) and the behavior-tree distance helper (`0x140520100`), so
robots near a peer stay active and fight the peer. Logs: `AI aggro: world
anchor hooks on (4/4; peers stay out of player list)` and `AI aggro: peer=N
is nearest world anchor ...`.

### 3.3b Nearby, house-defender and adventurer roles

Up to 2 of the 7 ambient peers are **walk-in peers** (`kPeerRoleNearby`,
`kNearbyPeers` in `gz_ai.cpp`). All peers, including these, spawn 300-900 m
from the player (`kAmbientSpawnMinDist`). The walk-in peer gets an area point
(`a.postPos`) 10-24 m from the player (`PickNearbyAreaPoint`). While it is
further than 28 m from that point (`kNearbyArriveRadius`) it walks there by
short meander legs: 25-55 m forward toward the point, plus up to 22 m to one
side. It never jumps near the player. When the player moves more than 70 m from
the area point (`kNearbyRelocateDist`), the area point moves to the player and
the peer walks over (`AI nearby peer retarget:`). Only a walker left more than
1200 m behind (`kNearbyTeleportDist`) is moved to a new far spawn point
300-900 m from the player. Near the area point it behaves as before: engages
targets within 55 m of it (`kNearbyDefendRadius`), walks back when idle and
further than 12 m (`kNearbyReturnRadius`), and respawns there. A walker still
on the way respawns 300-1000 m from the player instead. Logs:
`AI ambient spawn: ... role=nearby ... area=(x, z)`, `AI nearby peer: ...`,
`AI nearby peer approach: ... leg=(x, z) distArea=...`, `AI nearby peer return:`,
`AI nearby peer retarget:`, `AI nearby peer relocate:`, `tactic=nearby`.

Up to 2 of the ambient peers are **house defenders** (`kHouseDefenderPeers` in
`gz_ai.cpp`). They spawn at a house anchor 300-800 m from the player (40 house/safehouse
anchors in `gz_house_points.hpp`, extracted from
`locations/safehouse_hints/*.blo`), stay near that house (`a.postPos`), fight
only targets within 42 m of it, return when idle, respawn at the house, and move
to a new house near the player when the player travels more than 900 m away.
The other peers stay adventurers. Logs: `AI ambient spawn: ... role=house_defender
house=...`, `AI house defender: ...`, `AI house defender return:`,
`AI house defender relocate:`, and `tactic=guard`.

### 3.4 Async spawn

`SpawnPlayer` returns `1` when the load starts, not when the character exists.
Wait and poll the network player list. Do not cache character pointers until
`CNetworkPlayer+0x150` is non-null and stable.

### 3.5 No physics on remote characters by default

Remote characters do not get the full local-player proxy setup. The move step
only places the proxy into the Havok world for local-like characters. The peer
must call `PfxSetTransform` before `CharMoveStep` (see section 7).

## 4. Core state

`AiPeer g_peers[kMaxAiPeers]` is indexed by slot `peerId - 1`. Important fields:

| Field | Meaning |
|---|---|
| `active`, `peerId` | Slot is in use; peer id byte (1..4) |
| `character`, `netPlayer` | `CCharacter*` and `CNetworkPlayer*` |
| `charNetId`, `netComp`, `peerComp` | Character network component and per-player network component (`np+0x170`) |
| `descApplied` | Appearance description applied to the peer |
| `weaponItem[5]`, `weaponCtrl[5]` | Real spawned weapon items and their spawn controllers |
| `weaponReady`, `weaponAssignedSlot`, `weaponSlot`, `equipSlot` | Weapon state |
| `lastHealth`, `deadUntilMs`, `medkits` | Vitals and respawn timer |
| `targetChar`, `targetKind`, `targetPos`, `targetVisible` | Current target (`1` robot, `2` player) |
| `objectiveKind`, `haveObjective`, `objectivePos` | Current goal |
| `useFallback` | Proxy did not move; use ray/A* fallback movement |
| `netListHidden` | Peer is currently out of the network player list |

One global game tick per frame (`AiTickPeers`) updates each active peer.

## 5. Startup and address validation (`AiInit`)

`AiInit(offset, steam)` runs once from `OverlayInitHooks()` after the build
string check. It sets up function pointers and slots with `MemOk`, and checks
prologue bytes for functions we hook or call often.

Global checklist:

- Compute every slot as `SteamOrStoreAddress + offset`.
- Check `kSteamNetMgr`, player spawn manager, parse-tags and get-resource
  addresses. If any fails, log `AI adventurers disabled: game address check
  failed (unknown game version)` and stop.
- Validate raycast addresses; if bad, disable collision (`collision off`).
- Validate `CAnimalHealth::ApplyDamage` bytes; if bad, disable robot damage
  logging/hook.
- Validate `CBulletWeaponBase::Fire` bytes; if bad, disable gunshot hook.
- Validate `FindPlayer`, HUD marker and weapon-local-control addresses only on
  the Steam build; the Store build has no verified addresses for those and
  logs a mismatch message.

Hooks are installed lazily on the first frame, not inside `AiInit`:
`MH_Initialize()` happens after `AiInit` in `OverlayInitHooks()`.

## 6. Spawning a peer, step by step

### 6.1 Add or reuse a network player

If the list already has a remote entry with this peer id, reuse it. If there is
a spare remote entry (`isLocal == 0`, peer id `0xFF` or `0`), reuse it.
Otherwise call `CNetworkPlayerManager::AddPlayer`:

```cpp
// Steam 0x1409eb040
void* np = g_addNetPlayer(netMgr, "", 0, 1, 0);
```

Arguments: `(manager, profileName, a3, a4, isLocal)`.

- `a4 = 1` and `isLocal = 0` for a remote entry. With `a4 = 0` the game attaches
  a local connection component.
- The new object is `CNetworkPlayer`, size `0x188`, appended at
  `remotePlayers[count]`, `playerCount` increments by 1.
- The ctor sets peer id to `0xFF`, `m_isLocal` at `+0x130` to `0`, flag at
  `+0x131` to `1`.

Safety checks after `AddPlayer`:

1. `playerCount` increased by exactly 1.
2. Slot at old count equals the returned pointer.
3. `isLocal == 0`, `flag131 == 1`, old peer id is `0x00` or `0xFF`.
4. Write peer id (`+0x120`), guid (`+0x128`), empty profile name (`+0x1C`),
   then read all three back. Refuse on mismatch.

Our peer ids are 1..4 (same as slot index + 1). Any peer id up to `0xFD` is
accepted by the spawn function, but our slot table is 4 entries.

### 6.2 Spawn the character

Call `CPlayerSpawnManager::SpawnPlayer` (Steam `0x140a00ca0`):

```cpp
g_spawnPlayer(mgr, peerId, &mat, 0xFFFFFFFFu);
```

Important details:

- Build a ground point first. Do not spawn at the raw aim point: find the
  ground under aimed x/z and place feet at `groundY + 0.05`.
- **`netId = 0xFFFFFFFF` is required.** With `netId = 0` the entity build path
  looks for an existing network component with id 0, finds none, and stops
  before the character is enabled and made visible. In coop the host gets a
  real network id; `0xFFFFFFFF` makes the game create a new component.
- After `SpawnPlayer` returns `1`, write the peer guid (`kAiPeerGuid + peerId`)
  into the spawn manager `+0xA8`, so the entity-loaded handler's `GetByGuid`
  finds our network player.
- Check `kOffPlayerSpawnLoading` (`+0x18` on spawn manager) each frame. While
  loader is non-null, the spawn manager is busy. Do not start another spawn.
  Limit the pending wait to about 15 seconds (`g_remotePendingFrames > 900`).

### 6.3 Register the peer

`RegisterPeersFromNet()` loops the network player list each frame and looks for
remote entries (`isLocal == 0`) with peer id 1..4 and a non-null character
(`np+0x150`). On first sight it fills `g_peers[peerId - 1]`, resets per-peer
state, and sets:

- `active = true`, `character`, `netPlayer`, `charNetId`,
- home/pos from character world matrix `char+0x3AA8+0x30`,
- yaw from matrix row 3 (model forward is `-row3`),
- `AttachNetworkPart(a)`, `EnsurePeerComponent(a)`, `EnsurePeerAppearance(a)`.

`charNetId` comes from `np+0x160`. If it changes later, drop `netComp` and
re-attach.

### 6.4 Network parts

`AttachNetworkPart(a)` finds the character network component for the peer's
character/net id and sends the network add event:

- `findNetComp` (Steam `0x1404044f0`)
- `sendAddEvent` (Steam `0x1409cb970`, args `(mgr, comp, ownerPeer)`)

`EnsurePeerComponent(a)` makes the per-player network component
(`CNetworkPlayer+0x170`) if it is missing:

- call `0x1409eae10(netMgr?, netPlayer)` (the game's "attach local player
  component" helper),
- the helper sets the component's peer id to the local peer id; write our
  peer id back to `np+0x120` and `comp+0x1c`,
- verify `comp+0x420` (owner network player) == `a.netPlayer`,
- call `0x140982120(comp)` to apply stored player state.

### 6.5 Appearance and clothing

`EnsurePeerAppearance(a)` copies the local player's appearance description
into the peer's per-player network component (`comp+0x4d0`), then applies
player state (`0x140982120`). It checks:

- component owner matches peer network player,
- local and peer player pointers are distinct,
- `descAppliced` is set from description flag or spawned parts count.

Randomize clothes only after the base body exists. The old mistake was
replacing the base head/body item (`type 0`) with a clothing item, which made
the body invisible. `gz_cloth_catalog.hpp` lists 262 outer clothing ids with
their runtime category. The mod skips type 0 items (base head/body/face/hair)
and only swaps items with the same category. Log fields: `old=`, `base=`,
`cats=`, `changed=`, `parts=`.

### 6.6 Hiding name tags

Write 18 zero bytes at `CNetworkPlayer+0x1C` (empty profile name). Do this
before the character spawns, and call `HidePeerNameTag` after spawn as a retry.
The distance marker is handled by the HUD hook in section 3.2.

## 7. Movement

### 7.1 Proxy movement (preferred)

Each peer has a `CCharacter` and a physics proxy (`char+0x33A0`).

Per tick, for an alive peer:

1. Compute desired velocity from AI state (`a.vel`).
2. Write wanted velocity to the character (`char+0x3BD4`) and to the proxy
   (`pfx+0x4C`).
3. Build a yaw matrix and put the proxy into the Havok world with:
   - `PfxSetTransform` `0x1402403B0(pfx, mat)`.
4. Call the game move step:
   - `CharMoveStep` `0x14061E450(character, dt, &mat)` with real collision and
     gravity.
5. Read back the proxy world matrix:
   - `PfxGetTransform` `0x14022A5A0(pfx, &mat)`.
   - Read position from translation; speed from `PfxVelocity` `0x14022ABE0`.
6. Call `AnimStateUpdate` `0x1406EEB30(character)` to rebuild animation state.
7. Write the state word into `netComp+0x520` and stance into other net fields
   if needed, so remote animation matches movement.

If the proxy position does not change for about 1.3 seconds, set
`useFallback = true`.

### 7.2 Fallback movement

When the proxy is missing or stuck, the AI teleports the character directly:

- Ground snap: downward ray under feet, place at `groundY + 0.05`.
- Wall probe: body-height rays in several directions; slide along blockers.
- Local nav grid: 17x17 cells around the peer, walkable cache 900 ms, step
  sizes 6.5 / 3.0 / 1.4 / 4.5 m, 7 side angles.
- Breadcrumb trail from the player's path helps navigate buildings and fences.
- Thin obstacle pass: only after all steering directions fail; check clear
  floor and open space 0.4-1.3 m beyond at knee/chest/head height; pass for
  about 750 ms and block for 15 s if it makes no progress.
- Write the character world matrix (`char+0x3AA8`) and velocity (`char+0x3BD4`),
  call `PfxSetTransform` again, and clear/keep state.

Frame budget: global ray budget is 2.5 ms and 120 rays per AI tick. Ground
snap, auto-jump, cover scans and perception have their own caches/throttles.
Do not add uncached raycasts per peer per frame.

## 8. Physics raycast recipe

The raycast call itself is simple; the setup objects are not. Real callers set
up three objects and a filter. Get this exact:

```text
CPhysicsSystem slot:        0x142A35DA0 (Steam)
Raycast function:           0x140213F10
Ray request sub-init:       0x14174D780  -> call(req + 0x18)
Ray request init:           0x14023D640  -> call(req)
Request vtable A:           0x141B96AF0  (set before init)
Request final vtable B:     0x141B96B20  (set after init)
Result hit fraction:        req + 0x14
Filter ctor:                0x1401CDA90
Filter vtable:              0x141BE7908
Ignored object:             filter + 0xD0
Ray struct:                 base[3] at +0, vector[3] at +0x0C (start->end)
```

Call order:

1. `ray.base = start`, `ray.vec = end - start` (not end point).
2. Filter object: ctor, set vtable, `filter+0xD0 = ignoredObject` (the shooter
   character for LOS, or null when needed).
3. Request object: set vtable A, call sub-init on `req+0x18`, call req init.
4. Set final vtable B.
5. Call `Raycast(sys, &ray, 0.0f, 1.0f, &req, &filter, 0, 0, 0)`.
6. Return true = hit; fraction at `req+0x14`.

Bugs we hit and fixed:

- ray vector offset was `+0x10`, real offset is `+0x0C`,
- result vtable was wrong (`0x141B96B20` must be set at the correct step),
- filter was null, causing the default filter path; real callers pass the
  filter object with the ignored object,
- a failed ray must mean **blocked/unknown**, never "no hit".

The mod defines `RayLineResult { kRayBlocked, kRayClear, kRayUnknown }`.
`StrictLineCheck` returns unknown when the ray budget is exhausted or the call
fails. Only `kRayClear` allows line of sight or a bullet step. This stopped
peers from shooting through walls.

## 9. Weapons and real fire

### 9.1 Spawning real weapon items

Each peer gets 5 weapon slots: long gun, assault, sidearm, LMG, rocket
launcher. `kLoadout[4][5]` maps each peer and slot to a tag index in
`gz_weapon_catalog.hpp`.

`EnsurePeerWeaponSpawn(a, slot, now)`:

1. Parse the tag with `ParseTags` (`0x140b67c70`) and get resource entries with
   `GetRes` (`0x140b53ba0`).
2. Call `CSpawnSystem::SpawnEntity` (`0x140B83D90`) with spawn id from the
   resource definition (`dword +8`), matrix, type id `0x37C`, callback and
   user data.
3. The result is an object pair: primary item base and controller. The
   controller pointer can be null for some frames. **Never pass a null
   controller to the equipment assign function**; it crashed the game in 0.9.43.
   Wait for `weaponCtrl` to be valid and retry.

### 9.2 Equip and inventory

- Peer inventory lists are filled by the game for the emulated remote
  component. Do not clear or rewrite them (0.9.10 crash).
- `EnsurePeerInventory` is read-only diagnostics: counts and equipment slots.
- Equip path uses game hotbar slot select (`0x14062F750`) and the equipment
  manager at `CCharacter+0x2BD0` with `0x140713140` (assign item/controller).
- `SwitchWeapon` presses number key `slot+1` through the peer input layer and
  calls `MgrApply` (`0x1407166F0`) on the equipment manager.
- Verify the selected slot and weapon pointer before firing.

### 9.3 Firing

`FirePeerWeapon` calls `CBulletWeaponBase::Fire` (`0x140743210`) with the weapon
item and a fire-params object. The game creates real projectiles, sound and
effects.

Aim control needs two details:

- The game's "weapon is controlled by local player" check (`0x14072E060`)
  returned true for peer weapons, so the bullet used the weapon object's aim
  vector instead of the peer remote aim ray. Our detour returns `0` for peer
  weapons only, so `0x14077C070` reads the peer aim ray (`netComp+0x2B0` origin,
  `+0x2BC` endpoint).
- Write the peer aim ray and aim data valid flag (`netComp+0x2F0`) from the
  peer eye to the aim point each frame.

`WeaponFullFireDetour` on `CBulletWeaponBase::Fire` (`0x14074CAD0`) records every
real gunfire event. Player shots use it for peer hearing; machine shots use it
for `RecentMachineGunshot`. A peer shot also calls the AI sense effect
`0x140646B80(char+0x4390, 0x4D584E59)` so nearby machines become suspicious.

### 9.4 Peer bullets and damage

The mod does not apply damage at fire time. It spawns a `PeerBullet` from the
shot muzzle point and steps it along the shot direction each tick:

- Raycast each step; only `kRayClear` continues.
- `kRayUnknown` blocks the bullet.
- A wall hit stops the bullet.
- If the hit point is inside the target body volume, it is a hit.
- Robots: `CAnimalHealth::ApplyDamage` (Steam `0x1408CD2E0`) at animal
  health `animal+0xE0`; fallback `SetHealth`.
- Player: check `CDamageable::IsInvulnerable` (`0x1406db850`) first so God Mode
  blocks damage, then `CDamageable::SetHealth` (`0x1406E3980`).
- Each bullet stores the firing peer slot/id, not a raw pointer. Resolve the
  shooter each update.

Spread comes from the weapon's own spread/recoil getter (`0x1407788d0`).
Damage values come from the game weapon cache where possible, with a table
fallback. Rocket launcher is never fired at the player.

## 10. The AI brain

### 10.1 Perception (`RefreshPeerTarget`)

Every 250 ms per peer:

1. **Machine scan.** Read `CReserveWorld` slot (`0x142ABEED8`) -> animal
   population manager (`+0x48`) -> populations -> groups (`+0x3A0`) ->
   `CAnimal` (`+0x90` character). Keep live characters within 480 m and inside
   the 1300 m active zone around the player.
2. Sort robot candidates by distance. Check line of sight for the nearest 8
   only. If no clear sight, a robot is valid only when close (35 m, 30 m in
   quest stage 1) or its real machine gunfire was heard within 120 m.
3. Score robots: distance, cluster bonus (`7 * cluster`), current target
   bonus `-6`, objective cluster bonus `-8`.
4. Build player candidate: within 150 m, line of sight to chest, or within
   hearing range (45 m, 110 m with real gunfire, 35/80 m in quest stage 1).
5. **Robot priority:** if any robot candidate is valid, choose the best robot.
   The player is chosen only when no robot target is valid.
6. On target change reset aim error, wobble, settle timer and add a reaction
   delay of 250-500 ms (more when heard only).
7. Keep a target only while visible or heard; drop it when out of hearing for
   1.2 s. Player target keeps last seen position behind cover.

### 10.2 Objectives (`RefreshPeerObjective`)

Every 3 s per peer, choose one goal:

| Kind | Name | Source |
|---|---|---|
| 0 | none/scout | patrol near home |
| 1 | loot | last robot kill site |
| 2 | machine target | nearest live robot |
| 3 | machines | cluster of 2+ robots within 22 m |
| 4 | poi | control point / base assault |
| 5 | hunt_player | player within 10-450 m |
| 6 | container | loot crate within 45 m |

Priority in code: container/base -> robot cluster -> nearest robot -> crate ->
loot -> hunt player. Robot goals (`2`, `3`) always beat `hunt_player`; a
`hunt_player` goal is cancelled when any robot is near, so peers switch to
robots first and attack the player after the robots are gone.

### 10.3 Combat (`CombatTick`)

- Fire range 160 m; draw weapon range depends on target and weapon.
- Human-like aim: yaw/pitch turn toward the target with limited turn speed,
  wobble grows with movement and range, reaction time before first shot.
- Burst fire per weapon role: long gun 2-round bursts at 550 ms, assault
  4-round at 130 ms, sidearm 2-round at 260 ms, LMG 6-round at 105 ms, rocket
  single shot; burst gap and reload timing from weapon tuning/fallback.
- Movement while fighting: orbit/strafe around target, flip strafe every
  2.2-4.0 s, sprint bursts 1.1-1.8 s every 3.5-7 s, duck between bursts, run
  to cover when low health/reloading/suppressed, use moving vantage points.
- Self-preservation: preferred distance grows when health <45%, suppressed,
  or seeking cover. Low health + no recent damage -> medkit heal (fast heal in
  cover). Stuck detection breaks combat circles.
- Robots fight back only when the peer is in the network player list (section
  3.3). With active-zone fixes, peers can fight robots far from the player.

### 10.4 Death, respawn, relocation

- Read health from `char+0x294` each tick; record `lastHealth`.
- When HP hits 0: set `deadUntilMs = now + 4000`, set input respawn flag, log.
- After 4 s, `PeerClientCommitRespawn` picks verified ground 300-900 m from
  the player (fallback rings 400/650/850/900), writes the character matrix,
  calls `CCharacter::Revive` (`0x140624590`), clears downed state.
- If no verified ground, stay down and retry every 1 s. Never place a peer on
  an unverified height.
- Relocation: if a peer is more than 900 m from the player (or the player
  travels away), pick a verified point 300-900 m from the player and move the
  peer there. This keeps all 4 peers within 1000 m. Relocation includes downed
  peers.

### 10.5 Loot and quests

- After a robot kill, remember the kill site. When no robot is active, walk to
  the site and gain ammo/medkits.
- Nearby `CLootCrate` (vtable `0x141C26F18`, position at `+0x100`) within 45 m
  sets objective 6; at the crate, crouch and examine.
- Quests are internal counters (`kills`, `loot`, `questStage`,
  `questProgress`), not native game missions.

### 10.6 Faction

Current unit faction is `-1` ("None") at `char+0x39F8` and `char+0x8A8`.
From `settings/factions.bin`, None is hostile to Player, FNIX, Soviet,
Resistance, Civilian, Neutral and Animal. That is why both robots and the
player treat peers as enemies. Older versions used faction 2 (FNIX), which
made machines ignore peers, and faction 0 (Resistance), which made peers
friendly to the player. Set `char+0x38F4` detectable to 1 each tick.

## 11. Gunfire audio and noise

- Peers fire real weapons, so close gunfire sound comes from the weapon.
- For far audible shots, the mod calls the FMOD Studio system at sound manager
  slot `0x142AB30E8` (`+0x20`), using the rifle shot event GUID
  `65667777-535B-4695-8383-383171D2B4C8`. Falloff: volume `0.85 *
  (1 - 0.86 * t^0.75)`, max 1400 m; reverb starts at 250 m.
- The real weapon fire hook records gunfire events in a lock-free ring buffer.
  Peers hear player gunfire; robots hear machine gunfire; peers hear machine
  gunfire.

## 12. Spawn scheduling

`UpdateAmbientSpawn` runs only while `ai_adventurers` is enabled and the local
player exists:

- target 7 active peers (`kAmbientTargetPeers = 7`), one free slot. Order:
  2 walk-in peers (spawn far, walk to the player area), 2 house defenders
  (300-800 m houses), then adventurers.
- wait 5 s after level load, 4 s between retries, 6 s after a successful spawn.
- spawn distance 300-900 m from the player, on verified open ground
  (`FindGroundReliable` + `RespawnPointClear`), at least 40 m from other peers.
- random angle and distance first; if 80 attempts fail, try fixed rings at
  400/650/800/900 m every 22.5 degrees.
- F9 clears the timers to spawn one missing peer immediately.

## 13. Level changes

`CheckLocalPlayerChange` detects a new local player character pointer:

1. Block spawning for 6 s.
2. Reset all `g_peers[]` to default state.
3. Remove fake AI network players from `CNetworkPlayerManager` (only entries
   with `isLocal == 0`, peer id 1..4, guid in our fake guid range). Keep the
   local player and any real entries.
4. Log the new count.

The game keeps the manager across levels, so incomplete fake entries would
confuse the next level's scripts if not removed.

## 14. Log tags to watch

| Log line | Meaning |
|---|---|
| `AI peer list: peer=1 moved out of network player list ...` | Peer 4 spawn freed a list slot |
| `AI remote net player: created ... playerCount 3 -> 4` | Network entry added |
| `AI remote spawn: SpawnPlayer(peer=4) ret=1` | Spawn accepted |
| `AI peer registered: peer=4 ...` | Body exists and is tracked |
| `AI peer appearance: peer=4 ... parts=12` | Body description applied |
| `AI peer engage: peer=1 target=robot` | Combat target chosen |
| `AI peer fire: peer=1 ... fullRes=1` | Real weapon fire accepted |
| `AI peer hurt: peer=1 ... source=game` | Robot/player damaged peer |
| `AI peer relocate: peer=1 ... distPlayer=...` | Peer moved to stay near player |
| `AI peer respawn: peer=1 ... ok=yes` | Revive succeeded |
| `AI peer marker: HUD marker hook on` | Marker hook installed |

For the complete history of every version and bug fix, see
[`../../research/autonomous-human-ai-plan.md`](../../research/autonomous-human-ai-plan.md).

## 15. Customizing the mod

Edit these in `gz_ai.cpp` and rebuild:

| Want to change | Where |
|---|---|
| Number of peers | `kMaxAiPeers`, `kAmbientTargetPeers` (peers leave the 4-slot list after setup, so more than 3 work) |
| Walk-in peers | `kNearbyPeers`, `kNearbyAreaMinDist`, `kNearbyAreaMaxDist`, `kNearbyArriveRadius`, `kNearbyMeanderMinStep`, `kNearbyMeanderMaxStep`, `kNearbyMeanderSide`, `kNearbyDefendRadius`, `kNearbyReturnRadius`, `kNearbyRelocateDist`, `kNearbyTeleportDist` |
| Spawn/respawn distance | `kAmbientSpawnMinDist`, `kAmbientSpawnMaxDist`, `PickRespawnPoint` |
| Keep-near distance | `kPeerKeepMaxDist`, `RelocatePeerIfFar` |
| Robot scan / fire / hunt range | `kPeerMachineScanRange`, `kPeerFireRange`, `kPeerHuntPlayerRange` |
| Active robot zone | `kPeerActiveZone` |
| Peer loadout | `kLoadout` and `gz_weapon_catalog.hpp` |
| Peer faction | `kAiPeerFaction` and `EnsurePeerFaction` |
| Robot vs player priority | `RefreshPeerTarget` player block; `RefreshPeerObjective` robot goal check |
| Spawn rate | `UpdateAmbientSpawn` timers |
| HUD marker behavior | `HudMarkersDetour` |

Do not change the `netId` value, list count rules, or `m_isLocal` outside the
HUD call without re-testing network state on a fresh save.

## 16. Porting to a new game build

1. Check the overlay sanity string and base offset first.
2. Re-find changed addresses with [`../reverse-engineering.md`](../reverse-engineering.md).
3. Update constants and prologue byte arrays in `AiInit`.
4. Run the game and check every `... address not valid (bytes mismatch)` line.
5. Test spawn, appearance, movement, weapon fire, raycast, damage both ways,
   marker hiding and list edits in that order. Fix one layer at a time.
6. Update the reference table in [`../reference/steam-17040772.md`](../reference/steam-17040772.md)
   and the changelog in `docs/research/autonomous-human-ai-plan.md`.
