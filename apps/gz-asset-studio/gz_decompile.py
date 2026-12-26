"""Complete readable-decode helpers for Generation Zero file types.

Every file type in the unpacked game has a readable form here:

  ADF family (adf/adf0/adf5/adfb, graphc, tunec, ...)  DECA exact ADF text
  RTPC family (rtpc, epe, blo, afsmb, asb, .bin RTPC)  DECA exact RTPC text
  graphc                                              readable graph + JSON + exact ADF
  ddsc/dds/bmp/png                                    image decode (ImprovisedGZ Studio)
  modelc/meshc/hrmeshc/ban                            GLTF / animation view (ApexPredator)
  fsb5c/fmod_bankc/riff                               WAV / bank streams (vgmstream)
  sarc                                                archive index (entries + types)
  tag0/ban/bsk/pfs/pfxc/brd                           TAG0 container summary + names
  gfx/cfx                                             Scaleform GFX tag/string summary
  obc                                                 occluder table (20 floats per row)
  gdc/deca                                            global data container summary
  txt/json/xml/...                                    plain text (JSON is pretty-printed)
  anything else                                       typed header + strings + hex preview

The exact editable form is the DECA text dump for ADF/RTPC/script data (value
edits compile back with gz_pack), the image editor for DDSC, and the raw hex
editor for container/other binary formats. This module never writes game files.
"""
import json
import os
import re
import struct
import zlib

APP_DIR = os.path.dirname(os.path.abspath(__file__))
VENDOR_DIR = os.path.join(APP_DIR, 'vendor')

IMAGE_EXTS = {'ddsc', 'dds', 'bmp', 'png', 'jpg', 'jpeg', 'atx', 'hmddsc', 'gif'}
MODEL_EXTS = {'modelc', 'meshc', 'hrmeshc', 'gltf', 'glb'}
AUDIO_EXTS = {'fsb5c', 'wav', 'ogg', 'mp3', 'flac'}
SCRIPT_EXTS = {'graphc'}
TAG0_EXTS = {'tag0', 'ban', 'bsk', 'pfs', 'pfxc', 'brd', 'physicsc', 'h2014'}
GFX_EXTS = {'gfx', 'cfx'}
TEXT_EXTS = {'txt', 'tsv', 'csv', 'json', 'xml', 'md', 'ini', 'cfg', 'log', 'yaml', 'yml'}

KIND_LABEL = {
    'adf': 'ADF game data (DECA exact dump)',
    'rtpc': 'RTPC game data (DECA exact dump)',
    'script': 'GraphLib script graph',
    'image': 'Texture / image',
    'model': 'Model / animation geometry',
    'audio': 'Sound file',
    'bank': 'FMOD bank with FSB5 audio',
    'sarc': 'SARC archive',
    'tag0': 'Havok TAG0 tagfile',
    'gfx': 'Scaleform GFX/CFX UI file',
    'obc': 'OBC occluder table',
    'gdc': 'GDC/DECA global data container',
    'riff': 'RIFF container',
    'text': 'Text',
    'unknown': 'Unknown binary',
}

EDIT_MODE = {
    'adf': 'exact text dump; value edits compile back (gz_pack; ADFB sub-instances read-only)',
    'rtpc': 'exact text dump; value edits compile back (gz_pack)',
    'script': 'exact ADF dump compiles values back (gz_pack); readable graph + JSON replica',
    'image': 'image editor; DDSC recompiles back (BC1-BC5/RGBA8/RG8/R8/RGBA16F)',
    'model': 'view/export; hex edit or external authoring tool',
    'audio': 'view/export WAV; hex edit',
    'bank': 'stream picker/view/export WAV; hex edit',
    'sarc': 'entry index; extract entries; hex edit',
    'tag0': 'readable summary; hex edit',
    'gfx': 'readable summary; edit with hex/Flash tool',
    'obc': 'float table summary; hex/table edit',
    'gdc': 'readable summary; hex edit',
    'riff': 'chunk summary; hex edit',
    'text': 'text editor',
    'unknown': 'readable summary + hex editor (raw bytes)',
}


def _ext(rel):
    return os.path.splitext(rel or '')[1].lower().lstrip('.')


def classify(rel, file_type='', path=None):
    """Return the decoder kind for a VFS path (and optional DECA file_type)."""
    ext = _ext(rel)
    ft = (file_type or '').lower()
    if ext == 'sarc' or ft == 'sarc':
        return 'sarc'
    if ext in IMAGE_EXTS or ft in ('avtx', 'dds', 'bmp'):
        return 'image'
    if ext in MODEL_EXTS:
        return 'model'
    if ext in SCRIPT_EXTS:
        return 'script'
    if ext == 'fsb5c' or ft == 'fsb5c':
        return 'audio'
    if ft in ('adf', 'adf0', 'adf5', 'adfb'):
        return 'adf'
    if ft == 'rtpc':
        return 'rtpc'
    if ext == 'rtpc' or ext in ('epe', 'blo', 'afsmb', 'asb'):
        return 'rtpc'
    if ext in ('adf', 'adf0', 'adf5') or ext.endswith('tunec') or ext.endswith('attribsc'):
        return 'adf'
    if ext == 'fmod_bankc':
        return 'bank'
    if ext == 'fmod_sbankc':
        return 'text'
    if ext == 'riff' or ft == 'riff':
        if path and _file_contains(path, b'FSB5'):
            return 'bank'
        return 'riff'
    if ext in TAG0_EXTS or ft == 'tag0':
        return 'tag0'
    if ext in GFX_EXTS or ft == 'gfx':
        return 'gfx'
    if ext == 'obc' or ft == 'obc':
        return 'obc'
    if ext == 'deca' or ft == 'gdc':
        return 'gdc'
    if ext in TEXT_EXTS or ft == 'txt':
        return 'text'
    # Named game data extensions that are ADF/RTPC but whose DECA type may be missing.
    if ext in ('streampatch', 'effc', 'vmodc', 'trim', 'mdic', 'sattribsc', 'collectionc',
               'animal_groups', 'disableatdistance', 'location_summary', 'lootcrates',
               'networkobjects', 'machineinterests', 'machine_organs', 'linked_pois',
               'shader_bundle', 'bmp_datac'):
        return 'adf'
    return 'unknown'


