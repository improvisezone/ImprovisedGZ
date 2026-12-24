# Generated Documentation

Do **not** hand-edit files in this folder. They are produced by tooling from source:

- CLI reference from `gzmod --help` output (all commands/subcommands)
- TypeScript API reference from JSDoc via TypeDoc (`packages/core`, `packages/cli`)
- Manifest schema docs from zod (`gzmod.json`)
- IPC channel/API list from the Electron preload contract (once it exists)

Planned commands (from M1 onward):

```powershell
npm run docs:gen     # regenerate this folder
npm run docs:check   # verify links, templates, and that generated docs are current
```

Until the toolchain exists this folder only contains this note.
