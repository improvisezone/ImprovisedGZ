"""Repack / recompile edited text or images back to Generation Zero game formats.

Supported:
  * ADF family (.adf, .modelc, .graphc, *.tunec, .effc, ...): value edits in the
    readable text are compiled back into the original binary.
  * RTPC family (.rtpc, .afsmb, .asb, .epe, .blo, ...): property value edits in
    the readable text are compiled back into the original binary.
  * Textures (.ddsc): edited image is compressed (BC1/BC2/BC3/BC4/BC5 or
    uncompressed) into a new .ddsc file with the original header.

The packers are patch based: the original file is kept and only the edited
values are written back at their original offsets. Structure edits (adding or
removing nodes, properties, fields, array items) are rejected with PackError.
"""
import ast
import copy
import io
import re
import struct

import numpy as np


class PackError(ValueError):
    """Raised when edited text or image cannot be compiled."""


# --------------------------------------------------------------------- ADF

ADF_DEFERRED = 0xdefe88ed
ADF_STRING = 0x8955583e

from deca.ff_adf import (  # noqa: E402
    typedef_s8, typedef_u8, typedef_s16, typedef_u16, typedef_s32, typedef_u32,
    typedef_s64, typedef_u64, typedef_f32, typedef_f64, prim_types, prim_type_names,
    MetaType, AdfValue,
)

PRIM_FMT = {
    typedef_s8: '<b', typedef_u8: '<B', typedef_s16: '<h', typedef_u16: '<H',
    typedef_s32: '<i', typedef_u32: '<I', typedef_s64: '<q', typedef_u64: '<Q',
    typedef_f32: '<f', typedef_f64: '<d',
}
PRIM_SIZE = {k: struct.calcsize(v) for k, v in PRIM_FMT.items()}
INT_RANGE = {
    typedef_s8: (-128, 127), typedef_u8: (0, 255), typedef_s16: (-32768, 32767),
    typedef_u16: (0, 65535), typedef_s32: (-2147483648, 2147483647),
    typedef_u32: (0, 4294967295), typedef_s64: (-2 ** 63, 2 ** 63 - 1),
    typedef_u64: (0, 2 ** 64 - 1),
}


def _parse_prim(text, type_id):
    if type_id in (typedef_f32, typedef_f64):
        try:
            v = float(text)
        except ValueError:
            raise PackError('Not a number: %r' % text)
        try:
            return struct.pack(PRIM_FMT[type_id], v)
        except (OverflowError, struct.error):
            raise PackError('Value out of range: %r' % text)
    try:
        v = int(text, 0)
    except ValueError:
        raise PackError('Not an integer: %r' % text)
    lo, hi = INT_RANGE[type_id]
    if v < lo or v > hi:
        raise PackError('Value %d out of range [%d, %d] for %s' %
                        (v, lo, hi, prim_type_names[type_id]))
    return struct.pack(PRIM_FMT[type_id], v)


def _parse_hash_value(text):
    m = re.search(r'\(([^()]*)\)\s*$', text)
    inner = m.group(1).strip() if m else text.strip()
    try:
        return int(inner, 0)
    except ValueError:
        raise PackError('Hash value must be a number like 0x1234abcd, got %r' % text)


class _AvLeaf:
    """Maps a leaf in the readable ADF text to its place in the binary."""
    __slots__ = ('type_id', 'offset', 'info_offset', 'bit_offset', 'type_def',
                 'prim_type', 'unsupported')

    def __init__(self, type_id, offset, info_offset=None, bit_offset=None,
                 type_def=None, prim_type=None, unsupported=False):
        self.type_id = type_id
        self.offset = offset
        self.info_offset = info_offset if info_offset is not None else offset
        self.bit_offset = bit_offset
        self.type_def = type_def
        self.prim_type = prim_type
        self.unsupported = unsupported


