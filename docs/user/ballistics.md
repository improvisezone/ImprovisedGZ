# Ballistics: Bullet Drop & Calibers

- **Status:** Active (written 2026-12-23)
- **Game build:** `17040772` (Steam)
- **Feature:** built-in loader mod `ballistics`
- **Verified:** DLL builds. In-game result is `[V]` (needs a game run).

## What it does

The base game shoots every bullet in a straight line from the weapon to the
crosshair point. With this mod, **your** gunfire has simple bullet physics:

- each caliber has its own **muzzle velocity**, **bullet mass**, **diameter**,
  **drag coefficient** and **zero range**;
- the bullet slows down in air (quadratic drag) and falls under gravity
  (9.80665 m/s^2);
- the shot line is solved with a 4th-order Runge-Kutta integrator over the
  distance to your aim point (the game aim position under the crosshair); the
  fire path does not call a physics ray;
- by default the impact point is lowered by the computed drop at that distance:
  the bullet always lands below the aim line, more at longer range. **Sight
  zeroing** is an optional checkbox, off by default. When it is on, the aim is
  raised so the bullet hits the crosshair at the caliber's zero range, is
  slightly above it inside the zero range and lands low past it.

Heavy and slow calibers drop much more than light and fast calibers. AI peer
weapons and machine weapons are not changed. Rockets, grenades, bows and
flamethrowers are skipped.

Your **bullet damage** is also scaled: the default multiplier is **1.25x**
(25% more damage per bullet). It applies only to damage from your own weapon
fire call (machine damage from your hits), not to peers or machines.

## Calibers

| Caliber | Muzzle speed | Bullet | Drag | Zero range | Drop below aim line at 100 m | at 300 m |
|---|---|---|---|---|---|---|
| 9mm | 360 m/s | 8.0 g, 9.0 mm | 0.21 | 50 m | ~0.41 m | ~4.2 m |
| .32 ACP | 290 m/s | 4.7 g, 7.9 mm | 0.24 | 25 m | ~0.65 m | ~7.3 m |
| .44 Magnum | 420 m/s | 15.6 g, 10.9 mm | 0.20 | 50 m | ~0.29 m | ~2.9 m |
| .45 ACP | 260 m/s | 14.9 g, 11.5 mm | 0.22 | 50 m | ~0.77 m | ~8.0 m |
| 5.56x45 | 940 m/s | 4.0 g, 5.7 mm | 0.30 | 100 m | ~0.06 m | ~0.64 m |
| 7.62x39 | 715 m/s | 7.9 g, 7.9 mm | 0.31 | 100 m | ~0.10 m | ~1.11 m |
| 7.62x54R | 810 m/s | 9.7 g, 7.9 mm | 0.30 | 100 m | ~0.08 m | ~0.82 m |
| 7.62x51 | 840 m/s | 9.5 g, 7.8 mm | 0.29 | 100 m | ~0.07 m | ~0.75 m |
| .243 Win | 940 m/s | 5.8 g, 6.2 mm | 0.28 | 150 m | ~0.06 m | ~0.60 m |
| .270 Win | 930 m/s | 8.4 g, 7.0 mm | 0.29 | 150 m | ~0.06 m | ~0.60 m |
| .50 BMG | 860 m/s | 48.6 g, 12.7 mm | 0.30 | 200 m | ~0.07 m | ~0.66 m |
| 12ga slug | 480 m/s | 28.0 g, 18.5 mm | 0.55 | 50 m | ~0.27 m | ~4.1 m |

These drop values are with **Sight zeroing OFF** (the default). The zero range is
only used when **Sight zeroing** is ticked in the Ballistics section.

Weapon tags map to calibers as follows: `32acp`, `44m`, `9mm`, `handgun_us` /
`submach_us` (.45), `submach_soviet` / `handgun_soviet` (9mm), `sniper_50`,
`243`, `270`, `sniper_us` (7.62x51), `sniper_soviet` / `hunting_soviet` /
`machine_gun_soviet` (7.62x54R), `assault_soviet` (7.62x39), `machine_gun_762` /
`assault_762` (7.62x51), `556` / `assault_us` (5.56), `shotgun` (12ga). If the
item id cannot be read, the weapon kind picks a default caliber.

## Enable and tune

1. Install loader DLL 0.9.73 or newer (ImprovisedGZ Studio **Mod Manager** or copy
   `apps\gz-mod-loader\dist\xinput9_1_0.dll` to the game folder).
