"""Coverage audit: classify every unpacked file into a readable/edit form.

Reads <ModDev>/extracted/game-unpacked/_manifest.tsv and prints one row per
extension + DECA file_type with:
  count, decoder kind, readable form, edit form, bulk decode category.

Usage:
  cache\\venv-deca\\Scripts\\python.exe apps\\gz-asset-studio\\examples\\decompile_audit.py
  ... --tsv decoded\\decompile_coverage.tsv
  ... --only-missing
"""
import argparse
import os
import sys

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if APP not in sys.path:
    sys.path.insert(0, APP)
import gz_decompile as DC  # noqa: E402
import gz_mods as M        # noqa: E402
import gz_asset_studio as G  # noqa: E402

BULK_CATEGORY = {
    'script': 'scripts', 'image': 'textures', 'audio': 'sounds', 'model': 'models',
    'adf': 'data', 'rtpc': 'data', 'sarc': 'sarc', 'riff': 'riff', 'gfx': 'gfx',
    'tag0': 'tag0', 'obc': 'obc', 'gdc': 'gdc', 'text': 'text',
    'bank': 'riff', 'unknown': '(none)',
}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='', help='write TSV to this path')
    ap.add_argument('--only-missing', action='store_true', help='only show kinds with no exact writer')
    args = ap.parse_args(argv)

    root = G.default_root()
    moddev = M.find_moddev_root(root, G.app_dir()) if root else None
    if not root or not moddev:
        print('ERROR: unpacked game files or ModDev folder not found')
        return 2
    manifest = os.path.join(moddev, 'extracted', 'game-unpacked', '_manifest.tsv')
    counts = {}
    total = 0
    with open(manifest, 'r', encoding='utf-8', errors='replace') as f:
        first = True
        for ln in f:
            if first:
                first = False
                if ln.startswith('relpath'):
                    continue
            parts = ln.rstrip('\n').split('\t')
            if len(parts) < 3:
                continue
            rel = parts[0].replace('\\', '/')
            ftype = parts[2].lower()
            ext = os.path.splitext(rel)[1].lower().lstrip('.') or '(none)'
            kind = DC.classify(rel, ftype)
            key = (ext, ftype, kind)
            counts[key] = counts.get(key, 0) + 1
            total += 1

    rows = []
    for (ext, ftype, kind), n in counts.items():
        edit = DC.edit_mode(kind)
        if kind == 'adf' and ftype == 'adfb':
            exact = 'read-only exact dump'
        elif kind == 'script':
            exact = 'yes (exact ADF dump)'
        elif ('compile back' in edit or 'compiles values back' in edit or
              'recompiles back' in edit or 'text editor' in edit):
            exact = 'yes'
        else:
            exact = 'no'
        if args.only_missing and exact != 'no':
            continue
        rows.append((ext, ftype, kind, n, DC.KIND_LABEL[kind], edit, BULK_CATEGORY.get(kind, '(none)'), exact))
    rows.sort(key=lambda r: (-r[3], r[0], r[1]))

    lines = ['ext\tfile_type\tcount\tkind\treadable_form\tedit_form\tbulk_category\texact_text_writer']
    for ext, ftype, kind, n, label, edit, cat, exact in rows:
        lines.append('\t'.join([ext, ftype or '-', str(n), kind, label, edit, cat, exact]))
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, 'w', encoding='utf-8', newline='\n') as fo:
            fo.write('\n'.join(lines) + '\n')
    for ln in lines:
        print(ln)
    by_kind = {}
    for (ext, ftype, kind), n in counts.items():
        by_kind[kind] = by_kind.get(kind, 0) + n
    print('\nTOTAL files: {}  extensions: {}  rows: {}'.format(total, len({r[0] for r in rows}), len(rows)))
    print('By decoder kind: ' + ', '.join('{}={}'.format(k, by_kind[k]) for k in sorted(by_kind, key=lambda x: -by_kind[x])))
    print('Unknown files: {}'.format(by_kind.get('unknown', 0)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