def _walk_av(v, type_map, out):
    """Collect leaf maps from an AdfValue tree in the same order as the text dump."""
    if not isinstance(v, AdfValue):
        return
    if v.type_id == ADF_DEFERRED:
        if isinstance(v.value, AdfValue):
            _walk_av(v.value, type_map, out)
        else:
            out.append(_AvLeaf(v.type_id, v.data_offset, unsupported=True))
        return
    td = type_map.get(v.type_id)
    mt = None if td is None else td.metatype
    if mt is None or mt == MetaType.Primative or mt == 0:
        out.append(_AvLeaf(v.type_id, v.data_offset, v.info_offset))
    elif mt in (MetaType.Structure, 1):
        for iv in v.value.values():
            if isinstance(iv, AdfValue):
                _walk_av(iv, type_map, out)
            else:
                out.append(_AvLeaf(v.type_id, v.data_offset, unsupported=True))
    elif mt in (MetaType.Array, MetaType.InlineArray, 3, 4):
        et = td.element_type_hash
        if et in prim_types:
            size = PRIM_SIZE[et]
            for i in range(len(v.value)):
                out.append(_AvLeaf(et, v.data_offset + i * size, prim_type=et))
        else:
            for iv in v.value:
                if isinstance(iv, AdfValue):
                    _walk_av(iv, type_map, out)
                else:
                    out.append(_AvLeaf(v.type_id, v.data_offset, unsupported=True))
    elif mt in (MetaType.Bitfield, 7):
        out.append(_AvLeaf(v.type_id, v.data_offset, v.info_offset,
                           bit_offset=v.bit_offset, type_def=td))
    elif mt in (MetaType.Enumeration, 8, MetaType.StringHash, 9, MetaType.Pointer, 2):
        out.append(_AvLeaf(v.type_id, v.data_offset, v.info_offset, type_def=td))
    elif mt == MetaType.String or v.type_id == ADF_STRING:
        out.append(_AvLeaf(v.type_id, v.data_offset, v.info_offset, type_def=td))
    else:
        out.append(_AvLeaf(v.type_id, v.data_offset, v.info_offset, type_def=td))


# --- readable text tree parser -------------------------------------------

class _TNode:
    __slots__ = ('kind', 'keys', 'children', 'text', 'leaf')

    def __init__(self, kind):
        self.kind = kind
        self.keys = None
        self.children = []
        self.text = None
        self.leaf = None


def _next_sig(lines, i):
    n = len(lines)
    while i < n:
        s = lines[i].strip()
        if s == '' or s.startswith('#'):
            i += 1
            continue
        break
    return i


def _parse_value(lines, i, lead):
    i = _next_sig(lines, i)
    if i >= len(lines):
        raise PackError('Unexpected end of text.')
    line = lines[i]
    cur = len(line) - len(line.lstrip(' '))
    tok = line.strip()
    if cur != lead:
        raise PackError('Text structure is broken near line %d: %r' % (i + 1, tok[:60]))
    if tok == '{':
        node = _TNode('struct')
        node.keys = []
        i += 1
        while True:
            i = _next_sig(lines, i)
            if i >= len(lines):
                raise PackError('Missing "}" in text.')
            line = lines[i]
            cur = len(line) - len(line.lstrip(' '))
            tok = line.strip()
            if cur == lead and tok == '}':
                i += 1
                break
            if cur != lead + 2 or not tok.endswith(':'):
                raise PackError('Text structure is broken near line %d: %r' % (i + 1, tok[:60]))
            key = tok[:-1].strip()
            child, i = _parse_value(lines, i + 1, lead + 4)
            node.keys.append(key)
            node.children.append(child)
        return node, i
    if tok == '[':
        node = _TNode('array')
        i += 1
        while True:
            i = _next_sig(lines, i)
            if i >= len(lines):
                raise PackError('Missing "]" in text.')
            line = lines[i]
            cur = len(line) - len(line.lstrip(' '))
            tok = line.strip()
            if cur == lead and tok == ']':
                i += 1
                break
            child, i = _parse_value(lines, i, lead + 2)
            node.children.append(child)
        return node, i
    node = _TNode('leaf')
    node.text = tok.split('  # ', 1)[0].strip()
    return node, i + 1


def _split_instances(text):
    lines = [l.rstrip('\r') for l in text.split('\n')]
    for idx, l in enumerate(lines):
        if l.strip() == '--------instances':
            pre = '\n'.join(lines[:idx])
            return pre, lines[idx + 1:]
    raise PackError('Readable ADF text has no "--------instances" section.')


def _parse_instances_block(lines):
    out = []
    i = 0
    n = len(lines)
    while True:
        i = _next_sig(lines, i)
        if i >= n:
            break
        if not lines[i].startswith('instances\t'):
            raise PackError('Text structure is broken near: %r' % lines[i].strip()[:60])
        header = lines[i]
        node, i = _parse_value(lines, i + 1, 0)
        out.append((header, node))
    return out


def _collect_parsed_leaves(node, out):
    if node.kind == 'leaf':
        out.append(node)
    else:
        for c in node.children:
            _collect_parsed_leaves(c, out)


