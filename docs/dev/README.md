# Developer Documentation

For contributors and agents working on the platform itself. **Status:** planned; populated from M1.

| Guide | Status | Covers |
|---|---|---|
| `architecture.md` | Planned (M1) | Package boundaries (`core` / `cli` / `ui` / `apps/desktop`), data flow, state model |
| `ipc-contract.md` | Planned (M2) | Electron preload API, zod validation, channel list, security settings |
| `adding-a-format.md` | Planned (M1) | Triage ladder → spec → fixtures → parser → writer → cross-check with DECA |
| `testing.md` | Planned (M1) | vitest, synthetic fixtures, Playwright Electron smoke tests, manual game checks |
| `release.md` | Planned (M8) | Versioning, packaging with electron-builder, attach build ID matrix |
| `tooling.md` | Active (M0) | Dev environment, exFAT `safe.directory`, helper scripts, backup map |

## Ground rules

- Read `AGENTS.md` first; it overrides convenience.
- `packages/core` must not import Electron/React/browser APIs.
- All writes to the game go through `core/deploy` with backup, state, and dry-run.
- The GUI calls `core` via IPC, not shell commands; CLI and GUI must produce identical state.
- See ADRs in [`../decisions/`](../decisions/README.md) for accepted decisions.
