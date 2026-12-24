# ADR-0001: TypeScript monorepo, Electron desktop GUI, shared core + CLI

- **Status:** Accepted
- **Date:** 2026-12-19
- **Deciders:** user, agent

## Context

The user wants a modding platform with a desktop **GUI** as a first-class deliverable, covering
textures, models, weapons, characters, and AI, plus a CLI for automation and testing. The machine has
Node 24, .NET 9, Rust 1.100, Python 3.12/3.13 (not on PATH), and Java 8. No Python or CMake on PATH.
The reference tool (DECA) is Python, but is available as a frozen Windows executable and source.

A GUI needs fast iteration, rich previews (images, 3D models, trees/tables), and safe filesystem access
without duplicating logic between CLI and GUI. Binary parsing performance matters but can be optimized
later if profiling demands it.

## Decision

1. Use a **TypeScript monorepo** with npm workspaces: `packages/core` (pure logic), `packages/cli`,
   `packages/ui`, `apps/desktop`.
2. Build the desktop app with **Electron** for v1 (main process imports `core` directly; renderer is
   React + Vite + three.js; zod-validated IPC via preload; `contextIsolation: true`,
   `nodeIntegration: false`).
3. Keep `core` free of Electron/React imports so a later shell (e.g., Tauri) can reuse it unchanged.
4. CLI and GUI call the same core operations and share `state/deploy.json`; every write supports
   `--dry-run`, and machine-readable output uses `--json`.
5. Use `vitest` for tests, `zod` for schemas, Playwright for Electron smoke tests once the shell exists.
6. Do not adopt Rust or Python for the core in v1. Revisit only with profiling evidence; Python may be
   used ad hoc to run DECA's source/tests as an oracle.

## Consequences

- **Positive:** one language across core, CLI, and GUI; fastest path to a usable GUI; strong preview
  ecosystem (three.js, image tooling); clear security boundary; easy transition to Tauri later.
- **Negative / risks:** Electron bundles are large (~100+ MB); Node binary parsing may be slower than
  Rust for whole-archive scans (mitigate with worker threads/lazy parsing/diffing); renderer security
  depends on disciplined preload/IPC design.
- **Follow-ups:** scaffold workspaces (backlog #7); write the IPC contract doc (M2); add an ADR if the
  shell changes or core moves to Rust.
