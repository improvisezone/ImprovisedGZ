"""Decoders used by ImprovisedGZ Studio.

- DecaText: readable text dumps for ADF / ADFB and RTPC game files, using the
  vendored DECA package and the existing DECA project database.
- Apex: converts .modelc and .ban files to GLTF with the ApexPredator tool.
- Blender: renders a skeleton animation to an animated GIF preview.
"""
import base64
import hashlib
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading

# ---------------------------------------------------------------- discovery


def _walk_up(start, max_depth=8):
    here = os.path.abspath(start)
    for _ in range(max_depth):
        yield here
        parent = os.path.dirname(here)
        if parent == here:
            break
        here = parent


def find_deca_work(root_dir=None, app_dir=None):
    """Find <ModDev>/cache/deca-work/gz (has project.json and db/core.db)."""
    starts = [p for p in (root_dir, app_dir) if p]
    for start in starts:
        for here in _walk_up(start):
            cand = os.path.join(here, 'cache', 'deca-work', 'gz')
            if os.path.isfile(os.path.join(cand, 'project.json')) and \
                    os.path.isfile(os.path.join(cand, 'db', 'core.db')):
                return cand
    return None


def find_game_root(root_dir=None, app_dir=None, deca_work=None):
    """Find the game archives directory (contains initial/, supplemental/, optional/)."""
    if deca_work:
        try:
            with open(os.path.join(deca_work, 'project.json'), 'r', encoding='utf-8') as f:
                game_dir = json.load(f).get('game_dir')
            if game_dir:
                cand = os.path.join(game_dir, 'archives_win64')
                if os.path.isdir(cand):
                    return cand
        except Exception:
            pass
    for start in (root_dir, app_dir):
        if not start:
            continue
        for here in _walk_up(start):
            cand = os.path.join(here, 'archives_win64')
            if os.path.isdir(cand):
                return cand
    return None


def find_apexpredator(app_dir=None, root_dir=None):
    """Find ApexPredator.exe with its modules, hashes.db and game_root."""
    if getattr(sys, 'frozen', False):
        bundle = getattr(sys, '_MEIPASS', None) or app_dir
        if bundle:
            cand = os.path.join(bundle, 'apexpredator', 'ApexPredator.exe')
            if os.path.isfile(cand):
                return os.path.dirname(cand)
    for start in (app_dir, root_dir):
        if not start:
            continue
        for here in _walk_up(start):
            cand = os.path.join(here, 'tools', 'apexpredator', 'ApexPredator.exe')
            if os.path.isfile(cand):
                return os.path.dirname(cand)
    if app_dir:
        cand = os.path.join(app_dir, 'apexpredator', 'ApexPredator.exe')
        if os.path.isfile(cand):
            return os.path.dirname(cand)
    return None


def cache_dir():
    d = os.path.join(tempfile.gettempdir(), 'gz_asset_studio_cache')
    os.makedirs(d, exist_ok=True)
    return d


def rel_vpath(path, root_dir):
    """Convert a file path under the unpacked root to a DECA/Apex relative path."""
    try:
        rel = os.path.relpath(path, root_dir)
    except ValueError:
        return None
    if rel.startswith('..'):
        return None
    return rel.replace('\\', '/')


# ---------------------------------------------------------------- DECA text dumps

_deca_lock = threading.Lock()