def _diff_trees(base, new, path, ops):
    if base.kind != new.kind:
        raise PackError('Structure edit is not supported (changed node type at %s).' % path)
    if base.kind == 'leaf':
        if base.text != new.text:
            ops.append((base.leaf, base.text, new.text, path))
        return
    if base.kind == 'struct':
        if base.keys != new.keys:
            raise PackError('Structure edit is not supported at %s: field names changed.' % path)
        for k, b, n in zip(base.keys, base.children, new.children):
            _diff_trees(b, n, path + '.' + k, ops)
        return
    if len(base.children) != len(new.children):
        raise PackError('Structure edit is not supported at %s: array length changed '
                        '(%d -> %d).' % (path, len(base.children), len(new.children)))
    for idx, (b, n) in enumerate(zip(base.children, new.children)):
        _diff_trees(b, n, '%s[%d]' % (path, idx), ops)


def _patch_leaf(buf, leaf, old_text, new_text, path):
    if leaf.unsupported:
        raise PackError('Cannot edit this value at %s (pointer or empty reference).' % path)
    td = leaf.type_def
    mt = None if td is None else td.metatype
    off = leaf.offset
    if leaf.type_id == ADF_STRING or mt == MetaType.String:
        _patch_string(buf, leaf, new_text, path)
        return
    if leaf.prim_type is not None:
        data = _parse_prim(new_text, leaf.prim_type)
        buf[off:off + len(data)] = data
        return
    if mt is None or mt == MetaType.Primative or mt == 0:
        data = _parse_prim(new_text, leaf.type_id)
        buf[off:off + len(data)] = data
        return
    if mt in (MetaType.Enumeration, 8):
        _patch_enum(buf, leaf, new_text, path)
        return
    if mt in (MetaType.Bitfield, 7):
        _patch_bitfield(buf, leaf, new_text, path)
        return
    if mt in (MetaType.StringHash, 9):
        _patch_stringhash(buf, leaf, new_text, path)
        return
    if mt in (MetaType.Pointer, 2):
        raise PackError('Cannot edit pointer value at %s.' % path)
    raise PackError('Cannot edit value of type 0x%08x at %s.' % (leaf.type_id, path))


def _patch_string(buf, leaf, new_text, path):
    t = new_text.strip()
    try:
        if t.startswith('b"') or t.startswith("b'"):
            nb = ast.literal_eval(t)
        elif (t.startswith("'") and t.endswith("'")) or (t.startswith('"') and t.endswith('"')):
            nb = ast.literal_eval(t).encode('utf-8')
        else:
            nb = t.encode('utf-8')
    except Exception:
        raise PackError('Bad string value at %s: %r' % (path, new_text))
    if not isinstance(nb, (bytes, bytearray)):
        raise PackError('Bad string value at %s: %r' % (path, new_text))
    data_off = leaf.offset
    # The two u32 fields at info_offset hold the stored absolute string offset and
    # a metadata value. Leave both unchanged: the string stays at its original
    # file offset, so only the bytes in place change (same length or shorter).
    old_end = buf.find(b'\x00', data_off)
    if old_end < 0:
        old_end = data_off
    old_len = old_end - data_off
    need = len(nb) + 1
    if len(nb) > old_len:
        raise PackError('String too long at %s: %d bytes, room for %d bytes. Shorten it '
                        'or keep the same length.' % (path, len(nb), old_len))
    buf[data_off:data_off + need] = nb + b'\x00'
    if old_len > len(nb):
        buf[data_off + need:data_off + old_len + 1] = b'\x00' * (old_len - len(nb))


def _patch_enum(buf, leaf, new_text, path):
    td = leaf.type_def
    t = new_text.strip()
    val = None
    m = re.search(r'\(([^()]*)\)\s*$', t)
    inner = m.group(1).strip() if m else t
    try:
        val = int(inner, 0)
    except ValueError:
        for i, mem in enumerate(td.members):
            nm = mem.name
            if isinstance(nm, bytes):
                nm = nm.decode('utf-8', 'replace')
            if nm == inner:
                val = i
                break
    if val is None:
        raise PackError('Bad enum value at %s: %r (use a number or a member name)'
                        % (path, new_text))
    if val < 0 or val > 0xffffffff:
        raise PackError('Enum value out of range at %s: %r' % (path, new_text))
    struct.pack_into('<I', buf, leaf.offset, val)


def _patch_bitfield(buf, leaf, new_text, path):
    t = new_text.strip()
    try:
        v = int(t, 0)
    except ValueError:
        raise PackError('Bitfield value must be 0 or 1 at %s: %r' % (path, new_text))
    if v not in (0, 1):
        raise PackError('Bitfield value must be 0 or 1 at %s: %r' % (path, new_text))
    size = leaf.type_def.size
    fmt = {1: '<B', 2: '<H', 4: '<I', 8: '<Q'}.get(size)
    if fmt is None:
        raise PackError('Unknown bitfield size at %s.' % path)
    cur = struct.unpack_from(fmt, buf, leaf.offset)[0]
    bit = leaf.bit_offset or 0
    cur = (cur & ~(1 << bit)) | (v << bit)
    struct.pack_into(fmt, buf, leaf.offset, cur)


