"""Structural reader and writer for Generation Zero .graphc GraphLib graphs.

The existing gz_pack.adf_compile patcher can only change values in place
(same-length strings, existing nodes/connections).  This module reads and
writes the whole ADF v4 graph structure, so nodes, values and connections
can be added, removed or reconnected.

Format facts (build 17040772, all 157 shipped graphs):

  * Header is 64 bytes: magic ' FDA', version 4, one instance of type Graph
    (0x6379b4d2), 9 typedefs, 25 name-table entries, one string-hash table.
  * The instance payload holds a Graph struct (16 bytes: pointer to the Node
    array, descriptor high word, node count, padding).  Node structs are
    48 bytes, Value structs 40 bytes, Connection structs 12 bytes.
  * Every pointer slot is 8 bytes: a u32 offset relative to the payload start
    and a u32 delta to the next pointer slot (0 for the last slot).  The u32
    placed directly after the payload is the start word (first slot + 4, so 4
    for Graph.Nodes at payload offset 0).  The instance record size excludes
    the start word.
  * Array descriptors (16 bytes) are [data_offset, next_slot_delta, count, 0].
    String values (Value.DataString, 8 bytes) are [str_offset, next_slot_delta]
    where the offset points to a NUL terminated byte string in the payload.
  * Enum and hash-string members store the member name's 32-bit hash
    (Jenkins lookup3, as in DECA deca.hashes.hash32_func) in DataStringHash.
  * The string-hash table entries are [name, NUL, u32 hash, u32 zero], sorted
    by hash ascending.  The name table is fixed for the GraphLib 0.31.0.5
    schema.  Typedefs are fixed for that schema too.
"""
import json
import re
import struct

GRAPH_TYPE_HASH = 0x6379B4D2
INSTANCE_NAME_HASH = 0x2D3D2802  # hash32('Graph')
VERSION = 4
INSTANCE_DATA_OFFSET = 0x60
TYPEDEF_COUNT = 9
STRINGHASH_PAD = 0
NODE_SIZE = 48
VALUE_SIZE = 40
CONN_SIZE = 12
DESC_SIZE = 16
GRAPH_STRUCT_SIZE = 16
DEADBEEF = 0xDEADBEEF
COMMENT = b'graph.adf in GraphLib 0.31.0.5'

NODE_VALUE_NAMES = [
    'Graph', 'Nodes', 'A[Node]', 'Node', 'Values', 'Connections', 'ClassHash',
    'EditorId', 'IsVariable', 'A[Value]', 'Value', 'NameHash', 'TypeHash',
    'DataInt', 'DataFloat', 'DataString', 'DataStringHash', 'DataVector3f',
    'StringHash_48c5294d_4', 'IA[float]', 'A[Connection]', 'Connection',
    'StartPinHash', 'EndPinHash', 'EndNodeId',
]

# Type hashes of the fixed schema.
T_GRAPH = 0x6379B4D2
T_NODE_ARRAY = 0x870D89AE
T_NODE = 0xE3408BEC
T_VALUE_ARRAY = 0x9F220774
T_VALUE = 0x288A448A
T_STRINGHASH = 0xC03F64BF
T_FLOAT_ARRAY = 0xE8541F6E
T_CONN_ARRAY = 0xAF94BB3E
T_CONN = 0x03CE6E38
T_S8 = 0x580D0A62
T_U8 = 0x0CA2821D
T_U16 = 0x86D152BD
T_S32 = 0x192FE633
T_U32 = 0x075E4E4F
T_F32 = 0x7515A207
T_STRING = 0x8955583E

STRING_TYPES = {'STRING', 'BYTECODE', 'BYTE', 'BYTES', 'RAW', 'B'}
INT_TYPES = {'BOOL', 'INT', 'UINT', 'GAMEOBJECT'}
HASH_TYPES = {'STRINGHASH', 'HASHSTRING', 'ENUM'}

# ------------------------------------------------------------ hash (lookup3)


def _rot(x, k):
    return ((x << k) | (x >> (32 - k))) & 0xFFFFFFFF


def _mix(a, b, c):
    a = (a - c) & 0xFFFFFFFF; a ^= _rot(c, 4); c = (c + b) & 0xFFFFFFFF
    b = (b - a) & 0xFFFFFFFF; b ^= _rot(a, 6); a = (a + c) & 0xFFFFFFFF
    c = (c - b) & 0xFFFFFFFF; c ^= _rot(b, 8); b = (b + a) & 0xFFFFFFFF
    a = (a - c) & 0xFFFFFFFF; a ^= _rot(c, 16); c = (c + b) & 0xFFFFFFFF
    b = (b - a) & 0xFFFFFFFF; b ^= _rot(a, 19); a = (a + c) & 0xFFFFFFFF
    c = (c - b) & 0xFFFFFFFF; c ^= _rot(b, 4); b = (b + a) & 0xFFFFFFFF
    return a, b, c


