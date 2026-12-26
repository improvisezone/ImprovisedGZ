# Built-in Mod: Hunger & Fatigue

- **Status:** Built and linked; not yet runtime-tested in game (written 2026-12-23, native HUD fixed 2026-12-24)
- **Game build:** `17040772` (Steam only)
- **Mod folder:** `ModDev\mods\hunger_fatigue`
- **Loader source:** `apps/gz-mod-loader/src/gz_survival.cpp`, `.hpp`
- **Built-in id:** `hunger_fatigue`

`hunger_fatigue` adds two survival meters to the local player. It uses only
existing game items and validated addresses. It deploys no game files.

## Meters

| Meter | Start | Falls | Rises |
|---|---|---|---|
| Hunger | 100 | About 1 point per 30 s standing still; faster while moving or sprinting | Eating apples or semla |
| Fatigue | 100 | About 1 point per 15 s while moving; 3x faster while sprinting | Standing still near a safehouse/stash (0 to 100 in about 90 s), adrenaline shots, first aid kits |

Meters pause while the F8 menu is open and while no character exists (main
menu, loading, respawn). Item use still works while the F8 menu is open.

## Effects at low values

| Meter | Below 25 | At 0 |
|---|---|---|
| Hunger | `Hungry` status | `Starving`: health drops 2 points every 5 s, never below 20% of max health |
| Fatigue | `Tired` status | `Exhausted`: health drops 1 point every 5 s, never below 25% of max health |

Health drain is **independent of God Mode**. It applies also while the
`god_mode` mod is on. The 20% / 25% floors still protect the player, so the
drain cannot kill. This is a design decision: the survival meters keep their
effect in every mode. Health drain needs the `CDamageable::SetHealth` address
check (`0x1406E3980`, prologue bytes
`48 89 5C 24 08 48 89 74 24 10 57 48 83 EC 50 48`) to pass. If it fails, the
log says `health drain off` and the meters still work.

### Low-fatigue camera effects

Below 40 Fatigue the player gets two extra camera effects. Both scale up as
Fatigue goes to 0 and are zero at 40 or more:

- **More head bob:** the rendered camera gets an extra vertical bob (up to
  0.05 m at 0 Fatigue) and a small roll (up to about 1 degree) while moving.
  The bob frequency follows the movement speed (walking about 1.7 steps per
  second, sprinting about 3.8). The aim and the character facing do not change.
  `gz_lean.cpp` applies it in the render camera matrix push hook
  (`0x140127D90`). The hook is installed at loader start, also when the `lean`
  mod is off.
- **Pulsing bloom:** a blurred bright-pass over the final image adds glow,
  pulsing every 1.6 s (strength up to 0.9 at 0 Fatigue). It uses the FXAA
  post-process shader in the `shader_fx` shader bundle (`Tuner1.w` = pulse
  strength, uploaded by `gz_shader_fx.cpp`). It needs the `shader_fx` mod
  deployed and the game setting **FXAA** on; without them the bloom does not
  show, and the head bob still works.

## Resting at a safehouse or stash

Fatigue no longer recovers by standing still anywhere. It recovers only while
the player stands still near a safehouse or stash:

- **Where:** within 30 m (horizontal) and 25 m (vertical) of one of the 91
  safehouse/hideout positions in `gz_house_points.hpp` (`kRestAnchors`, one
  per game file in `locations/safehouse_hints/*.blo`).
- **How:** the player speed must stay below 0.6 m/s (standing still). Walking,
  sprinting, leaving the area or standing still outside it stops recovery.
- **Rate:** about 90 s from 0 to 100 Fatigue (1.11 points per second).
- **Log:** `Survival: resting at safehouse '<name>' (fatigue recovers, 0->100 in about 90 s)`
  and `Survival: left safehouse rest area (fatigue recovery stops)`.
- The F8 status text shows `Resting` while Fatigue is below 100 in a rest area.

## Items and how to use them

Item ids are CEquipmentItem `name_hash` values from the game equipment
catalogues (`global/equipment/basegame_equipment.blo` and DLC equipment files).