def _patch_stringhash(buf, leaf, new_text, path):
    val = _parse_hash_value(new_text)
    size = leaf.type_def.size
    if size == 4:
        if not (0 <= val <= 0xffffffff):
            raise PackError('Hash out of range at %s: %r' % (path, new_text))
        struct.pack_into('<I', buf, leaf.offset, val)
    elif size == 6:
        if not (0 <= val <= 0xffffffffffff):
            raise PackError('Hash out of range at %s: %r' % (path, new_text))
        struct.pack_into('<HHH', buf, leaf.offset,
                         (val >> 32) & 0xffff, (val >> 16) & 0xffff, val & 0xffff)
    elif size == 8:
        if not (0 <= val <= 0xffffffffffffffff):
            raise PackError('Hash out of range at %s: %r' % (path, new_text))
        struct.pack_into('<Q', buf, leaf.offset, val)
    else:
        raise PackError('Cannot edit %d-byte hash at %s.' % (size, path))


def adf_compile(raw, shift, adf, base_text, new_text):
    """Compile edited readable ADF text into a copy of raw binary bytes.

    raw: original file bytes
    shift: bytes skipped before the ADF structure (5 for ADF5, 8 for ADF0, 0 bare)
    adf: decoded Adf object for raw
    base_text: readable text of raw
    new_text: edited readable text
    """
    type_map = adf.extended_map_typedef
    leaves = []
    for fv in adf.table_instance_full_values:
        _walk_av(fv, type_map, leaves)

    base_pre, base_lines = _split_instances(base_text)
    new_pre, new_lines = _split_instances(new_text)
    if base_pre.strip() != new_pre.strip():
        raise PackError('Only values inside the "instances" section can be edited. '
                        'Header, comment, name table, string hash and typedefs must stay unchanged.')
    base_inst = _parse_instances_block(base_lines)
    new_inst = _parse_instances_block(new_lines)
    if len(base_inst) != len(new_inst):
        raise PackError('Instance count changed.')
    if len(base_inst) != len(adf.table_instance_full_values):
        raise PackError('Cannot align text instances with the binary file.')

    base_leaves = []
    for (bh, bn), (nh, nn) in zip(base_inst, new_inst):
        if bh != nh:
            raise PackError('Instance header changed: %r' % nh[:80])
        _collect_parsed_leaves(bn, base_leaves)
    if len(base_leaves) != len(leaves):
        raise PackError('Cannot align text values with the binary file (%d values in text, '
                        '%d in file).' % (len(base_leaves), len(leaves)))
    for pl, av in zip(base_leaves, leaves):
        pl.leaf = av

    ops = []
    for idx, ((bh, bn), (nh, nn)) in enumerate(zip(base_inst, new_inst)):
        _diff_trees(bn, nn, 'instance[%d]' % idx, ops)
    if not ops:
        return bytes(raw), 0

    buf = bytearray(raw)
    for leaf, old_text, new_text_v, path in ops:
        lf = copy.copy(leaf)
        lf.offset = leaf.offset + shift
        lf.info_offset = leaf.info_offset + shift
        _patch_leaf(buf, lf, old_text, new_text_v, path)
    return bytes(buf), len(ops)


# --------------------------------------------------------------------- RTPC

_RTPC_PROP_RE = re.compile(
    r'^(.*) 0x([0-9a-fA-F]{8}) 0x([0-9a-fA-F]{2}) +([A-Za-z0-9\[\]]+)\s+'
    r'= @0x([0-9a-fA-F]{8})\(\s*\d+\) (.*)$')

_RTPC_ARRAY_TYPE = {9: ('<I', 4), 10: ('<f', 4), 11: ('<B', 1)}
_RTPC_VEC_SIZE = {4: 2, 5: 3, 6: 4, 7: 9, 8: 16}


def _rtpc_u32_from_elem(s):
    """Parse one element of an A[u32] list printed by DECA."""
    s = str(s).strip()
    m = re.search(r'\(([^()]*)\)\s*$', s)
    inner = m.group(1).strip() if m else s
    try:
        return int(inner, 0)
    except ValueError:
        pass
    m = re.search(r'\[(\d+)\s*\(0x([0-9a-fA-F]+)\)\]', s)
    if m:
        return int(m.group(2), 16)
    m = re.search(r'0x-?[0-9a-fA-F]+', s)
    if m:
        return int(m.group(0), 16) & 0xffffffff
    raise PackError('Bad u32 array element: %r' % s)


