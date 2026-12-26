#!/usr/bin/env python
"""ImprovisedGZ Studio - browse, preview and edit Generation Zero extracted files.

Standalone Tkinter desktop app. Frozen with PyInstaller into ImprovisedGZStudio.exe.

- Browse a folder tree of the unpacked game files.
- Textures (.ddsc/.dds/.png/.bmp/.jpg): preview, adjust, flip/rotate/resize,
  save as PNG or DDS (overwrite for PNG/DDS/BMP/JPG).
- Models (.gltf/.glb): shaded preview rendered with Blender, open in Blender.
- Text files: view and edit in place.
- Every other file: hex viewer and byte editor (with backup on overwrite).
"""
import datetime
import hashlib
import io
import json
import os
import queue
import struct
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import shutil
import urllib.request

from PIL import Image, ImageEnhance, ImageTk

import gz_backends as B
import gz_decompile as DC
import gz_decompile_all as DA
import gz_examples as EX
import gz_graph as gz_graph
import gz_graph_editor as gz_graph_editor
import gz_mods as M
import gz_plain as P
import gz_scripts as gz_scripts
import gz_unpack as U

APP_NAME = 'ImprovisedGZ Studio'
APP_VERSION = '1.0.0'

# Generation Zero palette: dark charcoal panels, warm off-white text and amber
# highlights (the game HUD warning colour). One theme for the studio, the Mod
# Manager window and every helper window.
GZ_BG = '#0f1213'
GZ_PANEL = '#161b1d'
GZ_PANEL2 = '#1f2628'
GZ_FIELD = '#12181a'
GZ_BORDER = '#2e383a'
GZ_TEXT = '#e6e2d6'
GZ_MUTED = '#98a19c'
GZ_ACCENT = '#e2a13c'
GZ_ACCENT_DARK = '#8a5d1c'
GZ_DANGER = '#c8452c'
GZ_OK = '#8fb56b'


def apply_gz_theme(root):
    """Style ttk and classic tk widgets to match the Generation Zero UI."""
    try:
        root.configure(background=GZ_BG)
    except tk.TclError:
        pass
    # Game menu font: Bahnschrift (DIN-style) ships with Windows 10/11. Use it
    # for the app when present; otherwise keep the Tk default.
    try:
        import tkinter.font as tkfont
        if 'Bahnschrift' in set(tkfont.families(root)):
            for fname in ('TkDefaultFont', 'TkTextFont', 'TkMenuFont',
                          'TkHeadingFont', 'TkTooltipFont', 'TkCaptionFont'):
                try:
                    tkfont.nametofont(fname).configure(family='Bahnschrift')
                except tk.TclError:
                    pass
    except tk.TclError:
        pass
    try:
        st = ttk.Style(root)
        if 'clam' in st.theme_names():
            st.theme_use('clam')

        def cfg(name, **kw):
            try:
                st.configure(name, **kw)
            except tk.TclError:
                pass

        def mp(name, **kw):
            try:
                st.map(name, **kw)
            except tk.TclError:
                pass

        cfg('.', background=GZ_PANEL, foreground=GZ_TEXT, fieldbackground=GZ_FIELD,
            bordercolor=GZ_BORDER, darkcolor=GZ_PANEL, lightcolor=GZ_PANEL2,
            troughcolor=GZ_BG, focuscolor=GZ_ACCENT, selectbackground=GZ_ACCENT_DARK,
            selectforeground='#ffffff', insertcolor=GZ_TEXT)
        cfg('TFrame', background=GZ_PANEL)
        cfg('TLabel', background=GZ_PANEL, foreground=GZ_TEXT)
        cfg('TLabelframe', background=GZ_PANEL, bordercolor=GZ_BORDER, relief='solid')
        cfg('TLabelframe.Label', background=GZ_PANEL, foreground=GZ_ACCENT)
        cfg('TButton', background=GZ_PANEL2, foreground=GZ_TEXT, bordercolor=GZ_BORDER,
            lightcolor=GZ_PANEL2, darkcolor=GZ_PANEL2, padding=(10, 5), relief='flat')
        mp('TButton', background=[('pressed', GZ_ACCENT_DARK), ('active', '#2c3537'),
                                  ('disabled', '#181d1f')],
           foreground=[('pressed', '#ffffff'), ('active', GZ_ACCENT),
                       ('disabled', '#5d6662')])
        cfg('TEntry', fieldbackground=GZ_FIELD, foreground=GZ_TEXT, insertcolor=GZ_TEXT,
            bordercolor=GZ_BORDER, lightcolor=GZ_FIELD, darkcolor=GZ_FIELD, padding=(6, 4))
        mp('TEntry', bordercolor=[('focus', GZ_ACCENT)])
        cfg('TCombobox', fieldbackground=GZ_FIELD, background=GZ_PANEL2, foreground=GZ_TEXT,
            arrowcolor=GZ_ACCENT, bordercolor=GZ_BORDER, selectbackground=GZ_FIELD,
            selectforeground=GZ_TEXT, padding=(6, 4))
        mp('TCombobox', fieldbackground=[('readonly', GZ_FIELD)],
           selectbackground=[('readonly', GZ_FIELD)], selectforeground=[('readonly', GZ_TEXT)],
           bordercolor=[('focus', GZ_ACCENT)])
        cfg('TCheckbutton', background=GZ_PANEL, foreground=GZ_TEXT, indicatorcolor=GZ_FIELD,
            focuscolor=GZ_PANEL, padding=(2, 3))
        mp('TCheckbutton', background=[('active', GZ_PANEL)], foreground=[('active', GZ_ACCENT)])
        cfg('TRadiobutton', background=GZ_PANEL, foreground=GZ_TEXT, indicatorcolor=GZ_FIELD,
            focuscolor=GZ_PANEL)
        mp('TRadiobutton', background=[('active', GZ_PANEL)], foreground=[('active', GZ_ACCENT)])
        cfg('TSpinbox', fieldbackground=GZ_FIELD, foreground=GZ_TEXT, arrowcolor=GZ_ACCENT,
            background=GZ_PANEL2, bordercolor=GZ_BORDER)
        cfg('Treeview', background=GZ_PANEL, fieldbackground=GZ_PANEL, foreground=GZ_TEXT,
            bordercolor=GZ_BORDER, lightcolor=GZ_PANEL, darkcolor=GZ_PANEL,
            rowheight=24)
        mp('Treeview', background=[('selected', GZ_ACCENT_DARK)],
           foreground=[('selected', '#ffffff')])
        cfg('Treeview.Heading', background='#222a2c', foreground=GZ_ACCENT,
            bordercolor=GZ_BORDER, lightcolor='#222a2c', darkcolor='#222a2c',
            relief='flat', padding=(6, 4))
        mp('Treeview.Heading', background=[('active', '#2c3537')])
        cfg('TScrollbar', background=GZ_PANEL2, troughcolor=GZ_BG, bordercolor=GZ_BORDER,
            arrowcolor=GZ_ACCENT, lightcolor=GZ_PANEL2, darkcolor=GZ_PANEL2,
            gripcount=0)
        mp('TScrollbar', background=[('active', GZ_ACCENT_DARK), ('pressed', GZ_ACCENT_DARK)])
        cfg('TPanedwindow', background=GZ_BG)
        cfg('Sash', background=GZ_BG, bordercolor=GZ_BORDER, lightcolor=GZ_BG,
            darkcolor=GZ_BG, gripsize=6)
        cfg('TNotebook', background=GZ_BG, bordercolor=GZ_BORDER, tabmargins=(0, 0, 0, 0))
        cfg('TNotebook.Tab', background=GZ_PANEL2, foreground=GZ_MUTED,
            lightcolor=GZ_PANEL2, darkcolor=GZ_PANEL2, padding=(12, 5))
        mp('TNotebook.Tab', background=[('selected', GZ_PANEL)],
           foreground=[('selected', GZ_ACCENT)])
        cfg('Horizontal.TProgressbar', background=GZ_ACCENT, troughcolor=GZ_FIELD,
            bordercolor=GZ_BORDER, lightcolor=GZ_ACCENT, darkcolor=GZ_ACCENT_DARK)
        cfg('Vertical.TProgressbar', background=GZ_ACCENT, troughcolor=GZ_FIELD,
            bordercolor=GZ_BORDER, lightcolor=GZ_ACCENT, darkcolor=GZ_ACCENT_DARK)
        cfg('Status.TLabel', background=GZ_PANEL, foreground=GZ_MUTED, padding=(6, 3))
    except tk.TclError:
        pass
    # Classic tk widgets take the palette through the option database.
    for pattern, value in (
        ('*Toplevel.background', GZ_BG),
        ('*Text.background', GZ_FIELD),
        ('*Text.foreground', GZ_TEXT),
        ('*Text.insertBackground', GZ_ACCENT),
        ('*Text.selectBackground', GZ_ACCENT_DARK),
        ('*Text.selectForeground', '#ffffff'),
        ('*Listbox.background', GZ_FIELD),
        ('*Listbox.foreground', GZ_TEXT),
        ('*Listbox.selectBackground', GZ_ACCENT_DARK),
        ('*Listbox.selectForeground', '#ffffff'),
        ('*Menu.background', GZ_PANEL),
        ('*Menu.foreground', GZ_TEXT),
        ('*Menu.activeBackground', GZ_ACCENT_DARK),
        ('*Menu.activeForeground', '#ffffff'),
        ('*TCombobox*Listbox.background', GZ_FIELD),
        ('*TCombobox*Listbox.foreground', GZ_TEXT),
        ('*TCombobox*Listbox.selectBackground', GZ_ACCENT_DARK),
        ('*TCombobox*Listbox.selectForeground', '#ffffff'),
    ):
        try:
            root.option_add(pattern, value, 'startup')
        except tk.TclError:
            pass

IMAGE_EXTS = {'png', 'jpg', 'jpeg', 'bmp', 'gif', 'dds', 'ddsc', 'atx', 'hmddsc'}
MODEL_EXTS = {'gltf', 'glb'}
TEXT_EXTS = {'txt', 'tsv', 'csv', 'json', 'xml', 'md', 'ini', 'cfg', 'log', 'yaml', 'yml'}
# ADF / ADFB family: decoded to readable text with DECA.
ADF_EXTS = {
    'adf', 'modelc', 'meshc', 'hrmeshc', 'mdic', 'streampatch', 'effc', 'trim', 'vmodc', 'graphc',
    'ammotunec', 'ftunec', 'ctunec', 'environc', 'wmodtunec', 'aitunec', 'sighttunec', 'attachtunec',
    'sound_tunec', 'mtunec', 'sattribsc', 'wtunec', 'bmp_datac', 'cpcfgc', 'meleetunec', 'mdpc',
    'turtunec', 'expcprobc', 'blurtunec', 'bpgtunec', 'heattunec', 'smarttunec', 'chargetunec',
    'networkobjects', 'collectionc', 'animal_groups', 'disableatdistance', 'location_summary',
    'lootcrates',
}
# RTPC family: decoded to readable text with DECA.
RTPC_EXTS = {'rtpc', 'epe', 'blo', 'afsmb', 'asb'}
# Other Havok TAG0 files.
TAG0_EXTS = {'bsk', 'pfs', 'pfxc', 'tag0', 'brd', 'physicsc'}
AUDIO_EXTS = {'fsb5c', 'fmod_bankc', 'wav', 'ogg', 'mp3', 'flac'}
HEX_PREVIEW_LIMIT = 2 * 1024 * 1024

BLENDER_SCRIPT = r'''import math, sys
import bpy
from mathutils import Vector
argv = sys.argv[sys.argv.index('--') + 1:]
gltf_path, out_png = argv[0], argv[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=gltf_path)
meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
if not meshes:
    raise SystemExit('no meshes')
mins = Vector((1e9, 1e9, 1e9)); maxs = Vector((-1e9, -1e9, -1e9))
for o in meshes:
    for c in o.bound_box:
        w = o.matrix_world @ Vector(c)
        mins = Vector((min(mins[i], w[i]) for i in range(3)))
        maxs = Vector((max(maxs[i], w[i]) for i in range(3)))
center = (mins + maxs) / 2
size = max((maxs - mins).length, 1e-3)
cam_data = bpy.data.cameras.new('cam')
cam = bpy.data.objects.new('cam', cam_data)
bpy.context.scene.collection.objects.link(cam)
bpy.context.scene.camera = cam
cam.location = center + Vector((1.0, -1.3, 0.8)).normalized() * size * 1.5
cam.rotation_euler = (center - cam.location).normalized().to_track_quat('-Z', 'Y').to_euler()
cam_data.clip_end = size * 10
world = bpy.data.worlds.new('w'); world.use_nodes = True
world.node_tree.nodes['Background'].inputs[0].default_value = (0.05, 0.06, 0.08, 1)
bpy.context.scene.world = world
scene = bpy.context.scene
scene.render.engine = 'BLENDER_WORKBENCH'
scene.display.shading.light = 'STUDIO'
scene.display.shading.color_type = 'TEXTURE'
scene.render.resolution_x = 700
scene.render.resolution_y = 700
scene.render.filepath = out_png
scene.render.image_settings.file_format = 'PNG'
bpy.ops.render.render(write_still=True)
'''


def app_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def resource_dir():
    if getattr(sys, 'frozen', False):
        return getattr(sys, '_MEIPASS', app_dir())
    return os.path.join(app_dir(), 'vendor')


def resources_dir():
    """Folder with the app's own resource files (bundled index, schema, catalog)."""
    if getattr(sys, 'frozen', False):
        return os.path.join(getattr(sys, '_MEIPASS', app_dir()), 'resources')
    return os.path.join(app_dir(), 'resources')


def default_root():
    # Walk up from the exe to find ModDev/extracted/game-unpacked.
    here = app_dir()
    for _ in range(8):
        cand = os.path.join(here, 'extracted', 'game-unpacked')
        if os.path.isdir(cand):
            return cand
        parent = os.path.dirname(here)
        if parent == here:
            break
        here = parent
    return ''


def valid_game_dir(path):
    """True if path is a Generation Zero install folder."""
    if not path or not os.path.isdir(path):
        return False
    return os.path.isfile(os.path.join(path, 'GenerationZero_F.exe')) or \
        os.path.isdir(os.path.join(path, 'archives_win64'))


def unpacked_dir_for_game(game_dir):
    if not game_dir:
        return ''
    cand = os.path.join(game_dir, 'ModDev', 'extracted', 'game-unpacked')
    return cand if os.path.isdir(cand) else ''


def detect_game_dir(cfg=None, root_dir=None, appd=None):
    """Use the linked game folder, or find it by walking up from the app/root."""
    cfg = cfg or {}
    cand = cfg.get('game_dir')
    if valid_game_dir(cand):
        return os.path.abspath(cand)
    for start in (root_dir, appd or app_dir()):
        if not start:
            continue
        here = os.path.abspath(start)
        for _ in range(8):
            if valid_game_dir(here):
                return here
            parent = os.path.dirname(here)
            if parent == here:
                break
            here = parent
    return ''


def config_path():
    base = os.environ.get('APPDATA') or tempfile.gettempdir()
    d = os.path.join(base, 'ImprovisedGZStudio')
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, 'config.json')
    old = os.path.join(base, 'GZAssetStudio', 'config.json')
    if not os.path.exists(path) and os.path.exists(old):
        try:
            with open(old, 'rb') as src, open(path, 'wb') as dst:
                dst.write(src.read())
        except Exception:
            pass
    return path