class DecaText:
    """Lazy DECA VFS wrapper that dumps ADF and RTPC files to readable text."""

    def __init__(self, vendor_dir, work_dir):
        self.vendor_dir = vendor_dir
        self.work_dir = work_dir
        self.vfs = None
        self.adf_db = None

    def _ensure(self):
        if self.vfs is not None:
            return
        vendor = self.vendor_dir
        if vendor not in sys.path:
            sys.path.insert(0, vendor)
        import deca.game_info as game_info
        cands = [
            os.path.join(os.path.dirname(os.path.abspath(vendor)), 'resources', 'deca', 'gameinfo'),
            os.path.join(vendor, 'resources', 'deca', 'gameinfo'),
            os.path.join(getattr(sys, '_MEIPASS', ''), 'resources', 'deca', 'gameinfo'),
        ]
        for c in cands:
            if os.path.isdir(c):
                game_info.game_info_prefixes = [c]
                break
        from deca.db_processor import VfsProcessor
        from deca.util import Logger
        from deca.ff_adf import AdfDatabase
        wd = self.work_dir
        if not wd.endswith(os.sep):
            wd += os.sep
        vfs = VfsProcessor(os.path.join(wd, 'project.json'), wd, Logger(wd))
        self._patch_symlinks(vfs)
        self.vfs = vfs
        self.adf_db = AdfDatabase(vfs)
        self.exe_types_added = 0
        self.recovered_types_added = 0
        # The DECA database marks many ADFB types (for example StatusAttributes
        # for *.sattribsc) as missing. Their typedefs are embedded in the game exe;
        # the last 15 have no stored metadata and are reconstructed in gz_decompile.
        # Merge all of them so every ADFB sub-instance decodes with its real type.
        import gz_decompile as _DC
        try:
            exe_node = vfs.node_where_uid(1)
            exe_path = getattr(exe_node, 'p_path', None)
            if isinstance(exe_path, bytes):
                exe_path = exe_path.decode('utf-8', 'replace')
            if exe_path and os.path.isfile(exe_path):
                for k, td in _DC.exe_adf_types(exe_path).items():
                    if k not in self.adf_db.type_map_def:
                        self.adf_db.type_map_def[k] = td
                        self.exe_types_added += 1
        except Exception:
            pass
        try:
            for k, td in _DC.recovered_adf_types().items():
                if k not in self.adf_db.type_map_def:
                    self.adf_db.type_map_def[k] = td
                    self.recovered_types_added += 1
        except Exception:
            pass

    @staticmethod
    def _patch_symlinks(vfs):
        orig_match = vfs.nodes_where_match

        def match(*args, **kwargs):
            nodes = orig_match(*args, **kwargs)
            if kwargs.get('output') is not None or not nodes:
                return nodes
            if kwargs.get('v_path') is not None and all(
                    n.file_type == 'symlink' or n.offset is None for n in nodes):
                vh = nodes[0].v_hash
                real = vfs.db_query_all(
                    "SELECT node_id FROM core_nodes WHERE v_hash == (?) AND file_type != 'symlink' "
                    "AND parent_offset IS NOT NULL LIMIT 1", [vh])
                if real:
                    return [vfs.node_where_uid(real[0][0])]
            good = [n for n in nodes if n.file_type != 'symlink' and n.offset is not None]
            return good if good else nodes

        vfs.nodes_where_match = match

    def _node(self, rel):
        nodes = self.vfs.nodes_where_match(v_path=rel)
        return nodes[0] if nodes else None

    def node_file_type(self, rel):
        """Return the DECA database file_type of rel, or None."""
        with _deca_lock:
            self._ensure()
            node = self._node(rel)
            return node.file_type if node is not None else None

    def node_kind(self, rel):
        """Return 'adf' or 'rtpc' from the DECA database type of rel, or None."""
        ft = self.node_file_type(rel)
        if ft == 'rtpc':
            return 'rtpc'
        if ft in ('adf', 'adf0', 'adf5', 'adfb'):
            return 'adf'
        return None

    def dump_auto(self, rel):
        """Dump rel with the decoder that matches its DECA database type."""
        kind = self.node_kind(rel)
        if kind is None:
            raise ValueError('Not an ADF or RTPC database entry: ' + rel)
        return self.dump(rel, kind)

    def dump(self, rel, kind):
        """Return readable text for rel (forward-slash relative path).

        kind: 'adf' (ADF/ADFB family: .adf, .modelc, .graphc, tunec, ...)
              'rtpc' (RTPC family: .rtpc, .epe, .blo, .afsmb, .asb)
        """
        with _deca_lock:
            self._ensure()
            node = self._node(rel)
            if node is None:
                raise KeyError('Not in DECA database: ' + rel)
            if kind == 'adf':
                adf = self.adf_db.read_node(self.vfs, node)
                if adf is None:
                    raise ValueError('DECA could not parse ADF: ' + rel)
                return adf.dump_to_string(self.vfs)
            from deca.ff_rtpc import RtpcVisitorDumpToString
            with self.vfs.file_obj_from(node) as f:
                buffer = f.read(node.size_u)
            dump = RtpcVisitorDumpToString(self.vfs)
            dump.visit(buffer)
            return dump.result()

    def _node_and_raw(self, rel):
        node = self._node(rel)
        if node is None:
            raise KeyError('Not in DECA database: ' + rel)
        with self.vfs.file_obj_from(node) as f:
            raw = f.read()
        return node, raw

    def compile_adf(self, rel, new_text):
        """Compile edited readable ADF text back to binary bytes.

        Returns (bytes, changed_value_count). Raises gz_pack.PackError when the
        text cannot be compiled (for example structure edits).
        """
        import gz_pack
        from deca.ff_types import FTYPE_ADF, FTYPE_ADF0, FTYPE_ADF5, FTYPE_ADF_BARE
        with _deca_lock:
            self._ensure()
            node, raw = self._node_and_raw(rel)
            adf = self.adf_db.read_node(self.vfs, node)
            if adf is None:
                raise gz_pack.PackError('DECA could not parse ADF: ' + rel)
            base = adf.dump_to_string(self.vfs)
            if node.file_type == FTYPE_ADF:
                shift = 0
            elif node.file_type == FTYPE_ADF_BARE:
                raise gz_pack.PackError('ADF bare sub-instances (.bin, .sattribsc, *.tunec stored inside '
                                        'global.gdc) are read-only here; their bytes live inside '
                                        'the parent global data container, not in a standalone file.')
            elif node.file_type == FTYPE_ADF5:
                shift = 5
            elif node.file_type == FTYPE_ADF0:
                shift = 8
            else:
                raise gz_pack.PackError('This ADF variant (%s) is not supported for '
                                        'recompiling yet. Edit values in normal .adf / '
                                        '.modelc / .graphc / .tunec files instead.' % node.file_type)
            return gz_pack.adf_compile(raw, shift, adf, base, new_text)

    def compile_rtpc(self, rel, new_text):
        """Compile edited readable RTPC text back to binary bytes."""
        import gz_pack
        from deca.ff_rtpc import RtpcVisitorDumpToString
        with _deca_lock:
            self._ensure()
            node, raw = self._node_and_raw(rel)
            dump = RtpcVisitorDumpToString(self.vfs)
            dump.visit(raw)
            base = dump.result()
            return gz_pack.rtpc_compile(raw, base, new_text)