def _final(a, b, c):
    c ^= b; c = (c - _rot(b, 14)) & 0xFFFFFFFF
    a ^= c; a = (a - _rot(c, 11)) & 0xFFFFFFFF
    b ^= a; b = (b - _rot(a, 25)) & 0xFFFFFFFF
    c ^= b; c = (c - _rot(b, 16)) & 0xFFFFFFFF
    a ^= c; a = (a - _rot(c, 4)) & 0xFFFFFFFF
    b ^= a; b = (b - _rot(a, 14)) & 0xFFFFFFFF
    c ^= b; c = (c - _rot(b, 24)) & 0xFFFFFFFF
    return a, b, c


def hash32(data):
    """Jenkins lookup3 hashlittle2 (low 32 bits). Returns unsigned int."""
    if isinstance(data, str):
        data = data.encode('utf-8')
    length = len(data)
    a = b = c = (0xDEADBEEF + length) & 0xFFFFFFFF
    p = 0
    left = length
    while left > 12:
        a = (a + int.from_bytes(data[p:p + 4], 'little')) & 0xFFFFFFFF
        b = (b + int.from_bytes(data[p + 4:p + 8], 'little')) & 0xFFFFFFFF
        c = (c + int.from_bytes(data[p + 8:p + 12], 'little')) & 0xFFFFFFFF
        a, b, c = _mix(a, b, c)
        p += 12
        left -= 12
    tail = data[p:]
    if left:
        if left >= 4:
            a = (a + int.from_bytes(tail[0:4], 'little')) & 0xFFFFFFFF
        elif left >= 1:
            a = (a + int.from_bytes(tail[0:left], 'little')) & 0xFFFFFFFF
        if left >= 8:
            b = (b + int.from_bytes(tail[4:8], 'little')) & 0xFFFFFFFF
        elif left >= 5:
            b = (b + int.from_bytes(tail[4:left], 'little')) & 0xFFFFFFFF
        if left >= 9:
            c = (c + int.from_bytes(tail[8:left], 'little')) & 0xFFFFFFFF
        a, b, c = _final(a, b, c)
    return c & 0xFFFFFFFF


# ------------------------------------------------------------ fixed schema


def _build_typedefs():
    """Build the 9 GraphLib typedefs exactly as shipped (872 bytes)."""
    names = {n: i for i, n in enumerate(NODE_VALUE_NAMES)}
    out = bytearray()

    def td(mt, size, align, th, name, flags, et=0, el=0, extra=b''):
        out.extend(struct.pack('<IIIIQIII', mt, size, align, th, names[name],
                               flags, et, el))
        out.extend(extra)

    def member(name, th, size, offset, dt=0, dv=0):
        return struct.pack('<QIIIIQ', names[name], th, size, offset, dt, dv)

    td(1, 16, 8, T_GRAPH, 'Graph', 0x8000,
       extra=struct.pack('<I', 1) + member('Nodes', T_NODE_ARRAY, 8, 0))
    td(3, 16, 8, T_NODE_ARRAY, 'A[Node]', 0x8000, et=T_NODE,
       extra=struct.pack('<I', 0))
    mem = (member('Values', T_VALUE_ARRAY, 8, 0)
           + member('Connections', T_CONN_ARRAY, 8, 16)
           + member('ClassHash', T_STRINGHASH, 4, 32)
           + member('EditorId', T_U32, 4, 36)
           + member('IsVariable', T_S8, 1, 40))
    td(1, 48, 8, T_NODE, 'Node', 0x8000,
       extra=struct.pack('<I', 5) + mem)
    td(3, 16, 8, T_VALUE_ARRAY, 'A[Value]', 0x8000, et=T_VALUE,
       extra=struct.pack('<I', 0))
    mem = (member('NameHash', T_STRINGHASH, 4, 0)
           + member('TypeHash', T_STRINGHASH, 4, 4)
           + member('DataInt', T_S32, 4, 8, 1, 0)
           + member('DataFloat', T_F32, 4, 12, 1, 0)
           + member('DataString', T_STRING, 8, 16, 2, 0x6303CCC3)
           + member('DataStringHash', T_STRINGHASH, 4, 24, 1, DEADBEEF)
           + member('DataVector3f', T_FLOAT_ARRAY, 4, 28, 2, 0x23203AF8))
    td(1, 40, 8, T_VALUE, 'Value', 0x8000,
       extra=struct.pack('<I', 7) + mem)
    td(9, 4, 4, T_STRINGHASH, 'StringHash_48c5294d_4', 0x18001,
       et=0x48C5294D, extra=struct.pack('<I', 0))
    td(4, 12, 4, T_FLOAT_ARRAY, 'IA[float]', 0x8007, et=T_F32, el=3,
       extra=struct.pack('<I', 0))
    td(3, 16, 8, T_CONN_ARRAY, 'A[Connection]', 0x8000, et=T_CONN,
       extra=struct.pack('<I', 0))
    mem = (member('StartPinHash', T_STRINGHASH, 4, 0)
           + member('EndPinHash', T_STRINGHASH, 4, 4)
           + member('EndNodeId', T_U16, 2, 8))
    td(1, 12, 4, T_CONN, 'Connection', 0x8001,
       extra=struct.pack('<I', 3) + mem)
    return bytes(out)


