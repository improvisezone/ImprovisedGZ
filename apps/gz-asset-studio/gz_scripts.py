"""Decode Generation Zero script graphs (.graphc ADF) into readable text and JSON.

GZ scripts are GraphLib node graphs (an ADF instance "Graph" with Nodes of
values and pin connections). The game does not ship a text scripting language.
This module turns the DECA ADF dump of a .graphc into:

  * a readable listing (decode_graph): node class names, values and
    connections, in node id order;
  * an exact JSON replica (decode_graph_json): every node, value field and
    connection with both display text and raw numbers/hashes;
  * the same parse data used by the GUI.

The exact editable form is the DECA ADF dump itself (see gz_backends.DecaText
.compile_adf); editing values there compiles back to a real .graphc binary.
"""
import ast
import json
import re

NODE_MARK = '# Structure Node('
VALUE_MARK = '# Structure Value('
CONN_MARK = '# Structure Connection('

_HEX_RE = re.compile(r'\(0x([0-9a-fA-F]+)\)')


def _field_raw(text, key):
    m = re.search(r'^\s*' + re.escape(key) + r':\s*\n\s*(.+)$', text, re.M)
    if not m:
        return None
    line = m.group(1)
    idx = line.find('  #')
    return (line[:idx] if idx >= 0 else line).strip()


def _field_hash(text, key):
    m = re.search(r'^\s*' + re.escape(key) + r':\s*\n\s*(.+)$', text, re.M)
    if not m:
        return None
    hm = _HEX_RE.search(m.group(1))
    return int(hm.group(1), 16) if hm else None


def _bytes_text(b):
    try:
        s = b.decode('utf-8')
    except Exception:
        s = b.decode('latin-1', errors='replace')
    return s


def _lit_str(tok):
    if tok is None:
        return ''
    tok = tok.strip()
    if len(tok) >= 3 and tok[0] in 'bB' and tok[1] in '\'"':
        try:
            val = ast.literal_eval(tok)
            if isinstance(val, bytes):
                return _bytes_text(val)
            if isinstance(val, str):
                return val
        except Exception:
            pass
        q = tok[1]
        body = tok[2:]
        k = body.rfind(q)
        if k >= 0:
            body = body[:k]
        return body
    if len(tok) >= 2 and tok[0] in '\'"':
        try:
            val = ast.literal_eval(tok)
            if isinstance(val, str):
                return val
        except Exception:
            pass
        k = tok.rfind(tok[0])
        return tok[1:k] if k > 0 else tok[1:]
    return tok


def _lit_bytes(tok):
    """Return raw bytes for a DECA byte-literal field, or None."""
    if tok is None:
        return None
    tok = tok.strip()
    if len(tok) >= 3 and tok[0] in 'bB' and tok[1] in '\'"':
        try:
            val = ast.literal_eval(tok)
            if isinstance(val, (bytes, bytearray)):
                return bytes(val)
        except Exception:
            pass
    return None


def _block_after(text, start, open_ch='{', close_ch='}'):
    """Return the block text (inside braces) after position start, or None."""
    i = start
    n = len(text)
    while i < n and text[i] != open_ch:
        if text[i] == '\n':
            # stop if a new structure starts before the brace
            if text.startswith('# Structure', i + 1):
                return None
        i += 1
    if i >= n:
        return None
    depth = 0
    j = i
    while j < n:
        c = text[j]
        if c == open_ch:
            depth += 1
        elif c == close_ch:
            depth -= 1
            if depth == 0:
                return text[i + 1:j]
        j += 1
    return None


def _sub_blocks(text, mark):
    out = []
    pos = 0
    while True:
        k = text.find(mark, pos)
        if k < 0:
            break
        block = _block_after(text, k)
        if block is not None:
            out.append(block)
        nxt = text.find('# Structure', k + 1)
        pos = nxt if nxt > 0 else len(text)
    return out


def _fmt_number(tok, is_float=False):
    if tok is None:
        return '0'
    try:
        v = float(tok) if is_float or '.' in tok or 'e' in tok.lower() else int(tok)
        if isinstance(v, float):
            if v.is_integer():
                return str(int(v))
            return format(v, '.6g')
        return str(v)
    except Exception:
        return tok


def _fmt_hex_bytes(raw):
    hx = raw[:48].hex()
    more = '...' if len(raw) > 48 else ''
    return 'bytes[{}] {}{}'.format(len(raw), hx, more)