| Item | Item id | Restores |
|---|---|---|
| Apple (`equipment_apple`) | `0x4A6D0E89` | +25 Hunger |
| Semla (`equipment_consumable_food_semla_01`) | `0x3AA324C9` | +45 Hunger |
| Adrenaline shot (`equipment_consumable_adrenaline_01`) | `0xEABB02FF` | +60 Fatigue |
| First aid kit, simple | `0x7A32BA1D` | +8 Fatigue |
| First aid kit, standard | `0x09346B61` | +12 Fatigue |
| First aid kit, advanced | `0xF67F4508` | +15 Fatigue |
| First aid kit, alpha | `0x2BD33BAB` | +18 Fatigue |
| First aid kit, beta | `0xD8B64921` | +18 Fatigue |

Since 0.9.108, press **F10** in game to eat one apple or semla from your
backpack. The mod takes one item with the game's own `RemoveItemByHash`
(`0x140717770`, prologue checked: `48 8B C4 89 48 08 56 57 41 54 41 56 41 57 48 81`)
and adds the Hunger restore. If the inventory card is open on an apple or
semla, F10 eats that item first; otherwise the apple is eaten first, then
semla. F10 works at any health and while the inventory is open. The game
writes `m_CanBeUsed = 1` for semla/apple itself, yet **USE ITEM** is greyed
at full health (healing items cannot be used at max health) and the item use
event `0x140481A20` never fired in the tests (10:22-10:41 logs). The old
inventory Use hook is kept, but F10 is the reliable path.

Use these items in the game inventory (right-click **Use** in the item
context menu) or from the hotbar, as you use any other first aid item. The game
consumes the item and heals as usual; the loader adds the Hunger or Fatigue
restore at the same time. If the item is not in the carried inventory, it is
not consumed and the meter does not change. Dropping an item, moving it to
another slot, or moving it to storage never restores a meter.

The F8 menu only sets the drain rate, resets the meters and shows status. It
has no item use buttons and there are no item use hotkeys.

## How item use works (Steam build 17040772)

Item use is tied to the game's own consumable item use event:

1. The game uses consumable items (inventory right-click **Use** and hotbar
   use) through one gameplay event handler at `0x140481A20` (event hash
   `0x8C9137E0`). The task object holds the item id at `+0x14`. The handler
   applies the native heal effect and calls `0x140717770`
   (`RemoveItemByHash`) to take one item from the carried inventory.
2. The loader hooks `0x140481A20` with MinHook at loader start (prologue bytes
   checked, 16 bytes). The hook reads the item id, calls the original handler,
   then reads the local player's carried inventory count again.
3. Only when the count went down (the game really consumed the item) the
   loader adds the matching Hunger/Fatigue restore, logs the use and saves the
   meters. Dropping, moving, storing, crafting or looting an item does not run
   this handler and never changes a meter.

The carried count comes from the character network component (character
`+0xB0`):

- `+0x5E8`: carried items that are not in a hotbar slot.
- `+0x610`: carried items that are in a hotbar slot.
- `+0x638`: the full item table (all entries, also count 0).
- Record layout (0x10 bytes): 8-byte type pointer, `u32` item id at `+8`,
  `u16` count at `+12`.

Every address is checked against a byte pattern at load. If the item use
handler address check fails, the log says `item use event address check failed
(inventory use off, meters still on)` and only the meters work.

## Native inventory UI: "Use" entry (loader 0.9.79)

The inventory item card is built by the game's own UI code at `0x140C52B90`.
For each card it sets `m_EquipmentHash` (item id) through the small property
setter `0x140CD0870`, then sets `m_CanBeUsed` through `0x140CCDCE0`
(call site `0x140C53ABC`, value `(slot type == 3)`). `m_CanBeUsed` turns on
the game's own **Use** action in the item card context menu
(`ACTION_USE_ITEM` in the inventory UI movie), with the normal game style and
position.

The loader hooks both property setters with MinHook (13-byte prologue pattern
checked). It remembers the item id from `m_EquipmentHash`, and when the same
card sets `m_CanBeUsed` to 0 for an apple, semla, adrenaline shot or first aid
kit, it sets the value to 1. The card then shows the normal game **Use** entry.
The click goes through the game's own item use code, so the game consumes the
item and the item use hook above adds the restore. No custom menu is drawn.

Since 0.9.101 the loader also changes the flag on the inventory screen path.
That path writes `m_EquipmentHash` and `m_CanBeUsed` straight through the HUD
property setter `0x1415FC670` with the value `(m_SlotType == 3)`; it does not
call the `0x140CCDCE0` wrapper (only the loot screen does). The Dynamic HUD
hook on `0x1415FC670` now calls `SurvivalUiPropValue(name, raw)` for each value:
it remembers `m_EquipmentHash` and changes `m_CanBeUsed` from 0 to 1 for the
mod's consumables. This makes the greyed-out **Use** button clickable on apples,
semla, adrenaline shots and first aid kits.

