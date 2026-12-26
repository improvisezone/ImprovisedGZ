"""Bulk decoder for Generation Zero game assets.

Decodes unpacked game files into plain, readable, editable forms under
<ModDev>/decoded:

  scripts     graphs/*.graphc       -> scripts/<rel>.txt  (readable graph)
                                       scripts/<rel>.json (exact structured replica)
                                       scripts/<rel>.adf.txt (exact editable ADF dump)
  textures    *.ddsc                -> textures/<rel>.png
  sounds      *.fsb5c               -> sounds/<rel>.wav
  models      *.modelc, *.meshc     -> models/<rel>/...gltf (+ linked files)
  data        ADF/RTPC types        -> data/<rel>.txt  (exact editable DECA dump;
                                       ADFB fallback summary if its type is missing)
  sarc        *.sarc                -> sarc/<rel>.txt (archive index)
  riff        *.riff                -> riff/<rel>.txt (chunk tree + strings)
  gfx         *.gfx, *.cfx          -> gfx/<rel>.txt  (tags, exported names, strings)
  tag0        *.ban,*.bsk,*.pfs...  -> tag0/<rel>.txt (TAG0 summary + names)
  obc         *.obc                 -> obc/<rel>.txt  (occluder float table)
  gdc         *.deca                -> gdc/<rel>.txt  (global data summary)
  text        *.txt, text assets    -> text/<rel>.txt (JSON pretty-printed)

The run is resumable: finished rows are recorded in <out>/decode_manifest.tsv
and skipped on the next run unless --force is given.

Usage (run with ModDev cache venv python):
  python examples/bulk_decode.py --what scripts
  python examples/bulk_decode.py --what data --limit 100
  python examples/bulk_decode.py --what sarc,riff,gfx,tag0,obc,gdc
  python examples/bulk_decode.py --what all
  python examples/bulk_decode.py --what scripts --filter enemy
"""
import argparse
import os
import shutil
import sys
import tempfile
import time

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if APP not in sys.path:
    sys.path.insert(0, APP)
import gz_asset_studio as G          # noqa: E402
import gz_backends as B              # noqa: E402
import gz_decompile as DC            # noqa: E402
import gz_mods as M                  # noqa: E402
import gz_scripts as S               # noqa: E402

CATEGORY_ORDER = ['scripts', 'textures', 'sounds', 'models', 'data',
                  'sarc', 'riff', 'gfx', 'tag0', 'obc', 'gdc', 'text']

EXT_CATEGORIES = {
    'scripts': {'.graphc'},
    'textures': {'.ddsc'},
    'sounds': {'.fsb5c'},
    'models': {'.modelc', '.meshc'},
    'sarc': {'.sarc'},
    'riff': {'.riff'},
    'gfx': {'.gfx', '.cfx'},
    'tag0': {'.tag0', '.ban', '.bsk', '.pfs', '.pfxc', '.brd', '.physicsc'},
    'obc': {'.obc'},
    'gdc': {'.deca'},
}
UNSUPPORTED_MODEL_EXTS = {'.hrmeshc'}
DATA_FTYPES = {'adf', 'adf0', 'adf5', 'adfb', 'rtpc'}


def matches_category(cat, rel, ext, ftype):
    if cat == 'data':
        return ftype in DATA_FTYPES and ext not in ('.graphc', '.modelc', '.meshc', '.hrmeshc',
                                                    '.ddsc', '.dds')
    if cat == 'text':
        return ext == '.txt' or ftype == 'txt'
    return ext in EXT_CATEGORIES.get(cat, set())


def out_rel_for(cat, rel):
    if cat == 'scripts':
        return 'scripts/' + rel + '.txt'
    if cat == 'textures':
        return 'textures/' + os.path.splitext(rel)[0] + '.png'
    if cat == 'sounds':
        return 'sounds/' + os.path.splitext(rel)[0] + '.wav'
    if cat == 'models':
        return 'models/' + rel + '/'
    return cat + '/' + rel + '.txt'


def load_manifest(path):
    done = set()
    if os.path.isfile(path):
        try:
            with open(path, 'r', encoding='utf-8', errors='replace') as f:
                for ln in f:
                    parts = ln.rstrip('\n').split('\t')
                    if len(parts) >= 3 and parts[1] == 'ok':
                        done.add((parts[0], parts[2]))
        except Exception:
            pass
    return done


def _write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.part'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    os.replace(tmp, path)