def _build_nametable():
    out = bytearray(len(NODE_VALUE_NAMES))
    for n in NODE_VALUE_NAMES:
        out[len(out):] = b''  # no-op
    lens = bytes(len(n) for n in NODE_VALUE_NAMES)
    body = b''.join(n.encode('utf-8') + b'\x00' for n in NODE_VALUE_NAMES)
    return lens + body


TYPEDEFS_BLOB = _build_typedefs()
NAMETABLE_BLOB = _build_nametable()


# ------------------------------------------------------------ parse binary


def _cstr(buf, off):
    if off <= 0 or off >= len(buf):
        return b''
    end = buf.find(b'\x00', off)
    if end < 0:
        end = len(buf)
    return buf[off:end]


def _parse_string_table(raw, header):
    count = header['stringhash_count']
    off = header['stringhash_offset']
    out = {}
    p = off
    for _ in range(count):
        if p >= len(raw):
            break
        end = raw.find(b'\x00', p)
        if end < 0:
            break
        name = raw[p:end]
        hv = struct.unpack_from('<I', raw, end + 1)[0]
        try:
            out[hv] = name.decode('utf-8')
        except UnicodeDecodeError:
            out[hv] = name.decode('latin-1')
        p = end + 9
    return out


def read_header(raw):
    if len(raw) < 0x40 or raw[:4] != b' FDA':
        raise ValueError('Not a Generation Zero graphc (ADF v4) file.')
    v = struct.unpack_from('<4sIIIIIIIII5I', raw, 0)
    return {
        'version': v[1], 'instance_count': v[2], 'instance_offset': v[3],
        'typedef_count': v[4], 'typedef_offset': v[5],
        'stringhash_count': v[6], 'stringhash_offset': v[7],
        'nametable_count': v[8], 'nametable_offset': v[9], 'total_size': v[10],
        'unknown': list(v[11:16]),
        'comment': _cstr(raw, 0x40),
    }


def _value_type_name(vtype):
    return (vtype or '').upper()


def value_display(v):
    """Readable value text for a value dict (same style as gz_scripts)."""
    t = _value_type_name(v.get('type'))
    if t == 'BOOL':
        return 'true' if (v.get('data_int') or 0) != 0 else 'false'
    if t in ('INT', 'UINT', 'GAMEOBJECT'):
        return str(v.get('data_int') or 0)
    if t == 'ENUM':
        name = v.get('data_stringhash') or ''
        return name if name else hex(v.get('data_stringhash_value') or 0)
    if t == 'FLOAT':
        f = v.get('data_float')
        if f is None:
            f = 0.0
        return format(int(f)) if float(f).is_integer() else format(float(f), '.6g')
    if t in HASH_TYPES:
        name = v.get('data_stringhash') or ''
        if name:
            return name
        hv = v.get('data_stringhash_value')
        return 'None' if hv in (None, DEADBEEF) else '0x{:08x}'.format(hv)
    if t == 'STRING':
        b = v.get('data_string') or b''
        if isinstance(b, str):
            b = b.encode('utf-8', 'replace')
        return '"' + b.decode('utf-8', 'replace') + '"'
    if t in ('VECTOR3F', 'FLOAT3'):
        vec = v.get('data_vector3f') or [0.0, 0.0, 0.0]
        return '[' + ', '.join(format(float(x), '.6g') for x in vec) + ']'
    if t in ('BYTECODE', 'BYTE', 'BYTES', 'RAW'):
        b = v.get('data_string') or b''
        if isinstance(b, str):
            b = b.encode('latin-1', 'replace')
        return 'bytes[{}] {}'.format(len(b), b[:48].hex())
    b = v.get('data_string') or b''
    if isinstance(b, bytes) and b:
        return '"' + b.decode('utf-8', 'replace') + '"'
    return str(v.get('data_int') or 0)


