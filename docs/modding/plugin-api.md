# ImprovisedGZ Loader Plugin API (v1)

- **Status:** Active (written 2026-12-26)
- **Game build:** `17040772` (Steam and Microsoft Store columns where known)
- **Loader version:** `0.9.217`
- **Header:** `apps/gz-mod-loader/include/gzmod/gzmod_api.h` (shipped in the package as
  `docs/modding/reference/gzmod_api.h`)
- **Worked example:** `apps/gz-mod-loader/plugins/god_mode/god_mode.cpp`

A **plugin** is a DLL inside a folder mod. It runs inside the game only while the
ImprovisedGZ Loader DLL (`xinput9_1_0.dll`) is installed. It needs no source code
from the loader; it includes only `gzmod/gzmod_api.h`.

## 1. Mod folder layout

```text
ModDev\mods\<mod_id>\
  mod.json                 "builtin": "<mod_id>", "entry": "bin/gz_<name>.dll"
  bin\gz_<name>.dll        the plugin DLL
  files\...                optional data files (VFS paths)
```

`mod.json` example:

```json
{
  "name": "my_plugin",
  "title": "My Plugin",
  "version": "1.0",
  "author": "you",
  "description": "What the plugin does. Single-player/offline use only.",
  "builtin": "my_plugin",
  "entry": "bin/gz_my_plugin.dll"
}
```

- The loader reads `entry` from every folder mod. Zip mods cannot ship plugins.
- The file name in `entry` must match the DLL file under `bin\`.
- Use only lowercase letters, digits and `_` in the mod id. Keep `bin\` to one DLL.
- To share a plugin mod, share only `mod.json` and the DLL (or a zip of the mod folder
  without game-derived data files).

## 2. Loading and unloading

1. The game starts with the loader DLL installed.
2. On the first rendered frame, the loader scans `ModDev\mods` and loads every plugin
   DLL with `LoadLibrary`. It does not load plugins from `DllMain`, so the Windows
   loader lock is never held.
3. The loader calls the exported `GzModLoad(const GzModApi* api)` once.
4. The plugin checks `api_version` and `struct_size`, then returns `1` to accept the
   API. Any other value (or a missing export) makes the loader unload the DLL and log
   the event.
5. The plugin keeps the `GzModApi*` pointer for its whole life. The struct and its
   strings stay valid until the game exits. Do not keep pointers beyond `GzModUnload`.
6. On game exit the loader calls the optional export `GzModUnload()` (if present), then
   unloads the DLL.

Required exports (use `GZMOD_PLUGIN_EXPORT` from the header):

```cpp
GZMOD_PLUGIN_EXPORT uint32_t GzModLoad(const GzModApi* api);
GZMOD_PLUGIN_EXPORT void GzModUnload(void);   // optional
```

The loader logs `Plugins:` lines for load, reject and unload events. Check
`<Game>\ModDev\logs\mod-loader.log`.

## 3. `GzModApi` reference

Define `GZMOD_API_VERSION 1u` in the header. Always check the two header fields
before any other field so a newer loader stays compatible with an older plugin.

### Header fields

| Field | Type | Use |
|---|---|---|
| `struct_size` | `uint32_t` | `sizeof(GzModApi)` of the loader. Check it is at least the size you need. |
| `api_version` | `uint32_t` | Must equal `GZMOD_API_VERSION` (1). |
| `build` | `int` | `GZMOD_BUILD_STEAM` (1) or `GZMOD_BUILD_STORE` (2). `GZMOD_BUILD_UNKNOWN` (0) if unknown. |
| `module_base` | `uintptr_t` | Real load address of `GenerationZero_F.exe`. |
| `module_offset` | `uintptr_t` | `module_base - 0x140000000`. Add this to RVA-style addresses. |
| `mod_id` | `const char*` | Folder name of this mod in `ModDev\mods` (UTF-8). |

### Functions

| Function | Signature | Returns / notes |
|---|---|---|
| `log` | `void log(const char* message)` | Appends one line to `ModDev\logs\mod-loader.log`. |
| `is_enabled` | `int is_enabled(const char* mod_id)` | 1 when the mod id is enabled in the F8 menu, else 0. Use your own `mod_id` to follow the On checkbox. |
| `resolve` | `uintptr_t resolve(uintptr_t rva)` | `rva + module_offset`. Use for RVA-style addresses such as `0x1406e3b00`. |
| `mem_readable` | `int mem_readable(uintptr_t addr)` | 1 when the bytes can be read, else 0 (`VirtualQuery`). |
| `mem_executable` | `int mem_executable(uintptr_t addr)` | 1 when the page is executable, else 0. |
| `mem_read` | `int mem_read(uintptr_t addr, void* out, size_t size)` | Exception-guarded copy. Returns 1 on success, 0 on fault or bad pointer. |
| `mem_write` | `int mem_write(uintptr_t addr, const void* in, size_t size)` | Exception-guarded copy into game memory. Returns 1 on success. |
| `hook_create` | `int hook_create(void* target, void* detour, void** original)` | MinHook wrapper. Returns 1 on success and stores the trampoline in `*original`. |
| `hook_enable` | `int hook_enable(void* target)` | Enables a created hook. Returns 1 on success. |
| `hook_disable` | `int hook_disable(void* target)` | Disables a created hook. Returns 1 on success. |
| `add_frame_callback` | `int add_frame_callback(GzModFrameFn fn, void* user)` | Registers `fn(user)` once per rendered frame. Returns a handle `>= 0`, or `-1` when the table (64 callbacks) is full. |

### Constants

| Name | Value | Meaning |
|---|---|---|
| `GZMOD_API_VERSION` | `1u` | Plugin API version |
| `GZMOD_BUILD_UNKNOWN` | `0` | Build not detected |
| `GZMOD_BUILD_STEAM` | `1` | Steam build |
| `GZMOD_BUILD_STORE` | `2` | Microsoft Store build |
| `GZMOD_MAX_FRAME_CALLBACKS` | `64` | Frame callback table size |

## 4. Threading and callbacks

- `GzModLoad` and `GzModUnload` run on the thread that loads or unloads the plugin.
- Frame callbacks run on the render thread, once per rendered game frame, before the
  loader draws its own F8 menu. Do not block the render thread: no file dialogs, no
  sleeps, no long loops.
- A callback that raises an exception is logged and disabled by the loader. Still write
  your own guards and return early on bad data.
- Do not call game functions from `DllMain`. Do per-frame work only in a frame callback.

## 5. Minimal plugin example

```cpp
#include "gzmod/gzmod_api.h"

