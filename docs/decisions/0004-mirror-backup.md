# ADR-0004: Bare git mirror on a separate physical drive

- **Status:** Accepted
- **Date:** 2026-12-19
- **Deciders:** user, agent

## Context

The working repository lives at `E:\SteamLibrary\steamapps\common\GenerationZero\ModDev`, inside the
game folder on the **E:** Samsung T7 USB SSD (Disk 4, exFAT). That location is convenient for mod
development but vulnerable to:

- Steam uninstall / verification changes or accidental deletion of the game folder,
- failure, disconnection, or exFAT/external-drive issues on `E:`,
- local git mistakes (bad reset, lost `.git`).

The user asked for a mirrored git folder on a different drive to back this up. The machine has a
second internal disk, **D:** (WDC HDD, Disk 1, NTFS, ~87 GB free), and other drives (`H:` USB SSD,
Disk 5; `C:` system SSD; `Z:` full NVMe). Git-ignored research data and game assets must not be
committed to the mirror.

## Decision

1. Create a **bare git repository** at `D:\Backups\GZ-ModDev.git` on **D:** (Disk 1) — confirmed a
   different physical disk from `E:` (Disk 4).
2. Add it as the working repo's `mirror` remote and publish with `git push --mirror mirror` wrapped by
   `scripts\mirror.ps1`. The script:
   - refuses to run if the mirror path is on the same drive as the repo,
   - creates the bare repo (`git init --bare -b main`) if missing and sets remote HEAD to `main`,
   - warns (unless `-AllowDirty`) when uncommitted changes exist, since those are not backed up,
   - pushes and then verifies that the working HEAD equals the mirror's HEAD,
   - runs `git fsck --no-dangling` on the mirror.
3. Push after every commit and at the end of every agent session; optionally add a Windows Scheduled
   Task later. A second off-site copy (`H:`, private GitHub) is optional and not part of v1.
4. **Scope:** git-tracked content only (code, docs, specs, research notes, manifests, scripts, tiny
   synthetic fixtures). Git-ignored data (`extracted/`, `captures/`, `labs/`, `tools/vendor/`,
   `node_modules/`, `backups/`, `state/`, game files) is **not** backed up by the mirror.
5. **State caveat:** `state\deploy.json` is required to undeploy safely. For workspace restores or
   reinstalls, copy `state\` and `backups\` separately to `D:\Backups\GZ-ModDev-data\`; document/manual
   step until an automated data backup exists.
6. **Restore drill:** clone `D:\Backups\GZ-ModDev.git` into a temp folder, verify `git fsck --full`,
   HEAD equality, and document readability. Perform at M0 and after major milestones; an untested
   mirror is not a backup.
7. Drive letters are not guaranteed (especially the USB T7). If `E:`/`D:` letters change, re-verify
   with `Get-Volume`/`Get-Partition` and update the script defaults.

## Consequences

- **Positive:** full history and docs survive game-folder deletion and `E:` drive loss; cheap, fast
  local pushes; no cloud dependency or data upload; trivially restorable with `git clone`.
- **Negative / limits:** same-machine backup won't protect against theft, fire, or ransomware of both
  drives (add off-site later); only committed work is backed up; D: is an HDD (slower, fine for
  backup); the mirror is not encrypted.
- **Follow-ups:** test the restore drill; consider monthly `git bundle` snapshots and optionally a
  private remote (`H:` or GitHub) once the repo has real code.
