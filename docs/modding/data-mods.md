# Creating Data Mods (Dropzone Overrides)

- **Status:** Active (written 2026-12-22)
- **Game build:** `17040772` (Steam)

Data mods change files the game loads from `dropzone\`. They do not run code.
Most value edits, asset replacements and graph edits can be data mods.

## 1. How loading works

The game uses a virtual file system (VFS). With the launch option below,
`dropzone\` has highest priority:

```text
--vfs-fs dropzone --vfs-archive archives_win64/initial --vfs-archive archives_win64/supplemental --vfs-archive archives_win64/optional --vfs-fs .
```

A file at `<Game>\dropzone\ai\tuning\scout.aitunec` replaces the same path
inside the game archives at game start. Game archive files are never changed.
To undo a mod, remove its files from `dropzone\` and restore any backups.

## 2. Folder mod layout

```text
ModDev\mods\example_scout_damage_x2\
  mod.json
  files\
    ai\tuning\scout.aitunec
```

`mod.json` example:

```json
{
  "name": "example_scout_damage_x2",
  "title": "Example: Scout Damage x2",
  "version": "1.0",
  "author": "ImprovisedGZ examples",
  "description": "Scout machine damage multiplier 1.0 -> 2.0.",
  "created": "2026-12-19T13:29:56"
}
```

Fields read by the loader:

| Field | Used for |
|---|---|
| `name` | Folder name (match the folder name) |
| `title` | Name shown in F8 menu and Mod Manager |
| `version`, `author` | Shown in the menu |
| `description` | Shown in the menu |
| `builtin` | If present, this is a DLL feature with no files |

The DLL reads a flat JSON object with simple strings. Keep values on one line
and avoid nested objects for `mod.json`.

### Built-in mod example

`ModDev\mods\god_mode\mod.json`:

```json
{
  "name": "god_mode",
  "title": "God Mode (F6)",
  "version": "1.0",
  "author": "ImprovisedGZ",
  "description": "Built-in in-game feature: press F6 to toggle god mode...",
  "builtin": "god_mode"
}
```

The desktop Mod Manager refuses to deploy built-in mods because they have no
files. The F8 menu toggles them, and the state is saved in
`ModDev\state\mods.json` as an `enabled` flag with a `builtin` id.

## 3. Zip mods

A `.zip` in `ModDev\mods\` is also a mod. Supported layouts:

**Layout A - with metadata:**

```text
my_mod.zip
  mod.json
  files\graphs\enemy_set_faction.graphc
  files\textures\...
```

**Layout B - raw VFS tree:**

```text
my_mod.zip
  graphs\enemy_set_faction.graphc
  textures\...
