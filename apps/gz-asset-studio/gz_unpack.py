"""Unpack Generation Zero game archives with the bundled VFS index.

The app ships resources/gz_vfs_index.tsv.gz (built by
examples/build_portable_index.py). Each row gives the VFS path, DECA file type,
size and the archive offset slices that hold the file bytes. This module reads
those slices straight out of <Game>\\archives_win64 (and the unarchived files in
the game folder) and writes plain files. No game archives are changed.
"""
import gzip
import io
import os
import sys
import threading

INDEX_NAME = 'gz_vfs_index.tsv.gz'
CONTENT_CACHE = 3          # decoded parent containers kept in memory
CACHE_MAX_BYTES = 96 * 1024 * 1024


class VfsEntry:
    __slots__ = ('rel', 'file_type', 'size', 'src', 'path', 'slices', 'sub_type')

    def __init__(self, rel, file_type, size, src, path, slices, sub_type):
        self.rel = rel
        self.file_type = file_type
        self.size = size
        self.src = src
        self.path = path
        self.slices = slices
        self.sub_type = sub_type

    def __repr__(self):
        return '<VfsEntry {} {} {}>'.format(self.rel, self.file_type, self.size)


class VfsIndex:
    """Bundled list of every unpacked file plus how to read it from the game."""

    def __init__(self, resource_dir):
        self.resource_dir = resource_dir
        self.entries = []
        self.by_rel = {}
        self.loaded = False
        self.error = None
        self._lock = threading.Lock()
        self._cache = {}
        self._cache_order = []

    def index_path(self):
        return os.path.join(self.resource_dir, INDEX_NAME)

    def load(self):
        if self.loaded:
            return self
        path = self.index_path()
        if not os.path.isfile(path):
            self.error = 'Bundled VFS index not found: ' + path
            self.loaded = True
            return self
        try:
            with gzip.open(path, 'rt', encoding='utf-8', newline='\n') as f:
                header = f.readline().rstrip('\n').split('\t')
                for ln in f:
                    p = ln.rstrip('\n').split('\t')
                    if len(p) < 6:
                        continue
                    slices = []
                    if p[5]:
                        for tok in p[5].split(';'):
                            parts = tok.split(':')
                            comp = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
                            slices.append((int(parts[0]), int(parts[1]), comp))
                    sub = int(p[6]) if len(p) > 6 and p[6].isdigit() else 0
                    e = VfsEntry(p[0], p[1], int(p[2]) if p[2].isdigit() else 0,
                                 p[3], p[4], slices, sub)
                    self.entries.append(e)
                    self.by_rel[e.rel] = e
        except Exception as e:
            self.error = 'Cannot read VFS index: {}: {}'.format(type(e).__name__, e)
        self.loaded = True
        return self

    def counts(self):
        out = {}
        for e in self.entries:
            out[e.file_type] = out.get(e.file_type, 0) + 1
        return out


def _clean_rel(p):
    return (p or '').replace('\\', '/').strip('/')