def _rtpc_int_from_token(s, prefix):
    """Parse 'prefix:0x-ABC' / 'prefix:... [prefix:0x...]' as signed or unsigned."""
    m = re.search(prefix + r':0x(-?[0-9a-fA-F]+)', s)
    if not m:
        raise PackError('Bad value: %r' % s)
    tok = m.group(1)
    neg = tok.startswith('-')
    if neg:
        tok = tok[1:]
    v = int(tok, 16)
    if neg:
        v = -v
    return v & 0xffffffffffffffff


def _rtpc_patch(buf, ptype, dpos, data_text, path):
    t = data_text.strip()
    if ptype in (0, 1, 15, 16):
        # raw storage is the 32-bit field at the property entry + 4
        v = _rtpc_u32_from_elem(t)
        struct.pack_into('<I', buf, dpos, v & 0xffffffff)
        return
    if ptype == 2:
        try:
            f = float(t)
        except ValueError:
            raise PackError('Not a number at %s: %r' % (path, data_text))
        struct.pack_into('<f', buf, dpos, f)
        return
    if ptype == 3:
        try:
            nb = ast.literal_eval(t)
        except Exception:
            raise PackError('Bad string at %s: %r' % (path, data_text))
        if not isinstance(nb, bytes):
            raise PackError('Bad string at %s: %r' % (path, data_text))
        old_end = buf.find(b'\x00', dpos)
        if old_end < 0:
            raise PackError('Cannot find old string end at %s.' % path)
        cap = old_end - dpos
        if len(nb) > cap:
            raise PackError('String too long at %s: %d bytes, room for %d bytes. '
                            'Shorten it or keep the same length.' % (path, len(nb), cap))
        buf[dpos:dpos + len(nb) + 1] = nb + b'\x00'
        if cap > len(nb):
            buf[dpos + len(nb) + 1:dpos + cap + 1] = b'\x00' * (cap - len(nb))
        return
    if ptype in _RTPC_VEC_SIZE:
        try:
            vals = ast.literal_eval(t)
        except Exception:
            raise PackError('Bad vector at %s: %r' % (path, data_text))
        want = _RTPC_VEC_SIZE[ptype]
        if not isinstance(vals, (list, tuple)) or len(vals) != want:
            raise PackError('Vector at %s needs %d numbers.' % (path, want))
        struct.pack_into('<%df' % want, buf, dpos, *[float(x) for x in vals])
        return
    if ptype == 13:
        v = _rtpc_int_from_token(t, 'id')
        if v >= (1 << 63):
            v -= (1 << 64)
        struct.pack_into('<q', buf, dpos, v)
        return
    if ptype in _RTPC_ARRAY_TYPE:
        if t in ('None', ''):
            vals = []
        else:
            try:
                vals = ast.literal_eval(t)
            except Exception:
                raise PackError('Bad array at %s: %r' % (path, data_text))
            if not isinstance(vals, (list, tuple)):
                raise PackError('Bad array at %s: %r' % (path, data_text))
        old_n = struct.unpack_from('<I', buf, dpos)[0]
        if len(vals) != old_n:
            raise PackError('Array length changed at %s (%d -> %d). Only values of the '
                            'same array length can be edited.' % (path, old_n, len(vals)))
        fmt, _ = _RTPC_ARRAY_TYPE[ptype]
        for i, el in enumerate(vals):
            if ptype == 9:
                v = _rtpc_u32_from_elem(el)
                struct.pack_into('<I', buf, dpos + 4 + i * 4, v & 0xffffffff)
            elif ptype == 10:
                try:
                    struct.pack_into('<f', buf, dpos + 4 + i * 4, float(el))
                except (TypeError, ValueError, struct.error):
                    raise PackError('Bad A[f32] element at %s: %r' % (path, el))
            else:
                try:
                    v = int(el)
                except (TypeError, ValueError):
                    raise PackError('Bad A[u8] element at %s: %r' % (path, el))
                if not (0 <= v <= 255):
                    raise PackError('A[u8] element out of range at %s: %r' % (path, el))
                buf[dpos + 4 + i] = v
        return
    if ptype == 14:
        if t in ('None', ''):
            vals = []
        else:
            try:
                lst = ast.literal_eval(t)
            except Exception:
                raise PackError('Bad event list at %s: %r' % (path, data_text))
            if not isinstance(lst, (list, tuple)):
                raise PackError('Bad event list at %s: %r' % (path, data_text))
            vals = []
            for el in lst:
                v = _rtpc_int_from_token(str(el), 'ev')
                if v >= (1 << 63):
                    v -= (1 << 64)
                vals.append(v)
        old_n = struct.unpack_from('<I', buf, dpos)[0]
        if len(vals) != old_n:
            raise PackError('Event list length changed at %s (%d -> %d).' %
                            (path, old_n, len(vals)))
        for i, v in enumerate(vals):
            struct.pack_into('<q', buf, dpos + 4 + i * 8, v)
        return
    raise PackError('Cannot edit RTPC property type 0x%02x at %s.' % (ptype, path))


