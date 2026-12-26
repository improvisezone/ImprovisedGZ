# Build-Along Guide: A New Built-in DLL Feature

> **Plugin route (loader 0.9.123+):** for a small feature, prefer a plugin DLL
> over editing the loader. See [`../dll-loader.md`](../dll-loader.md) section 10,
> the API header `apps/gz-mod-loader/include/gzmod/gzmod_api.h`, and the worked
> example `apps/gz-mod-loader/plugins/god_mode/god_mode.cpp`. A plugin needs only
> `mod.json` with `"entry": "bin/<name>.dll"` and a `GzModLoad(api)` export.
> Use this guide when the feature needs the menu, hooks owned by another feature,
> or code inside `gz_ai.cpp`.

- **Status:** Active (written 2026-12-22)
- **Game build:** `17040772` (Steam)
- **Goal:** add a small built-in mod called `debug_player_pos` that logs the
  local player's world position every 2 seconds when enabled in the F8 menu.
  Then add a MinHook detour and a hotkey.

This guide uses only addresses and offsets already verified in our loader. It
needs no game code patching and makes no writes to the game.

## 1. Create the built-in mod folder

Make `ModDev\mods\debug_player_pos\mod.json`:

```json
{
  "name": "debug_player_pos",
  "title": "Debug: Player Position Log",
  "version": "1.0",
  "author": "You",
  "description": "Built-in example: logs the local player position every 2 s while enabled.",
  "builtin": "debug_player_pos"
}
```

The `builtin` id `debug_player_pos` is how C++ code tests the on/off state.
No `files\` folder is needed.

## 2. Write the feature

Create `apps\gz-mod-loader\src\gz_debugpos.hpp`:

```cpp
#pragma once
#include <cstdint>

bool DebugPosInit(uintptr_t offset, bool steam);
void DebugPosOnFrame();
```

Create `apps\gz-mod-loader\src\gz_debugpos.cpp`:

```cpp
#include "gz_debugpos.hpp"
#include "gz_mods.hpp"
#include "log.hpp"

#include <Windows.h>
#include <cstdio>