def tag0_summary(path):
    """Readable summary for TAG0 files (Havok tagfiles: .bsk, .pfs, .pfxc, ...)."""
    with open(path, 'rb') as f:
        data = f.read(4 * 1024 * 1024)
    lines = []
    size = os.path.getsize(path)
    lines.append('TAG0 (Havok tagfile)')
    lines.append('file: {}'.format(os.path.basename(path)))
    lines.append('size: {} bytes'.format(size))
    m = re.search(rb'SDKV(\d{8})', data)
    if m:
        v = m.group(1).decode()
        lines.append('havok SDK version: {}.{}'.format(v[:4], v[4:]))
    lines.append('magic: {}'.format(data[:8].hex()))
    m2 = re.search(rb'Animation\x00(hka\w+)', data)
    if m2:
        lines.append('class: {}'.format(m2.group(1).decode()))
    names = []
    for tok in re.findall(rb'[A-Za-z_][A-Za-z0-9_./\\-]{3,}', data):
        try:
            s = tok.decode('ascii')
        except UnicodeDecodeError:
            continue
        if s not in names:
            names.append(s)
        if len(names) >= 400:
            break
    lines.append('')
    lines.append('-------- printable names and strings')
    lines.extend(names)
    return '\n'.join(lines) + '\n'


# ---------------------------------------------------------------- ApexPredator


class Apex:
    """Runs ApexPredator to convert .modelc and .ban assets to GLTF."""

    def __init__(self, tool_dir, game_root):
        self.tool_dir = tool_dir
        self.exe = os.path.join(tool_dir, 'ApexPredator.exe') if tool_dir else None
        self.db = os.path.join(tool_dir, 'hashes.db') if tool_dir else None
        self.game_root = game_root

    @property
    def ok(self):
        return bool(self.exe and os.path.isfile(self.exe) and self.db and
                    os.path.isfile(self.db) and self.game_root and os.path.isdir(self.game_root))

    def _run(self, args, timeout=240):
        cmd = [self.exe] + args
        r = subprocess.run(cmd, capture_output=True, text=True, errors='replace', timeout=timeout)
        return r

    def export_model(self, rel_modelc, out_dir):
        """Convert one .modelc (relative path) to GLTF; return the gltf path."""
        if not self.ok:
            raise RuntimeError('ApexPredator or game archives not found')
        os.makedirs(out_dir, exist_ok=True)
        r = self._run(['extract', self.game_root, rel_modelc, '-o', out_dir,
                       '-d', self.db, '--module', 'generation-zero'])
        base = rel_modelc[:rel_modelc.rfind('.')] if '.' in rel_modelc else rel_modelc
        out = os.path.join(out_dir, base.replace('/', os.sep) + '.gltf')
        if os.path.isfile(out):
            return out
        msg = (r.stderr or r.stdout or '').strip()
        raise RuntimeError('ApexPredator model export failed: ' + msg[-300:])

    def export_anim(self, rel_skeleton, rel_anim, out_dir):
        """Convert one .ban (relative path) with a skeleton .bsk to GLTF; return gltf path."""
        if not self.ok:
            raise RuntimeError('ApexPredator or game archives not found')
        os.makedirs(out_dir, exist_ok=True)
        r = self._run(['extract-anims', self.game_root, rel_skeleton, rel_anim, '-o', out_dir,
                       '-d', self.db, '--module', 'generation-zero'])
        base = rel_anim[:rel_anim.rfind('.')] if '.' in rel_anim else rel_anim
        out = os.path.join(out_dir, base.replace('/', os.sep) + '.gltf')
        if os.path.isfile(out):
            return out
        msg = (r.stderr or r.stdout or '').strip()
        raise RuntimeError('ApexPredator animation export failed: ' + msg[-300:])