def rtpc_compile(raw, base_text, new_text):
    """Compile edited readable RTPC text into a copy of raw binary bytes.

    Only property values (text after '=') can change. Node/property structure
    and names must stay the same.
    """
    if not raw.startswith(b'RTPC'):
        raise PackError('Not an RTPC file.')
    bl = [l.rstrip('\r') for l in base_text.split('\n')]
    nl = [l.rstrip('\r') for l in new_text.split('\n')]
    # ignore trailing empty lines
    while bl and bl[-1].strip() == '':
        bl.pop()
    while nl and nl[-1].strip() == '':
        nl.pop()
    if len(bl) != len(nl):
        raise PackError('Structure edit is not supported: line count changed (%d -> %d). '
                        'Edit values only.' % (len(bl), len(nl)))
    buf = bytearray(raw)
    ops = []
    for ln, (b, n) in enumerate(zip(bl, nl), 1):
        if b == n:
            continue
        bm = _RTPC_PROP_RE.match(b)
        nm = _RTPC_PROP_RE.match(n)
        if not bm or not nm:
            raise PackError('Structure edit is not supported near line %d. Only property '
                            'values after "=" can be edited.' % ln)
        if bm.group(1) != nm.group(1) or bm.group(3) != nm.group(3) or bm.group(4) != nm.group(4):
            raise PackError('Property name, type or position changed near line %d. '
                            'Only the value after "=" can be edited.' % ln)
        ptype = int(bm.group(3), 16)
        dpos = int(bm.group(5), 16)
        ops.append((ptype, dpos, bm.group(6), nm.group(6), 'line %d' % ln))
    for ptype, dpos, old, new, path in ops:
        _rtpc_patch(buf, ptype, dpos, new, path)
    return bytes(buf), len(ops)


# --------------------------------------------------------------------- DDSC

class _OffsetShift:
    def __init__(self, shift):
        self.shift = shift


def _ddsc_blocks(arr, w, h):
    """Cut HxWxC uint8 array into (N,16,C) 4x4 blocks, row-major."""
    c = arr.shape[2]
    ph = (-h) % 4
    pw = (-w) % 4
    if ph or pw:
        arr = np.pad(arr, ((0, ph), (0, pw), (0, 0)), mode='edge')
    bh = (h + 3) // 4
    bw = (w + 3) // 4
    a = arr.reshape(bh, 4, bw, 4, c).transpose(0, 2, 1, 3, 4).reshape(-1, 16, c)
    return a


def _bc4_blocks(vals):
    """BC4 (single channel 8-bit) compress. vals: (N,16) uint8."""
    n = vals.shape[0]
    v = vals.astype(np.float32)
    a0 = np.ceil(v.max(axis=1)).astype(np.int32)
    a1 = np.floor(v.min(axis=1)).astype(np.int32)
    a0 = np.clip(a0, 0, 255)
    a1 = np.clip(a1, 0, 255)
    pal = np.empty((n, 8), np.float32)
    pal[:, 0] = a0
    pal[:, 1] = a1
    for k in range(2, 8):
        pal[:, k] = a0 - (a0 - a1) * (k - 1) / 7.0
    d = np.abs(v[:, :, None] - pal[:, None, :])
    idx = d.argmin(axis=2).astype(np.uint64)
    equal = (a0 == a1)
    if np.any(equal):
        idx[equal] = 0
    bits = np.zeros(n, np.uint64)
    for i in range(16):
        bits |= idx[:, i] << np.uint64(3 * i)
    out = np.empty((n, 8), np.uint8)
    out[:, 0] = a0.astype(np.uint8)
    out[:, 1] = a1.astype(np.uint8)
    lo = (bits & np.uint64(0xffffffff)).astype('<u4')
    hi = ((bits >> np.uint64(32)) & np.uint64(0xffff)).astype('<u2')
    out[:, 2:6] = lo.view(np.uint8).reshape(-1, 4)
    out[:, 6:8] = hi.view(np.uint8).reshape(-1, 2)
    return out


