# ModDev Documentation

Single entry point for all project documentation. The repo is the source of truth; an optional static
docs site will be generated from these Markdown files later.

**Status:** Active (updated 2026-12-24). Content is filled in as milestones complete. See `AGENTS.md` §6.9.

## Index

| Section | Audience | Contents |
|---|---|---|
| [`modding/`](modding/README.md) | Mod authors | Start here for hands-on guides: setup, data mods, DLL loader, own DLL features, AI peers, reverse engineering, addresses, troubleshooting |
| [`user/`](user/README.md) | Mod authors | Install & safety, GUI tour, CLI cookbook, recovery, domain guides (textures, weapons, models, characters, AI) |
| [`dev/`](dev/README.md) | Contributors / agents | Architecture, repo layout, IPC contract, testing, release process, adding a format |
| [`formats/`](formats/README.md) | Everyone | One spec per file format; start with [`formats/index.md`](formats/index.md) |
| [`research/`](research/README.md) | Contributors / agents | Build-id-tagged baseline, inventory, and experiment notes |
| [`decisions/`](decisions/README.md) | Contributors / agents | Architecture Decision Records (ADRs) |
| [`tools/`](tools/README.md) | Contributors / agents | How *we* use Ghidra, RenderDoc, ProcMon, ImHex, etc. for GZ |
| [`references/`](references/README.md) | Everyone | Glossary, hash algorithms, VFS precedence, external links, credits |
| [`_templates/`](_templates/) | Contributors / agents | Copy these when creating new docs |
| [`generated/`](generated/) | Everyone | Generated CLI/API/schema docs (do not hand-edit) |

## Modding guides (start here)

- [`modding/README.md`](modding/README.md) — hub, safety rules and what the game can do
- [`modding/getting-started.md`](modding/getting-started.md) — tools, build, install, launch option, logs, test loop
- [`modding/data-mods.md`](modding/data-mods.md) — folder mods, zip mods, deploy/backup/state rules
- [`modding/dll-loader.md`](modding/dll-loader.md) — proxy DLL, overlay, mod store, hooks, God Mode, AI feature overview
- [`modding/guides/creating-a-dll-feature.md`](modding/guides/creating-a-dll-feature.md) — worked example of a new built-in DLL feature, hook and hotkey
- [`modding/guides/creating-an-ai-peer.md`](modding/guides/creating-an-ai-peer.md) — deep guide to spawning and driving autonomous AI peers
- [`modding/reverse-engineering.md`](modding/reverse-engineering.md) — how to find functions, offsets, vtables and call recipes
- [`modding/reference/steam-17040772.md`](modding/reference/steam-17040772.md) — verified Steam build addresses and offsets
- [`modding/reference/addresses-17040772.csv`](modding/reference/addresses-17040772.csv) — full hex address dictionary (pointers, singletons, functions, vtables) sorted by system and feature; guide in [`modding/reference/README.md`](modding/reference/README.md)
- [`../apps/gz-asset-studio/README.md`](../apps/gz-asset-studio/README.md) — GZ Asset Studio 1.0.0, including the `Decompile All...` portable unpacker and decoder
- [`modding/troubleshooting.md`](modding/troubleshooting.md) — failure modes, logs and clean recovery

## Current research documents

- [`modding/reference/README.md`](modding/reference/README.md) — how to read and regenerate the address dictionary (build `17040772`)

- [`research/autonomous-human-ai-plan.md`](research/autonomous-human-ai-plan.md) — full AI Adventurers research log and version history through 0.9.49
- [`formats/shader-bundle.md`](formats/shader-bundle.md) — `Shaders_F.shader_bundle` ADF/DXBC spec and exact writer; guide: [`user/shaders.md`](user/shaders.md)
- [`research/vegetation-interaction-17040772.md`](research/vegetation-interaction-17040772.md) — gunshot/explosion effect data vs. vegetation interaction volumes (`CVegInteractionObject`, `veg_int_shockwave`)
- [`research/weapon-parts-17040772.md`](research/weapon-parts-17040772.md) — weapon attachment loot/crafting data and the weapon parts crafting mod (guide: [`user/weapon-parts-crafting.md`](user/weapon-parts-crafting.md))
- [`research/decompile-coverage-17040772.md`](research/decompile-coverage-17040772.md) — complete file-type coverage census and exact-replica status
- [`formats/graphc.md`](formats/graphc.md) — GraphLib 0.31.0.5 `.graphc` script graph spec and editable forms
- [`decisions/0007-complete-decompilation.md`](decisions/0007-complete-decompilation.md) — complete decompilation decision
- [`research/fmod-bank-audio.md`](research/fmod-bank-audio.md) — FMOD bank/FSB5 audio decode
- [`research/baseline-17040772.md`](research/baseline-17040772.md) — install baseline (Phase 0.2)
- [`research/first-launch-17040772.md`](research/first-launch-17040772.md) — first launch to main menu (Phase 0.1)

Next documents to create:

- `research/inventory-17040772.md` (Phase 0.4)
- `research/first-light-override-17040772.md` (Phase 0.5)
- Remaining format specs: SARC, TAG0/Havok, GFX, RIFF/FEV, OBC, GDC (readable readers exist; see coverage note)

## Documentation rules

1. Docs change in the **same commit** as the behavior they describe.
2. Every research note and format spec states the **game build ID** it applies to; claims without a
   build ID are marked `[V]` (unverified) with the build to test.
3. Use the templates in `_templates/`. Include a title, status, and date.
4. No game assets in docs — use tiny synthetic hex dumps or redacted descriptions with hashes.
5. A format spec must let someone reimplement the parser without reading our code.
6. A user guide must let a new user deploy and undeploy a mod without touching game files by hand.
7. `npm run docs:check` (once the toolchain exists) validates links and templates and must pass.

## Writing conventions

- Markdown, one topic per file, short sections with descriptive headings.
- Mermaid for diagrams; relative links within `docs/`.
- Use `[C]` confirmed / `[V]` verify / `[?]` unknown confidence tags in technical notes.
- Prefer concrete evidence: paths, SHA-256 prefixes, byte offsets, build IDs, tool versions.
- Dead ends and negative results are valuable — record them briefly in `research/`.

## Document status legend

| Tag | Meaning |
|---|---|
| Draft | In progress, may be incomplete |
| Active | Current and maintained |
| Verified | Cross-checked against the real game build; includes build ID |
| Superseded | Replaced by a newer doc/ADR (link it) |