def parse_binary(raw):
    """Parse a .graphc binary into a graph dict (structural model)."""
    h = read_header(raw)
    if h['instance_count'] != 1:
        raise ValueError('Expected one Graph instance, got %d.' % h['instance_count'])
    hash_names = _parse_string_table(raw, h)
    ioff = h['instance_offset']
    name_hash, type_hash, data_off, data_size, name_idx = struct.unpack_from(
        '<IIIIQ', raw, ioff)
    if type_hash != GRAPH_TYPE_HASH:
        raise ValueError('Instance type 0x%08x is not Graph.' % type_hash)
    payload = raw[data_off:data_off + data_size]
    if len(payload) < GRAPH_STRUCT_SIZE:
        raise ValueError('Graph payload too small.')

    def hname(hv):
        return hash_names.get(hv, '')

    hdr = struct.unpack_from('<4I', payload, 0)
    node_off, _node_delta, node_count, _pad = hdr
    nodes = []
    raw_conns = []
    for i in range(node_count):
        base = node_off + i * NODE_SIZE
        if base + NODE_SIZE > len(payload):
            raise ValueError('Node %d is out of range.' % i)
        voff, _vd, vcnt, _vp = struct.unpack_from('<4I', payload, base)
        coff, _cd, ccnt, _cp = struct.unpack_from('<4I', payload, base + 16)
        class_hash, editor_id = struct.unpack_from('<II', payload, base + 32)
        is_var = struct.unpack_from('<b', payload, base + 40)[0]
        node = {
            'id': editor_id,
            'class': hname(class_hash),
            'class_hash': class_hash,
            'is_variable': bool(is_var),
            'values': [],
            'connections': [],
        }
        for k in range(vcnt):
            vbase = voff + k * VALUE_SIZE
            if vbase + VALUE_SIZE > len(payload):
                raise ValueError('Value %d of node %d is out of range.' % (k, i))
            nh, th, dint, dfloat, soff, slen = struct.unpack_from(
                '<IIifII', payload, vbase)
            dhash = struct.unpack_from('<I', payload, vbase + 24)[0]
            vec = list(struct.unpack_from('<3f', payload, vbase + 28))
            vtype = hname(th).upper()
            sbytes = b''
            if vtype in STRING_TYPES or vtype in ('BYTECODE', 'BYTE', 'BYTES', 'RAW'):
                sbytes = _cstr(payload, soff)
            elif soff and hname(th) == 'STRING':
                sbytes = _cstr(payload, soff)
            if vtype in ('VECTOR3F', 'FLOAT3'):
                vec_val = vec
            else:
                vec_val = None
            node['values'].append({
                'name': hname(nh),
                'name_hash': nh,
                'type': vtype,
                'type_hash': th,
                'data_int': dint,
                'data_float': dfloat,
                'data_string': sbytes,
                'data_stringhash': hname(dhash) if dhash != DEADBEEF else '',
                'data_stringhash_value': dhash,
                'data_vector3f': vec_val,
            })
        for k in range(ccnt):
            cbase = coff + k * CONN_SIZE
            if cbase + CONN_SIZE > len(payload):
                raise ValueError('Connection %d of node %d is out of range.' % (k, i))
            sp, ep, en = struct.unpack_from('<IIH', payload, cbase)
            node['connections'].append({
                'from_pin': hname(sp),
                'from_pin_hash': sp,
                'to_node_index': en,
                'to_node_id': None,
                'to_pin': hname(ep),
                'to_pin_hash': ep,
            })
            raw_conns.append((node['connections'][-1], en))
        nodes.append(node)
    # EndNodeId is a 0-based index into the Node array (file order), not the
    # EditorId printed in listings.  Resolve it to the target's EditorId so the
    # editor keeps links stable when nodes are added or removed.
    for conn, idx in raw_conns:
        if 0 <= idx < len(nodes):
            conn['to_node_id'] = nodes[idx]['id']
        else:
            conn['to_node_id'] = None
    comment = h['comment'].decode('utf-8', 'replace')
    m = re.search(r'GraphLib\s+([0-9][0-9A-Za-z.\-]*)', comment)
    return {
        'format': 'Generation Zero GraphLib ADF graph',
        'graphlib_version': m.group(1) if m else '0.31.0.5',
        'version': h['version'],
        'node_count': len(nodes),
        'connection_count': sum(len(n['connections']) for n in nodes),
        'nodes': nodes,
        'hash_names': hash_names,
    }


# ------------------------------------------------------------ write binary


def _str_bytes(v):
    b = v.get('data_string')
    if b is None:
        return b''
    if isinstance(b, str):
        return b.encode('utf-8')
    return bytes(b)


def collect_hash_names(graph):
    """Collect hash -> name for every name used by the graph."""
    out = {}
    for n in graph['nodes']:
        ch = n.get('class_hash')
        if ch is None:
            ch = hash32(n.get('class') or '')
        out[ch] = n.get('class') or out.get(ch, '')
        if n.get('is_variable'):
            pass
        for v in n.get('values', []):
            nh = v.get('name_hash')
            if nh is None:
                nh = hash32(v.get('name') or '')
            out[nh] = v.get('name') or out.get(nh, '')
            th = v.get('type_hash')
            if th is None:
                th = hash32(v.get('type') or '')
            out[th] = (v.get('type') or '').upper() or out.get(th, '')
            if _value_type_name(v.get('type')) in HASH_TYPES:
                hv = v.get('data_stringhash_value')
                nm = v.get('data_stringhash') or ''
                if hv is None and nm:
                    hv = hash32(nm)
                if hv is not None and hv != DEADBEEF:
                    out[hv] = nm or out.get(hv, '')
        for c in n.get('connections', []):
            fh = c.get('from_pin_hash')
            if fh is None:
                fh = hash32(c.get('from_pin') or '')
            out[fh] = c.get('from_pin') or out.get(fh, '')
            th = c.get('to_pin_hash')
            if th is None:
                th = hash32(c.get('to_pin') or '')
            out[th] = c.get('to_pin') or out.get(th, '')
    return out