def _bc1_blocks(rgb):
    """BC1 (RGB 565 + 2-bit indices, 4-color mode) compress. rgb: (N,16,3) uint8."""
    n = rgb.shape[0]
    v = rgb.astype(np.int32)
    mn = v.min(axis=1)
    mx = v.max(axis=1)

    def to565(c):
        r = (c[:, 0] * 31 + 127) // 255
        g = (c[:, 1] * 63 + 127) // 255
        b = (c[:, 2] * 31 + 127) // 255
        return (r << 11) | (g << 5) | b

    c0 = to565(mx)
    c1 = to565(mn)
    swap = c0 < c1
    c0s = np.where(swap, c1, c0).astype(np.uint32)
    c1s = np.where(swap, c0, c1).astype(np.uint32)

    def expand(c):
        r = (c >> 11) & 31
        g = (c >> 5) & 63
        b = c & 31
        return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)],
                        axis=1).astype(np.float32)

    e0 = expand(c0s)
    e1 = expand(c1s)
    p0 = e0
    p1 = e1
    p2 = (2 * e0 + e1) / 3.0
    p3 = (e0 + 2 * e1) / 3.0
    pal = np.stack([p0, p1, p2, p3], axis=1)  # N,4,3
    d = ((v[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(axis=3)
    idx = d.argmin(axis=2).astype(np.uint32)
    equal = (c0s == c1s)
    if np.any(equal):
        idx[equal] = 0
    bits = np.zeros(n, np.uint32)
    for i in range(16):
        bits |= idx[:, i] << np.uint32(2 * i)
    out = np.empty((n, 8), np.uint8)
    out[:, 0:2] = c0s.astype('<u2').view(np.uint8).reshape(-1, 2)
    out[:, 2:4] = c1s.astype('<u2').view(np.uint8).reshape(-1, 2)
    out[:, 4:8] = bits.view(np.uint8).reshape(-1, 4)
    return out


def _bc2_blocks(rgba):
    rgb = rgba[:, :, :3]
    a = (rgba[:, :, 3].astype(np.uint64) >> 4)
    n = rgba.shape[0]
    bits = np.zeros(n, np.uint64)
    for i in range(16):
        bits |= a[:, i] << np.uint64(4 * i)
    alpha = bits.astype('<u8').view(np.uint8).reshape(-1, 8)
    return np.concatenate([alpha, _bc1_blocks(rgb)], axis=1)


def _bc3_blocks(rgba):
    alpha = _bc4_blocks(rgba[:, :, 3])
    color = _bc1_blocks(rgba[:, :, :3])
    return np.concatenate([alpha, color], axis=1)


def _bc5_blocks(rg):
    r = _bc4_blocks(rg[:, :, 0])
    g = _bc4_blocks(rg[:, :, 1])
    return np.concatenate([r, g], axis=1)


def _resize_bands(im, w, h):
    """Resize an image channel by channel so hidden RGB under alpha=0 is kept."""
    from PIL import Image
    if im.size == (w, h):
        return im
    rs = Image.Resampling.LANCZOS
    if im.mode == 'RGBA':
        r, g, b, a = im.split()
        return Image.merge('RGBA', [r.resize((w, h), rs), g.resize((w, h), rs),
                                    b.resize((w, h), rs), a.resize((w, h), rs)])
    return im.resize((w, h), rs)


def _encode_level(img, w, h, dxgi):
    """Encode one mip level of a PIL image to raw format bytes."""
    if dxgi in (71, 72):
        im = _resize_bands(img.convert('RGB'), w, h)
        arr = np.asarray(im, dtype=np.uint8)
        if arr.shape[0] != h or arr.shape[1] != w:
            arr = np.asarray(_resize_bands(im, w, h), dtype=np.uint8)
        return _bc1_blocks(_ddsc_blocks(arr, w, h)).tobytes()
    if dxgi in (74, 75):
        im = _resize_bands(img.convert('RGBA'), w, h)
        arr = np.asarray(im, dtype=np.uint8)
        if arr.shape[0] != h or arr.shape[1] != w:
            arr = np.asarray(_resize_bands(im, w, h), dtype=np.uint8)
        return _bc2_blocks(_ddsc_blocks(arr, w, h)).tobytes()
    if dxgi in (77, 78):
        im = _resize_bands(img.convert('RGBA'), w, h)
        arr = np.asarray(im, dtype=np.uint8)
        if arr.shape[0] != h or arr.shape[1] != w:
            arr = np.asarray(_resize_bands(im, w, h), dtype=np.uint8)
        return _bc3_blocks(_ddsc_blocks(arr, w, h)).tobytes()
    if dxgi in (80, 81):
        im = _resize_bands(img.convert('L'), w, h)
        arr = np.asarray(im, dtype=np.uint8)[:, :, None]
        if arr.shape[0] != h or arr.shape[1] != w:
            arr = np.asarray(_resize_bands(im, w, h), dtype=np.uint8)[:, :, None]
        blk = _ddsc_blocks(arr, w, h)
        return _bc4_blocks(blk[:, :, 0]).tobytes()
    if dxgi in (83, 84):
        im = _resize_bands(img.convert('RGBA'), w, h)
        arr = np.asarray(im, dtype=np.uint8)
        if arr.shape[0] != h or arr.shape[1] != w:
            arr = np.asarray(_resize_bands(im, w, h), dtype=np.uint8)
        blk = _ddsc_blocks(arr[:, :, :2].copy(), w, h)
        return _bc5_blocks(blk).tobytes()
    if dxgi in (28, 29):
        im = _resize_bands(img.convert('RGBA'), w, h)
        return np.asarray(im, dtype=np.uint8).tobytes()
    if dxgi in (87, 88):
        im = _resize_bands(img.convert('RGBA'), w, h)
        arr = np.asarray(im, dtype=np.uint8)[:, :, [2, 1, 0, 3]]
        return np.ascontiguousarray(arr).tobytes()
    if dxgi in (49, 50):
        im = _resize_bands(img.convert('RGBA'), w, h)
        arr = np.asarray(im, dtype=np.uint8)[:, :, :2]
        return np.ascontiguousarray(arr).tobytes()
    if dxgi in (61, 62):
        im = _resize_bands(img.convert('L'), w, h)
        return np.asarray(im, dtype=np.uint8).tobytes()
    if dxgi in (10, 11):
        im = _resize_bands(img.convert('RGBA'), w, h)
        arr = (np.asarray(im, dtype=np.float32) / 255.0).astype('<f2')
        return arr.tobytes()
    raise PackError('Texture format %d is not supported for recompiling. Supported '
                    'formats: BC1 (71/72), BC2 (74/75), BC3 (77/78), BC4 (80/81), '
                    'BC5 (83/84), RGBA8 (28/29/87/88), RG8 (49/50), R8 (61/62), '
                    'RGBA16F (10/11).' % dxgi)


SUPPORTED_DXGI = {71, 72, 74, 75, 77, 78, 80, 81, 83, 84, 28, 29, 87, 88, 49, 50, 61, 62, 10, 11}


def ddsc_compile(raw_ddsc, pil_image):
    """Compile an edited PIL image into a .ddsc file with the original header.

    Returns the new ddsc bytes. The image is resized to the original texture
    size and mip levels are generated for every mip stored in the original.
    """
    from deca.ff_avtx import Ddsc
    from deca.file import ArchiveFile
    d = Ddsc()
    with ArchiveFile(io.BytesIO(raw_ddsc)) as f:
        d.load_ddsc(f, save_raw_data=True)
    if d.header.flags & 0x40:
        raise PackError('Cubemap textures are not supported for recompiling.')
    if d.header.dds_header.dwDepth and d.header.dds_header.dwDepth > 1:
        raise PackError('3D (volume) textures are not supported for recompiling.')
    dxgi = d.header.dds_header_dxt10.dxgiFormat
    if dxgi not in SUPPORTED_DXGI:
        _encode_level(pil_image, 4, 4, dxgi)  # raises the detailed PackError
    stored = [m for m in d.mips_avtx if m.raw_data is not None]
    if not stored:
        raise PackError('No image data found in the original .ddsc file.')
    if pil_image is None:
        raise PackError('No image to compile.')
    full = d.header.dds_header.dwMipMapCount or 1
    if len(stored) < full:
        # The upper mips live in separate .atx files (flag 0x01). Write the
        # complete mip chain into the .ddsc and clear the ATX flag so the file
        # is self-contained.
        levels = d.mips_avtx[:full]
        need_full = True
    else:
        levels = stored
        need_full = False
    body_parts = []
    for m in levels:
        w, h = m.size_x, m.size_y
        body_parts.append(_encode_level(pil_image, w, h, dxgi))
    body = b''.join(body_parts)
    hdr_len = d.header.size_header
    hdr = bytearray(d.header_buffer[:hdr_len])
    if len(hdr) != hdr_len:
        raise PackError('Bad .ddsc header size.')
    if need_full:
        flags = struct.unpack_from('<H', hdr, 18)[0] & ~0x0001
        struct.pack_into('<H', hdr, 18, flags)
        hdr[21] = len(levels)
    struct.pack_into('<I', hdr, 36, len(body))
    return bytes(hdr) + body
