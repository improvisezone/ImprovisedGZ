# UI mods — starting notes (build 17040772)

- **Status:** notes for future work, 2026-12-19. Nothing implemented.

The user wants to make UI mods at some point. First facts from the unpacked
manifest (89,154 files):

- `.cfx` files: 0 in the extracted manifest (the old assumption that GZ UI is
  Scaleform `.cfx` did not hold for this build). There are 82 `.gfx` files,
  all with generated names under `_unnamed\00000000*.gfx` (type `gfx`, about
  32 KB to 2.8 MB each). No format note yet.
- UI configuration data is in settings, for example
  `settings/ui_settingsscreen_definitions.bin`, `settings/ui_fonts.bin`.
- UI textures: 802 files under `textures\ui\...` (`.ddsc`, already decodable
  and recompilable with GZ Asset Studio), including item/building icons.
- The loader DLL already draws its own ImGui windows, so new HUD/menu panels
  can be added there without touching game UI files (fastest first path).

Possible approaches, easiest first:

1. Texture and text/definition edits through `dropzone` (change UI images,
   screen definitions) with the existing packer.
2. New overlay panels/menus in the loader DLL (ImGui) driven by mod data.
3. Research `.gfx` files and the game's UI runtime if native UI screens need
   replacement; write a format note before editing.

Do not start UI work without new sample research and tests. Keep game archives
untouched and all writes inside `dropzone` with backup/state.