def _file_contains(path, needle, limit=2 * 1024 * 1024):
    try:
        with open(path, 'rb') as f:
            return needle in f.read(limit)
    except OSError:
        return False


def edit_mode(kind):
    return EDIT_MODE.get(kind, EDIT_MODE['unknown'])


def _ensure_vendor():
    import sys
    if VENDOR_DIR not in sys.path:
        sys.path.insert(0, VENDOR_DIR)


_EXE_ADF_TYPES = {}


def exe_adf_types(exe_path):
    """Load ADF typedefs embedded in the game exe (cached per path).

    The DECA database has records for ADFB types, but many are marked missing
    because the DB build did not parse the ADF tables embedded in
    GenerationZero_F.exe. This parses those tables once, so ADFB files such as
    *.sattribsc and *.wtunec decode with their real type definitions.
    """
    if not exe_path:
        return {}
    key = os.path.abspath(exe_path)
    if key in _EXE_ADF_TYPES:
        return _EXE_ADF_TYPES[key]
    if not os.path.isfile(key):
        return {}
    _ensure_vendor()
    import contextlib
    import io
    from deca.ff_adf import AdfDatabase
    db = AdfDatabase(None)
    with contextlib.redirect_stdout(io.StringIO()):
        db.process_adf_in_exe(key, 1)
    _EXE_ADF_TYPES[key] = db.type_map_def
    return db.type_map_def


# Synthetic ADF typedefs recovered from raw GDC data for the 15 ADFB types
# whose type definitions are not stored in the exe, DECA DB, or scanned ADF
# files. Original member names are not recoverable; member names are positional
# (f_<hex offset>) except where noted.
_RECOVERED_ADF_TYPES = None


