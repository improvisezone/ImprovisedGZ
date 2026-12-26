# Modding Best Practices

- **Status:** Active (written 2026-12-26)
- **Game build:** `17040772` (Steam)
- **Loader version:** `0.9.217`

Practical rules that keep mods and plugins safe, reversible and easy to debug. Read
[`README.md`](README.md) for the safety rules and [`getting-started.md`](getting-started.md)
for the setup and test loop.

## 1. Pick the safest mod type

| You want to... | Use | Why |
|---|---|---|
| Change game data or assets | Data mod (`files\<VFS path>` in `dropzone\`) | No code runs; undo by disabling the mod |
| Add new game behaviour or a hotkey | Plugin DLL with the plugin API ([`plugin-api.md`](plugin-api.md)) | Loads at runtime, fails cleanly on build change |
| Work on the loader itself | Built-in feature in the loader source | Only for core features shipped in `xinput9_1_0.dll` |

Do not put game code into data mods. Data mods stay files. Runtime changes belong in a
plugin or the loader.

## 2. Data mods

- Keep one VFS path per file. Use the exact lower-case VFS path under `files\`.
- Use `mod.json` fields `name`, `title`, `version`, `author`, `description`; add
  `"builtin"` or `"entry"` only for loader features and plugins.
- Test with a dedicated save. Never test a first build on a save you care about.
- Enable and disable through ImprovisedGZ Studio Mod Manager or the F8 menu. Both share
  `ModDev\state\mods.json`; refresh the Studio window after an F8 change.
- Deploy sends a backup to `ModDev\backups\` first. Undeploy restores backups and removes
  only files recorded in state. Never delete unknown files in `dropzone\`.
- Some mods need a game restart to take effect (data files and AI tuning). Say so in
  `mod.json` and in your description.
- Do not ship unpacked or decoded game files in a mod. Share only your override files.

## 3. Loader plugins

- Include only `gzmod/gzmod_api.h`. Do not call loader internals.
- Check `api_version` and `struct_size` in `GzModLoad`. Return `0` on mismatch or when a
  required callback cannot be registered.
- Check `api->build` and use the matching Steam or Store addresses. Do not assume Steam.
- Use `api->is_enabled(api->mod_id)` so the F8 toggle controls your plugin.
- Do all work from `add_frame_callback` (or a game callback). Never call game functions
  from `DllMain`.
- Keep the render callback short: no file dialogs, no sleeps, no unbounded loops. Cache
  resolved addresses and pointers once.
- Rate-limit repeated log lines. The log grows quickly during combat.
- Remove or stop any hook in `GzModUnload` when practical. Always call the original
  function through the trampoline unless you replace it on purpose.

## 4. Validate every address and pointer

1. Reject null and small pointers (`< 0x10000`).
2. Check `mem_readable` before reading; check `mem_executable` before calling or hooking.
3. Compare a short prologue (`BytesMatch` style) before installing a hook or calling a
   function. For plugins, read the bytes with `api->mem_read` and compare.
4. Use exception-guarded helpers (`mem_read`, `mem_write`, `__try/__except` for direct
   calls) for game memory.
5. Validate object layout before writing: check the vtable or class, then the field.
6. Log one clear line on success and one on failure, with the build id and address.
7. Disable the feature when validation fails. Do not write partial state.

Game updates move addresses. A feature that cannot validate its addresses must stay
off, not guess.

## 5. Hooks

- Install each hook once at load or init, not every frame.
- Save the original trampoline and call it from the detour for normal behaviour.
- Match the calling convention and parameter types exactly. Use `__fastcall` for
  `rcx`/`rdx` style member calls on x64, followed by the declared parameters.
- Keep the detour minimal. Queue heavy work for the frame callback.
- Never hook a function from `DllMain`.

## 6. Files, state and undo

- Write only inside `dropzone\` for data mods, `ModDev\mods\` for mod folders, and
  `ModDev\state\` / `ModDev\logs\` for state and logs.
- Never edit `archives_win64\`, `patch_win64\` or `GenerationZero_F.exe`.
- Back up before overwriting; record hashes; restore only what you changed.
- Save mod state in `ModDev\state\mods.json` through the existing helpers. Do not invent
  a second state file.
- Leave a clear undo path in every guide and mod description.

## 7. Test and log

- Single-player/offline only. No anti-cheat bypass, no online use.
- Close the game before you install or replace the loader or a plugin DLL.
- Start the game, trigger the feature, then read `ModDev\logs\mod-loader.log`.
- The start of each run is marked by `ImprovisedGZ Loader <version> starting`.
- If the game crashes, the last log line is usually the failing call. Fix the cause;
  do not weaken checks to hide the failure.
- Check the Steam launch option when a data mod does nothing (section 3 of
  [`getting-started.md`](getting-started.md)).
- Record the game build id in tests, guides and bug reports.

## 8. Sharing a mod

- Share only `mod.json`, your `files\` overrides and, for plugins, the built DLL.
- Never include game assets, unpacked files, saves, logs, DECA databases or `extracted\`
  data.
- State the tested game build id and that the mod is for single-player/offline use.
- Credit tools and prior work you used (see `THIRD_PARTY_NOTICES.md`).
- Package zips with `mod.json` at the root and `files\<VFS path>` entries. Zip mods are
  read-only and cannot ship plugins.