class Unpacker:
    """Reads file bytes from the game install using the bundled VFS index."""

    def __init__(self, game_dir, index, vendor_dir=None):
        self.game_dir = os.path.abspath(game_dir) if game_dir else ''
        self.index = index.load()
        self.vendor_dir = vendor_dir
        self._cache = {}
        self._cache_order = []
        self._lock = threading.Lock()

    def ok(self):
        return bool(self.game_dir and os.path.isdir(self.game_dir) and
                    self.index.loaded and not self.index.error)

    def _arc_path(self, entry):
        return os.path.join(self.game_dir, entry.path.replace('/', os.sep))

    def _cached(self, key):
        with self._lock:
            if key in self._cache:
                return self._cache[key]
        return None

    def _store_cache(self, key, data):
        with self._lock:
            self._cache[key] = data
            self._cache_order.append(key)
            while len(self._cache_order) > CONTENT_CACHE or (
                    sum(len(v) for v in self._cache.values()) > CACHE_MAX_BYTES and
                    len(self._cache_order) > 1):
                old = self._cache_order.pop(0)
                self._cache.pop(old, None)

    def read_bytes(self, entry):
        """Return the raw bytes of a file (entry is a VfsEntry or a VFS path)."""
        if isinstance(entry, str):
            entry = self.index.by_rel.get(entry)
            if entry is None:
                raise KeyError('Not in the bundled index: ' + str(entry))
        if entry.src == 'file':
            path = os.path.join(self.game_dir, entry.path.replace('/', os.sep))
            with open(path, 'rb') as f:
                return f.read()
        # Resolve the outermost slice (container) first, then slice inward.
        # A container slice with compression 0xff is AAF/zlib compressed.
        outer_off, outer_len, outer_comp = entry.slices[0]
        if len(entry.slices) > 1:
            key = (entry.path, outer_off, outer_len)
            data = self._cached(key)
            if data is None:
                with open(self._arc_path(entry), 'rb') as f:
                    f.seek(outer_off)
                    data = f.read(outer_len)
                if outer_comp:
                    data = self._decompress(data)
                self._store_cache(key, data)
            for off, length, comp in entry.slices[1:]:
                data = data[off:off + length]
                if comp and len(entry.slices) > 2:
                    data = self._decompress(data)
            return data
        with open(self._arc_path(entry), 'rb') as f:
            f.seek(outer_off)
            data = f.read(outer_len)
        if outer_comp:
            data = self._decompress(data)
        return data

    def read_parent_slice(self, entry):
        """Return (parent_buffer, offset, length) for a nested entry.

        ADFB sub-instances need the whole parent container buffer plus their
        offset inside it, because their array data lives outside their own
        struct bytes. Returns (None, 0, 0) for top-level entries.
        """
        if isinstance(entry, str):
            entry = self.index.by_rel.get(entry)
            if entry is None:
                raise KeyError('Not in the bundled index: ' + str(entry))
        if entry.src != 'arc' or len(entry.slices) < 2:
            return None, 0, 0
        outer_off, outer_len, outer_comp = entry.slices[0]
        if len(entry.slices) > 2:
            key = (entry.path, outer_off, outer_len)
            data = self._cached(key)
            if data is None:
                with open(self._arc_path(entry), 'rb') as f:
                    f.seek(outer_off)
                    data = f.read(outer_len)
                if outer_comp:
                    data = self._decompress(data)
                self._store_cache(key, data)
            for off, length, comp in entry.slices[1:-1]:
                data = data[off:off + length]
                if comp:
                    data = self._decompress(data)
        else:
            with open(self._arc_path(entry), 'rb') as f:
                f.seek(outer_off)
                data = f.read(outer_len)
            if outer_comp:
                data = self._decompress(data)
        off, length, _comp = entry.slices[-1]
        return data, off, length

    def _decompress(self, raw):
        vendor = self.vendor_dir
        if vendor and vendor not in sys.path:
            sys.path.insert(0, vendor)
        from deca.ff_aaf import extract_aaf
        from deca.file import ArchiveFile
        return extract_aaf(ArchiveFile(io.BytesIO(raw)))

    def extract(self, entry, dst_path=None, out_root=None, force=False):
        """Write one file to disk. Returns the written path."""
        if isinstance(entry, str):
            rel = _clean_rel(entry)
            entry = self.index.by_rel.get(rel)
            if entry is None:
                raise KeyError('Not in the bundled index: ' + rel)
        if out_root is None and dst_path is None:
            raise ValueError('dst_path or out_root is required')
        if dst_path is None:
            dst_path = os.path.join(out_root, *[_clean_rel(p) for p in entry.rel.split('/')])
        if not force and os.path.isfile(dst_path) and os.path.getsize(dst_path) == entry.size:
            return dst_path
        data = self.read_bytes(entry)
        parent = os.path.dirname(dst_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        tmp = dst_path + '.part'
        with open(tmp, 'wb') as f:
            f.write(data)
        os.replace(tmp, dst_path)
        return dst_path

    def extract_all(self, out_root, progress=None, cancel=None, limit=0):
        """Unpack every file of the index below out_root. Returns (written, skipped, failed)."""
        out_root = os.path.abspath(out_root)
        os.makedirs(out_root, exist_ok=True)
        written = skipped = failed = 0
        errors = []
        total = len(self.index.entries)
        try:
            with open(os.path.join(out_root, '_manifest.tsv'), 'w', encoding='utf-8',
                      newline='\n') as mf:
                mf.write('relpath\tsize\tfile_type\tnode_id\n')
                for e in self.index.entries:
                    mf.write('{}\t{}\t{}\t.\n'.format(e.rel, e.size, e.file_type))
        except OSError:
            pass
        for i, e in enumerate(self.index.entries):
            if cancel is not None and cancel.is_set():
                break
            if limit and written >= limit:
                break
            dst = os.path.join(out_root, *[_clean_rel(p) for p in e.rel.split('/')])
            try:
                if os.path.isfile(dst) and os.path.getsize(dst) == e.size:
                    skipped += 1
                else:
                    self.extract(e, dst_path=dst)
                    written += 1
            except Exception as ex:
                failed += 1
                if len(errors) < 200:
                    errors.append('{}: {}: {}'.format(e.rel, type(ex).__name__, ex))
            if progress is not None and (i % 50 == 0 or i + 1 == total):
                progress(i + 1, total, e.rel)
        return written, skipped, failed, errors
