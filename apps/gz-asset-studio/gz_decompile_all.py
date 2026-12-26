"""All-in-one decompiler: Generation Zero game folder -> readable files.

Point it at the game install folder (the one with GenerationZero_F.exe and
archives_win64). It unpacks the game archives into plain raw files, then turns
them into readable formats:

  scripts   *.graphc       -> scripts/<rel>.txt, .json, .adf.txt
  textures  *.ddsc         -> textures/<rel>.png
  sounds    *.fsb5c        -> sounds/<rel>.wav
  models    *.modelc/meshc -> models/<rel>/...gltf
  data      ADF/RTPC       -> data/<rel>.txt (exact text dump)
  sarc      *.sarc         -> sarc/<rel>.txt (archive index)
  riff      *.riff         -> riff/<rel>.txt (chunk tree)
  gfx       *.gfx/*.cfx    -> gfx/<rel>.txt (Scaleform summary)
  tag0      *.ban,*.bsk... -> tag0/<rel>.txt (Havok summary)
  obc       *.obc          -> obc/<rel>.txt (occluder table)
  gdc       *.deca         -> gdc/<rel>.txt (global data summary)
  text      *.txt          -> text/<rel>.txt (plain text / pretty JSON)

Layout below the chosen output folder:

  <out>/unpacked/            raw game files (same paths as the game VFS)
  <out>/decoded/<category>/  readable files
  <out>/decoded/decode_manifest.tsv   finished rows (resumable)

Everything is read from the game install through the bundled VFS index
(gz_unpack.py) and decoded with the bundled schema (gz_plain.py) plus
ApexPredator (models) and vgmstream/ffmpeg (sounds). No DECA work database,
unpacked folder or pre-decoded folder is needed. Game archives are never
changed.
"""
import argparse
import os
import shutil
import sys
import tempfile
import threading
import time

import gz_backends as B
import gz_decompile as DC
import gz_plain as P
import gz_scripts as S
import gz_unpack as U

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
DATA_FTYPES = {'adf', 'adf0', 'adf5', 'adfb', 'rtpc'}
DATA_SKIP_EXTS = {'.graphc', '.modelc', '.meshc', '.hrmeshc', '.ddsc', '.dds'}


def rel_ext(rel):
    return os.path.splitext(rel)[1].lower()


def matches_category(cat, entry):
    ext = rel_ext(entry.rel)
    if cat == 'data':
        return entry.file_type in DATA_FTYPES and ext not in DATA_SKIP_EXTS
    if cat == 'text':
        return ext == '.txt' or entry.file_type == 'txt'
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


def _write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.part'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    os.replace(tmp, path)


def decode_ddsc_file(path, vendor_dir):
    """Decode a .ddsc texture file to a PIL image (first mip with data)."""
    if vendor_dir and vendor_dir not in sys.path:
        sys.path.insert(0, vendor_dir)
    import gz_backends as _B
    with _B._deca_lock:
        from deca.ff_avtx import Ddsc
        d = Ddsc()
        with open(path, 'rb') as f:
            d.load_ddsc(f, save_raw_data=False)
        for m in d.mips:
            if m.data is not None:
                return m.pil_image().copy()
    raise ValueError('No image data in file')


