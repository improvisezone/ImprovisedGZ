# Architecture Decision Records (ADRs)

Append-only records of significant decisions. Once accepted, an ADR is not rewritten; if a decision
changes, add a new ADR that supersedes it and link both.

- **Template:** [`../_templates/adr.md`](../_templates/adr.md)
- **Status values:** Proposed / Accepted / Superseded by ADR-XXXX / Deprecated

## Index

| ADR | Title | Status | Date |
|---|---|---|---|
| [0001](0001-stack-and-gui.md) | TypeScript monorepo, Electron desktop GUI, shared core + CLI | Accepted | 2026-12-19 |
| [0002](0002-dropzone-first-and-safety.md) | Data-only mods, `dropzone\` overrides first, backup/state safety model | Accepted | 2026-12-19 |
| [0003](0003-deciphering-lab-and-docs.md) | Deciphering lab toolchain and docs-as-code, with triage ladder | Accepted | 2026-12-19 |
| [0004](0004-mirror-backup.md) | Bare git mirror on a separate physical drive (`D:\Backups\GZ-ModDev.git`) | Accepted | 2026-12-19 |
| 0005 | Core archive/VFS + manifest package format (planned M1) | Planned | — |
| 0006 | Domain roll-out order and ADF serializer design (planned M4) | Planned | — |
| [0007](0007-complete-decompilation.md) | Complete decompilation coverage and exact editable replicas | Accepted | 2026-12-20 |

## When to write an ADR

- Choosing or changing a framework, language, storage format, or package manager.
- Changing the mod package/manifest format, deploy semantics, or state file layout.
- Changing the documentation system or backup location/cadence.
- Any decision that is expensive to reverse and would surprise a future contributor.

Small implementation choices belong in code comments or `docs/dev/`, not ADRs.