def _quote(s):
    out = []
    for ch in s:
        if ch == '\\':
            out.append('\\\\')
        elif ch == '"':
            out.append('\\"')
        elif ch == '\n':
            out.append('\\n')
        elif ch == '\r':
            out.append('\\r')
        elif ch == '\t':
            out.append('\\t')
        elif ord(ch) < 32 or ord(ch) > 126:
            out.append('\\x{:02x}'.format(ord(ch)))
        else:
            out.append(ch)
    return '"' + ''.join(out) + '"'


def _parse_hex_or_int(text):
    if text is None:
        return None
    t = str(text).strip()
    m = re.search(r'\(([^()]*)\)\s*$', t)
    inner = m.group(1).strip() if m else t
    try:
        return int(inner, 0)
    except Exception:
        return None


def _parse_value_exact(vb):
    """Parse one Value structure block into exact fields."""
    name_raw = _field_raw(vb, 'NameHash')
    type_raw = _field_raw(vb, 'TypeHash')
    data_int_raw = _field_raw(vb, 'DataInt')
    data_float_raw = _field_raw(vb, 'DataFloat')
    data_str_raw = _field_raw(vb, 'DataString')
    data_hash_raw = _field_raw(vb, 'DataStringHash')
    name = _lit_str(name_raw)
    vtype = _lit_str(type_raw).upper()
    data_string_bytes = _lit_bytes(data_str_raw)
    data_string = _lit_str(data_str_raw) if data_str_raw is not None else ''
    if data_string_bytes is None:
        data_string_bytes = data_string.encode('latin-1', errors='replace')

    vec = None
    vm = re.search(r'DataVector3f:\s*\n[^\n]*\[(?:\s*\n)?((?:\s*[^\n]*\n)*?)\s*\]', vb)
    if vm:
        vals = []
        for ln in vm.group(1).splitlines():
            ln = ln.strip()
            if not ln or ln.startswith('#'):
                continue
            vals.append(ln)
        vec = vals if vals else None

    string_hash_name = ''
    string_hash_value = None
    if data_hash_raw is not None:
        hm = _HEX_RE.search(data_hash_raw)
        if hm:
            string_hash_value = int(hm.group(1), 16)
        if data_hash_raw.startswith('DB:"'):
            k = data_hash_raw.rfind('"')
            inner = data_hash_raw[4:k] if k > 4 else ''
            string_hash_name = inner
        elif 'None' in data_hash_raw:
            string_hash_name = ''
        else:
            string_hash_name = _lit_str(data_hash_raw)

    is_bytecode = (vtype in ('BYTE', 'BYTECODE', 'BYTES', 'RAW'))

    def _int_val(raw):
        if raw is None:
            return None
        try:
            return int(raw, 0)
        except Exception:
            try:
                return int(float(raw))
            except Exception:
                return None

    def _float_val(raw):
        if raw is None:
            return None
        try:
            return float(raw)
        except Exception:
            return None

    return {
        'name': name,
        'name_hash': _parse_hex_or_int(name_raw),
        'type': vtype,
        'type_hash': _parse_hex_or_int(type_raw),
        'data_int': _int_val(data_int_raw),
        'data_float': _float_val(data_float_raw),
        'data_string': data_string,
        'data_string_bytes': data_string_bytes,
        'data_stringhash': string_hash_name,
        'data_stringhash_value': string_hash_value,
        'data_vector3f': [_float_val(x) for x in vec] if vec else None,
        'bytecode_hex': data_string_bytes.hex() if is_bytecode else None,
    }


def _display_value(v):
    vtype = v['type']
    data_int = v['data_int']
    data_float = v['data_float']
    s = v['data_string']
    if vtype == 'BOOL':
        disp = 'true' if (data_int or 0) != 0 else 'false'
    elif vtype in ('INT', 'UINT', 'ENUM'):
        if vtype == 'ENUM' and s:
            disp = _quote(s)
        else:
            disp = _fmt_number(str(data_int) if data_int is not None else '0')
    elif vtype == 'FLOAT':
        f = data_float if data_float is not None else (float(data_int) if data_int is not None else None)
        disp = _fmt_number(str(f) if f is not None else '0', True)
    elif vtype == 'STRING':
        disp = _quote(s)
    elif vtype == 'STRINGHASH':
        if v['data_stringhash']:
            disp = _quote(v['data_stringhash'])
        elif v['data_stringhash_value'] is not None and v['data_stringhash_value'] != 0xdeadbeef:
            disp = '0x{:08x}'.format(v['data_stringhash_value'])
        else:
            disp = 'None'
    elif 'VECTOR' in vtype or 'FLOAT3' in vtype:
        vals = v['data_vector3f'] or [0.0, 0.0, 0.0]
        disp = '[' + ', '.join(_fmt_number(str(x), True) for x in vals) + ']'
    elif 'BYTE' in vtype or vtype in ('BYTECODE', 'RAW'):
        raw = v['data_string_bytes'] or b''
        disp = _fmt_hex_bytes(raw)
    else:
        if s:
            disp = _quote(s)
        else:
            disp = _fmt_number(str(data_int) if data_int is not None else '0')
    return disp


