# Plan: autonomous human AI characters (build 17040772)

- **Status:** Phase 0 started, 2026-12-19. Spawn spike (P0.1) is written in the loader; in-game test pending. User choices are fixed (see section 7).
- **User goal:** human characters that use the player's third-person animations,
  player clothing/item models and character models, explore the world, do quests
  on their own "like another player", use weapons very well, and fight the
  robots and (optionally) the player.
- **Decision needed first:** this cannot be a data-only mod. It needs a new
  built-in feature in the loader DLL (`xinput9_1_0.dll`), like God Mode. Data
  files supply looks, loadouts and tuning; the DLL supplies the brain, movement,
  animation control and weapon use. Offline / single-player only.

## 1. What the game already has (checked 2026-12-19)

| Piece | What exists | Count / notes |
|---|---|---|
| Human models | Player appearance parts under `models\characters\humans\` | 4,340 `.modelc` (clothing, hands, hair, etc.) |
| Player character entities | `tp_local_player_character.epe`, `tp_player_character.epe` | Third-person body; `tp_local_player_character` has the two player third-person control layers |
| Human NPC entities | `editor\entities\characters\human\npcs\` | 88 `.epe`: mission givers, campfire NPCs, hangarounds. Scripted/idle only; no combat AI |
| Human animations / state machines | `animations\characters\humans\` and `animations\statemachines\humans\` | 2,947 files: movement, emotes, `player_thirdperson_control`, `_fullbody`, `_upperbody`, `_weapon_handling_additive`, `_reaction_additive`, plus `npc_generic.afsmb` |
| Weapon models and tuning | `models\weapons\`, `*.wtunec`, `*.ammotunec`, `*.ftunec` | 1,944 weapon models, 136 weapon tunings |
| AI tuning files | `ai\tuning\*.aitunec` | 30 files, all machines + RC companion (`companion.aitunec`). **No human combat AI tuning** |
| Mission / quest logic | GraphLib `.graphc` node graphs | 157 graphs. Examples: `interact_mission_npc`, `mission_player_trigger_check`, `companion_interact`, `enemy_set_faction`. No script compiler; graphs run on game events |
| Spawning | `CSpawnSystem` (spawn tag at aim position, used by gz-console-thingy World tab), `CPlayerSpawnManager::SpawnPlayer` | Spawns NPC/machine/vehicle entities; player spawn currently used for local/remote player |
| Character control | `CCharacter` (position, faction, ghost mode, revive, visible, blackboard), `CDamageable`, `CAnimatedModel`, `CRemoteController` | Documented by MIT `gz-console-thingy` (addresses + offsets); third-person layers already installed on the local player there |
| Mission data | `settings\missionruletemplates.bin`, `settings\procedural_missions.bin` | Binary, format not documented yet |

## 2. Hard truths and what they mean

1. **No human combat AI exists to switch on.** Machines have `aitunec` brains;
   humans do not. We must write the brain (perception, target choice, movement,
   aiming, firing) and drive the human animation controller ourselves.
2. **No script VM.** Mods cannot upload new gameplay code by dropping files.
   Mission-style logic can be expressed in our data format and run by the DLL
   instead of the game's GraphLib engine. Real native missions would need
   GraphLib graph authoring/compilation, which is a separate large research task.
3. **Weapons are player-inventory objects.** Driving the player weapon system
   from an NPC is not exposed. Two routes:
   - Route A (first): DLL-side fighting with real weapon tuning values (damage,
     RPM, spread, magazine, reload, projectile speed), weapon model attached to
     the NPC, muzzle/sound/impact effects, damage applied through the game's own
     damageable functions and part health.
   - Route B (later): reuse the game's projectile/equipment entities so bullets
     behave exactly like player bullets (parts, status effects, ricochets).
4. **Movement and world streaming are the biggest engine unknowns.** We need
   ground/navmesh sampling, raycasts (line of sight, aim), and handling of NPCs
   when the player moves far away (reserve world / unloading). Nothing here is
   exposed by the current loader or gz-console-thingy.
5. **No human voice lines** were found for combat chatter. Use existing NPC
   animations/emotes and text HUD messages through the overlay first.
6. **Saves.** Spawned characters will not survive a save reload unless we add
   our own respawn/persistence layer (roster saved in `ModDev\state`). Start with
   session NPCs; add persistence after the core is stable.
7. **Safety.** Same rules as God Mode: opt-in built-in mod, no game archive
   edits, guarded pointer reads, address checks against the game build, disable
   with a log line on an unknown build, single-player only.

## 3. Proposed design

### 3.1 Mod package (data)
`ModDev\mods\ai_adventurers\mod.json` with `"builtin": "ai_adventurers"`.
Data files next to it: `profiles\*.json`, `quests\*.json`, `loadouts\*.json`.
- **Profile:** display name, body/appearance (model parts list: head, hair,
  jacket, pants, shoes, hands, dirt), role (explorer, hunter, guard, soldier),
  weapon loadout (primary, sidearm, melee, throwables, ammo), skill values
  (aim error, reaction time, burst length, cover use, heal use, accuracy,
  aggression), faction rule (friendly to player, neutral, hostile to player;
  always hostile to FNIX and Soviet machines), voice-less chatter lines.
- **Quest:** ordered/conditional steps with our own small step set:
  `goto`, `interact`, `kill`, `collect`, `fight`, `talk`, `return`, `escort`,
  `wait`; rewards (items/XP/supplies) applied through the DLL; markers drawn by
  the ImGui overlay. No native mission UI in v1.
- **World activity:** task generator that picks nearby objectives (points of
  interest, machines, loot containers, quest steps) so the NPC "lives" in the
  world while the player watches or travels with it.

### 3.2 DLL modules (new `src/gz_ai_*.cpp`)
1. `gz_ai_spawn`: spawn human character from player entity or NPC entity,
   apply appearance/loadout models, set faction and name, register in roster,
   despawn rules (distance, death, player menu).
2. `gz_ai_anim`: clone/generalize the third-person animation layers that
   gz-console-thingy installs on the local player; map movement speed, stance,
   jump, ADS, fire, reload, hit reactions, emotes to animation states; drive
   locomotion from our controller.
3. `gz_ai_nav`: move to point using physics/steering (wanted velocity + ground
   check + obstacle probe), simple steering plus A* on a sampled grid if needed,
   doors, fallback reposition when stuck. Raycasts for line of sight and aim.
4. `gz_ai_weapons`: weapon state machine (equip, aim, fire, burst, reload,
   swap, melee, throwable), accuracy model per skill, target-lead/ballistics,
   weak-point choice from `damageable_part` data, ammo/health/consumables.
   Uses `wtunec`/`ammotunec` values so balance stays close to the real game.
5. `gz_ai_brain`: behavior tick (e.g. 10-20 Hz) with states: Explore, Travel,
   Quest, Search, Hide, Engage, Strafe, Cover, Flank, Heal, Retreat, Idle,
   FollowPlayer, DuelPlayer. Perception: sight cone + raycast, hearing from
   gunfire/explosions, threat scoring, target memory, squad coordination,
   repath, stuck handling. Tactics details in section 3.3.
6. `gz_ai_quests`: per-NPC task queue, quest state, world event hooks (kill,
   item pickup, trigger), reward delivery; simple command interface ("follow
   me", "hold", "attack that", "explore").
7. `gz_ai_ui`: roster panel in the F8 window (spawn/despawn, profile picker,
   live state, brain debug, leash/aggression), markers and name tags in overlay;
   debug toggles for nav path, targets and rays.
8. `gz_ai_state`: JSON config/state in `ModDev\state\ai_adventurers.json`
   (enabled, spawned roster, settings).

HUD and quest log live in the ImGui overlay first. Native game UI comes later
(see `docs/research/ui-mods-notes.md`).

### 3.3 Combat tactics (user request 2026-12-19)
Tactics are rules in `gz_ai_brain` + `gz_ai_nav` + `gz_ai_weapons`, driven by
skill values in the profile JSON.

**Engagement decision (when to fight the player)**
- The NPC stays hidden from the player until it chooses to engage. Hidden means
  the player's view ray to the NPC is blocked (no line of sight) or the NPC is
  outside the player's view cone.
- The NPC picks a moment to engage from its profile: player alone or reloading,
  player back turned, squad ready, good firing position reached. Until then it
  moves between cover points and does not shoot at the player.
- While hidden it may still fight robots if robots see it.

**Fight loop around the player**
- **Strafe:** while firing or reloading in the open, move sideways in 2-4 m steps
  (left/right change every few seconds), not straight at the player.
- **Range bands:** close (0-15 m, SMG/shotgun), mid (15-45 m, rifle), far
  (45 m+, sniper/hunting rifle). The brain picks a preferred band from the
  weapon and profile, moves to that band, and shoots from it. Range to target is
  checked every tick; the NPC backs off or closes in to keep its band.
- **Shoot and move:** fire a burst, then move to the next cover or flank point.
  No standing in the open after a burst.
- **Flank:** squad members pick different approach sides on a circle around the
  player (front, left, right; never the same side twice) and move to a point
  that has line of sight on the player from that side.
- **Cover:** a cover point is a position where a line trace to the player's eye
  is blocked and the NPC can step out to shoot. The NPC checks cover points
  within a short radius, prefers ones with a short step-out to a firing spot,
  and moves to a new one after each burst if the player can see the old one.
- **Stay out of sight while moving:** when the player is looking its way, the
  NPC prefers a path or cover points behind obstacles; it does not run in the
  open across the player's view unless its profile is aggressive.
- **Reload/heal:** reload and heal behind cover, never in the open if cover is
  near.
- **Retreat:** low health or outnumbered -> fall back to cover out of line of
  sight, heal, then re-engage or keep hidden.
- **Squad roles:** with 3-4 NPCs, one suppresses from mid range, one flanks,
  one stays hidden and waits for the player to reload or turn away. The overlay
  debug view shows each NPC's state, target, range band and cover point.

**Needed engine hooks (research in Phase 0/1):** a line trace (raycast) between
points for line of sight and cover checks; a ground check for cover points; the
cover finder samples nearby positions (about 12-20 points on a ring) and keeps
those where the player-to-NPC eye trace is blocked and a short sideways step
has a clear trace. If the engine trace is not reachable, start with a grid of
traced heights from the terrain/physics queries found in Phase 0.3.

**Profile skill values for tactics:** `preferred_range`, `strafe_chance`,
`cover_use` (0-1), `flank_skill`, `engage_patience` (seconds hidden before it
attacks), `sight_hiding` (0-1), `burst_length`, `reload_behind_cover`,
`retreat_health` (percent), squads share a `squad_role` (suppress, flank, wait).

**Gate (added to Phase 2):** in a live test the 4 NPCs do not all stand in the
open: each fires from its range band, moves to cover after a burst, flanks from
different sides, and at least one stays hidden from the player's view until it
attacks. The player can walk away and the NPCs break off to cover instead of
lining up.

### 3.4 Coop-based NPCs (user direction, 2026-12-19)
The NPCs must use the game's coop (remote player) logic as much as possible,
so each one feels like another player in the save, competing with the player:
- **Body and animation:** spawn a remote-player entity through
  `CPlayerSpawnManager::SpawnPlayer(peerId < 0xFE, matrix)`
  (`tp_player_character.expentity`). It brings the player rig, the player
  third-person animation layers (fullbody, upperbody, weapon handling, recoil,
  reaction, face), `CInventory`, `CCharacter` (health 1000, faction 0) and the
  same item/weapon components the player uses. No manual layer swap needed.
- **Brain:** our code replaces the network input for that entity. It drives
  position, motion state (walk/sprint/crouch/aim), weapon use and item use
  through the same components the player uses.
- **Goals:** player-like tasks that compete with the player: loot weapons,
  ammo and supplies, clear and loot points of interest, hunt machine groups,
  do its own "missions" (travel, investigate, secure, kill targets), and fight
  the player when it meets them. NPCs compete for the same loot and kills as
  the player.
- **Open questions for P0.1/P0.2:** does `SpawnPlayer` work in a single-player
  save without a real network peer; must a `CNetworkPlayer` entry exist for
  the peer id; does the remote character animate from motion state changes
  driven locally; how to despawn it cleanly.
- Loader 0.5.0: F9 called `SpawnPlayer(peer=1)` at the aim point, then fell
  back to the spawn-tag list. Loader 0.5.1 (user request): the tag fallback is
  removed; F9 only spawns the remote player. NPC tag spawn (CSpawnSystem) is
  kept in the code for later use (loot props, machines), not on F9.

## 4. Milestones and test gates

### Phase 0 - feasibility spikes (must prove before full build)
- P0.1 Spawn `Roamer Male 01` (`npc_classa_load01`) and a player-like human at
  a world position; confirm mesh, skeleton and lifetime.
- P0.2 Apply third-person player animation layers to a spawned human and make
  it play idle, walk and aim poses.
- P0.3 Move a spawned human 20 m across terrain with our steering; make it
  enter a building or pass a door.
- P0.4 Fire one weapon from an NPC: model in hand, muzzle/sound, damage applied
  to a spawned machine through `CDamageable`; confirm the machine reacts.
- **Gate:** one spawned human walks to a marker and damages a machine. If P0.2
  or P0.3 fails, stop and research animation/physics hooks before promising
  gameplay.

### Phase 1 - one explorer NPC
- Spawn from profile (looks + one rifle + ammo), faction 0, health, basic
  patrol/travel to waypoints, basic combat (single target, fire bursts, reload),
  death/despawn, F8 roster panel with Spawn/Despawn.
- **Gate:** NPC travels 300 m across the map, wins a fight with scouts/hunters,
  no crash or stuck state in a 30-minute session.

### Phase 2 - weapons competence
- Weapon classes: pistol, SMG, assault rifle, hunting/sniper rifle, shotgun,
  LMG, launcher/grenade; melee; healing items. Ballistics, recoil/spread, burst
  control, target lead, weak-point targeting, cover/strafe/backpedal, line-of-
  sight checks, ammo resupply/loot. Skill presets: rookie / veteran / elite.
  Test arena via spawned machines; log accuracy, kills, damage taken.
- **Gate:** elite NPC beats a mixed machine group with several weapon types at
  an acceptable win rate; no friendly-fire accidents against the player by
  default; plus the tactics gate in section 3.3 (strafe, range bands, cover
  after shooting, flank, stay out of line of sight until engaging).

### Phase 3 - quests and "living" behaviour
- Quest JSON format + step runner; world activity generator; markers, waypoint
  display and quest status in the overlay; player orders (follow/hold/attack/
  explore); NPC vs player duels if hostile; item pickup/use (doors, loot boxes,
  health station) through engine interactions or bounded DLL actions.
- **Gate:** one NPC completes a 3-step quest (travel, kill, collect, return)
  with no player input and reports it in the overlay.

### Phase 4 - squad, stability, persistence
- 2-4 NPCs in one region, role coordination (shooter/support/explorer), avoid
  bunching, NPC-to-NPC interactions, respawn from `ModDev\state` after reload,
  performance budget and distance culling, despawn/respawn safety, loadout
  editing in GZ Asset Studio.
- **Gate:** 2 NPCs quest and fight together for an hour without a crash or
  save corruption; disabling the mod removes all NPCs cleanly.

### Phase 5 - native quests and UI (research, optional)
- GraphLib `.graphc` authoring/compiler or native mission injection for real
  mission log entries; native HUD markers; voice/emote library; co-op is out
  of scope.

## 5. Top risks and mitigations

| Risk | Why | Mitigation |
|---|---|---|
| Animation control unknown | Layer installation is only done for the local player today | Phase 0.2 spike; generalize gz-console-thingy `third_person.h`; if needed drive `CAnimatedModel` state directly |
| Movement/physics APIs unknown | No navmesh or raycast wrappers in current code | Phase 0.3 spike; start with simple steering + ground trace; sampled grid A* only if needed |
| NPC disappears far from player | Engine world streaming | Limit quests to region near player; despawn/respawn when out of range; later reserve-world spawning |
| Weapons do not match player bullets | Player inventory/equipment is player-bound | Route A using `wtunec` values + game damage functions first; Route B with real projectile entities later |
| Low-level memory safety | Reverse-engineered calls from render thread | Guarded reads, address + string checks, feature auto-disable on unknown build, log every transition, offline only |
| Too big as one feature | Many systems | Keep every phase in its own file behind the built-in mod; ship each phase only when its gate passes; keep roster cap configurable (default 1) |
| Game updates break offsets | Same as loader/god mode | Address table in one file, sanity check per build, documented in `docs/research/` |

## 6. Immediate next steps (when work starts)
1. Write a no-op spike in the loader: spawn one human NPC at the aim point and
   despawn it (reuse gz-console-thingy `CSpawnSystem` code, keep the same MIT
   attribution note). Verify in a save.
2. Inspect `tp_player_character.epe` vs `npc_generic.afsmb` in DECA to list the
   animation/entity components a human needs for combat states.
3. Prototype walking a spawned human with steering + ground trace.
4. Only after those pass, create `ModDev\mods\ai_adventurers` profile format and
   the brain skeleton.

## 7. User choices (fixed 2026-12-19)
- **Hostile to the player and to all robots.** Each NPC fights the player and
  FNIX/Soviet machines. The player is a valid target, but machines stay the
  main target when both are near (tune in profile `aggression`).
- **3-4 NPCs at once.** Default count 4, allowed range 1-4.
- **Independent, always moving near the player.** They do not follow the player
  as companions. They roam the map in a region around the player, pick their
  own tasks (explore, travel to a point of interest, hunt a machine group, loot)
  and run simple quests of their own. If they fall too far behind, they are
  moved to a fresh point near the player (off-screen) so they stay in the
  streamed world.
- **Scope:** Phases 0 through 3 are included (Phase 0 spikes, one explorer NPC,
  weapons skill, quests and living behaviour). Phase 4 persistence/squad comes
  after Phase 3 passes its gate.
- **First test setup:** a player-model human with an assault rifle fights a
  Scout/Hunter group. A hostile duel with the player is tested after that.
- **Faction setup:** humans use faction 0 (Resistance) and set the player and
  machines as enemies in our brain. If the game's own faction table makes
  machines ignore hostile humans, revisit with the `enemy_set_faction` graph
  and `gz_friendly_robot_faction` findings from Phase 1.

## 8. Spike status
- P0.1 (spawn one human at the aim point): code in
  `apps/gz-mod-loader/src/gz_ai.cpp`, built-in mod `ModDev/mods/ai_adventurers`,
  hotkey F9. Logs tag, spawn id, position and the spawn callback object count.
  First live test (17:30, loader 0.4.1): F9 reached the spawn code; tag
  `npc_classa_load01` parsed to tag id `0x45`, and the resource lookup
  returned 1 entry, but the function's bool flag was 0 and our code treated
  that as failure. Fix in loader 0.4.2 (installed 17:43): trust the returned
  list, not the flag; check spawn id range; log count. Second live test
  (17:59, loader 0.4.2): spawn WORKS. Tag `npc_gathering_benny` had 1 resource
  (spawn id 59), the spawn callback reported 14 objects, and the player saw
  sitting Benny NPCs at the aim point (several per press). `npc_classa_load01`
  and `npc_female01` have no resource in this build. Loader 0.4.3 (installed
  23:10): F9 probes a longer tag list (logging which exist), spawns the first
  match, and prefers standing NPCs / `ui_character` (character preview) over
  sitting Benny. Loader 0.5.0 (F9 = coop route first, see 3.4): `SpawnPlayer`
  attempt with peer id 1 at the aim point, then tag fallback. Loader 0.5.1
  removed the tag fallback. Live test 18:09: `SpawnPlayer(peer=1)` returned 1
  (accepted) but no remote player appeared; presses during loading logged
  "player spawn manager is busy loading, skipped". Loader 0.6.0 (installed
  18:15) adds a hook on the player-spawn entity-loaded event and logs the
  network player manager state (player count, remote slots) and the player
  spawn manager resource set before/after the spawn, so the next log shows
  whether the game builds a character for this peer and what is missing.
  Live test 18:23: hook fires ("entity loaded event fired" also at save load),
  `SpawnPlayer(peer=1)` returns 1, loading ends, but the network player list
  never changes (playerCount=1, only the local player). The game loads the
  player entity resources but builds no character for a peer with no network
  player entry. So the remote-player route needs a network player entry for
  the peer (creation code not found yet). Loader 0.6.1 adds F10: probe the
  spawn-tag candidates (starting with `ui_character`, the character preview)
  to find a player-model human that the spawn system can create today.
  Live test of 0.6.1: F10 did not fire, because Windows sends F10 as
  WM_SYSKEYDOWN (menu key), not WM_KEYDOWN. Fixed in 0.6.2.
  Network player creation path found in the Steam exe (gzct style, RVA):
  - `CNetworkPlayerManager::AddPlayer(this, name, a3, a4, isLocal)` at
    `0x1409eb040`. It allocates a 0x188 `CNetworkPlayer`, runs the ctor
    `0x1409dc820`, copies the name to +0x1c, sets +0x130 = isLocal,
    +0x131 = a4, +0x18 = a3, and appends it to `m_remotePlayers[]` (cap 4,
    count at +0x60). With a4 = 0 it also attaches the local connection
    component (0x1409eae10), so a remote entry needs a4 = 1, isLocal = 0.
  - The coop flow uses `0x1409e5e10` (AddNetworkPlayerFromPeer) which sets
    +0x170 (network component), +0x120 peer id, +0x128 guid, name.
  - `SpawnPlayer` -> `0x140a07220` finds the manager player with
    `+0x120 == peerId`, caches/reads its guid (+0x128) into spawn manager
    +0xa8, then loads the entity. The entity-loaded handler
    (`0x1409ed860`) looks that guid up with `0x1409f3ad0` (GetByGuid) and
    calls `0x140a00590`, which builds the `CPlayer` (size 0x2580) for that
    network player. No entry = abort, no character.
  Loader 0.6.2: before `SpawnPlayer(peer=1)` it calls AddPlayer with
  a4=1, isLocal=0, name "Adventurer", then sets peer id 1 and a fixed guid
  `0x4144564E54505231`.
  Loader 0.6.3 safety + Store build: AddPlayer is looked up at the Steam
  address (bytes verified) or by a unique byte pattern + prologue scan of the
  main module `.text` (for the Store build and small game updates). Before a
  call the bytes are checked again. After the call: count must grow by 1, the
  new slot must equal the returned pointer, +0x130 must be 0, +0x131 must be 1,
  +0x120 must be 0; then peer id and guid are written and read back. Any
  mismatch logs "SAFETY CHECK FAILED" and stops without writing.
  Live test 19:20 (loader 0.6.3): F9 made new entries with count 1->2, slot ==
  pointer, isLocal=0, flag131=1, but the check expected peer id 0 and the ctor
  sets it to 0xFF (empty). Fixed in 0.6.4: peer id 0x00 or 0xFF is accepted,
  and an unused remote entry (isLocal=0, peer id 0xFF) is reused instead of
  adding more. F10 with `ui_character` spawns 17 objects but fills the screen
  with a blinding bloom (gzct warned about this). `ui_character` is removed
  from the F10 list in 0.6.4.
  Live test 19:24 (loader 0.6.4): F9 created the remote net player (count 2,
  peer=1, guid read back ok), SpawnPlayer ret=1, loading finished, entity
  loaded event fired, no crash. Player still not visible; F10 spawned
  resort_hangaround_male_04 (Gosta Bengtsson) as a pile of NPC bodies.
  Loader 0.6.5 adds "AI net detail" logs to show how far the coop player
  build gets: spawn manager wantGuid/isRemote/netId and per network player
  slot: peer, guid, isLocal, +0x140 player ptr, +0x150 character ptr,
  +0x160 char net id, +0x170 network component.
  Live test 19:31 (loader 0.6.5): remote net player slot1 has player and char
  objects, but charNetId=0xFFFFFFFF and comp=null: the build stops at
  `0x1409eb150(netPlayer, netId)` inside `0x140a00590`. With netId=0 it looks
  for an existing network component with id 0, finds none, and returns 0; the
  entity-loaded handler then skips the remote enable path (vtable +0x170 and
  `0x14062d7c0(char,1)` = SetVisible) and runs cleanup. So the character
  exists but stays hidden. Fix in 0.6.6: call SpawnPlayer with netId
  `0xFFFFFFFF` so `0x1409eb150` takes its -1 branch and makes a new network
  component for the character. F10 list: `resort_hangaround_male_04`
  (Gosta Bengtsson pile) removed together with `ui_character`.
  0.6.6 net detail also logs character visible flag (+0x3402 bit 0) and
  character position (+0x3AD8).
  Live test 19:34 (loader 0.6.6): netId 0xFFFFFFFF works. Remote slot1:
  player and char created, charNetId=102 (then 104), pos = aim point, but
  comp=null and visible=0. In game the player sees the nameplate
  "Adventurer" and a floating backpack that does not move. So the remote
  player entity is registered in the world, but the body model is hidden
  (visible flag off) and nothing drives the character (no peer data).
  Loader 0.6.7: after the entity-loaded handler it calls CCharacter::SetVisible
  (0x14062d7c0) on the peer-1 character and logs flags before/after
  ("AI remote visible: ...").
  Live test 19:40 (loader 0.6.7): SetVisible(1) worked (flags 0x00 -> 0x01)
  but in game still only the nameplate and floating backpack show. Next:
  emulated peer per NPC (peer id 1..4, one CNetworkPlayer each). Before
  that, 0.6.8 also calls CCharacter::Enable(gameObject, 1) and sets the
  blackboard bool 0x41df1e71 (third person body visible, the switch the
  game's own third-person mode uses) on the remote character.
  Loader 0.7.0: visibility patching removed. F10 NPC tag spawn removed from
  the default build (code and hint gone). Emulated peers: peer ids 1..3
  (local + 3 = 4 players max), unique guid kAiPeerGuid + peerId, one
  CNetworkPlayer/CPlayer/character each. F9 spawns the next free peer. After
  entity load the character is registered in g_peers[]. Every frame
  AiTickPeers moves each peer on a 2 m circle (0.8 rad/s, ~1.6 m/s) around
  its spawn point with CCharacter::SetTransform (gameObject = char+8,
  0x14062d190 Steam / 0x14062cda0 Store) and writes the matching wanted
  velocity into CPfxCharacterInstance (+0x4C) so the character moves and
  animates. Logs "AI peer registered: ..." and "AI peer tick: ...".
  Address check 2026-12-19 (Steam exe, disassembly):
  - 0x14062d190: takes rcx = gameObject (char+8), adds 0x3aa0 -> writes 16
    bytes x4 from rdx into char+0x3aa8 (world matrix). Matches SetTransform.
  - 0x1404044f0: tree search by dword [node+0x20] against edx, returns
    [node+0x28]. Matches FindNetworkComponent(mgr, netId).
  - 0x1409cb970: takes rcx=mgr, rdx=component, r8b=ownerPeer. Matches
    SendNetworkAddEvent.
  - 0x140b83d90 (spawn), 0x140b67c70 (parse tags), 0x140b53ba0 (get matching
    resources): prologues match, and live tag tests 19:20-19:24 used them.
  - 0x140a00ca0, 0x1409ed860, 0x1409eb040: verified earlier by disassembly.
  - Store-build addresses come from gzct and could not be checked here (no
    Store exe on this machine).
  Loader 0.7.1: RegisterPeersFromNet also runs every frame (catches a
  character even if the entity-loaded hook misses the timing). New emulated
  network part per peer: find the character network component by charNetId
  with 0x1404044f0, then send the network add event with
  0x1409cb970(mgr, comp, 0xFF); logs "AI peer net part: ...".
  Live test 20:01 (0.7.1): peer 1 spawned, charNetId=108, network component
  found, sendAddEvent=ok, tick runs: character position follows the circle
  (charpos == target), nameplate "Adventurer" moves in a circle. The body is
  not drawn; the backpack stays at the spawn spot (it is a separate object,
  not part of the moving character).
  Loader 0.7.2: emulated peer part 2. Calls 0x1409eae10 (same function the
  game uses for the local player) to make the per-player network component
  and store it at CNetworkPlayer+0x170, puts the peer id back, sends the
  network add event for it. Logs "AI peer component: ...".
  Live test 20:07 (0.7.2): peer registered, net part ok, player component
  created and add event ok, tick runs (charpos == target). Still no body and
  the nameplate does not move? (user: same as before, no body, body does not
  move with the driver). Read of entity-loaded handler 0x1409ed860: for a
  remote peer it calls 0x140982120(np+0x170) to apply stored player state to
  the CPlayer body, and uses game object vtable +0x170 / +0x190. For our peer
  np+0x170 was null at that time, so that call was skipped.
  Loader 0.7.3: after creating the peer component, call 0x140982120 on it
  (apply player state), and set the character blackboard flag 0x41df1e71
  (third-person body on) with 0x14047d5c0, the same flag the local player
  uses to show the body. Logs "AI peer body: ...".
  Live test 20:11 (0.7.3): peer, net part, peer component and applyState all ok;
  "third-person body flag not set"; no body, same as before.
  Loader 0.7.4: diagnostic + state copy from the local player. Logs
  "AI state diag" lines (local vs peer component fields at +0x10, +0x420,
  +0x4c8, +0x4d0; the +0x420 chain result; peer game object vtable slots
  +0x170/+0x190; char+0x33b0). Then copies bytes +0x428..+0x500 from the
  local player's component to the peer component (keeps the peer's own +0x420
  pointer and network header) so 0x140982120 applies the local player's
  look/equipment state to the peer body. Logs "AI peer state copy: ...".
  Live test 20:16 (0.7.4): diag shows local +4c8 byte = 0 too (no pending
  state on either side; a real peer gets state from network updates). Copy ran
  but body stayed hidden. Peer game object vtable slots resolve to
  0x1405eec20 (CCharacter::Enable) at +0x170 and 0x140408250 (mov rax,
  [rcx+0xa8]; ret) at +0x190. Entity-loaded remote-show branch needs
  GetByGuid(spawnMgr guid); our spawnMgr guid is -1, so the branch is skipped.
  Blackboard pointer at char+0x33b0 is valid; the flag call still reported
  not set (fn pointer/arg details logged in 0.7.5).
  Loader 0.7.5: runs the game's own remote-show sequence on each peer:
  slot +0x190(gameObject) (returns [gameObject+0xa8]) -> if non-null, slot
  +0x170(gameObject, 1) = Enable -> CCharacter::SetVisible(char, 1)
  (0x14062d7c0). Runs at spawn and retries at 0.8 s, 1.8 s, 2.8 s.
  Logs "AI peer body: ..." and "AI peer body retry N: ...".
  Loader 0.7.6: after SpawnPlayer returns 1, write the peer guid into the
  player spawn manager +0xa8 (wantGuid). Then the entity-loaded handler's
  GetByGuid finds our remote peer and the game runs its own remote-show
  branch. Logs "AI remote spawn: spawnMgr guid set ...".
  Loader 0.7.7: clean-up. Removed the 0.7.4 state-copy experiment, the
  diagnostic dump, the blackboard third-person flag call, the 0.7.5 show
  sequence and its retries. Kept: peer registration, character network
  component add event, per-player component creation + apply state call,
  spawnMgr guid write, tick driver.
  Remote-player show/update path (Steam exe disassembly, 2026-12-19):
  - Entity-loaded handler 0x1409ed860: builds CPlayer via 0x140a00590
    (BuildPlayer calls 0x1409eb150(np, spawnMgr+0xb0) at 0x140a007b5; on
    success SetVisible(char,1) at 0x140a007c8 and writes 1 to
    CPlayer+0x2120 at 0x140a007d2). Then if np+0x170 exists and char is not
    local: 0x140982120(comp) at 0x1409edda1. Then GetByGuid(spawnMgr+0xa8)
    at 0x1409eddbc; remote branch 0x1409ede25: slot+0x190(go) (returns
    [go+0xa8]) != null -> slot+0x170(go,1) = Enable (0x1405eec20, sets bit 3
    of char+0x3402) and SetVisible(char,1) (0x14062d7c0, sets bit 0).
    The handler then ALWAYS calls Enable(go,0) at 0x1409ede6a and
    SetVisible(char,0) at 0x1409ede75. So after spawn the character visual
    flags are off by design. For a remote char it also disables the
    CSecondaryMotionAttachment component (0x1409ee098).
  - Per-player update 0x14099e0c2 (CNetworkPlayerComponent: +0x10 network
    id, +0x1c peer id, +0x1f8 character, +0x4d8/+0x4f0 state flags,
    +0x660/+0x661, +0x680 counter): reads camera position via singleton
    [0x142A2B4D0]+0x5c8 (+0x10c/+0x114), compares squared distance; calls
    hide 0x140984130 (SetVisible 0 at 0x140984161, Enable 0 at 0x140984170,
    then 0x140626950) when far or when counter > 2. It calls the full show
    0x1409841a0 only near the camera, when char bit 3 is 0, and
    comp+0x4f0 != 0 (0x14099e209) or (in-world check 0x140230030 true and
    comp+0x4d8 != 0 and comp+0x4f0 != 0, 0x14099e234). Show 0x1409841a0
    calls 0x1409821e0, 0x1408d1bc0, 0x1405f87e0, 0x140a241d0, 0x140626950,
    Enable(go,1) at 0x1409843e5, SetVisible(char,1) at 0x1409843f0.
  - What stops the body: our peer component is created empty; the flags
    comp+0x4f0 and comp+0x4d8 stay 0 because no network state stream sets
    them. The update therefore never calls 0x1409841a0, and the character
    stays hidden (flags off). 0x140982120 at spawn only uses pending data
    when comp+0x4c8 != 0, which is 0 for our peer (seen in 0.7.4 log).
  - Writer of comp+0x4d8/+0x4f0: the character network capture
    0x14099b060 (vt4) fills them from the local character (char+0x3402
    bit4 -> +0x4d8, 0x1406142a0 visible bit -> +0x4f0). They are NetVar
    VALUES at object offset +0x10 (+0x4c8 object -> +0x4d8 value, +0x4e0
    object -> +0x4f0 value). The remote tick 0x14099e0a0 (vt6) reads them
    and calls show 0x1409841a0 near the camera when char+0x3402 bit3 is 0.
  - Loader 0.7.8 (networked-player state machine emulation): writes the
    replicated CCharacterNetworkComponent NetVar values directly each tick:
    snapshot at +0x220 (time +0x228, use-live flag +0x22c = 0, pos +0x230,
    vel +0x23c, quat +0x250 as x,y,z,w, byte +0x260), aim quat +0x538,
    visibility +0x4f0 = 1, hide +0x4d8 = 0, aim flag +0x4c0, quantized
    speed +0x468, blend +0x488 = 255, state +0x520 = 0, stance word +0x598,
    float caches +0x5c8/+0x5e0 = 0, aim caches +0x548/0x54c/0x55c/0x570/0x574.
    Then calls the component's own vt6 (vtable slot 6) under dt, which runs
    the game's show/hide/apply path, and teleports via CCharacter vtable
    slot 0xa8 (0x1406114d0, same call as show) with a matrix built from
    the snapshot (quat -> matrix 0x1400bd510 convention), plus pfx wanted
    velocity (char+0x33a0+0x4c) for locomotion animation. State machine:
    Idle (1-5 s) -> FacePlayer (2 s, aim flag, turn to player) -> Walk to
    random waypoint 4-8 m from spawn at 1.7 m/s -> Idle. Logs one line per
    state change or 2 s: "AI peer state: ..." (0.7.9 adds parts count,
    descFlag, p2040).
  - Loader 0.7.9 (peer body, collision, level-change cleanup):
    - Appearance: copies the local player description (CPlayer+0x1ff0) into
      the peer per-player component +0x4d0 with 0x14097e8d0, sets pending
      byte +0x4c8 = 1 and calls 0x140982120 (ApplyPlayerState). This makes the
      CPlayer tick build the human character parts (char+0x1978/+0x197c)
      that 0.7.8 lacked (invisible body, no damage hit parts). Logs
      "AI peer appearance: ..." and retries every 1.5 s if parts stay 0.
    - Collision: calls CPhysicsSystem::Raycast 0x140213f10 using the recipe
      from callers 0x140725850/0x140678fb0 (request object vtables
      0x141B96AF0/0x141B96B20, CCharacterRaycastFilter 0x141BE7908 with the
      peer character at +0xd0 to ignore it, query flags 0x15). Walk state
      casts down for ground snap and ahead 0.55 m for walls; a wall hit
      stops the step and picks a new waypoint (log "AI peer blocked: ...").
      Steam only; collision off with a log line if addresses fail.
    - Level/game change: when the local player character pointer changes,
      reset AI peer state and remove fake peer entries from the network
      manager list (keep local slot 0) so the next level scripts do not see
      incomplete remote players. Log "AI remote: level changed ...".
    - Test 2026-12-20: peer body now builds (parts=12/0), but the model
      shows on the local player (camera inside its head). The copied look
      must apply to the emulated peer only.
  - Loader 0.7.10 (look only on the peer):
    - 0x1409eae10 creates the per-player component while
      CNetworkPlayer+0x120 holds the local peer id (it writes that byte
      itself), so the new component's peer id byte +0x1c is not the peer
      id. EnsurePeerComponent now writes comp+0x1c = peerId, reads it back
      and logs compPeer=before->after and ownerOk (comp+0x420 == peer
      CNetworkPlayer).
    - EnsurePeerAppearance now verifies comp+0x420 == peer network player
      and localPlayer != peerPlayer before it copies the description; a
      mismatch is logged as "deferred" and retried. It logs localFlag
      (local CPlayer+0x2040) before/after to confirm the local player
      description is not touched.
    - Peer state log adds cpos (actual CCharacter world position) and
      lparts (local character part count) to see where the peer body
      really is.
    - Test 2026-12-20 12:17: peer char parts=12 at peer pos (cpos=pos),
      shadow/footsteps/flashlight at peer, compPeer=0->1, localFlag=0->0,
      lparts=4. But the player still sees a body model around the camera.
      Log shows local slot0 character visible flag (char+0x3402 bit0) = 0
      before the spawn and = 1 right after the entity-loaded event in every
      session since 0.7.4. Entity-loaded handler 0x1409ed860 resolves the
      spawn manager wantGuid ([spawnMgr+0xa8]) with 0x1409f3ad0(netMgr,
      guid) and takes the remote branch (0x1409ede25 Enable+SetVisible) on
      the character it processes, and writes char+0x38fa = (np == local
      np). With our peer guid in the spawn manager the local character can
      be marked not-local and shown, so its body wraps the camera (the
      look is the same as the copied peer look).
  - Loader 0.7.11 (keep the local body hidden):
    - ReadLocalBody(): reads local np+0x150 char flags (+0x3402),
      char+0x38fa (is-local byte), local np+0x160/0x168 char link.
    - EnsureLocalBodyHidden(where): if local char bit0 visible is 1, calls
      CCharacter::SetVisible (0x14062d7c0, Steam) with 0; if
      char+0x38fa is 0, writes 1. Logs "AI local body (where): ...".
    - EnsureLocalLink(where): saves local np+0x160/+0x168 at the first
      valid read (reset on level change) and restores them if changed.
      Logs "AI local link (where): ...".
    - Called at spawn, entity-loaded handler, load end, appearance and
      every frame. Peer net part also logs netCompPeer and sets the
      character network component owner peer id (+0x1c) to the peer id.
    - Peer state log adds ncPeer, lparts/lextra, lflags, l38fa, llink.
    - Test 2026-12-20 12:51 (user): body model no longer wraps the local
      camera; shadow, footsteps and flashlight at peer. Remaining: peer
      body faces backwards and does not animate well, no weapons on the
      peer, local first-person model invisible (local char hidden).
  - Loader 0.7.12 (facing, animation, local first-person restore):
    - Character model forward is -row3 of the character world matrix
      (spawn matrix row3 pointed opposite the player camera forward).
      BuildYawMatrix now writes row3 = (sin(yaw+pi), 0, cos(yaw+pi)) and
      the snapshot/aim quats use yaw+pi. Initial peer yaw from the
      character matrix is atan2(-m[8], -m[10]).
    - 0x14099a020 (remote character state apply: aim quat, state, anim
      speed +0x638, blend +0x3470) is now also called every peer frame
      after the component tick, as a fallback when tick skips it.
    - EnsureLocalBodyHidden no longer hides a normal local character:
      when char+0x38fa == 1 it does nothing, so the first-person model
      stays visible. Only a character wrongly marked not-local (0x38fa=0)
      is hidden and fixed back to 1.
    - Removed the pfx+0x4c wanted velocity write (the game overwrites it
      from char+0x3bd4 each frame).
    - Test pending. Weapons on the peer are not added yet: the peer CPlayer
      has no equipment/inventory state; the peer character network
      component has inventory DynArray NetVars at +0x5f8/+0x620/+0x648
      (16-byte records, populated from the local player by capture
      0x14099b060 via 0x14071ecc0; remote apply path not found yet).
    - 0.7.8 crash note: after an AI session, loading a new level/new game in
      the same process hit a Lua error in global_position.script:75 (nil
      offset). Log had no new session start. The 0.7.9 cleanup targets this
      stale network-player state; confirm whether new-game load works
      after an AI session.
  - Loader 0.7.13 (physics movement, nav grid, peer inventory, anim log):
    - Peer movement now uses game physics in the normal path. Every peer
      frame writes wanted velocity to char+0x3bd4 and pfx+0x4c; the game
      copies it to the physics proxy each frame. The peer world matrix is
      not teleported. Instead the facing yaw is written into the current
      char world matrix rotation (+0x3aa8) and a.pos is synced from the
      real char world matrix each frame.
    - Fallback: if the peer moves less than 0.25 m in 1.2 s while walking,
      it logs "AI peer move: ... teleport fallback on" and uses the old
      teleport path with center + 2 side probes at 0.8 m and 1.4 m height.
      Blocked events are logged as "AI peer blocked: ...".
    - Pathfinding: self-contained A* grid (21x21 1 m cells around the
      peer) over game physics raycasts (ground at refY-2.5..+1, clearance
      gy+0.35..gy+2.0, edge step ray at +0.9 m). Waypoints are 4-8 m from
      home; the peer follows path points in order, up to 24 points.
    - Peer inventory state: EnsurePeerInventory calls the game capture
      0x14099b060 on the peer char net comp, which fills the peer's own
      inventory NetVar arrays (+0x5e8/+0x610/+0x638) from the game item
      manager. Logs "AI peer equipment: peer=... capture=... slots=a/b/c
      items=..." once. This only copies state so far; no held model or
      remote apply path yet.
    - New log line every 2 s: "AI peer anim: peer=... fallback=... gate=...
      compSpeedQ=... compBlendQ=... compState=... charState=... blend=...
      graph=... gspeed=... pfxSpeed=... localState=... localBlend=...
      path=i/n". gate is the runtime value at 0x142adcb80 (BSS, expected 4
      for Steam). Use it to see if physics velocity and the gate work.
    - Instance fields reset on new peer registration: invCaptured,
      useFallback, lastInvAttemptMs, walkStartMs, pathCount, pathIndex.
    - Build: 0.7.13, hash b324a4fe...; installed to game root and asset
      studio. Test pending. Damage (both ways), using weapons, and looting
      world/kills are still not started; blocked on finding the game's
      remote held-weapon/inventory apply path.
    - Test 2026-12-20 14:38 (user): gate=4. Peer moves only with fallback
      (physics move moved=0.00 -> teleport fallback). Walk animation still
      idle only. Peer floats (need ground) and walks through walls. No gear.
      Log evidence: pfxSpeed=0.00 always; char gspeed=0.38 written by Apply
      while fallback moving; compSpeedQ=96; charState=0; path=0/0 always;
      no "AI peer blocked" lines. Local idle was localState=0.
  - Loader 0.7.14 (raycast fix, snapshot movement, animation logging):
    - Root cause of raycast failure: 0x140213f10 arg6 (our old filter
      pointer) is a custom result listener, not a filter. Passing a
      non-null value there made the query use our fake object and fail, and
      we passed a non-null arg6 plus overwrote the result vtable. Now
      PhysRaycast sets result vtable 0x141B96AF0, calls req init
      0x14023d640, and calls 0x140213f10(sys, ray, 0, 1, result, nullptr,
      0, 0x15, 0). Hit fraction is read at result+0x14.
    - Peer now always moves by network-snapshot position (authoritative
      peer position written to char matrix, same as remote snapshot), with
      ground snap and center/side wall ray probes. Removed the physics-move
      attempt and its fallback switch, because the peer character has no
      simulated physics proxy (pfxSpeed stays 0).
    - AI peer anim log adds preSpeed (graph speed from end of previous
      frame, before our write), preState (char state word before write),
      localGraphSpeed (local player graph+0x638), and ray=hit/frac for a
      ground ray below the peer. This shows if the game resets speed and
      gives the real local state while the user walks, to set the correct
      walk animation state flags on the peer.
    - 0.7.14 build hash 002cefc3...; installed. Still not done: walk anim
      state, held weapons/gear, damage both ways, loot world/kills.
    - Test 2026-12-20 14:5x (user): peer moved by snapshot teleport; rays
      always failed (ray=0/1.00), path=0/0; gspeed=0.38 persisted
      (preSpeed=0.38) but charState=0; gate=4; no collision; no walk anim.
  - Loader 0.7.15 (real ray fix + game movement step):
    - Ray result final vtable fixed: after req init 0x14023d640 the result
      vtable must be 0x141B9AE70 (was 0x141B96B20). Hit fraction at +0x14.
    - Found the game's own character move step 0x14061e450(char, dt,
      matrix): it sets proxy position (0x140240c80), sets wanted velocity
      on the Havok character proxy (0x14024bac0 -> 0x14023f7f0 ->
      0x1410c6a30), and calls 0x1402403b0 for local-like chars. Local
      CCharacter state machine 0x140632290 uses it in states 3/19 etc.
      Proxy transform readback: 0x14022a5a0(pfx, matrix) adds the physics
      world offset. Anim state flags recompute: 0x1406eeb30.
    - Peer now uses the game movement step each frame: reads proxy matrix
      into peer pos, sets char wanted velocity + pfx+0x4c, calls
      0x14061e450, then calls 0x1406eeb30 to rebuild char+0x3458/0x3468
      from the peer's own animation graph, writes that state word to
      netComp+0x520 (was always 0), and takes speed from real proxy
      velocity. No teleport unless the proxy does not move in 1.3 s; then
      ray fallback (ground snap + wall probes + A*) turns on.
    - 0.7.15 build hash 677f0cdb...; installed to game root and asset
      studio. Test pending. Input trace (key press -> wanted velocity ->
      state 0x37cc transitions in 0x1405e4980) partly mapped; still need
      real remote held-weapon/inventory apply, damage both ways, loot.
    - Test 2026-12-20 15:11 (user): walk animation works now; peer still
      passes through buildings. Log: fallback=1 (game proxy did not move),
      pfxSpeed=0.00, ray=0/1.00, path=0/0. So movement is still the ray
      fallback teleport and the rays still fail.
  - Loader 0.7.16 (proxy setup + real ray filter):
    - Real callers of 0x14061e450 do the proxy world setup inside it only
      for local-like chars (char+0x3c4a or char+0x4390). Remote chars skip
      0x1402403b0, so the physics proxy is never placed in the Havok
      world and never moves. Peer now calls 0x1402403b0(pfx, poseMatrix)
      before 0x14061e450, the same order the local player uses; the proxy
      then moves with the game collision and gravity. Peer position comes
      from 0x14022a5a0 (proxy world matrix).
    - Raycast: real callers always pass a filter object (vtable
      0x141BE7908, built with ctor 0x1401cda90, filter+0xd0 = ignored
      object) as arg6; our null arg6 used the internal default filter.
      Now uses the real caller recipe. Adds one-time log line `AI ray
      diag: hit=.. frac=.. d20=.. d28=.. d30=..` for the first 2 ray
      calls to see the result object values.
    - 0.7.16 build hash 8bcc75ae...; installed to game root and asset
      studio. Test pending.
  - Loader 0.7.17: bottom-left hotkey hint now shows `(F6): ON/OFF` without
    the words "God Mode". Build hash 7ce0a6d8...; installed. Also includes
    all 0.7.16 changes.
  - Note: quat layout is x,y,z,w; yaw quat = (0, sin(yaw/2), 0, cos(yaw/2))
    with forward = (sin(yaw), 0, cos(yaw)); matrix rows right/up/backward
    for character models (model forward = -row3).
- P0.2 (animation layers on a spawned human) - file findings from DECA dumps
  (2026-12-19):
  - `tp_player_character.epe` already lists 6 layers:
    `animation_layer_0..5` = `player_thirdperson_fullbody`, `_upperbody`,
    `_weapon_handling_additive`, `_weapon_recoil_additive`,
    `_reaction_additive`, `_face` (same set gz-console-thingy swaps in at
    runtime). It also has `CCharacter` (health 1000, faction 0), a `CInventory`,
    `CAnimatedRig`, and skeletons `sk100.skeleton` +
    `male_player_model_secondary_motion.skeleton`. So if the spawn system can
    create this entity, no manual layer swap is needed for P0.2.
  - `tp_local_player_character.epe` is the same plus local-player camera and
    extra components. Use `tp_player_character` for NPCs.
  - `npc_female01.epe` has layers `npc_generic.al` + `player_thirdperson_face.al`,
    health 100, faction 1, skeleton `sk100.skeleton`, and 13
    `CExternalBehaviorTree` components that point to `.bts` files (for example
    `ai/bts/shared/machine_investigate.bts`, `ai/bts/hunter/hunter_search.bts`).
  - All `.bts` files are packed inside `global\\machine_bts.blo`; there is no
    human `.bts` folder in the archives. NPCs only reuse machine behavior trees
    for idle/search states. This confirms: human combat brain must be ours.
- P0.3-P0.4: not started.
- Loader 0.8.0 (peer inventory, quest goals, combat, enemy faction):
  - Enemy faction: after peer spawn, writes `char+0x39F8` and
    `char+0x8A8` = 2 (FNIX), `char+0x38F4` = 1 each tick if reset. Player
    and companion (faction 0) register the peer as an enemy. Log:
    `AI peer faction: peer=.. faction=2 original=2`.
  - Own inventory: `EnsurePeerInventory` seeds the peer from item records
    in the game inventory arrays and writes own records into the peer
    network inventory arrays (`+0x5f8`, `+0x620`, `+0x648`): own weapon,
    ammo reserve 120, 20-round magazine, 2 medkits. Logs
    `AI peer inventory: ...`. The local player inventory is not changed.
  - Own quest chain per peer: stage 0 `hunt_robots` (kill 2 robots),
    stage 1 `hunt_player` (hit player 3 times), stage 2 `loot_kill_site`
    (walk to last kill site, loot +30 ammo and +1 medkit), then repeat.
    Logs `AI peer quest: ...`, `AI peer quest done: ...`,
    `AI peer engage: ...`, `AI peer loot: ...`, `AI peer kill: ...`.
  - Combat: scans machines through `CReserveWorld` (`0x142ABEED8`) ->
    `CAnimalPopulationManager` (`+0x48`) -> populations (`+0x50`) ->
    `CAnimalGroup::m_Animals` (`+0x3A0`) / `CAnimal` (`+0x90` char).
    Picks nearest live machine within 90 m (35 m during loot stage) or
    player within 95 m during stage 1. Faces target, approaches when
    >24 m, strafes 5-24 m, fires 3-round bursts (170 ms shot interval,
    1 s burst gap, 18-26 damage, range-based hit chance), reloads after
    1600 ms, uses `CDamageable::SetHealth` (`0x1406e3980`) on target.
    Player damage checks `CDamageable::IsInvulnerable` (`0x1406db850`)
    first so God Mode still works.
  - Peer health: reads `char+0x294` each tick; logs `AI peer hurt`,
    uses a medkit below 40% health, and on 0 HP waits 4 s then calls
    `CCharacter::Revive` (`0x140624590`) or restores full health.
  - Known limits: peer bullets are state-based (damage applied through
    SetHealth, no visible projectile/tracer yet); robots are not aware of
    the peer as FNIX so they do not shoot back at it; peer inventory is
    state/log only and is not shown in a game inventory UI. Build hash
    91742e45...; installed to game root and asset studio. Test pending.
- Loader 0.8.1 (fix rays, perception, ground collision, hostility):
  - Raycast fixed from real caller 0x14067913d: ray struct is base[3] at +0
    and vec[3] at +0x0c (not +0x10); query object needs vtA 0x141B96AF0,
    sub-init(req+0x18, 0x14174d780), req-init(req, 0x14023d640), final
    vtable 0x141B96B20; filter ctor 0x1401cda90, vtable 0x141BE7908,
    ignore pointer +0xd0 = null. Result fraction is req+0x14, return = hit.
    Logs `AI ray unavailable` / `AI ray exception` / `AI ray diag`.
  - Machine scan fixed: reserve-world slot is now relocated with module
    offset (`kOffReserveWorldSlot + offset`); previous code read the fixed
    address, found no reserve world, so zero robots were ever seen.
    Reads populations (+0x48/+0xB8), groups (+0x3A0) and spotted list
    (+0x58 -> +0x20); logs `AI peer perceive: ... entries/animals/valid/
    spotted/nearest/faction/playerFaction` every 4 s.
  - Perception: line-of-sight via fixed physics ray; robots visible up to
    90 m (35 m in loot stage), heard up to 30 m (18 m) without sight; player
    visible up to 80 m in hunt-player stage (55 m otherwise), heard 35 m
    (18 m) without sight. Stage 0 auto-advances to hunt-player after 12 s
    with no robot target, so the peer becomes hostile even with no robots.
    Robot damage uses `CAnimalHealth::ApplyDamage` (0x1408cd2e0, health at
    animal+0xE0) with char SetHealth fallback.
  - Ground/collision: fallback driver now checks body-height rays in 5
    directions (wall slide), clamps step, and snaps to terrain every tick
    for all states (`FallbackGroundSnap`); no more passing through ground or
    walls. Nav grid reduced to 13x13 cells (kNavHalf=6).
  - Known: God Mode is ON in the log on every run (`God Mode ON`), so peer
    shots at the player are logged as blocked=invulnerable until F6 is off.
    Build hash in state/overlay_dll.json; installed. Test pending.
- Loader 0.8.2 (ray vtables, combat movement, stuck detour):
  - Raycast vtable constants are now relocated with the module offset:
    req vtable A 0x141B96AF0, req vtable B 0x141B96B20, filter vtable
    0x141BE7908 are stored as g_rayReqVtA/g_rayReqVtB/g_rayFilterVt in
    AIInit and used by PhysRaycast. The previous code used absolute
    addresses without the module offset, so every ray call raised inside
    the game and returned no hit.
  - Movement probe: in every state (walk and combat), if the peer wants
    to move (speed > 0.2) and the game physics proxy moves less than
    0.2 m in 700 ms, the ray collision driver turns on
    (`AI peer move: ... ray collision fallback on`). This fixes the peer
    standing frozen in combat with useFallback=0.
  - Stuck handling: in walk state, if the peer stays in place for 1.4 s
    while moving, it picks a new nearby detour point (`AI peer stuck`).
  - Still open: peer has no real weapon model in hands yet (inventory is
    state-only); attacks are logical shots plus aim animation, no muzzle
    flash/tracer/sound. God Mode is ON every run; press F6 to turn it
    OFF and allow real damage to the player. Build hash in
    state/overlay_dll.json; installed to game root and asset studio.
    Test pending.
- Loader 0.9.0 (visible shots, abilities, cover, map goals):
  - Visible fire: each peer shot stores muzzle and hit points. The overlay
    projects them with the game camera (CGameCameraManager +0x530 next
    render context, FOV +0x5F0) and draws a gun line in the hands, a tracer
    and a muzzle flash for 120 ms. A synthesized 120 ms gunshot WAV plays
    with PlaySound (no game assets used). Log `AI fx: camera manager=...`.
  - Abilities and weapons: peers keep 3 gun slots with own magazine and
    reserve ammo, switch guns by range (slot 2 under 10 m, slot 1 under
    20 m, slot 0 farther), reload, and fall back to another gun when dry
    (`AI peer weapon: ... equip slot=`). Movement has sprint (3.6-3.8 m/s),
    walk (1.7 m/s), crouch (0.7 m/s in cover), and a real jump arc with
    gravity. Jump input bits pfx+0x38/+0x39 are set for the game jump task;
    auto-jump triggers on low obstacles and combat hops.
  - Tactics: state kAiHide (4) finds a nearby point that blocks the enemy
    line of sight, runs there, crouches and fires from cover, then returns
    when healed/reloaded or after 10 s. Patrol goals are 12-40 m around the
    player area, split into 5 m nav steps via BuildGoalStep. If the player
    is more than 25 m away, the peer sets a follow goal near the player
    (`AI peer goal: ... tactic=follow`). Stuck peer re-routes toward goal.
  - Honest limits: the game still has no real weapon model equipped in
    the peer hand and no real game inventory UI/equip; the gun, tracer
    and muzzle flash are drawn by the loader overlay and the shot sound is
    synthesized. Crouch changes speed, pose height for effects and cover
    behavior, but the game crouch animation is not confirmed. Build hash
    in state/overlay_dll.json; installed. Test pending.
- Loader 0.9.1 (RE of inventory/equipment/damage; remove overlay effects):
  - Overlay gun line, tracers, muzzle flash and synthesized PlaySound gunshot
    are removed. `AiViewBeam`/`AiCollectViewBeams`/`DrawAiWorldEffects` and
    `EnsureShotSound` are deleted.
  - Inventory RE: `CCharacterNetworkComponent` (`0x141c4dfe8`, RTTI checked)
    registers three `CNetVar_DynArray<USInventoryItem@CCharacterNetworkComponent>`
    netvars at `+0x5e8` (begin `+0x5f8`), `+0x610` (`+0x620`) and `+0x638`
    (`+0x648`). Each record is 0x10 bytes: type ptr, item id u32 at +8,
    count u16 at +12. Capture `0x14099b060` fills them from the local player's
    equipment/inventory lists through `0x14071ecc0` (equipment records at
    player-info `+0x338` and `+0xE0`, categories via `0x140722890`). The
    second network vtable at `0x141c4f568` is `CSpawnedAnimalNetworkComponent`,
    not inventory; its `+0x5e8` fields are animal data, so `0x14098bb90` and
    `0x1409a01f0` are not player inventory functions.
  - Peer inventory: the peer still keeps its own simulated loadout (3 gun
    slots, magazines, reserve ammo, medkits). Its replicated item records are
    re-synced every 1.5 s to the live counts (weapon, reserve ammo, medkits).
    Real game item entities/weapon model attach were not found or added yet.
  - Damage RE: `CDamageable` vtable `0x141bfbd90`: slot 25 = `0x1406e3980`
    SetHealth, slot 26 = `0x1406d95f0` health delta (calls slot 25),
    slot 22 = `0x1406db770` (damage message/invulnerability query),
    `0x1406db850` IsInvulnerable on flags `+0x2c0`/`+0x2c4`.
  - Peer damage: `EnsurePeerFaction` clears invulnerability flags
    (`+0x2c0`/`+0x2c4` = 0) every tick while it keeps faction FNIX=2, so the
    game can hurt the peer. The loader tracks the local left mouse button in
    the window hook and tests the player's aim ray against live peers; on a
    body hit it applies 24-32 damage through `CDamageable::SetHealth`
    (`AI peer hit: peer=.. source=player dmg=.. hp=a->b`). `UpdatePeerVitals`
    logs native health drops (`AI peer hurt: ... source=game`) and keeps the
    down/revive/heal logic. Build hash in state/overlay_dll.json; installed to
    game root and asset studio. Runtime test pending.

## 0.9.2 notes (2026-12-20)

- Respawn relocation: when a peer is downed it waits 4 s, then respawns at a
  point 30-45 m from the player in the same area. `PickRespawnPoint` casts a
  ground ray, checks body clearance with 4 short rays, avoids other peers, and
  rejects points more than 12 m above/below the player's height. The game body
  matrix and pfx transform are moved before `CCharacter::Revive`; fallback is
  `CDamageable::SetHealth`. Log: `AI peer respawn: peer=.. at (x, z) from
  (x, z) distFromPlayer=.. found=yes/rough ok=yes/no`.
- Inventory records: if a captured peer inventory list is empty, the loader
  calls the game's own record push `0x1409754e0` (CNetVar_DynArray push) to
  put the peer's own weapon/ammo/medkit records into it. `EnsurePeerInventory`
  now runs as soon as the network component exists. Real held weapon model and
  real game inventory UI are still not connected (simulated loadout only).
- Name tag: `HidePeerNameTag` zeroes `CNetworkPlayer::m_profileName` (+0x1C,
  18 bytes) so the world name tag is not drawn. Log: `AI peer tag: peer=..
  profileName hidden=yes/no`.
- Dynamic goals: `RefreshPeerObjective` scans live machines near the player
  and the `CBaseAssaultSystem` live object list (`0x142ad82b8` +0xA0 vector,
  matrix position candidate). Goals: `capture_base` (base assault object or
  3+ machine cluster within 18 m), `world_event` (2+ machines within 35 m of
  the nearest enemy), `hunt_enemies`, `loot` (kill sites), `scout`. Peers walk
  to the objective, fight, loot kill sites, and log base capture / event done
  when no machines remain within 25 m. Goal log: `AI peer objective: peer=..
  goal=.. at (x, z) distPlayer=.. enemies=..`.
- Build 0.9.2 passed. Not runtime tested yet.

## 0.9.3 notes (2026-12-20)

- Real weapon models: `WeaponModelTick` spawns one real game weapon entity per
  peer weapon slot through `CSpawnSystem::Spawn` (0x140b83d90) using the real
  player weapon spawn ids (`wpn_rifle_hunting_soviet_01_q1` = 0xB4E8D691,
  `wpn_handgun_soviet_01_q1` = 0x43A40445,
  `wpn_rifle_assault_556_01_q1` = 0x6EBFF9FF). First try uses item type
  0x17C, retry uses NPC type 0x37C. The spawn callback gets a `WeaponSpawnCtx`
  userdata (magic + peerId + slot), validates candidate object pointers (module
  vtable and a plausible matrix at +0x3AA0) and stores the chosen entity in
  `AiPeer::weaponObj[slot]`. Each tick the active slot entity matrix at
  object+0x3AA0 is written to the peer's right hand (offset right 0.24, forward
  0.24, up 1.28); inactive slot models are moved 600 m down. Logs:
  `AI weapon spawn request`, `AI weapon spawn done`, `AI weapon model`,
  `AI weapon model FAILED`.
- Inventory: `EnsurePeerInventory` no longer overwrites the real captured peer
  inventory arrays with made-up item ids or appends them. It only reads the
  captured records and seeds the loadout ids from them. Captured game records
  stay intact.
- Goals: removed the float-scan guess in `FindBaseAssaultTarget`.
  `ReadActiveBaseAssaults` now reads the live CBaseAssaultSystem entry vector
  (sys+0x48, entries 0x68 bytes: key +0x40, id +0x48, object +0x60).
  `FindControlPointTarget` walks the game world list (`0x142ADCDC8` +0x10 ->
  world+0x470 virtual slot +0x260 -> pointer vector), filters CControlPoint
  objects by vtable 0x141CDA068, and reads the world matrix at object+0x218
  (translation f[12..14]) and state dword at +0x25C. `capture_base` picks the
  nearest real control point within 350 m; machine clusters are now
  `world_event` (not base). Objective log adds source, bases, cpSeen, cpState;
  control point log: `AI control points: objects=.. control=.. nearest=..`.
- Build 0.9.3: compile check below. Runtime test pending.

## 0.9.4 notes (2026-12-20)

- Crash fix: 0.9.3 weapon spawn calls raised an exception inside the game on
  every try (`AI weapon spawn request ... ok=no`). `WeaponModelTick` is now
  disabled until the spawn path is proven safe.
- Inventory crash fix: `EnsurePeerInventory` no longer calls the game capture
  `0x14099b060` and no longer reads or writes peer network inventory lists.
  Logs: `AI peer equipment: peer=.. capture=skipped (simulated loadout only)`.
- Peer loadout stays simulated. Real weapon model still not implemented.

## 0.9.5 notes (2026-12-20)

- Cleanup: removed the disabled weapon spawn and inventory capture code fully
  from `gz_ai.cpp` (`WeaponModelTick`, `BuildWeaponMatrix`, `CallSpawnSafe`,
  `OnSpawnDone`, `PlausibleWorldMatrix`, `WeaponSpawnCtx`/`g_weaponCtx`,
  `SafeCaptureCharNet`, `AppendPeerInventoryRecord`, `g_captureCharNet`,
  `g_invPush`, `SafeSpawn`, `g_spawn`, `g_spawnSysSlot` and related constants).
- `EnsurePeerInventory` now only logs the simulated loadout.
- Built OK; not installed at once because the game was open. Runtime test of
  0.9.4 (18:18-18:21): inventory opened with peers present and the game did not
  crash. Log shows `capture=skipped`, no spawn requests.
- The same log shows the peer respawn bug: `AI peer down: peer=2 hp=0` at
  18:21:02, but no `AI peer respawn` line after that. The peer stayed at hp=0.
  Cause: `UpdatePeerVitals` returned on `hp <= 0` before the timer check, so
  the respawn block could never run.

## 0.9.6 notes (2026-12-20)

- Respawn fix: on `hp <= 0`, the down timer starts once, then the function
  returns only while `now < deadUntilMs`. When the 4 s timer ends, the peer
  moves to a point 30-45 m from the player and revives.
- Version bump in `CMakeLists.txt` and `src/main.cpp`.
- Build 0.9.6 OK (LNK4098 warning only). Installed to game root and asset
  studio path at 18:41:08. SHA-256:
  `d3669711b9a138c40c37b8c4a5f77a4ed060f905073ed4387ee5930085e97487`.
- Open: real weapon model in hand is still not implemented (loadout is
  simulated). Respawn revive path needs a runtime test.

## 0.9.7 notes (2026-12-20)

- Real held weapon model, first safe step: spawn a real weapon entity with the
  game CSpawnSystem and place it in the peer's hand.
- Why 0.9.3 failed: old code passed the tag hash itself as the spawn id and
  used type ids 0x17C/0x37C in the wrong way. The verified gzct recipe is:
  ParseTags -> GetMatchingResources -> `spawn_id = *(uint32*)(resources[0] + 8)`
  -> `Spawn(this, spawn_id, &matrix, 0x37C, callback, userdata, 0xFFFFFFFF,
  nullptr, &dummy)`.
- 0.9.7 maps the spawn system slot and Spawn function (Steam 0x142ABED20 /
  0x140B83D90, Store 0x142BCC2D0 / 0x140B91ED0). `ProbeWeaponSpawn` logs
  ParseTags and GetMatchingResources for candidate weapon tags
  (`wpn_rifle_hunting_soviet_01_q1`, `wpn_rifle_assault_556_01_q1`,
  `wpn_rifle_assault_soviet_01_q1`, `wpn_handgun_soviet_01_q1`), does one
  SEH-wrapped spawn per peer and logs the resource def words.
- `OnWeaponSpawnCb` logs the spawned object count and first object pointer,
  resolves its RTTI class name, scans the first 0x4000 bytes in 0x800 byte
  chunks for a unit matrix whose translation is near the spawn point, and
  keeps the first match. `UpdatePeerWeapon` then writes the peer yaw matrix at
  that offset every tick, with the translation at the right hand:
  `pos + row0*0.22 - row2*0.30`, height +1.28. It checks the object vtable and
  the matrix pattern before each write and stops if either changes (object
  gone).
- Diagnostic only (no game writes): one-time pointer scan of local/peer
  CPlayer (0x2580) and CCharacter (0x4400) for module vtable pointers with
  RTTI class names containing Weapon/Item/Equip/Inventory/Attach/Backpack/
  Character/Player/Skeleton/Avatar. Logs `AI ptrscan ...`.
- Build 0.9.7 OK (LNK4098 warning only). Installed while game closed to game
  root and asset studio path. Runtime test pending.

## 0.9.8 notes (2026-12-20)

- 0.9.7 runtime log (19:43-19:45): game did not crash. `AI weapon probe`:
  all 4 tags `parse=1`, `getRes=0 count=1 res=...` (the game fills the vector
  but leaves the bool false). 0.9.7 skipped every spawn because it required
  `ok`, so there were no `AI weapon spawn`, no `AI weapon spawn object`, and
  no `AI peer weapon held` lines; the peer held no gun. `AI ptrscan`:
  localChar has 6 `CBulletWeaponBase` + `CFirstAidKitItem` at +0x2C98..+0x2F00
  (stride 0x58); peer1Char has only `CInventoryItem` at +0x68 and no weapon
  pointers. No `CInventoryItem` in localChar at +0x68.
- Root cause of underground peer and through-wall hits: `PhysRaycast` never hit
  (0 hits in 895 checks in the whole log). The game ray takes a unit direction
  at +0x0c and the distance as tMax (real caller 0x14067918f uses tMax 3.0).
  The mod passed a full start->end vector with tMax 1.0. Now normalized with
  tMax = length. This repairs ground snap, respawn ground rays, nav paths and
  line-of-sight checks.
- Spawn: `SpawnAtAim` now casts a ground ray at the aim x/z and spawns on the
  terrain there (`AI player at ..., spawn ground y=.. hit=yes/no`), not on the
  aim point Y. New peer registration checks the ground within 2 m and logs
  `AI peer ground`. Respawn log now includes Y.
- Fake player->peer damage removed: `ApplyPlayerShotHit` and the left-mouse
  state `g_aiPlayerFiring` are deleted. Peers now only take damage when the
  game itself applies it (peer stays FNIX faction=2, invuln flags 0). Native
  health drops still log `AI peer hurt ... source=game`.
- Weapon probe: uses the resource def when count > 0 even if getRes bool is
  false, logs resource words, then calls Spawn with `def[2]` as spawn id.
- Version bump in CMakeLists.txt and main.cpp. Build 0.9.8 OK (LNK4098
  warning only). Installed while game closed to game root and asset studio
  path at 2026-12-21T00:59:13. SHA-256:
  `d94457b514c7e8e85a8712fc95c65ab6ed02abcc60060a329fe49a44a9653016`.
  Runtime test pending.

## 0.9.9 notes (2026-12-20)

- World-driven peer update after the ray fix:
  - Ground: `FindGroundY` (short/medium/wide game ray spans) at spawn, on new
    peer registration and in `PickRespawnPoint` fallback. `GroundSnapPeer` runs
    every tick after `SyncPeerFromProxy`, with a recovery lift at spawn.
    Logs `AI peer ground: peer=.. spawnY=.. groundY=.. hit=yes/no` and
    `AI spawn ground y=.. hit=..`; respawn log includes Y.
  - Visibility: `HasLineOfSight` uses the game physics ray with the peer's own
    CCharacter ignored (filter+0xD0). A target only stays when seen or within
    hearing range; unseen targets clear after 1.2 s. Peer only fires with clear
    line of sight in the client world. Aim quaternion uses the live target
    direction while attacking.
  - Self-ray fix: `PhysRaycast` now passes its ignore object into filter+0xD0
    (the game filter compares it to the hit object pointer). All peer rays
    (nav, walls, cover, jump, LOS, ground) pass the peer character.
- Build 0.9.9 OK (LNK4098 warning only). Installed while game closed to game
  root and asset studio path at 2026-12-21T01:05:16.
  SHA-256: `6cc1be779d8585c8f73626d3a80e18c9c561ac952dc529f4e6ae582e38194932`. Runtime test pending.

## 0.9.10 notes (2026-12-21)

- Player -> peer damage restored with world collision: `g_aiPlayerFiring`
  tracks left mouse in overlay.cpp; `ApplyPlayerShotHit` casts the shot line
  from the camera/eye through the aim point and hits a peer only when the
  body is near the line and `HasLineOfSight` (game physics ray, local body
  ignored) is clear. Walls and terrain now block hits. Damage still goes
  through `CDamageable::SetHealth`; log `AI peer hit: ... game=ok/failed`.
- Peer inventory: `EnsurePeerInventory` copies the local player's three
  inventory record lists (CCharacterNetworkComponent blocks 0x5E8/0x610/0x638,
  16-byte records) into the peer component with the game's own list clear
  (0x1409A3140) and push (0x1409754E0) functions, SEH-wrapped. No profile
  capture call. Logs `AI peer inventory: ... localLists=.. copiedLists=..`
  and `AI equip: ...`.
- Weapon in hand: `TryEquipSpawnedWeapon` writes the spawned real
  `CBulletWeaponBase` pointer into the peer's primary equipment slot
  (`CCharacter+0x2C98`, same 8 x 0x58 array as the local player) after the
  spawn callback, and logs `AI peer equip slot`. Matrix relocation is turned
  off when the slot write succeeds. `LogSpawnedObjectInfo` also logs
  `AI weapon objptr` RTTI pointers inside the spawned weapon for diagnostics.
- Coop peer behavior: peer faction set to player side (0), still detectable
  and no invuln flags. Peer AI no longer targets the local player; targets
  are robots only. Task chain is now 0 hunt_robots -> 1 loot_kill_site ->
  2 hunt_robots (loops). Removed the old hunt_player stage and auto-advance.
- Build 0.9.10 OK (LNK4098 warning only). Installed while game closed to game
  root and asset studio path at 2026-12-21T01:23:31.
  SHA-256: `9e94f38b199629ed352972ab7c4b3709ec73918b3b91192f9df8be39048bb67c`.
  Runtime test pending (game was not launched).

## 0.9.11 notes (2026-12-21)

- 0.9.10 runtime crashed right after peer spawn. Log ended after the
  `AI peer equip slot` write and `AI peer inventory: copiedLists=41/7/32`.
- Key finding from 0.9.10 log: before any mod write, the peer component
  already had the same inventory list counts as the local player
  (`localLists=55/7/885 peerLists=55/7/885`). The game fills them itself for
  the emulated remote component. The 0.9.10 list clear/push rewrite corrupted
  them (now 41/7/32), and writing the spawned world weapon pointer (ending in
  ...9C08, 8 bytes into the object; object base ...9C00) into the peer
  equipment slot gave the character tick an invalid equipment pointer.
- Fix 0.9.11: both unsafe writes removed.
  - `EnsurePeerInventory` is read-only again: logs local and peer list counts
    and equipment slots, changes nothing.
  - `TryEquipSpawnedWeapon` and the spawned weapon slot write removed. Weapon
    diagnostic logs stay (`AI weapon spawn object`, `AI weapon objptr`).
  - Removed inventory list function pointers and constants.
- Kept from 0.9.10: raycast-checked player shot damage (`AI peer hit`), player
  side faction 0 for coop peer, robot-only targets, hunt/loot task chain.
- Build 0.9.11 OK (LNK4098 warning only). Installed while game closed to game
  root and asset studio path at 2026-12-21T01:27:28. SHA-256:
  `9992ef2beb9a62810474fb55c3d0285d6ee562bc76af1d4cdf0382736ce1ab54`. Runtime test pending.

## 0.9.12 (2026-12-21)

- Respawn: peer now respawns 200-300 m from the player. New ground check:
  `FindGroundReliable` tries 4 vertical spans and `VerifyGroundPoint` re-rays
  the surface (+/-0.45 m) and checks 0.3-1.8 m headroom. No unverified fallback:
  if no point is found, the peer stays down and retries in 1 s. After respawn
  `groundLiftTicks=120` lets `GroundSnapPeer` lift the peer if needed. Log says
  `ground=verified` and `distFromPlayer=`.
- Client input layer: `AiPeerInput` (moveForward/moveRight, sprint, crouch, jump,
  fire, aim, reload, slotKey 1..8). `SyncPeerInputFromState` fills inputs from the
  brain; `PeerClientCommitInputs` consumes the slot key as weapon selection;
  `SwitchWeapon` now presses key slot+1 via `PeerInputPressSlot`; first tick
  presses key 1 (`draw weapon`). Logs `AI peer input: peer=N press key K ...`.
- Weapon draw: the number-key action selects the peer's weapon slot in the peer
  client state, but the game still does not attach a weapon model/item to the
  peer character (equip slots stay empty). Read-only `LogWeaponEquipDiag` logs
  local equip slot0 pointer/vtable, peer slot0, spawned weapon object vtable and
  peer inventory block 0x610 records (type/id/count) to map the next step.
  No unsafe slot or inventory writes added.
- Version: loader 0.9.12. Build OK. Installed while game closed. Runtime not
  tested yet (needs a game run).

## 0.9.13 (2026-12-21)

- Input isolation: `PeerInputGuard` checks the peer char, char netComp, player
  netComp and network player against the local client player (`ReadLocalBody`,
  local network player) and the peer player component owner (+0x420). If a
  peer object matches the local player, the input is cleared and the write is
  skipped. Log: `AI input guard: peer=N blocked in <where>: ...` (once per peer).
- Guard is called by `PeerInputPressSlot`, `SyncPeerInputFromState`,
  `PeerClientCommitInputs` and `WriteStateToNetworkComponent`.
- Verified: the loader has no SendInput / keybd_event / PostMessage / keyboard
  state writes. AI inputs write only `AiPeer` fields and peer objects; player
  mouse/keyboard state is not touched. WndProc still uses F6 (God Mode),
  F8 (overlay) and F9 (AI spawn test).
- Existing local-player repair writes remain: `EnsureLocalBodyHidden` restores
  the local `isLocal` byte and `EnsureLocalLink` restores the local player
  character link if the harness changed it. These are repairs, not AI inputs.
- Separate peer client: input state is per peer and uses no global keyboard
  state. An external/second game instance peer client can later feed the same
  actions instead of the in-process brain.
- Version: loader 0.9.13. Build OK. Installed while game closed. Runtime not
  tested yet.

## 0.9.14 (2026-12-21)

- Inventory slot assignment (peer client inventory actions):
  - Found equipment manager at `CCharacter+0x2BD0` (18 slots, stride 0x58,
    item ptr at manager+0xC8+i*0x58, selected slot at manager+0x6C8).
  - `0x140713140(manager, shared_ptr*)` puts an item into its slot (reads item
    slot index at item+0x184, clears the old slot, binds owner, copies the
    shared_ptr). `0x14062F750(char, slot)` is the game hotbar slot select used
    by number keys.
  - `OnWeaponSpawnCb` now keeps the spawn result shared_ptr control block
    (`first+8`) as `weaponObjCtrl`.
  - `PeerInventoryAssignWeapon` (peer only, guard + owner check + SEH) writes
    item+0x184=slot and calls `0x140713140` on the peer manager. Logs
    `AI peer inventory: action=click_assign ... assigned/not assigned`.
  - `PeerSelectSlotGame` calls `0x14062F750(peerChar, slot)` and logs
    `AI peer input: press key K -> game select slot=N ... selected=N`.
  - Peer input flow: first number key logs inventory open, click-assigns the
    spawned weapon to that hotbar slot, logs inventory close, then presses the
    key through the game. Other empty slots stay simulated only.
  - Only one spawned weapon object exists per peer, so only one hotbar slot
    gets a real game item for now. Other slots need their own inventory item.
- Version: 0.9.14. Build OK. Installed while game closed. Runtime not tested.

## 0.9.15 (2026-12-21)

- Client-triggered respawn: `AiPeerInput` has a `respawn` flag. When
  `UpdatePeerVitals` sees hp=0, it only marks the peer down, sets
  `deadUntilMs=now+4s` and raises `input.respawn=true` with log
  `AI peer input: peer=N client action=respawn hp=0 wait=4s`.
- New `PeerClientCommitRespawn(a, now, playerPos, havePlayer)` runs from the
  peer client tick after `PeerClientCommitInputs` when `input.respawn` is set
  and the 4 s timer has passed. It runs the peer guard, picks the verified
  200-300 m ground point, moves the body, calls the game revive/health
  function, clears `input.respawn`, and logs
  `AI peer input: peer=N commit action=respawn ...` plus the existing
  `AI peer respawn: ...`.
- If no verified ground is found, the respawn input stays set and retries
  after 1 s.
- Version: loader 0.9.15. Build OK. Installed while game closed. Runtime not
  tested yet.

## 0.9.16 (2026-12-21)

- Crash fix: 0.9.15 log ended right after `AI peer inventory: click_assign ...
  assigned` and `AI peer input: press key 2 -> game select slot=1 call=ok
  selected=17` (select did nothing, selected stayed 17). The game equip/select
  calls are disabled in `PeerClientCommitInputs`. The peer keeps only the
  client-side slot number; no game item is attached yet. Log:
  `AI peer input: peer=N game equip/select disabled (no weapon item attached)`.
  The assign/select helpers stay in the source but are not called.
- No fake shooting: removed the 3-round fake fire block from `CombatTick`
  (fake hit roll, ammo decrement, `ApplyShotDamage`, fake kills/quest progress).
  The peer only aims/keeps line of sight and never fires while no real weapon
  is equipped. `ApplyShotDamage` and `OnPeerKill` are no longer called.
- Local player control: peer pfx wanted-velocity and jump flags are now written
  only in the non-fallback (physics) path, so fallback peers no longer drive the
  game physics proxy. `PeerInputGuard` now also blocks if peer netComp matches
  the local character netComp (`local char+0xB0`), or if peer pfx/animGraph
  match the local char pfx/animGraph. Extra pointers logged in the guard line.
- Version: 0.9.16. Build OK. Installed while game closed. Runtime not tested.

## 0.9.17 (2026-12-21)

- Real peer weapon equip: spawn result is the secondary base `obj`; the primary
  `CInventoryItem` base is `obj-8` (verified from 0.9.16 log: `obj+0x648 -> obj-8`,
  primary vtable = local slot0 vtable = `CBulletWeaponBase`). `LogSpawnedObjectInfo`
  now checks RTTI at `obj-8`, keeps `weaponObj = obj-8` and `weaponObjVtable`.
  `PeerInventoryAssignWeapon` passes `{obj-8, ctrl}` to `0x140713140`, writes slot
  index to `obj-8+0x184`, checks slot item. `TryEquipPeerWeapon` runs once per
  1.5 s while alive: assign, then game hotbar select `0x14062F750(char, slot)`
  (or manager apply `0x1407166F0` with target slot `mgr+0x6CC` if select does not
  change selected slot). Old `UpdatePeerWeapon` hand-matrix hack is no longer
  called.
- Real peer fire: `FirePeerWeapon` calls `0x140743210(item, {0, item+0x6C0})`
  (`CBulletWeaponBase` fire, spawns real bullet via `0x1407182D0`) in a SEH
  wrapper. Preconditions: peer alive, real item in peer equipment slot, selected
  slot == equip slot, primary vtable matches, item+0x138 readable, LOS + target
  alive, 3-round bursts with 280 ms shot gap and 900 ms burst pause. No fake
  bullets or damage.
- Peer clothing: new `gz_cloth_catalog.hpp` (450 `char_part_*` hashes from
  `basegame_equipment.blo`). `RandomizePeerClothes` runs on the copied peer desc
  (`comp+0x4D0`, vector `+0x20`) before `g_applyPlayerState`: item categories are
  resolved from the game item DB (`0x1405FE090` slot `0x142AD74B8`, record `+0x204`),
  each local category item is removed with `0x140658CC0` and replaced by a random
  catalog item of the same category via `0x140646CB0`. Log: `AI peer clothes:`.
- Respawn: search widened to loaded area: 60 attempts at 90-220 m, ring fallback
  70/120/170 m, last resort 35 m near player with `FindGroundY` (no longer
  "200-300 m no verified ground" loop).
- Vault/stuck: vault only when obstacle top <= 0.80 m (vertical ray check); tall
  walls no longer trigger vault spam; jump cooldown 2 s. Stuck detour is now a
  4.5 m sideways offset from the goal direction, not a re-route into the same
  blocked path.
- Version 0.9.17. Build OK, installed while game closed. Runtime not tested.

## 0.9.18 (2026-12-21)

- Variety of real weapons: each peer now spawns 3 real weapon items into slots
  0..2 with its own spawn request context (`WeaponSpawnReq` per peer/slot):
  peer 1 = hunting rifle / assault 5.56 / handgun; peer 2 = assault 5.56 /
  assault soviet / handgun; peer 3 = hunting rifle / assault soviet / handgun.
  `EnsurePeerWeaponSpawn` retries a failed slot every 4 s. `AI weapon primary:`
  logs now include `slot` and `tag`.
- Real slot switching: `TryEquipPeerWeapon` assigns every ready weapon item to
  its peer equipment slot (one assign per 800 ms), then picks the slot by target
  range (slot 0 >= 20 m, slot 1 7-20 m, slot 2 < 7 m) and selects it through
  the game hotbar function (`0x14062F750`) / manager apply. Mag data is swapped
  per slot in the client model. `AI peer equip:` logs include `tag`,
  `switchedFrom`.
- Fire tuning per weapon: long gun 2-round bursts at 550 ms, assault 4-round
  bursts at 180 ms, sidearm 3-round bursts at 300 ms; 1 s pause between bursts.
  `AI peer fire:` logs include `tag` and `mag`. Ammo counter decrements per
  real shot.
- Robot clusters: target scan range raised to 170 m, visible range 130 m, hear
  range 45 m. Target scoring prefers visible robots in clusters (count within
  22 m, -7 per nearby robot), keeps the current target briefly, and prefers
  robots near the combat objective. `AI peer engage:` and `AI peer perceive:`
  logs include `cluster`.
- Objective selection: cluster goal uses >= 2 robots within 22 m, scored by
  distance - 12 per robot; logs include `cluster`. If a goal is unreachable,
  it is skipped for 15 s (`avoidPos`/`avoidUntilMs`).
- Navigation: `BuildGoalStep` now tries direct 5.5 m nav step, then 2.5 m steps
  at 0 and +-0.55 rad, then 1.4 m, then 3.5 m at +-1.0 rad before falling back
  to a short direct step. Stuck handler counts repeated stuck events; after 3
  in 10 s the peer blacklists the goal for 15 s and goes idle to pick a new
  objective (`AI peer nav:`). Side detour and 2 s jump cooldown remain.
- Version 0.9.18. Build OK, installed while game closed. Runtime not tested.

## 0.9.19 (2026-12-21) - fixes from the 0.9.17 run log

- 0.9.17 run log (07:48-07:50) verified in game: weapon item primary pointer
  `obj-8` works, slot assign works, manager apply brings selected slot to 0
  (`AI peer equip: ... selected=0 ... equipped=1`). No crash.
- Respawn failed in that run: `AI ray exception` then every respawn check failed.
  Cause: `PhysRaycast` passed `ignoreChar=nullptr` into filter+0xD0, which faults
  in the game filter (same reason FindGroundY returned hit=no at spawn). Fix:
  PhysRaycast falls back to `GetLocalCharSafe()` when ignoreChar is null.
  Respawn log string updated to the real search range.
- Clothing changed only 1 of 12 items because the old catalog used RTPC node
  path hashes instead of the item ids stored in the description. The old item
  `36112B94` was found in `basegame_equipment.blo` as node `char_part_female_head_04`
  whose item id is property `0x7D3A868C` = `36112B94`; node hash was `0x6d1986e9`.
  Regenerated `gz_cloth_catalog.hpp` with property `0x7D3A868C` ids for all 450
  `char_part_*` CEquipmentItem nodes. Added `AI peer clothes: catalog valid=N/450`
  log. Runtime category still comes from item DB record `+0x204`.
- Objectives vanished 3 s after being set in the 0.9.17 run (peer 1 got a
  world_event at 07:49:18 and was following the player by 07:49:38). Fix:
  keep hunt/cluster/base objective alive for 25 s when a scan briefly finds no
  robot; kind 2 (hunt) also completes when reached and cleared. Log labels
  include `hunt done`.
- Target range: visible 160 m, hear 55 m; fire range 160 m (0.9.17 log had
  nearest robot at 137.9 m with target=none because old visible limit was 90 m).
- Version 0.9.19. Build OK, installed while game closed. No 0.9.18/0.9.19 run
  test yet.

## 0.9.20 (2026-12-21) - body render fix, navigation upgrade

- User report after 0.9.19: weapon equips, but peer skin/body is invisible; pathfinding is poor around doors/obstacles.
- Cause of invisible body: 0.9.19 randomized all 12 appearance description items by runtime category, which replaced the base head/body item (`char_part_female_head_04` = 0x36112B94). Fix: new `gz_cloth_catalog.hpp` has `{id, type}` entries (262 outer clothing ids: jacket/shirt/pants/shoes/glasses/headwear), generated from `.blo` names by `ModDev/cache/tmp/cloth_ids.py`. `RandomizePeerClothes` now skips every old item with type 0 (base head/body/face/hair) and only picks a candidate with the same clothing type and same runtime DB category. Log adds `base=N`.
- Navigation: local grid enlarged 13x13 -> 17x17 (kNavHalf 8), path buffer 40 cells, nav line cast checks 0.9 m and 1.5 m, steps 6.5/3.0/1.4/4.5 m with 7 side angles. Fallback mover now scans 9 directions, keeps a 450 ms steering direction to stop corner oscillation, and checks 0.75/1.5 m rays so low curbs/steps can be snapped over. New `TryThinObstaclePass`: when a close blocker has clear floor and open space 0.4-1.3 m beyond at knee/chest/head height, the peer passes it for 750 ms (closed doors, thin fences). Logs `AI peer door: peer=%u pass thin obstacle dist=...`.
- Version 0.9.20. Build OK, installed while game closed. No runtime test yet. No 0.9.19 run log was written to ModDev/logs.

## 0.9.21 (2026-12-21) - combat hitch guard, circling fix

- 0.9.20 log facts: body visible again (`AI peer clothes: peer=1 old=12 base=11 cats=1 changed=1`, parts=12); peer 2 fired slot 0 then slot 1 through the real weapon fire call, reloaded, changed mag 20->1 and 15->1. Problems: peer 1 looped at (-1982, 2490) for ~60 s, repeated `AI peer door: pass thin obstacle dist=0.35` and yaw grew to 74 rad; game lag during fight.
- Circle fixes: door pass is now tried only after all 8 steering directions fail; while a pass is active the peer moves straight along the pass direction for 700 ms and does not steer. If a pass moves <0.9 m it is blocked for 15 s (`AI peer nav: ... door pass made no progress`). After a good pass it has a 1.6 s cooldown. Door pass logs stay rate-limited.
- Steering: `FallbackMoveSweep` recomputes direction at most every 140 ms (cached move dir), tries desired dir, then the kept steer side for 500 ms, then 8 side angles; no raycasts between updates. Walking peers turn yaw toward the steer/pass direction so they face where they go. `TurnToward` wraps yaw to [-pi, pi].
- Hitch fixes: global raycast budget per AI tick = 2.5 ms and 120 rays (`g_aiFrameRayBudget`, QPC time end); PhysRaycast returns "no hit" when out, nav leaves cells uncached if denied. Ground snap 55 ms cache; auto-jump check 220 ms cache; combat LOS 120 ms cache; cover scan 1200 ms throttle and 8 spots x 1 ring (was 16x2); perception LOS capped at 8 nearest robots per 250 ms scan; nav grid walkable cells cached per peer for 900 ms; nav edge check one height; BuildGoalStep fewer retries (1+1+1+4). LogLine keeps one append handle instead of CreateFile/Close on each line.
- Version 0.9.21. Build OK. Runtime test pending.

## 0.9.22 (2026-12-21) - restore enemy faction and player target

- User: peers do not recognize the player as an enemy. Earlier requirements (2026-12-19/20): peers unfriendly to player and robots; player and companion register peer as enemy; peers hunt player and robots. 0.9.10 had changed peers to player-side coop (faction 0, robot-only targets), which removed that.
- `EnsurePeerFaction` sets `char+0x39F8` and `char+0x8A8` = 2 (FNIX), detectability 1, invuln flags 0. Player faction 0 lists FNIX as hostile, so the player and companion machines register the peer as an enemy. Log `AI peer faction: peer=.. faction=2 original=2 invuln=0 (enemy of player)`.
- `RefreshPeerTarget` adds the local player as a combat target (targetKind=2, target=player). Candidate when alive, within 110 m, visible by game physics ray or heard within 30 m. Score dist - 15 (small priority over robots at same distance; -6 more if already targeting player). Target position follows the player each scan; existing LOS/hearing/120 m rules apply. Engage log already prints `target=player`; perceive log prints `target=player`.
- Real fire path unchanged: peer faces player, aim quaternion points at target, real weapon fire call used. Player God Mode must stay ON during tests. Robots of FNIX faction may treat faction-2 peers as same side; peer brain still hunts all robots. Runtime test pending.
- Version 0.9.22. Build OK. Installed while game closed.

## 0.9.23 (2026-12-21) - human-like weapon aim, no aimbot

- User: peer does not aim its weapon at what it shoots; bullet seems based on target; should aim and not be an aimbot.
- Disassembly 0x140743210: bullet direction comes from the weapon's own fire transform via weapon vt[0x1a8] and weapon vectors (no target pointer in the call). The aimbot feel came from our code setting the aim quaternion straight at the target yaw every frame and firing with no reaction time, aim error or turn delay.
- New player state: `aimYaw`, `aimPitch`, `aimErrYaw`, `aimErrPitch`, wobble timer, settle timer, reaction deadline. On target change: aim starts at current body yaw, pitch 0, reaction 350-700 ms, wobble resets.
- CombatTick: computes target chest point (player 1.15 m, robot 0.95 m), desired yaw/pitch from peer eye. Aim wander 0.016 rad base + 0.009 moving / 0.016 sprinting + 0.00018*dist, max 0.035 rad, re-rolled every 450-800 ms. Aim yaw turns at 2.4 rad/s and pitch at 1.8 rad/s toward desired + wander. Body yaw turns at 3.0 rad/s toward aimYaw, not directly to target.
- Firing gate: line of sight plus reaction time passed plus aim error <= 0.07 rad yaw and <= 0.06 rad pitch held for 200 ms. Fire call unchanged (real weapon fire). Fire log appends `aimErr=`.
- WriteStateToNetworkComponent: body/snapshot quaternion uses body yaw; aim   quaternion (`kOffNetAimQuat`, aim caches) uses aimYaw + aimPitch (quaternion product yaw*pitch). Log `AI peer aim: peer=.. errYaw=.. errPitch=.. bodyErr=.. react=.. settled=.. onTarget=.. vis=..` every 2.5 s in combat.
- Version 0.9.23. Build OK, installed while game closed. Runtime pending. Need to check visually that the gun points where bullets go and shots miss sometimes.

## 0.9.24 (2026-12-22) - shot suspicion, tighter aim, ambient humans, no marker

- User feedback: peer shots do not make machines suspicious like player shots; aim is too inaccurate; add an ambient spawn system (3-4 humans, 200-500 m from player, self-directed by audio and robot activity, fights and POI visits); remove the overhead distance marker.
- Shot suspicion RE (Steam exe): `CPlayerAddAISenseEffectMessage` (message type 0x17, factory 0x1409E9160 -> ctor 0x1409AD8B0) is applied on CCharacter by the message handler 0x14060B900 (case hash 0xA99A94F8): it calls `0x140646B80(character+0x4390, effectId)`. The effect factory `0x14053E2A0` accepts one effect id, `0x4D584E59` (values 0.9, 1800.0). The apply handler 0x1409C64F0 does the same for remote players. The peer now calls `0x140646B80(peerChar+0x4390, 0x4D584E59)` after each successful real weapon fire (`AddPeerShotSenseEffect`, SEH-wrapped; logs `AI peer noise: peer=.. shot sense effect=4D584E59 manager=.. result=ok/exception`). If the peer char has no manager at +0x4390 it logs `AI peer noise: peer=.. has no AI sense effect manager at char+0x4390`. This is the game's own player-shot noise/suspicion path; runtime test pending.
- Aim accuracy: wander reduced to 0.004 rad base + 0.005 moving / 0.008 sprinting + 0.00006*dist, max 0.014 rad (was 0.016-0.035). Wobble reroll 500-900 ms. Aim yaw turn 3.6 rad/s, pitch 2.7 rad/s. Reaction 250-500 ms (was 350-700). Fire gate: yaw/pitch error <= 0.045/0.040 rad held 140 ms (was 0.07/0.06 and 200 ms). Real weapon fire call unchanged.
- Ambient humans: replaces the single F9 aim-point spawn. `UpdateAmbientSpawn` runs each frame in `AiOnFrame` while `ai_adventurers` is on; it keeps 3 peers active (game limit is local + 3 = 4 players; user asked 3 or 4). Each spawn picks verified open ground 200-500 m from the player (`PickAmbientSpawnPoint`: `FindGroundReliable` + `RespawnPointClear`, 48 tries, 40 m from other peers), 6 s between spawns, 4 s retry, 5-6 s quiet time after level change. Log `AI ambient spawn: peerSlot=.. at (..) distPlayer=.. call=ok/failed active=.. target=3`.
- Ambient behaviour: removed the follow-player goal and the FacePlayer walk-to-player path. `RefreshPeerObjective` now uses the peer's own position as reference (not the player): control points are visited as POIs (`visit_poi`, source poi, done log `poi visited`), robots/clusters within 170 m are hunted, kill sites looted. Visited POIs are skipped for 60 s (`avoidPos`/`avoidUntilMs`); after a finished goal the peer patrols around that goal. Robot hearing raised to 95 m (45 m in loot stage), sight 160 m (60 m in loot stage), so peers react to robot activity around them. Peers still target the player when near/visible and stay FNIX faction.
- Relocation: `RelocatePeerIfFar` moves a living peer to a new 200-500 m verified point when the player is more than 700 m away (15 s throttle, log `AI peer relocate`). Respawn distance also changed to 200-500 m (rings 220/320/420; the old 35 m near-player fallback is removed).
- Name/distance marker: network players are now created with an empty profile name (`SafeAddNetPlayer(netMgr, "", &np)`) and `WriteAiPeerFields` zeroes the 18-byte profile name before the character spawns, so no nameplate marker should be created. `HidePeerNameTag` still clears the name and now retries per new peer. Log: `AI remote net player: ready .. name=empty (read back ok)`. Visual check pending.
- Overlay hint: `(F9) Spawn far human` now triggers one missing ambient spawn; mod title is `AI Adventurers`, version 0.2.
- Version 0.9.24. Build OK, installed while game closed. Runtime test pending for all four changes.

## 0.9.25 (2026-12-22) - remove HUD marker, peer shot sound path, aggressive hunting

- User feedback after 0.9.24: the overhead white triangle and `(290yd)` distance marker is still shown over peers; peer shots make no sound; peers feel not smart or aggressive enough.
- Marker: an empty profile name removes only the name, not the coop distance marker. The HUD marker is drawn for remote players in `CNetworkPlayerManager` (`m_remotePlayers` +0x40, `m_playerCount` +0x60). New `HidePeerFromNetPlayerList` runs 2.5 s after `descApplied` + `netComp` + `peerComp` are ready, removes the peer's `CNetworkPlayer*` from that list (the objects stay allocated and the AI keeps driving them), decrements the count and verifies the pointer is gone. Log `AI peer marker: peer=.. removed from network player list count=X->Y written=ok gone=yes`. Runtime visual check pending.
- Shot sound: 0.9.24 called `0x140743210` (bullet spawn only), which skips `CBulletWeaponBase` vtable slot 44 (`0x14074cad0`, full fire path). Slot 44 runs the weapon's shot event/listener dispatch (attached effect/sound events) and then calls `0x140743210` for the bullet. `FirePeerWeapon` now calls slot 44 first via SEH `CallWeaponStartFireSafe`; if it returns 0 or raises it falls back to `0x140743210` so bullets still work. Log `AI peer fire: ... mode=full/raw/raw-after-exception fullRes=0/1/254`. Runtime sound check pending.
- Smarter/aggressive: machine scan range raised 170 m -> 480 m (`kPeerMachineScanRange`) so `RefreshPeerObjective` can pick a robot cluster or target 250-300 m away and walk to it (0.9.24 peers 1/3 only patrolled because nearest robots were 257-310 m and outside the 170 m scan). Target keep range 120 -> 170 m; robot visible range 160 -> 180 m; robot hearing 95 -> 130 m (loot stage 45 -> 60 m); player target range 110 -> 150 m and player hearing 30 -> 45 m; `CombatTick` target drop range 110 -> 160 m (`kPeerFireRange`) so visible robots at 110-160 m are not dropped.
- Player hunt objective: `RefreshPeerObjective` adds kind 5 `hunt_player` at the player position when the player is alive within 450 m (`kPeerHuntPlayerRange`) unless a robot group is more than 30 m closer. The goal follows the moving player every 3 s scan and is dropped above 520 m. Log `AI peer objective: ... goal=hunt_player source=player`. ObjectiveName and avoid checks updated.
- Version 0.9.25. Build and install while game closed; runtime test pending.

## 0.9.26 (2026-12-22) - more peers via sequential player-list reuse

- RE of the game player cap: `CNetworkPlayerManager` stores 4 inline pointers at +0x40..+0x60 (`m_remotePlayers[4]`), `m_playerCount` at +0x60, local player at +0x68. Steam `AddPlayer` (0x1409eb040) checks `count == 4`, returns null above that, and writes `players[count]`. The array is inline next to count/local, so it cannot be enlarged by a simple patch. Player spawn helper 0x140a07220 looks up the network player by peer id byte (+0x120) in the manager list, and the spawn function 0x140a00ca0 accepts any peer id <= 0xFD. So peer ids above 3 are valid as long as the network player is in the list during spawn.
- Workaround: each peer is removed from `CNetworkPlayerManager` after setup by 0.9.25 `HidePeerFromNetPlayerList`. The list then has free slots again (only local player remains), so the next peer can be created through the normal `AddPlayer` + `SpawnPlayer` path and reuse a list slot. Hidden peer objects stay alive and the AI keeps driving them. Spawns are already serialized (one pending spawn, 6 s gap, hide 2.5 s after components are ready). If a hide does not happen, `AddPlayer` fails at 4 players and the log shows `player list is full (4 players)`.
- Loader changes: `kMaxAiPeers` 3 -> 6, `kAmbientTargetPeers` 3 -> 6, `kLoadout` has 6 rows (peers 4-6 get other gun combinations), spawn message shows `%d` slots. All other peer arrays and loops use `kMaxAiPeers`. Peer guids stay unique (`kAiPeerGuid + peerId`).
- Version 0.9.26. Built and installed while game closed: `xinput9_1_0.dll` sha256 `fa653994fd4f015f95c952f9cd8bdb504fc4ccc06f61c783ee065661bbca76a4` (game root, loader dist, asset studio internal). Runtime test pending. Check the log for peer ids 4-6: `AI remote net player: created`, `AI peer marker: ... removed`, `AI peer registered: peer=4..6`.
- Open risk: unknown game systems with 4-player fixed arrays indexed by peer id. We found none in AddPlayer, FindPlayer (0x1409f3b80 loops over count), or SpawnPlayer; runtime test will show if peers 4-6 cause problems.

## 0.9.27 (2026-12-22) - peers stuck on trees and jump loop

- User report: ambient peers get stuck on trees and jump up and down.
- Log evidence from the 0.9.24 run: `AI peer jump: peer=N why=vault` repeats about every 2 s at the same position (peer 1 and 2 at fixed XZ, state=3 combat / walk). Root cause in `TryAutoJump`: the vertical check at the low-ray hit point often hits the terrain slope in front of a tree trunk (top below 0.80 m), so a tall tree is treated as a low vault obstacle. Also the mover's steering probe was `step + 0.4 m` (~0.43 m): at a wide tree trunk every angle of the 8-direction probe still hits the trunk, so the peer picks no move direction and stands still while vault jumping.
- Fixes:
  - `TryAutoJump` now requires a clear ray at 0.85 m height as well as 1.45 m (a tree or wall blocks the 0.85 m ray). The vertical ray must hit a real top surface 0.12-0.62 m above the feet (jump apex is about 0.64 m). Landing point at least 1.25 m ahead must have ground within -0.9/+0.62 m and open space at 0.45 m and 1.05 m for 0.8 m more. Tall obstacles set `lastJumpMs` and do not jump.
  - Vault anti-spam: after a `vault` jump, if the peer stays within 1.2 m of the jump start for 1.2 s, vault jumps are blocked for 5 s and the log shows `AI peer vault: ... no progress after jump ... block vault 5s`. `StartJump` now returns bool.
  - `FallbackMoveSweep` steering: first tries a wide probe of 1.1 m with 12 angles including almost-backward (±155°); if no wide direction is clear it tries the near probe with the same 12 angles. This lets a peer step sideways out from a tree trunk instead of standing still. Primer pass caches the steer direction for 500 ms as before.
  - Walk stuck detour: distance 4.5 -> 3.2 m; picks the side that passes the body-height ray probe (3.2 m), with the old random side as fallback.
  - New `AiPeer` fields `vaultBlockUntilMs`, `vaultStartMs`, `vaultStartX`, `vaultStartZ`, reset on peer re-register.
- Version 0.9.27, mod.json 0.5. Build OK (`ModDev/apps/gz-mod-loader/build/Release/xinput9_1_0.dll` and dist). Not installed yet: the game was running (`GenerationZero_F.exe` present) when install was tried. Runtime test pending.

## 0.9.28 (2026-12-22) - stealth, crouch cover, moving vantage points

- User request: peers must navigate the world and fight smartly: stealth, crouch behind cover, and move vantage points while fighting robots or the player.
- Stealth: when moving toward a hunt objective (kinds 2/3/5) and 8-55 m from it with no visible target, kAiWalk sets crouch input and walks at 1.15 m/s (no sprint). In kAiCombat, if the target is not visible and farther than 9 m, the peer closes distance (3.2 m/s >55 m, 1.6 m/s 25-55 m, 1.2 m/s <25 m), crouches when <=55 m and logs `AI peer stealth: ... mode=approach`. It still fires only when `HasLineOfSight` is true and aim is settled. Crouch uses the normal peer crouch input flag; it is visual/lower posture and lower speed, not a game stealth-stat change.
- Cover finder `FindCoverPoint`: now scans 8 directions x 2 rings (3.5 m and 7 m), skips spots within 1.2 m, requires threat distance 7-90 m, open body-height space at the spot (0.35-1.75 m), clear path at chest height, and a blocked chest-height ray to the threat. Picks spots at useful distance (12-45 m preferred). New helper `FindVantagePoint`: 8 directions x 2 rings (3.0 m, 6.0 m), path clear, open body space, clear eye-height line of sight to the threat, 8-70 m range, prefers higher ground; skips the previous cover spot. Both stop cleanly on the ray budget flag (`g_rayBudgetDenied`) so a denied ray never fakes a valid spot.
- Combat tactics: during kAiCombat, if hurt (<40% HP) or reloading, the peer runs to cover (mode 2) and crouches there for 2.5-7 s, leaving when reload is done and health is not low. Otherwise every 9-14 s (`nextVantageMs`) it moves to a new firing position: first `FindVantagePoint` (mode 1), else `FindCoverPoint` (mode 2). In kAiHide mode 1 it crouches at range (>18 m), stands close, aims and fires via `CombatTick` for 3.8-5.8 s, then returns to combat. New fields `hideArriveMs`, `hideMode`, `nextVantageMs`, `stealth`, `lastStealthLogMs`; logs `AI peer tactic: ... move=vantage/cover`, `AI peer hide: ... arrived/in ... mode`, `AI peer stealth`.
- Version 0.9.28, mod.json 0.6. Build OK (`build/Release/xinput9_1_0.dll` and dist). Not installed yet: `GenerationZero_F.exe` was running when install was tried. Runtime test pending.

## 0.9.29 (2026-12-22) - slower stealth, eye-height cover, cheap cover scan, hearing/suppression/miss reactions

- Stealth is a real speed drop: kAiWalk stealth speed 1.15 -> 0.85 m/s. Combat against an unseen target: >60 m 2.4 m/s (no sprint), 30-60 m 1.0 m/s crouched, <30 m 0.75 m/s crouched. Log `AI peer stealth: ... speed=...`.
- Cover validation at enemy eye height: `FindCoverPoint` builds enemy eye = threat + (player 1.65 m, robot 1.55 m) and checks the ray from crouched peer eye (cy+0.80 m) to that enemy eye hits cover (`frac < 0.95`). Cover ray endpoint is no longer threat chest.
- Cheap cover/vantage scanning: new `TacticRay` helper with per-tick `g_tacticRayBudget = 24` shared by all peers and a hard stop when the shared frame ray budget is <= 48 (keeps 48 rays for navigation/perception). Candidate directions are ordered starting toward the threat (offset 0, +-45, +-90, +-135, 180 deg). Each cover candidate uses 3 rays (ground, path, cover eye line); each vantage candidate uses 3 rays (ground, path, LOS). Body vertical checks were removed (path ray already rejects wall-blocked spots).
- Hearing reaction: `RefreshPeerTarget` already treats enemy robots within 130 m without LOS (60 m in loot stage) as heard targets. Player gunfire now extends the player hearing range from 45 m to 110 m for 1.5 s while the player fires (`g_playerShotSoundMs` timer from existing `g_aiPlayerFiring` left-mouse input flag). New target heard without sight sets reaction delay 350-600 ms and logs `AI peer hear: peer=N target=robot/player dist=... source=hearing/gunfire/close crouch=1`. Heard targets make the peer close in crouched and slowly (above).
- Taking fire: `UpdatePeerVitals` tracks damage in a 4 s window. 25+ damage inside 4 s sets `suppressedUntilMs = now + 4500` and `lastCoverScanMs = 0`, logs `AI peer under fire: ... dmg4s=... take cover`. In kAiCombat `underFire` counts as urgent -> `FindCoverPoint` (mode 2 crouch cover). Mode 2 cover is held while suppressed (`now >= suppressedUntilMs` needed to leave, still 10 s max). A firing vantage (mode 1) leaves after 400 ms if suppression starts.
- Miss streak: `FirePeerWeapon` records a 900 ms accuracy window (shots count, target HP before first shot). `UpdatePeerAccuracy` runs every AI tick. Target HP drop or death resets `missStreak`. A window with 3+ shots and no HP drop counts as a miss volley, logs `AI peer miss: ... shots=... no damage missStreak=...`. 2 miss volleys or 5+ shots in one window forces `nextVantageMs = 0`, `lastCoverScanMs = 0`, logs `AI peer tactic: ... miss streak after N shots, move position` and the combat cover block moves to a new vantage/cover. Accuracy fields reset on target clear/register/respawn.
- Version 0.9.29, mod.json 0.7. Build OK. Installed while game closed (game root, loader dist, asset studio internal): sha256 `55f77a7021f2e4eddeb7a5ec2ae5801202d20c2a7f5ccb523c747979fa626aed`. Runtime test pending.

## 0.9.30 (2026-12-22) - real damage hit confirm, real gunfire hearing, tactics review

- Miss detection now uses the game's real damage path: hooked `CAnimalHealth::ApplyDamage` (`0x1408CD2E0 + offset`, `AnimalDamageDetour`). Each call with damage > 0 pushes a 32-entry ring event (health object pointer + time + sequence). Hook is installed lazily in `AiOnFrame` (`MH_CreateHook` / `MH_EnableHook`, once); log `AI accuracy: animal damage hook on (real hit confirm)` or `... hook failed (robot misses will not reposition)`. `AnimalDamageFn` return type fixed to `float` (real function returns damage in xmm0).
- `FirePeerWeapon` records the damage sequence before calling the real full weapon fire (`kSteamBulletWeaponFireFull = 0x14074CAD0`, vtable slot 44). A new accuracy window stores target animal pointer, organ health (`animal+0xE0+0x3C`) and damage sequence. `UpdatePeerAccuracy` confirms a hit when target char HP drops, the target animal health object gets a real `ApplyDamage` event after the window start, or organ health drops/is zero. If the damage hook is off, robot misses are not judged and do not force a reposition. Miss log adds `confirm=animal_hook/char_hp`; a hit after a miss streak logs `AI peer accuracy: ... hit after missStreak=... source=animal_damage/organ_hp/char_hp`.
- Real weapon sound hearing: hooked `CBulletWeaponBase::Fire` (`0x14074CAD0 + offset`, `WeaponFullFireDetour`). On each accepted shot, `RecordWeaponFireEvent` identifies the shooter from `weapon+0xB0` -> owner component (`+0x420` network player -> `+0x150` character) and records a 32-entry gunshot ring event (kind 1 player, 2 peer, 3 other/machine, position from shooter world matrix). Log `AI sound: weapon fire hook on (real gunfire hearing)` or `... hook failed (LMB fallback for player shots)`.
- `RefreshPeerTarget`: player gunfire hearing (110 m, 1.8 s event age) uses real player gunshot events when the hook is on; LMB flag `g_playerShotSoundMs` is fallback only. Robot candidates without LOS are now accepted only if a real non-player gunshot event (`kind 3`) occurred within 120 m of the peer and either came from that robot character or within 20 m of the robot, or the robot is within close hearing range (35 m, 30 m in loot stage). Silent robots at long range are no longer heard. Log robot source is `machine_gunfire` or `close`; player source is `gunfire` or `close`. Machine gunfire is captured only if machines use the hooked `CBulletWeaponBase::Fire` path; runtime pending.
- Tactics review fixes: tactic ray budget raised 24 -> 48 per tick (6 peers sharing 24 rays could not finish a 3-ray cover candidate scan); `FindCoverPoint` now skips the previous cover spot like `FindVantagePoint`; a miss streak while in vantage mode 1 ends the vantage early (`hideArriveMs = now - 6000`) instead of waiting up to 5.8 s; mode 2 cover still holds while suppressed; robot miss judgements are disabled when the real damage hook is unavailable.
- Version 0.9.30, mod.json 0.8. Build OK. Installed while game closed (game root, loader dist, asset studio internal): sha256 `87424085cf38d8902ba89e75c9d831eadcf3267516270301613db9552a86812b`. Runtime test pending.

## 0.9.31 (2026-12-22) - fallback until real player shot, hook/hit review fixes

- Player gunfire fallback: `g_playerShotEventSeen` is set only when `RecordWeaponFireEvent` records a real local-player shot (`kind 1`). Until then, `g_playerShotSoundMs` still updates from the left-mouse flag and player gunfire hearing uses it. After the first real player shot event, hearing uses real gunshot events only. Log `AI sound: real player shot event recorded (LMB fallback off)` once from the AI tick.
- Event ring buffers raised 32 -> 128 entries for both gunshot and damage events. With up to 6 peers plus the player firing, 32 entries could be overwritten before the 900 ms accuracy check or 1.8 s hearing window ended, causing false misses.
- Hook addresses now checked with exact prologue bytes before hooking: weapon full fire `48 8B C4 56 57 41 54 41 56 41 57 48 81 EC B0 00`, animal damage `48 83 EC 38 80 79 45 00 75 50 F3 0F 10 51 3C 0F`. A mismatch logs `... bytes mismatch` and leaves the hook off; the player fallback stays active.
- Hit detection review fixes: players under God Mode (invulnerable) or with unreadable HP are not judged for misses, so hits blocked by invulnerability do not force reposition; robots with no animal health object are not judged; a target change clears the old miss streak; the miss check still uses the real damage hook and skips robot miss judgement when the hook is off.
- Version 0.9.31, mod.json 0.9. Build OK. Not installed yet: the game was running during install check; game root still has 0.9.30 (`87424085...`). Runtime test pending.

## 0.9.32 (2026-12-22) - audible far-distance peer gunshots

- 0.9.31 and 0.9.32 are now installed together while the game was closed (game root and Asset Studio dist). Game root sha256 `0030ef7268b84b39df21b37db84fa1e288d310c5102238f5f9ba9040ec15e7a2`.
- Peer shots already call the real full `CBulletWeaponBase::Fire` path, but the game 3D gunshot attenuation is short. New `PlayPeerDistantShot` plays the real game rifle shot FMOD Studio event through the game's own FMOD Studio system (`[0x142AB30E8 + offset]` sound manager, FMOD Studio system at `+0x20`) when the peer is 45-700 m from the player. Volume is distance scaled: 0.85 at 45 m, about 0.65 at 200 m, about 0.26 at 500 m, minimum 0.05 near 700 m. Near shots (<45 m) use only the game's own shot sound. Global rate limit 65 ms between added shots; no fake or synthesized audio.
- Event selection: first tries the weapon Fire attached-effect sound GUID from the hunting rifle entity dump (`{65667777-535b-4695-8383-383171d2b4c8}`). If the GUID fails or its path is not gunfire, scans loaded FMOD banks once for the best gunfire event path. Logs once: `AI sound: distant shot event source=weapon guid path=...` or `AI sound: distant shot event source=bank path=...`; failure logs `AI sound: distant shot event not found (...)` or `distant shot off (...)`.
- Playback sets the event instance 3D attributes at the player position (plus 1.5 m up) so the event's own 3D attenuation is near zero, then applies the distance volume and starts/releases the instance. FMOD C API functions are resolved with `GetProcAddress` from the loaded `fmod_studio_F.dll`; all playback calls are SEH protected. Repeated play failures re-resolve the event.
- Logs to check at runtime: once `AI sound: distant shot event source=...`, then first 3 and every 25th `AI sound: distant shot peer=N dist=... vol=... count=... event=...`. Version 0.9.32, mod.json 1.0. Build exit 0. Runtime sound test pending (game was closed; not yet launched).

## 0.9.33 (2026-12-22) - combat movement: circle, strafe, cover duck, sprint

- User request: peers must never stand still while shooting; strafe a lot; crouch behind cover between shots; always try to circle the player while firing; sprint from time to time.
- `CombatTick` movement rewritten for visible/combat targets. The peer now always has a tangent vector around the target (orbit) plus a radial correction toward the preferred range: about 26 m with the long gun, 17 m with the assault rifle, 11 m with the sidearm against the player; 30/20/14 m against robots. The tangent weight is 1.0 within 55 m (0.5 when closing from farther) so it keeps circling at all firing ranges and never sets speed to zero.
- Strafe direction flips every 0.9-1.7 s. Normal combat speed is 2.4 m/s (4.0 m/s when closing from over 55 m). New periodic sprint burst: 1.1-1.8 s at 4.5 m/s, then 3.5-7 s of normal strafing before the next burst. First sprint starts 2.6-5.0 s after combat begins.
- Between-shot cover duck: new `hideMode 3` ("duck"). When a burst ends (`burstLeft <= 0`) and the duck cooldown has passed, `FindCoverPoint` picks cover 3.5-7 m away; the peer sprints there (4.4 m/s), crouches behind cover for about 1.1-1.6 s (up to 2.2 s while reloading or low health), then returns directly to `kAiCombat` instead of idling. Duck cooldown after leaving cover is 2.2-4.2 s. Urgent cover (`hideMode 2`) still waits for reload/health; the old vantage timer runs every 9-14 s.
- Firing vantage (`hideMode 1`) no longer zeros speed or forces crouch: `CombatTick` runs there and the peer circles/strafes while firing. Fallback movement now also runs for vantage mode.
- Logs: `AI peer move: peer=N tactic=circle dist=... pref=... speed=... sprint=... crouch=... strafe=left/right` every 2.5 s per peer; `AI peer hide: ... arrived mode=duck/cover/vantage` and `... in duck/cover/vantage crouch=...`; `AI peer tactic: peer=N move=duck ...`. Version 0.9.33, mod.json 1.1. Build exit 0. Installed while game closed (game root sha256 `434fa5abbcfa4c8f1f410a456b1dbafaf30dbeeb6d554aefa3c9392257a80134`). Runtime test pending.

## 0.9.34 (2026-12-22) - shot direction and robot hostility

- User report: peers shoot in the opposite direction of the target; robots do not see peers as enemies.
- Faction: `CCharacter::SetFaction` is `0x140626930`: `if (m_originalFaction == -1) m_originalFaction = new; m_faction = new`. So `char+0x39F8` = `m_faction` and `char+0x8A8` = `m_originalFaction`; the old code wrote the right fields. The problem was the value: FNIX (2) is friendly to FNIX machines (the factions table row FNIX has FNIX = 0). New peer faction is `None` (-1). From `settings/factions.bin`: the None row is hostile (1) to Player, FNIX, Soviet, Resistance, Civilian, Neutral and Animal, and Player, FNIX and Soviet rows are hostile to None. So the player, companion machines and all FNIX/Soviet robots now see the peer as enemy. `EnsurePeerFaction` writes `m_faction = -1` and keeps `m_originalFaction = -1`, and logs `AI peer faction: peer=N faction=-1 original=-1 invuln=0 (None faction: hostile to player and all robots)`. `AI peer perceive` still logs `faction=<m_faction> playerFaction=<local m_faction>`.
- Shot direction: `CBulletWeaponBase` fire direction for a non-local weapon owner (`0x14077c070`, called from `0x140724c00` = vt[0x1a8], used by raw fire `0x140743210`) uses the network component aim ray when `comp+0x1C != localPeerId` and `comp+0x2F0 != 0`: `origin = comp+0x2B0` (vec3), `aim point = comp+0x2BC` (vec3), `dir = normalize(aimPoint - origin)`; `comp+0x2CC` (float) is the spread scalar passed to `0x14076a8b0`; `0x14077c070` also copies `comp+0x2C8 -> weapon+0x320`, `+0x2D0 -> +0x6E8`, `+0x2D4 -> +0x2E4`, `+0x2D8 -> +0x224`, `+0x2E4 vec3 -> +0x350`. Our peer netComp never set these fields (`comp+0x2F0` stayed 0), so the fire path used the local-player fallback data and the shot went the wrong way.
- New `WritePeerNetAimData(a, weapon)` writes every tick from `WriteStateToNetworkComponent` and again in `FirePeerWeapon` right before the fire call: `comp+0x2B0` = peer eye (`pos + 1.45 m`), `comp+0x2BC` = eye + 60 m along the peer's own aim yaw/pitch (body yaw when not in combat), `comp+0x2F0 = 1`, `comp+0x2CC` = `0x1407788d0(weapon)` spread getter (same call the game makes for local owners, SEH wrapped), `comp+0x2DC/0x2E0 = 0`, and mirrors the weapon's own `+0x320/+0x6E8/+0x2E4/+0x224/+0x350` into `comp+0x2C8/2D0/2D4/2D8/2E4` so the copy-back changes nothing else.
- New log on the first 10 shots per peer: `AI peer aimray: peer=N origin=(...) dir=(...) point=(...) yaw=... pitch=... valid=1`. Check that `dir` points from the peer to the target and that `AI peer perceive` shows `faction=-1` and `target=robot`.
- Version 0.9.34, mod.json 1.1. Build exit 0. Installed while game closed (game root and Asset Studio dist sha256 `8071436221dc9bd1df7f89f3c3dfc365bf0456257b3a6b603c87385cd7527bff`). Runtime test pending.

## 0.9.35 (2026-12-22) - real weapon damage on peers, aim line, base-body clothing

- User report: peers take fake damage that is the same for every weapon and can happen on the trigger with no ammo; peer bullets still leave the visual aim at an angle and hit the ground; peers need randomized clothing on the base body.
- Real peer damage (`ApplyPlayerShotHit` removed): the old left-mouse timer with fixed 24-32 damage and `g_aiPlayerFiring` calling is gone. Peer damage now runs only from real `CBulletWeaponBase::Fire` events of the local player (`WeaponFullFireDetour`, `kind 1`), one hit test per real fire event (`PlayerShotHitCheck`), so a trigger pull with no ammo or a dry weapon never causes damage.
- Weapon damage source: `WeaponFullFireDetour` records the damage-event sequence before the game fire call and `RecordWeaponFireEvent` reads any `CAnimalHealth::ApplyDamage` event that happened inside that fire (or a real damage event up to 700 ms after the player shot while no AI peer shot is closer in time). That amount is the game's real damage of the fired weapon on a robot. It is cached per player weapon item (`WeaponDamageCache`, 8 entries). A peer hit uses the shot's damage (`src=shot`) or the cached real damage for the same weapon (`src=weapon`); if the bullet hit only the peer and no robot damage was seen, a pending hit waits up to 450 ms for the real value (`src=weapon_cached`), then falls back to 10 with `src=fallback` only when that weapon has no real damage record yet. Damage still applies to the peer through the game health setter `CDamageable::SetHealth`; log `AI peer hit: peer=N source=weapon dmg=D src=... hp=X->Y dist=... weapon=... game=ok`.
- Aim line fix: `WritePeerNetAimData` now writes `comp+0x2CC = 0` (no extra random spread cone on top of peer aim error), and writes `comp+0x2E4` and `weapon+0x350` = the peer aim point (60 m along aim yaw/pitch). `0x14077c070` replaces the aim point with `weapon+0x350` when that point is closer to the ray origin than `aimPoint`; the old code mirrored the stale weapon value, which pulled the bullet off the aim line and into the ground. `AI peer fire` log now adds `spread=`, `w350=` and `w340=` for runtime check.
- Clothing on the base body: catalog scan now also stores the runtime category hash for each clothing type 1..7 (jacket, shirt, pants, shoes, gloves, glasses, headwear) and logs `typeCats=...`. `RandomizePeerClothes` replaces existing outer clothing (same type), then adds one random catalog item for every clothing type that is missing from the copied base-body description (the base body has only one outer item). Base type-0 items are still kept unchanged. Log adds `new=N addedTypes=N` and `addT<t>:<id>` entries.
- Version 0.9.35. Build exit 0. Runtime test pending.

- Installed while game closed (game root and Asset Studio dist). Game root sha256 `9aa2fb15553d7d37c155df7535870991c4d2b7f7576ed41ab846a0a77620c9e8`. Runtime test pending.

## 0.9.36 (2026-12-22) - peer damage from player shots, robot lookup for hidden peers, peer aim ray

- User report: peers take no damage at all and draw no aggro from robots.
- Local player shot detection: `RecordWeaponFireEvent` now matches the weapon item against the local character equipment slots (`localChar + 0x2C98 + i*0x58`, i=0..7) and against the AI peer weapon slots (`weaponItem[]`). The old owner chain (`weapon+0xB0` -> comp+0x420 -> netPlayer+0x150 -> char) is still the fallback. The runtime log of 0.9.35 had no `AI sound: real player shot event recorded` line, so kind 1 was never recorded and `PlayerShotHitCheck` never ran. Logs `AI shot: local player weapon matched by equipment slot (kind 1)` once, and a throttled `AI shot: other shooter (kind 3) ...` / `AI shot: event skipped, no shooter position ...` line.
- Peer damage: `ProcessPendingPeerHit` waits 250 ms for bullet travel before the manual apply; the pending hit stores the peer HP at shot time and, if the game already applied damage from that shot, applies only the remaining part of the real weapon damage (or skips with log `AI peer hit: peer=N game applied D damage from this shot, manual apply skipped`). The 30 s expiry of cached real weapon damage is removed. Manual apply still uses `CDamageable::SetHealth` with the real weapon damage (from the shot damage event or the cached real robot damage of the same weapon; `src=fallback` dmg 10 only when that weapon has no real damage record yet).
- Robot lookup for hidden peers: new MinHook detour on `CNetworkPlayerManager::FindPlayer` (`0x1409F3B80`, prologue bytes checked). When the original returns null, the detour returns the `netPlayer` of the active AI peer with that peer id. This lets robot AI sense and damage attacker lookup resolve a peer that is not in the 4-slot network player list (list removal still hides the HUD marker). Logs `AI peer lookup: FindPlayer hook on` and throttled `AI peer lookup: peer=N resolved from peer table`.
- Peer aim ray: new MinHook detour on `0x14072E060` (weapon controlled by local player). `0x14077C070` uses the remote aim ray (`comp+0x2B0` -> `comp+0x2BC`) only when this returns false; for peer weapons it returned true, so the fire direction was taken from the weapon object aim vector (not the peer aim). The detour returns 0 for AI peer weapons (matched by `weaponItem[]`) and calls the original for all other weapons. Logs `AI peer aim: peer weapon local control hook on` and `AI peer aim: remote aim ray forced for peer weapon=...`.
- Version 0.9.36. Build exit 0. Installed while game closed (game root, Asset Studio dist): sha256 `e93070f550e374a71d277e7d15ca2617f9542f3d1dab19818de34335880b79f7`. Runtime test pending.

## 0.9.37 (2026-12-22) - peer weapon roles by target type and range

- User request: peers use different weapons by range (sniper far, SMG/shotgun/handgun near, LMG and rifles mid), rockets and LMGs on big robots, other weapons on small robots, and anything suitable on the player but never rockets.
- Weapon list (`g_weaponTags`) expanded from 4 to 17 real spawn tags from `settings/spawn_defs/spawn_player_weapon_defs.bin`: hunting rifle, assault 5.56, assault soviet, handgun soviet, sniper 50, sniper PSG90, sniper soviet, SMG soviet, SMG 9mm, SMG nato, shotgun pump 12ga, shotgun semi 12ga, LMG soviet, LMG 5.56, LMG 762, launcher soviet 01 (rocket launcher), launcher 01 (Carl Gustaf recoilless). All are `CBulletWeaponBase` weapon entities (checked in the unpacked `.epe` files).
- 5 weapon slots per peer (`kPeerWeaponSlots` 3 -> 5): 0 sniper, 1 rifle, 2 close weapon, 3 LMG, 4 rocket launcher. `kLoadout` gives each peer a different 5-weapon set (e.g. peer 1: sniper 50, assault 5.56, SMG soviet, LMG 5.56, rocket; peer 2: PSG90, assault soviet, shotgun pump, LMG soviet, Carl Gustaf; etc.). Client ammo defaults per slot (5/20, 20/100, 12/60, 60/240, 1/6), reset on peer register; weapon arrays reset on register; `SyncWeaponFields` only saves ammo when the peer already holds an equipped weapon; `SyncWeaponFields` and all slot bounds use `kPeerWeaponSlots`.
- New `WeaponTagKind` / `WeaponKindName`: sniper, rifle, close (submachine gun, shotgun, handgun), lmg, rocket. New `ChoosePeerWeaponSlot(a, dist)` uses `a.targetKind` and new `a.targetMaxHp` (read from target `char+0x210` when a robot target is set; 0 for the player). Player: sniper >= 60 m, rifle/LMG 22-60 m, close < 22 m; rocket is not in the list. Big robot (`targetMaxHp >= 1000`): rocket >= 18 m then LMG, close range LMG first then rocket, other weapons only as fallback. Small robot: sniper >= 65 m, rifle/LMG 22-65 m, close < 22 m, rocket only as last fallback. First slot of the wanted kind with ammo wins, then the same without ammo, then any ready slot with ammo, then any ready slot.
- `TryEquipPeerWeapon` and `CombatTick` use the new selector; fallback also checks all ready assigned slots. Selection log: `AI peer weapon pick: peer=N target=robot/player big=0/1 dist=... hp=... slot=... kind=... tag=...` (one line per change).
- `FirePeerWeapon` uses per-kind burst and gap: sniper 1 shot / 1500 ms, rocket 1 shot / 2400 ms, LMG 8 shots / 110 ms, shotgun 1 shot / 900 ms, handgun 2 / 320 ms, SMG 4 / 110 ms, hunting rifle 2 / 750 ms, assault rifle 3 / 170 ms. Hard guards: rocket never fires at the player (`targetKind == 2`), and no rocket at less than 18 m (own blast).
- Version 0.9.37. Build exit 0. Installed while game closed (game root, Asset Studio dist): sha256 `7fe0e5297e03802af60639a91361dc772bbcf518707d1d6ed54c00a4406a42c4`. Runtime test pending.

## 0.9.38 (2026-12-22) - breadcrumb trail for building navigation

- User request: improve peer navigation in buildings with a breadcrumb system that is not CPU heavy.
- Player breadcrumb trail: `UpdateBreadcrumbs` runs once per AI tick in `AiTickPeers` and adds the local player position to a global ring of 256 points (`g_breadcrumbs`, about 4 KB) when the player moved 1.5 m or more from the last point. A jump of more than 60 m (teleport, respawn, fast travel) resets the trail. Trail is also reset on local player change and in `AiInit`. Cost is O(1) per tick.
- Trail route: `TryBreadcrumbRoute(a, goal, now)` runs at the start of `BuildGoalStep` before the local 17x17 m nav grid. It scans the ring (256 points, no rays) for the trail point nearest the peer (within 22 m, same floor +-3.5 m) with a clear chest-height line (at most 8 LOS rays, uses the shared per-tick ray budget), and the trail point nearest the goal (within 9 m, same floor +-4 m). If the trail joins them with 2 or more crumbs, the peer copies up to 40 crumbs (join to exit, in either time direction) into `a.path` and walks them through the normal walk state. `BuildGoalStep` returns that path instead of running the grid A*, which also saves rays. Log: `AI peer nav: peer=N breadcrumb route join=(...) exit=(...) crumb=J->E dir=S steps=K trail=T goal=(...)` (throttled 2.5 s per peer). If the trail does not pass the goal, the old nav is unchanged.
- Walking state: the 14 s walk timeout no longer ends a walk while the peer is still following a crumb path (`followingCrumbPath`), so a long indoor route is not cut off.
- Limitation: the trail follows only where the local player walks; a building the player never enters has no breadcrumbs, and the trail only works while it is within the 256-point ring (about 380 m of player travel). Pathing is still ray/physics based, so closed doors can still block a peer.
- Version 0.9.38. Build exit 0. Installed while game closed (game root, Asset Studio dist): sha256 `e83edc55db947db11e041e9b9a91e32cd67b28f362f435e93baeb3501c25e1ca`. Runtime test pending.

## 0.9.39 (2026-12-22) - barrel-origin shots, slight variance, peer damage

- 0.9.38 runtime log findings: peer took 19 player hits but all were `src=fallback dmg=10` and the peer used a medkit at once when HP fell under 40% (e.g. hp 30 -> 100), so damage was not visible. All 70 robot shot windows missed (moving targets, no lead). No player-weapon robot damage was cached, so fallback was used.
- Barrel shots: `WritePeerNetAimData` now writes the remote aim ray origin as the muzzle point, not the eye: peer feet + 1.38 m (1.02 m crouched), 0.14 m right, 0.50 m forward along the aim direction. The aim point is 60 m along a straight line from the muzzle to the target chest, so `0x14077c070` gives a straight bullet path from the barrel. A small smoothed target-velocity lead (bullet about 600 m/s, 0.85 factor, max 0.25 s) aims at moving targets.
- Slight variance per shot: on each real fire call (`WritePeerNetAimData(a, weapon)`), a random yaw/pitch offset is added to the muzzle-to-target direction (sigma in radians: sniper 0.0015, rocket 0.003, rifle 0.0045, LMG 0.006, SMG/handgun 0.007, shotgun 0.012; pitch scaled 0.7). State writes between shots use zero variance. `AI peer aimray` now logs the muzzle origin, shot direction, and the variance.
- Peer damage: `PushDamageEvent` now caches real player weapon damage on robot hits up to 2500 ms after the player shot (was 700 ms). Fallback damage when no real value is known is 25 (was 10). Medkit heal now needs HP under 30% and 7 s without taking damage (was under 40% instantly), so a peer under fire can go down. `lastHurtMs` is set on each manual hit.
- Version 0.9.39. Build exit 0. Installed while game closed (game root, Asset Studio dist): sha256 `55a85ac6832e219b36df54e73d936b8defbf02d083f115560bfd6ced027ff628`. Runtime test pending.

## 0.9.40 (2026-12-22) - gun-based peer damage, combat fixes, player target fix

- Important: the last runtime log (10:56-11:18, lines 44785+) is still 0.9.38. The game root DLL had sha256 `e83edc55...` (0.9.38) at that time, so 0.9.39 was not tested in game.
- User report: peers must take more damage from all guns (longest 6 shots, shortest 1 shot), still get stuck circling and jumping in place, and none shot at the player.
- Peer damage from player guns: new generated `gz_weapon_catalog.hpp` (169 real weapon item ids from `global/equipment/*_equipment.blo`, property `0x7D3A868C`, with weapon kind). On the first hit from a player weapon item, `IdentifyPlayerWeaponKind` collects the local player's carried weapon item ids from the three inventory lists (`localComp + 0x5E8/0x610/0x638`, read-only) and looks for one of those ids in the weapon's local equipment slot record (`localChar+0x2C98+i*0x58`, 0x58 bytes) and in the first 0x800 bytes of the weapon item object. Log `AI shot: player weapon id=XXXXXXXX tag=... kind=... src=slot/item/none`. Damage by kind for 100 HP peers: sniper 100 (1 shot), rocket 100 (1), shotgun 100 at <=14 m else 50 (1-2), hunting 50 (2), assault 34 (3), LMG 25 (4), SMG 20 (5), handgun 17 (6), other 25 (4). Fallback when the id is not found: cached real robot damage clamped 17-100, then the smoothed gap between player shots (<=95 ms 20, <=170 ms 34, <=450 ms 17, <=1000 ms 50, slower 100), else 34. `ApplyPeerWeaponDamage` clamps every manual hit to 17-100. `PlayerShotHitCheck` applies this value right away (the old pending-hit wait is no longer used). Log lines: `AI shot: player weapon ...`, `AI peer hit: ... dmg=...`.
- Empty-gun deadlock that stopped player fire: in `CombatTick`, when the equipped gun had 0 magazine and 0 reserve, the ammo block did `return` before the aim and fire code, so the peer circled with an empty gun and never aimed or fired (0.9.38 log: peer 4 target=player, `mag=0/5 ammo=0`, `move: tactic=circle` but no `aim` or `fire` lines). The block now sets `weaponEquipped=false`, loads the alternate slot with ammo, presses the slot key and lets `TryEquipPeerWeapon` select the real gun.
- Player target retention: `RefreshPeerTarget` cleared the player target after 1.2 s without line of sight even inside hearing range, so reaction time and aim settling reset on each re-sight and the peer rarely fired at the player. The player target now stays while the player is within the hearing range (130 m, 60 m in loot stage); only line of sight (and so `targetVisible`) is cleared.
- Jumping in place: removed the combat hop (`why=combat hop` appeared hundreds of times) and disabled auto-jump/vault in combat and hide states. A vault that makes no progress is now blocked for 20 s around that spot (was 5 s, which repeated the same jump every few seconds).
- Stuck circling: combat strafe flip is now 2.2-4.0 s (was 0.9-1.7 s) with less tangent weight (0.8, 0.4 at >55 m) and more radial weight (0.7). New combat stuck check every 1.6 s: if the peer stays within about 1.1 m while it wants to move, it builds a nav/breadcrumb path to a new flank point around the target and follows it for up to 2.8 s, flips strafe direction, and logs `AI peer stuck: peer=N combat circle break at (...) wp=(...)`.
- Version 0.9.40. Build exit 0. Installed while game closed (game root, Asset Studio dist): sha256 `4769fbb8dbbeb31b855fbe1e59f207883c97dc3fe37f53f262ed2e9eb3fff126`. Runtime test pending.

## 0.9.41 (2026-12-22) - active-zone robot fights, death weapon drop, barrel LOS check

- User report after 0.9.40: peers/robots only fight when the player comes within range; peers should drop a random weapon on death; peers shoot into objects and at the ground when aiming; every few shots they must check barrel line of sight, in a memory-light way.
- Probe of the 0.9.40 run log: 145 fires, all `mode=raw`, 0 damage events; peers closed to 12-18 m from `hp=580` robots and fired rockets/rifles with no effect; robots stayed passive until the player came close (the game streams and runs machine AI only in a zone around the local player; the reserve-world animals peers scanned are dormant).
- Active-zone fights: new `kPeerActiveZone = 170.0f`. `PeerRobotTargetActive` accepts a robot only when it is within 170 m of the local player; `RefreshPeerTarget` and `RefreshPeerObjective` (cluster and nearest enemy loops) skip robots outside that zone, and a current robot target is cleared when it leaves the zone. Ambient spawn distance changed from 200-500 m to 60-140 m, respawn from 60-150 m (fallback rings 80/120/160 m), and `RelocatePeerIfFar` threshold from 700 m to 500 m, so peers operate in the loaded machine-AI area around the player and fight robots there without the player walking to the robots. Peers still hunt the player within 450 m and patrol their own area.
- Death drop: `DropPeerWeapon` picks a random tag from the 17 `g_weaponTags` with the peer rng, resolves it with the game spawn system (`ParseTags`/`GetRes` -> `spawnId = def[2]`) and calls `CSpawnSystem::Spawn` at the death point (y + 0.7 m). Request stored in `AiPeer::dropReq` (`peer=null`, `slot=-1`, `peerId`, `tagIndex`; no allocation); `OnWeaponSpawnCb` logs `AI peer drop: peer=N tag=... obj=... class=... spawned=yes` and does not bind the item to a peer. Called once in `UpdatePeerVitals` on the `hp <= 0` death transition before `deadUntilMs` is set.
- Barrel LOS check: new `PeerBarrelHasLos` casts one `PhysRaycast` from the muzzle point used by `WritePeerNetAimData` (feet +1.38 m / 1.02 m crouched, right 0.14 m, forward 0.50 m along `aimYaw`) to the target chest (robot +0.95 m, player +1.15 m), ignoring the peer body; blocked when a hit lands before fraction 0.90. In `FirePeerWeapon` the check runs on every 3rd shot attempt and at least 250 ms apart (max about 4 rays per second per peer; `AiPeer::barrelLosMs`, `barrelShotsSinceCheck`, `lastAimBlockLogMs` fixed fields only). Blocked: no shot, `burstLeft/lastBurstMs` reset, `nextVantageMs=0`, `lastCoverScanMs=0`, strafe flipped, throttled log `AI peer aimblock: peer=N target=... frac=... dist=... blocked=barrel reposition=1`. Counters reset on peer register/respawn.
- Version 0.9.41. Build exit 0. Installed while game closed (game root, Asset Studio dist): sha256 `65de59220b3823d7a79de36d3a635e4faaab894d89bd7bf9f278ac57e7391fc5`. Runtime test pending.

## 0.9.42 (2026-12-22) - self-preservation, cover healing, loot containers

- User request: peers must be more strategic; find cover and heal when shot at or low health; strong self-preservation; examine loot containers within range.
- Hit reaction: `UpdatePeerVitals` sets `seekCoverUntilMs = now + 3000`, clears `lastCoverScanMs` and `nextVantageMs` on every HP drop, so the next combat tick runs a cover scan at once. Under-fire threshold lowered from 25 to 15 damage in 4 s, hold raised 4.5 -> 5.0 s. Combat `underFire` now checks `suppressedUntilMs || seekCoverUntilMs`.
- Healing: medkit now used under 50% HP (was 30%), 2.5 s cooldown (was 3 s); allowed after 6 s without damage, or after only 1.5 s when crouched in cover (`inCover && crouched && hideArriveMs != 0` and 0.8 s settled). Log `AI peer heal: peer=N medkit=1 hp=.../... medkits=... in_cover=0/1`. Cover hold (mode 2) extends to 9 s while low; duck wait 2.6 s while low or reloading; low threshold 40% -> 45%.
- Self preservation spacing: in `CombatTick` the preferred fighting distance gets +8 m under 45% HP and +6 m while under fire (`suppressedUntilMs`/`seekCoverUntilMs`), so the peer backs off instead of standing close.
- Loot containers: new `CLootCrate` primary vtable constant `kSteamLootCrateVt = 0x141C26F18` (object matrix +0xD0, position at +0x100). `FindLootCrateNear` walks the same world network object list used for control points (`world+0x470`, vt+0x260 accessor), filters objects by vtable, skips crates examined in the last 240 s (fixed 32-entry ring `g_crateSeen[]`, no heap) and returns the nearest unexamined crate within 45 m of the peer (`kPeerCrateScanRange`). Log throttled 5 s: `AI peer containers: objects=... crates=... picked=(x, z) dist=...`.
- Container objective: new objective kind 6 `examine_container` (source `container`, `a.objectiveCrate` pointer). Order in `RefreshPeerObjective`: robot clusters/nearest robot first, then nearby crate (beats control-point POI), then kill site, then player hunt (player hunt skipped while a crate is the goal). New state `kAiExamine = 5`: walk to the crate (`kAiWalk`), at <=2.5 m crouch, face it and search for 2.6 s, then add 15-30 ammo, 50% chance +1 medkit, `containersExamined++`, mark the crate examined, clear the goal and log `AI peer container: peer=N examined=(x, z) containers=N ammo+N medkits=N took_medkit=0/1`. The peer cancels the search and clears the goal if another peer examines the same crate first. Enemy contact still switches to combat and interrupts the search. Fixed fields added to `AiPeer`: `objectiveCrate`, `containersExamined`, `seekCoverUntilMs`; reset on peer register/respawn.
- Version 0.9.42. Build exit 0. Installed while game closed (game root, Asset Studio dist): sha256 `20387a6f9fa0f2130c5fa277646783233fcb8d2851baf6ee2aaf6a607706312b`. Runtime test pending.

## 0.9.43 (2026-12-22) - far spawns, close-range hits, strafe/anim input, drops, audio range and reverb

- User request after the 0.9.42 run: peers must almost always hit at very close range; spawn 300-1000 m away (not 60-140 m); strafing must animate and movement must use the player-style local move input; find why downed/respawn weapon drops are not visible; robots must aggro without the player nearby; far gunshots must be audible over 1000 m and louder at distance, with reverb above a distance.
- Spawn/respawn/relocate range: `kAmbientSpawnMinDist`/`kAmbientSpawnMaxDist` 60/140 -> 300/1000 m. `PickRespawnPoint` random ring 300-1000 m (160 attempts) with fallback rings 400/650/850/1000 m x 24 angles; `RelocatePeerIfFar` threshold 500 -> 1200 m. Log texts updated.
- Robot aggro range: `kPeerActiveZone` 170 -> 1300 m, so peers 300-1000 m from the player can target machines within their 180 m perception and 480 m objective scan around themselves instead of waiting for the player to come close.
- Close-range hits: `PeerBarrelHasLos` now treats a ray hit on the target body near the chest (within 0.75 m player / 1.20 m robot) as clear, so close targets no longer fail the 0.90 fraction test. New `ResolvePeerShotHit` runs after every accepted peer shot: the shot line (with the existing per-shot aim variance) must pass within 0.55 m of the player chest or 1.05 m of the robot chest and no physics blocker before the target; damage uses `PeerShotDamageForHit` (sniper/rocket 100, LMG 25, shotgun 55/85, handgun 20, SMG 22, rifle 34) through `ApplyShotDamage` (player `SafeSetCharHealth`, robot `CAnimalHealth::ApplyDamage`). God Mode blocks player damage and logs `result=blocked_god`. Log `AI peer shot: peer=N target=... dist=... dmg=... hp=...->... result=... perp=...`. Player target point refreshes every tick. `ApplyPeerWeaponDamage` now sets `seekCoverUntilMs = now + 3000`, clears cover scan/vantage and sets `suppressedUntilMs = now + 5000` after 15 damage in the window, so player-caused hits trigger the 0.9.42 hit reaction.
- Movement/animation: pfx wanted velocity (`CPfxCharacterInstance+0x4C`) and jump input bytes are now written in fallback mode too (before 0.9.43 only proxy mode), so the physics/animation instance always gets the world velocity of the peer while it walks/strafes. `SyncPeerInputFromState` already derives `moveForward`/`moveRight` from body yaw; strafe velocity is tangent to a body yaw that turns to the aim direction, as with a player aiming and pressing A/D.
- Weapon drop diagnosis: drop position is snapped to ground +0.35 m (was peer +0.7 m); drop log adds `ctrlClass`; new 8-slot ring of delayed checks logs `AI peer drop check: peer=N age=2000/8000 obj=... alive=... vtMatch=...` to show if the spawned `CBulletWeaponBase` entity survives or is removed by the game. Extra fire diagnostic `AI peer fire diag: ... w180=... w190=... w198=...` logs the fields used by the full fire path (`0x14074CAD0`) to find why it still returns 0.
- Audio: `kDistantShotMaxDist` 700 -> 1400 m; new falloff `vol = 0.85 * (1 - 0.86 * t^0.75)` for d > 60 m (about 0.80 at 100 m, 0.65 at 300 m, 0.48 at 600 m, 0.29 at 1000 m, minimum 0.10). Reverb starts at 250 m: `FMOD_Studio_EventInstance_SetReverbLevel(inst, 0, wet)` and index 1, wet 0.35 at 250 m rising to 0.90 at 1150 m; one-time `AI sound: shot params count=... names=... reverbParam=...` scan also sets a reverb/wet/room event parameter when present. Log adds `reverb=... revRes=...`.
- Version 0.9.43. Build exit 0. Installed while game closed (game root, Asset Studio dist): sha256 `aa82643db20e2a6c125c21f2a19a63e5ad255f827affaea81862c44e007c0fd7`. Runtime test pending.

## 0.9.44 (2026-12-22) - crash fix: no weapon assign with null controller

- User report: the game crashes after 0.9.43. Log check of the two playable 0.9.43 runs (13:49 and 13:57): both logs end at the exact line `AI peer inventory: peer=N action=click_assign slot=0 ... ctrl=0000000000000000 ... assigned`. All working 0.9.42 assigns had a valid non-null `ctrl`. In the two crashed runs the spawn controller pointer failed the validity check in `PeerInventoryAssignWeapon`, was set to null, and the game assign function was still called with `sp = {item, null}`. No `AI peer equip` line followed.
- Fix: `PeerInventoryAssignWeapon` now returns false and logs `AI peer inventory: ... click_assign hold slot=N ctrl=... cvt=... refs=... (wait for controller)` when the controller pointer is null or not ready. It never passes a null controller to `g_aiAssignEquipSlot`. `weaponCtrl` is kept so the next 800 ms retry can assign when the controller becomes valid.
- Also reverted the 0.9.43 change that wrote `pfx+0x4C` wanted velocity in fallback mode. Only proxy mode writes it again, as in 0.9.42. The pfx write was not the crash point in the logs, but it is not needed for the crash fix.
- Version 0.9.44. Build exit 0. Installed while game closed (game root, Asset Studio dist): sha256 `63cefce8bd2fce7b6f28f0ab9f3ac561f85ba19035b8e86bfa2de58cb69d5067`. Runtime test pending.

## 0.9.45 (2026-12-22) - strict line of sight, traveling peer bullets, realistic spread

- User report after 0.9.44: peers hit through walls, hit almost every shot, must require clear sight to aim and shoot, and bullets must hit the character, not hitscan.
- Root cause: `HasLineOfSight` and `PeerBarrelHasLos` treated any ray hit within 1.0 m / 0.90 fraction of the target point as clear, `ResolvePeerShotHit` ignored blockers within 1.0 m of the target, and it applied damage at fire time (hitscan). Raycast failure or frame-budget denial also counted as "no hit" (fail open).
- Strict rays: `PhysRaycast` now sets `g_lastRayValid` only when the game raycast really ran. New `StrictRay` ignores the frame ray budget (so a denied ray cannot pass), and `StrictLineCheck` returns 1 clear / 0 blocked / -1 unavailable. `HasLineOfSight` now fails closed and uses a 0.30 m endpoint radius for the player (1.20 m for robots), so a wall in front of the player blocks sight. `PeerBarrelHasLos` is strict and runs on every shot attempt.
- Clear sight for aim and shoot: the player target point updates only while a strict eye-to-chest ray sees the player. Main tick checks it every 80 ms; `RefreshPeerTarget` checks the real player position, not the old point; behind a wall the peer keeps the last seen point, `targetVisible=false` blocks fire, and aim settling resets on sight loss.
- Traveling bullets: new 24-slot fixed `PeerBullet` ring. Each accepted shot spawns a bullet at the muzzle with speed 600 m/s. Every frame `UpdatePeerBullets` moves it by `600*dt`, tests a target capsule at the live target position (player 0.32 m wide capsule, y +0.15..+1.85; robot 1.05 m) and casts a strict step ray. A wall hit before the capsule stops the bullet and starts no damage; damage is applied only at the capsule hit, through `SafeSetCharHealth` / `CAnimalHealth::ApplyDamage`. God Mode blocks damage and logs `result=blocked_god`. New logs: `AI peer bullet spawn`, `AI peer bullet block ... wall=1`, `AI peer bullet hit ... fireDist=... flight=...ms`.
- Realistic spread: per-shot sigma raised (sniper 0.003, rifle 0.012, LMG 0.017, SMG/handgun 0.017, shotgun 0.045) and multiplied by 1.6 (plus 1.25x while the peer moves), so close shots no longer hit almost every time. Player capsule radius is 0.32 m.
- Version 0.9.45. Build exit 0. Installed while game closed (game root, Asset Studio dist): sha256 `266c2dbe5e7f229fe54b97a72894fc5c1944bd4c532577be91a6c1f1d637477b`. Runtime test pending.

## 0.9.46 (2026-12-22) - explicit ray results, unknown rays block bullets, bullet stores firing peer

- `StrictRay` and `StrictLineCheck` now return an explicit `RayLineResult`: `kRayBlocked`, `kRayClear` or `kRayUnknown`. `HasLineOfSight`, `PeerBarrelHasLos` and the 80 ms player sight check accept only `kRayClear`; an unknown ray counts as blocked.
- Bullet step ray uses the explicit result. Only `kRayClear` lets a bullet fly on. `kRayUnknown` stops the bullet and starts no damage (`AI peer bullet block ... reason=unknown_ray`). A wall hit (`kRayBlocked`) stops the bullet (`reason=wall`) unless the ray hit point is inside the target body volume, which counts as a hit on that target.
- Each `PeerBullet` stores the firing peer slot (`peerIndex`) and `peerId` instead of a raw shooter pointer. `UpdatePeerBullets` resolves the shooter from `g_peers[peerIndex]` every frame and passes only that character as the ray ignore object. If the firing peer is gone or invalid, the ray is unknown and the bullet is blocked. The local player is never ignored by a bullet ray.
- Each bullet stores the exact shot muzzle point (`muzzle[3]`) at fire time and starts at that point with the shot direction from the same aim step. Spawn log now prints the muzzle point.
- Version 0.9.46. Build exit 0. Installed while game closed (game root, Asset Studio dist): sha256 `b8f73da82a00c74eda61d1143d0fe4bf410c64b6c4eea0fbbc9e05644c24188a`. Runtime test pending.

## 0.9.47 (2026-12-22) - robots aggro around peers (peers stay in network player list)

- User request after 0.9.46: robots should aggro in a radius around the peers too; they still only fight when the player is within about a couple hundred metres.
- Root cause: `HidePeerFromNetPlayerList` removed every AI peer from `CNetworkPlayerManager` 2.5 s after spawn to hide the HUD marker. The game streams and runs machine AI only around players in that list, so only the local player had an active AI zone. Peers far from the player saw robots and damaged them with DLL bullets, but robot AI stayed dormant and never fought back (0.9.46 log: peer 3 hurt only while the player was ~95-100 m away; after the player moved out to 328 m the robots stopped fighting back).
- Fix: peers now stay in the `CNetworkPlayerManager` list. The game list holds local + 3 remote players, so `kMaxAiPeers` and `kAmbientTargetPeers` are 3 again (original request was 3-4 companions; 6 was only the list-reuse workaround from 0.9.26). `HidePeerFromNetPlayerList` is no longer called. `kLoadout` keeps 3 rows.
- HUD marker hidden without removing peers from the list: `HudMarkersDetour` hooks the coop HUD marker update `0x140C23EF0` (Steam build, prologue bytes verified) and, only during that HUD call, sets each active AI peer's `CNetworkPlayer::m_isLocal` byte (+0x130) to 1, then restores 0. The HUD marker draw at `0x140C24893` skips entries with `m_isLocal != 0`, so no marker is drawn; the peer stays in the list for machine AI simulation. Log `AI peer marker: HUD marker hook on (peers stay in network player list)` or `... hook failed (peer markers may show)`.
- Robot target zone `kPeerActiveZone` stays 1300 m around the player, so peers spawned 300-1000 m away can still pick robot targets once the game AI around their registered player entry is active.
- Version 0.9.47. Build exit 0. Installed while game closed (game root, Asset Studio dist): sha256 `a49c4b7b9734ffb5189bf0e99f9121475ac5182fd29306d7564fbf98de62ac26`. Runtime test pending.

## 0.9.48 (2026-12-22) - peers prioritize robots, then the player

- User request: peer NPCs should prioritize robots in fights and then attack the player.
- Target selection (`RefreshPeerTarget`): when at least one robot is a valid target (seen or close/heard), the best robot is selected and the player is not chosen. Before this, the player got a -15 score bonus so a visible player near the peer beat a robot target. When no robot is valid, the player is selected as before (visible or heard, 150 m sight range, 45 m hearing, 110 m with gunfire).
- Objective selection (`RefreshPeerObjective`): a player-hunt goal (`objectiveKind 5`) now cancels when any robot is near, so the peer switches to the robot goal. Robot goals (`objectiveKind 2` nearest machine, `objectiveKind 3` machine cluster) always beat hunt_player. The player is hunted when no robot goal is set and the player is 10-450 m away.
- Version 0.9.48. Build exit 0. Installed while game closed (game root, Asset Studio dist). Runtime test pending.

## 0.9.49 (2026-12-22) - 4 NPC peers within 1000 m of the player

- User request: always have at least 4 NPC peers within 1000 m of the player.
- Game limit: `CNetworkPlayerManager` holds 4 entries (local + 3 remote). `kMaxAiPeers` and `kAmbientTargetPeers` are 4. Peers 1-3 are spawned into the network player list as before. Before spawning peer 4, `FreeNetPlayerListSlotForPeer` moves one fully built active peer (peer 1) out of the network player list (same list edit that worked in 0.9.26-0.9.46) to free a spawn slot. Peer 4 then takes the free list slot. All 4 peers stay active; 3 peers stay in the network player list for machine AI simulation, and the moved peer stays active under DLL control (FindPlayerDetour resolves it by peer id). Log: `AI peer list: peer=1 moved out of network player list to free a spawn slot for peer=4 count=4->3 (peer stays active)`. `kLoadout` has 4 rows (peer 4 uses the old peer 5 loadout).
- Distance rule: ambient spawn range changed to 300-900 m (`kAmbientSpawnMaxDist=900`), respawn range 300-900 m and fallback rings {400,650,850,900}. `RelocatePeerIfFar` now relocates any peer past `kPeerKeepMaxDist=900 m` (2 s cooldown, downed peers included) to verified ground 300-900 m from the player. `PickAmbientSpawnPoint` has the same fallback rings when random tries find no open ground.
- Version 0.9.49. Build exit 0. Installed while game closed (game root, Asset Studio dist). Runtime test pending.

## 0.9.50 (2026-12-22) - peers out of the player list; world-anchor hooks for aggro range

- User request: peers must not be considered players by the game and must not take up player slots; use another solution for the robot aggro range.
- RE findings: machine groups are kept active by `0x14090FBF0` (called from `0x14090DCB0` inside `CAnimalPopulationManager::Update` at `0x140908AD0`); it calls `0x1408D3C20(pos{ x at +0, z at +8 })` for the minimum squared horizontal distance to any network player, compares it with a group range and sets `CAnimalGroup+0x381` when far from all players. `0x14090DCB0` then moves those groups out of the active group list. `CBtUpdateInterval@CAnimalGroup` (`0x14090E1A0`) chooses the behavior-tree update interval (0.2/0.8 s to 10/30 s) from the same nearest-player distance with inline manager-list loops. `0x1408DF380` (interest spawn node picker) and `0x1408D2300` (random group spawn picker) also loop the manager list for minimum spawn distance from players. Hidden peers can still be targeted/hurt once robot AI is active, but groups far from the local player stay dormant.
- Removed persistent player-list use: added the `HidePeerFromNetPlayerList` call back in `AiTickPeers` for every active peer, so each peer leaves `CNetworkPlayerManager` after setup (2.5 s delay, requires `descApplied`, `netComp`, `peerComp`). `FreeNetPlayerListSlotForPeer` remains only as a spawn-slot helper for peer 4 (moves one ready peer out if the list is full before peer 4 is added). `FindNetPlayerDetour` still resolves hidden peers by peer id. The HUD marker hook stays as a fallback for the short spawn window.
- New world-anchor hooks (Steam, prologue bytes verified in `AiInit`, installed once in `AiOnFrame`):
  - `0x1408D3C20` detour `NearestPlayerDistSqDetour`: returns `min(original, nearest active peer squared horizontal distance)` using peer `a.pos`. No player-list change. Applies to the group far/active check (`0x14090FBF0`) and the behavior-tree nearest-player distance helper (`0x140520100`).
  - `0x14090E1A0` detour `BtUpdateIntervalDetour`: temporarily adds active peers to free manager-list slots during the call (`PeerInjectScope`), restores after. Makes the short BT update interval apply near peers.
  - `0x1408DF380` and `0x1408D2300` detours: same temporary injection during the call so interest spawn nodes and random group spawns keep the minimum distance from peers too. With local + 3 slots max, the start peer rotates each call; peers are never in the list outside these calls.
  - Logs: `AI aggro: world anchor hooks on (4/4; peers stay out of player list)` (or partial/failed lines), and `AI aggro: peer=N is nearest world anchor at (...) dist=... m (game player dist=... m)` on first 6 wins and every 5000th win.
- `kPeerActiveZone` 1300 -> 1500 m so peer robot target scans (480 m around a peer within 900 m of the player) are not cut off by the player-relative bound.
- Version 0.9.50. Build exit 0. Installed while game closed (game root, Asset Studio dist). Runtime test pending.