def load_config():
    try:
        with open(config_path(), 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(cfg):
    try:
        with open(config_path(), 'w', encoding='utf-8') as f:
            json.dump(cfg, f, indent=2)
    except Exception:
        pass


def find_blender():
    cands = []
    base = r'C:\Program Files\Blender Foundation'
    if os.path.isdir(base):
        for name in sorted(os.listdir(base), reverse=True):
            cands.append(os.path.join(base, name, 'blender.exe'))
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


def ext_of(path):
    return path.rsplit('.', 1)[-1].lower() if '.' in os.path.basename(path) else ''


def human_size(n):
    for unit in ('B', 'KB', 'MB', 'GB'):
        if n < 1024 or unit == 'GB':
            return '{:.1f} {}'.format(n, unit) if unit != 'B' else '{} B'.format(n)
        n /= 1024.0


def backup_file(path):
    bak = path + '.bak'
    if not os.path.exists(bak):
        with open(path, 'rb') as fi, open(bak, 'wb') as fo:
            fo.write(fi.read())


def looks_text(path):
    ext = ext_of(path)
    if ext in TEXT_EXTS:
        return True
    try:
        with open(path, 'rb') as f:
            chunk = f.read(4096)
    except Exception:
        return False
    if b'\x00' in chunk:
        return False
    try:
        chunk.decode('utf-8')
        return True
    except UnicodeDecodeError:
        return False


# ---------------------------------------------------------------- decoding

# Share one lock with gz_backends.DecaText so all DECA calls are serialized.
_deca_lock = B._deca_lock


def decode_ddsc(path):
    vendor = resource_dir()
    if vendor not in sys.path:
        sys.path.insert(0, vendor)
    with _deca_lock:
        from deca.ff_avtx import Ddsc
        d = Ddsc()
        with open(path, 'rb') as f:
            d.load_ddsc(f, save_raw_data=False)
        for m in d.mips:
            if m.data is not None:
                return m.pil_image().copy()
    raise ValueError('No image data in file')


def decode_image(path):
    with open(path, 'rb') as f:
        magic = f.read(4)
    if magic == b'AVTX':
        return decode_ddsc(path)
    im = Image.open(path)
    im.load()
    if im.mode not in ('RGBA', 'RGB'):
        im = im.convert('RGBA')
    return im.copy()


def render_gltf(blender, gltf_path, out_png):
    script = os.path.join(tempfile.gettempdir(), 'gz_asset_studio_render.py')
    with open(script, 'w', encoding='utf-8') as f:
        f.write(BLENDER_SCRIPT)
    r = subprocess.run([blender, '-b', '--factory-startup', '-P', script, '--', gltf_path, out_png],
                       capture_output=True, text=True, timeout=180)
    if not os.path.isfile(out_png):
        raise RuntimeError((r.stderr or r.stdout or 'Blender render failed')[-400:])


# ---------------------------------------------------------------- image panel

class ImagePanel(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.path = None
        self.orig = None
        self.geom = None       # base image after geometric edits
        self.preview = None    # image shown after colour edits
        self.photo = None
        self._loading = False
        self.ddsc_raw = None

        self.canvas = tk.Label(self, text='Select an image file', background='#151b1d', foreground='#98a19c')
        self.canvas.pack(side='top', fill='both', expand=True)

        bar = ttk.Frame(self)
        bar.pack(side='top', fill='x', pady=(6, 0))
        ttk.Label(bar, text='Brightness').pack(side='left')
        self.var_b = tk.IntVar(value=100)
        ttk.Scale(bar, from_=10, to=300, variable=self.var_b, command=lambda *_: self.apply_adjust(), length=110).pack(side='left')
        ttk.Label(bar, text='Contrast').pack(side='left', padx=(8, 0))
        self.var_c = tk.IntVar(value=100)
        ttk.Scale(bar, from_=10, to=300, variable=self.var_c, command=lambda *_: self.apply_adjust(), length=110).pack(side='left')
        ttk.Label(bar, text='Saturation').pack(side='left', padx=(8, 0))
        self.var_s = tk.IntVar(value=100)
        ttk.Scale(bar, from_=0, to=300, variable=self.var_s, command=lambda *_: self.apply_adjust(), length=110).pack(side='left')

        bar2 = ttk.Frame(self)
        bar2.pack(side='top', fill='x', pady=4)
        for text, cmd in [
            ('Reset', self.reset), ('Invert', lambda: self.op(lambda im: Image.eval(im.convert('RGB'), lambda v: 255 - v).convert('RGBA'))),
            ('Grayscale', lambda: self.op(lambda im: im.convert('L').convert('RGBA'))),
            ('Flip H', lambda: self.op(lambda im: im.transpose(Image.FLIP_LEFT_RIGHT))),
            ('Flip V', lambda: self.op(lambda im: im.transpose(Image.FLIP_TOP_BOTTOM))),
            ('Rotate 90', lambda: self.op(lambda im: im.transpose(Image.ROTATE_90))),
            ('Resize...', self.resize_dialog),
        ]:
            ttk.Button(bar2, text=text, command=cmd).pack(side='left', padx=2)
        bar3 = ttk.Frame(self)
        bar3.pack(side='top', fill='x', pady=(0, 4))
        ttk.Button(bar3, text='Save As PNG...', command=lambda: self.save_as('png')).pack(side='left', padx=2)
        ttk.Button(bar3, text='Save As DDS...', command=lambda: self.save_as('dds')).pack(side='left', padx=2)
        self.ddsc_btn = ttk.Button(bar3, text='Save As DDSC...', command=self.save_ddsc)
        self.ddsc_btn.pack(side='left', padx=2)
        self.overwrite_btn = ttk.Button(bar3, text='Overwrite Original', command=self.overwrite)
        self.overwrite_btn.pack(side='left', padx=2)
        self.info = ttk.Label(bar3, text='')
        self.info.pack(side='left', padx=10)

    def load(self, path, img):
        self.path = path
        self.orig = img
        self.geom = img.copy()
        self.var_b.set(100)
        self.var_c.set(100)
        self.var_s.set(100)
        ext = ext_of(path)
        self.ddsc_raw = None
        if ext == 'ddsc':
            with open(path, 'rb') as f:
                self.ddsc_raw = f.read()
        can_overwrite = ext in {'png', 'dds', 'bmp', 'jpg', 'jpeg', 'ddsc'}
        self.overwrite_btn.configure(state='normal' if can_overwrite else 'disabled')
        self.ddsc_btn.configure(state='normal' if self.ddsc_raw else 'disabled')
        note = '  (.ddsc: edits compile back to game texture format)' if ext == 'ddsc' else ''
        self.info.configure(text='{} x {}{}'.format(img.width, img.height, note))
        self.apply_adjust()

    def current(self):
        if self.geom is None:
            return None
        im = self.geom
        b = self.var_b.get() / 100.0
        c = self.var_c.get() / 100.0
        s = self.var_s.get() / 100.0
        if b != 1.0:
            im = ImageEnhance.Brightness(im).enhance(b)
        if c != 1.0:
            im = ImageEnhance.Contrast(im).enhance(c)
        if s != 1.0:
            im = ImageEnhance.Color(im).enhance(s)
        return im

    def apply_adjust(self):
        if self.geom is None:
            return
        self.preview = self.current()
        disp = self.preview.copy()
        disp.thumbnail((760, 560))
        self.photo = ImageTk.PhotoImage(disp)
        self.canvas.configure(image=self.photo, text='')

    def reset(self):
        if self.orig is None:
            return
        self.geom = self.orig.copy()
        self.var_b.set(100); self.var_c.set(100); self.var_s.set(100)
        self.apply_adjust()

    def op(self, fn):
        if self.geom is None:
            return
        self.geom = fn(self.geom)
        self.apply_adjust()

    def resize_dialog(self):
        if self.geom is None:
            return
        win = tk.Toplevel(self)
        win.title('Resize image')
        ttk.Label(win, text='Width').grid(row=0, column=0, padx=6, pady=6)
        w = tk.IntVar(value=self.geom.width)
        ttk.Entry(win, textvariable=w, width=8).grid(row=0, column=1)
        ttk.Label(win, text='Height').grid(row=0, column=2, padx=6)
        h = tk.IntVar(value=self.geom.height)
        ttk.Entry(win, textvariable=h, width=8).grid(row=0, column=3)

        def ok():
            try:
                nw, nh = max(1, int(w.get())), max(1, int(h.get()))
            except ValueError:
                return
            self.op(lambda im: im.resize((nw, nh)))
            win.destroy()
        ttk.Button(win, text='Resize', command=ok).grid(row=1, column=0, columnspan=4, pady=6)

    def save_as(self, fmt):
        if self.preview is None:
            return
        ext = 'png' if fmt == 'png' else 'dds'
        out = filedialog.asksaveasfilename(
            initialfile=os.path.splitext(os.path.basename(self.path))[0] + '.' + ext,
            defaultextension='.' + ext, filetypes=[(ext.upper(), '*.' + ext)])
        if not out:
            return
        try:
            im = self.current()
            if fmt == 'dds':
                im.convert('RGBA').save(out, format='DDS')
            else:
                im.save(out, format='PNG')
            self.app.set_status('Saved ' + out)
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Save failed: {}'.format(e))

    def save_ddsc(self):
        if not self.ddsc_raw or self.preview is None:
            messagebox.showinfo(APP_NAME, 'Open a .ddsc texture first. The .ddsc header of the original file is needed.')
            return
        base = os.path.splitext(os.path.basename(self.path))[0]
        out = filedialog.asksaveasfilename(initialfile=base + '.ddsc', defaultextension='.ddsc',
                                           filetypes=[('DDSC texture', '*.ddsc')])
        if not out:
            return
        try:
            import gz_pack
            data = gz_pack.ddsc_compile(self.ddsc_raw, self.current())
            with open(out, 'wb') as f:
                f.write(data)
            self.app.set_status('Compiled texture: {} ({} bytes)'.format(out, len(data)))
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Compile failed: {}'.format(e))

    def overwrite(self):
        if self.path is None or self.preview is None:
            return
        ext = ext_of(self.path)
        if ext == 'ddsc' and not self.ddsc_raw:
            messagebox.showinfo(APP_NAME, 'Original .ddsc bytes are not available.')
            return
        if not messagebox.askyesno(APP_NAME, 'Overwrite {}?\nA .bak copy will be made.'.format(os.path.basename(self.path))):
            return
        try:
            im = self.current()
            if ext == 'ddsc':
                import gz_pack
                data = gz_pack.ddsc_compile(self.ddsc_raw, im)
                backup_file(self.path)
                with open(self.path, 'wb') as f:
                    f.write(data)
                self.app.set_status('Overwrote {} (recompiled {} bytes)'.format(self.path, len(data)))
            elif ext == 'dds':
                backup_file(self.path)
                im.convert('RGBA').save(self.path, format='DDS')
                self.app.set_status('Overwrote ' + self.path)
            else:
                backup_file(self.path)
                im.save(self.path)
                self.app.set_status('Overwrote ' + self.path)
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Overwrite failed: {}'.format(e))


# ---------------------------------------------------------------- model panel

class ModelPanel(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.path = None          # GLTF path used for preview and Blender
        self.source_path = None   # original .modelc when converted
        self.photo = None
        self.canvas = tk.Label(self, text='GLTF model preview', background='#151b1d', foreground='#98a19c')
        self.canvas.pack(side='top', fill='both', expand=True)
        bar = ttk.Frame(self)
        bar.pack(side='top', fill='x', pady=6)
        ttk.Button(bar, text='Render again', command=lambda: self.render_async(True)).pack(side='left', padx=2)
        ttk.Button(bar, text='Export GLTF...', command=self.export_gltf).pack(side='left', padx=2)
        ttk.Button(bar, text='Export GLB...', command=self.export_glb).pack(side='left', padx=2)
        ttk.Button(bar, text='Open in Blender (edit)', command=self.open_blender).pack(side='left', padx=2)
        ttk.Button(bar, text='View hex...', command=lambda: self.app.open_hex_window(self.source_path or self.path)).pack(side='left', padx=2)
        self.status = ttk.Label(bar, text='')
        self.status.pack(side='left', padx=8)

    def load(self, gltf_path, source_path=None):
        self.path = gltf_path
        self.source_path = source_path
        self.canvas.configure(text='Rendering with Blender...', image='')
        self.photo = None
        self.render_async(False)

    def export_gltf(self):
        if not self.path:
            return
        base = os.path.splitext(os.path.basename(self.source_path or self.path))[0]
        out = filedialog.asksaveasfilename(initialfile=base + '.gltf', defaultextension='.gltf',
                                           filetypes=[('GLTF', '*.gltf')])
        if not out:
            return
        try:
            import shutil
            shutil.copyfile(self.path, out)
            self.app.set_status('Saved ' + out)
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Save failed: {}'.format(e))

    def export_glb(self):
        if not self.path:
            return
        base = os.path.splitext(os.path.basename(self.source_path or self.path))[0]
        out = filedialog.asksaveasfilename(initialfile=base + '.glb', defaultextension='.glb',
                                           filetypes=[('GLB', '*.glb')])
        if not out:
            return
        try:
            if self.path.lower().endswith('.glb'):
                shutil.copyfile(self.path, out)
            else:
                B.gltf_to_glb(self.path, out)
            self.app.set_status('Saved ' + out)
        except Exception as e:
            messagebox.showerror(APP_NAME, 'GLB export failed: {}'.format(e))

    def render_async(self, force):
        path = self.path
        if not path:
            return
        blender = find_blender()
        if not blender:
            self.canvas.configure(text='Blender 4.x is not installed. Use "Open in Blender" if it is elsewhere.')
            return
        cache_dir = os.path.join(tempfile.gettempdir(), 'gz_asset_studio_cache')
        os.makedirs(cache_dir, exist_ok=True)
        key = hashlib.sha1((path + str(os.path.getmtime(path))).encode('utf-8', 'replace')).hexdigest()[:16]
        out_png = os.path.join(cache_dir, key + '.png')
        if force and os.path.exists(out_png):
            os.remove(out_png)
        self.status.configure(text='Rendering...')

        def work():
            try:
                if not os.path.exists(out_png):
                    render_gltf(blender, path, out_png)
                im = Image.open(out_png).convert('RGB')
                im.thumbnail((760, 560))
                ph = ImageTk.PhotoImage(im)
                def done():
                    if self.path != path or not self.winfo_exists():
                        return
                    self.photo = ph
                    self.canvas.configure(image=ph, text='')
                    self.status.configure(text='Preview ready (Blender workbench)')
                self.after(0, done)
            except Exception as e:
                msg = str(e)[-200:]
                def fail():
                    if not self.winfo_exists():
                        return
                    self.canvas.configure(text='Render failed: ' + msg, image='')
                    self.status.configure(text='')
                self.after(0, fail)
        threading.Thread(target=work, daemon=True).start()

    def open_blender(self):
        if not self.path:
            return
        blender = find_blender()
        if not blender:
            messagebox.showinfo(APP_NAME, 'Blender was not found.')
            return
        try:
            subprocess.Popen([blender, self.path])
            self.app.set_status('Opened in Blender: ' + self.path)
        except Exception as e:
            messagebox.showerror(APP_NAME, str(e))


# ---------------------------------------------------------------- audio panel

class AudioPanel(ttk.Frame):
    """Decodes game sounds (.fsb5c, FMOD banks .fmod_bankc) to WAV, shows the
    waveform and plays them."""

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.path = None
        self.wav = None
        self.points = []
        self.info = None
        self.streams = []       # sounds inside an FMOD bank
        self.stream_idx = 0
        self.token = 0
        try:
            import winsound
            self.winsound = winsound
        except Exception:
            self.winsound = None

        bar = ttk.Frame(self)
        bar.pack(side='top', fill='x', pady=(0, 4))
        ttk.Button(bar, text='Play', command=self.play).pack(side='left', padx=2)
        ttk.Button(bar, text='Stop', command=self.stop).pack(side='left', padx=2)
        self.export_btn = ttk.Button(bar, text='Export WAV...', command=self.export_wav, state='disabled')
        self.export_btn.pack(side='left', padx=2)
        ttk.Button(bar, text='View hex...', command=lambda: self.app.open_hex_window(self.path)).pack(side='left', padx=2)
        self.lbl = ttk.Label(bar, text='')
        self.lbl.pack(side='left', padx=8)
        self.stream_box = ttk.Combobox(bar, state='disabled', width=42)
        self.stream_box.pack(side='left', padx=6)
        self.stream_box.bind('<<ComboboxSelected>>', self.on_stream_pick)
        self.canvas = tk.Canvas(self, height=260, background='#0f1416', highlightthickness=0)
        self.canvas.pack(side='top', fill='both', expand=True, pady=(4, 0))
        self.canvas.bind('<Configure>', lambda e: self.draw())
        self.hint = ttk.Label(self, text='', foreground='#98a19c')
        self.hint.pack(side='top', anchor='w', pady=(4, 0))

    def load(self, path):
        self.path = path
        token = self.token = self.token + 1
        self.wav = None
        self.points = []
        self.streams = []
        self.stream_idx = 0
        self.stream_box.configure(values=[], state='disabled')
        self.stream_box.set('')
        self.export_btn.configure(state='disabled')
        is_bank = ext_of(path) in ('fmod_bankc', 'riff')
        self.lbl.configure(text='Reading bank sounds...' if is_bank else 'Decoding sound...')
        self.hint.configure(text='')
        self.canvas.delete('all')
        self.canvas.create_text(16, 16, anchor='nw',
                                text='Reading bank sounds...' if is_bank else 'Decoding sound...',
                                fill='#98a19c')

        def work():
            try:
                workdir = os.path.join(B.cache_dir(), 'snd', B.sha_key(path, os.path.getmtime(path)))
                os.makedirs(workdir, exist_ok=True)
                tool_info = ''
                if is_bank:
                    _raw, streams = B.bank_stream_list(path, workdir)
                    self.after(0, lambda: self.set_streams(token, streams))
                    wav, tool_info = B.decode_bank_stream(path, streams[0]['index'], workdir)
                else:
                    wav = os.path.join(workdir, 'sound.wav')
                    if not os.path.isfile(wav):
                        wav, tool_info = B.decode_audio(path, workdir)
                summary = B.wav_summary(wav)
                self.after(0, lambda: self.ready(token, wav, summary, tool_info))
            except Exception as e:
                msg = str(e)[-300:]
                self.after(0, lambda: self.fail(token, msg))
        threading.Thread(target=work, daemon=True).start()

    def set_streams(self, token, streams):
        if token != self.token or not self.winfo_exists():
            return
        self.streams = streams
        names = []
        for s in streams:
            nm = s['name'] or 'sound {:d}'.format(s['index'] + 1)
            names.append('{:d}. {}  ({:.2f} s)'.format(s['index'] + 1, nm, s['duration']))
        self.stream_box.configure(values=names, state='readonly')
        if names:
            self.stream_box.current(0)

    def on_stream_pick(self, _event=None):
        idx = self.stream_box.current()
        if idx < 0 or idx >= len(self.streams):
            return
        if idx == self.stream_idx and self.wav:
            return
        self.stream_idx = idx
        token = self.token
        self.wav = None
        self.points = []
        self.export_btn.configure(state='disabled')
        self.lbl.configure(text='Decoding sound...')
        self.hint.configure(text='')
        self.canvas.delete('all')
        self.canvas.create_text(16, 16, anchor='nw', text='Decoding sound...', fill='#98a19c')
        path = self.path
        stream = self.streams[idx]

        def work():
            try:
                workdir = os.path.join(B.cache_dir(), 'snd', B.sha_key(path, os.path.getmtime(path)))
                wav, tool_info = B.decode_bank_stream(path, stream['index'], workdir)
                summary = B.wav_summary(wav)
                self.after(0, lambda: self.ready(token, wav, summary, tool_info))
            except Exception as e:
                msg = str(e)[-300:]
                self.after(0, lambda: self.fail(token, msg))
        threading.Thread(target=work, daemon=True).start()

    def bank_sound_name(self):
        if self.streams and 0 <= self.stream_idx < len(self.streams):
            s = self.streams[self.stream_idx]
            return 'Sound {:d}/{:d}: {}'.format(self.stream_idx + 1, len(self.streams),
                                                s['name'] or 'unnamed')
        return ''

    def ready(self, token, wav, summary, tool_info):
        if token != self.token or not self.winfo_exists():
            return
        self.wav = wav
        self.points = summary['points']
        self.lbl.configure(text='{} Hz  -  {} channel(s)  -  {:.2f} s'.format(
            summary['rate'], summary['channels'], summary['duration']))
        enc = ''
        for line in (tool_info or '').splitlines():
            if 'encoding:' in line.lower() or 'play duration' in line.lower():
                enc = line.strip()
                break
        bank = self.bank_sound_name()
        parts = [p for p in (bank, enc) if p]
        self.hint.configure(text=('  -  '.join(parts) + '  -  ') if parts else '')
        self.export_btn.configure(state='normal')
        self.draw()
        self.app.set_status('{}: {} ({} Hz, {:.2f} s)'.format(
            bank or 'Sound', self.path, summary['rate'], summary['duration']))

    def fail(self, token, msg):
        if token != self.token or not self.winfo_exists():
            return
        self.lbl.configure(text='Cannot decode sound')
        self.canvas.delete('all')
        self.canvas.create_text(16, 16, anchor='nw', width=max(200, self.canvas.winfo_width() - 30),
                                text='Cannot decode this sound:\n' + msg + '\n\nUse "View hex..." to see the bytes.',
                                fill='#d98b6a')

    def draw(self):
        c = self.canvas
        c.delete('all')
        w = max(100, c.winfo_width())
        h = max(60, c.winfo_height())
        mid = h / 2.0
        c.create_line(8, mid, w - 8, mid, fill='#2a3038')
        pts = self.points
        if not pts:
            return
        n = len(pts)
        span = w - 20
        top = h / 2.0 - 8
        for i, v in enumerate(pts):
            x = 10 + (i * span / (n - 1) if n > 1 else 0)
            amp = min(1.0, max(0.0, float(v)))
            half = amp * top
            if half < 0.6:
                half = 0.6
            c.create_line(x, mid - half, x, mid + half, fill='#e09a3a')

    def play(self):
        if not self.wav or not self.winsound:
            return
        try:
            flags = self.winsound.SND_FILENAME | self.winsound.SND_ASYNC | self.winsound.SND_NODEFAULT
            self.winsound.PlaySound(self.wav, flags)
            self.hint.configure(text='Playing...')
            self.app.set_status('Playing sound: ' + os.path.basename(self.path))
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Play failed: {}'.format(e))

    def stop(self):
        if self.winsound:
            try:
                self.winsound.PlaySound(None, 0)
            except Exception:
                pass
        if self.winfo_exists():
            self.hint.configure(text='')

    def export_wav(self):
        if not self.wav or not os.path.isfile(self.wav):
            return
        base = os.path.splitext(os.path.basename(self.path or 'sound'))[0]
        if self.streams and 0 <= self.stream_idx < len(self.streams):
            nm = self.streams[self.stream_idx]['name'] or ''
            nm = ''.join(c for c in nm if c not in '\\/:*?"<>|').strip()
            if nm:
                base = nm
        out = filedialog.asksaveasfilename(initialfile=base + '.wav', defaultextension='.wav',
                                           filetypes=[('WAV', '*.wav')])
        if not out:
            return
        try:
            shutil.copyfile(self.wav, out)
            self.app.set_status('Saved ' + out)
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Save failed: {}'.format(e))

    def destroy(self):
        if self.winsound:
            try:
                self.winsound.PlaySound(None, 0)
            except Exception:
                pass
        super().destroy()


# ---------------------------------------------------------------- readable panel

class ReadablePanel(ttk.Frame):
    """Readable, editable text decoded from a binary game file by a loader.

    views: optional list of dicts {name, loader, note, compiler}. When given,
    a drop-down switches between views (for example readable script graph and
    exact editable ADF dump).
    """

    def __init__(self, master, app, path, loader, note='', compiler=None, views=None):
        super().__init__(master)
        self.app = app
        self.path = path
        self.token = 0
        self.loader = loader
        self.compiler = compiler
        self.note_default = note
        self.views = views
        self.active_view = 0
        if views:
            self.views = list(views)
            v0 = self.views[0]
            self.loader = v0.get('loader')
            self.compiler = v0.get('compiler')
            self.note_default = v0.get('note', note)

        bar = ttk.Frame(self)
        bar.pack(side='top', fill='x', pady=(0, 4))
        if self.views and len(self.views) > 1:
            self.view_box = ttk.Combobox(bar, state='readonly', width=30,
                                         values=[v['name'] for v in self.views])
            self.view_box.current(0)
            self.view_box.bind('<<ComboboxSelected>>', self._view_changed)
            self.view_box.pack(side='left', padx=2)
        ttk.Button(bar, text='Save readable .txt...', command=self.save_txt).pack(side='left', padx=2)
        self.btn_save_as = ttk.Button(bar, text='Compile & Save As...', command=self.compile_save)
        self.btn_overwrite = ttk.Button(bar, text='Compile & Overwrite Original', command=self.compile_overwrite)
        if compiler is not None or self.views:
            self.btn_save_as.pack(side='left', padx=2)
            self.btn_overwrite.pack(side='left', padx=2)
        ttk.Button(bar, text='Open raw in hex', command=lambda: self.app.open_hex_window(self.path)).pack(side='left', padx=2)
        self.lbl = ttk.Label(bar, text=self.note_default)
        self.lbl.pack(side='left', padx=8)
        wrap = ttk.Frame(self)
        wrap.pack(fill='both', expand=True)
        self.text = tk.Text(wrap, wrap='none', undo=True, background='#141a1c', foreground='#e6e2d6',
                            insertbackground='#e6e2d6', font=('Consolas', 10))
        ys = ttk.Scrollbar(wrap, command=self.text.yview)
        xs = ttk.Scrollbar(wrap, orient='horizontal', command=self.text.xview)
        self.text.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.text.grid(row=0, column=0, sticky='nsew')
        ys.grid(row=0, column=1, sticky='ns')
        xs.grid(row=1, column=0, sticky='ew')
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self._sync_buttons()
        self.text.insert('1.0', 'Decoding...')
        self.load_async()

    def _sync_buttons(self):
        if self.btn_save_as is None:
            return
        state = 'normal' if self.compiler is not None else 'disabled'
        self.btn_save_as.configure(state=state)
        self.btn_overwrite.configure(state=state)

    def _view_changed(self, _event=None):
        if not self.views:
            return
        idx = self.view_box.current()
        if idx < 0 or idx >= len(self.views):
            return
        self.active_view = idx
        v = self.views[idx]
        self.loader = v.get('loader')
        self.compiler = v.get('compiler')
        self.note_default = v.get('note', '')
        self._sync_buttons()
        self.lbl.configure(text=self.note_default)
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', 'Decoding...')
        self.load_async()

    def load_async(self):
        token = self.token = self.token + 1
        path = self.path
        loader = self.loader

        def work():
            try:
                text = loader()
                self.after(0, lambda: self.done(token, text))
            except Exception as e:
                msg = str(e)[-400:]
                self.after(0, lambda: self.fail(token, msg))
        threading.Thread(target=work, daemon=True).start()

    def done(self, token, text):
        if token != self.token or not self.winfo_exists():
            return
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', text)
        self.text.edit_reset()
        if self.compiler is not None:
            self.lbl.configure(text='{} chars - edit values, then Compile & Save As... or Compile & Overwrite Original.'.format(len(text)))
        else:
            msg = '{} chars - readable text. Edit it and use Save readable .txt.'.format(len(text))
            if self.note_default:
                msg = self.note_default + '  |  ' + msg
            self.lbl.configure(text=msg)
        self.app.set_status('Decoded readable text: ' + self.path)

    def compile_bytes(self):
        data = self.text.get('1.0', 'end-1c')
        try:
            return self.compiler(data)
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Compile failed:\n{}'.format(e))
            return None

    def compile_save(self):
        if self.compiler is None:
            return
        res = self.compile_bytes()
        if res is None:
            return
        blob, ops = res
        base = os.path.basename(self.path or 'file')
        out = filedialog.asksaveasfilename(initialfile=base, defaultextension=os.path.splitext(base)[1],
                                           filetypes=[('Game file', '*' + os.path.splitext(base)[1]), ('All files', '*.*')])
        if not out:
            return
        try:
            with open(out, 'wb') as f:
                f.write(blob)
            self.app.set_status('Compiled {} value edit(s) -> {} ({} bytes)'.format(ops, out, len(blob)))
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Save failed: {}'.format(e))

    def compile_overwrite(self):
        if self.compiler is None or self.path is None:
            return
        if not messagebox.askyesno(APP_NAME, 'Compile edits into {}?\nA .bak copy will be made.\n\nThe game uses this file only after you add and deploy it in the Mod Organizer.'.format(os.path.basename(self.path))):
            return
        res = self.compile_bytes()
        if res is None:
            return
        blob, ops = res
        if ops == 0:
            messagebox.showinfo(APP_NAME, 'No value edits found. Nothing was written.')
            return
        try:
            backup_file(self.path)
            with open(self.path, 'wb') as f:
                f.write(blob)
            self.app.set_status('Compiled {} value edit(s) into {} ({} bytes).'.format(ops, self.path, len(blob)))
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Write failed: {}'.format(e))

    def fail(self, token, msg):
        if token != self.token or not self.winfo_exists():
            return
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', 'Cannot decode this file to readable text.\n\n' + msg +
                         '\n\nUse "Open raw in hex" to view or edit the bytes.')

    def save_txt(self):
        data = self.text.get('1.0', 'end-1c')
        init = os.path.basename(self.path or 'file') + '.readable.txt'
        out = filedialog.asksaveasfilename(initialfile=init, defaultextension='.txt',
                                           filetypes=[('Text', '*.txt'), ('All files', '*.*')])
        if not out:
            return
        try:
            with open(out, 'w', encoding='utf-8', newline='') as f:
                f.write(data)
            self.app.set_status('Saved readable copy: ' + out)
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Save failed: {}'.format(e))


# ---------------------------------------------------------------- animation panel

def guess_skeleton(rel, skels):
    """Pick a likely skeleton .bsk for an animation path."""
    low = rel.lower()
    parts = low.split('/')

    def pick(pred):
        found = [s for s in skels if pred(s.lower())]
        if found:
            found.sort(key=len)
            return found[0]
        return None

    if '/machines/' in low:
        i = parts.index('machines')
        if i + 1 < len(parts):
            m = parts[i + 1]
            hit = pick(lambda s: '/machines/' in s and m in os.path.basename(s))
            if hit:
                return hit
    if '/vehicles/' in low:
        i = parts.index('vehicles')
        if i + 1 < len(parts):
            v = parts[i + 1].split('.')[0]
            hit = pick(lambda s: '/vehicles/' in s and v in os.path.basename(s))
            if hit:
                return hit
    if '/weapons/' in low:
        hit = pick(lambda s: '/humans/sk100.bsk' in s)
        if hit:
            return hit
    for name in ('/humans/sk100.bsk', 'human', 'player'):
        hit = pick(lambda s, n=name: n in s)
        if hit:
            return hit
    return skels[0] if skels else ''


class AnimationPanel(ttk.Frame):
    """Converts a .ban Havok animation to GLTF and plays a skeleton preview."""

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.path = None
        self.rel = None
        self.gltf = None
        self.gif_frames = []
        self.gif_durations = []
        self.gif_index = 0
        self.photo = None
        self.token = 0
        self._tick_id = None

        bar = ttk.Frame(self)
        bar.pack(side='top', fill='x', pady=(0, 4))
        ttk.Label(bar, text='Skeleton').pack(side='left')
        self.skel_var = tk.StringVar()
        self.skel_box = ttk.Combobox(bar, textvariable=self.skel_var, width=56, state='readonly')
        self.skel_box.pack(side='left', padx=4)
        ttk.Button(bar, text='Preview animation', command=self.start_preview).pack(side='left', padx=2)
        ttk.Button(bar, text='Open in Blender (play)', command=self.open_blender).pack(side='left', padx=2)
        ttk.Button(bar, text='Save GLTF...', command=self.save_gltf).pack(side='left', padx=2)
        ttk.Button(bar, text='View hex...', command=lambda: self.app.open_hex_window(self.path)).pack(side='left', padx=2)
        self.info = ttk.Label(self, text='')
        self.info.pack(side='top', anchor='w', pady=(0, 4))
        self.canvas = tk.Label(self, text='', background='#151b1d', foreground='#98a19c',
                               justify='center')
        self.canvas.pack(side='top', fill='both', expand=True)

    def load(self, path):
        self.path = path
        self.rel = B.rel_vpath(path, self.app.root_dir)
        self.gltf = None
        self.gif_frames = []
        self.photo = None
        self.cancel_tick()
        if not self.rel:
            self.canvas.configure(image='', text='This file is outside the unpacked root folder.')
            return
        skels = self.app.skeleton_list()
        self.skel_box.configure(values=skels)
        self.skel_var.set(guess_skeleton(self.rel, skels))
        self.start_preview()

    def cancel_tick(self):
        if self._tick_id is not None:
            try:
                self.after_cancel(self._tick_id)
            except Exception:
                pass
            self._tick_id = None

    def start_preview(self):
        token = self.token = self.token + 1
        self.cancel_tick()
        self.gltf = None
        self.gif_frames = []
        self.photo = None
        self.canvas.configure(image='', text='Converting animation to GLTF...')
        self.info.configure(text='')
        if not self.rel:
            return
        if not self.app.apex.ok:
            self.canvas.configure(image='', text='ApexPredator or game archives not found.\nUse View hex, or set up tools/apexpredator.')
            return
        rel = self.rel
        skel = self.skel_var.get()

        def work():
            try:
                gltf = self.app.apex_export_anim(rel, skel)
                info = B.gltf_info(gltf)
                self.after(0, lambda: self.converted(token, gltf, info))
                gif = self.app.anim_gif(gltf)
                self.after(0, lambda: self.ready(token, gltf, info, gif))
            except Exception as e:
                msg = str(e)[-300:]
                self.after(0, lambda: self.fail(token, msg))
        threading.Thread(target=work, daemon=True).start()

    def converted(self, token, gltf, info):
        if token != self.token or not self.winfo_exists():
            return
        self.gltf = gltf
        anims = info.get('animations', [])
        if anims:
            a = anims[0]
            self.info.configure(text='Animation: {}  -  {:.2f} s, {} frames, {} channels, {} bones'.format(
                a.get('name', ''), a.get('duration', 0.0), a.get('frames', 0), a.get('channels', 0), info.get('nodes', 0)))
        self.canvas.configure(image='', text='GLTF ready. Rendering preview frames...')

    def ready(self, token, gltf, info, gif):
        if token != self.token or not self.winfo_exists():
            return
        try:
            self.gif_frames = []
            self.gif_durations = []
            im = Image.open(gif)
            for i in range(getattr(im, 'n_frames', 1)):
                im.seek(i)
                fr = im.convert('RGB')
                fr.thumbnail((820, 620))
                self.gif_frames.append(ImageTk.PhotoImage(fr))
                self.gif_durations.append(im.info.get('duration', 100) or 100)
            self.gif_index = 0
            self.tick()
            self.app.set_status('Animation preview: ' + self.path)
        except Exception as e:
            self.canvas.configure(image='', text='Preview failed: ' + str(e)[-200:])

    def tick(self):
        if not self.winfo_exists() or not self.gif_frames:
            return
        if self.token == 0:
            return
        i = self.gif_index % len(self.gif_frames)
        self.photo = self.gif_frames[i]
        self.canvas.configure(image=self.photo, text='')
        self.gif_index += 1
        self._tick_id = self.after(int(self.gif_durations[i]), self.tick)

    def fail(self, token, msg):
        if token != self.token or not self.winfo_exists():
            return
        self.canvas.configure(image='', text='Cannot convert animation: ' + msg)

    def open_blender(self):
        if not self.gltf or not os.path.isfile(self.gltf):
            messagebox.showinfo(APP_NAME, 'Wait for the preview conversion to finish first.')
            return
        blender = find_blender()
        if not blender:
            messagebox.showinfo(APP_NAME, 'Blender was not found.')
            return
        try:
            subprocess.Popen([blender, self.gltf])
            self.app.set_status('Opened animation in Blender. Press Space to play.')
        except Exception as e:
            messagebox.showerror(APP_NAME, str(e))

    def save_gltf(self):
        if not self.gltf or not os.path.isfile(self.gltf):
            messagebox.showinfo(APP_NAME, 'Wait for the preview conversion to finish first.')
            return
        base = os.path.splitext(os.path.basename(self.path))[0]
        out = filedialog.asksaveasfilename(initialfile=base + '.gltf', defaultextension='.gltf',
                                           filetypes=[('GLTF', '*.gltf')])
        if not out:
            return
        try:
            import shutil
            shutil.copyfile(self.gltf, out)
            self.app.set_status('Saved ' + out)
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Save failed: {}'.format(e))

    def destroy(self):
        self.cancel_tick()
        super().destroy()


# ---------------------------------------------------------------- text panel

class TextPanel(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.path = None
        bar = ttk.Frame(self)
        bar.pack(side='top', fill='x', pady=(0, 4))
        ttk.Button(bar, text='Save', command=self.save).pack(side='left', padx=2)
        ttk.Button(bar, text='Save As...', command=self.save_as).pack(side='left', padx=2)
        ttk.Button(bar, text='View hex...', command=lambda: self.app.open_hex_window(self.path)).pack(side='left', padx=2)
        self.lbl = ttk.Label(bar, text='')
        self.lbl.pack(side='left', padx=8)
        wrap = ttk.Frame(self)
        wrap.pack(fill='both', expand=True)
        self.text = tk.Text(wrap, wrap='none', undo=True, background='#141a1c', foreground='#e6e2d6',
                            insertbackground='#e6e2d6', font=('Consolas', 10))
        ys = ttk.Scrollbar(wrap, command=self.text.yview)
        xs = ttk.Scrollbar(wrap, orient='horizontal', command=self.text.xview)
        self.text.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.text.grid(row=0, column=0, sticky='nsew')
        ys.grid(row=0, column=1, sticky='ns')
        xs.grid(row=1, column=0, sticky='ew')
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)

    def load(self, path, content):
        self.path = path
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', content)
        self.text.edit_reset()
        self.lbl.configure(text='{} chars - editable'.format(len(content)))

    def save(self):
        if not self.path:
            return
        data = self.text.get('1.0', 'end-1c')
        try:
            backup_file(self.path)
            with open(self.path, 'w', encoding='utf-8', newline='') as f:
                f.write(data)
            self.app.set_status('Saved ' + self.path + ' (.bak kept)')
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Save failed: {}'.format(e))

    def save_as(self):
        if not self.path:
            return
        out = filedialog.asksaveasfilename(initialfile=os.path.basename(self.path))
        if not out:
            return
        try:
            with open(out, 'w', encoding='utf-8', newline='') as f:
                f.write(self.text.get('1.0', 'end-1c'))
            self.app.set_status('Saved ' + out)
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Save failed: {}'.format(e))


# ---------------------------------------------------------------- hex panel

class HexPanel(ttk.Frame):
    def __init__(self, master, app, path=None, closeable=False):
        super().__init__(master)
        self.app = app
        self.path = path
        self.data = None
        self.truncated = False
        self.selected = 0
        self.closeable = closeable

        bar = ttk.Frame(self)
        bar.pack(side='top', fill='x', pady=(0, 4))
        ttk.Button(bar, text='Save', command=self.save).pack(side='left', padx=2)
        ttk.Button(bar, text='Save As...', command=self.save_as).pack(side='left', padx=2)
        ttk.Label(bar, text='Offset hex').pack(side='left', padx=(10, 2))
        self.off_var = tk.StringVar()
        ttk.Entry(bar, textvariable=self.off_var, width=10).pack(side='left')
        ttk.Label(bar, text='Byte hex').pack(side='left', padx=(8, 2))
        self.byte_var = tk.StringVar()
        ttk.Entry(bar, textvariable=self.byte_var, width=4).pack(side='left')
        ttk.Button(bar, text='Set byte', command=self.set_byte).pack(side='left', padx=3)
        ttk.Label(bar, text='Find text').pack(side='left', padx=(10, 2))
        self.find_var = tk.StringVar()
        ttk.Entry(bar, textvariable=self.find_var, width=14).pack(side='left')
        ttk.Button(bar, text='Find', command=self.find).pack(side='left', padx=3)
        self.info = ttk.Label(bar, text='')
        self.info.pack(side='left', padx=8)

        wrap = ttk.Frame(self)
        wrap.pack(fill='both', expand=True)
        self.text = tk.Text(wrap, wrap='none', background='#141a1c', foreground='#e6e2d6',
                            font=('Consolas', 10), cursor='arrow')
        ys = ttk.Scrollbar(wrap, command=self.text.yview)
        self.text.configure(yscrollcommand=ys.set)
        self.text.grid(row=0, column=0, sticky='nsew')
        ys.grid(row=0, column=1, sticky='ns')
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.text.tag_configure('sel', background='#8a5d1c')
        self.text.bind('<Button-1>', self.on_click)

    def load(self, path):
        self.path = path
        size = os.path.getsize(path)
        with open(path, 'rb') as f:
            self.data = bytearray(f.read(HEX_PREVIEW_LIMIT + 1))
        self.truncated = len(self.data) > HEX_PREVIEW_LIMIT
        if self.truncated:
            self.data = self.data[:HEX_PREVIEW_LIMIT]
        self.selected = 0
        self.info.configure(text='{}{}'.format(human_size(size), ' (first 2 MB loaded)' if self.truncated else ''))
        self.refresh()

    def refresh(self):
        lines = []
        data = self.data or b''
        for off in range(0, len(data), 16):
            chunk = data[off:off + 16]
            hx = ' '.join('{:02x}'.format(b) for b in chunk)
            asc = ''.join(chr(b) if 32 <= b < 127 else '.' for b in chunk)
            lines.append('{:08x}  {:<47}  {}'.format(off, hx, asc))
        self.text.configure(state='normal')
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', '\n'.join(lines))
        self.text.configure(state='disabled')
        self.mark_selected()

    def mark_selected(self):
        self.text.tag_remove('sel', '1.0', 'end')
        if self.data is None:
            return
        row = self.selected // 16
        col = 10 + (self.selected % 16) * 3
        idx = '{}.{}'.format(row + 1, col)
        self.text.tag_add('sel', idx, '{}+2c'.format(idx))
        self.text.see(idx)

    def on_click(self, event):
        if self.data is None:
            return
        try:
            line = int(self.text.index('@{},{} linestart'.format(event.x, event.y)).split('.')[0])
            col = int(self.text.index('@{},{}'.format(event.x, event.y)).split('.')[1])
        except Exception:
            return
        if col < 10 or col > 57:
            return
        byte_i = (col - 10) // 3
        if byte_i > 15:
            return
        off = (line - 1) * 16 + byte_i
        if 0 <= off < len(self.data):
            self.selected = off
            self.off_var.set('{:x}'.format(off))
            self.byte_var.set('{:02x}'.format(self.data[off]))
            self.mark_selected()

    def set_byte(self):
        if self.data is None:
            return
        try:
            off = int(self.off_var.get().strip().replace('0x', ''), 16)
            val = int(self.byte_var.get().strip().replace('0x', ''), 16)
            if not (0 <= off < len(self.data) and 0 <= val <= 255):
                raise ValueError
        except ValueError:
            messagebox.showinfo(APP_NAME, 'Enter a hex offset and a byte value 00-FF.')
            return
        self.data[off] = val
        self.selected = off
        self.refresh()
        self.off_var.set('{:x}'.format(off))
        self.byte_var.set('{:02x}'.format(val))

    def find(self):
        if self.data is None:
            return
        needle = self.find_var.get().encode('utf-8', 'ignore')
        if not needle:
            return
        pos = bytes(self.data).find(needle, self.selected + 1)
        if pos < 0:
            pos = bytes(self.data).find(needle)
        if pos >= 0:
            self.selected = pos
            self.off_var.set('{:x}'.format(pos))
            self.byte_var.set('{:02x}'.format(self.data[pos]))
            self.mark_selected()
            self.app.set_status('Found at 0x{:x}'.format(pos))
        else:
            self.app.set_status('Not found: ' + self.find_var.get())

    def save(self):
        if self.path is None or self.data is None:
            return
        if self.truncated:
            messagebox.showinfo(APP_NAME, 'This file is larger than the 2 MB edit window, so Save is disabled. Use Save As for the loaded part.')
            return
        if not messagebox.askyesno(APP_NAME, 'Overwrite {}?\nA .bak copy will be made.'.format(os.path.basename(self.path))):
            return
        try:
            backup_file(self.path)
            with open(self.path, 'wb') as f:
                f.write(bytes(self.data))
            self.app.set_status('Saved ' + self.path + ' (.bak kept)')
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Save failed: {}'.format(e))

    def save_as(self):
        if self.data is None:
            return
        out = filedialog.asksaveasfilename(initialfile=os.path.basename(self.path or 'file.bin'))
        if not out:
            return
        try:
            with open(out, 'wb') as f:
                f.write(bytes(self.data))
            self.app.set_status('Saved ' + out)
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Save failed: {}'.format(e))


# ---------------------------------------------------------------- mod organizer

class ModsWindow(tk.Toplevel):
    """Mod organizer: create mods, add files, deploy/undeploy to dropzone."""

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.title('Mod Manager')
        self.geometry('1120x740')
        self.minsize(940, 600)
        game = app.game_dir if valid_game_dir(getattr(app, 'game_dir', '')) else None
        if game:
            self.game = game
            self.moddev = os.path.join(game, 'ModDev')
        else:
            self.moddev = M.find_moddev_root(app.root_dir, app_dir())
            self.game = os.path.dirname(self.moddev) if self.moddev else None
        self.store = M.ModStore(self.moddev, self.game) if self.moddev else None
        self.mod_rows = []
        self.file_rows = []

        top = ttk.Frame(self, padding=(8, 6))
        top.pack(side='top', fill='x')
        row1 = ttk.Frame(top)
        row1.pack(side='top', fill='x')
        row2 = ttk.Frame(top)
        row2.pack(side='top', fill='x', pady=(4, 0))
        for text, cmd in [
            ('New Mod...', self.new_mod), ('Add Selected File', self.add_selected),
            ('Remove File', self.remove_file),
            ('Enable (Deploy)', self.deploy), ('Disable (Undeploy)', self.undeploy),
        ]:
            ttk.Button(row1, text=text, command=cmd).pack(side='left', padx=2)
        for text, cmd in [
            ('Enable All', self.deploy_all), ('Disable All', self.undeploy_all),
            ('Add Example Mods', self.add_examples),
            ('Install In-Game Menu...', self.install_overlay),
            ('Remove In-Game Menu', self.remove_overlay),
            ('Refresh', self.refresh),
            ('Open Mods Folder', lambda: self.open_folder(self.store.mods_dir if self.store else '')),
            ('Open Dropzone', lambda: self.open_folder(self.store.dropzone if self.store else '')),
        ]:
            ttk.Button(row2, text=text, command=cmd).pack(side='left', padx=2)

        self.info = ttk.Label(self, text='')
        self.info.pack(side='top', anchor='w', padx=10)
        self.update_info()

        paned = ttk.PanedWindow(self, orient='horizontal')
        paned.pack(fill='both', expand=True, padx=8, pady=6)
        left = ttk.Frame(paned)
        paned.add(left, weight=2)
        self.tree = ttk.Treeview(left, columns=('files', 'status'), show='tree headings', selectmode='browse')
        self.tree.heading('#0', text='Mod')
        self.tree.heading('files', text='Files')
        self.tree.heading('status', text='State')
        self.tree.column('#0', width=200, anchor='w')
        self.tree.column('files', width=55, anchor='e', stretch=False)
        self.tree.column('status', width=130, anchor='w', stretch=False)
        ys = ttk.Scrollbar(left, command=self.tree.yview)
        self.tree.configure(yscrollcommand=ys.set)
        self.tree.pack(side='left', fill='both', expand=True)
        ys.pack(side='right', fill='y')
        self.tree.bind('<<TreeviewSelect>>', self.on_select)

        right = ttk.Frame(paned)
        paned.add(right, weight=3)
        self.meta = ttk.Label(right, text='Select a mod', justify='left', wraplength=520)
        self.meta.pack(side='top', anchor='w', pady=(0, 6))
        self.ftree = ttk.Treeview(right, columns=('state',), show='tree headings', selectmode='browse', height=8)
        self.ftree.heading('#0', text='File in mod (path in dropzone)')
        self.ftree.heading('state', text='State')
        self.ftree.column('#0', width=360, anchor='w')
        self.ftree.column('state', width=90, anchor='w', stretch=False)
        self.ftree.pack(side='top', fill='x', expand=False)
        ttk.Label(right, text='Log').pack(side='top', anchor='w', pady=(6, 2))
        self.logtext = tk.Text(right, height=10, wrap='word', background='#141a1c', foreground='#e6e2d6',
                               font=('Consolas', 9))
        self.logtext.pack(side='top', fill='both', expand=True)
        self.logtext.configure(state='disabled')

        if self.store:
            self.refresh()
        else:
            self.write_log('Game folder or ModDev folder was not found. Click Game Folder... in the main window to link the game.')

    def update_info(self):
        menu_state = 'not installed'
        st = self.load_overlay_state()
        if st:
            target = os.path.join(self.game, 'xinput9_1_0.dll') if self.game else ''
            if target and os.path.isfile(target) and M.sha256_file(target) == st.get('hash'):
                menu_state = 'installed (press F8 in game)'
            else:
                menu_state = 'state found, file missing or changed'
        self.info.configure(text=('ModDev: {}\nGame: {}\nIn-game mod menu DLL: {}'.format(
            self.moddev or '(not found)', self.game or '', menu_state)))

    def write_log(self, msg):
        self.logtext.configure(state='normal')
        self.logtext.insert('end', msg.rstrip() + '\n')
        self.logtext.see('end')
        self.logtext.configure(state='disabled')

    def open_folder(self, path):
        if path and os.path.isdir(path):
            subprocess.Popen(['explorer', os.path.normpath(path)])
        else:
            messagebox.showinfo(APP_NAME, 'Folder does not exist yet: ' + str(path))

    def refresh(self):
        if not self.store:
            return
        try:
            os.makedirs(self.store.mods_dir, exist_ok=True)
            mods = self.store.list_mods()
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Cannot read mods: {}'.format(e))
            return
        sel = self.selected_mod()
        self.tree.delete(*self.tree.get_children())
        self.mod_rows = mods
        for i, m in enumerate(mods):
            if m['modified'] or m['missing']:
                state = 'enabled (changed)'
            elif m['deployed'] or m['recorded']:
                state = 'enabled'
            elif m.get('builtin') and m.get('enabled'):
                state = 'enabled (in game)'
            else:
                state = 'disabled'
            self.tree.insert('', 'end', iid=str(i), text=m['name'], values=(len(m['files']), state))
        if mods:
            idx = 0
            for i, m in enumerate(mods):
                if m['name'] == sel:
                    idx = i
            self.tree.selection_set(str(idx))
            self.show_mod(idx)
        else:
            self.meta.configure(text='No mods yet. Click "New Mod..." to make one.')
            self.ftree.delete(*self.ftree.get_children())
            self.file_rows = []
        self.update_info()

    def selected_mod(self):
        sel = self.tree.selection()
        if not sel:
            return None
        try:
            return self.mod_rows[int(sel[0])]['name']
        except Exception:
            return None

    def on_select(self, _event=None):
        sel = self.tree.selection()
        if sel:
            try:
                self.show_mod(int(sel[0]))
            except Exception:
                pass

    def show_mod(self, index):
        m = self.mod_rows[index]
        lines = ['{}  ({})'.format(m['title'], m['name'])]
        if m['version']:
            lines.append('Version: {}'.format(m['version']))
        if m['author']:
            lines.append('Author: {}'.format(m['author']))
        if m['description']:
            lines.append(m['description'])
        if m.get('zip'):
            lines.append('Zip mod: {} (read-only; edit the zip, then click Refresh)'.format(
                os.path.basename(m.get('zip_path', ''))))
        if m.get('builtin'):
            lines.append('Built-in in-game feature ({}): toggle it in the in-game F8 menu or with its '
                         'hotkey (F6 for God Mode). It deploys no files.'.format(m.get('builtin')))
        lines.append('State: {} enabled file(s) in dropzone  |  changed/missing: {}'.format(
            len(m['deployed']), len(m['modified']) + len(m['missing'])))
        self.meta.configure(text='\n'.join(lines))
        self.ftree.delete(*self.ftree.get_children())
        self.file_rows = m['files']
        for i, rel in enumerate(m['files']):
            if rel in m['modified']:
                st = 'changed'
            elif rel in m['missing']:
                st = 'missing'
            elif rel in m['deployed']:
                st = 'deployed'
            else:
                st = 'in mod'
            self.ftree.insert('', 'end', iid=str(i), text=rel, values=(st,))

    def deploy_all(self):
        if not self.store:
            return
        mods = [m['name'] for m in self.store.list_mods()]
        if not mods:
            return
        if not messagebox.askyesno(APP_NAME, 'Enable all {} mods?\nMods that conflict on a file are skipped.'.format(len(mods))):
            return
        done = 0
        for name in mods:
            try:
                st = self.store.load_state()
                if st['mods'].get(name, {}).get('files'):
                    self.write_log('Skip (already enabled): ' + name)
                    continue
                log = self.store.deploy_mod(name)
                done += 1
                self.write_log('Enabled {}:\n  {}'.format(name, '\n  '.join(log)))
            except Exception as e:
                self.write_log('Skip {}: {}'.format(name, e))
        self.refresh()
        self.app.set_status('Enabled {} mod(s)'.format(done))

    def undeploy_all(self):
        if not self.store:
            return
        st = self.store.load_state()
        names = sorted(n for n, info in st['mods'].items() if (info or {}).get('files'))
        if not names:
            messagebox.showinfo(APP_NAME, 'No mods are enabled.')
            return
        if not messagebox.askyesno(APP_NAME, 'Disable all {} enabled mods?\nBackups are restored and mod files are removed from dropzone.'.format(len(names))):
            return
        done = 0
        for name in names:
            try:
                log = self.store.undeploy_mod(name, force=True)
                done += 1
                self.write_log('Disabled {}:\n  {}'.format(name, '\n  '.join(log)))
            except Exception as e:
                self.write_log('Disable failed {}: {}'.format(name, e))
        self.refresh()
        self.app.set_status('Disabled {} mod(s)'.format(done))

    def add_examples(self):
        if not self.store:
            return
        if self.app.deca is None:
            messagebox.showerror(APP_NAME, 'The DECA database was not found, so example mods cannot be built.')
            return
        try:
            self.write_log('Building example mods...')
            res = EX.build_example_mods(self.app.deca, self.store, log=self.write_log)
            for name, nfiles, nops in res:
                self.write_log('Example ready: {} ({} file(s), {} value edit(s))'.format(name, nfiles, nops))
            self.refresh()
            messagebox.showinfo(APP_NAME, 'Example mods are ready in the Mod Manager list.\n'
                                        'Select one and click Enable (Deploy) to turn it on.')
            self.app.set_status('Example mods ready: {}'.format(', '.join(r[0] for r in res)))
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Example mods failed: {}'.format(e))
            self.write_log('Example mods failed: ' + str(e))

    def new_mod(self):
        if not self.store:
            return
        win = tk.Toplevel(self)
        win.title('New Mod')
        win.transient(self)
        win.grab_set()
        fields = [('Name (folder)', 'name'), ('Title', 'title'), ('Version', 'version'),
                  ('Author', 'author'), ('Description', 'description')]
        vars_ = {}
        for r, (label, key) in enumerate(fields):
            ttk.Label(win, text=label).grid(row=r, column=0, sticky='e', padx=6, pady=4)
            v = tk.StringVar(value='1.0' if key == 'version' else '')
            vars_[key] = v
            ttk.Entry(win, textvariable=v, width=46).grid(row=r, column=1, sticky='w', padx=6, pady=4)

        def create():
            try:
                self.store.create_mod(vars_['name'].get().strip(), vars_['title'].get().strip(),
                                      vars_['version'].get().strip() or '1.0', vars_['author'].get().strip(),
                                      vars_['description'].get().strip())
                win.destroy()
                self.write_log('Created mod: ' + vars_['name'].get().strip())
                self.refresh()
            except Exception as e:
                messagebox.showerror(APP_NAME, str(e), parent=win)
        bar = ttk.Frame(win)
        bar.grid(row=len(fields), column=0, columnspan=2, pady=8)
        ttk.Button(bar, text='Create', command=create).pack(side='left', padx=4)
        ttk.Button(bar, text='Cancel', command=win.destroy).pack(side='left', padx=4)

    def add_selected(self):
        if not self.store:
            return
        mod = self.selected_mod()
        if not mod:
            messagebox.showinfo(APP_NAME, 'Select a mod in the list first.')
            return
        path = self.app.current_path
        if not path or not os.path.isfile(path):
            messagebox.showinfo(APP_NAME, 'Select a file in the main window first.')
            return
        rel = B.rel_vpath(path, self.app.root_dir)
        if not rel:
            messagebox.showinfo(APP_NAME, 'This file is outside the unpacked root folder, so it has no game path.')
            return
        try:
            self.store.add_file(mod, path, rel)
            self.write_log('Added {} to mod {}'.format(rel, mod))
            self.refresh()
            self.app.set_status('Added to mod {}: {}'.format(mod, rel))
        except Exception as e:
            messagebox.showerror(APP_NAME, str(e))

    def remove_file(self):
        if not self.store:
            return
        mod = self.selected_mod()
        sel = self.ftree.selection()
        if not mod or not sel:
            messagebox.showinfo(APP_NAME, 'Select a mod and one of its files first.')
            return
        rel = self.file_rows[int(sel[0])]
        if not messagebox.askyesno(APP_NAME, 'Remove {} from mod {}?'.format(rel, mod)):
            return
        try:
            self.store.remove_file(mod, rel)
            self.write_log('Removed {} from {}'.format(rel, mod))
            self.refresh()
        except Exception as e:
            messagebox.showerror(APP_NAME, str(e))

    def deploy(self):
        if not self.store:
            return
        mod = self.selected_mod()
        if not mod:
            messagebox.showinfo(APP_NAME, 'Select a mod first.')
            return
        if not messagebox.askyesno(APP_NAME,
                                   'Deploy mod "{}" to dropzone?\nExisting dropzone files are backed up first.'.format(mod)):
            return
        try:
            log = self.store.deploy_mod(mod)
            self.write_log('Deployed {}:\n  {}'.format(mod, '\n  '.join(log)))
            self.refresh()
            self.app.set_status('Deployed mod ' + mod)
        except Exception as e:
            messagebox.showerror(APP_NAME, str(e))
            self.write_log('Deploy failed: ' + str(e))

    def undeploy(self):
        if not self.store:
            return
        mod = self.selected_mod()
        if not mod:
            messagebox.showinfo(APP_NAME, 'Select a mod first.')
            return
        if not messagebox.askyesno(APP_NAME, 'Undeploy mod "{}"?\nBackups are restored and deployed files are removed.'.format(mod)):
            return
        try:
            try:
                log = self.store.undeploy_mod(mod)
            except RuntimeError as e:
                msg = str(e)
                if 'changed after deploy' in msg:
                    if not messagebox.askyesno(APP_NAME, msg + '\n\nForce undeploy anyway?'):
                        return
                    log = self.store.undeploy_mod(mod, force=True)
                else:
                    raise
            self.write_log('Undeployed {}:\n  {}'.format(mod, '\n  '.join(log)))
            self.refresh()
            self.app.set_status('Undeployed mod ' + mod)
        except Exception as e:
            messagebox.showerror(APP_NAME, str(e))
            self.write_log('Undeploy failed: ' + str(e))

    # ---------------------------------------------------- in-game menu DLL
    def overlay_state_path(self):
        return os.path.join(self.store.moddev, 'state', 'overlay_dll.json')

    def load_overlay_state(self):
        try:
            with open(self.overlay_state_path(), 'r', encoding='utf-8') as f:
                return json.load(f) or {}
        except Exception:
            return {}

    def overlay_dll_path(self):
        cands = [
            os.path.join(resource_dir(), 'gz-mod-loader', 'xinput9_1_0.dll'),
            os.path.join(app_dir(), 'gz-mod-loader', 'xinput9_1_0.dll'),
            os.path.join(self.store.moddev, 'apps', 'gz-mod-loader', 'dist', 'xinput9_1_0.dll'),
        ]
        for c in cands:
            if os.path.isfile(c):
                return c
        return None

    def install_overlay(self):
        if not self.store or not self.game:
            return
        dll = self.overlay_dll_path()
        if not dll:
            messagebox.showerror(APP_NAME, 'In-game menu DLL not found.\nBuild it first: apps\\gz-mod-loader\\dist\\xinput9_1_0.dll')
            return
        target = os.path.join(self.game, 'xinput9_1_0.dll')
        st = self.load_overlay_state()
        if os.path.isfile(target) and st and M.sha256_file(target) == st.get('hash') and \
                M.sha256_file(target) == M.sha256_file(dll):
            messagebox.showinfo(APP_NAME, 'The in-game mod menu is already installed.\nStart the game and press F8.')
            return
        if not messagebox.askyesno(APP_NAME,
                                   'Install the in-game mod menu?\n\nThis copies xinput9_1_0.dll (ImprovisedGZ Loader) to:\n{}\n\n'
                                   'The game loads it at start. Press F8 in game to open the mod list.\n'
                                   'An existing xinput9_1_0.dll is backed up first and can be restored with Remove In-Game Menu.'.format(target)):
            return
        try:
            backup = None
            if os.path.isfile(target):
                if st and M.sha256_file(target) == st.get('hash'):
                    backup = st.get('backup')
                else:
                    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
                    bdir = os.path.join(self.store.backups_dir, '{}-overlay-dll'.format(stamp))
                    os.makedirs(bdir, exist_ok=True)
                    bpath = os.path.join(bdir, 'xinput9_1_0.dll')
                    shutil.copy2(target, bpath)
                    backup = os.path.relpath(bpath, self.store.moddev).replace('\\', '/')
            shutil.copy2(dll, target)
            state = {'hash': M.sha256_file(target), 'backup': backup,
                     'installed_at': datetime.datetime.now().isoformat(timespec='seconds')}
            os.makedirs(os.path.dirname(self.overlay_state_path()), exist_ok=True)
            with open(self.overlay_state_path(), 'w', encoding='utf-8') as f:
                json.dump(state, f, indent=2)
            self.write_log('Installed in-game mod menu DLL to ' + target)
            self.update_info()
            messagebox.showinfo(APP_NAME, 'In-game mod menu installed.\n\nStart the game and press F8.\nUse Remove In-Game Menu to uninstall it.')
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Install failed: {}'.format(e))
            self.write_log('Install in-game menu failed: ' + str(e))

    def remove_overlay(self):
        if not self.store or not self.game:
            return
        target = os.path.join(self.game, 'xinput9_1_0.dll')
        st = self.load_overlay_state()
        if not os.path.isfile(target) and not st:
            messagebox.showinfo(APP_NAME, 'The in-game mod menu is not installed.')
            return
        if not messagebox.askyesno(APP_NAME, 'Remove the in-game mod menu?\n\nThis deletes or restores:\n{}\n\nClose the game first.'.format(target)):
            return
        try:
            if st and os.path.isfile(target) and M.sha256_file(target) != st.get('hash'):
                if not messagebox.askyesno(APP_NAME, 'xinput9_1_0.dll in the game folder changed after install.\nRemove it anyway? (The backup, if any, is restored.)'):
                    return
            restored = False
            backup = st.get('backup') if st else None
            if os.path.isfile(target):
                if backup:
                    bpath = os.path.join(self.store.moddev, backup.replace('/', os.sep))
                    if os.path.isfile(bpath):
                        shutil.copy2(bpath, target)
                        restored = True
                if not restored:
                    os.remove(target)
            if os.path.isfile(self.overlay_state_path()):
                os.remove(self.overlay_state_path())
            self.write_log('Removed in-game mod menu DLL' + (' (backup restored)' if restored else ''))
            self.update_info()
            messagebox.showinfo(APP_NAME, 'In-game mod menu removed (original file restored).' if restored else 'In-game mod menu removed.')
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Remove failed: {}'.format(e))
            self.write_log('Remove in-game menu failed: ' + str(e))


# ---------------------------------------------------------------- local AI assistant

AI_SYSTEM = (
    'You are the local AI assistant inside ImprovisedGZ Studio, a viewer and editor for unpacked Generation Zero '
    '(Avalanche APEX engine) game files. You help the user decode file data and make careful edits. '
    'Be concise and practical. Use only the context given; do not invent fields or values; say when unsure. '
    'If you propose a complete replacement for the text in the editor, put the full new text in one fenced '
    'code block marked text at the very end of your answer. Do not suggest edits that touch the game archives. '
    'Mods are deployed to the dropzone folder with the Mods window.'
)


class AIWindow(tk.Toplevel):
    """Local AI helper: explains the selected file and suggests editor text changes."""

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.title('AI Assistant (local model)')
        self.geometry('660x800')
        self.minsize(520, 600)
        self.messages = []
        self.last_reply = ''
        self.busy = False

        top = ttk.Frame(self, padding=(8, 6))
        top.pack(side='top', fill='x')
        ttk.Label(top, text='Model').pack(side='left')
        self.model_var = tk.StringVar()
        self.model_box = ttk.Combobox(top, textvariable=self.model_var, width=36, state='readonly')
        self.model_box.pack(side='left', padx=4)
        ttk.Button(top, text='Refresh', command=self.refresh_models).pack(side='left', padx=2)
        ttk.Button(top, text='Start Ollama', command=self.start_ollama).pack(side='left', padx=2)
        self.status = ttk.Label(top, text='Checking Ollama...')
        self.status.pack(side='left', padx=6)

        bar = ttk.Frame(self, padding=(8, 0))
        bar.pack(side='top', fill='x')
        self.attach_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text='Attach selected file', variable=self.attach_var).pack(side='left')
        ttk.Button(bar, text='Explain file', command=self.explain).pack(side='left', padx=6)
        ttk.Button(bar, text='Apply last answer to editor', command=self.apply_to_editor).pack(side='left', padx=2)
        self.ctx_lbl = ttk.Label(bar, text='', foreground='#98a19c')
        self.ctx_lbl.pack(side='left', padx=6)

        wrap = ttk.Frame(self, padding=(8, 4))
        wrap.pack(side='top', fill='both', expand=True)
        self.chat = tk.Text(wrap, wrap='word', background='#141a1c', foreground='#e6e2d6',
                            font=('Segoe UI', 10), padx=8, pady=6, state='disabled')
        ys = ttk.Scrollbar(wrap, command=self.chat.yview)
        self.chat.configure(yscrollcommand=ys.set)
        self.chat.grid(row=0, column=0, sticky='nsew')
        ys.grid(row=0, column=1, sticky='ns')
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.chat.tag_configure('user', foreground='#e2a13c', spacing1=6)
        self.chat.tag_configure('ai', foreground='#e8e2d4', spacing1=6)
        self.chat.tag_configure('sys', foreground='#98a19c')

        bottom = ttk.Frame(self, padding=(8, 4, 8, 8))
        bottom.pack(side='top', fill='x')
        self.input = tk.Text(bottom, height=4, wrap='word', background='#0f1416', foreground='#e6e2d6',
                             insertbackground='#e6e2d6', font=('Segoe UI', 10))
        self.input.pack(side='top', fill='x')
        row = ttk.Frame(bottom)
        row.pack(side='top', fill='x', pady=(4, 0))
        self.send_btn = ttk.Button(row, text='Send (Ctrl+Enter)', command=lambda: self.send())
        self.send_btn.pack(side='left')
        ttk.Button(row, text='Clear chat', command=self.clear_chat).pack(side='left', padx=6)
        self.input.bind('<Control-Return>', lambda ev: (self.send(), 'break')[1])

        self.add_chat('AI: Local assistant. Select a file, then click "Explain file" or ask a question.\n'
                      'The model runs on this computer through Ollama. It reads the selected file text and can '
                      'put new text into the editor. It never writes files by itself; you review and save.', 'sys')
        self.refresh_models()

    def add_chat(self, text, tag):
        if not self.winfo_exists():
            return
        self.chat.configure(state='normal')
        self.chat.insert('end', text.rstrip() + '\n', tag)
        self.chat.see('end')
        self.chat.configure(state='disabled')

    def clear_chat(self):
        self.messages = []
        self.last_reply = ''
        self.chat.configure(state='normal')
        self.chat.delete('1.0', 'end')
        self.chat.configure(state='disabled')

    def update_ctx_label(self):
        path = self.app.current_path
        if path and self.attach_var.get():
            self.ctx_lbl.configure(text='Context: ' + os.path.basename(path))
        else:
            self.ctx_lbl.configure(text='')

    def refresh_models(self):
        self.status.configure(text='Checking Ollama...')

        def work():
            try:
                if not B.ollama_running():
                    self.after(0, self.no_ollama)
                    return
                models = B.ollama_models()
                names = [n for n, _ in models]
                self.after(0, lambda: self.set_models(names))
            except Exception as e:
                msg = str(e)[-200:]
                self.after(0, lambda: self.status.configure(text='Ollama error: ' + msg))
        threading.Thread(target=work, daemon=True).start()

    def no_ollama(self):
        if not self.winfo_exists():
            return
        self.status.configure(text='Ollama is not running. Click Start Ollama.')

    def set_models(self, names):
        if not self.winfo_exists():
            return
        self.model_box.configure(values=names)
        cur = self.model_var.get()
        if cur not in names:
            self.model_var.set(B.pick_model(names))
        self.status.configure(text='Ollama ready - {} models'.format(len(names)))
        self.update_ctx_label()

    def start_ollama(self):
        self.status.configure(text='Starting Ollama...')

        def work():
            try:
                msg = B.start_ollama()
                self.after(0, lambda: (self.status.configure(text=msg), self.refresh_models()))
            except Exception as e:
                m = str(e)[-200:]
                self.after(0, lambda: self.status.configure(text='Start failed: ' + m))
        threading.Thread(target=work, daemon=True).start()

    def context_text(self):
        app = self.app
        path = app.current_path
        if not path or not os.path.isfile(path):
            return 'No file is selected in ImprovisedGZ Studio.'
        rel = B.rel_vpath(path, app.root_dir) or path
        lines = ['File: ' + os.path.basename(path), 'VFS path: ' + rel,
                 'Extension: ' + (ext_of(path) or 'none'),
                 'Size: ' + human_size(os.path.getsize(path))]
        text = None
        kind = None
        panel = app.readable_panel
        if panel is not None and panel.winfo_exists():
            text = panel.text.get('1.0', 'end-1c')
            kind = 'Decoded readable text in the editor'
        elif app.text_panel is not None and app.text_panel.winfo_exists():
            text = app.text_panel.text.get('1.0', 'end-1c')
            kind = 'Text file in the editor'
        elif app.hex_panel is not None and app.hex_panel.winfo_exists() and app.hex_panel.data is not None:
            b = bytes(app.hex_panel.data[:512])
            text = ' '.join('{:02x}'.format(v) for v in b)
            kind = 'Raw bytes in the hex editor (first 512 bytes)'
        elif app.image_panel is not None and app.image_panel.winfo_exists() and app.image_panel.preview is not None:
            im = app.image_panel.preview
            lines.append('Image preview: {} x {} pixels'.format(im.width, im.height))
        if text is not None:
            if len(text) > 12000:
                text = text[:12000] + '\n... [truncated] ...'
            lines.append('Content (' + kind + '):')
            lines.append(text)
        return '\n'.join(lines)

    def explain(self):
        self.send('Explain this file: what format is it, what do the main fields or bytes mean, '
                  'and what could a modder safely change?')

    def send(self, prompt=None):
        if self.busy:
            return
        model = self.model_var.get().strip()
        if not model:
            messagebox.showinfo(APP_NAME, 'No model selected. Click Refresh or Start Ollama.', parent=self)
            return
        text = (prompt if prompt is not None else self.input.get('1.0', 'end-1c')).strip()
        if not text:
            return
        content = text
        attached = ''
        if self.attach_var.get() and self.app.current_path:
            content = ('Selected file context:\n```\n' + self.context_text() + '\n```\n\nTask:\n' + text)
            attached = ' [context: {}]'.format(os.path.basename(self.app.current_path))
        self.messages.append({'role': 'user', 'content': content})
        self.add_chat('You: ' + text + attached, 'user')
        if prompt is None:
            self.input.delete('1.0', 'end')
        self.busy = True
        self.send_btn.configure(state='disabled')
        self.status.configure(text='Thinking with {}...'.format(model))
        msgs = [{'role': 'system', 'content': AI_SYSTEM}] + self.messages[-8:]

        def work():
            try:
                reply = B.ollama_chat(model, msgs)
                self.after(0, lambda: self.reply_ok(reply))
            except Exception as e:
                m = str(e)[-300:]
                self.after(0, lambda: self.reply_err(m))
        threading.Thread(target=work, daemon=True).start()

    def reply_ok(self, reply):
        self.busy = False
        if not self.winfo_exists():
            return
        self.send_btn.configure(state='normal')
        self.last_reply = reply or ''
        self.messages.append({'role': 'assistant', 'content': reply})
        self.add_chat('AI: ' + (reply or '(empty reply)'), 'ai')
        self.status.configure(text='Ollama ready')
        self.app.set_status('AI answer ready. Use "Apply last answer to editor" to put a proposed text block in the editor.')

    def reply_err(self, msg):
        self.busy = False
        if not self.winfo_exists():
            return
        self.send_btn.configure(state='normal')
        self.add_chat('AI error: ' + msg, 'sys')
        self.status.configure(text='Request failed')

    def apply_to_editor(self):
        if not self.last_reply:
            messagebox.showinfo(APP_NAME, 'Ask the AI for a suggestion first.', parent=self)
            return
        panel = None
        if self.app.readable_panel is not None and self.app.readable_panel.winfo_exists():
            panel = self.app.readable_panel
        elif self.app.text_panel is not None and self.app.text_panel.winfo_exists():
            panel = self.app.text_panel
        if panel is None:
            messagebox.showinfo(APP_NAME, 'Open a readable data file or a text file in the main window first.', parent=self)
            return
        code = B.extract_code_block(self.last_reply)
        if code is None:
            code = self.last_reply.strip() + '\n'
        if not messagebox.askyesno(APP_NAME, 'Replace the text in the editor with the AI suggestion?\n'
                                             'The file on disk is not changed. You can still edit it and then save.', parent=self):
            return
        try:
            widget = panel.text
            widget.delete('1.0', 'end')
            widget.insert('1.0', code)
            if hasattr(panel, 'lbl'):
                panel.lbl.configure(text='{} chars - changed by AI. Review, then save.'.format(len(code)))
            self.app.set_status('Applied AI text to the editor. Review it, then save.')
        except Exception as e:
            messagebox.showerror(APP_NAME, str(e), parent=self)


# ---------------------------------------------------------------- decouple / decompile all

class DecompileWindow(tk.Toplevel):
    """All-in-one decompiler: game folder -> unpacked raw files + readable formats."""

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.title('Decompile All - {} {}'.format(APP_NAME, APP_VERSION))
        self.geometry('980x680')
        self.minsize(820, 560)
        self.running = False
        self.cancel_evt = threading.Event()
        self.queue = queue.Queue()
        self.job = None
        self.last_result = None
        self.cat_vars = {}

        top = ttk.Frame(self, padding=(10, 8))
        top.pack(side='top', fill='x')
        self.game = app.game_dir if valid_game_dir(getattr(app, 'game_dir', '')) else ''
        self.game_label = ttk.Label(top, text='', justify='left')
        self.game_label.pack(side='top', anchor='w')
        ttk.Label(top,
                  text='Unpacks your own Generation Zero install into plain files and readable formats. '
                       'No game files are included with this app and the game install is not changed.',
                  foreground='#98a19c', wraplength=900, justify='left').pack(side='top', anchor='w', pady=(2, 6))

        out_row = ttk.Frame(top)
        out_row.pack(side='top', fill='x', pady=(0, 4))
        ttk.Label(out_row, text='Output folder').pack(side='left')
        default_out = app.cfg.get('decompile_out') or DA.default_out_dir(self.game, app.cfg, app_dir())
        self.out_var = tk.StringVar(value=default_out)
        ttk.Entry(out_row, textvariable=self.out_var).pack(side='left', fill='x', expand=True, padx=6)
        ttk.Button(out_row, text='Browse...', command=self.browse_out).pack(side='left')

        cats_box = ttk.LabelFrame(top, text='File types to decompile', padding=(8, 4))
        cats_box.pack(side='top', fill='x', pady=(4, 6))
        labels = {
            'scripts': 'Scripts (.graphc)', 'textures': 'Textures (.png)', 'sounds': 'Sounds (.wav)',
            'models': 'Models (.gltf)', 'data': 'Game data (.txt)', 'sarc': 'SARC index',
            'riff': 'RIFF/FMOD banks', 'gfx': 'Scaleform GFX', 'tag0': 'Havok TAG0',
            'obc': 'Occluders (OBC)', 'gdc': 'Global data (GDC)', 'text': 'Text files',
        }
        for i, cat in enumerate(DA.CATEGORY_ORDER):
            var = tk.BooleanVar(value=True)
            self.cat_vars[cat] = var
            ttk.Checkbutton(cats_box, text=labels.get(cat, cat), variable=var).grid(
                row=i // 4, column=i % 4, sticky='w', padx=(0, 18), pady=1)
        opt = ttk.Frame(top)
        opt.pack(side='top', fill='x', pady=(0, 4))
        self.keep_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text='Keep unpacked raw files (needed to browse and edit files in the main window)',
                        variable=self.keep_var).pack(side='left')

        btns = ttk.Frame(top)
        btns.pack(side='top', fill='x', pady=(4, 0))
        self.start_btn = ttk.Button(btns, text='Start Decompile', command=self.start)
        self.start_btn.pack(side='left')
        self.stop_btn = ttk.Button(btns, text='Stop', command=self.stop, state='disabled')
        self.stop_btn.pack(side='left', padx=(6, 0))
        self.open_out_btn = ttk.Button(btns, text='Open Output Folder', command=self.open_out)
        self.open_out_btn.pack(side='left', padx=(16, 0))
        self.open_raw_btn = ttk.Button(btns, text='Open Unpacked Folder', command=self.open_unpacked)
        self.open_raw_btn.pack(side='left', padx=(6, 0))
        self.use_raw_btn = ttk.Button(btns, text='Use Unpacked Folder in Main Window', command=self.use_unpacked)
        self.use_raw_btn.pack(side='left', padx=(6, 0))
        ttk.Button(btns, text='Close', command=self.on_close).pack(side='right')

        self.status = ttk.Label(self, text='Ready.', relief='sunken', anchor='w', padding=(6, 3))
        self.status.pack(side='bottom', fill='x')
        self.logtext = tk.Text(self, height=14, wrap='word', background='#141a1c', foreground='#e6e2d6',
                               font=('Consolas', 9))
        self.logtext.pack(side='top', fill='both', expand=True, padx=8, pady=6)
        self.logtext.configure(state='disabled')
        self.protocol('WM_DELETE_WINDOW', self.on_close)
        self.update_game_label()
        self.write_log('Output folder:\n  {} (raw files go to unpacked\\, readable files go to decoded\\)'.format(default_out))
        if not self.game:
            self.write_log('No valid game folder is linked. Close this window, click Game Folder... in the main '
                           'window and select the folder with GenerationZero_F.exe and archives_win64.')
        if not self.app.vfs_index.loaded or self.app.vfs_index.error:
            self.write_log('WARNING: ' + (self.app.vfs_index.error or 'bundled VFS index missing'))
        if not self.app.apex.ok:
            self.write_log('Note: ApexPredator was not found, so Models (.gltf) conversion cannot run. '
                           'Other categories still work.')
        if not (B.find_vgmstream() or B.find_ffmpeg()):
            self.write_log('Note: vgmstream-cli and ffmpeg were not found, so Sounds (.wav) cannot run.')
        self.write_log('Models take the longest (hours for all files). Each category is resumable: '
                       'run again to continue where it stopped.')

    def update_game_label(self):
        if self.game:
            self.game_label.configure(text='Game folder:  ' + self.game)
        else:
            self.game_label.configure(text='Game folder:  not set (use Game Folder... in the main window)',
                                      foreground='#a33')

    def write_log(self, msg):
        self.logtext.configure(state='normal')
        self.logtext.insert('end', str(msg) + '\n')
        self.logtext.see('end')
        self.logtext.configure(state='disabled')

    def browse_out(self):
        d = filedialog.askdirectory(title='Select the output folder', initialdir=self.out_var.get() or os.path.expanduser('~'))
        if d:
            self.out_var.set(os.path.abspath(d))

    def open_dir(self, path):
        if path and os.path.isdir(path):
            try:
                os.startfile(os.path.normpath(path))
            except Exception:
                subprocess.Popen(['explorer', os.path.normpath(path)])
        else:
            messagebox.showinfo(APP_NAME, 'Folder does not exist yet:\n' + str(path), parent=self)

    def open_out(self):
        self.open_dir(self.out_var.get().strip())

    def open_unpacked(self):
        self.open_dir(os.path.join(self.out_var.get().strip(), 'unpacked'))

    def use_unpacked(self):
        out = self.out_var.get().strip()
        raw = os.path.join(out, 'unpacked')
        if not os.path.isdir(raw):
            messagebox.showinfo(APP_NAME, 'No unpacked folder yet. Start a decompile first.', parent=self)
            return
        app = self.app
        app.root_dir = raw
        app.cfg['root'] = raw
        save_config(app.cfg)
        app.setup_backends()
        app.filter_var.set('')
        app.navigate(raw)
        app.set_status('Unpacked folder: ' + raw)
        messagebox.showinfo(APP_NAME, 'The main window now shows:\n' + raw, parent=self)

    def start(self):
        if self.running:
            return
        if not valid_game_dir(self.game):
            messagebox.showerror(APP_NAME, 'No valid game folder is linked.\n\nClose this window and use Game Folder... '
                                           'in the main window.', parent=self)
            return
        out = self.out_var.get().strip()
        if not out:
            messagebox.showerror(APP_NAME, 'Choose an output folder.', parent=self)
            return
        out = os.path.abspath(out)
        self.out_var.set(out)
        try:
            os.makedirs(out, exist_ok=True)
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Cannot create output folder:\n' + str(e), parent=self)
            return
        cats = [c for c in DA.CATEGORY_ORDER if self.cat_vars[c].get()]
        if not cats:
            messagebox.showinfo(APP_NAME, 'Select at least one file type.', parent=self)
            return
        self.app.cfg['decompile_out'] = out
        save_config(self.app.cfg)
        self.job = DA.DecompileAll(self.game, out, resources_dir(),
                                   apex_tool_dir=self.app.apex.tool_dir if self.app.apex else None,
                                   keep_unpacked=bool(self.keep_var.get()),
                                   log=lambda m: self.queue.put(m))
        problem = self.job.problem()
        if problem:
            messagebox.showerror(APP_NAME, problem, parent=self)
            return
        self.cats = cats
        self.running = True
        self.last_result = None
        self.cancel_evt.clear()
        self.start_btn.configure(state='disabled')
        self.stop_btn.configure(state='normal')
        self.use_raw_btn.configure(state='disabled')
        self.status.configure(text='Running...')
        self.write_log('')
        self.write_log('=== Decompile started: {} ==='.format(time.strftime('%Y-%m-%d %H:%M:%S')))
        threading.Thread(target=self._worker, daemon=True).start()
        self.after(100, self._drain)

    def _worker(self):
        try:
            res = self.job.run(categories=self.cats, cancel=self.cancel_evt)
        except Exception:
            import traceback
            res = {'ok': False, 'error': traceback.format_exc()}
        self.queue.put(('__done__', res))

    def _drain(self):
        if not self.winfo_exists():
            return
        try:
            while True:
                item = self.queue.get_nowait()
                if isinstance(item, tuple) and item and item[0] == '__done__':
                    self._finish(item[1])
                    return
                self.write_log(item)
                self.status.configure(text=str(item)[:160])
        except queue.Empty:
            pass
        if self.running:
            self.after(100, self._drain)

    def _finish(self, res):
        self.running = False
        self.last_result = res
        self.start_btn.configure(state='normal')
        self.stop_btn.configure(state='disabled')
        self.use_raw_btn.configure(state='normal')
        out = self.out_var.get().strip()
        if res.get('error'):
            self.write_log('ERROR: ' + str(res['error']))
            self.status.configure(text='Failed')
            messagebox.showerror(APP_NAME, str(res['error'])[-1500:], parent=self)
            return
        summary = 'ok={} skipped={} error={}'.format(res.get('ok_count', 0), res.get('skipped', 0), res.get('errors', 0))
        if res.get('cancelled'):
            self.write_log('Stopped. ' + summary)
            self.status.configure(text='Stopped. ' + summary)
        else:
            self.write_log('Finished. ' + summary)
            self.status.configure(text='Finished. ' + summary)
        messagebox.showinfo(
            APP_NAME,
            ('Decompile stopped.' if res.get('cancelled') else 'Decompile finished.') +
            '\n\nDecoded: {}\nSkipped (already done): {}\nErrors: {}\n\nOutput:\n{}\n\n'
            'Click "Use Unpacked Folder in Main Window" to browse the files.'.format(
                res.get('ok_count', 0), res.get('skipped', 0), res.get('errors', 0), out),
            parent=self)

    def stop(self):
        if self.running:
            self.cancel_evt.set()
            self.write_log('Stop requested. Finishing the current file...')
            self.stop_btn.configure(state='disabled')

    def on_close(self):
        if self.running:
            if not messagebox.askyesno(APP_NAME, 'A decompile is running. Stop it and close this window?', parent=self):
                return
            self.cancel_evt.set()
        self.destroy()


# ---------------------------------------------------------------- main app

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        apply_gz_theme(self)
        self.title('{} {}'.format(APP_NAME, APP_VERSION))
        self.geometry('1420x880')
        self.minsize(1000, 640)
        self.cfg = load_config()
        self.game_dir = detect_game_dir(self.cfg, None, app_dir())
        root = self.cfg.get('root', '')
        if not (root and os.path.isdir(root)):
            root = unpacked_dir_for_game(self.game_dir) or default_root()
        self.root_dir = root
        self.cur_dir = self.root_dir
        self.entries = []
        self.shown = []
        self.current_path = None
        self.image_panel = None
        self.model_panel = None
        self.anim_panel = None
        self.audio_panel = None
        self.readable_panel = None
        self.text_panel = None
        self.hex_panel = None
        self.mods_win = None
        self.ai_win = None
        self.preview_token = 0
        self.deca = None
        self.apex = None
        self._skels = None
        self.setup_backends()
        self._build_ui()
        if self.root_dir and os.path.isdir(self.root_dir):
            self.navigate(self.root_dir)
        else:
            self.set_status('Choose the game folder with Game Folder..., and the unpacked files with Open Folder.')

    def _build_ui(self):
        top = ttk.Frame(self, padding=(8, 6))
        top.pack(side='top', fill='x')
        ttk.Button(top, text='Open Folder...', command=self.choose_root).pack(side='left')
        ttk.Button(top, text='Game Folder...', command=self.choose_game).pack(side='left', padx=(4, 0))
        ttk.Button(top, text='Up', command=self.go_up).pack(side='left', padx=(6, 0))
        ttk.Button(top, text='Refresh', command=self.refresh_dir).pack(side='left', padx=(4, 0))
        ttk.Button(top, text='Open In Explorer', command=self.open_explorer).pack(side='left', padx=(4, 0))
        self.path_var = tk.StringVar()
        e = ttk.Entry(top, textvariable=self.path_var)
        e.pack(side='left', fill='x', expand=True, padx=8)
        e.bind('<Return>', self.on_path_enter)
        e.bind('<Control-a>', lambda ev: (ev.widget.select_range(0, 'end'), 'break')[1])
        ttk.Label(top, text='Filter').pack(side='left')
        self.filter_var = tk.StringVar()
        fe = ttk.Entry(top, textvariable=self.filter_var, width=22)
        fe.pack(side='left', padx=(4, 0))
        self.recursive_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text='Subfolders', variable=self.recursive_var,
                        command=self.apply_filter).pack(side='left', padx=4)
        self.filter_var.trace_add('write', lambda *_: self.apply_filter())
        ttk.Button(top, text='AI Assist', command=self.open_ai).pack(side='right', padx=(4, 0))
        ttk.Button(top, text='Mods...', command=self.open_mods).pack(side='right', padx=(4, 0))
        ttk.Button(top, text='Decompile All...', command=self.open_decompile).pack(side='right', padx=(4, 0))

        paned = ttk.PanedWindow(self, orient='horizontal')
        paned.pack(fill='both', expand=True, padx=8, pady=(0, 4))

        left = ttk.Frame(paned)
        paned.add(left, weight=2)
        cols = ('name', 'size')
        self.tree = ttk.Treeview(left, columns=cols, show='tree headings', selectmode='browse')
        self.tree.heading('#0', text='Name')
        self.tree.heading('size', text='Size')
        self.tree.column('#0', width=420, anchor='w')
        self.tree.column('size', width=90, anchor='e', stretch=False)
        ys = ttk.Scrollbar(left, command=self.tree.yview)
        self.tree.configure(yscrollcommand=ys.set)
        self.tree.pack(side='left', fill='both', expand=True)
        ys.pack(side='right', fill='y')
        self.tree.bind('<<TreeviewSelect>>', self.on_select)
        self.tree.bind('<Double-1>', self.on_double)
        self.tree.bind('<Return>', self.on_double)

        right = ttk.Frame(paned)
        paned.add(right, weight=5)
        self.header = ttk.Label(right, text='NO FILE SELECTED', font=('Bahnschrift', 13, 'bold'),
                                foreground=GZ_ACCENT)
        self.header.pack(side='top', anchor='w', pady=(2, 2))
        self.meta = ttk.Label(right, text='', foreground='#98a19c')
        self.meta.pack(side='top', anchor='w', pady=(0, 4))
        self.content = ttk.Frame(right)
        self.content.pack(side='top', fill='both', expand=True)
        self.placeholder = ttk.Label(self.content, text='Click a file to preview it.\nTextures, models, animations, readable game data and text files can be viewed.\nMost files can be edited; every file has a hex editor.',
                                     justify='center', foreground='#98a19c')
        self.placeholder.pack(expand=True)

        self.status = ttk.Label(self, text='Ready', style='Status.TLabel', anchor='w')
        self.status.pack(side='bottom', fill='x')

    def set_status(self, text):
        self.status.configure(text=text)

    def setup_backends(self):
        appd = app_dir()
        work = None
        starts = [self.root_dir]
        if self.game_dir:
            starts.append(os.path.join(self.game_dir, 'ModDev'))
        for start in starts:
            if start:
                work = B.find_deca_work(start, appd)
                if work:
                    break
        self.deca_work = work
        self.deca = B.DecaText(resource_dir(), work) if work else None
        game = None
        if self.game_dir and os.path.isdir(os.path.join(self.game_dir, 'archives_win64')):
            game = os.path.join(self.game_dir, 'archives_win64')
        if not game:
            game = B.find_game_root(self.root_dir, appd, work)
        tool = B.find_apexpredator(appd, self.root_dir)
        self.apex = B.Apex(tool, game)
        self._skels = None
        # Bundled-index decoder for machines without the DECA work database.
        self.vfs_index = U.VfsIndex(resources_dir()).load()
        self.unpacker = U.Unpacker(self.game_dir, self.vfs_index, resource_dir())
        self.plain = P.PlainDeca(resource_dir(), resources_dir(),
                                 os.path.join(self.game_dir, 'GenerationZero_F.exe') if self.game_dir else '',
                                 self.vfs_index, self.unpacker)
        self.decompile_win = None

    def open_decompile(self):
        if self.decompile_win is not None and self.decompile_win.winfo_exists():
            self.decompile_win.deiconify()
            self.decompile_win.lift()
            self.decompile_win.focus_set()
            return
        self.decompile_win = DecompileWindow(self, self)

    def skeleton_list(self):
        if self._skels is not None:
            return self._skels
        base = os.path.join(self.root_dir or '', 'animations', 'skeletons')
        out = []
        if os.path.isdir(base):
            for dp, dn, fn in os.walk(base):
                for f in fn:
                    if f.lower().endswith('.bsk'):
                        out.append(os.path.relpath(os.path.join(dp, f), self.root_dir).replace('\\', '/'))
        out.sort()
        self._skels = out
        return out

    def apex_export_model(self, rel):
        key = B.sha_key('model', rel)
        out_dir = os.path.join(B.cache_dir(), 'conv', key)
        gltf = os.path.join(out_dir, (rel.rsplit('.', 1)[0] + '.gltf').replace('/', os.sep))
        if os.path.isfile(gltf):
            return gltf
        return self.apex.export_model(rel, out_dir)

    def apex_export_anim(self, rel, skel):
        key = B.sha_key('anim', rel, skel)
        out_dir = os.path.join(B.cache_dir(), 'conv', key)
        gltf = os.path.join(out_dir, (rel.rsplit('.', 1)[0] + '.gltf').replace('/', os.sep))
        if os.path.isfile(gltf):
            return gltf
        return self.apex.export_anim(skel, rel, out_dir)

    def anim_gif(self, gltf):
        key = B.sha_key('gif12', gltf, os.path.getmtime(gltf))
        out = os.path.join(B.cache_dir(), 'conv', key + '.gif')
        if os.path.isfile(out):
            return out
        blender = find_blender()
        if not blender:
            raise RuntimeError('Blender is not installed')
        return B.render_animation_gif(blender, gltf, out, 12)

    def open_mods(self):
        if self.mods_win is not None and self.mods_win.winfo_exists():
            self.mods_win.deiconify()
            self.mods_win.lift()
            self.mods_win.focus_set()
            return
        self.mods_win = ModsWindow(self, self)

    def open_ai(self):
        if self.ai_win is not None and self.ai_win.winfo_exists():
            self.ai_win.deiconify()
            self.ai_win.lift()
            self.ai_win.focus_set()
            return
        self.ai_win = AIWindow(self, self)

    def choose_root(self):
        d = filedialog.askdirectory(initialdir=self.root_dir or os.path.expanduser('~'))
        if d:
            self.root_dir = os.path.abspath(d)
            self.cfg['root'] = self.root_dir
            save_config(self.cfg)
            self.setup_backends()
            self.filter_var.set('')
            self.navigate(self.root_dir)

    def choose_game(self):
        initial = self.game_dir or (os.path.dirname(self.root_dir.rstrip('\\/')) if self.root_dir else '') or os.path.expanduser('~')
        d = filedialog.askdirectory(title='Select the Generation Zero game folder', initialdir=initial)
        if not d:
            return
        d = os.path.abspath(d)
        if not valid_game_dir(d):
            messagebox.showerror(APP_NAME, 'This is not the Generation Zero game folder.\n\nSelect the folder that contains GenerationZero_F.exe and archives_win64.')
            return
        old_root = self.root_dir
        self.game_dir = d
        self.cfg['game_dir'] = d
        unpacked = unpacked_dir_for_game(d)
        if not unpacked:
            port_unpacked = os.path.join(d, 'ModDev', 'unpacked')
            if os.path.isdir(port_unpacked):
                unpacked = port_unpacked
        open_unpacked = bool(unpacked and (not old_root or not os.path.isdir(old_root)))
        if open_unpacked:
            self.root_dir = unpacked
            self.cfg['root'] = unpacked
        save_config(self.cfg)
        self.setup_backends()
        if open_unpacked:
            self.filter_var.set('')
            self.navigate(self.root_dir)
        if self.mods_win is not None and self.mods_win.winfo_exists():
            self.mods_win.destroy()
            self.mods_win = None
        mods = os.path.join(d, 'ModDev', 'mods')
        if os.path.isdir(mods):
            msg = 'Game folder linked.\n\n{}\n\nMods folder: {}'.format(d, mods)
        else:
            msg = ('Game folder linked.\n\n{}\n\nModDev\\mods was not found in the game folder. '
                   'Run Install GZ Mods from the package to install the loader DLL and example mods.').format(d)
        self.set_status('Game folder: ' + d)
        messagebox.showinfo(APP_NAME, msg)

    def open_explorer(self):
        target = self.cur_dir
        if os.path.isdir(target):
            subprocess.Popen(['explorer', os.path.normpath(target)])

    def navigate(self, path):
        if not os.path.isdir(path):
            messagebox.showinfo(APP_NAME, 'Not a folder: ' + path)
            return
        self.cur_dir = os.path.abspath(path)
        self.path_var.set(self.cur_dir)
        self.filter_var.set('')
        self.load_entries()

    def on_path_enter(self, _event=None):
        self.navigate(self.path_var.get())

    def go_up(self):
        if not self.cur_dir:
            return
        parent = os.path.dirname(self.cur_dir.rstrip('\\/'))
        if os.path.isdir(parent) and parent != self.cur_dir:
            self.navigate(parent)

    def refresh_dir(self):
        self.load_entries()

    def load_entries(self):
        self.entries = []
        if not self.cur_dir or not os.path.isdir(self.cur_dir):
            return
        try:
            with os.scandir(self.cur_dir) as it:
                for e in it:
                    try:
                        isdir = e.is_dir()
                        size = 0 if isdir else e.stat().st_size
                    except OSError:
                        continue
                    self.entries.append((e.name, e.path, isdir, size))
        except OSError as e:
            self.set_status('Cannot read folder: ' + str(e))
        self.entries.sort(key=lambda t: (not t[2], t[0].lower()))
        self.apply_filter()

    def apply_filter(self):
        text = self.filter_var.get().strip().lower()
        if text and self.recursive_var.get() and self.cur_dir:
            self.search_async(text)
            return
        items = self.entries
        if text:
            items = [e for e in items if text in e[0].lower()]
        self.tree.delete(*self.tree.get_children())
        limit = 2000
        self.shown = items[:limit]
        for i, (name, path, isdir, size) in enumerate(self.shown):
            self.tree.insert('', 'end', iid=str(i), text=('  [DIR] ' if False else '') + name,
                             values=('' if isdir else human_size(size),),
                             tags=('dir',) if isdir else ())
        self.tree.tag_configure('dir', foreground='#e2a13c')
        msg = '{} items'.format(len(items))
        if len(items) > limit:
            msg += ' (showing first {})'.format(limit)
        self.set_status('{}  -  {}'.format(self.cur_dir, msg))

    def search_async(self, text):
        token = self.preview_token = self.preview_token + 1
        root = self.cur_dir

        def work():
            out = []
            try:
                for dp, dn, fn in os.walk(root):
                    for n in dn + fn:
                        if text in n.lower():
                            p = os.path.join(dp, n)
                            try:
                                isdir = os.path.isdir(p)
                                size = 0 if isdir else os.path.getsize(p)
                            except OSError:
                                continue
                            out.append((os.path.relpath(p, root), p, isdir, size))
                            if len(out) >= 400:
                                break
                    if len(out) >= 400:
                        break
            except Exception:
                pass
            def done():
                if token != self.preview_token:
                    return
                self.tree.delete(*self.tree.get_children())
                self.shown = out
                for i, (name, path, isdir, size) in enumerate(out):
                    self.tree.insert('', 'end', iid=str(i), text=name,
                                     values=('' if isdir else human_size(size),),
                                     tags=('dir',) if isdir else ())
                self.set_status('Search "{}": {} matches{}'.format(text, len(out), ' (capped)' if len(out) >= 400 else ''))
            self.after(0, done)
        threading.Thread(target=work, daemon=True).start()

    def _shown_for(self, iid):
        try:
            return self.shown[int(iid)]
        except Exception:
            return None

    def on_select(self, _event=None):
        sel = self.tree.selection()
        if not sel:
            return
        e = self._shown_for(sel[0])
        if e and not e[2]:
            self.show_file(e[1])

    def on_double(self, _event=None):
        sel = self.tree.selection()
        if not sel:
            return
        e = self._shown_for(sel[0])
        if not e:
            return
        if e[2]:
            self.navigate(e[1])
        else:
            target = os.path.dirname(e[1])
            if os.path.normcase(target) != os.path.normcase(self.cur_dir):
                self.root_dir = self.root_dir
                self.cur_dir = target
                self.path_var.set(target)
                self.filter_var.set('')
                self.load_entries()
                # select the file just opened
                for i, item in enumerate(self.shown):
                    if os.path.normcase(item[1]) == os.path.normcase(e[1]):
                        self.tree.selection_set(str(i))
                        break

    def clear_content(self):
        for w in self.content.winfo_children():
            w.destroy()
        self.placeholder = None
        self.image_panel = None
        self.model_panel = None
        self.anim_panel = None
        self.audio_panel = None
        self.readable_panel = None
        self.text_panel = None
        self.hex_panel = None

    def show_file(self, path):
        if not os.path.isfile(path):
            return
        self.current_path = path
        self.preview_token += 1
        token = self.preview_token
        ext = ext_of(path)
        size = os.path.getsize(path)
        self.header.configure(text=os.path.basename(path))
        self.meta.configure(text='{}  -  {}  -  {}'.format(path, ext or 'no ext', human_size(size)))
        self.set_status('Loading ' + path)
        self.clear_content()

        if ext in IMAGE_EXTS:
            self._show_image(path, token)
        elif ext in MODEL_EXTS:
            self.model_panel = ModelPanel(self.content, self)
            self.model_panel.pack(fill='both', expand=True)
            self.model_panel.load(path)
            self.set_status('Model: ' + path)
        elif ext == 'modelc':
            self._show_modelc(path, token)
        elif ext == 'ban':
            self.anim_panel = AnimationPanel(self.content, self)
            self.anim_panel.pack(fill='both', expand=True)
            self.anim_panel.load(path)
            self.set_status('Animation: ' + path)
        elif ext == 'riff':
            rel = B.rel_vpath(path, self.root_dir)
            if DC.classify(rel or path, path=path) == 'bank':
                self.audio_panel = AudioPanel(self.content, self)
                self.audio_panel.pack(fill='both', expand=True)
                self.audio_panel.load(path)
                self.set_status('FMOD bank: ' + path)
            else:
                panel = ReadablePanel(self.content, self, path,
                                      lambda: DC.riff_summary(path, rel or ''),
                                      note='RIFF/FEV chunk summary (read-only). Use Open raw in hex to edit.')
                panel.pack(fill='both', expand=True)
                self.readable_panel = panel
        elif ext in AUDIO_EXTS:
            self.audio_panel = AudioPanel(self.content, self)
            self.audio_panel.pack(fill='both', expand=True)
            self.audio_panel.load(path)
            self.set_status('Sound: ' + path)
        elif ext == 'graphc':
            rel = B.rel_vpath(path, self.root_dir)
            if self.deca and rel:
                panel = gz_graph_editor.GraphcPanel(self.content, self, path, rel, self.deca)
                panel.pack(fill='both', expand=True)
                self.readable_panel = panel
            elif rel:
                panel = ReadablePanel(self.content, self, path,
                                      lambda r=rel, p=path: gz_scripts.decode_graph(
                                          self.plain.dump_file(p, 'adf', r), r),
                                      views=[
                                          {'name': 'Readable graph', 'loader': lambda r=rel, p=path: gz_scripts.decode_graph(
                                              self.plain.dump_file(p, 'adf', r), r),
                                           'note': 'Readable script graph (built-in decoder, read-only).'},
                                          {'name': 'Exact ADF data', 'loader': lambda r=rel, p=path: self.plain.dump_file(p, 'adf', r),
                                           'note': 'Exact ADF dump (built-in decoder, read-only). The DECA database is not present.'},
                                      ],
                                      note='Readable script graph (built-in decoder, read-only).')
                panel.pack(fill='both', expand=True)
                self.readable_panel = panel
            else:
                self._open_hex(path, 'This file is outside the root folder. Showing raw bytes.')
        elif ext in ADF_EXTS or ext in RTPC_EXTS or DC.classify(B.rel_vpath(path, self.root_dir) or ext, path=path) in ('adf', 'rtpc'):
            rel = B.rel_vpath(path, self.root_dir)
            db_kind = None
            if self.deca and rel:
                try:
                    db_kind = self.deca.node_kind(rel)
                except Exception:
                    db_kind = None
            kind = db_kind if db_kind in ('adf', 'rtpc') else ('rtpc' if ext in RTPC_EXTS else 'adf')
            if self.deca and rel:
                try:
                    node_ft = self.deca.node_file_type(rel)
                except Exception:
                    node_ft = None
                if kind == 'rtpc':
                    panel = ReadablePanel(self.content, self, path,
                                          lambda r=rel: self.deca.dump(r, 'rtpc'),
                                          note='Decoded RTPC data. Edit property values, then Compile.',
                                          compiler=lambda text, r=rel: self.deca.compile_rtpc(r, text))
                elif node_ft == 'adfb':
                    panel = ReadablePanel(self.content, self, path,
                                          lambda r=rel: self.deca.dump(r, 'adf'),
                                          note='Exact ADF bare sub-instance dump (read-only). Stored inside the '
                                               'global data container (gdc/global.gdc.DECA); use the hex editor for bytes.')
                else:
                    panel = ReadablePanel(self.content, self, path,
                                          lambda r=rel: self.deca.dump(r, 'adf'),
                                          note='Decoded game data (ADF). Edit values, then Compile.',
                                          compiler=lambda text, r=rel: self.deca.compile_adf(r, text))
                panel.pack(fill='both', expand=True)
                self.readable_panel = panel
            elif rel:
                # No DECA database on this machine: decode from the raw file with
                # the bundled schema (read-only; compile needs the DECA database).
                panel = ReadablePanel(self.content, self, path,
                                      lambda r=rel, p=path, k=kind: self.plain.dump_file(p, k, r),
                                      note='Decoded game data with the built-in decoder (read-only). '
                                           'Compiling edits needs the DECA database.')
                panel.pack(fill='both', expand=True)
                self.readable_panel = panel
            else:
                self._open_hex(path, 'This file is outside the root folder. Showing raw bytes.')
        elif ext == 'sarc':
            rel = B.rel_vpath(path, self.root_dir)
            panel = ReadablePanel(self.content, self, path,
                                  lambda: DC.sarc_summary(path, rel or ''),
                                  note='SARC archive index (read-only). Use Open raw in hex to edit.')
            panel.pack(fill='both', expand=True)
            self.readable_panel = panel
        elif ext in ('gfx', 'cfx'):
            rel = B.rel_vpath(path, self.root_dir)
            panel = ReadablePanel(self.content, self, path,
                                  lambda: DC.gfx_summary(path, rel or ''),
                                  note='Scaleform GFX summary (read-only). Use Open raw in hex to edit.')
            panel.pack(fill='both', expand=True)
            self.readable_panel = panel
        elif ext == 'obc':
            rel = B.rel_vpath(path, self.root_dir)
            panel = ReadablePanel(self.content, self, path,
                                  lambda: DC.obc_summary(path, rel or ''),
                                  note='OBC occluder table (read-only). Use Open raw in hex to edit.')
            panel.pack(fill='both', expand=True)
            self.readable_panel = panel
        elif ext in ('deca', 'gdc') or DC.classify(ext or path, path=path) == 'gdc':
            rel = B.rel_vpath(path, self.root_dir)
            panel = ReadablePanel(self.content, self, path,
                                  lambda: DC.gdc_summary(path, rel or ''),
                                  note='GDC/DECA global data summary (read-only). Use Open raw in hex to edit.')
            panel.pack(fill='both', expand=True)
            self.readable_panel = panel
        elif ext in TAG0_EXTS:
            rel = B.rel_vpath(path, self.root_dir)
            panel = ReadablePanel(self.content, self, path,
                                  lambda: DC.tag0_summary(path, rel or ''),
                                  note='Havok TAG0 summary (read-only). Use Open raw in hex to edit.')
            panel.pack(fill='both', expand=True)
            self.readable_panel = panel
        elif looks_text(path) and size <= 8 * 1024 * 1024:
            try:
                with open(path, 'r', encoding='utf-8', errors='replace') as f:
                    content = f.read()
            except Exception as e:
                messagebox.showerror(APP_NAME, str(e))
                return
            self.text_panel = TextPanel(self.content, self)
            self.text_panel.pack(fill='both', expand=True)
            self.text_panel.load(path, content)
            self.set_status('Text: ' + path)
        else:
            rel = B.rel_vpath(path, self.root_dir)
            panel = ReadablePanel(self.content, self, path,
                                  lambda: DC.generic_summary(path, rel or ''),
                                  note='Generic binary summary (read-only). Use Open raw in hex to edit bytes.')
            panel.pack(fill='both', expand=True)
            self.readable_panel = panel
            self.set_status('Readable summary: ' + path)

    def _open_hex(self, path, note=''):
        self.hex_panel = HexPanel(self.content, self)
        self.hex_panel.pack(fill='both', expand=True)
        self.hex_panel.load(path)
        self.set_status(note or ('Hex view: ' + path))

    def _show_modelc(self, path, token):
        holder = ttk.Frame(self.content)
        holder.pack(fill='both', expand=True)
        lbl = ttk.Label(holder, text='Converting model to GLTF...', foreground='#98a19c')
        lbl.pack(expand=True)
        rel = B.rel_vpath(path, self.root_dir)
        if not rel or not self.apex.ok:
            lbl.configure(text='Cannot convert .modelc: ApexPredator or game archives were not found.\n'
                                 'Use the button below to view or edit the raw bytes.')
            bar = ttk.Frame(holder)
            bar.pack()
            ttk.Button(bar, text='Open hex', command=lambda: self.open_hex_window(path)).pack(pady=6)
            return

        def work():
            try:
                gltf = self.apex_export_model(rel)

                def done():
                    if token != self.preview_token or not holder.winfo_exists():
                        return
                    holder.destroy()
                    self.model_panel = ModelPanel(self.content, self)
                    self.model_panel.pack(fill='both', expand=True)
                    self.model_panel.load(gltf, source_path=path)
                    self.set_status('Model: ' + path)
                self.after(0, done)
            except Exception as e:
                msg = str(e)[-300:]

                def fail():
                    if token != self.preview_token or not holder.winfo_exists():
                        return
                    lbl.configure(text='Cannot convert model: ' + msg)
                self.after(0, fail)
        threading.Thread(target=work, daemon=True).start()

    def _show_image(self, path, token):
        holder = ttk.Frame(self.content)
        holder.pack(fill='both', expand=True)
        lbl = ttk.Label(holder, text='Decoding texture...', foreground='#98a19c')
        lbl.pack(expand=True)
        size = os.path.getsize(path)

        def work():
            try:
                if size > 128 * 1024 * 1024:
                    raise ValueError('file is larger than 128 MB')
                img = decode_image(path)
                def done():
                    if token != self.preview_token:
                        return
                    holder.destroy()
                    self.image_panel = ImagePanel(self.content, self)
                    self.image_panel.pack(fill='both', expand=True)
                    self.image_panel.load(path, img)
                    self.set_status('Image: {} ({} x {})'.format(path, img.width, img.height))
                self.after(0, done)
            except Exception as e:
                def fail():
                    if token != self.preview_token:
                        return
                    lbl.configure(text='Cannot preview as an image: {}\nUse "View Hex..." from the Hex tab.'.format(e))
                    bar = ttk.Frame(holder)
                    bar.pack()
                    ttk.Button(bar, text='Open hex editor', command=lambda: self.open_hex_window(path)).pack(pady=6)
                self.after(0, fail)
        threading.Thread(target=work, daemon=True).start()

    def open_hex_window(self, path):
        if not path or not os.path.isfile(path):
            return
        win = tk.Toplevel(self)
        win.title('Hex - ' + os.path.basename(path))
        win.geometry('980x620')
        panel = HexPanel(win, self)
        panel.pack(fill='both', expand=True, padx=6, pady=6)
        panel.load(path)