def main(argv=None):
    ap = argparse.ArgumentParser(description='Bulk decode Generation Zero game assets.')
    ap.add_argument('--what', default='scripts',
                    help='comma list: ' + ','.join(CATEGORY_ORDER) + ' or all (default scripts)')
    ap.add_argument('--out', default='', help='output folder (default <ModDev>/decoded)')
    ap.add_argument('--limit', type=int, default=0, help='max files this run (0 = all)')
    ap.add_argument('--filter', default='', help='only paths containing this text')
    ap.add_argument('--force', action='store_true', help='redo files that already exist')
    ap.add_argument('--stats', action='store_true', help='only print counts and exit')
    args = ap.parse_args(argv)

    root = G.default_root()
    if not root:
        print('ERROR: ModDev extracted/game-unpacked folder not found')
        return 2
    appd = G.app_dir()
    moddev = M.find_moddev_root(root, appd)
    if not moddev:
        print('ERROR: ModDev folder not found')
        return 2
    manifest_in = os.path.join(moddev, 'extracted', 'game-unpacked', '_manifest.tsv')
    out_dir = os.path.abspath(args.out) if args.out else os.path.join(moddev, 'decoded')
    manifest_out = os.path.join(out_dir, 'decode_manifest.tsv')

    cats = [c.strip().lower() for c in args.what.split(',') if c.strip()]
    if 'all' in cats:
        cats = list(CATEGORY_ORDER)
    for c in cats:
        if c not in CATEGORY_ORDER:
            print('ERROR: unknown category: ' + c)
            return 2

    rows = []
    with open(manifest_in, 'r', encoding='utf-8', errors='replace') as f:
        for ln in f:
            parts = ln.rstrip('\n').split('\t')
            if len(parts) < 2:
                continue
            rel = parts[0].replace('\\', '/')
            ext = os.path.splitext(rel)[1].lower()
            size = int(parts[1]) if parts[1].isdigit() else 0
            ftype = parts[2].lower() if len(parts) > 2 else ''
            rows.append((rel, ext, size, ftype))

    flt = args.filter.lower()
    lists = {}
    for c in cats:
        lists[c] = sorted(rel for rel, ext, _sz, ftype in rows
                          if matches_category(c, rel, ext, ftype) and (not flt or flt in rel.lower()))
    if args.stats:
        print('ModDev: ' + moddev)
        print('Output: ' + out_dir)
        for c in cats:
            print('{:<9} {:>6} file(s)'.format(c, len(lists[c])))
        hr = sum(1 for rel, ext, _sz, _ft in rows if ext in UNSUPPORTED_MODEL_EXTS)
        if 'models' in cats and hr:
            print('Note: {} .hrmeshc files are raw mesh buffers (ApexPredator writes JSON+buffers, not GLTF); not in "models".'.format(hr))
        return 0

    os.makedirs(out_dir, exist_ok=True)
    done = load_manifest(manifest_out)
    new_file = not os.path.isfile(manifest_out)
    mf = open(manifest_out, 'a', encoding='utf-8', newline='')
    if new_file:
        mf.write('category\tstatus\tsource\toutput\tsize_bytes\tseconds\tnote\n')
        mf.flush()

    dt = None
    apex = None
    game_root = None
    vgm_ok = None
    t_start = time.time()
    counts = {'ok': 0, 'skip': 0, 'error': 0}

    def write_row(cat, status, rel, out_rel, size, secs, note=''):
        mf.write('{}\t{}\t{}\t{}\t{}\t{:.2f}\t{}\n'.format(
            cat, status, rel, out_rel, size, secs, str(note).replace('\t', ' ').replace('\n', ' ')[:300]))
        mf.flush()

    def is_done(cat, rel):
        if (cat, rel) in done:
            return True
        p = os.path.join(out_dir, out_rel_for(cat, rel).replace('/', os.sep))
        if cat == 'models':
            return os.path.isdir(p) and any(f.lower().endswith('.gltf')
                                            for _, _, fs in os.walk(p) for f in fs)
        return os.path.isfile(p)

    def ensure_deca():
        nonlocal dt
        if dt is None:
            work = B.find_deca_work(root, appd)
            if not work:
                raise RuntimeError('DECA database (cache/deca-work/gz) not found')
            dt = B.DecaText(G.resource_dir(), work)
            dt._ensure()
        return dt

    total_planned = 0
    for c in cats:
        if not args.force:
            total_planned += sum(1 for r in lists[c] if not is_done(c, r))
    print('Plan: ' + ', '.join('{} {}'.format(c, len(lists[c])) for c in cats) +
          '  (todo this run: {})'.format(total_planned))
    limit = args.limit

    for cat in cats:
        items = lists[cat]
        if not args.force:
            items = [r for r in items if not is_done(cat, r)]
        print('== {}: {} file(s) =='.format(cat, len(items)))
        idx = 0
        for rel in items:
            if limit and counts['ok'] >= limit:
                break
            idx += 1
            out_rel = out_rel_for(cat, rel)
            dst = os.path.join(out_dir, out_rel.replace('/', os.sep))
            src = os.path.join(root, rel.replace('/', os.sep))
            t0 = time.time()
            note = ''
            try:
                if cat == 'scripts':
                    d = ensure_deca()
                    text = d.dump(rel, 'adf')
                    code = S.decode_graph(text, rel)
                    _write_text(dst, code)
                    _write_text(os.path.splitext(dst)[0] + '.json', S.decode_graph_json(text, rel))
                    _write_text(os.path.splitext(dst)[0] + '.adf.txt', text)
                    size = os.path.getsize(dst)
                    out_written = out_rel
                elif cat == 'textures':
                    if not os.path.isfile(src):
                        raise FileNotFoundError('unpacked file missing')
                    im = G.decode_ddsc(src)
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    tmp = dst + '.part.png'
                    im.save(tmp)
                    os.replace(tmp, dst)
                    size = os.path.getsize(dst)
                    out_written = out_rel
                elif cat == 'sounds':
                    if vgm_ok is None:
                        vgm_ok = bool(B.find_vgmstream()) or bool(B.find_ffmpeg())
                        if not vgm_ok:
                            raise RuntimeError('vgmstream-cli and ffmpeg not found')
                    if not os.path.isfile(src):
                        raise FileNotFoundError('unpacked file missing')
                    tmpdir = tempfile.mkdtemp(prefix='gz_bulk_snd_', dir=B.cache_dir())
                    try:
                        wav, _log = B.decode_audio(src, tmpdir)
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        shutil.copyfile(wav, dst + '.part.wav')
                        os.replace(dst + '.part.wav', dst)
                    finally:
                        shutil.rmtree(tmpdir, ignore_errors=True)
                    size = os.path.getsize(dst)
                    out_written = out_rel
                elif cat == 'models':
                    if not os.path.isfile(src):
                        raise FileNotFoundError('unpacked file missing')
                    if apex is None:
                        game_root = B.find_game_root(root, appd, B.find_deca_work(root, appd))
                        tool = B.find_apexpredator(appd, root)
                        apex = B.Apex(tool, game_root)
                    if not apex.ok:
                        raise RuntimeError('ApexPredator or game root not found')
                    tmpdir = tempfile.mkdtemp(prefix='gz_bulk_mdl_', dir=B.cache_dir())
                    try:
                        gltf = apex.export_model(rel, tmpdir)
                        base_dir = os.path.join(out_dir, out_rel.replace('/', os.sep))
                        if os.path.isdir(base_dir):
                            shutil.rmtree(base_dir)
                        shutil.copytree(tmpdir, base_dir)
                        inner = os.path.relpath(gltf, tmpdir).replace('\\', '/')
                        out_written = out_rel + inner
                        size = sum(os.path.getsize(os.path.join(dp, fn))
                                   for dp, _, fns in os.walk(base_dir) for fn in fns)
                    finally:
                        shutil.rmtree(tmpdir, ignore_errors=True)
                elif cat == 'data':
                    d = ensure_deca()
                    try:
                        text = d.dump_auto(rel)
                    except Exception as e:
                        # ADFB sub-instances whose type is not in the DECA type map still
                        # get a readable summary so the file is not an opaque blob.
                        text = DC.generic_summary(src, rel, note='DECA exact dump failed: {}: {}'.format(
                            type(e).__name__, e))
                        note = 'fallback summary: {}'.format(type(e).__name__)
                    _write_text(dst, text)
                    size = os.path.getsize(dst)
                    out_written = out_rel
                elif cat == 'riff':
                    _write_text(dst, DC.riff_summary(src, rel))
                    size = os.path.getsize(dst)
                    out_written = out_rel
                elif cat == 'text':
                    with open(src, 'r', encoding='utf-8', errors='replace') as f:
                        text = f.read()
                    if os.path.splitext(rel)[1].lower() == '.json':
                        text = DC.pretty_json(text)
                    _write_text(dst, text)
                    size = os.path.getsize(dst)
                    out_written = out_rel
                else:
                    # sarc, gfx, tag0, obc, gdc: single-file readable summary.
                    _write_text(dst, DC.readable_text(src, rel))
                    size = os.path.getsize(dst)
                    out_written = out_rel
                secs = time.time() - t0
                counts['ok'] += 1
                write_row(cat, 'ok', rel, out_written, size, secs, note)
                if cat in ('scripts', 'data') or idx % 25 == 0 or idx == len(items):
                    print('  [{}/{}] {} -> {} ({} bytes, {:.2f}s)'.format(
                        idx, len(items), rel, out_written, size, secs))
            except Exception as e:
                secs = time.time() - t0
                counts['error'] += 1
                write_row(cat, 'error', rel, out_rel, 0, secs, '{}: {}'.format(type(e).__name__, e))
                print('  ERROR {}: {}: {}'.format(rel, type(e).__name__, e), flush=True)
            if limit and counts['ok'] >= limit:
                break

    mf.close()
    print('Done: ok={ok} skip={skip} error={error}  elapsed={el:.1f}s  output={out}'.format(
        el=time.time() - t_start, out=out_dir, **counts))
    return 0 if counts['error'] == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