def recovered_adf_types():
    """Return synthetic ADF typedefs for the 15 missing ADFB types.

    Layouts were recovered from the raw global.gdc.DECA data (descriptor
    offsets, element strides, scalar value ranges) and exe access code. All
    recovered top-level types keep their original file_sub_type hash.
    """
    global _RECOVERED_ADF_TYPES
    if _RECOVERED_ADF_TYPES is not None:
        return _RECOVERED_ADF_TYPES
    _ensure_vendor()
    from deca.ff_adf import TypeDef, MemberDef

    U8 = 0x0ca2821d
    U16 = 0x86d152bd
    U32 = 0x075e4e4f
    S32 = 0x192fe633
    F32 = 0x7515a207
    STR = 0x8955583e
    prim_size = {U8: 1, U16: 2, U32: 4, S32: 4, F32: 4, STR: 8}

    class Builder:
        def __init__(self):
            self.types = {}
            self._n = 0
            self._arrays = {}
            self._strhash = {}

        def _alloc(self, name, metatype, size, alignment=4,
                   element_type_hash=0, element_length=0, type_hash=None):
            if type_hash is None:
                self._n += 1
                type_hash = 0xFC000000 + self._n
            td = TypeDef()
            td.META_position = None
            td.metatype = metatype
            td.size = size
            td.alignment = alignment
            td.type_hash = type_hash
            td.name = name.encode('utf-8')
            td.flags = 0
            td.element_type_hash = element_type_hash
            td.element_length = element_length
            td.members = []
            self.types[type_hash] = td
            return type_hash

        def newstruct(self, name, size, type_hash=None):
            return self._alloc(name, 1, size, 4, type_hash=type_hash)

        def array(self, elem):
            if elem not in self._arrays:
                self._arrays[elem] = self._alloc(
                    'array_%08x' % elem, 3, 16, 4, element_type_hash=elem)
            return self._arrays[elem]

        def inline(self, elem, length, elem_size):
            return self._alloc('inline_%08x_%d' % (elem, length), 4,
                               elem_size * length, 1,
                               element_type_hash=elem, element_length=length)

        def strhash(self, size):
            if size not in self._strhash:
                self._strhash[size] = self._alloc(
                    'StringHash%d' % size, 9, size, size)
            return self._strhash[size]

        def sizeof(self, th):
            if th in prim_size:
                return prim_size[th]
            td = self.types[th]
            if td.metatype == 3:
                return 16
            return td.size

        def add(self, th, fields):
            td = self.types[th]
            used = set()
            for item in fields:
                off, ty = item[0], item[1]
                explicit = item[2] if len(item) > 2 else None
                nm = item[3] if len(item) > 3 else 'f_%03x' % off
                if nm in used:
                    raise ValueError('duplicate member %s in %s' % (nm, td.name))
                used.add(nm)
                m = MemberDef()
                m.name = nm.encode('utf-8')
                m.name_utf8 = nm
                m.type_hash = ty
                m.size = explicit if explicit is not None else self.sizeof(ty)
                m.offset = off
                m.bit_offset = 0
                m.default_type = 0
                m.default_value = 0
                td.members.append(m)
            td.members.sort(key=lambda m: m.offset)

    b = Builder()
    sh4 = b.strhash(4)
    sh6 = b.strhash(6)

    # StringHash4 + zero pad (8 bytes), used for item/group hashes.
    h8 = b.newstruct('StringHashId8', 8)
    b.add(h8, [(0, sh4, 4, 'hash'), (4, U32, 4, 'pad')])
    # uint16 tag + 6-byte string hash (8 bytes), used in location/loot lists.
    x8 = b.newstruct('StringId8', 8)
    b.add(x8, [(0, U16, 2, 'tag'), (2, sh6, 6, 'hash')])

    # Shared 140-byte keyframe block for melee/heat/charge tuning.
    keyframe = b.newstruct('Keyframe', 140)
    kf_fields = [(0, F32), (4, F32), (8, F32), (12, F32),
                 (16, U8), (17, U8), (18, U8), (19, U8)]
    kf_fields += [(0x14 + 4 * i, F32) for i in range(30)]
    b.add(keyframe, kf_fields)
    keyframes4 = b.inline(keyframe, 4, 140)
    keyframes5 = b.inline(keyframe, 5, 140)

    # ---- meleetunec 0xc67c0d75
    h = b.newstruct('meleetunec', 0x2a0, type_hash=0xc67c0d75)
    fields = [(4 * i, F32) for i in range(6)]
    fields.append((0x18, keyframes4, 560, 'keyframes'))
    fields += [(off, F32) for off in (0x248, 0x24c, 0x250, 0x254)]
    fields.append((0x258, U32))
    fields += [(off, F32) for off in (0x25c, 0x260, 0x264, 0x268, 0x26c, 0x270)]
    fields.append((0x274, U32))
    fields += [(off, F32) for off in (0x278, 0x27c, 0x280, 0x284, 0x288, 0x28c)]
    fields.append((0x290, STR, 8, 'string'))
    fields += [(0x298 + i, U8) for i in range(4)]
    fields.append((0x29c, U32))
    b.add(h, fields)

    # ---- turtunec 0xc0393b66
    h = b.newstruct('turtunec', 96, type_hash=0xc0393b66)
    fields = [(4 * i, F32) for i in range(16)]
    fields.append((0x40, U32))
    fields += [(0x44 + 4 * i, F32) for i in range(7)]
    b.add(h, fields)

    # ---- smarttunec 0xb634cde0
    h = b.newstruct('smarttunec', 88, type_hash=0xb634cde0)
    fields = [(4 * i, F32) for i in range(19)]
    fields += [(0x4c, U32), (0x50, F32), (0x54, U32)]
    b.add(h, fields)

    # ---- blurtunec 0x6b4752bb
    h = b.newstruct('blurtunec', 120, type_hash=0x6b4752bb)
    fields = [(0, U32)]
    fields += [(0x04 + 4 * i, F32) for i in range(5)]
    fields += [(0x18 + i, U8) for i in range(8)]
    fields += [(0x20 + 4 * i, F32) for i in range(8)]
    fields.append((0x40, U32))
    fields += [(0x44 + 4 * i, F32) for i in range(5)]
    fields += [(0x58, U32), (0x5c, F32), (0x60, U32), (0x64, F32),
               (0x68, U32), (0x6c, F32), (0x70, U32), (0x74, U32)]
    b.add(h, fields)

    # ---- heattunec 0x10da01fa
    h = b.newstruct('heattunec', 744, type_hash=0x10da01fa)
    fields = [(4 * i, F32) for i in range(10)]
    fields += [(0x28, keyframes5, 700, 'keyframes'), (0x2e4, U32)]
    b.add(h, fields)

    # ---- chargetunec 0x0f494862
    color24 = b.newstruct('ChargeColor', 24)
    b.add(color24, [(4 * i, F32) for i in range(6)])
    h = b.newstruct('chargetunec', 0xc0, type_hash=0x0f494862)
    fields = [(4 * i, F32) for i in range(4)]
    fields.append((0x10, keyframe, 140, 'keyframe'))
    fields += [(0x9c + 4 * i, F32) for i in range(5)]
    fields.append((0xb0, b.array(color24), 16, 'colors'))
    b.add(h, fields)

    # ---- bpgtunec (base_defend) 0x95fa4010
    defend_elem = b.newstruct('DefendSetting', 12)
    b.add(defend_elem, [(0, U32, 4, 'id'), (4, F32), (8, F32)])
    h = b.newstruct('bpgtunec_defend', 16, type_hash=0x95fa4010)
    b.add(h, [(0, b.array(defend_elem), 16, 'settings')])

    # ---- bpgtunec (base_assault/test_island) 0xb8c94e57
    pair_uf = b.newstruct('PairHashFloat', 8)
    b.add(pair_uf, [(0, sh4, 4, 'hash'), (4, F32, 4, 'value')])
    pair_uu = b.newstruct('PairHashInt', 8)
    b.add(pair_uu, [(0, sh4, 4, 'hash'), (4, U32, 4, 'value')])
    pair_fb = b.newstruct('PairFloatBytes', 8)
    b.add(pair_fb, [(0, F32), (4, U8), (5, U8), (6, U8), (7, U8)])
    inner16 = b.newstruct('PairFloatList', 16)
    b.add(inner16, [(0, b.array(pair_uf), 16, 'pairs')])
    bpg_elem = b.newstruct('BpgSettings', 0x128)
    fields = [(0x00, U32), (0x04, U32), (0x08, U32), (0x0c, U32),
              (0x10, F32), (0x14, U32)]
    fields += [(0x18 + i, U8) for i in range(4)]
    fields += [(0x1c, U32), (0x20, U32), (0x24, U32),
               (0x28, b.array(pair_uf)), (0x38, U32), (0x3c, U32),
               (0x40, b.array(pair_uf)), (0x50, U32), (0x54, U32),
               (0x58, b.array(pair_uu)), (0x68, b.array(inner16)),
               (0x78, b.array(pair_uf)), (0x88, b.array(pair_uf)),
               (0x98, b.array(pair_uf))]
    fields += [(0xa8, F32), (0xac, F32), (0xb0, F32), (0xb4, F32), (0xb8, F32)]
    fields += [(0xbc + i, U8) for i in range(4)]
    fields += [(0xc0, U32), (0xc4, U32), (0xc8, U32), (0xcc, U32)]
    fields += [(0xd0 + i, U8) for i in range(4)]
    fields += [(0xd4 + i, U8) for i in range(4)]
    fields.append((0xd8, F32))
    fields += [(0xdc + i, U8) for i in range(4)]
    fields.append((0xe0, b.array(pair_fb)))
    fields.append((0xf0, F32))
    fields += [(0xf4 + i, U8) for i in range(4)]
    fields.append((0xf8, F32))
    fields += [(0xfc + i, U8) for i in range(4)]
    fields.append((0x100, F32))
    fields += [(0x104 + i, U8) for i in range(4)]
    fields += [(0x108, U32)]
    fields += [(0x10c + i, U8) for i in range(4)]
    fields += [(0x110, F32), (0x114, U32), (0x118, U32), (0x11c, F32), (0x120, U32)]
    fields += [(0x124 + i, U8) for i in range(4)]
    b.add(bpg_elem, fields)
    h = b.newstruct('bpgtunec_assault', 16, type_hash=0xb8c94e57)
    b.add(h, [(0, b.array(bpg_elem), 16, 'settings')])

    # ---- mdpc 0x90a5413e
    mdpc_elem = b.newstruct('MdpcEntry', 28)
    b.add(mdpc_elem, [(0, sh4, 4, 'hash'), (4, F32), (8, U32), (0x0c, F32),
                      (0x10, U32), (0x14, F32), (0x18, U32)])
    h = b.newstruct('mdpc', 16, type_hash=0x90a5413e)
    b.add(h, [(0, b.array(mdpc_elem), 16, 'entries')])

    # ---- animal_groups 0xd43d6303
    animal_member = b.newstruct('AnimalMember', 72)
    fields = [(0, STR, 8, 'string0'), (8, STR, 8, 'string1'),
              (0x10, U32), (0x14, U32), (0x18, U32)]
    fields += [(0x1c + 4 * i, F32) for i in range(7)]
    fields += [(0x38, U32), (0x3c, U32), (0x40, U32), (0x44, U32)]
    b.add(animal_member, fields)
    animal_group = b.newstruct('AnimalGroup', 48)
    fields = [(0, x8, 8, 'hash'), (8, F32), (0x0c, F32), (0x10, F32),
              (0x14, U32), (0x18, U32), (0x1c, U32),
              (0x20, b.array(animal_member), 16, 'members')]
    b.add(animal_group, fields)
    h = b.newstruct('animal_groups', 16, type_hash=0xd43d6303)
    b.add(h, [(0, b.array(animal_group), 16, 'groups')])

    # ---- machine_organs 0x904f4b40
    organ_entry = b.newstruct('MachineOrganEntry', 24)
    fields = [(0, sh4, 4, 'kind'), (4, sh4, 4, 'part'), (8, sh4, 4, 'name'),
              (0x0c, sh4, 4, 'tag'), (0x10, x8, 8, 'hash')]
    b.add(organ_entry, fields)
    organ_top = b.newstruct('MachineOrgan', 24)
    b.add(organ_top, [(0, h8, 8, 'hash'),
                      (8, b.array(organ_entry), 16, 'entries')])
    h = b.newstruct('machine_organs', 16, type_hash=0x904f4b40)
    b.add(h, [(0, b.array(organ_top), 16, 'organs')])

    # ---- disableatdistance 0xbc425335
    leaf24 = b.newstruct('DisableLeaf', 24)
    b.add(leaf24, [(0, b.array(x8), 16, 'items'), (0x10, F32), (0x14, F32)])
    node32 = b.newstruct('DisableNode', 32)
    b.add(node32, [(0, b.array(node32), 16, 'children'),
                   (0x10, b.array(leaf24), 16, 'leaves')])
    h = b.newstruct('disableatdistance', 32, type_hash=0xbc425335)
    b.add(h, [(0, b.array(node32), 16, 'tree'),
              (0x10, b.array(F32), 16, 'bounds')])

    # ---- location_summary 0x275fa35b
    a16 = b.newstruct('LocationEntry16', 16)
    b.add(a16, [(0, U32), (4, U32), (8, U32), (0x0c, U32)])
    loc = b.newstruct('LocationSummary', 200)
    fields = [(0x00, b.array(a16), 16, 'entries'),
              (0x10, sh4, 4, 'name_hash'), (0x14, U32),
              (0x18, b.array(x8), 16, 'list18'),
              (0x28, b.array(x8), 16, 'list28'),
              (0x38, U32), (0x3c, U32),
              (0x40, b.array(x8), 16, 'list40'),
              (0x50, U32), (0x54, U32),
              (0x58, b.array(F32), 16, 'floats58'),
              (0x68, b.array(x8), 16, 'list68'),
              (0x78, U32), (0x7c, U32),
              (0x80, b.array(x8), 16, 'list80'),
              (0x90, U32), (0x94, U32),
              (0x98, b.array(x8), 16, 'list98'),
              (0xa8, U32), (0xac, U32),
              (0xb0, STR, 8, 'name'),
              (0xb8, b.array(x8), 16, 'listb8')]
    b.add(loc, fields)
    h = b.newstruct('location_summary', 48, type_hash=0x275fa35b)
    b.add(h, [(0, b.array(loc), 16, 'locations'),
              (0x10, b.array(x8), 16, 'empty10'),
              (0x20, b.array(x8), 16, 'empty20')])

    # ---- lootcrates 0x5edd698f
    loot_spawn = b.newstruct('LootSpawn', 32)
    b.add(loot_spawn, [(0, x8, 8, 'hash'), (8, sh4, 4, 'table'),
                       (0x0c, U32), (0x10, F32), (0x14, F32), (0x18, F32),
                       (0x1c, U32)])
    loot_point = b.newstruct('LootPoint', 24)
    b.add(loot_point, [(0, x8, 8, 'hash'), (8, F32), (0x0c, F32),
                       (0x10, F32), (0x14, U32)])
    loot_item = b.newstruct('LootItem', 72)
    b.add(loot_item, [(0, x8, 8, 'hash'), (8, U32), (0x0c, U32),
                      (0x10, S32), (0x14, U32),
                      (0x18, b.array(x8), 16, 'list18'),
                      (0x28, b.array(x8), 16, 'list28'),
                      (0x38, F32), (0x3c, F32), (0x40, F32), (0x44, U32)])
    c64 = b.newstruct('LootEntry', 64)
    fields = [(0, STR, 8, 'name'),
              (8, b.array(sh4), 16, 'items')]
    fields += [(0x18, U32), (0x1c, U32), (0x20, S32), (0x24, F32),
               (0x28, U32), (0x2c, U32)]
    fields += [(0x30, U32), (0x34, U32), (0x38, U32), (0x3c, U32)]
    b.add(c64, fields)
    b80 = b.newstruct('LootGroup', 80)
    fields = [(0, h8, 8, 'hash'),
              (8, b.array(h8), 16, 'hashes'),
              (0x18, U32), (0x1c, U32), (0x20, U32), (0x24, F32),
              (0x28, b.array(c64), 16, 'entries'),
              (0x38, b.array(b80), 16, 'groups'),
              (0x48, U32), (0x4c, U32)]
    b.add(b80, fields)
    loot_crate = b.newstruct('LootCrate', 80)
    fields = [(0, h8, 8, 'hash'),
              (8, b.array(sh4), 16, 'hashes'),
              (0x18, U32), (0x1c, U32), (0x20, S32), (0x24, F32),
              (0x28, b.array(c64), 16, 'entries'),
              (0x38, b.array(b80), 16, 'groups'),
              (0x48, U32), (0x4c, U32)]
    b.add(loot_crate, fields)
    h = b.newstruct('lootcrates', 72, type_hash=0x5edd698f)
    b.add(h, [(0, h8, 8, 'hash'),
              (0x08, b.array(loot_spawn), 16, 'spawns'),
              (0x18, b.array(loot_crate), 16, 'crates'),
              (0x28, b.array(loot_item), 16, 'items'),
              (0x38, b.array(loot_point), 16, 'points')])

    # ---- machineinterests 0x3cde22b1
    mi_sub = b.newstruct('MachineInterestPoint', 56)
    fields = [(0, x8, 8, 'hash'), (8, sh4, 4, 'kind'),
              (0x0c, F32), (0x10, F32), (0x14, F32), (0x18, U32)]
    fields += [(0x1c + 4 * i, F32) for i in range(6)]
    fields.append((0x34, U32))
    b.add(mi_sub, fields)
    mi = b.newstruct('MachineInterest', 104)
    fields = [(0, x8, 8, 'hash'),
              (0x08, b.array(U32), 16, 'ids')]
    fields += [(0x18 + 4 * i, F32) for i in range(12)]
    fields += [(0x48, U32), (0x4c, U32), (0x50, U32), (0x54, U32),
               (0x58, b.array(sh4), 16, 'hashes')]
    b.add(mi, fields)
    h = b.newstruct('machineinterests', 56, type_hash=0x3cde22b1)
    b.add(h, [(0, h8, 8, 'hash'),
              (0x08, b.array(mi), 16, 'interests'),
              (0x18, b.array(mi_sub), 16, 'points1'),
              (0x28, b.array(mi_sub), 16, 'points2')])

    _RECOVERED_ADF_TYPES = b.types
    return _RECOVERED_ADF_TYPES


