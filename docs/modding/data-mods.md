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
  "author": "GZ ModDev examples",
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
  "author": "GZ ModDev",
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
| Desktop GZ Asset Studio | `ModDev\state\mods.json` (version 2) | `ModDev\backups\<time>-<mod>\...` |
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
2. Open the matching unpacked file in GZ Asset Studio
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
| `weapon_parts_crafting` | weapon parts / crafting data | Larger data edit with lists |
| `shader_test_magenta` | `Shaders_F.shader_bundle` | Binary shader bundle replacement |
| `gz_friendly_robot_faction` | faction data | Faction table behavior |

Guides for some of these:

- [`../user/weapon-parts-crafting.md`](../user/weapon-parts-crafting.md)
- [`../user/shaders.md`](../user/shaders.md)
- [`../research/weapon-parts-17040772.md`](../research/weapon-parts-17040772.md)
- [`../formats/index.md`](../formats/index.md)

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
- They cannot edit files the engine only loads from archives if no VFS
  override is checked for that asset class.

For those jobs, write a built-in DLL feature. Start with
[`dll-loader.md`](dll-loader.md).
