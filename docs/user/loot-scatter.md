# Loot Scatter — extra loot items at POIs and around the player

- **Status:** Built-in DLL feature `loot_scatter` (loader 0.9.98), written 2026-12-24
- **Game build:** `17040772` (Steam)
- **In-game test:** items spawned with 0.9.96 were not visible; 0.9.98 not tested yet

## What it does

While the `Loot Scatter` mod is enabled, the loader adds real loose loot items
near the player as you explore. It spawns world pickup entities with models and
an interact pickup, not loot containers:

- consumables: first aid kits (simple, standard, advanced), adrenaline shots,
  apples, semla,
- lure radios and boombox,
- twigs (wood) and crafting resources (slag, ethanol, phosphorus, refined
  aluminium, tungsten and uranium alloy).

Weapons, weapon attachments, sights and optics are not scattered. Their game
prefabs are inventory item entities (`CBulletWeaponBase`, `CWeaponModItem`,
`CScopeItem`, `CSilencerItem`) with no world model and no pickup graph, so a
spawned one cannot be seen or picked up in the world. The loader only uses
templates with `CRigidObject`, `COutline` and a `graphs/interact_loot*` pickup
graph.

Items are placed in a ring around the player or near POI anchors. When a real
loot container is loaded near the player, items go next to it instead.

The loader deploys no files for this mod. The DLL spawns the items at runtime
with the game's own spawn system, so the game archives are unchanged.

## How it chooses spots

- One item every 1.5 seconds. The item type is drawn by weight from 19 world
  pickup spawn tags from the game spawn definitions (consumables most likely,
  then twigs, resources and lure radios).
- 80% of ticks find a real loot container within 100 m of the player from the
  world network list and try a point 0.9-2.4 m from it, on the same floor
  (ground within 2.5 m of the container height). Items this feature already
  spawned are not used as anchors again. In tests so far the container scan
  found 0 containers, so this branch did not run.
- Otherwise 40% of ticks pick a random POI anchor from 91 hints within 100 m
  and try a point 2.5-14 m from it; the rest use an 8-26 m ring around the
  player, so most items land close to you.
- A spot must have flat ground from physics rays: ground at four points 0.3 m
  around the spot within 0.3 m of the spot height.
- The spot must have a clear box around it. An item never appears inside
  geometry: no roof, ceiling or stair below 1.8 m above the ground, and 8 rays
  fired inward from 0.55 m around the spot at 0.2, 0.6 and 1.1 m height must
  all be clear. A ray from outside toward the spot also catches a spot that is
  already inside a wall or prop.
- An item never appears within 8 m of the player, never during level load, and
  keeps at least 2.5 m from the last 512 scattered items.
- Up to 12 candidate spots are tried per tick. If none works, it tries again
  1.5 s later.

Items spawn near the player as the player travels. They are not saved: after a
restart or reload only the base game loot is there, and the scatter starts
again.

## How to turn it on

1. Close the game and install the loader DLL 0.9.98 (ImprovisedGZ Studio >
   Mod Manager > **Install In-Game Menu...**, or copy
   `apps\gz-mod-loader\dist\xinput9_1_0.dll` to the game folder).
2. Start the game and load a save.
3. Press **F8**, tick **Loot Scatter (extra loot items)**.
4. Close the menu and walk around. The menu shows the item count, tick
   count, remembered spots and the last item tag.

Turn the tick off to stop new items. Items already spawned stay until the
level or game session ends.

## Log

`ModDev\logs\mod-loader.log` shows:

```text
Loot scatter ready
Loot scatter: on
Loot scatter: item=equipment_consumable_firstaid_standard_01_prop at=(123.4,1040.2,-567.8) mode=ring poi=none total=1
Loot scatter spawn: item=equipment_consumable_firstaid_standard_01_prop obj=... class=CRigidObject ctrl=... at=(123.4,1040.2,-567.8)
Loot scatter: spawned=1 ticks=1 remembered=1 anchors=0/0
```

`anchors=usable/total` in the 30 s summary is the real container count from the
world network list. `mode=crate` means the item was placed next to a real loot
container. `mode=poi` and `mode=ring` are the fallbacks.

## Limits and risks

- Single-player/offline use only. Co-op is not supported; other players do not
  see the extra items.
- Steam build only. The helper layer comes from the Steam addresses used by AI
  Adventurers; on another build the log says
  `Loot scatter disabled: AI helper layer not ready`.
- The game may despawn items far from the player like normal loot. Not tested
  yet.
- More items means more loot. If you also enable `weapon_parts_crafting`,
  looted attachment parts can be used for crafting.