# ------------------------------------------------------------------ SARC

def sarc_parse(path):
    """Parse a .sarc archive (v2/v3). Returns (header dict, entries list)."""
    _ensure_vendor()
    from deca.ff_sarc import FileSarc
    s = FileSarc()
    with open(path, 'rb') as f:
        s.header_deserialize(f)
    entries = []
    for e in s.entries:
        vp = e.v_path
        if isinstance(vp, (bytes, bytearray)):
            vp = vp.decode('utf-8', 'replace')
        entries.append({
            'index': e.index,
            'path': vp,
            'offset': e.offset,
            'length': e.length,
            'is_symlink': bool(e.is_symlink),
            'v_hash': e.v_hash,
            'ext_hash': e.file_ext_hash,
        })
    header = {
        'version': s.version,
        'magic': s.magic,
        'ver2': s.ver2,
        'dir_block_len': s.dir_block_len,
        'entries_begin': s.entries_begin,
        'entries_end': s.entries_end,
    }
    return header, entries


def sarc_summary(path, rel=''):
    """Readable archive index for a .sarc file."""
    try:
        h, entries = sarc_parse(path)
    except Exception as e:
        return generic_summary(path, rel, note='SARC parse failed: {}: {}'.format(type(e).__name__, e))
    lines = ['# SARC archive']
    if rel:
        lines.append('# file: ' + rel.replace('\\', '/'))
    lines.append('# version: {}  subversion: {}  directory_bytes: {}'.format(
        h['version'], h['ver2'], h['dir_block_len']))
    lines.append('# entries: {}  (symlinks: {})'.format(
        len(entries), sum(1 for e in entries if e['is_symlink'])))
    lines.append('# columns: index\tkind\toffset\tlength\tpath')
    for e in entries:
        kind = classify(e['path'], path=path)
        off = 'link' if e['is_symlink'] else str(e['offset'])
        lines.append('{:>4}\t{:8}\t{:>10}\t{:>10}\t{}'.format(
            e['index'], kind, off, e['length'], e['path']))
    return '\n'.join(lines) + '\n'