namespace {

const uintptr_t kSteamNetMgr = 0x142adea38ULL;
const uintptr_t kStoreNetMgr = 0x142bec088ULL;
const uintptr_t kOffLocalPlayer = 0x68;       // CNetworkPlayerManager::m_LocalPlayer
const uintptr_t kOffCharacter = 0x150;        // CNetworkPlayer::m_characterPtr
const uintptr_t kOffWorldMatrix = 0x3AA8;     // CCharacter::m_worldMatrix
const uintptr_t kOffPosInMatrix = 0x30;       // translation x,y,z in the matrix

uintptr_t g_netMgrSlot = 0;
bool g_ready = false;
uint64_t g_lastLogMs = 0;

bool SafePtr(uintptr_t addr, void*& out)
{
    out = nullptr;
    if (addr < 0x10000)
        return false;
    __try {
        out = *reinterpret_cast<void* volatile*>(addr);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
    return reinterpret_cast<uintptr_t>(out) >= 0x10000;
}

bool MemReadable(uintptr_t addr)
{
    MEMORY_BASIC_INFORMATION mbi{};
    if (!VirtualQuery(reinterpret_cast<LPCVOID>(addr), &mbi, sizeof(mbi)))
        return false;
    if (mbi.State != MEM_COMMIT)
        return false;
    return (mbi.Protect & PAGE_NOACCESS) == 0 &&
           (mbi.Protect & PAGE_GUARD) == 0;
}

bool ReadBytes(uintptr_t addr, void* out, size_t n)
{
    if (!MemReadable(addr) || !MemReadable(addr + n - 1))
        return false;
    __try {
        std::memcpy(out, reinterpret_cast<const void*>(addr), n);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
    return true;
}

} // namespace

bool DebugPosInit(uintptr_t offset, bool steam)
{
    g_ready = false;
    g_netMgrSlot = (steam ? kSteamNetMgr : kStoreNetMgr) + offset;
    if (!MemReadable(g_netMgrSlot))
    {
        LogLine("DebugPos disabled: net player manager slot is not readable");
        return false;
    }
    g_ready = true;
    LogLine("DebugPos ready");
    return true;
}

void DebugPosOnFrame()
{
    if (!g_ready)
        return;
    if (!Store().IsBuiltinEnabled("debug_player_pos"))
        return;
    uint64_t now = GetTickCount64();
    if (now - g_lastLogMs < 2000)
        return;
    g_lastLogMs = now;

    void* mgr = nullptr;
    void* localNp = nullptr;
    void* character = nullptr;
    if (!SafePtr(g_netMgrSlot, mgr) || !mgr)
        return;
    if (!SafePtr(reinterpret_cast<uintptr_t>(mgr) + kOffLocalPlayer, localNp) || !localNp)
        return;
    if (!SafePtr(reinterpret_cast<uintptr_t>(localNp) + kOffCharacter, character) || !character)
        return;

    float pos[3] = {0, 0, 0};
    if (!ReadBytes(reinterpret_cast<uintptr_t>(character) + kOffWorldMatrix + kOffPosInMatrix,
                   pos, sizeof(pos)))
        return;

    char buf[160];
    std::snprintf(buf, sizeof(buf), "DebugPos: player=(%.1f, %.1f, %.1f)",
                  pos[0], pos[1], pos[2]);
    LogLine(buf);
}
```

This uses known offsets only:

- manager instance pointer at `0x142adea38` (Steam),
- local `CNetworkPlayer*` at manager `+0x68`,
- character pointer at `CNetworkPlayer+0x150`,
- world matrix at `CCharacter+0x3AA8`, translation at `+0x30`.

## 3. Wire it into the loader

Edit `src/overlay.cpp`:

1. Add the include near the other feature headers:

```cpp
#include "gz_debugpos.hpp"
```

2. In `OverlayInitHooks()`, after `AiInit(offset, steam);`:

```cpp
DebugPosInit(offset, steam);
```

3. In `FlipCallback()`, after `AiOnFrame();`:

```cpp
DebugPosOnFrame();
```

4. Add the source to `CMakeLists.txt` target `xinput9_1_0`:

```cmake
    src/gz_debugpos.cpp
```

`MH_Initialize()` runs later in `OverlayInitHooks()`. That is why features that
create hooks install them lazily from their per-frame function, not from
`Init()`.

## 4. Build and test

```bash
cd ModDev/apps/gz-mod-loader
cmake --build build --config Release --target xinput9_1_0
```

Close the game, install the DLL to `<Game>\xinput9_1_0.dll`, start the game,
press **F8**, tick **Debug: Player Position Log**, then check the log:

```bash
grep "DebugPos:" ModDev/logs/mod-loader.log | tail
```

Expected line every 2 seconds:

```text
DebugPos: player=(1234.5, 20.1, -567.8)
```

Turn the checkbox off and confirm the line stops.

## 5. Add a MinHook detour

Now add a read-only hook on `CNetworkPlayerManager::FindPlayer` (Steam
`0x1409F3B80`) to count lookups. First read the real detour in
`gz_ai.cpp` (`FindNetPlayerDetour`). The pattern is always:

```cpp
using FindPlayerFn = void*(__fastcall*)(void* mgr, uint8_t peerId);
FindPlayerFn g_findOrig = nullptr;
uintptr_t g_findAddr = 0;
bool g_findHookTried = false;

void* __fastcall FindPlayerDetour(void* mgr, uint8_t peerId)
{
    // before the call, optional
    void* result = g_findOrig ? g_findOrig(mgr, peerId) : nullptr;
    // after the call, optional
    return result;
}
```

Add address validation in `DebugPosInit()`:

```cpp
const uintptr_t kSteamFindNetPlayer = 0x1409F3B80ULL;
const uint8_t kFindPrologue[] = {0x44, 0x8B, 0x49, 0x60, 0x33, 0xC0, 0x45, 0x85, 0xC9};
// ...
uintptr_t a = kSteamFindNetPlayer + offset;
if (steam && MemExecutable(a) && BytesEqual(a, kFindPrologue, sizeof(kFindPrologue)))
    g_findAddr = a;
else
    LogLine("DebugPos: FindPlayer address not valid (bytes mismatch)");
```

Install it from the per-frame function, once:

```cpp
if (!g_findHookTried)
{
    g_findHookTried = true;
    if (g_findAddr &&
        MH_CreateHook(reinterpret_cast<LPVOID>(g_findAddr),
                      reinterpret_cast<LPVOID>(&FindPlayerDetour),
                      reinterpret_cast<LPVOID*>(&g_findOrig)) == MH_OK &&
        MH_EnableHook(reinterpret_cast<LPVOID>(g_findAddr)) == MH_OK)
        LogLine("DebugPos: FindPlayer hook on");
    else
        LogLine("DebugPos: FindPlayer hook failed");
}
```

Rules for hooks:

- Match the calling convention and argument types of the original function.
  On x64 Windows, pointer/integer arguments are in `rcx`, `rdx`, `r8`, `r9`;
  floats can be in `xmm0`..`xmm3`.
- The return type must match, including `bool` as `uint8_t` if the original
  only writes `al`.
- Always call the saved original through the trampoline (`g_findOrig`) unless
  you deliberately replace the function.
- Never call `MH_CreateHook` on unvalidated bytes. A wrong address can crash
  or corrupt game code.
- Log success and failure once. Do not install the same hook every frame.
- If you temporarily modify game state for the duration of a call (the HUD
  marker hook does this), save the old value and restore it before returning.

## 6. Add a hotkey

In `overlay.cpp` `WndProc()` there is a key dispatch block. Add a key that
toggles your built-in mod through `ModStore`:

```cpp
if (msg == WM_KEYDOWN && wParam == VK_F7)
{
    if ((lParam & 0x40000000) == 0)
    {
        ModStore& store = Store();
        bool on = store.IsBuiltinEnabled("debug_player_pos");
        std::string msgText;
        bool ok = store.SetEnabled("debug_player_pos", !on, msgText);
        LogLine(std::string("Hotkey F7: ") + (ok ? msgText : "failed"));
        if (g.visible)
        {
            RefreshMods();
            SetStatus(msgText, !ok);
        }
    }
    return 1;
}
```

The state is saved by `SetEnabled` in `state\mods.json` (the shared mod state
file; old `state\ingame_mods.txt` is migrated once).

## 7. Calling a game function safely

If your feature must call a game function:

1. Validate the function address is executable and matches a short prologue.
2. Validate input pointers (`>= 0x10000`, readable, fields match).
3. Call inside `__try/__except`.
4. Read back any changed field and log it.
5. Return failure without writing if validation fails.

Example of a real call with exception guard:

```cpp
float res = 0.0f;
__try {
    res = g_animalDamage(health, 25.0f, false);
} __except (EXCEPTION_EXECUTE_HANDLER) {
    LogLine("Damage call raised an exception");
    return false;
}
```

Never call a game function from `DllMain`. Do it from the render frame hook or
a validated game callback.

## 8. Checklist

- [ ] `mod.json` has `"builtin": "<id>"` and no `files\` entries needed
- [ ] New `.cpp` is in `CMakeLists.txt`
- [ ] Init called after build detection in `OverlayInitHooks()`
- [ ] Frame call placed in `FlipCallback()`
- [ ] Addresses validated and failures logged
- [ ] Hook installed once, original called through trampoline
- [ ] No game archives changed
- [ ] Built and installed while game was closed
- [ ] Tested in single-player
