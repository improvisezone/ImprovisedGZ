"""Build the bundled metadata that lets ImprovisedGZ Studio decompile a fresh game install.

The app ships three compact metadata files in resources/:

  gz_vfs_index.tsv.gz   one row per unpacked file: VFS path, DECA file type,
                        size and the archive + offset slices that hold its bytes
  gz_adf_types.pkl.gz   ADF type definitions (schema) from the DECA database
  gz_strings.jsonl.gz   hash32 / hash48 / hash64 -> readable string names

These files hold names, schemas and offsets only. They contain no game content.
They are built once from the local DECA database (cache/deca-work/gz) and the
unpacked manifest (extracted/game-unpacked/_manifest.tsv).

Usage (from ModDev):
  cache\\venv-deca\\Scripts\\python.exe apps\\gz-asset-studio\\examples\\build_portable_index.py
"""
import gzip
import json
import os
import pickle
import sqlite3
import sys

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if APP not in sys.path:
    sys.path.insert(0, APP)
import gz_mods as M  # noqa: E402

sys.path.insert(0, os.path.join(APP, 'vendor'))
import deca.ff_adf  # noqa: E402,F401  (needed to unpickle TypeDef)

MODDEV = M.find_moddev_root(APP, APP)
WORK = os.path.join(MODDEV, 'cache', 'deca-work', 'gz')
DB = os.path.join(WORK, 'db', 'core.db')
MANIFEST = os.path.join(MODDEV, 'extracted', 'game-unpacked', '_manifest.tsv')
OUT = os.path.join(APP, 'resources')


def load_nodes(con):
    nodes = {}
    for r in con.execute(
            'SELECT node_id, parent_id, parent_offset, p_path, file_type, size_u, size_c, '
            'file_sub_type, flags FROM core_nodes'):
        nodes[r[0]] = {
            'parent_id': r[1], 'parent_offset': r[2], 'p_path': r[3],
            'file_type': r[4], 'size_u': r[5], 'size_c': r[6], 'sub_type': r[7],
            'comp': (r[8] or 0) & 0xFF,
        }
    return nodes


def norm(p):
    return (p or '').replace('\\', '/')


def build_index():
    with open(os.path.join(WORK, 'project.json'), 'r', encoding='utf-8') as f:
        game_dir = norm(json.load(f)['game_dir']).rstrip('/')
    con = sqlite3.connect('file:' + DB.replace('\\', '/') + '?mode=ro', uri=True)
    nodes = load_nodes(con)
    con.close()

    rows = []
    missing = 0
    with open(MANIFEST, 'r', encoding='utf-8', errors='replace') as f:
        header = f.readline()
        assert header.startswith('relpath'), 'unexpected manifest header'
        for ln in f:
            parts = ln.rstrip('\n').split('\t')
            if len(parts) < 4:
                continue
            rel, size, ftype, node_id = parts[0].replace('\\', '/'), parts[1], parts[2], parts[3]
            try:
                node = nodes[int(node_id)]
            except (KeyError, ValueError):
                missing += 1
                continue
            leaf_size = int(size) if size.isdigit() else 0
            if node['parent_id'] is None:
                # Unarchived file in the game folder (for example Shaders_F.shader_bundle).
                p = norm(node['p_path'])
                if p.lower().startswith(game_dir.lower() + '/'):
                    p = p[len(game_dir) + 1:]
                rows.append((rel, ftype.lower(), leaf_size, 'file', p, '',
                             node['sub_type'] or 0))
                continue
            slices = []
            cur = node
            arc_rel = None
            ok = True
            for _ in range(8):
                parent = nodes.get(cur['parent_id']) if cur['parent_id'] is not None else None
                if parent is None:
                    ok = False
                    break
                if parent['file_type'] == 'arc':
                    arc_rel = norm(parent['p_path'])
                    break
                if cur['file_type'] != 'tab':
                    if cur['parent_offset'] is None:
                        ok = False
                        break
                    length = leaf_size if cur is node else (cur['size_c'] or cur['size_u'] or 0)
                    comp = cur['comp']
                    slices.append('{}:{}:{}'.format(cur['parent_offset'], length, comp))
                cur = parent
            if not ok or not arc_rel:
                missing += 1
                continue
            if arc_rel.lower().startswith(game_dir.lower() + '/'):
                arc_rel = arc_rel[len(game_dir) + 1:]
            # Slices were collected leaf-to-archive; apply them archive-to-leaf.
            rows.append((rel, ftype.lower(), leaf_size, 'arc', arc_rel,
                         ';'.join(reversed(slices)), node['sub_type'] or 0))
    rows.sort(key=lambda r: r[0].lower())
    path = os.path.join(OUT, 'gz_vfs_index.tsv.gz')
    with gzip.open(path, 'wt', encoding='utf-8', newline='\n', compresslevel=9) as fo:
        fo.write('rel\tfile_type\tsize\tsrc\tpath\tslices\tsub_type\n')
        for r in rows:
            fo.write('\t'.join(str(x) for x in r) + '\n')
    print('index: {} rows, {} skipped, {:.2f} MB ({})'.format(
        len(rows), missing, os.path.getsize(path) / 1024 ** 2, path))
    return rows


def build_types():
    con = sqlite3.connect('file:' + DB.replace('\\', '/') + '?mode=ro', uri=True)
    types = {}
    skipped = 0
    for th, blob in con.execute('SELECT type_hash, pickle FROM core_adf_types'):
        if not blob:
            continue
        try:
            types[int(th)] = pickle.loads(blob)
        except Exception:
            skipped += 1
    con.close()
    data = pickle.dumps(types, protocol=4)
    path = os.path.join(OUT, 'gz_adf_types.pkl.gz')
    with gzip.open(path, 'wb', compresslevel=9) as fo:
        fo.write(data)
    print('types: {} typedefs, {} unreadable, {:.2f} MB ({})'.format(
        len(types), skipped, os.path.getsize(path) / 1024 ** 2, path))


def build_strings():
    con = sqlite3.connect('file:' + DB.replace('\\', '/') + '?mode=ro', uri=True)
    path = os.path.join(OUT, 'gz_strings.jsonl.gz')
    n = 0
    seen = set()
    with gzip.open(path, 'wt', encoding='utf-8', newline='\n', compresslevel=9) as fo:
        for s, h32, h48, h64, ext in con.execute(
                'SELECT string, hash32, hash48, hash64, ext_hash32 FROM core_strings'):
            if not s:
                continue
            key = (int(h32) & 0xFFFFFFFF, int(h48) & 0xFFFFFFFFFFFF, int(h64) & 0xFFFFFFFFFFFFFFFF)
            if key in seen:
                continue
            seen.add(key)
            fo.write(json.dumps([key[0], key[1], key[2], s], ensure_ascii=False) + '\n')
            n += 1
    con.close()
    print('strings: {} names, {:.2f} MB ({})'.format(
        n, os.path.getsize(path) / 1024 ** 2, path))


def main():
    os.makedirs(OUT, exist_ok=True)
    build_index()
    build_types()
    build_strings()
    return 0


if __name__ == '__main__':
    sys.exit(main())