class DecompileAll:
    """Unpack and decode the whole game (or a filtered selection)."""

    def __init__(self, game_dir, out_dir, resource_dir, vendor_dir=None,
                 apex_tool_dir=None, keep_unpacked=True, log=None):
        self.game_dir = os.path.abspath(game_dir)
        self.out_dir = os.path.abspath(out_dir)
        self.resource_dir = resource_dir
        self.vendor_dir = vendor_dir
        self.apex_tool_dir = apex_tool_dir
        self.keep_unpacked = keep_unpacked
        self._log = log
        self.unpacked_dir = os.path.join(self.out_dir, 'unpacked')
        self.decoded_dir = os.path.join(self.out_dir, 'decoded')
        self.index = U.VfsIndex(resource_dir).load()
        self.unpacker = U.Unpacker(self.game_dir, self.index, vendor_dir)
        self.plain = P.PlainDeca(vendor_dir, resource_dir,
                                 os.path.join(self.game_dir, 'GenerationZero_F.exe'),
                                 self.index, self.unpacker)
        self._apex = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------ helpers
    def log(self, msg):
        if self._log is not None:
            self._log(msg)

    def problem(self):
        """Return a reason the job cannot run, or ''."""
        if not os.path.isdir(self.game_dir):
            return 'Game folder not found: ' + self.game_dir
        if not self.index.loaded or self.index.error:
            return self.index.error or 'Bundled VFS index could not be loaded'
        if not os.path.isdir(os.path.join(self.game_dir, 'archives_win64')):
            return 'archives_win64 was not found in the game folder'
        return ''

    def plan(self, categories=None, path_filter=''):
        cats = [c.strip().lower() for c in (categories or CATEGORY_ORDER) if c.strip()]
        if 'all' in cats:
            cats = list(CATEGORY_ORDER)
        cats = [c for c in CATEGORY_ORDER if c in cats]
        flt = (path_filter or '').lower()
        lists = {}
        for c in cats:
            lists[c] = [e for e in self.index.entries
                        if matches_category(c, e) and (not flt or flt in e.rel.lower())]
        return lists

    def apex(self):
        if self._apex is None:
            game_root = os.path.join(self.game_dir, 'archives_win64')
            tool_dir = self.apex_tool_dir
            if not tool_dir:
                tool_dir = B.find_apexpredator(os.path.dirname(self.resource_dir), self.game_dir)
            self._apex = B.Apex(tool_dir, game_root)
        return self._apex

    def manifest_path(self):
        return os.path.join(self.decoded_dir, 'decode_manifest.tsv')

    def load_done(self):
        done = set()
        path = self.manifest_path()
        if os.path.isfile(path):
            try:
                with open(path, 'r', encoding='utf-8', errors='replace') as f:
                    for ln in f:
                        p = ln.rstrip('\n').split('\t')
                        if len(p) >= 3 and p[1] == 'ok':
                            done.add((p[0], p[2]))
            except Exception:
                pass
        return done

    def output_for(self, cat, entry):
        return out_rel_for(cat, entry.rel)

    def is_done(self, cat, entry):
        p = os.path.join(self.decoded_dir, self.output_for(cat, entry).replace('/', os.sep))
        if cat == 'models':
            return os.path.isdir(p) and any(f.lower().endswith('.gltf')
                                            for _, _, fs in os.walk(p) for f in fs)
        return os.path.isfile(p)

    def _raw_path(self, entry):
        dst = os.path.join(self.unpacked_dir, *[x for x in entry.rel.split('/') if x not in ('', '.')])
        return self.unpacker.extract(entry, dst_path=dst)

    def _cleanup_raw(self, path):
        if self.keep_unpacked:
            return
        try:
            os.remove(path)
        except OSError:
            pass

    # ------------------------------------------------------------ unpack
    def unpack_all(self, progress=None, cancel=None, limit=0):
        """Unpack every raw game file below <out>/unpacked."""
        return self.unpacker.extract_all(self.unpacked_dir, progress=progress,
                                         cancel=cancel, limit=limit)

    # ------------------------------------------------------------ decode one
    def decode_entry(self, cat, entry, cancel=None):
        """Decode one file. Returns (out_rel, output_size, note)."""
        rel = entry.rel
        out_rel = self.output_for(cat, entry)
        dst = os.path.join(self.decoded_dir, out_rel.replace('/', os.sep))
        note = ''
        if cat == 'models':
            apex = self.apex()
            if not apex.ok:
                raise RuntimeError('ApexPredator was not found (need ApexPredator.exe and hashes.db)')
            tmpdir = tempfile.mkdtemp(prefix='gz_bulk_mdl_', dir=B.cache_dir())
            try:
                gltf = apex.export_model(rel, tmpdir)
                base_dir = os.path.join(self.decoded_dir, out_rel.replace('/', os.sep))
                if os.path.isdir(base_dir):
                    shutil.rmtree(base_dir)
                os.makedirs(os.path.dirname(base_dir.rstrip('/\\')), exist_ok=True)
                shutil.copytree(tmpdir, base_dir)
                inner = os.path.relpath(gltf, tmpdir).replace('\\', '/')
                size = sum(os.path.getsize(os.path.join(dp, fn))
                           for dp, _, fns in os.walk(base_dir) for fn in fns)
                return out_rel + inner, size, note
            finally:
                shutil.rmtree(tmpdir, ignore_errors=True)

        # Everything else decodes from the raw file.
        src = self._raw_path(entry)
        try:
            if cat == 'scripts':
                raw = self.unpacker.read_bytes(entry)
                text = self.plain.dump_bytes(raw, 'adf', ftype=entry.file_type,
                                             sub_type=entry.sub_type, rel=rel)
                _write_text(dst, S.decode_graph(text, rel))
                _write_text(os.path.splitext(dst)[0] + '.json', S.decode_graph_json(text, rel))
                _write_text(os.path.splitext(dst)[0] + '.adf.txt', text)
                size = os.path.getsize(dst)
            elif cat == 'textures':
                im = decode_ddsc_file(src, self.vendor_dir)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                tmp = dst + '.part.png'
                im.save(tmp)
                os.replace(tmp, dst)
                size = os.path.getsize(dst)
            elif cat == 'sounds':
                tmpdir = tempfile.mkdtemp(prefix='gz_bulk_snd_', dir=B.cache_dir())
                try:
                    wav, _info = B.decode_audio(src, tmpdir)
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    shutil.copyfile(wav, dst + '.part.wav')
                    os.replace(dst + '.part.wav', dst)
                finally:
                    shutil.rmtree(tmpdir, ignore_errors=True)
                size = os.path.getsize(dst)
            elif cat == 'data':
                ft = entry.file_type
                kind = 'rtpc' if (ft == 'rtpc' or DC.classify(rel, ft) == 'rtpc') else 'adf'
                try:
                    if ft == 'rtpc':
                        raw = self.unpacker.read_bytes(entry)
                        text = self.plain.dump_rtpc_bytes(raw)
                    else:
                        raw = self.unpacker.read_bytes(entry)
                        parent = None
                        if ft == 'adfb':
                            buf, off, length = self.unpacker.read_parent_slice(entry)
                            if buf is not None:
                                parent = (buf, off, length)
                        text = self.plain.dump_adf_bytes(raw, ft or 'adf', entry.sub_type,
                                                         rel=rel, parent=parent)
                except Exception as e:
                    # Bare sub-instances whose type is unknown still get a readable summary.
                    text = DC.generic_summary(src, rel, note='exact dump failed: {}: {}'.format(
                        type(e).__name__, e))
                    note = 'fallback summary: {}'.format(type(e).__name__)
                _write_text(dst, text)
                size = os.path.getsize(dst)
            elif cat == 'riff':
                _write_text(dst, DC.riff_summary(src, rel))
                size = os.path.getsize(dst)
            elif cat == 'text':
                with open(src, 'r', encoding='utf-8', errors='replace') as f:
                    text = f.read()
                if rel_ext(rel) == '.json':
                    text = DC.pretty_json(text)
                _write_text(dst, text)
                size = os.path.getsize(dst)
            else:
                _write_text(dst, DC.readable_text(src, rel, entry.file_type))
                size = os.path.getsize(dst)
        finally:
            self._cleanup_raw(src)
        return out_rel, size, note

    # ------------------------------------------------------------ run
    def run(self, categories=None, path_filter='', limit=0, cancel=None,
            force=False, per_category_limit=0):
        """Unpack + decode. Returns a result dict with counts and errors."""
        problem = self.problem()
        if problem:
            return {'ok': False, 'error': problem, 'ok_count': 0, 'errors': 1}
        os.makedirs(self.decoded_dir, exist_ok=True)
        os.makedirs(self.unpacked_dir, exist_ok=True)
        lists = self.plan(categories, path_filter)
        manifest = self.manifest_path()
        done = self.load_done()
        new_file = not os.path.isfile(manifest)
        total_planned = 0
        for c in lists:
            total_planned += sum(1 for e in lists[c] if force or not self.is_done(c, e))
        self.log('Plan: ' + ', '.join('{} {}'.format(c, len(lists[c])) for c in lists) +
                 '  -  to do: {}'.format(total_planned))

        counts = {'ok_count': 0, 'skipped': 0, 'errors': 0}
        errors = []
        t_start = time.time()
        with open(manifest, 'a', encoding='utf-8', newline='') as mf:
            if new_file:
                mf.write('category\tstatus\tsource\toutput\tsize_bytes\tseconds\tnote\n')
                mf.flush()

            def write_row(cat, status, rel, out_rel, size, secs, note=''):
                mf.write('{}\t{}\t{}\t{}\t{}\t{:.2f}\t{}\n'.format(
                    cat, status, rel, out_rel, size, secs,
                    str(note).replace('\t', ' ').replace('\n', ' ')[:300]))
                mf.flush()

            for cat in lists:
                items = lists[cat]
                if not force:
                    todo = [e for e in items if not self.is_done(cat, e)]
                    counts['skipped'] += len(items) - len(todo)
                    items = todo
                if per_category_limit:
                    items = items[:per_category_limit]
                self.log('== {}: {} file(s) to do =='.format(cat, len(items)))
                for idx, entry in enumerate(items, 1):
                    if cancel is not None and cancel.is_set():
                        self.log('Stopped by request.')
                        return {'ok': False, 'cancelled': True, 'elapsed': time.time() - t_start,
                                'errors_list': errors, **counts}
                    if limit and counts['ok_count'] >= limit:
                        break
                    t0 = time.time()
                    out_rel = self.output_for(cat, entry)
                    try:
                        out_rel, size, note = self.decode_entry(cat, entry, cancel)
                        secs = time.time() - t0
                        counts['ok_count'] += 1
                        write_row(cat, 'ok', entry.rel, out_rel, size, secs, note)
                        if cat in ('scripts', 'data', 'models') or idx % 25 == 0 or idx == len(items):
                            self.log('  [{}/{}] {} -> {} ({} bytes, {:.2f}s)'.format(
                                idx, len(items), entry.rel, out_rel, size, secs))
                    except Exception as e:
                        secs = time.time() - t0
                        counts['errors'] += 1
                        msg = '{}: {}'.format(type(e).__name__, e)
                        errors.append('{}: {}'.format(entry.rel, msg))
                        write_row(cat, 'error', entry.rel, out_rel, 0, secs, msg)
                        self.log('  ERROR {}: {}'.format(entry.rel, msg))
                if limit and counts['ok_count'] >= limit:
                    break
        self.log('Done: ok={} skipped={} error={}  elapsed={:.1f}s'.format(
            counts['ok_count'], counts['skipped'], counts['errors'], time.time() - t_start))
        return {'ok': counts['errors'] == 0, 'elapsed': time.time() - t_start,
                'errors_list': errors, **counts}


