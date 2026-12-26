#pragma once
// ImprovisedGZ Loader plugin API (C ABI, version 1).
//
// A plugin is a DLL in a folder mod:
//   ModDev\mods\<mod>\mod.json   with "entry": "bin\<name>.dll" and "builtin": "<id>"
//   ModDev\mods\<mod>\bin\<name>.dll
//
// The loader loads every folder mod that has an "entry" key when the game first
// renders a frame, and calls the exported GzModLoad(api) once. The plugin keeps
// the API pointer for its whole life. Check api_version and struct_size before
// you use any field. The plugin may also export GzModUnload() (optional); the
// loader calls it when the game exits.
//
// Mods stay data-only or built-in style: a plugin only runs when the loader
// DLL is installed. Single-player/offline use only.

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define GZMOD_API_VERSION 1u
#define GZMOD_BUILD_UNKNOWN 0
#define GZMOD_BUILD_STEAM 1
#define GZMOD_BUILD_STORE 2
#define GZMOD_MAX_FRAME_CALLBACKS 64

// Frame callback: called once per rendered game frame on the render thread,
// before the loader draws its own menu.
typedef void (*GzModFrameFn)(void* user);

typedef struct GzModApi
{
    // ---- header (always first) ----
    uint32_t struct_size;    // sizeof(GzModApi) of the loader that filled this struct
    uint32_t api_version;    // GZMOD_API_VERSION
    int build;               // GZMOD_BUILD_STEAM or GZMOD_BUILD_STORE
    uintptr_t module_base;   // real load address of GenerationZero_F.exe
    uintptr_t module_offset; // module_base - 0x140000000 (add to RVA-style addresses)
    const char* mod_id;      // folder name of this mod in ModDev\mods (UTF-8)

    // ---- log ----
    // Appends one line to ModDev\logs\mod-loader.log.
    void (*log)(const char* message);

    // ---- mod state ----
    // 1 when the mod id (builtin id or folder name) is enabled in the F8 menu
    // (state\ingame_mods.txt), else 0.
    int (*is_enabled)(const char* mod_id);

    // ---- addresses and memory ----
    // rva + module_offset, for RVA-style addresses (example 0x1406e3b00).
    uintptr_t (*resolve)(uintptr_t rva);
    // 1 when the bytes can be read, else 0 (VirtualQuery based).
    int (*mem_readable)(uintptr_t addr);
    // 1 when the page is executable, else 0.
    int (*mem_executable)(uintptr_t addr);
    // Copy bytes with an exception guard. Returns 1 on success, 0 on fault or bad pointer.
    int (*mem_read)(uintptr_t addr, void* out, size_t size);
    // Copy bytes into game memory with an exception guard. Returns 1 on success.
    int (*mem_write)(uintptr_t addr, const void* in, size_t size);

    // ---- hooks (MinHook) ----
    // hook_create(target, detour, &original): 1 on success. hook_enable(target):
    // 1 on success. hook_disable(target): 1 on success. Always call the original
    // function through the saved pointer unless you replace it on purpose.
    int (*hook_create)(void* target, void* detour, void** original);
    int (*hook_enable)(void* target);
    int (*hook_disable)(void* target);

    // ---- per-frame work ----
    // Registers a frame callback. Returns a handle >= 0, or -1 when the table is full.
    int (*add_frame_callback)(GzModFrameFn fn, void* user);
} GzModApi;

// Plugin entry point. Return 1 when the plugin accepted the API, 0 to reject it
// (the loader then unloads the DLL and logs it). Use GZMOD_PLUGIN_EXPORT.
typedef uint32_t (*GzModLoadFn)(const GzModApi* api);
// Optional plugin exit point. Use GZMOD_PLUGIN_EXPORT.
typedef void (*GzModUnloadFn)(void);

#ifdef __cplusplus
}
#endif

#if defined(_WIN32)
#define GZMOD_PLUGIN_EXPORT extern "C" __declspec(dllexport)
#else
#define GZMOD_PLUGIN_EXPORT extern "C"
#endif