def _parse_value(vb):
    v = _parse_value_exact(vb)
    return v['name'], v['type'], _display_value(v)


def _parse_node(nb):
    node = {'class': '', 'class_hash': None, 'id': None, 'variable': False,
            'values': [], 'values_exact': [], 'connections': [], 'connections_exact': []}
    ch = _field_raw(nb, 'ClassHash')
    node['class'] = _lit_str(ch) if ch is not None else ''
    node['class_hash'] = _parse_hex_or_int(ch)
    eid = _field_raw(nb, 'EditorId')
    try:
        node['id'] = int(eid) if eid is not None else None
    except Exception:
        node['id'] = None
    iv = _field_raw(nb, 'IsVariable')
    try:
        node['variable'] = iv is not None and int(iv) != 0
    except Exception:
        node['variable'] = False
    for vb in _sub_blocks(nb, VALUE_MARK):
        ev = _parse_value_exact(vb)
        node['values_exact'].append(ev)
        node['values'].append((ev['name'], ev['type'], _display_value(ev)))
    for cb in _sub_blocks(nb, CONN_MARK):
        sraw = _field_raw(cb, 'StartPinHash')
        eraw = _field_raw(cb, 'EndPinHash')
        end_node = _field_raw(cb, 'EndNodeId')
        start = _lit_str(sraw)
        end = _lit_str(eraw)
        try:
            end_id = int(end_node) if end_node is not None else None
        except Exception:
            end_id = None
        conn = {
            'from_pin': start,
            'from_pin_hash': _parse_hex_or_int(sraw),
            'to_node_id': end_id,
            'to_pin': end,
            'to_pin_hash': _parse_hex_or_int(eraw),
        }
        node['connections_exact'].append(conn)
        node['connections'].append((start, end_id, end))
    return node


def parse_graph(adf_text):
    """Parse a DECA ADF text dump of a .graphc file. Returns dict(version, nodes)."""
    m = re.search(r'GraphLib\s+([0-9][0-9A-Za-z.\-]*)', adf_text)
    version = m.group(1) if m else ''
    nodes = []
    pos = 0
    while True:
        k = adf_text.find(NODE_MARK, pos)
        if k < 0:
            break
        nb = _block_after(adf_text, k)
        if nb is not None:
            nodes.append(_parse_node(nb))
        nxt = adf_text.find('# Structure', k + 1)
        pos = nxt if nxt > 0 else len(adf_text)
    return {'version': version, 'nodes': nodes}


def _ordered_nodes(nodes):
    return sorted(nodes, key=lambda n: (n['id'] if n['id'] is not None else 1 << 30))


def decode_graph(adf_text, rel_path=''):
    """Turn a graph into a readable listing (text)."""
    g = parse_graph(adf_text)
    nodes = g['nodes']
    by_id = {}
    for n in nodes:
        if n['id'] is not None:
            by_id[n['id']] = n
    n_conn = sum(len(n['connections']) for n in nodes)
    counts = {}
    for n in nodes:
        counts[n['class']] = counts.get(n['class'], 0) + 1
    lines = []
    if rel_path:
        lines.append('# Script: ' + rel_path.replace('\\', '/'))
    ver = ('GraphLib ' + g['version']) if g['version'] else 'GraphLib'
    lines.append('# {} graph: {} nodes, {} connections'.format(ver, len(nodes), n_conn))
    if counts:
        lines.append('# Node types: ' + ', '.join('{} x{}'.format(k or '?', counts[k]) for k in sorted(counts)))
    events = sorted(n['values'][0][2] for n in nodes if n['class'] == 'ONEVENT' and n['values'])
    variables = sorted(v[2] for n in nodes if n['variable'] for v in n['values']
                       if v[0] == 'NAME' and v[1] == 'STRING')
    if events:
        lines.append('# Events: ' + ', '.join(events))
    if variables:
        lines.append('# Variables: ' + ', '.join(variables))
    lines.append('# Readable decode of the game node graph (not original source code).')
    lines.append('# Exact editable replica: use the ADF dump (or the .json replica).')
    lines.append('')
    for n in _ordered_nodes(nodes):
        nid = n['id'] if n['id'] is not None else '?'
        head = '[node {}] {}{}'.format(nid, n['class'] or 'UNKNOWN', '  (variable)' if n['variable'] else '')
        lines.append(head)
        for name, vtype, disp in n['values']:
            lines.append('    {} = {}'.format(name or 'VALUE', disp))
        for start, end_id, end_pin in n['connections']:
            tdesc = ''
            if end_id is not None and 0 <= end_id < len(nodes):
                target = nodes[end_id]
                tdesc = '{}:{}'.format(target['id'], target['class'])
            else:
                target = None
                tdesc = str(end_id)
            lines.append('    {} -> node {}.{}'.format(start or '?', tdesc, end_pin or '?'))
        lines.append('')
    return '\n'.join(lines).rstrip() + '\n'


