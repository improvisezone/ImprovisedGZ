"""Decode ADF and RTPC files from raw bytes without the DECA work database.

The DECA database (cache/deca-work/gz, about 1 GB, built in hours) is not
needed to read game data. This module uses the vendored DECA parsers with:

- ADF type definitions bundled in resources/gz_adf_types.pkl.gz, plus the
  definitions embedded in GenerationZero_F.exe and the recovered types from
  gz_decompile;
- readable string names bundled in resources/gz_strings.jsonl.gz.

It produces the same text dumps as gz_backends.DecaText, so scripts can be
decoded with gz_scripts and the existing viewers still work on a fresh machine.
"""
import gzip
import json
import os
import sys
import threading

_BUNDLED_TYPES = None
_BUNDLED_STRINGS = None
_LOCK = threading.Lock()


def _ensure_vendor(vendor_dir):
    if vendor_dir and vendor_dir not in sys.path:
        sys.path.insert(0, vendor_dir)


def load_bundled_types(resource_dir):
    """Return {type_hash: TypeDef} from the bundled schema file."""
    global _BUNDLED_TYPES
    if _BUNDLED_TYPES is not None:
        return _BUNDLED_TYPES
    import pickle
    path = os.path.join(resource_dir, 'gz_adf_types.pkl.gz')
    types = {}
    if os.path.isfile(path):
        try:
            with gzip.open(path, 'rb') as f:
                types = pickle.loads(f.read())
            if not isinstance(types, dict):
                types = {}
        except Exception:
            types = {}
    _BUNDLED_TYPES = types
    return types


def load_bundled_strings(resource_dir):
    """Return (by32, by48, by64, rows) hash -> readable string maps."""
    global _BUNDLED_STRINGS
    if _BUNDLED_STRINGS is not None:
        return _BUNDLED_STRINGS
    by32, by48, by64 = {}, {}, {}
    rows = []
    path = os.path.join(resource_dir, 'gz_strings.jsonl.gz')
    if os.path.isfile(path):
        try:
            with gzip.open(path, 'rt', encoding='utf-8', newline='\n') as f:
                for ln in f:
                    try:
                        h32, h48, h64, s = json.loads(ln)
                    except Exception:
                        continue
                    rows.append((h32, h48, h64, s))
                    by32.setdefault(h32, s)
                    by48.setdefault(h48, s)
                    by64.setdefault(h64, s)
        except Exception:
            pass
    _BUNDLED_STRINGS = (by32, by48, by64, rows)
    return _BUNDLED_STRINGS


