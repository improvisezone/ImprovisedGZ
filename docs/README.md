# ImprovisedGZ Documentation

Guides and reference for modders using the ImprovisedGZ Loader and ImprovisedGZ Studio.

| Section | Contents |
|---|---|
| [`modding/`](modding/README.md) | Start here: setup, data mods, plugin API, best practices, loader internals, guides, addresses, troubleshooting |
| [`user/`](user/README.md) | Guides for built-in mods and features: Ballistics, Debug Visuals, Loot Scatter, shaders, fog, weapon parts crafting |
| [`formats/`](formats/README.md) | File format specifications: TAB/ARC archives, `.graphc` script graphs, shader bundle, format census |

Useful starting points:

- [`modding/plugin-api.md`](modding/plugin-api.md) - ImprovisedGZ Loader plugin API: `GzModApi` fields, exports, lifecycle, example
- [`modding/best-practices.md`](modding/best-practices.md) - safe mod making: validation, hooks, backups, undo, testing, sharing
- [`modding/getting-started.md`](modding/getting-started.md) - install, build from source, Steam launch option, logs
- [`modding/data-mods.md`](modding/data-mods.md) - folder mods, zip mods, deploy/backup/state rules
- [`modding/dll-loader.md`](modding/dll-loader.md) - loader DLL, overlay, mod store, hooks, built-in features
- [`modding/guides/creating-a-dll-feature.md`](modding/guides/creating-a-dll-feature.md) - worked example of a new built-in feature
- [`modding/guides/creating-an-ai-peer.md`](modding/guides/creating-an-ai-peer.md) - AI companion NPC guide
- [`modding/reference/steam-17040772.md`](modding/reference/steam-17040772.md) - verified build `17040772` addresses and offsets
- [`modding/reference/addresses-17040772.csv`](modding/reference/addresses-17040772.csv) - full hex address dictionary (pointers, singletons, functions, vtables)
- [`modding/reference/symbols.md`](modding/reference/symbols.md) - build symbol table and address override JSON for game updates
- [`modding/reference/gzmod_api.h`](modding/reference/gzmod_api.h) - plugin API C header (copy into your plugin project)
- [`formats/README.md`](formats/README.md) - format specs index and census
- [`modding/troubleshooting.md`](modding/troubleshooting.md) - failure modes, logs and recovery

All addresses apply to game build `17040772` (Steam) only. Test mods on a dedicated save
in single-player/offline mode.