def graph_to_json_obj(adf_text, rel_path=''):
    """Return an exact structured replica of the graph as JSON-ready data."""
    g = parse_graph(adf_text)
    nodes = _ordered_nodes(g['nodes'])
    by_id = {n['id']: n for n in nodes if n['id'] is not None}
    out_nodes = []
    for n in nodes:
        vals = []
        for ev in n['values_exact']:
            disp = _display_value(ev)
            item = {
                'name': ev['name'],
                'name_hash': ev['name_hash'],
                'type': ev['type'],
                'type_hash': ev['type_hash'],
                'data_int': ev['data_int'],
                'data_float': ev['data_float'],
                'data_string': ev['data_string'],
                'data_stringhash': ev['data_stringhash'],
                'data_stringhash_value': ev['data_stringhash_value'],
                'data_vector3f': ev['data_vector3f'],
                'display': disp,
            }
            if ev['bytecode_hex'] is not None:
                item['bytecode_hex'] = ev['bytecode_hex']
            vals.append(item)
        conns = []
        for c in n['connections_exact']:
            end_id = c['to_node_id']
            tgt = g['nodes'][end_id] if (end_id is not None and 0 <= end_id < len(g['nodes'])) else None
            item = dict(c)
            item['to_node_index'] = end_id
            item['to_node_class'] = tgt['class'] if tgt else None
            item['to_node_editor_id'] = tgt['id'] if tgt else None
            conns.append(item)
        out_nodes.append({
            'id': n['id'],
            'class': n['class'],
            'class_hash': n['class_hash'],
            'is_variable': n['variable'],
            'values': vals,
            'connections': conns,
        })
    return {
        'format': 'Generation Zero GraphLib ADF graph',
        'graphlib_version': g['version'],
        'source': (rel_path or '').replace('\\', '/'),
        'node_count': len(nodes),
        'connection_count': sum(len(n['connections']) for n in nodes),
        'nodes': out_nodes,
    }


def decode_graph_json(adf_text, rel_path=''):
    """Return the exact JSON replica text for a .graphc DECA dump."""
    return json.dumps(graph_to_json_obj(adf_text, rel_path), indent=2, ensure_ascii=False) + '\n'


if __name__ == '__main__':
    import os
    import sys
    if len(sys.argv) >= 2 and os.path.isfile(sys.argv[1]) and not sys.argv[1].lower().endswith('.graphc'):
        with open(sys.argv[1], 'r', encoding='utf-8', errors='replace') as f:
            text = f.read()
        rel = sys.argv[2] if len(sys.argv) > 2 else ''
        if '--json' in sys.argv:
            sys.stdout.write(decode_graph_json(text, rel))
        else:
            sys.stdout.write(decode_graph(text, rel))
    else:
        app = os.path.dirname(os.path.abspath(__file__))
        if app not in sys.path:
            sys.path.insert(0, app)
        import gz_asset_studio as G
        import gz_backends as B
        root = G.default_root()
        work = B.find_deca_work(root, G.app_dir())
        dt = B.DecaText(G.resource_dir(), work)
        dt._ensure()
        rel = sys.argv[1].replace('\\', '/') if len(sys.argv) > 1 else 'graphs/enemy_set_faction.graphc'
        text = dt.dump(rel, 'adf')
        if '--json' in sys.argv:
            sys.stdout.write(decode_graph_json(text, rel))
        else:
            sys.stdout.write(decode_graph(text, rel))
