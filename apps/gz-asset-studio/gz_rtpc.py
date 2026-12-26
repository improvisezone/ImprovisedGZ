"""Read, edit and write Avalanche RTPC containers (version 3).

RTPC files (.epe, .blo, .rtpc, ...) store a tree of nodes. Each node has a
list of typed properties and a list of child nodes. This module parses the
whole tree, lets callers change values or add/remove nodes, and writes a new
valid RTPC file.

Format (little endian, version 3), confirmed on build 17040772:

  file header        "RTPC", u32 version
  node header        u32 name_hash, u32 data_offset, u16 prop_count, u16 child_count
  property entry     u32 name_hash, u32 data_raw, u8 type       (9 bytes)
  data blob          value bytes for types that do not fit in data_raw:
                     str (zero ended), vec2/3/4, mat3x3/4x4 (f32 arrays),
                     A[u32]/A[f32] (u32 count + values), A[u8] (u32 count + bytes),
                     objid (u64), event (u32 count + u64 ids).
  children           child node headers start 4-byte aligned right after the
                     parent's property table and are contiguous.

The layout writer places the root block first, then every child block, then
the data blobs, and fixes all offsets. It does not keep the original byte
layout, so use gz_pack.rtpc_compile when only values change and the original
layout must stay intact.
"""
import struct

TYPE_NONE = 0
TYPE_U32 = 1
TYPE_F32 = 2
TYPE_STR = 3
TYPE_VEC2 = 4
TYPE_VEC3 = 5
TYPE_VEC4 = 6
TYPE_MAT3X3 = 7
TYPE_MAT4X4 = 8
TYPE_ARR_U32 = 9
TYPE_ARR_F32 = 10
TYPE_ARR_U8 = 11
TYPE_D12 = 12
TYPE_OBJID = 13
TYPE_EVENT = 14
TYPE_UNK15 = 15
TYPE_UNK16 = 16

TYPE_NAMES = ['none', 'u32', 'f32', 'str', 'vec2', 'vec3', 'vec4', 'mat3x3',
              'mat4x4', 'A[u32]', 'A[f32]', 'A[u8]', 'd12', 'objid', 'event',
              'unk_15', 'unk_16']

INLINE_TYPES = (TYPE_NONE, TYPE_U32, TYPE_F32, TYPE_UNK15, TYPE_UNK16)
VEC_SIZES = {TYPE_VEC2: 2, TYPE_VEC3: 3, TYPE_VEC4: 4, TYPE_MAT3X3: 9, TYPE_MAT4X4: 16}


class RtpcError(ValueError):
    pass


class Prop:
    __slots__ = ('name_hash', 'type', 'value')

    def __init__(self, name_hash, ptype, value):
        self.name_hash = name_hash
        self.type = ptype
        self.value = value

    def clone(self):
        v = self.value
        if isinstance(v, (list, bytearray)):
            v = type(v)(v)
        return Prop(self.name_hash, self.type, v)

    def __repr__(self):
        return 'Prop(0x%08x, %s, %r)' % (self.name_hash, TYPE_NAMES[self.type], self.value)


class Node:
    __slots__ = ('name_hash', 'props', 'children')

    def __init__(self, name_hash=0, props=None, children=None):
        self.name_hash = name_hash
        self.props = props if props is not None else []
        self.children = children if children is not None else []

    def clone(self):
        return Node(self.name_hash, [p.clone() for p in self.props],
                    [c.clone() for c in self.children])

    def find_prop(self, name_hash):
        for p in self.props:
            if p.name_hash == name_hash:
                return p
        return None

    def prop_value(self, name_hash, default=None):
        p = self.find_prop(name_hash)
        return default if p is None else p.value

    def set_prop(self, name_hash, ptype, value, add=True):
        p = self.find_prop(name_hash)
        if p is None:
            if not add:
                return False
            self.props.append(Prop(name_hash, ptype, value))
            return True
        p.type = ptype
        p.value = value
        return True

    def __repr__(self):
        return 'Node(0x%08x, %d props, %d children)' % (
            self.name_hash, len(self.props), len(self.children))