```

Rules:

- `__MACOSX`, `.DS_Store` and `.bak` entries are skipped.
- Unsafe paths with `..` or drive letters are skipped.
- The zip name without `.zip` is the mod name.
- Zip mods are read-only in both managers. Edit the zip, then refresh/reopen.
- A folder mod wins if a folder and a zip have the same name.

## 4. Deploy, backup and state

Two managers exist and share one state file:

| Manager | State | Backups |
|---|---|---|
| Desktop ImprovisedGZ Studio | `ModDev\state\mods.json` (version 2) | `ModDev\backups\<time>-<mod>\...` |
| In-game F8 menu (DLL) | `ModDev\state\mods.json` (same file) | `ModDev\backups\<time>-ingame-<mod>\...` |

`mods.json` stores per mod the `enabled` flag and, for deployed data mods, the
file records (`hash`, `backup`, optional `size` and `deployed_at`). Old
`state\deploy.json` and `state\ingame_mods.txt` files are read once when
`mods.json` does not exist, then migrated to `mods.json`. They stay on disk but
are no longer updated.

Rules enforced by both:

- Enabling copies mod files into `dropzone\` at the VFS path.
- An existing `dropzone` file is backed up before replacement.
- Only one enabled mod may own a path. Conflicts are refused.
- Disabling restores the backup or removes the file that the mod added.
- If a deployed file was changed after deploy, disable refuses unless forced.
- Unknown files in `dropzone\` are never deleted.
- Enabled mods are re-applied at game start by the DLL.
- Changes to files that load at startup apply after a game restart.

**You can use either manager for any mod.** Both read and write the same state
file, so an enable or disable in one manager is seen by the other (refresh or
reopen the desktop app after a change in the F8 menu). Do not change the same
mod in both managers at the same moment while the game is running.

## 5. Finding and editing files

Typical workflow:

1. Find the asset path in the unpacked game files or VFS listing, for example
   `ai/tuning/scout.aitunec` or `graphs/enemy_set_faction.graphc`.
2. Open the matching unpacked file in ImprovisedGZ Studio
   (`ModDev\extracted\game-unpacked\...`).
3. Edit the readable value in the editor.
4. Click **Compile & Save As...** (keeps original) or **Compile & Overwrite
   Original** (makes a `.bak` of the unpacked file).
5. In the Mod Organizer, create/select a mod and click **Add Selected File**.
   The file is copied to `ModDev\mods\<name>\files\<VFS path>`.
6. Enable the mod in a manager.
7. Start the game with the dropzone launch option and test.

New mod from scratch alternative: create the `Mods\<name>\mod.json` and `files\`
folder by hand, then copy your compiled file there.

### Editing limits (current packer)

- ADF: edit numbers, floats, enums, bitfields, hashes, strings (same length or
  shorter), primitive array items and fields of existing connections.
  Adding/removing fields/nodes/array items is not supported.
- RTPC: edit values, strings (same length or shorter), object ids and events.
  Array length and property names must stay the same.
- Textures (`.ddsc`): edit image and compile back. Supported formats: BC1-BC5,
  RGBA8, RG8, R8, RGBA16F. BC7 and cubemaps are not supported.
- ADFB sub-instances (DECA type `adfb`) are read-only exact dumps.
- Havok TAG0, SARC/GFX/OBC/GDC writing and mesh geometry are not supported.

## 6. Good first data mods

| Mod | File(s) changed | What to learn |
|---|---|---|
| `example_companion_medic` | `ai/tuning/companion.aitunec` | Edit floats in an AITune file |
| `example_scout_damage_x2` | `ai/tuning/scout.aitunec` | Edit one damage multiplier |
| `example_hunter_jumps` | `ai/tuning/hunter_class_a..d.aitunec` | Edit several files in one mod |
| `example_rc_signal_range_x2` | `ai/tuning/rc_tick.aitunec` | Two linked tuning values |
| `ai_sharpened` | 28 machine `ai/tuning/*.aitunec` | Smarter machines: memory x1.5, better aim lead (+0.15), cooldowns x0.85, wolf reposition 0.2 -> 0.3, harvester reinforce delay x0.8, dreadnought attack cooldown x0.85 |
| `weapon_parts_crafting` | weapon parts / crafting data | Larger data edit with lists |
| `shader_test_magenta` | `Shaders_F.shader_bundle` | Binary shader bundle replacement |
| `shader_fx` | `Shaders_F.shader_bundle` | Minimal known-good bundle: 5 foliage parallax PS + FXAA sharpen/clarity grade (F8 `shader_tuner`) |
| `foliage_hd` | 179 foliage textures (split `.ddsc` + `.atx1-3` for split originals) | 2x resolution foliage, hay/straw and grass textures built from the real top mip (ddsc + atx chunks), 4096 px cap, mip chain per the game original (`orig mips + 1`, see next row) |
| `terrain_hd` | 88 terrain `.ddsc` textures | 2x terrain layer arrays (diffuse, normal, height, variation, tint) and 64 horizon maps |
| `sky_hd` | 25 sky `.ddsc` textures | 2x cloud, weather, atmosphere and environment-cube textures |
| `weapon_hd` | 811 weapon textures (777 split + 2,042 `.atx`) | 2x weapon, attachment, scope and sight textures (4096 px cap), split `.ddsc` + `.atx1-3` |
| `machines_hd` | 529 machine textures (495 split + 1,282 `.atx`) | 2x enemy machine and companion textures (4096 px cap), split `.ddsc` + `.atx1-3` |
| `world_hd` | 713 world textures (699 split + 1,827 `.atx`) | 2x shared, hp_manmade and vehicle textures (4096 px cap), split `.ddsc` + `.atx1-3` |
| `foliage_hd` | 179 foliage textures (148 split + 148 `.atx`) | 2x foliage textures, split `.ddsc` + `.atx1-3` where the game original was split (converted by `tools/convert_hd_mods_split.py`). Mip count follows the game originals: `orig mips + 1` when the size doubles (4096x2048 / 2048x4096 -> 12 mips, stored 9, `.atx1` = 1024x512 + 2048x1024 mips, `.atx2` = top mip; 4096x4096 -> 13 mips, `.atx3` = top mip), because the game stops the chain when the smaller side reaches 1 px. Deployed: 468 files (179 `.ddsc`, 148 `.atx1`, 112 `.atx2`, 29 `.atx3`) |
| `texture_budgets` | `settings/asset_memory_budgets.bin` | Raise decoded `Texture` `memory_max`/`memory_warning` budgets for HD categories (built by `tools/make_texture_budget_mod.py`) |
| `ddsc_test` | 5 weapon full `.ddsc` | Test mod: Makarov/Volkov grade 1-5 checker diffuse textures with all 13 mips in one `.ddsc` (built by `tools/make_makarov_ddsc_test.py`). Test failed in game: full `.ddsc` did not change the texture; undeployed. |
| `atx_test` | 20 weapon split files | Test mod: Makarov/Volkov grade 1-5 original `.ddsc` + checker `.atx1/.atx2/.atx3` sidecars (built by `tools/make_atx_test_mod.py`). Test passed in game: the checker showed on the Volkov; undeployed. |
| `gz_friendly_robot_faction` | faction data | Faction table behavior |

### Split ATX sidecars and dropzone

The Makarov pistol is the in-game **Volkov** (`wpn_handgun_soviet_01`,
`models/weapons/weapon_soviet_handgun_01`). The Möller PP is a Walther PP and
uses other textures.

Dropzone texture tests on the Volkov:

- Full `.ddsc` (all 13 mips, ATX flag clear) for all 5 grades showed the normal
texture in game (`ddsc_test`, undeployed).
- Split ATX layout for all 5 grades (original `.ddsc` + changed
`.atx1/.atx2/.atx3`, the same layout DECA writes) **passed**: the Volkov showed
the checker in game (`atx_test`, undeployed).

Rule for split weapon textures: write the split `.ddsc` + `.atx1/.atx2/.atx3`
files with the original sizes and the original `.ddsc` header (ATX flag set).
A full `.ddsc` with all mips did not override the visible texture in the
tested case. `tools/make_atx_split_mod.py` converts between full and split
layout byte-for-byte. `tools/convert_hd_mods_split.py` converted the deployed
HD mods that came from split originals (`weapon_hd`, `machines_hd`, `world_hd`,
`foliage_hd`); textures whose game original had all mips inline stay full
`.ddsc`.

Startup cache note (2026-12-26): `SyncAtStartup` used to hash every enabled mod
file and the matching `dropzone` file (about 2x 26 GB with the HD mods) at
every start. Now `state\mods.json` stores the source and target stamp per file
(`src_size`, `src_mtime`, `dst_size`, `dst_mtime`). When both files still match
their stamps, startup sync only reads file metadata and does not read or hash
the files. If a stamp changed, sync falls back to the SHA-256 check and
redeploys or verifies as before. The first start after installing the new DLL
(or after the desktop Mod Manager rewrites a file record) does one full hash
pass to fill the stamps. A separate `patch_win64` archive overlay test with
`--vfs-archive patch_win64` also failed: the game hung during startup. That
folder and its generator were removed.

Guides for some of these:

- [`../user/weapon-parts-crafting.md`](../user/weapon-parts-crafting.md)
- [`../user/shaders.md`](../user/shaders.md)

Example scripts that build mod folders programmatically:

```text
apps/gz-asset-studio/examples/build_example_mods.py
apps/gz-asset-studio/examples/build_weapon_parts_mod.py
apps/gz-asset-studio/examples/build_friendly_robot_mod.py
```

## 7. What data mods cannot do

- They cannot add new code or new behavior that the game does not already
  support. There is no script VM.
- They cannot change engine code or runtime-only state (for example, creating
  a new character AI, invulnerability, or a custom HUD panel).
- They cannot reliably create new entities. `CSpawnSystem` only spawns tags that
  already exist in game resources.
- Split ATX textures need the split layout: original `.ddsc` + changed
  `.atx1/.atx2/.atx3` sidecar files in `dropzone` (verified in game). A full
  `.ddsc` with all mips did not change the visible texture in the tested
  Makarov/Volkov texture. See "Split ATX sidecars and dropzone" above.
- They cannot edit files the engine only loads from archives if no VFS
  override is checked for that asset class.

For those jobs, write a built-in DLL feature. Start with
[`dll-loader.md`](dll-loader.md).