def gltf_to_glb(src, dst):
    """Convert one .gltf to a self-contained .glb (geometry and textures embedded).

    Handles buffers stored as base64 data URIs (the ApexPredator output) and
    images stored in bufferViews or as data URIs. Raises ValueError on external
    buffer files. Returns dst.
    """
    with open(src, 'r', encoding='utf-8') as f:
        g = json.load(f)
    blob = bytearray()
    remap = {}
    for i, buf in enumerate(g.get('buffers', [])):
        uri = buf.get('uri', '')
        if not uri.startswith('data:'):
            raise ValueError('buffer %d is an external file: %r' % (i, uri[:80]))
        head, data = uri.split(',', 1)
        raw = base64.b64decode(data) if ';base64' in head else data.encode('utf-8')
        while len(blob) % 4:
            blob.append(0)
        remap[i] = len(blob)
        blob.extend(raw)
    for view in g.get('bufferViews', []):
        b = view.get('buffer', 0)
        view['byteOffset'] = view.get('byteOffset', 0) + remap[b]
        view['buffer'] = 0
    for img in g.get('images', []):
        uri = img.get('uri', '')
        if uri.startswith('data:'):
            head, data = uri.split(',', 1)
            raw = base64.b64decode(data) if ';base64' in head else data.encode('utf-8')
            while len(blob) % 4:
                blob.append(0)
            off = len(blob)
            blob.extend(raw)
            g.setdefault('bufferViews', []).append(
                {'buffer': 0, 'byteOffset': off, 'byteLength': len(raw)})
            img.pop('uri', None)
            img['bufferView'] = len(g['bufferViews']) - 1
    while len(blob) % 4:
        blob.append(0)
    g['buffers'] = [{'byteLength': len(blob)}]
    js = json.dumps(g, separators=(',', ':')).encode('utf-8')
    while len(js) % 4:
        js += b' '
    total = 12 + 8 + len(js) + 8 + len(blob)
    with open(dst, 'wb') as f:
        f.write(struct.pack('<4sII', b'glTF', 2, total))
        f.write(struct.pack('<I4s', len(js), b'JSON'))
        f.write(js)
        f.write(struct.pack('<I4s', len(blob), b'BIN\x00'))
        f.write(blob)
    return dst


def gltf_info(gltf_path):
    """Read animation, skin and mesh counts from a GLTF file."""
    with open(gltf_path, 'r', encoding='utf-8', errors='replace') as f:
        g = json.load(f)
    info = {
        'nodes': len(g.get('nodes', [])),
        'meshes': len(g.get('meshes', [])),
        'skins': len(g.get('skins', [])),
        'animations': [],
    }
    for a in g.get('animations', []):
        duration = 0.0
        frames = 0
        for s in a.get('samplers', []):
            acc = g.get('accessors', [])[s['input']]
            if 'max' in acc:
                duration = max(duration, float(acc['max'][0]))
            frames = max(frames, int(acc.get('count', 0)))
        info['animations'].append({'name': a.get('name', ''), 'channels': len(a.get('channels', [])),
                                   'duration': duration, 'frames': frames})
    return info


# ---------------------------------------------------------------- Blender animation preview

