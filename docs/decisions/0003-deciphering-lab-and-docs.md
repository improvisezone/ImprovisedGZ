# ADR-0003: Deciphering lab toolchain and docs-as-code

- **Status:** Accepted
- **Date:** 2026-12-19
- **Deciders:** user, agent

## Context

The user wants as many tools as needed to unpack and decipher the game's files, plus thorough
documentation. Reverse engineering binary formats requires many kinds of instruments: hex editors,
disassemblers/debuggers, runtime monitors, GPU capture, format-description compilers, image/model
tooling, and the existing DECA reference. Without a catalog and workflow, tools get installed ad hoc,
versions are lost, findings stay in chat, and duplicated effort follows. Game-derived data must also
stay local for legal/safety reasons.

## Decision

1. **Catalog every tool** in `tools/tools.json` (id, tier, purpose, source, install command, license,
   checks, status) with human instructions in `tools/README.md`; audit with
   `scripts\tools-status.ps1`. Binaries live under `tools\vendor\` (git-ignored) or are installed via
   winget; nothing binary is committed.
2. **Official sources only**, recorded versions/licenses; ask the user before installing; no cracks or
   random third-party builds; never upload game files or derived data to online services.
3. **Tier 1 tools** (install at M0): JDK 21, Ghidra release, ImHex, HxD, Sysinternals Suite
   (+ Process Monitor), x64dbg, Detect It Easy, Kaitai Struct Compiler, RenderDoc, Texconv/Texdiag,
   FFDec, vgmstream. Tier 2 optional: Cutter, Radare2, Noesis, 010 Editor, glTF validators, etc.
4. **DECA is an oracle, not a runtime dependency.** Use it for extraction/cross-checks; our own `core`
   readers are the product and are validated against DECA output and known hashes.
5. **Triage ladder for unknown files** (§6.8 of `AGENTS.md`): inventory → container check → hex survey
   → existing knowledge (DECA/Kaitai/HavokLib) → engine code (Ghidra) → runtime (x64dbg, ProcMon,
   RenderDoc, Cheat Engine offline) → write spec/pattern → implement reader, then writer.
6. **Docs-as-code:** all documentation lives in `docs/` and is indexed by `docs/README.md`; docs change
   in the same commit as the behavior. Sections: `user/`, `dev/`, `formats/`, `research/`,
   `decisions/`, `tools/`, `references/`, `_templates/`, `generated/`. Format specs and research notes
   must state the game build ID; use `[C]`/`[V]` confidence tags. An optional docs site is generated
   from the same files; the repo stays canonical.
7. **Quality bar:** format specs are reimplementation-ready; research notes capture negative results;
   user guides include tested build IDs and a revert path; generated API/CLI docs are produced via
   JSDoc/TypeDoc/`--help`/zod and checked with `npm run docs:check` once the toolchain exists.

## Consequences

- **Positive:** repeatable setup; every tool has a documented purpose; experiments are reproducible
  and discoverable; no loss of knowledge when sessions/agents change; research stays local and legal.
- **Negative / costs:** installs take time and disk (~2–4 GB); some tools need UAC/admin or manual
  downloads (Ghidra); documentation must be maintained continuously; tool versions may drift (mitigate
  with `tools-status` and version notes).
- **Follow-ups:** install Tier 1 at M0; add `docs/tools/*.md` recipes as each tool is first used;
  consider a machine-readable schema for `tools.json` checks and a `setup-tools.ps1` automation.