def validate_graph(graph):
    """Check graph structure before compiling. Returns a list of problems."""
    problems = []
    ids = {}
    for n in graph.get('nodes', []):
        nid = n.get('id')
        if not isinstance(nid, int) or nid < 0 or nid > 0xFFFFFFFF:
            problems.append('Node id must be a uint32: %r' % (nid,))
            continue
        if nid in ids:
            problems.append('Duplicate node id %d.' % nid)
        ids[nid] = n
        if not n.get('class') and not n.get('class_hash'):
            problems.append('Node %d has no class.' % nid)
    for n in graph.get('nodes', []):
        nid = n.get('id')
        for c in n.get('connections', []):
            if c.get('to_node_id') not in ids:
                problems.append('Node %s connection %s -> %s targets missing node %r.'
                                % (nid, c.get('from_pin'), c.get('to_pin'),
                                   c.get('to_node_id')))
            if not c.get('from_pin') and not c.get('from_pin_hash'):
                problems.append('Node %s has a connection without a start pin.' % nid)
            if not c.get('to_pin') and not c.get('to_pin_hash'):
                problems.append('Node %s has a connection without an end pin.' % nid)
        for v in n.get('values', []):
            t = _value_type_name(v.get('type'))
            if t in STRING_TYPES and b'\x00' in _str_bytes(v):
                problems.append('Node %s value %s contains a NUL byte.'
                                % (nid, v.get('name')))
    return problems


def _align(buf, n):
    while len(buf) % n:
        buf.append(0)