BLENDER_ANIM_SCRIPT = r'''import math, os, sys
import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index('--') + 1:]
gltf_path, out_dir, n_frames = argv[0], argv[1], int(argv[2])

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=gltf_path)

arm = next((o for o in bpy.context.scene.objects if o.type == 'ARMATURE'), None)
if arm is None:
    raise SystemExit('no armature in animation')
if arm.animation_data is None:
    arm.animation_data_create()
act = arm.animation_data.action
if act is None and bpy.data.actions:
    act = bpy.data.actions[0]
    arm.animation_data.action = act
if act is None:
    raise SystemExit('no action in animation')

f0, f1 = act.frame_range
if f1 - f0 < 0.5:
    f1 = f0 + 1.0

for o in bpy.context.scene.objects:
    if o.type == 'MESH':
        o.hide_render = True

scene = bpy.context.scene
scene.render.fps = 24

def sample(frame):
    scene.frame_set(int(round(frame)))
    bpy.context.view_layer.update()
    aw = arm.matrix_world
    segs = []
    for pb in arm.pose.bones:
        h = aw @ pb.head
        t = aw @ pb.tail
        if (t - h).length > 1e-5:
            segs.append((h.copy(), t.copy()))
    return segs

frames = [f0 + (f1 - f0) * i / max(1, n_frames - 1) for i in range(n_frames)]
samples = [sample(f) for f in frames]

mn = Vector((1e9, 1e9, 1e9))
mx = Vector((-1e9, -1e9, -1e9))
for segs in samples:
    for h, t in segs:
        for p in (h, t):
            for i in range(3):
                mn[i] = min(mn[i], p[i])
                mx[i] = max(mx[i], p[i])
center = (mn + mx) / 2
size = max((mx - mn).length, 1e-3)
radius = size * 0.004

cam_data = bpy.data.cameras.new('cam')
cam = bpy.data.objects.new('cam', cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
cam.location = center + Vector((1.0, -1.3, 0.35)).normalized() * size * 1.5
cam.rotation_euler = (center - cam.location).normalized().to_track_quat('-Z', 'Y').to_euler()
cam_data.clip_start = size * 0.01
cam_data.clip_end = size * 20

world = bpy.data.worlds.new('w')
world.use_nodes = True
world.node_tree.nodes['Background'].inputs[0].default_value = (0.05, 0.06, 0.08, 1)
scene.world = world
scene.render.engine = 'BLENDER_WORKBENCH'
scene.display.shading.light = 'STUDIO'
scene.display.shading.color_type = 'SINGLE'
scene.display.shading.single_color = (1.0, 0.62, 0.22)
scene.render.resolution_x = 420
scene.render.resolution_y = 420
scene.render.image_settings.file_format = 'PNG'

def build_sticks(segs):
    verts = []
    faces = []
    for h, t in segs:
        d = t - h
        L = d.length
        if L < 1e-6:
            continue
        dirn = d / L
        up = Vector((0, 0, 1)) if abs(dirn.z) < 0.9 else Vector((1, 0, 0))
        u = dirn.cross(up).normalized() * radius
        v = dirn.cross(u).normalized() * radius
        mid = h + d * 0.25
        base = len(verts)
        verts += [h, t, mid + u, mid + v, mid - u, mid - v]
        for k in range(4):
            a1 = base + 2 + k
            a2 = base + 2 + (k + 1) % 4
            faces.append((base, a1, a2))
            faces.append((base + 1, a2, a1))
    me = bpy.data.meshes.new('sticks')
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new('sticks', me)
    scene.collection.objects.link(ob)
    return ob

prev = None
for i, segs in enumerate(samples):
    if prev is not None:
        bpy.data.objects.remove(prev, do_unlink=True)
    prev = build_sticks(segs)
    scene.frame_set(int(round(frames[i])))
    scene.render.filepath = os.path.join(out_dir, 'frame_{:03d}.png'.format(i))
    bpy.ops.render.render(write_still=True)

print('ANIM_RENDER_DONE', len(samples))
'''


