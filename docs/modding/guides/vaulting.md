# Vaulting (built-in mod `vault`)

- **Status:** Active (written 2026-12-24)
- **Game build:** `17040772` (Steam)
- **Loader version:** `0.9.86`
- **Source:** `apps/gz-mod-loader/src/gz_vault.cpp`, `gz_vault.hpp`
- **Mod:** `ModDev/mods/vault/mod.json` (`"builtin": "vault"`)

Vaulting lets the local player climb onto low objects that are slightly
higher than the player: crates, low walls, ledges, container edges. While
climbing, the loader holsters the item in your hands and selects it again when
you land. The camera gets some head bobbing while climbing and a short dip
when you land.

No game files are deployed. The DLL changes the game at runtime. Steam build,
first person, single-player/offline use only.

## How to use it

1. Install loader DLL `0.9.86` and tick **Vaulting** in the F8 mod list.
2. Stand on the ground and face a low object at close range (up to 1.35 m
   away).
3. Press the vault key. Default is **V**.
4. The player climbs up and over onto the top of the object. The held item is
   holstered during the climb and selected again on landing.

In the F8 menu, the **Vault** section has:

| Control | What it does |
|---|---|
| `Vault key: <key>` | Click it, then press any keyboard key or mouse button (Esc cancels). Default `V`. Saved in `ModDev\state\vault.txt`. |
| `Vault max height m` | Highest obstacle top the vault accepts above your feet, 0.80 to 2.00 m. Default 1.60 m ("slightly higher than you"). |
| `Head bob while vaulting` | Turns the extra camera head bob and the landing dip on or off. Default on. |

The menu also shows the live state (`Idle` / `Climbing` / `Landing`), the vault
count, the last result and whether the move step hook is installed.

## What the loader does

### 1. Obstacle probe (on key press)

All rays use the game physics system through `AiVaultRay` (a strict wrapper
around `CPhysicsSystem::Raycast`, `0x140213F10`, that ignores the AI ray
budget). The local player character is ignored by the rays.

1. **Ground check:** down ray under the player; a mid-air player cannot vault.
2. **Obstacle face:** forward ray at chest height (0.90 m) and waist height
   (0.50 m), length 1.35 m. The nearer hit is used. No hit means "no obstacle
   ahead".
3. **Top surface:** down ray just inside the face (6 cm, then 18 cm). The top
   must be 0.25 m to the configured maximum height above the feet.
4. **Landing spot:** down ray 0.40 m past the face. Its surface must be within
   0.30 m of the obstacle top (flat top) and in the same height range.
5. **Headroom:** up ray from the landing spot to 1.85 m above it must be clear.
6. **Arc clearance:** forward ray at 0.30 m over the top must be clear.

Failures are logged as `Vault: no vault: <reason>` and shown in the F8 menu.
Nothing is changed when a probe fails.

### 2. Climb arc

The vault pose is the character's own world matrix at the start (same
facing) with a new position:

- horizontal: smoothstep from the start point to the landing point;
- vertical: quick ease-out rise to the obstacle top + 0.12 m, then ease-in
  down onto the top surface;
- duration: `0.32 + horizontal * 0.18 + rise * 0.12` seconds, clamped to
  0.45-0.95 s.

The loader hooks the character move step with collision (`0x14061E450`,
`CCharacter` move step: `rcx` = character, `xmm1` = dt, `r8` = matrix). While
a vault runs for the local character, the detour replaces the wanted
transform with the current vault pose and calls the original function, so the
game's own collision and physics proxy are used. If the game does not call
the move step during a frame, the loader calls the original function itself
with the same pose. The proxy is put into the Havok world at the start pose
with `0x1402403B0` (`PfxSetTransform`).

When the arc ends, the final landing pose is applied, the detour stops
substituting and the normal player controller takes over.

Safety: the vault cancels and restores the holster when the mod is turned
off, the local character changes, or the loader shuts down. There is a 350 ms
re-trigger guard.

### 3. Holster and unholster

Equipment manager at `CCharacter+0x2BD0`:

| Offset | Field |
|---|---|
| `+0xC8 + slot*0x58` | hotbar slot item pointer, 8 slots (slot 0-7) |
| `+0x6C8` | selected slot (int) |
| `+0x6CC` | target slot (int) |

- **Holster:** read the selected slot. If it holds an item, find the first
  empty hotbar slot (no item pointer) and select it with the game hotbar
  select `0x14062F750(char, slot)` (the same path as a number key). If the
  selected slot does not change, the loader writes the target slot and calls
  the equipment apply function `0x1407166F0(manager)`. If the hands are
  already empty or all 8 slots hold items, the vault runs without holster.
- **Unholster:** on landing (or cancel), if the selected slot is still the
  empty slot we chose, select the saved original slot again. If you changed
  slots yourself during the climb, the loader leaves your choice alone.

The log line shows `holstered=yes/no` at the start and
`holster=restored/none` at the end.

### 4. Head bobbing

The bob is added to the rendered camera matrix in the existing render camera
hook (`gz_lean.cpp`, `0x140127D90`), next to the low-fatigue Survival bob.
The game camera and the viewmodel are not changed.

- While climbing (progress `p` 0..1): up `0.028 m * sin(pi p) * sin(4 pi p)`,
  side sway `0.016 m * sin(pi p) * sin(2 pi p)`, roll
  `1.4 deg * sin(pi p) * sin(2 pi p + 0.6)`. All are zero at both ends.
- After landing (0.6 s): damped dip `-0.055 m * exp(-7t) * sin(24 t)` and roll
  `2.0 deg * exp(-7t) * sin(18 t + 0.4)`.

Turn **Head bob while vaulting** off to disable both.

## Log lines

| Line | Meaning |
|---|---|
| `Vault ready (Steam build): key=... maxHeight=... headBob=...` | Feature initialized and addresses validated. |
| `Vault: character move step hook on` | Move step detour installed. |
| `Vault: start top=1.10 m land=(x, y, z) dur=0.70s holstered=yes` | Vault started. |
| `Vault: landed on 1.10 m, climb 0.70 s, holster back on` | Climb finished and item restored. |
| `Vault: landed rise=... (game move steps N, direct M) holster=restored` | Diagnostic summary. `direct` counts frames where the loader had to call the move step itself. |
| `Vault: no vault: <reason>` | Probe rejected the obstacle. |
| `Vault: cancelled ...` | Vault stopped early (mod off, character changed). |

## Limits and open questions

- Built and linked; **in-game behaviour is not yet verified** (loader 0.9.86).
  The move step is documented in the AI code as the local character's move
  step, and the detour + direct fallback cover both cases, but a real game
  run must confirm: the local camera follows the character during the climb,
  the player stays on the obstacle top after the vault ends, and the game
  controller does not pull the player back.
- The forward probe uses chest and waist height rays, so very low obstacles
  (below 0.25 m) and obstacles over ~2 m are not vaulted.
- If the game hotbar select does not change the slot (for example during a
  reload or item use animation), the manager fallback is tried; if that also
  fails, the vault runs without holster.
- Only the Steam build is supported.