class PlainDeca:
    """Decode ADF / ADFB / RTPC bytes with bundled schema and string names.

    Also gives the small VFS surface DECA's dump code expects, so it can stand
    in for gz_backends.DecaText on a machine without the DECA database.
    """

    def __init__(self, vendor_dir, resource_dir, exe_path=None, index=None, unpacker=None):
        self.vendor_dir = vendor_dir
        self.resource_dir = resource_dir
        self.exe_path = exe_path
        self.index = index
        self.unpacker = unpacker
        self.adf_db = None
        self._ready_lock = threading.Lock()
        self._strings = None

    # ------------------------------------------------ VFS surface for dump code
    @property
    def strings(self):
        if self._strings is None:
            self._strings = load_bundled_strings(self.resource_dir)
        return self._strings

    def hash_string_match(self, hash32=None, hash48=None, hash64=None, ext_hash32=None,
                          string=None, to_dict=False):
        by32, by48, by64, rows = self.strings
        found = None
        if hash32 is not None:
            if hash32 & 0xFFFFFFFF != hash32:
                return {}
                # (DECA returns an empty list for out-of-range hashes)
            name = by32.get(hash32)
            found = [(0, name.encode('utf-8'), hash32, 0, 0, 0)] if name is not None else []
        elif hash48 is not None:
            if hash48 & 0xFFFFFFFFFFFF != hash48:
                return []
            name = by48.get(hash48)
            found = [(0, name.encode('utf-8'), 0, hash48, 0, 0)] if name is not None else []
        elif hash64 is not None:
            name = by64.get(hash64)
            found = [(0, name.encode('utf-8'), 0, 0, hash64, 0)] if name is not None else []
        elif string is not None:
            if isinstance(string, bytes):
                string = string.decode('utf-8', 'replace')
            found = []
            for i, (h32, h48, h64, s) in enumerate(rows):
                if s == string:
                    found.append((i, s.encode('utf-8'), h32, h48, h64, 0))
        else:
            found = []
        if to_dict:
            return {r[0]: r[1:] for r in found}
        return found

    def lookup_equipment_from_name(self, name):
        return None

    def lookup_equipment_from_hash(self, hash_code):
        return None

    def lookup_translation_from_name(self, name, default=None):
        return default

    def lookup_note_from_file_path(self, path):
        return ''

    # ------------------------------------------------ decoder setup
    def _ensure(self):
        if self.adf_db is not None:
            return
        with self._ready_lock:
            if self.adf_db is not None:
                return
            _ensure_vendor(self.vendor_dir)
            import contextlib
            import io
            from deca.ff_adf import AdfDatabase
            import gz_decompile as DC
            db = AdfDatabase(None)
            db.type_map_def = {}
            db.type_missing = set()
            for k, td in load_bundled_types(self.resource_dir).items():
                db.type_map_def[k] = td
            if self.exe_path and os.path.isfile(self.exe_path):
                try:
                    with contextlib.redirect_stdout(io.StringIO()):
                        for k, td in DC.exe_adf_types(self.exe_path).items():
                            db.type_map_def.setdefault(k, td)
                except Exception:
                    pass
            try:
                for k, td in DC.recovered_adf_types().items():
                    db.type_map_def.setdefault(k, td)
            except Exception:
                pass
            self.adf_db = db

    # ------------------------------------------------ index lookup helpers
    def entry_for(self, rel):
        if self.index is None or not rel:
            return None
        return self.index.by_rel.get((rel or '').replace('\\', '/').lstrip('/'))

    def node_file_type(self, rel):
        e = self.entry_for(rel)
        return e.file_type if e is not None else None

    def node_sub_type(self, rel):
        e = self.entry_for(rel)
        return e.sub_type if e is not None else None

    def node_kind(self, rel):
        ft = self.node_file_type(rel)
        if ft == 'rtpc':
            return 'rtpc'
        if ft in ('adf', 'adf0', 'adf5', 'adfb'):
            return 'adf'
        return None

    # ------------------------------------------------ dumps
    def dump_adf_bytes(self, raw, ftype='adf', sub_type=0, rel='', parent=None):
        """parent: optional (buffer, offset, length) of the full ADFB container."""
        self._ensure()
        from deca.errors import EDecaMissingAdfType
        db = self.adf_db
        with _LOCK:
            try:
                if ftype == 'adfb':
                    if parent is not None:
                        adf = db._load_adf_bare(parent[0], sub_type, parent[1], parent[2])
                    else:
                        adf = db._load_adf_bare(raw, sub_type, 0, len(raw))
                elif ftype == 'adf0':
                    import struct
                    adf_type = sub_type or struct.unpack('<I', raw[4:8])[0]
                    adf = db._load_adf_bare(raw[8:], adf_type, 0, len(raw) - 8)
                elif ftype == 'adf5':
                    adf = db._load_adf(raw[5:])
                else:
                    adf = db._load_adf(raw)
            except EDecaMissingAdfType as ae:
                raise ValueError('ADF type 0x{:08x} is not known (schema missing)'.format(
                    ae.type_id & 0xFFFFFFFF))
            if adf is None:
                raise ValueError('DECA could not parse ADF data')
            return adf.dump_to_string(self)
        # not reached

    def dump_rtpc_bytes(self, raw):
        _ensure_vendor(self.vendor_dir)
        from deca.ff_rtpc import RtpcVisitorDumpToString
        with _LOCK:
            dump = RtpcVisitorDumpToString(self)
            dump.visit(raw)
            return dump.result()

    def _adfb_parent(self, rel):
        e = self.entry_for(rel)
        if e is None or self.unpacker is None:
            return None
        try:
            buf, off, length = self.unpacker.read_parent_slice(e)
        except Exception:
            return None
        if buf is None:
            return None
        return (buf, off, length)

    def dump_bytes(self, raw, kind, ftype='', sub_type=0, rel='', parent=None):
        if kind == 'rtpc' or raw[:4] == b'RTPC':
            return self.dump_rtpc_bytes(raw)
        return self.dump_adf_bytes(raw, ftype or 'adf', sub_type or 0, rel=rel, parent=parent)

    def dump_file(self, path, kind=None, rel=''):
        """Decode an unpacked raw game file (ADF / ADFB / RTPC)."""
        with open(path, 'rb') as f:
            raw = f.read()
        if kind is None:
            if raw[:4] == b'RTPC':
                kind = 'rtpc'
            else:
                kind = 'adf'
        e = self.entry_for(rel)
        ftype = e.file_type if e is not None else 'adf'
        sub = e.sub_type if e is not None else 0
        parent = self._adfb_parent(rel) if ftype == 'adfb' else None
        return self.dump_bytes(raw, kind, ftype=ftype, sub_type=sub, rel=rel, parent=parent)