def sarc_extract(path, out_dir, rel=''):
    """Extract every non-symlink entry of a .sarc below out_dir. Returns count."""
    _h, entries = sarc_parse(path)
    n = 0
    with open(path, 'rb') as f:
        for e in entries:
            if e['is_symlink'] or e['length'] is None or e['offset'] is None:
                continue
            vp = e['path'].replace('\\', '/').lstrip('/')
            parts = [p for p in vp.split('/') if p not in ('', '.', '..')]
            if not parts:
                continue
            if rel:
                # Keep archives with the same entry names separate.
                base = os.path.join(out_dir, *os.path.splitext(rel.replace('\\', '/'))[0].split('/'))
            else:
                base = out_dir
            dst = os.path.join(base, *parts)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            f.seek(e['offset'])
            data = f.read(e['length'])
            with open(dst, 'wb') as fo:
                fo.write(data)
            n += 1
    return n


# ------------------------------------------------------------------ TAG0 / Havok

_TAG_CANDIDATES = [b'SDKV', b'DATA', b'TYPE', b'INDX', b'TNA1', b'TAIL', b'INFO', b'FSTR',
                   b'ENDF', b'DVDX', b'DVNT', b'TSMO', b'XMMT', b'TPAD', b'HDAT', b'MATE',
                   b'TNAM', b'CLAS', b'NAME']
