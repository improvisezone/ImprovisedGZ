# <Guide title>

- **Status:** Draft
- **Audience:** mod authors
- **Tested build IDs:** `<buildid>`
- **Prerequisites:** game installed, platform installed, dedicated test save

## What this guide covers

One paragraph: the outcome the reader will achieve and what stays untouched (game archives, saves).

## Before you start

- [ ] Dedicated test save copied
- [ ] `gzmod doctor` / Home screen shows a healthy install
- [ ] No conflicting mods deployed (`gzmod mod list`)

## Steps

1. Open ... (or run `gzmod ...`).
2. Select the target **VFS path**: `...`
3. Edit / import ...
4. Preview the diff and **Deploy** (dry-run first).
5. Launch the game, verify the effect, record the result (build ID + what changed).

## Verify

How to confirm the mod works in-game and that nothing else changed.

## Undeploy / revert

Exact steps to restore the original state and confirm hashes match baseline.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| ... | ... | ... |

## Known limitations

- `[V]` ...
- Do not use in co-op unless verified; mods can desync.