#include <cstdint>

namespace {
const GzModApi* g_api = nullptr;

void OnFrame(void*)
{
    if (!g_api || !g_api->is_enabled(g_api->mod_id))
        return;
    // Do guarded per-frame work here with g_api->mem_read / mem_write / hooks.
}
}  // namespace

GZMOD_PLUGIN_EXPORT uint32_t GzModLoad(const GzModApi* api)
{
    if (!api || api->api_version != GZMOD_API_VERSION || api->struct_size < sizeof(GzModApi))
        return 0;
    g_api = api;
    if (api->add_frame_callback(OnFrame, nullptr) < 0)
    {
        api->log("my_plugin: frame callback table full");
        return 0;
    }
    api->log("my_plugin: loaded");
    return 1;
}

GZMOD_PLUGIN_EXPORT void GzModUnload(void)
{
    if (g_api)
        g_api->log("my_plugin: unloaded");
}
```

## 6. Build

With Visual Studio 2022 (C++ desktop workload) and its CMake, from a checkout of the
loader source:

```bash
cmake -S apps/gz-mod-loader -B build -G "Visual Studio 17 2022" -A x64
cmake --build build --config Release --target gzmod_god_mode
```

Plugin targets in `apps/gz-mod-loader/CMakeLists.txt` link only `include` and produce a
DLL in `dist/plugins`. Copy the DLL to `ModDev\mods\<mod_id>\bin\`. No loader headers
other than `gzmod/gzmod_api.h` are needed. An external project can compile with:

```text
cl /LD /O2 /EHsc /I include my_plugin.cpp /link /OUT:gz_my_plugin.dll
```

Close the game before replacing a DLL. A plugin only loads at game start; restart the
game after you add or change a plugin.

## 7. Addresses and build changes

The API gives addresses and memory helpers. It does not hide the game build from you.

- Addresses from this project apply to build `17040772` only. See
  [`reference/addresses-17040772.csv`](reference/addresses-17040772.csv),
  [`reference/steam-17040772.md`](reference/steam-17040772.md) and
  [`reference/symbols.md`](reference/symbols.md).
- Check `api->build` and validate every address before you use it:
  `mem_executable(addr)`, `mem_readable(addr)`, then read a short prologue and compare.
- Log one clear message and disable the feature when a check fails.
- Prefer RVA-style addresses with `resolve(rva)`. Never hard-code absolute pointers.
- Follow [`best-practices.md`](best-practices.md) for validation, hooks, backups and
  testing.

## 8. Relationship to built-in features

The loader also has built-in features compiled into `xinput9_1_0.dll` (see
[`dll-loader.md`](dll-loader.md)). Plugins are the safer path for mod authors: they use
the same API, load at runtime, and fail cleanly when the game build changes. Use the
API header in this package; do not depend on loader-internal headers unless you are
contributing to the loader source itself.