class Rtpc:
    def __init__(self, version=3, root=None):
        self.version = version
        self.root = root if root is not None else Node()

    # ------------------------------------------------------------- walking
    def walk(self, node=None):
        if node is None:
            node = self.root
        yield node
        for c in node.children:
            for x in self.walk(c):
                yield x

    # -------------------------------------------------------------- parsing
    @classmethod
    def from_bytes(cls, data):
        if data[:4] != b'RTPC':
            raise RtpcError('Not an RTPC file (bad magic).')
        version = struct.unpack_from('<I', data, 4)[0]
        root = cls._read_node(data, 8)
        return cls(version, root)

    @staticmethod
    def _read_node(data, pos):
        name_hash, data_offset, prop_count, child_count = struct.unpack_from('<IIHH', data, pos)
        node = Node(name_hash)
        p = data_offset
        for _ in range(prop_count):
            if p + 9 > len(data):
                raise RtpcError('Property table out of range at 0x%x' % p)
            ph, raw, ptype = struct.unpack_from('<IIB', data, p)
            p += 9
            node.props.append(Prop(ph, ptype, Rtpc._read_value(data, ptype, raw)))
        p = data_offset + prop_count * 9
        p += (-p) % 4
        for _ in range(child_count):
            child, _nlen = Rtpc._read_node_header(data, p)
            node.children.append(child)
            p += 12
        return node

    @staticmethod
    def _read_node_header(data, pos):
        name_hash, data_offset, prop_count, child_count = struct.unpack_from('<IIHH', data, pos)
        node = Node(name_hash)
        p = data_offset
        for _ in range(prop_count):
            ph, raw, ptype = struct.unpack_from('<IIB', data, p)
            p += 9
            node.props.append(Prop(ph, ptype, Rtpc._read_value(data, ptype, raw)))
        cp = data_offset + prop_count * 9
        cp += (-cp) % 4
        for _ in range(child_count):
            child, _ = Rtpc._read_node_header(data, cp)
            node.children.append(child)
            cp += 12
        return node, None

    @staticmethod
    def _read_value(data, ptype, raw):
        if ptype == TYPE_NONE:
            return raw
        if ptype == TYPE_U32:
            return raw
        if ptype == TYPE_F32:
            return struct.unpack('<f', struct.pack('<I', raw))[0]
        if ptype in (TYPE_UNK15, TYPE_UNK16):
            return raw
        if ptype == TYPE_STR:
            end = data.find(b'\x00', raw)
            if end < 0:
                raise RtpcError('Unterminated string at 0x%x' % raw)
            return data[raw:end]
        if ptype in VEC_SIZES:
            n = VEC_SIZES[ptype]
            return list(struct.unpack_from('<%df' % n, data, raw))
        if ptype == TYPE_ARR_U32:
            n = struct.unpack_from('<I', data, raw)[0]
            return list(struct.unpack_from('<%dI' % n, data, raw + 4))
        if ptype == TYPE_ARR_F32:
            n = struct.unpack_from('<I', data, raw)[0]
            return list(struct.unpack_from('<%df' % n, data, raw + 4))
        if ptype == TYPE_ARR_U8:
            n = struct.unpack_from('<I', data, raw)[0]
            return bytearray(data[raw + 4:raw + 4 + n])
        if ptype == TYPE_OBJID:
            v = struct.unpack_from('<Q', data, raw)[0]
            return v - (1 << 64) if v >= (1 << 63) else v
        if ptype == TYPE_EVENT:
            n = struct.unpack_from('<I', data, raw)[0]
            vals = struct.unpack_from('<%dQ' % n, data, raw + 4)
            return [v - (1 << 64) if v >= (1 << 63) else v for v in vals]
        raise RtpcError('Unsupported property type %d' % ptype)

    # ------------------------------------------------------------- writing
    def to_bytes(self):
        blocks = []  # [node, offset] in pre-order
        block_of = {}

        def place(node, start):
            blocks.append([node, start])
            block_of[id(node)] = (node, start)
            p = start + len(node.props) * 9
            p += (-p) % 4
            pos = p + 12 * len(node.children)
            for c in node.children:
                pos = place(c, pos)
            return pos

        place(self.root, 20)
        buf = bytearray(20)
        buf[0:8] = b'RTPC' + struct.pack('<I', self.version)

        def ensure(size):
            if len(buf) < size:
                buf.extend(b'\x00' * (size - len(buf)))

        # Node blocks and child header arrays.
        for node, start in blocks:
            p = start
            for pr in node.props:
                ensure(p + 9)
                if pr.type in INLINE_TYPES:
                    struct.pack_into('<IIB', buf, p, pr.name_hash, self._inline_raw(pr), pr.type)
                else:
                    struct.pack_into('<IIB', buf, p, pr.name_hash, 0, pr.type)
                p += 9
            p += (-p) % 4
            for c in node.children:
                bnode, bstart = block_of[id(c)]
                ensure(p + 12)
                struct.pack_into('<IIHH', buf, p, bnode.name_hash, bstart,
                                 len(bnode.props), len(bnode.children))
                p += 12
        struct.pack_into('<IIHH', buf, 8, self.root.name_hash, blocks[0][1],
                         len(self.root.props), len(self.root.children))
        # Data blobs for non-inline property values.
        for node, start in blocks:
            p = start
            for pr in node.props:
                if pr.type in INLINE_TYPES:
                    p += 9
                    continue
                blob = self._blob_bytes(pr)
                buf.extend(b'\x00' * ((-len(buf)) % 4))
                off = len(buf)
                buf.extend(blob)
                struct.pack_into('<I', buf, p + 4, off)
                p += 9
        return bytes(buf)

    @staticmethod
    def _inline_raw(pr):
        if pr.type == TYPE_NONE:
            return pr.value & 0xffffffff
        if pr.type == TYPE_U32:
            return pr.value & 0xffffffff
        if pr.type == TYPE_F32:
            return struct.unpack('<I', struct.pack('<f', pr.value))[0]
        return pr.value & 0xffffffff

    @staticmethod
    def _blob_bytes(pr):
        t = pr.type
        v = pr.value
        if t == TYPE_STR:
            if isinstance(v, str):
                v = v.encode('utf-8')
            return bytes(v) + b'\x00'
        if t in VEC_SIZES:
            return struct.pack('<%df' % VEC_SIZES[t], *v)
        if t == TYPE_ARR_U32:
            return struct.pack('<I%uI' % len(v), len(v), *v)
        if t == TYPE_ARR_F32:
            return struct.pack('<I%uf' % len(v), len(v), *v)
        if t == TYPE_ARR_U8:
            return struct.pack('<I', len(v)) + bytes(v)
        if t == TYPE_OBJID:
            return struct.pack('<Q', v & 0xffffffffffffffff)
        if t == TYPE_EVENT:
            return struct.pack('<I', len(v)) + b''.join(
                struct.pack('<Q', x & 0xffffffffffffffff) for x in v)
        if t == TYPE_D12:
            return bytes(v)
        raise RtpcError('Cannot write property type %d' % t)


def load_file(path):
    with open(path, 'rb') as f:
        return Rtpc.from_bytes(f.read())


def dump_tree(rtpc, hash_lookup=None, node=None, indent=0, max_depth=99):
    """Text summary of the tree, for debugging and tests."""
    out = []

    def name_of(h):
        if hash_lookup is None:
            return '0x%08x' % h
        s = hash_lookup(h)
        return s if s else '0x%08x' % h

    def walk(n, ind):
        if ind // 2 > max_depth:
            return
        for p in n.props:
            val = p.value
            if p.type == TYPE_STR and isinstance(val, bytes):
                val = val.decode('utf-8', 'replace')
            if p.type in (TYPE_MAT4X4, TYPE_ARR_U8) and len(val) > 8:
                val = '<%d values>' % len(val)
            out.append('%s%s: %r' % (' ' * ind, name_of(p.name_hash), val))

    return out


__all__ = ['Rtpc', 'Node', 'Prop', 'RtpcError', 'load_file', 'TYPE_NAMES']