def serialize(graph, extra_hash_names=None):
    """Compile a graph dict into a .graphc binary. Structure edits are allowed."""
    problems = validate_graph(graph)
    if problems:
        raise ValueError('Cannot compile graph:\n' + '\n'.join(problems[:8]))

    hash_names = {}
    if extra_hash_names:
        hash_names.update(extra_hash_names)
    for h, name in (graph.get('hash_names') or {}).items():
        if name:
            hash_names[h] = name
    for h, name in collect_hash_names(graph).items():
        if name:
            hash_names[h] = name
        elif h not in hash_names:
            hash_names[h] = ''

    nodes = list(graph['nodes'])
    for n in nodes:
        if n.get('class_hash') is None:
            n['class_hash'] = hash32(n.get('class') or '')
        for v in n.get('values', []):
            if v.get('name_hash') is None:
                v['name_hash'] = hash32(v.get('name') or '')
            if v.get('type_hash') is None:
                v['type_hash'] = hash32(v.get('type') or '')
            if _value_type_name(v.get('type')) in HASH_TYPES:
                hv = v.get('data_stringhash_value')
                if hv is None:
                    hv = hash32(v.get('data_stringhash') or '')
                    v['data_stringhash_value'] = hv
                if hv != DEADBEEF and not hash_names.get(hv):
                    hash_names[hv] = v.get('data_stringhash') or ''
        for c in n.get('connections', []):
            if c.get('from_pin_hash') is None:
                c['from_pin_hash'] = hash32(c.get('from_pin') or '')
            if c.get('to_pin_hash') is None:
                c['to_pin_hash'] = hash32(c.get('to_pin') or '')
    # Every referenced hash needs a string-hash table name.
    missing = [h for h in collect_hash_names(graph) if not hash_names.get(h)]
    if missing:
        raise ValueError('No name for string hash(es): ' +
                         ', '.join('0x%08x' % h for h in missing[:8]))

    payload = bytearray()
    slots = []  # pointer slot offsets, sorted later

    def put_slot(pos, off, entry_len=8):
        struct.pack_into('<I', payload, pos, off)
        slots.append(pos)

    def add_string(s):
        if not s:
            return 0
        _align(payload, 8)
        off = len(payload)
        payload.extend(s + b'\x00')
        return off

    # Root Graph struct: pointer slot at offset 0, 16 bytes total.
    payload.extend(b'\x00' * GRAPH_STRUCT_SIZE)
    put_slot(0, 0)

    node_array_off = len(payload)
    payload.extend(b'\x00' * (len(nodes) * NODE_SIZE))
    struct.pack_into('<4I', payload, 0, node_array_off, 0, len(nodes), 0)

    # Node structs (values pointer slot at +0, connections at +16, string values
    # have their DataString pointer slot inside the Value struct).
    value_offsets = []
    conn_offsets = []
    for n in nodes:
        vals = n.get('values', [])
        conns = n.get('connections', [])
        value_offsets.append(None)
        conn_offsets.append(None)
        n.pop('_voff', None)
        n.pop('_coff', None)
    for i, n in enumerate(nodes):
        vals = n.get('values', [])
        conns = n.get('connections', [])
        if vals:
            _align(payload, 8)
            off = len(payload)
            value_offsets[i] = off
            payload.extend(b'\x00' * (len(vals) * VALUE_SIZE))
            slots.append(0)  # placeholder, fixed below at node field
        if conns:
            _align(payload, 8)
            off = len(payload)
            conn_offsets[i] = off
            payload.extend(b'\x00' * (len(conns) * CONN_SIZE))
            slots.append(0)

    # Write nodes and fill pointer slots in the nodes array.
    for i, n in enumerate(nodes):
        base = node_array_off + i * NODE_SIZE
        vals = n.get('values', [])
        conns = n.get('connections', [])
        vdesc_off = value_offsets[i] or 0
        cdesc_off = conn_offsets[i] or 0
        struct.pack_into('<4I', payload, base, vdesc_off, 0, len(vals), 0)
        if vals:
            slots.append(base)
        struct.pack_into('<4I', payload, base + 16, cdesc_off, 0, len(conns), 0)
        if conns:
            slots.append(base + 16)
        struct.pack_into('<I', payload, base + 32, n['class_hash'] & 0xFFFFFFFF)
        struct.pack_into('<I', payload, base + 36, n['id'] & 0xFFFFFFFF)
        struct.pack_into('<b', payload, base + 40, 1 if n.get('is_variable') else 0)

    # Fill Value structs. String pointer slots go inside the Value structs,
    # but string data is written after all structs, so remember the slots.
    string_slots = []  # (slot_pos, bytes)
    for i, n in enumerate(nodes):
        voff = value_offsets[i]
        if not voff:
            continue
        for k, v in enumerate(n.get('values', [])):
            vbase = voff + k * VALUE_SIZE
            t = _value_type_name(v.get('type'))
            dint = int(v.get('data_int') or 0)
            dfloat = float(v.get('data_float') or 0.0)
            if t == 'FLOAT':
                d_in = 0
                d_flt = dfloat
            elif t in INT_TYPES:
                d_in = dint
                d_flt = 0.0
            elif t == 'ENUM':
                d_in = 0
                d_flt = 0.0
            else:
                d_in = 0
                d_flt = dfloat if t in ('VECTOR3F', 'FLOAT3') else 0.0
            if t in ('VECTOR3F', 'FLOAT3'):
                d_flt = 0.0
            if t in HASH_TYPES:
                dhash = int(v.get('data_stringhash_value') or DEADBEEF)
            else:
                dhash = DEADBEEF
            vec = v.get('data_vector3f') or [0.0, 0.0, 0.0]
            if t in ('VECTOR3F', 'FLOAT3'):
                vec = [float(x) for x in (vec + [0.0, 0.0, 0.0])[:3]]
            else:
                vec = [0.0, 0.0, 0.0]
            struct.pack_into('<IIifII', payload, vbase, v['name_hash'] & 0xFFFFFFFF,
                             v['type_hash'] & 0xFFFFFFFF, d_in, d_flt, 0, 0)
            struct.pack_into('<I', payload, vbase + 24, dhash & 0xFFFFFFFF)
            struct.pack_into('<3f', payload, vbase + 28, *vec)
            # DataString pointer slot is always present in the struct layout.
            string_slots.append((vbase + 16, _str_bytes(v) if t in STRING_TYPES else b''))
            slots.append(vbase + 16)

    # Connection structs.  EndNodeId is the index of the target node in the
    # Node array (current order), resolved from the target's EditorId.
    id_to_index = {n['id']: i for i, n in enumerate(nodes)}
    for i, n in enumerate(nodes):
        coff = conn_offsets[i]
        if not coff:
            continue
        for k, c in enumerate(n.get('connections', [])):
            cbase = coff + k * CONN_SIZE
            tgt_idx = id_to_index.get(c.get('to_node_id'))
            if tgt_idx is None:
                raise ValueError('Node %s has a connection to missing node %r.'
                                 % (n.get('id'), c.get('to_node_id')))
            if tgt_idx > 0xFFFF:
                raise ValueError('Too many nodes for a 16-bit EndNodeId (max 65536).')
            struct.pack_into('<IIH', payload, cbase,
                             int(c['from_pin_hash']) & 0xFFFFFFFF,
                             int(c['to_pin_hash']) & 0xFFFFFFFF,
                             tgt_idx)

    # String data pool, 8-byte aligned per string (deduplicated).
    pool = {}
    for slot_pos, s in string_slots:
        if not s:
            struct.pack_into('<I', payload, slot_pos, 0)
            continue
        if s in pool:
            off = pool[s]
        else:
            off = add_string(s)
            pool[s] = off
        struct.pack_into('<I', payload, slot_pos, off)

    # Remove duplicate slot markers and fill relocation chain deltas.
    # Slots are the node pointers, value string pointers and connection pointers.
    # (The placeholder entries appended earlier are not real offsets.)
    real_slots = []
    for i, n in enumerate(nodes):
        base = node_array_off + i * NODE_SIZE
        if n.get('values'):
            real_slots.append(base)
            voff = value_offsets[i]
            for k in range(len(n['values'])):
                real_slots.append(voff + k * VALUE_SIZE + 16)
        if n.get('connections'):
            real_slots.append(base + 16)
    real_slots.append(0)  # Graph.Nodes pointer slot
    real_slots.sort()
    if len(set(real_slots)) != len(real_slots):
        raise ValueError('Internal error: duplicate ADF pointer slot.')
    for idx, slot in enumerate(real_slots):
        nxt = real_slots[idx + 1] if idx + 1 < len(real_slots) else None
        struct.pack_into('<I', payload, slot + 4,
                         (nxt - slot) if nxt is not None else 0)

    data_len = len(payload)
    # Relocation start word (first slot 0 + 4) and padding to 8.
    payload.extend(struct.pack('<I', 4))
    _align(payload, 8)

    # String-hash table: keep names for all referenced + extra entries, sorted.
    entries = {}
    for h, name in hash_names.items():
        if name is not None and h not in entries:
            entries[h] = name
    sh = bytearray()
    for h in sorted(entries):
        name = entries[h]
        sh.extend(name.encode('utf-8') + b'\x00')
        sh.extend(struct.pack('<II', h & 0xFFFFFFFF, 0))

    out = bytearray()
    out.extend(b' FDA')
    out.extend(struct.pack('<IIIIIIIII', VERSION, 1, 0, TYPEDEF_COUNT, 0,
                           len(entries), 0, len(NODE_VALUE_NAMES), 0))
    out.extend(struct.pack('<5I', 0, 1, 0, 0, 0))
    out.extend(COMMENT + b'\x00')
    out.extend(b'\x00' * (INSTANCE_DATA_OFFSET - len(out)))
    payload_off = INSTANCE_DATA_OFFSET
    out.extend(payload)
    inst_off = len(out)
    out.extend(struct.pack('<IIIIQ', INSTANCE_NAME_HASH, GRAPH_TYPE_HASH,
                           payload_off, data_len, 0))
    typedef_off = len(out)
    out.extend(TYPEDEFS_BLOB)
    stringhash_off = len(out)
    out.extend(sh)
    nametable_off = len(out)
    out.extend(NAMETABLE_BLOB)
    total_size = len(out)
    struct.pack_into('<I', out, 0x0C, inst_off)
    struct.pack_into('<I', out, 0x14, typedef_off)
    struct.pack_into('<I', out, 0x1C, stringhash_off)
    struct.pack_into('<I', out, 0x24, nametable_off)
    struct.pack_into('<I', out, 0x28, total_size)
    return bytes(out)