def default_out_dir(game_dir=None, cfg=None, app_dir=None):
    """Default decompile output folder."""
    cfg = cfg or {}
    cand = cfg.get('decompile_out')
    if cand:
        return cand
    if game_dir:
        existing = os.path.join(game_dir, 'ModDev')
        if os.path.isdir(existing):
            return existing
    docs = os.path.join(os.path.expanduser('~'), 'Documents', 'ImprovisedGZStudio')
    return docs


def _print_log(msg):
    print(msg, flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description='Decompile a Generation Zero install to readable files.')
    ap.add_argument('--game', default='', help='Generation Zero game folder')
    ap.add_argument('--out', default='', help='output folder (default <game>/ModDev or Documents/ImprovisedGZStudio)')
    ap.add_argument('--what', default='all', help='comma list: ' + ','.join(CATEGORY_ORDER) + ' or all')
    ap.add_argument('--filter', default='', help='only paths containing this text')
    ap.add_argument('--limit', type=int, default=0, help='stop after this many decoded files')
    ap.add_argument('--per-category-limit', type=int, default=0, help='max files per category (testing)')
    ap.add_argument('--unpack-only', action='store_true', help='only unpack raw files, do not decode')
    ap.add_argument('--force', action='store_true', help='redo files that already exist')
    ap.add_argument('--discard-raw', action='store_true', help='do not keep the unpacked raw files')
    args = ap.parse_args(argv)

    appd = os.path.dirname(os.path.abspath(__file__))
    res = os.path.join(appd, 'resources')
    vendor = os.path.join(appd, 'vendor')
    game = args.game
    if not game:
        # Walk up from the app to find the game install.
        here = appd
        for _ in range(8):
            if os.path.isdir(os.path.join(here, 'archives_win64')):
                game = here
                break
            parent = os.path.dirname(here)
            if parent == here:
                break
            here = parent
    if not game:
        print('ERROR: game folder not found; use --game <folder>', flush=True)
        return 2
    out = args.out or default_out_dir(game, {}, appd)
    job = DecompileAll(game, out, res, vendor, keep_unpacked=not args.discard_raw, log=_print_log)
    problem = job.problem()
    if problem:
        print('ERROR: ' + problem, flush=True)
        return 2
    if args.unpack_only:
        written, skipped, failed, errors = job.unpack_all()
        print('Unpacked: written={} skipped={} failed={}'.format(written, skipped, failed))
        for e in errors[:10]:
            print('  FAIL', e)
        return 0 if not failed else 1
    res_dict = job.run(categories=[c for c in args.what.split(',') if c.strip()],
                       path_filter=args.filter, limit=args.limit, force=args.force,
                       per_category_limit=args.per_category_limit)
    if res_dict.get('error'):
        print('ERROR: ' + res_dict['error'], flush=True)
        return 2
    for e in res_dict.get('errors_list', [])[:20]:
        print('  FAIL', e)
    return 0 if res_dict.get('ok') else 1


if __name__ == '__main__':
    sys.exit(main())
