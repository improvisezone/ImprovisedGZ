# Tooling & Development Environment

- **Status:** Active
- **Date:** 2026-12-19
- **Audience:** contributors / agents

## Machine snapshot (verified 2026-12-19)

| Layer | Tools |
|---|---|
| Platform runtime | Node.js 24.19.0, npm workspaces, Git 2.52.0, winget 1.30.320 |
| Reference / probes | DECA b616 + source at `E:\SteamLibrary\steamapps\common\ModdingDecaArc\`, Python 3.12.10 / 3.13.1 at `%LOCALAPPDATA%\Programs\Python\` (not on PATH) |
| Archive / hex / triage | 7-Zip 21.07, ImageMagick 7.1.2-27, Git's `xxd`/`file` |
| 3D / images | Blender 4.1.0 + 3.6, GIMP 2.10 |
| Runtime RE | Cheat Engine 7.5 (offline test saves only), Docker, WSL |
| Deciphering lab (Tier 1) | JDK 21, Ghidra release, ImHex, HxD, Sysinternals Suite/Process Monitor, x64dbg, Detect It Easy, Kaitai Struct Compiler, RenderDoc, Texconv/Texdiag, FFDec, vgmstream — **to install at M0** |

Full catalog: [`../../tools/tools.json`](../../tools/tools.json) and [`../../tools/README.md`](../../tools/README.md).
Audit with `scripts\tools-status.ps1`; preview installs with `scripts\setup-tools.ps1 -DryRun`.

## Scripts

| Script | Purpose |
|---|---|
| `scripts\tools-status.ps1` | Audits every tool in `tools.json`. `-Json` for machine-readable output, `-Strict` to fail if a required tool is missing, `-Update` writes detected state back to the catalog. |
| `scripts\setup-tools.ps1` | Installs missing winget-backed tools one at a time, with confirmation. `-DryRun` prints commands only. Manual items (Ghidra) are listed, not installed. |
| `scripts\mirror.ps1` | Pushes `git push --mirror` to the bare mirror on a different drive, verifies HEAD equality, runs `git fsck`. Refuses to run if the mirror is on the same drive as the repo. Warns on uncommitted changes unless `-AllowDirty`. |
| `scripts\mirror-restore-test.ps1` | Restore drill: clones the mirror to a temp folder, checks `git fsck --full`, compares HEAD, confirms key docs, then removes the temp clone (or `-Keep`). |
| `scripts\baseline.ps1` | Phase 0.2 read-only baseline of the game install; writes `docs\research\baseline-<buildid>.md`. Never writes to the game folder. |

## exFAT ownership note (`safe.directory`)

The working repo lives on the exFAT Samsung T7 drive (`E:`), which does not record file ownership. Git 2.35+
rejects it with "detected dubious ownership" unless the path is trusted. On this machine it was added with:

```powershell
git config --global --add safe.directory 'E:/SteamLibrary/steamapps/common/GenerationZero/ModDev'
```

`scripts\mirror.ps1` and `scripts\mirror-restore-test.ps1` also pass `-c safe.directory=*` to their own git
invocations so they work without relying on that config. If the drive letter or repo path changes, re-add
the `safe.directory` entry.

## Python note

Python is installed under `%LOCALAPPDATA%\Programs\Python\` but is not on PATH. Call the full path, e.g.:

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" --version
```

DECA's Python requirements (for running source/tests as an oracle) include `kaitaistruct`, `numpy`,
`Pillow`, `pygltflib`, `mmh3`, `numba`, `scipy`, `zstandard`, and `PySide2`; install into a venv only if
we decide to run DECA from source. The frozen `deca_gui.exe` needs none of this.

## Backup map

| Data | Where | Backed up by mirror? |
|---|---|---|
| Code, docs, scripts, manifests, synthetic fixtures | `ModDev\` tracked files | Yes (git mirror) |
| Deploy state / original backups | `ModDev\state\`, `ModDev\backups\` | **No** — copy to `D:\Backups\GZ-ModDev-data\` before reinstall |
| Research cache, captures, labs, caches | `ModDev\extracted\`, `captures\`, `labs\`, `cache\` | No (rebuildable) |
| Tool binaries | `ModDev\tools\vendor\`, winget installs | No (reinstallable) |
| Game install | `E:\SteamLibrary\steamapps\common\GenerationZero` | No (Steam restores) |