_HAVOK_CLASS_RE = re.compile(rb'(?:hka|hcl|hkp|hks|hkx|hknp|hkb|hkcd|hknd)[A-Za-z0-9_]{2,}')
_TAG0_NAME_RE = re.compile(rb'[A-Za-z_][A-Za-z0-9_./\\-]{3,}')


def _unique_ascii(blob, limit=1200, regex=None):
    out = []
    seen = set()
    if regex is not None:
        toks = regex.findall(blob)
    else:
        toks = _TAG0_NAME_RE.findall(blob)
    for tok in toks:
        try:
            s = tok.decode('ascii') if isinstance(tok, (bytes, bytearray)) else str(tok)
        except Exception:
            continue
        if s not in seen:
            seen.add(s)
            out.append(s)
            if len(out) >= limit:
                break
    return out


def tag0_info(path):
    """Parse a Havok TAG0 tagfile enough for a readable summary."""
    size = os.path.getsize(path)
    with open(path, 'rb') as f:
        data = f.read(min(size, 32 * 1024 * 1024))
    info = {'size': size, 'magic': data[4:8] if len(data) >= 8 else data[:4]}
    m = re.search(rb'SDKV(\d{8})', data)
    info['sdk'] = m.group(1).decode('ascii') if m else ''
    tags = []
    for tag in _TAG_CANDIDATES:
        pos = 0
        while True:
            k = data.find(tag, pos)
            if k < 0:
                break
            sz = struct.unpack_from('<I', data, k + 4)[0] if k + 8 <= len(data) else None
            if sz is not None and (sz == 0 or sz < len(data) or sz < 0x80000000):
                tags.append((k, tag.decode('ascii'), sz))
            pos = k + 4
            if len(tags) > 200:
                break
    info['tags'] = sorted(tags)[:80]
    info['classes'] = _unique_ascii(data, limit=200, regex=_HAVOK_CLASS_RE)
    info['strings'] = _unique_ascii(data, limit=800)
    return info


def tag0_summary(path, rel=''):
    """Readable TAG0 summary: header, SDK version, sections, Havok classes, names."""
    info = tag0_info(path)
    lines = ['# TAG0 (Havok tagfile)']
    if rel:
        lines.append('# file: ' + rel.replace('\\', '/'))
    lines.append('# size: {} bytes'.format(info['size']))
    if info['sdk']:
        v = info['sdk']
        lines.append('# havok SDK version: {}.{} ({})'.format(v[:4], v[4:], v))
    lines.append('# magic: {}'.format(info['magic'].hex()))
    with open(path, 'rb') as f:
        head = f.read(64)
    lines.append('# header hex: {}'.format(head.hex()))
    lines.append('')
    lines.append('# sections (offset  tag  u32-at-+4):')
    for off, tag, sz in info['tags']:
        lines.append('  {:>10}  0x{:08x}  {}  {}'.format(off, off, tag, sz))
    if info['classes']:
        lines.append('')
        lines.append('# Havok classes: ' + ', '.join(info['classes']))
    lines.append('')
    lines.append('# printable names and strings:')
    lines.extend(info['strings'])
    return '\n'.join(lines) + '\n'


# ------------------------------------------------------------------ RIFF

def _riff_chunks(data, start, end, depth=0, out=None, max_chunks=400):
    if out is None:
        out = []
    pos = start
    while pos + 8 <= end and len(out) < max_chunks:
        cid = data[pos:pos + 4]
        if not all(32 <= c <= 126 for c in cid):
            break
        sz = struct.unpack_from('<I', data, pos + 4)[0]
        body = pos + 8
        body_end = min(body + sz, end)
        label = cid.decode('ascii', 'replace')
        extra = ''
        if cid == b'LIST' and body + 4 <= body_end:
            lt = data[body:body + 4]
            extra = ' form=' + lt.decode('ascii', 'replace')
            out.append((depth, pos, label, sz, extra))
            _riff_chunks(data, body + 4, body_end, depth + 1, out, max_chunks)
        else:
            out.append((depth, pos, label, sz, extra))
        pos = body_end + (sz & 1)
    return out