def render_animation_gif(blender, gltf_path, out_gif, n_frames=12, log=None):
    """Render skeleton animation frames with Blender and join them into a GIF."""
    from PIL import Image
    tmp = tempfile.mkdtemp(prefix='gz_anim_', dir=cache_dir())
    script = os.path.join(tmp, 'render_anim.py')
    with open(script, 'w', encoding='utf-8') as f:
        f.write(BLENDER_ANIM_SCRIPT)
    try:
        r = subprocess.run([blender, '-b', '--factory-startup', '-P', script, '--',
                            gltf_path, tmp, str(n_frames)],
                           capture_output=True, text=True, errors='replace', timeout=420)
        frames = sorted(f for f in os.listdir(tmp) if f.startswith('frame_') and f.endswith('.png'))
        if not frames:
            raise RuntimeError((r.stderr or r.stdout or 'Blender animation render failed')[-300:])
        imgs = []
        for fn in frames:
            im = Image.open(os.path.join(tmp, fn)).convert('RGB')
            im.thumbnail((420, 420))
            imgs.append(im.quantize(colors=128))
        duration = 1200 // max(1, len(imgs))
        imgs[0].save(out_gif, save_all=True, append_images=imgs[1:], duration=duration, loop=0)
        return out_gif
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def sha_key(*parts):
    return hashlib.sha1('|'.join(str(p) for p in parts).encode('utf-8', 'replace')).hexdigest()[:16]


# ---------------------------------------------------------------- audio

def _winget_find(package_key, exe_name):
    local = os.environ.get('LOCALAPPDATA', '')
    pkg = os.path.join(local, 'Microsoft', 'WinGet', 'Packages')
    if os.path.isdir(pkg):
        try:
            for n in os.listdir(pkg):
                if package_key in n.lower():
                    base = os.path.join(pkg, n)
                    for dp, dn, fn in os.walk(base):
                        for f in fn:
                            if f.lower() == exe_name.lower():
                                return os.path.join(dp, f)
        except OSError:
            pass
    return None


def find_vgmstream():
    for name in ('vgmstream-cli.exe', 'vgmstream-cli'):
        p = shutil.which(name)
        if p:
            return p
    p = _winget_find('vgmstream', 'vgmstream-cli.exe')
    if p:
        return p
    for c in (r'C:\Program Files\vgmstream\vgmstream-cli.exe', r'C:\vgmstream\vgmstream-cli.exe'):
        if os.path.isfile(c):
            return c
    return None


def find_ffmpeg():
    p = shutil.which('ffmpeg.exe') or shutil.which('ffmpeg')
    if p:
        return p
    p = _winget_find('ffmpeg', 'ffmpeg.exe')
    if p:
        return p
    return None


def decode_audio(path, out_dir=None):
    """Decode a game sound file to a WAV file. Returns (wav_path, tool_output)."""
    ext = os.path.splitext(path)[1].lower().lstrip('.')
    if ext == 'fsb5c':
        vgm = find_vgmstream()
        if not vgm:
            raise RuntimeError('vgmstream-cli was not found. Install vgmstream (winget install vgmstream).')
        with open(path, 'rb') as f:
            data = f.read()
        if len(data) < 20 or data[16:20] != b'FSB5':
            raise ValueError('Not an FSB5 sound file')
        work = out_dir or tempfile.mkdtemp(prefix='gz_snd_', dir=cache_dir())
        os.makedirs(work, exist_ok=True)
        raw = os.path.join(work, 'sound.fsb')
        with open(raw, 'wb') as f:
            f.write(data[16:])
        wav = os.path.join(work, 'sound.wav')
        r = subprocess.run([vgm, '-o', wav, raw], capture_output=True, text=True,
                           errors='replace', timeout=180)
        if not os.path.isfile(wav):
            cands = [os.path.join(work, f) for f in os.listdir(work) if f.lower().endswith('.wav')]
            if cands:
                wav = cands[0]
            else:
                raise RuntimeError((r.stderr or r.stdout or 'vgmstream decode failed').strip()[-300:])
        return wav, ((r.stdout or '') + (r.stderr or '')).strip()
    if ext == 'wav':
        return path, ''
    ff = find_ffmpeg()
    if not ff:
        raise RuntimeError('ffmpeg was not found for this audio format.')
    work = out_dir or tempfile.mkdtemp(prefix='gz_snd_', dir=cache_dir())
    os.makedirs(work, exist_ok=True)
    wav = os.path.join(work, 'sound.wav')
    r = subprocess.run([ff, '-y', '-i', path, '-ac', '2', '-ar', '48000', wav], capture_output=True,
                       text=True, errors='replace', timeout=180)
    if not os.path.isfile(wav):
        raise RuntimeError((r.stderr or 'ffmpeg decode failed').strip()[-300:])
    return wav, ''


# ---------------------------------------------------------------- FMOD banks