# ------------------------------------------------------------ catalog


def build_catalog(graphs):
    """Build the node class catalog from parsed graph dicts."""
    import collections
    cls = collections.Counter()
    values = collections.defaultdict(collections.Counter)
    defaults = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    choices = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    outs = collections.defaultdict(collections.Counter)
    ins = collections.defaultdict(collections.Counter)
    pin_names = collections.Counter()
    type_hashes = {}
    for g in graphs:
        for n in g['nodes']:
            c = n['class']
            cls[c] += 1
            for v in n['values']:
                key = (v['name'], v['type'], v['name_hash'], v['type_hash'])
                values[c][key] += 1
                t = _value_type_name(v['type'])
                if t in HASH_TYPES:
                    nm = v.get('data_stringhash') or ''
                    if nm:
                        choices[c][v['name']][nm] += 1
                else:
                    sig = (v.get('data_int'), v.get('data_float'),
                           _str_bytes(v) if t in STRING_TYPES else b'',
                           tuple(v.get('data_vector3f') or []))
                    defaults[c][v['name']][sig] += 1
                type_hashes[t] = v['type_hash']
            for cn in n['connections']:
                outs[c][(cn['from_pin'], cn['from_pin_hash'])] += 1
                pin_names[cn['from_pin']] = cn['from_pin_hash']
                pin_names[cn['to_pin']] = cn['to_pin_hash']
    # incoming pins per target node class
    for g in graphs:
        by_id = {n['id']: n for n in g['nodes']}
        for n in g['nodes']:
            for cn in n['connections']:
                tgt = by_id.get(cn['to_node_id'])
                if tgt is not None:
                    ins[tgt['class']][(cn['to_pin'], cn['to_pin_hash'])] += 1
    classes = {}
    for c in sorted(cls):
        vlist = []
        for (name, vtype, nh, th), cnt in values[c].most_common():
            item = {'name': name, 'name_hash': nh, 'type': vtype,
                    'type_hash': th, 'count': cnt}
            if choices[c].get(name):
                item['choices'] = [k for k, _ in choices[c][name].most_common()]
            dflt = None
            if defaults[c].get(name):
                (sig, _n) = defaults[c][name].most_common(1)[0]
                dint, dflt_f, sbytes, vec = sig
                dflt = {
                    'data_int': dint if dint is not None else 0,
                    'data_float': dflt_f if dflt_f is not None else 0.0,
                    'data_string': sbytes.decode('utf-8', 'replace') if sbytes else '',
                    'data_vector3f': list(vec) if vec else None,
                }
            if _value_type_name(vtype) in HASH_TYPES:
                ch = item.get('choices') or ['']
                dflt = {
                    'data_int': 0, 'data_float': 0.0, 'data_string': '',
                    'data_stringhash': ch[0],
                    'data_stringhash_value': hash32(ch[0]) if ch[0] else DEADBEEF,
                    'data_vector3f': None,
                }
            item['default'] = dflt or {
                'data_int': 0, 'data_float': 0.0, 'data_string': '',
                'data_stringhash': '', 'data_stringhash_value': DEADBEEF,
                'data_vector3f': None,
            }
            vlist.append(item)
        classes[c] = {
            'hash': hash32(c),
            'count': cls[c],
            'values': vlist,
            'output_pins': [{'name': k[0], 'hash': k[1], 'count': cnt}
                            for k, cnt in outs[c].most_common()],
            'input_pins': [{'name': k[0], 'hash': k[1], 'count': cnt}
                           for k, cnt in ins[c].most_common()],
        }
    return {
        'format': 'Generation Zero GraphLib 0.31.0.5 node catalog',
        'source_graphs': len(graphs),
        'classes': classes,
        'pin_names': {k: v for k, v in sorted(pin_names.items())},
        'value_types': {k: v for k, v in sorted(type_hashes.items())},
    }