def riff_summary(path, rel=''):
    """Readable RIFF/FEV chunk tree plus printable strings and FSB5 offsets."""
    size = os.path.getsize(path)
    with open(path, 'rb') as f:
        data = f.read(min(size, 32 * 1024 * 1024))
    lines = ['# RIFF container']
    if rel:
        lines.append('# file: ' + rel.replace('\\', '/'))
    lines.append('# size: {} bytes'.format(size))
    if len(data) >= 12 and data[:4] == b'RIFF':
        form = data[8:12].decode('ascii', 'replace')
        riff_size = struct.unpack_from('<I', data, 4)[0]
        lines.append('# RIFF form: {!r}  declared size: {}'.format(form, riff_size))
        chunks = _riff_chunks(data, 12, min(len(data), 8 + riff_size))
        lines.append('# chunks: {}'.format(len(chunks)))
        lines.append('# columns: depth  offset  chunk  size  note')
        for depth, off, cid, sz, extra in chunks:
            lines.append('{:>3}\t{:>10}\t{}\t{:>10}{}'.format(
                depth, off, cid, sz, extra))
    else:
        lines.append('# not a RIFF header: {}'.format(data[:16].hex()))
    fsb = []
    pos = 0
    while True:
        k = data.find(b'FSB5', pos)
        if k < 0:
            break
        fsb.append(k)
        pos = k + 4
        if len(fsb) >= 8:
            break
    if fsb:
        lines.append('# FSB5 audio block(s) at: ' + ', '.join('0x{:x}'.format(x) for x in fsb))
        lines.append('# (this file is an FMOD bank; open it in the Sound viewer to decode streams)')
    strings = _unique_ascii(data, limit=1200)
    lines.append('')
    lines.append('# printable names and strings:')
    lines.extend(strings)
    return '\n'.join(lines) + '\n'


# ------------------------------------------------------------------ Scaleform GFX/CFX

def _tag_body_fields(tb):
    """Return interesting fields of a Kaitai GFX tag body."""
    fields = []
    for name in ('name', 'url', 'file_name', 'export_name', 'prefix', 'version',
                 'character_id', 'target_width', 'target_height', 'num_symbols'):
        if hasattr(tb, name):
            val = getattr(tb, name)
            if isinstance(val, (str, int, float)):
                fields.append('{}={!r}'.format(name, val))
    if hasattr(tb, 'symbols'):
        try:
            syms = [s.name for s in tb.symbols if hasattr(s, 'name')]
            if syms:
                fields.append('symbols=' + ','.join(syms[:20]))
        except Exception:
            pass
    if hasattr(tb, 'abcdata'):
        abc = tb.abcdata
        fields.append('abc_bytes={}'.format(len(abc) if abc is not None else 0))
    return fields


def gfx_summary(path, rel=''):
    """Readable Scaleform GFX/CFX summary (tags, exported names, strings)."""
    size = os.path.getsize(path)
    with open(path, 'rb') as f:
        data = f.read()
    lines = ['# Scaleform GFX/CFX UI file']
    if rel:
        lines.append('# file: ' + rel.replace('\\', '/'))
    lines.append('# size: {} bytes  header: {}'.format(size, data[:12].hex()))
    parsed = False
    _ensure_vendor()
    try:
        from deca.kaitai.gfx import Gfx
        g = Gfx.from_bytes(data)
        body = g.zlib_body
        parsed = True
        lines.append('# signature: {!r} version: {} len_file: {} compression: {}'.format(
            getattr(g, 'signature', b''), getattr(g, 'version', ''), getattr(g, 'len_file', ''),
            str(getattr(g, 'compression', ''))))
        lines.append('# frame_rate: {} frame_count: {}'.format(
            getattr(body, 'frame_rate', ''), getattr(body, 'frame_count', '')))
        tags = body.tags
        lines.append('# tags: {}'.format(len(tags)))
        lines.append('# columns: index  tag_name  length')
        names = []
        images = []
        for i, t in enumerate(tags):
            rh = t.record_header
            tt = rh.tag_type
            nm = tt.name if hasattr(tt, 'name') else str(tt)
            lines.append('{:>4}\t{}\t{}'.format(i, nm, getattr(rh, 'len', '')))
            tb = getattr(t, 'tag_body', None)
            if tb is None:
                continue
            cls = type(tb).__name__
            if cls == 'GfxExporterInfoBody':
                names.append('exporter name={!r} prefix={!r} version={}'.format(
                    getattr(tb, 'name', ''), getattr(tb, 'prefix', ''), getattr(tb, 'version', '')))
            elif cls in ('GfxDefineExternalImageBody', 'GfxDefineExternalImage2Body'):
                images.append('{} export={!r} file={!r} {}x{}'.format(
                    cls, getattr(tb, 'export_name', ''), getattr(tb, 'file_name', ''),
                    getattr(tb, 'target_width', 0), getattr(tb, 'target_height', 0)))
            elif cls == 'DoAbcBody':
                names.append('ActionScript3 name={!r} bytes={}'.format(
                    getattr(tb, 'name', ''), len(getattr(tb, 'abcdata', b'') or b'')))
            elif cls == 'SymbolClassBody':
                try:
                    syms = [s.name for s in tb.symbols]
                    if syms:
                        names.append('symbols: ' + ', '.join(syms[:40]))
                except Exception:
                    pass
        if names:
            lines.append('')
            lines.append('# exported names / ActionScript:')
            lines.extend('  ' + x for x in names)
        if images:
            lines.append('')
            lines.append('# external images:')
            lines.extend('  ' + x for x in images)
        # Strings from the decompressed body.
        try:
            raw = getattr(g, '_raw_zlib_body', None)
            if raw is not None:
                strings = _unique_ascii(raw, limit=800)
                if strings:
                    lines.append('')
                    lines.append('# strings in decompressed GFX body:')
                    lines.extend(strings)
        except Exception:
            pass
    except Exception as e:
        lines.append('# Kaitai GFX parse failed: {}: {}'.format(type(e).__name__, e))
    if not parsed:
        # Fallback: find and decompress the zlib payload.
        body = b''
        for off in range(8, min(len(data), 256)):
            if data[off] == 0x78:
                try:
                    body = zlib.decompress(data[off:])
                    break
                except Exception:
                    continue
        if body:
            lines.append('# zlib payload decompressed: {} bytes'.format(len(body)))
        lines.append('')
        lines.append('# printable names and strings:')
        lines.extend(_unique_ascii(body or data, limit=1200))
    lines.append('')
    lines.append('# Edit: read-only summary. Use a Flash/GFX editor or the hex editor for bytes.')
    return '\n'.join(lines) + '\n'