def _carve_fsb5(bank_path, work):
    """Cut the FSB5 audio block out of an FMOD Studio bank (*.fmod_bankc)."""
    with open(bank_path, 'rb') as f:
        data = f.read()
    p = data.find(b'FSB5')
    if p < 0 or p + 0x3C > len(data):
        raise ValueError('No FSB5 audio block found in this FMOD bank')
    _magic, _ver, _ns, shs, nts, ds = struct.unpack_from('<4sIIIII', data, p)
    total = min(0x3C + shs + nts + ds, len(data) - p)
    raw = os.path.join(work, 'bank.fsb')
    if not (os.path.isfile(raw) and os.path.getsize(raw) == total):
        with open(raw, 'wb') as f:
            f.write(data[p:p + total])
    return raw


def _vgm_meta(vgm, raw, sub=None):
    cmd = [vgm, '-m']
    if sub:
        cmd += ['-s', str(sub)]
    cmd.append(raw)
    r = subprocess.run(cmd, capture_output=True, text=True, errors='replace', timeout=60)
    return (r.stdout or '') + (r.stderr or '')


def _parse_vgm_meta(text, index):
    info = {'index': index, 'name': '', 'rate': 0, 'channels': 0, 'duration': 0.0}
    m = re.search(r'sample rate:\s*(\d+)', text)
    if m:
        info['rate'] = int(m.group(1))
    m = re.search(r'channels:\s*(\d+)', text)
    if m:
        info['channels'] = int(m.group(1))
    m = re.search(r'stream name:\s*(.+)', text)
    if m:
        info['name'] = m.group(1).strip()
    m = re.search(r'play duration:.*?\((\d+):(\d+(?:\.\d+)?)\s*seconds\)', text)
    if m:
        info['duration'] = int(m.group(1)) * 60 + float(m.group(2))
    return info


def _bank_workdir(bank_path, out_dir=None):
    return out_dir or os.path.join(cache_dir(), 'bank', sha_key(bank_path, os.path.getmtime(bank_path)))


def bank_stream_list(bank_path, out_dir=None):
    """List the sounds in an FMOD Studio bank (*.fmod_bankc).

    Returns (fsb_path, [{'index', 'name', 'rate', 'channels', 'duration'}, ...]).
    """
    vgm = find_vgmstream()
    if not vgm:
        raise RuntimeError('vgmstream-cli was not found. Install vgmstream (winget install vgmstream).')
    work = _bank_workdir(bank_path, out_dir)
    os.makedirs(work, exist_ok=True)
    raw = _carve_fsb5(bank_path, work)
    first = _vgm_meta(vgm, raw)
    m = re.search(r'stream count:\s*(\d+)', first)
    count = int(m.group(1)) if m else 1
    if count < 1 or count > 4096:
        raise ValueError('Unexpected sound count in bank: {}'.format(count))

    def one(i):
        text = first if i == 1 else _vgm_meta(vgm, raw, i)
        info = _parse_vgm_meta(text, i - 1)
        if not info['rate'] and not info['duration']:
            return None
        return info

    if count == 1:
        infos = [one(1)]
    else:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=8) as ex:
            infos = list(ex.map(one, range(1, count + 1)))
    infos = [x for x in infos if x]
    if not infos:
        raise RuntimeError('This bank has no decodable sounds')
    return raw, infos


def decode_bank_stream(bank_path, stream_index, out_dir=None):
    """Decode sound number stream_index (0-based) of an FMOD bank to WAV."""
    vgm = find_vgmstream()
    if not vgm:
        raise RuntimeError('vgmstream-cli was not found. Install vgmstream (winget install vgmstream).')
    work = _bank_workdir(bank_path, out_dir)
    os.makedirs(work, exist_ok=True)
    raw = _carve_fsb5(bank_path, work)
    wav = os.path.join(work, 'stream_{:03d}.wav'.format(stream_index))
    if os.path.isfile(wav) and os.path.getsize(wav) > 44:
        return wav, ''
    r = subprocess.run([vgm, '-o', wav, '-s', str(stream_index + 1), raw], capture_output=True,
                       text=True, errors='replace', timeout=180)
    if not os.path.isfile(wav):
        raise RuntimeError((r.stderr or r.stdout or 'vgmstream decode failed').strip()[-300:])
    return wav, ((r.stdout or '') + (r.stderr or '')).strip()