The hook only changes the flag; it does not add new UI objects and does not
touch the HUD movie, so it does not repeat the 0.9.73 crash.

## Save and load of Hunger and Fatigue

The meters are saved with the game save, not only in the loader folder:

- **File:** `Documents\Avalanche Studios\GenerationZero\Saves\<steamid>\hunger_fatigue.txt`
  (next to the game's own `savegame` file, so it stays with the save folder).
- **Format:** `v2 <hunger> <fatigue> <rate scale> <player profile name>`
  (for example `v2 82.50 91.20 1.000 David`).
- **Write:** after every item use, on reset, on rate change, every 15 s, when
  the game's `savegame` file changes on disk, when the character leaves the
  world (menu/respawn), when the mod is turned off, and on loader shutdown.
- **Read:** at loader start. When the local player first loads, the mod reads
  the profile name from the local `CNetworkPlayer` (`+0x1C`). If the name does
  not match the saved name, the meters reset to 100 and are saved again, so
  another character starts full.
- **Fallback:** if the save folder is not found (for example a moved Documents
  folder), the mod uses `ModDev\state\hunger_fatigue.txt`. On the first run
  with the save-folder file, an existing `ModDev\state\hunger_fatigue.txt` is
  read once and moved to the save folder.

The mod does not edit the binary `savegame` file. The values live in the
sidecar file next to it, and the loader writes it when the game saves.

## HUD bars

The Hunger and Fatigue bars are ImGui bars in the loader overlay, drawn above
the bottom-left `(F8) Mods` hint. Each bar has a label (`Hunger 100%`,
`Fatigue 100%`) and a colored fill: green above 25, orange below 25 and red at
0.

Older builds (0.9.73) tried to add Scaleform/GFx sprites to the HUD movie from
the loader. That crashed the game right after the first sprite failed, so all
movie HUD code was removed. There is no GFx compiler in the repo to edit the
HUD `.gfx` file directly.

## Experimental native HUD bars (F8 option, loader 0.9.81, fixed 0.9.82 and 0.9.83, moved 0.9.97)

The F8 menu has a checkbox **Native HUD bars**. Since loader 0.9.100 it is on
by default at every game start (not saved) and the overlay (ImGui) bars are
removed. The checkbox can still turn the native bars off for the current run.
If a build step fails, the bars turn off and the status line in F8 shows why.
(0.9.101 checked the UI function pointer before it was set, so the bars were
still off at start; fixed in 0.9.102.)
When it is on, the loader builds two rows
(Hunger and Fatigue) inside the game HUD clip
`MCI_HudParent.MCI_FieldSW`, above the native health bar. It uses the same UI
functions as the game:

- `0x1415BAD10` creates `flash.text.TextField` objects. This function returns
  no success flag (void); the loader checks the value type at +0x18 (object
  type low bits 0xa).
- `0x1415DFAD0` calls `_root.MCI_HudParent.MCI_FieldSW.addChild`.
- `0x1415FC670` sets the text, colour, position, size and `visible` properties.
  It needs the HUD context that the game passes to this function; the loader
  gets it from the Dynamic HUD hooks (`DynamicHudGetHudContext`).
- `0x1415DD0C0` reads the health bar `x`/`y` so the rows sit above it.

The rows use the game font. A new `flash.text.TextField` has no embedded
font, so Scaleform drew a box for each character (seen in the 0.9.97
test). Since 0.9.99 the loader also creates one `flash.text.TextFormat` with
font `Open Sans Regular` (from the game's `ui_fonts.bin` list), size 14 and
the label colour, and sets it as `defaultTextFormat` with `embedFonts=true`
on both labels. The loader log shows a failed property name if this step
fails. The fill bar is a text field with a coloured
background; its width follows the meter (green, orange below 25, red at 0).
Since 0.9.97 the rows sit a quarter of the way up the left side of the screen:
the row centre is at `y = -stageHeight * 0.25` (the HUD y axis starts at the
bottom), with 24 px more left padding than the health bar. This keeps them
clear of the bottom-left HUD clips (health, stamina, hints, interactions).
The loader reads `_root.stage.stageHeight`; if that fails it uses 1080.
Since 0.9.100 the loader no longer draws overlay (ImGui) Hunger/Fatigue bars
at all. If the native bars are off or hidden, no bars show.

Safety rules: the option is checked only after a full byte-pattern check of
all four game addresses. A failed create, addChild or property step, or an
exception, turns the option off at once, logs
`Survival: native HUD build failed (...); native HUD bars turned off, ImGui bars stay active`,
and makes no more calls until the player ticks the option again. There are no
retries and no repeated object creation. The bars are hidden when the HUD
movie is rebuilt or when the player is not in game.

The checkbox is now at the top of the Hunger & Fatigue part of the F8 menu
(directly under the Dynamic HUD settings), so it is visible without scrolling.

Log lines to check: `Survival: native HUD bars on (default)` (after a manual
tick),
`Survival: native HUD anchor x ok y ok (...)`, `Survival: native HUD layout
x=... y=... (stageH=... ok/default, hudY=... ok/missing)`,
`Survival: native HUD bars created`, and the failure line above. The failure
line includes the value type when object creation fails (for example
`native HUD: could not create flash.text.TextField for clip 0 (type 0x0)`).
The Dynamic HUD log line has an extra `surv=1` field while the native bars
are on. First in-game run (0.9.82) failed at object creation because the
loader treated the void create function's return register as a bool;
0.9.83 checks the value type instead.

## Dynamic HUD compatibility

Dynamic HUD hides the whole `MCI_HudParent` clip when no HUD property changed
for the timeout. The native Hunger/Fatigue rows live inside `MCI_FieldSW`, so
that hide hid them too. Since loader 0.9.82, Dynamic HUD keeps the HUD root
clip visible while the native bars are active (`SurvivalNativeHudActive()`)
and still hides and shows the other HUD clips on their own timers. The bars
therefore stay visible during gameplay, also while Dynamic HUD is on. When
the native bars are off, the ImGui bars stay separate from the native HUD and
remain visible while Dynamic HUD hides the native HUD.

## Turn it on

1. Build and install the loader DLL (`xinput9_1_0.dll`) with the game closed.
2. Start the game in single-player.
3. Press **F8** and tick **Hunger & Fatigue (Survival)**.
4. Two bars (Hunger and Fatigue) appear above the bottom-left hint. In the
   inventory, right-click **Use** on an apple, semla, adrenaline shot or first
   aid kit (or use it from the hotbar) to restore the matching meter.
5. In the same menu you can change **Survival drain rate** (0.25x to 4x) and
   click **Reset hunger and fatigue**.

## Log lines to check

`ModDev\logs\mod-loader.log`:

- `Survival ready (Steam build, hunger 100 fatigue 100 rate 1.00x, health drain on, inventory use on, state save folder)`
- `Survival: inventory item use hook on` / `Survival: inventory item use hook failed`
- `Survival: native inventory UI Use entry hook on` / `Survival: native inventory UI Use entry hook failed`
- `Survival: native HUD bars on (experimental)` / `Survival: native HUD bars off`
- `Survival: native HUD bars created`
- `Survival: native inventory Use entry enabled for Semla (0x3AA324C9)`
- `Survival ON` / `Survival OFF`
- `Survival: loaded state for player 'David' (hunger 82 fatigue 91)`
- `Survival: inventory apple=2(b1) semla=0(b0) adrenaline=1(b1) medkits=1/0/0/0/0 (b0/b0/b0/b0/b0)`
- `Survival: used Apple x1 (inventory use) -> hunger 76->100 fatigue 80->80`
- `Survival: game save changed -> hunger/fatigue written to the save folder`
- `Survival: resting at safehouse '...' (fatigue recovers, 0->100 in about 90 s)`
- `Survival: left safehouse rest area (fatigue recovery stops)`
- `Survival: low-fatigue head bob applied (up ... m, roll ... deg)`
- `Survival: hungry (hunger below 25)` / `Survival: starving (hunger 0, health will drop to 20%)`
- `Survival: health drain applied health 1000->998 (max 1000, hunger 0, fatigue 40)`

## Limits

- Steam build `17040772` only; the Store build logs
  `Survival disabled: only the Steam build is supported`.
- Single-player/offline use only.
- Not runtime-tested yet (0.9.79, native inventory Use entry): check the log lines above, the two ImGui bars above
  the bottom-left hint, that using an item from the inventory context menu or
  the hotbar restores the meter, and the save-folder file in game. Report
  anything that does not match.