# ------------------------------------------------------------------ OBC

def obc_summary(path, rel=''):
    """Readable OBC occluder table: header plus 20 floats per row."""
    size = os.path.getsize(path)
    with open(path, 'rb') as f:
        data = f.read()
    lines = ['# OBC occluder table']
    if rel:
        lines.append('# file: ' + rel.replace('\\', '/'))
    lines.append('# size: {} bytes'.format(size))
    if len(data) < 8:
        lines.append('# too short'); return '\n'.join(lines) + '\n'
    ver, count = struct.unpack_from('<II', data, 0)
    lines.append('# version: {}  rows: {}  (20 float32 per row, 80 bytes)'.format(ver, count))
    max_rows = min(count, (len(data) - 8) // 80)
    if max_rows != count:
        lines.append('# WARNING: file has {} complete rows of {} header rows'.format(max_rows, count))
    lines.append('# columns: row  f0 .. f19')
    for i in range(max_rows):
        vals = struct.unpack_from('<20f', data, 8 + i * 80)
        lines.append('{:>5}  {}'.format(i, ' '.join('{: .5g}'.format(v) for v in vals)))
    return '\n'.join(lines) + '\n'


# ------------------------------------------------------------------ GDC/DECA

def gdc_summary(path, rel=''):
    """Readable summary for the GDC/DECA global data container."""
    size = os.path.getsize(path)
    with open(path, 'rb') as f:
        data = f.read(min(size, 32 * 1024 * 1024))
    lines = ['# GDC/DECA global data container']
    if rel:
        lines.append('# file: ' + rel.replace('\\', '/'))
    lines.append('# size: {} bytes'.format(size))
    lines.append('# first 64 bytes: {}'.format(data[:64].hex()))
    n = min(16, len(data) // 4)
    if n:
        lines.append('# first u32 words: ' + ' '.join(
            '0x{:08x}'.format(struct.unpack_from('<I', data, i * 4)[0]) for i in range(n)))
    strings = _unique_ascii(data, limit=1500)
    lines.append('# printable names and strings: {}'.format(len(strings)))
    lines.extend(strings)
    return '\n'.join(lines) + '\n'


# ------------------------------------------------------------------ fallback / generic

def generic_summary(path, rel='', note=''):
    """Readable fallback for any binary: header, magic, strings, hex preview."""
    size = os.path.getsize(path)
    with open(path, 'rb') as f:
        head = f.read(256)
    lines = ['# Generic binary summary']
    if rel:
        lines.append('# file: ' + rel.replace('\\', '/'))
    lines.append('# size: {} bytes'.format(size))
    if note:
        lines.append('# note: ' + note)
    lines.append('# first bytes: {}'.format(head[:64].hex()))
    strings = _unique_ascii(head, limit=100)
    if strings:
        lines.append('# header strings: ' + ', '.join(strings))
    lines.append('# Edit with the hex editor for raw byte changes.')
    return '\n'.join(lines) + '\n'


def pretty_json(text):
    try:
        return json.dumps(json.loads(text), indent=2, ensure_ascii=False) + '\n'
    except Exception:
        return text


def readable_text(path, rel='', file_type='', deca=None, limit=None):
    """Return a readable text form for any file.

    deca: optional gz_backends.DecaText instance (needed for ADF/RTPC/script).
    For image/model/audio/bank kinds this raises ValueError because those are
    shown in their own GUI viewers (or use gz_decompile.coverage).
    """
    kind = classify(rel or path, file_type, path=path)
    if kind in ('adf', 'rtpc', 'script'):
        if deca is None:
            raise ValueError('DECA database needed to decode {} ({})'.format(rel or path, kind))
        if kind == 'script':
            import gz_scripts
            return gz_scripts.decode_graph(deca.dump(rel, 'adf'), rel)
        return deca.dump(rel, kind)
    if kind == 'sarc':
        return sarc_summary(path, rel)
    if kind == 'tag0':
        return tag0_summary(path, rel)
    if kind == 'riff':
        return riff_summary(path, rel)
    if kind == 'gfx':
        return gfx_summary(path, rel)
    if kind == 'obc':
        return obc_summary(path, rel)
    if kind == 'gdc':
        return gdc_summary(path, rel)
    if kind == 'text':
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            text = f.read()
        if _ext(rel or path) == 'json':
            return pretty_json(text)
        return text
    if kind in ('image', 'model', 'audio', 'bank'):
        raise ValueError('{} is a media type; open it in the {} viewer'.format(
            rel or path, kind))
    return generic_summary(path, rel)


def decode_result(path, rel='', file_type='', deca=None):
    """Return dict(kind, label, text, edit_mode) for a file (or None if media)."""
    kind = classify(rel or path, file_type, path=path)
    if kind in ('image', 'model', 'audio', 'bank'):
        return {'kind': kind, 'label': KIND_LABEL[kind], 'text': None,
                'edit_mode': edit_mode(kind)}
    return {'kind': kind, 'label': KIND_LABEL[kind], 'edit_mode': edit_mode(kind),
            'text': readable_text(path, rel, file_type, deca)}


def coverage_row(rel, file_type='', path=None):
    kind = classify(rel, file_type, path=path)
    return kind, KIND_LABEL[kind], edit_mode(kind)
