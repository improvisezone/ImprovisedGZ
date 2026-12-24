# Reverse-Engineering Guide: Finding Functions and Offsets

- **Status:** Active (written 2026-12-22)
- **Game build:** `17040772` (Steam exe)
- **Exe path:** `E:\SteamLibrary\steamapps\common\GenerationZero\GenerationZero_F.exe`

This guide explains how I found the functions, offsets, vtables and recipes used by the loader. I am hoping that this can be useful for those of you who might not have ever taken on reverse engineering software. 

## 1. What you need

| Tool | Use |
| --- | --- |
| Ghidra with JDK 21 | Main static disassembler/decompiler |
| Python 3 with `pefile` and `capstone` | Quick command-line scans (our `cache/tmp/gzre.py`) |
| x64dbg or Cheat Engine | Dynamic checks on an offline test save only |
| GZ Asset Studio + unpacked files | Find asset paths, class/type data, names |
| The loader log | Confirm every hypothesis in the real game |

We keep small helper scripts in `ModDev\cache\tmp\`:

- `gzre.py` - load the PE, disassemble, read strings, dump vtables, find xrefs and callers.
- `clsre.py` - find RTTI type descriptors and vtables by class name.
- Many topic scripts (`d_*.py`, `dmg*.py`, `ray*.py`, ...). Treat them as scratch notes; they are local and not part of the mod.

Run a script from the **workspace root** (`\SteamLibrary\steamapps\common\GenerationZero`) so `GenerationZero_F.exe` and `ModDev\...` paths resolve:

```
ModDev/cache/venv-deca/Scripts/python.exe ModDev/cache/tmp/gzre.py dis 1409F3B80 200
ModDev/cache/venv-deca/Scripts/python.exe ModDev/cache/tmp/gzre.py xref 142adea38
ModDev/cache/venv-deca/Scripts/python.exe ModDev/cache/tmp/gzre.py callers 1409F3B80
ModDev/cache/venv-deca/Scripts/python.exe ModDev/cache/tmp/gzre.py vt 141B96AF0 20
ModDev/cache/venv-deca/Scripts/python.exe ModDev/cache/tmp/clsre.py CNetworkPlayerManager
```

`gzre.py` 

features:

| Command | Prints |
| --- | --- |
| `dis <hexaddr> [size]` | Disassembly with resolved strings and call targets |
| `vt <hexaddr> [count]` | Vtable function pointers |
| `xref <hexaddr> [max]` | Instructions that reference an address or RIP-relative global |
| `callers <hexaddr> [max]` | Direct `call` instructions that target a function |

## 2. PE and address basics

- 64-bit Windows PE. Preferred image base: `0x140000000`.
- An absolute address `0x1409F3B80` is `base + RVA 0x9F3B80`. If the exe loads at another base, add `offset = actualBase - 0x140000000`.
- The game code is in `.text`. Globals and manager slots live in `.data`/`.bss`.
- Code sections are `PAGE_EXECUTE_READ`; writing goes through the loader only when absolutely needed, and never to game code.
- Steam and Store builds have different addresses. Some functions exist in both with a small shift. The loader has both tables where known.

## 3. A normal research loop

1. **Start from a string, a value or a known API.** Example: find `"Avalanche Engine"` for build sanity; find logs or HUD strings like `(%d%s)` and `(%.2f%s)` near the marker code.
2. **Find references.** Use `xref` on the string address or a global slot. `gzre.py dis` shows string annotations inline.
3. **Identify the function.** Look at its prologue, arguments (`rcx`, `rdx`, `r8`, `r9`), calls, and return value.
4. **Find callers and check the recipe.** A call site tells you the exact object layout, vtable values, offsets and argument order the game uses.
5. **Name the class with RTTI.** `clsre.py ClassName` finds vtables from the RTTI type descriptor (`.?AVClassName@@`). Match the vtable address you see in the disassembly.
6. **Map the struct from a constructor or capture code.** Look for stores like `mov [rcx+0x130], al` to learn field offsets and sizes.
7. **Write a small test in the loader.** Add log lines and guarded reads.
8. **Run the game and read the log.** Confirm values change as expected. Update the reference table and mark it verified.

Never assume a structure from one call site. Check two or three callers before you write through a pointer.

## 4. RTTI and vtables

MSVC RTTI (runtime type information) stores a type descriptor string such as `.?AVCNetworkPlayer@@`. `clsre.py`:

1. finds the type descriptor string and its `TypeDescriptor` (`-16` bytes),
2. finds the CompleteObjectLocator that points to it,
3. finds the vtable pointer that points to the locator (`+8`),
4. prints the first 24 vtable entries and their first instructions.

We used this to identify classes and to confirm object pointers before writes (for example `CLootCrate` vtable `0x141C26F18`, `CControlPoint` vtable `0x141CDA068`).

A vtable is an array of 8-byte function pointers. Virtual call `vt[0x18]` means `*(vtable + 0x18)` (index 3). If an object holds a pointer to a shared base (`obj + 0x10`), add/subtract that offset carefully. Example from our code: `CNetworkPlayer::m_playerPtr` points 0x10 bytes into the `CPlayer` object, so the object base is `m_playerPtr - 0x10`.

## 5. Reconstructing call recipes

This is probably the hardest bit for me atleast, an llm can come in handy here but also its fun to learn and practice. 

### 5.1 Example: `CBulletWeaponBase::Fire`

We knew the full fire path through the weapon vtable (slot 44) and the direct function at `0x14074CAD0`. Callers and the shooting code showed:

- `weaponItem` is the `CBulletWeaponBase` item object,
- fire parameters are a stack struct with a pointer to `item + 0x6C0`,
- the direct fire helper takes `(weaponItem, fireParams)`.

The loader hooks the full path with `MH_CreateHook` and validates its prologue: `48 8B C4 56 57 41 54 41 56 41 57 48 81 EC B0 00`.

### 5.2 Example: `CNetworkPlayerManager::AddPlayer`

I found the function at `0x1409eb040` by following the player-spawn path, which we identified first (take what you can get, nothing you assume is worthless, just verify, because this is how we get closer to the desired behavior), and by finding a unique byte pattern:

```
kAddNetPlayerSig:
40 88 AB 31 01 00 00 48 8D 4B 1C 41 B8 FF 00 00 00 48 8B D6 FF 15
```

This pattern has no relative addresses, so the loader can scan `.text` for it in the Store build or after small updates. The loader validates both the pattern and the function prologue before calling.

From the disassembly we learned:

- `name` is copied to `+0x1C` (18-byte profile name),
- `+0x130 = isLocal`,
- `+0x131 = a4`,
- `+0x120` starts as `0xFF` (not `0`),
- the new object is appended at `m_remotePlayers[count]`, count at `+0x60`,
- the function refuses when count == 4.

### 5.3 Example: `SpawnPlayer` network id

First attempt passed `netId = 0`. Result: `CPlayer` and `CCharacter` existed, but `charNetId = 0xFFFFFFFF` and `comp = null`. The reason came from the entity-loaded handler `0x1409ed860` and the helper `0x1409eb150(netPlayer, netId)`: with `netId = 0` it looked for an existing network component with id 0 and found none, then skipped enabling the character.

Passing `netId = 0xFFFFFFFF` made the helper take its "new id" branch and create a component. The character became visible and movable. This is a good example of why the log must print pointer/state fields, not just success.

### 5.4 Example: physics raycast

We started with `CPhysicsSystem::Raycast` at `0x140213F10`. A null filter or wrong vtable gave odd results or exceptions. We disassembled real callers (`0x140725850`, `0x140678fb0`, `0x14067913d`) and copied the exact setup:

```
ray:     base[3] at +0, direction/length vector[3] at +0x0C
request: vtable A at +0 -> sub-init(req+0x18) -> req-init(req) -> vtable B
filter:  ctor -> vtable -> ignored object at +0xD0
result:  hit fraction at req+0x14
```

The rule: **copy the caller recipe exactly**. Do not guess the object layout or skip setup steps.

### 5.5 Example: HUD marker hiding

We disassembled `0x140C23EF0` and found two checks on the same field:

- `0x140C241E7`: `cmp byte ptr [rsi+0x130], 0 / je ...` (chooses the local player's name string),
- `0x140C24893`: `cmp byte ptr [rsi+0x130], 0 / jne 0x140C24E5C` (skips the marker for local players).

So setting `m_isLocal` to 1 only during the HUD call removes the marker without removing the peer from the player list. This is a clean temporary state hook. Always restore the field before returning.

## 6. Reading disassembly without a decompiler

Look for these patterns:

| Assembly | Meaning |
| --- | --- |
| `mov [rcx+0xNN], eax` | Store field at `this + 0xNN` |
| `mov rax, [rcx+0xNN]` | Load pointer field |
| `lea rdx, [rcx+0xNN]` | Address of embedded field/subobject |
| `cmp dword ptr [rcx+0x60], 4` | List cap of 4 |
| `movzx eax, byte ptr [rbx+0x130]` | Byte flag (`isLocal`, peer id, flags) |
| `call qword ptr [rax+0x18]` | Virtual call, vtable index 3 |
| `mov rax, [rip+0x... ]` | Global pointer or singleton slot |
| `movdqu [rcx+0x3AA8], xmm0` | Copy 16-byte matrix row into character |

MSVC x64 argument registers:

1. `rcx` (this)
2. `rdx`
3. `r8`
4. `r9`
- floats/doubles in `xmm0`..`xmm3` when the argument position is floating point
- extra arguments on the stack: `[rsp+0x28]`, `[rsp+0x30]`, ...
- return value in `rax` (or `xmm0`; `al` for bool)

C++ member functions use `__fastcall` in MinHook typedefs on x64, even though the calling convention is the standard x64 convention. Match the number and types of arguments exactly; extra/missing arguments corrupt registers or the stack.

## 7. Prologue signatures and pattern scanning

To validate a function at load:

1. Take the first 9-16 bytes of the function from disassembly.
2. Store them in a `const uint8_t ...Prologue[]`.
3. At load, check `MemOk(addr, true)` and `BytesMatch(addr, prologue, size)`.
4. If it fails, log a message and disable that feature. Do not hook.

A prologue byte check is not proof of function identity, but combined with the exact build address it catches updates and wrong builds. For a build-agnostic scan, use a longer unique pattern with no relative addresses (like `kAddNetPlayerSig`) and verify the prologue too.

## 8. Dynamic testing and logs

Use the log as a lab notebook:

- Log the pointer values you read and the state before/after each call.
- Log first N occurrences and then rate-limit (for example every 500th call).
- Add explicit state checks (`count 1->2`, `slot == pointer`, `read back ok`).
- If a call returns success but nothing happens in game, log the object fields that the next step needs (`charNetId`, `comp`, `visible` flags).
- If the game crashes, read the last log lines. Add logs one step earlier to narrow the crash point.
- Test one layer at a time: spawn -\> visible body -\> movement -\> weapon -\> damage -\> AI.

Use x64dbg for a live breakpoint only when logs cannot answer the question (for example, which branch was taken). Keep saves dedicated and offline.

## 9. Common traps

| Trap | What happens | Fix |
| --- | --- | --- |
| Wrong struct offset | Silent wrong value or crash | Verify with two callers; use known field |
| Wrong vtable (before/after init) | Raycast fails or exception | Copy exact order from a real caller |
| Null controller passed to game function | Crash right after log line | Check pointer first, wait and retry |
| Permanent `isLocal = 1` | Peer id/state breaks | Change only during HUD call, restore |
| Cache character pointer | Use-after-respawn or level change | Re-read from manager each tick |
| Spawn before network entry | SpawnPlayer accepts, no body | AddPlayer first, count/read-back check |
| `netId = 0` | Character exists but hidden | Pass `0xFFFFFFFF` for new component |
| 4th peer spawn when list full | AddPlayer returns null | Move one peer out of list |
| Hidden peer + robot aggro | Robots stay dormant near peer | Keep peer in player list |
| Fail-open raycast | Shooting through walls | Only `kRayClear` is valid; unknown blocks |
| Ignoring list order/limits | Corrupt count, lost entries | Always read/verify slots and count |
| Reading `m_playerPtr` as object base | Offset by 0x10 wrong | Subtract `0x10` (points into CPlayer) |
| Assuming a function exists in Store build | Wrong hook/address | Check `steam` and validate bytes |

## 10. Documentation and ethics

- Record every new address with build id, how it was found, and confidence.
- Record failed attempts. The 0.9.x research log lists many; they save hours.
- Keep extracted game data and disassembly dumps local. Do not commit large chunks of game data or exe dumps in docs.
- Use addresses only for offline modding. Do not build online cheats, DRM bypasses or anti-cheat evasion.
- Re-test after every game update. Never ship a build that silently hooks unvalidated bytes.