def make_value_from_catalog(item):
    """Create a new value dict for a node from a catalog value schema."""
    d = item.get('default') or {}
    vtype = _value_type_name(item.get('type'))
    v = {
        'name': item['name'],
        'name_hash': item.get('name_hash', hash32(item['name'])),
        'type': item.get('type', ''),
        'type_hash': item.get('type_hash', hash32(item.get('type', ''))),
        'data_int': int(d.get('data_int') or 0),
        'data_float': float(d.get('data_float') or 0.0),
        'data_string': (d.get('data_string') or '').encode('utf-8'),
        'data_stringhash': d.get('data_stringhash', ''),
        'data_stringhash_value': int(d.get('data_stringhash_value', DEADBEEF)),
        'data_vector3f': d.get('data_vector3f'),
    }
    if vtype in HASH_TYPES and v['data_stringhash']:
        v['data_stringhash_value'] = hash32(v['data_stringhash'])
    return v


def make_node_from_catalog(catalog, class_name, editor_id, x=0, y=0):
    """Create a new node dict with default values from the catalog."""
    info = catalog['classes'].get(class_name)
    if info is None:
        raise KeyError('Unknown node class: ' + class_name)
    node = {
        'id': int(editor_id),
        'class': class_name,
        'class_hash': info.get('hash', hash32(class_name)),
        'is_variable': False,
        'values': [make_value_from_catalog(it) for it in info.get('values', [])],
        'connections': [],
    }
    return node


def catalog_path(app_dir=None):
    import os
    import sys
    cands = []
    if app_dir:
        cands.append(os.path.join(app_dir, 'resources', 'graphc_catalog.json'))
    meipass = getattr(sys, '_MEIPASS', None)
    if meipass:
        cands.append(os.path.join(meipass, 'resources', 'graphc_catalog.json'))
    here = os.path.dirname(os.path.abspath(__file__))
    cands.append(os.path.join(here, 'resources', 'graphc_catalog.json'))
    for c in cands:
        if os.path.isfile(c):
            return c
    raise FileNotFoundError('graphc_catalog.json not found (looked in %s)' % ', '.join(cands))


def load_catalog(app_dir=None):
    with open(catalog_path(app_dir), 'r', encoding='utf-8') as f:
        return json.load(f)


if __name__ == '__main__':
    import os
    import sys
    if len(sys.argv) >= 4 and sys.argv[1] == 'catalog':
        # python gz_graph.py catalog <graphs_dir> <out.json>
        src = sys.argv[2]
        out = sys.argv[3]
        gs = []
        names = []
        for dp, _dn, fn in os.walk(src):
            for f in fn:
                if f.lower().endswith('.graphc'):
                    names.append(os.path.join(dp, f))
        for p in sorted(names):
            with open(p, 'rb') as f:
                gs.append(parse_binary(f.read()))
        cat = build_catalog(gs)
        with open(out, 'w', encoding='utf-8') as f:
            json.dump(cat, f, indent=2)
        print('wrote %s: %d classes from %d graphs' % (out, len(cat['classes']), len(gs)))
    elif len(sys.argv) >= 2 and sys.argv[1] == 'verify':
        # python gz_graph.py verify <graphs_dir>
        src = sys.argv[2]
        ok = 0
        bad = 0
        paths = []
        for dp, _dn, fn in os.walk(src):
            for fname in sorted(fn):
                if fname.lower().endswith('.graphc'):
                    paths.append(os.path.join(dp, fname))
        for fn in sorted(paths):
            with open(fn, 'rb') as f:
                raw = f.read()
            g1 = parse_binary(raw)
            raw2 = serialize(g1)
            g2 = parse_binary(raw2)
            # compare semantic content ignoring stale unused fields
            def sig(g):
                return [(n['class'], n['id'], n['is_variable'],
                         [(v['name'], v['type'],
                           v['data_int'] if v['type'] in INT_TYPES else 0,
                           v['data_float'] if v['type'] == 'FLOAT' else 0.0,
                           _str_bytes(v) if v['type'] in STRING_TYPES else b'',
                           v['data_stringhash_value'] if v['type'] in HASH_TYPES else 0,
                           tuple(v['data_vector3f'] or []) if v['type'] in ('VECTOR3F', 'FLOAT3') else None)
                          for v in n['values']],
                         [(c['from_pin'], c['to_pin'], c['to_node_id'])
                          for c in n['connections']])
                        for n in g['nodes']]
            if sig(g1) == sig(g2):
                ok += 1
            else:
                bad += 1
                print('MISMATCH', fn)
        print('verify: %d ok, %d bad' % (ok, bad))
    else:
        print('usage: gz_graph.py catalog <graphs_dir> <out.json>')
        print('       gz_graph.py verify <graphs_dir>')