2. Start the game and press **F8**.
3. Tick **Ballistics ON** in the Ballistics section (or tick the mod in the mod
   list).
4. Tune with the sliders:
   - **Drop strength** 0..5x: scales the final aim offset.
   - **Velocity scale** 0.25..2x: scales all muzzle speeds.
   - **Drag scale** 0..3x: scales all drag coefficients.
   - **Gravity scale** 0..2x: scales gravity.
   - **Zero range scale** 0.5..2x: scales all zero ranges (used with Sight
     zeroing).
   - **Sight zeroing** (off by default): when ticked, the bullet is raised to
     hit the crosshair at the zero range. Leave it off to see drop at all
     ranges.
   - **Bullet damage multiplier** 0.25..3x: scales damage from your own
     bullets. Default 1.25x (+25%).
   - **Show shot readout in game** (on by default): draws a small HUD line
     above the bottom-left hint, for example
     `Ballistics ON | 5.56x45 | last 142 m: drop 0.14 m, aim +0.04 m | str 1.00x`.
5. Open **Per-caliber tuning** to pick one caliber and edit its muzzle velocity,
   bullet mass, drag coefficient and zero range. The panel shows a live aim
   offset preview at 50, 100, 200 and 300 m. **Reset this caliber** clears one
   caliber; **Reset all tuning** clears all scales and calibers.

All values are saved in `ModDev\state\ballistics.txt`. The hook installs at
startup. Turning the mod off restores the normal straight aim and normal damage
immediately.

## Check that it is working

The F8 Ballistics section shows live diagnostics:

- **Hook**: `installed` means the fire-ray hook is on.
- **hook calls**: number of times the fire-ray function ran. Fire once; this
  must go up. If it stays 0, the hook is not on the active fire path.
- **local shots changed**: local-player shots that got a ballistic offset.
  If **hook calls** goes up but this stays 0, the fired item did not match a
  local equipment slot (or it was skipped: rocket, bow, flamethrower).
- **Last**: caliber, hit range, zero range, raw drop, applied aim offset, speed
  and age of the last changed shot.

Aim offset is the change at the hit point. Positive means the bullet lands
lower than the crosshair. With sight zeroing off (default), the offset is
always positive. With sight zeroing on, the offset is negative inside the zero
range and positive past it.
Drop is small at close range in any case: a 5.56x45 round drops about 6 cm at
100 m and 0.64 m at 300 m, while a 9mm round drops about 0.41 m at 100 m and
4.2 m at 300 m. Shoot at 100 m or more, use a slow caliber, or raise **Drop
strength**, **Gravity scale** or **Drag scale** to see it clearly.

## Log lines

`ModDev\logs\mod-loader.log` shows:

```text
Ballistics ready (Steam build, fire ray ok, strength 1.00, 12 calibers)
Ballistics: fire ray hook on
Ballistics ON (bullet drop, drag and zeroing by caliber)
Ballistics: weapon=... tag=wpn_rifle_assault_556_01_q1 kind=2 caliber=5.56x45
Ballistics: shot=1 caliber=5.56x45 tag=... range=142m (aim) zero=100m flight=0.17s drop=0.14m offset=0.05m speed=854/940 strength=1.00 zeroing=0 pellet=0 dirSign=1
Ballistics: bullet damage boosted 25.0 -> 31.2 (x1.25)
```

The damage line prints for the first 8 boosted hits of a game run. If it does
not appear when you hit a machine, the game did not use the hooked damage path
for that hit.

The first 10 shots and every 100th shot are logged. `(aim)` is the aim point
range; `(fallback)` is the 150 m default when the aim point is not readable.
`dirSign=-1` means the stored shot axis points backward and the drop was
applied to the real forward direction.

## Limits and revert

- The game applies hitscan damage along the shot direction. The mod lowers that
  ray, so hits land where a falling bullet would at the target range. The
  visible tracer uses the same ray and does not fly on a visible curved arc.
- The game stores the shot axis in row 2 of the shot matrix and negates it
  before the hit scan, so the mod checks the axis against the aim point and
  applies the drop to the real forward direction.
- The speed and drop values are gameplay approximations, not a measured
  ballistics table.
- Steam build only. Single-player/offline use only.
- Revert: untick the mod in F8, or delete `ModDev\mods\ballistics\` (built-in
  mods have no deployed files), or remove the loader DLL as usual.