def wav_summary(wav_path, max_points=800):
    """Read a WAV file: info and averaged waveform points for the viewer."""
    import wave
    import numpy as np
    with wave.open(wav_path, 'rb') as w:
        ch = w.getnchannels()
        sw = w.getsampwidth()
        rate = w.getframerate()
        n = w.getnframes()
        raw = w.readframes(n)
    if sw == 2:
        a = np.frombuffer(raw, dtype='<i2').astype(np.float32) / 32768.0
    elif sw == 1:
        a = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif sw == 4:
        a = np.frombuffer(raw, dtype='<i4').astype(np.float32) / 2147483648.0
    else:
        raise ValueError('Unsupported WAV sample width: {}'.format(sw))
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    if len(a) > max_points:
        step = len(a) // max_points
        m = len(a) // step * step
        a = np.abs(a[:m].reshape(-1, step)).max(axis=1)
    return {'channels': ch, 'rate': rate, 'frames': n,
            'duration': (n / float(rate)) if rate else 0.0, 'points': a.tolist()}


# ---------------------------------------------------------------- local AI (Ollama)

OLLAMA_URL = os.environ.get('OLLAMA_URL', 'http://127.0.0.1:11434').rstrip('/')

_MODEL_PREFS = ['qwen3:4b-instruct-2507-q4_K_M', 'qwen3:1.7b', 'llm4decompile:1.3b-v1.5',
                'qwen2.5-coder:7b', 'humble-baker:latest']


def _http_json(url, payload=None, timeout=10):
    import urllib.request
    data = json.dumps(payload).encode('utf-8') if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8', 'replace'))


def ollama_running(timeout=1.5):
    try:
        return bool(_http_json(OLLAMA_URL + '/api/tags', timeout=timeout))
    except Exception:
        return False


def find_ollama_exe():
    cands = [os.environ.get('OLLAMA_EXE'), shutil.which('ollama.exe'), shutil.which('ollama')]
    local = os.environ.get('LOCALAPPDATA', '')
    if local:
        cands.append(os.path.join(local, 'Programs', 'Ollama', 'ollama.exe'))
    cands.append(r'C:\Program Files\Ollama\ollama.exe')
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def find_ollama_models():
    cands = [os.environ.get('OLLAMA_MODELS'),
             os.path.join(os.path.expanduser('~'), '.ollama', 'models')]
    for c in cands:
        if c and os.path.isdir(os.path.join(c, 'manifests')):
            return c
    return None


def start_ollama():
    if ollama_running():
        return 'Ollama is already running.'
    exe = find_ollama_exe()
    if not exe:
        raise RuntimeError('ollama.exe was not found. Install Ollama first.')
    models = find_ollama_models()
    env = dict(os.environ)
    if models:
        env['OLLAMA_MODELS'] = models
    log_path = os.path.join(cache_dir(), 'ollama-serve.log')
    log = open(log_path, 'ab')
    flags = 0x08000000 if os.name == 'nt' else 0  # CREATE_NO_WINDOW
    subprocess.Popen([exe, 'serve'], stdout=log, stderr=subprocess.STDOUT, env=env,
                     creationflags=flags, close_fds=True)
    import time
    for _ in range(60):
        if ollama_running(timeout=1.0):
            return 'Ollama started.' + (' Models: ' + models if models else '')
        time.sleep(0.5)
    raise RuntimeError('Ollama did not start. See ' + log_path)


def ollama_models():
    """Return installed models as a list of (name, size_bytes), smallest first."""
    d = _http_json(OLLAMA_URL + '/api/tags', timeout=5)
    out = []
    for m in d.get('models', []):
        out.append((m.get('name', ''), int(m.get('size', 0) or 0)))
    out.sort(key=lambda t: t[1])
    return out


def pick_model(names):
    for p in _MODEL_PREFS:
        if p in names:
            return p
    for n in names:
        if 'embed' not in n.lower():
            return n
    return names[0] if names else ''


def ollama_chat(model, messages, timeout=420):
    payload = {
        'model': model,
        'messages': messages,
        'stream': False,
        'options': {'temperature': 0.2, 'num_ctx': 8192},
    }
    d = _http_json(OLLAMA_URL + '/api/chat', payload=payload, timeout=timeout)
    text = ((d.get('message') or {}).get('content') or '').strip()
    if '<think>' in text and '</think>' in text:
        text = text.split('</think>', 1)[1].strip()
    return text


def extract_code_block(text):
    """Return the content of the last fenced code block, or None."""
    blocks = re.findall(r'```[^\n]*\n(.*?)```', text, flags=re.S)
    if blocks:
        return blocks[-1].rstrip('\n') + '\n'
    return None