def selftest(out_file):
    """Headless check for the frozen exe: decodes a texture and checks text/hex helpers."""
    import traceback
    res = {'ok': False}
    try:
        root = default_root()
        res['root'] = root
        res['blender'] = find_blender()
        sample = os.path.join(root, 'textures', 'leaves_dif.ddsc')
        if not os.path.isfile(sample):
            sample = os.path.join(root, 'textures', 'decals', 'soot_explosion_small_01_alpha_dif.ddsc')
        if not os.path.isfile(sample):
            # fall back to any ddsc found under textures/00_general
            for dp, dn, fn in os.walk(os.path.join(root, 'textures')):
                for f in fn:
                    if f.endswith('.ddsc'):
                        sample = os.path.join(dp, f)
                        break
                if os.path.isfile(sample):
                    break
        res['sample'] = sample
        t = time.time()
        im = decode_image(sample)
        res['image'] = [im.width, im.height, im.mode]
        res['decode_seconds'] = round(time.time() - t, 2)
        png = os.path.join(tempfile.gettempdir(), 'gz_asset_studio_selftest.png')
        im.save(png)
        res['png_bytes'] = os.path.getsize(png)
        res['manifest_is_text'] = looks_text(os.path.join(root, '_manifest.tsv'))
        res['ok'] = res['image'][0] > 0 and res['png_bytes'] > 0

        # Readable text dumps (ADF + RTPC) through the existing DECA database.
        work = B.find_deca_work(root, app_dir())
        res['deca_work'] = work
        if work:
            dt = B.DecaText(resource_dir(), work)
            adf_text = dt.dump('graphs/interact_door.graphc', 'adf')
            res['adf_text_len'] = len(adf_text)
            rtpc_text = dt.dump('animations/statemachine/vehicles/vehicle_null.afsmb', 'rtpc')
            res['rtpc_text_len'] = len(rtpc_text)
            res['ok'] = res['ok'] and len(adf_text) > 1000 and len(rtpc_text) > 10

            # The GUI decodes on a new worker thread for every opened file.
            # A second DECA dump must work from a different thread too.
            import threading
            th_res = {}

            def _th_decode():
                try:
                    th_res['len'] = len(dt.dump('graphs/interact_door.graphc', 'adf'))
                except Exception:
                    th_res['error'] = traceback.format_exc()[-400:]
            th = threading.Thread(target=_th_decode)
            th.start()
            th.join()
            res['adf_thread_ok'] = th_res.get('len', 0) > 1000
            if not res['adf_thread_ok']:
                res['adf_thread_error'] = th_res.get('error', 'short result')
            res['ok'] = res['ok'] and res['adf_thread_ok']

            # Script readable listing and exact JSON replica.
            scr = {}
            try:
                graph_rel = 'graphs/interact_door.graphc'
                listing = gz_scripts.decode_graph(adf_text, graph_rel)
                graph_obj = json.loads(gz_scripts.decode_graph_json(adf_text, graph_rel))
                scr['listing_len'] = len(listing)
                scr['listing_ok'] = '[node' in listing
                scr['json_nodes'] = graph_obj.get('node_count', 0)
                scr['json_connections'] = graph_obj.get('connection_count', 0)
                scr['json_ok'] = (
                    graph_obj.get('format') == 'Generation Zero GraphLib ADF graph'
                    and graph_obj.get('node_count', 0) > 0
                    and len(graph_obj.get('nodes', [])) == graph_obj.get('node_count')
                    and all('values' in n and 'connections' in n for n in graph_obj.get('nodes', []))
                    and any(v.get('type') == 'STRING' and 'data_string' in v
                            for n in graph_obj.get('nodes', []) for v in n.get('values', [])))
            except Exception:
                scr['error'] = traceback.format_exc()[-600:]
                scr['listing_ok'] = scr['json_ok'] = False
            res['scripts'] = scr
            res['ok'] = res['ok'] and bool(scr.get('listing_ok')) and bool(scr.get('json_ok'))

            # Structural graph reader/writer and node catalog (node graph editor).
            ge = {}
            try:
                gp_raw = os.path.join(root, 'graphs', 'interact_door.graphc')
                with open(gp_raw, 'rb') as gf:
                    graw = gf.read()
                gg = gz_graph.parse_binary(graw)
                orig_nodes = len(gg['nodes'])
                orig_conns = gg['connection_count']
                gout = gz_graph.serialize(gg)
                gg2 = gz_graph.parse_binary(gout)
                cat = gz_graph.load_catalog(app_dir())
                ge['orig_nodes'] = orig_nodes
                ge['orig_connections'] = orig_conns
                ge['roundtrip_nodes'] = len(gg2['nodes'])
                ge['roundtrip_connections'] = gg2['connection_count']
                ge['catalog_classes'] = len(cat.get('classes', {}))
                gg['nodes'].append(gz_graph.make_node_from_catalog(cat, 'ONEVENT', 99999))
                gout3 = gz_graph.serialize(gg)
                gg3 = gz_graph.parse_binary(gout3)
                ge['edited_nodes'] = len(gg3['nodes'])
                ge['problems'] = gz_graph.validate_graph(gg)
                ge['ok'] = (
                    orig_nodes == len(gg2['nodes']) > 0
                    and orig_conns == gg2['connection_count']
                    and ge['catalog_classes'] >= 150
                    and len(gg3['nodes']) == orig_nodes + 1
                    and not ge['problems'])
            except Exception:
                ge['error'] = traceback.format_exc()[-600:]
                ge['ok'] = False
            res['graph_editor'] = ge
            res['ok'] = res['ok'] and bool(ge.get('ok'))

            # New readable decoders: SARC, TAG0, RIFF, GFX, OBC, GDC, text, generic,
            # and an ADFB sub-instance (StatusAttributes for .sattribsc).
            dec = {}

            def _decoder_check(name, rel, loader, marker, min_len=80):
                try:
                    path = os.path.join(root, rel)
                    text = loader(path, rel)
                    dec[name + '_len'] = len(text)
                    dec[name + '_ok'] = marker in text and len(text) >= min_len
                except Exception:
                    dec[name + '_error'] = traceback.format_exc()[-500:]
                    dec[name + '_ok'] = False

            try:
                wanted = [
                    ('sarc', ('.sarc',), DC.sarc_summary, '# SARC archive'),
                    ('riff', ('.riff',), DC.riff_summary, 'RIFF'),
                    ('gfx', ('.gfx', '.cfx'), DC.gfx_summary, 'Scaleform'),
                    ('tag0', ('.pfs', '.ban', '.tag0', '.bsk'), DC.tag0_summary, 'TAG0'),
                    ('obc', ('.obc',), DC.obc_summary, 'OBC'),
                    ('text', ('.txt',), lambda p, r: DC.readable_text(p, r), ''),
                ]
                picks = {}
                with open(os.path.join(root, '_manifest.tsv'), 'r', encoding='utf-8') as mf:
                    next(mf, None)
                    for line in mf:
                        rel = line.split('\t', 1)[0]
                        low = rel.lower()
                        for item in wanted:
                            if item[0] not in picks and low.endswith(item[1]):
                                picks[item[0]] = rel
                        if len(picks) == len(wanted):
                            break
                for name, _exts, loader, marker in wanted:
                    rel = picks.get(name)
                    if not rel:
                        dec[name + '_ok'] = False
                        dec[name + '_error'] = 'no sample found'
                    else:
                        dec[name + '_sample'] = rel
                        _decoder_check(name, rel, loader, marker)
                _decoder_check('gdc', 'gdc/global.gdc.DECA', DC.gdc_summary, '# GDC/DECA')
                tmp_generic = os.path.join(tempfile.gettempdir(), 'gz_selftest_unknown.bin')
                with open(tmp_generic, 'wb') as gf:
                    gf.write(b'GZTEST\x00unknown-binary-sample')
                try:
                    gtext = DC.generic_summary(tmp_generic, 'unknown.bin')
                    dec['generic_len'] = len(gtext)
                    dec['generic_ok'] = '# Generic binary summary' in gtext and '# size: 28 bytes' in gtext
                finally:
                    try:
                        os.remove(tmp_generic)
                    except OSError:
                        pass
                # ADFB sub-instance: needs the typedefs embedded in the game exe.
                adfb_rel = 'editor/entities/equipment/clothing/handwear_fire_resistance_03.sattribsc'
                adfb_text = dt.dump_auto(adfb_rel)
                dec['adfb_len'] = len(adfb_text)
                dec['adfb_exe_types_added'] = getattr(dt, 'exe_types_added', 0)
                dec['adfb_ok'] = 'StatusAttributes' in adfb_text and 'HealthBonus' in adfb_text
                # Recovered typedefs for the last 15 ADFB types (no stored metadata).
                dec['adfb_recovered_types_added'] = getattr(dt, 'recovered_types_added', 0)
                rec_hashes = (0xc67c0d75, 0x90a5413e, 0xc0393b66, 0x6b4752bb,
                              0x10da01fa, 0xb634cde0, 0xb8c94e57, 0x0f494862,
                              0x275fa35b, 0x3cde22b1, 0x5edd698f, 0x904f4b40,
                              0x95fa4010, 0xbc425335, 0xd43d6303)
                dec['adfb_recovered_types_ok'] = (
                    all(h in dt.adf_db.type_map_def for h in rec_hashes)
                    and dec['adfb_recovered_types_added'] > 0)
                melee_text = dt.dump_auto(
                    'editor/entities/characters/machines/companion/comp_repairwrench.meleetunec')
                dec['adfb_recovered_len'] = len(melee_text)
                dec['adfb_recovered_ok'] = 'meleetunec' in melee_text and 'keyframes' in melee_text
                mdpc_text = dt.dump_auto(
                    'editor/entities/characters/human/npcs/roamers/npc_roamer_damage.mdpc')
                dec['adfb_recovered_mdpc_ok'] = 'machine_ammo_skirm_smg' in mdpc_text
            except Exception:
                dec['error'] = traceback.format_exc()[-700:]
                dec['adfb_ok'] = False
            res['decoders'] = dec
            res['ok'] = res['ok'] and all(
                bool(v) for k, v in dec.items() if k.endswith('_ok'))

            # Recompile edits back to game binaries: ADF, RTPC, DDSC.
            rc = {}
            try:
                import gz_pack
                from deca.ff_adf import Adf
                from deca.file import ArchiveFile
                rel_a = 'ai/tuning/dreadnought_class_a.aitunec'
                ta = dt.dump(rel_a, 'adf')
                if '150.0  # float' in ta:
                    out_a, n_a = dt.compile_adf(rel_a, ta.replace('150.0  # float', '175.0  # float', 1))
                    a2 = Adf()
                    with ArchiveFile(io.BytesIO(out_a)) as fp:
                        a2.deserialize(fp, dt.adf_db.type_map_def)
                    rc['adf_edit_ops'] = n_a
                    rc['adf_edit_ok'] = '175.0  # float' in a2.dump_to_string(dt.vfs)
                try:
                    dt.compile_adf(rel_a, ta.replace('maximum_signal_range:', 'maximum_signal_rangeX:', 1))
                    rc['adf_struct_rejected'] = False
                except gz_pack.PackError:
                    rc['adf_struct_rejected'] = True
                # Script string edit: patch in place, compile, and decode again.
                rel_s = 'graphs/host_only_oncreate.graphc'
                ts = dt.dump(rel_s, 'adf')
                out_s, n_s = dt.compile_adf(rel_s, ts.replace(
                    "b'[SEND] Host trigger'", "b'[SEND] Host triggeX'", 1))
                a_s = Adf()
                with ArchiveFile(io.BytesIO(out_s)) as fp:
                    a_s.deserialize(fp, dt.adf_db.type_map_def)
                rc['script_edit_ops'] = n_s
                rc['script_edit_ok'] = '[SEND] Host triggeX' in a_s.dump_to_string(dt.vfs)
                rel_r = 'animations/statemachine/vehicles/vehicle_null.afsmb'
                out_r, n_r = dt.compile_rtpc(rel_r, rtpc_text.replace("b'StateMachine'", "b'StateMachiXe'", 1))
                from deca.ff_rtpc import RtpcVisitorDumpToString
                v = RtpcVisitorDumpToString(dt.vfs)
                v.visit(out_r)
                rc['rtpc_edit_ops'] = n_r
                rc['rtpc_edit_ok'] = "b'StateMachiXe'" in v.result()
                out_d = gz_pack.ddsc_compile(open(sample, 'rb').read(), im)
                tmp_d = os.path.join(tempfile.gettempdir(), 'gz_asset_studio_selftest2.ddsc')
                with open(tmp_d, 'wb') as f:
                    f.write(out_d)
                try:
                    im2 = decode_image(tmp_d)
                finally:
                    try:
                        os.remove(tmp_d)
                    except OSError:
                        pass
                import numpy as np
                a_arr = np.asarray(im.convert('RGBA'), dtype=np.float32)
                b_im = gz_pack._resize_bands(im2.convert('RGBA'), im.width, im.height)
                b_arr = np.asarray(b_im, dtype=np.float32)
                rc['ddsc_bytes'] = len(out_d)
                rc['ddsc_rmse'] = round(float(np.sqrt(((a_arr - b_arr) ** 2).mean())), 2)
                rc['ddsc_ok'] = rc['ddsc_rmse'] < 15.0
            except Exception as e:
                rc['error'] = traceback.format_exc()[-800:]
            res['recompile'] = rc
            res['ok'] = res['ok'] and bool(rc.get('adf_edit_ok')) and bool(rc.get('adf_struct_rejected')) \
                and bool(rc.get('rtpc_edit_ok')) and bool(rc.get('ddsc_ok')) \
                and bool(rc.get('script_edit_ok'))

        # Model and animation conversion through ApexPredator.
        game = B.find_game_root(root, app_dir(), work)
        tool = B.find_apexpredator(app_dir(), root)
        apex = B.Apex(tool, game)
        res['apex_ok'] = apex.ok
        if apex.ok:
            out = os.path.join(B.cache_dir(), 'selftest')
            gm = apex.export_model('models/weapons/weapon_ak47_01/ak47_01_base_grade1.modelc', out)
            res['model_gltf'] = B.gltf_info(gm)
            ga = apex.export_anim('animations/skeletons/characters/humans/sk100.bsk',
                                  'animations/weapons/assault_rifles/ak4/sk100_w001_fp_reload_perk_01.ban', out)
            res['anim_gltf'] = B.gltf_info(ga)
            blender = find_blender()
            if blender:
                gif = os.path.join(out, 'selftest_anim.gif')
                B.render_animation_gif(blender, ga, gif, n_frames=6)
                res['anim_gif_bytes'] = os.path.getsize(gif)
            res['ok'] = (res['ok'] and len(res['anim_gltf']['animations']) > 0
                         and res['model_gltf']['meshes'] > 0 and res.get('anim_gif_bytes', 0) > 0)

        # Sound decoding (.fsb5c -> WAV via vgmstream).
        import glob
        snd = sorted(glob.glob(os.path.join(root, '_unnamed', '*.fsb5c')))
        res['vgmstream'] = B.find_vgmstream()
        if snd:
            wav, _info = B.decode_audio(snd[0])
            summ = B.wav_summary(wav)
            res['sound'] = {'file': os.path.basename(snd[0]), 'rate': summ['rate'],
                            'channels': summ['channels'], 'seconds': round(summ['duration'], 2),
                            'wave_points': len(summ['points'])}
            res['ok'] = res['ok'] and summ['duration'] > 0 and len(summ['points']) > 0

        # Portable decompiler: bundled VFS index -> archive bytes -> readable files.
        pt = {}
        try:
            pt_game = detect_game_dir(load_config(), root, app_dir())
            if pt_game and os.path.isdir(os.path.join(pt_game, 'archives_win64')):
                out = os.path.join(B.cache_dir(), 'selftest_portable')
                job = DA.DecompileAll(pt_game, out, resources_dir())
                pt['game'] = pt_game
                pt['problem'] = job.problem()
                pt['index_entries'] = len(job.index.entries)
                raw = job.unpacker.read_bytes('ai/tuning/companion.aitunec')
                demo = job.plain.dump_bytes(raw, 'adf', ftype='adf', rel='ai/tuning/companion.aitunec')
                pt['adf_ok'] = 'maximum_signal_range' in demo and len(raw) == 6120
                r1 = job.run(categories=['data'], path_filter='ai/tuning/companion.aitunec',
                             limit=1, force=True)
                dpath = os.path.join(out, 'decoded', 'data', 'ai', 'tuning', 'companion.aitunec.txt')
                pt['data_ok'] = r1.get('ok_count', 0) == 1 and os.path.isfile(dpath) and \
                    'maximum_signal_range' in open(dpath, encoding='utf-8').read()
                r2 = job.run(categories=['textures'], path_filter='textures/leaves_dif.ddsc',
                             limit=1, force=True)
                ppath = os.path.join(out, 'decoded', 'textures', 'textures', 'leaves_dif.png')
                pt['texture_ok'] = r2.get('ok_count', 0) == 1 and os.path.isfile(ppath) and \
                    os.path.getsize(ppath) > 100
                r3 = job.run(categories=['scripts'], path_filter='graphs/interact_door.graphc',
                             per_category_limit=1, force=True)
                spath = os.path.join(out, 'decoded', 'scripts', 'graphs', 'interact_door.graphc.txt')
                pt['script_ok'] = os.path.isfile(spath) and \
                    '[node' in open(spath, encoding='utf-8').read()
                r4 = job.run(categories=['sounds'], path_filter='.fsb5c', per_category_limit=1, force=True)
                pt['sound_run_ok'] = r4.get('errors', 0) == 0 or bool(B.find_vgmstream() or B.find_ffmpeg()) is False
                pt['sound_ok'] = (r4.get('ok_count', 0) == 1) if (B.find_vgmstream() or B.find_ffmpeg()) else True
                pt['ok'] = (not pt['problem'] and pt['index_entries'] > 80000 and pt['adf_ok'] and
                            pt['data_ok'] and pt['texture_ok'] and pt['script_ok'] and pt['sound_ok'])
                res['ok'] = res['ok'] and pt['ok']
            else:
                pt['skipped'] = 'no game folder with archives_win64'
        except Exception:
            pt['error'] = traceback.format_exc()[-900:]
            pt['ok'] = False
            res['ok'] = False
        res['portable'] = pt

        # Mod organizer paths.
        moddev = M.find_moddev_root(root, app_dir())
        res['moddev'] = moddev
        res['game_dir'] = detect_game_dir(load_config(), root, app_dir()) or (os.path.dirname(moddev) if moddev else None)

        # Local AI server (optional for the self test).
        res['ollama_running'] = B.ollama_running()
        if res['ollama_running']:
            names = [n for n, _s in B.ollama_models()]
            res['ollama_models'] = len(names)
            res['ai_default_model'] = B.pick_model(names)
    except Exception:
        res['error'] = traceback.format_exc()
    with open(out_file, 'w', encoding='utf-8') as f:
        json.dump(res, f, indent=2)
    return 0 if res.get('ok') else 1


def main():
    if '--selftest' in sys.argv:
        i = sys.argv.index('--selftest')
        out_file = sys.argv[i + 1] if len(sys.argv) > i + 1 else os.path.join(tempfile.gettempdir(), 'gz_asset_studio_selftest.json')
        sys.exit(selftest(out_file))
    app = App()
    app.mainloop()


if __name__ == '__main__':
    main()
