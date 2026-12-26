"""Node graph editor panel for Generation Zero .graphc files.

GraphcPanel embeds the structural node graph editor plus the two older text
views (readable listing and exact editable ADF dump).  The editor uses
gz_graph.parse_binary / serialize so graph structure (nodes, values and
connections) can be changed and compiled back to a .graphc file.
"""
import math
import os
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import gz_graph as G
import gz_scripts

APP_NAME = 'ImprovisedGZ Studio'
NODE_W = 228
HEADER_H = 24
ROW_H = 15
NODE_PAD = 8
GRID_X = 80
GRID_Y = 44


def _short(s, n=30):
    s = str(s)
    return s if len(s) <= n else s[:n - 1] + '...'


def _dist_seg(px, py, x1, y1, x2, y2):
    dx = x2 - x1
    dy = y2 - y1
    if dx == 0 and dy == 0:
        return math.hypot(px - x1, py - y1)
    t = ((px - x1) * dx + (py - y1) * dy) / float(dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


class NodeGraphEditor(ttk.Frame):
    """Canvas + side panel editor for one parsed .graphc graph."""

    def __init__(self, master, panel, path):
        super().__init__(master)
        self.panel = panel
        self.app = getattr(panel, 'app', None)
        self.path = path
        self.graph = None
        self.catalog = None
        self.catalog_error = None
        self.pos = {}
        self.selected_id = None
        self.selected_conn = None   # (source editor id, connection index)
        self.pending_pin = None     # (source editor id, pin name)
        self.dirty = False
        self.pin_hits = []
        self.node_rects = []
        self.edge_hits = []
        self.pin_pos = {}
        self.value_widgets = []
        self.isvar_var = None
        self._drag = None
        self._pan = None
        self._mouse = (0, 0)
        self._loading = False
        self.scale = 1.0
        self.matches = []
        self.match_index = 0
        self.search_var = tk.StringVar()
        self._build_ui()
        try:
            self.catalog = G.load_catalog()
        except Exception as e:
            self.catalog = None
            self.catalog_error = str(e)
        self.load(initial=True)

    # ------------------------------------------------------------ UI
    def _build_ui(self):
        bar = ttk.Frame(self)
        bar.pack(side='top', fill='x', pady=(0, 2))
        ttk.Button(bar, text='Add Node...', command=self.add_node_dialog).pack(side='left', padx=2)
        ttk.Button(bar, text='Nodes...', command=self.node_list_dialog).pack(side='left', padx=2)
        ttk.Button(bar, text='Delete Selected', command=self.delete_selected).pack(side='left', padx=2)
        ttk.Button(bar, text='Auto Layout', command=self.auto_layout_click).pack(side='left', padx=2)
        ttk.Button(bar, text='Validate', command=self.validate_click).pack(side='left', padx=2)
        ttk.Button(bar, text='Reload', command=self.reload_click).pack(side='left', padx=2)
        self.lbl = ttk.Label(bar, text='')
        self.lbl.pack(side='left', padx=8)

        bar2 = ttk.Frame(self)
        bar2.pack(side='top', fill='x', pady=(0, 4))
        ttk.Label(bar2, text='Find:').pack(side='left')
        self.search_entry = ttk.Entry(bar2, textvariable=self.search_var, width=24)
        self.search_entry.pack(side='left', padx=(2, 2))
        self.search_entry.bind('<Return>', self._on_search_enter)
        self.search_entry.bind('<Escape>', self._on_search_escape)
        self.search_entry.bind('<KeyRelease>', self._on_search_key)
        ttk.Button(bar2, text='Prev', width=5, command=lambda: self.find_next(-1)).pack(side='left', padx=1)
        ttk.Button(bar2, text='Next', width=5, command=lambda: self.find_next(1)).pack(side='left', padx=1)
        self.match_lbl = ttk.Label(bar2, text='', width=13)
        self.match_lbl.pack(side='left', padx=4)
        ttk.Separator(bar2, orient='vertical').pack(side='left', fill='y', padx=6)
        ttk.Button(bar2, text='-', width=3, command=lambda: self.zoom_by(-1)).pack(side='left', padx=1)
        self.zoom_lbl = ttk.Label(bar2, text='100%', width=5, anchor='center')
        self.zoom_lbl.pack(side='left')
        ttk.Button(bar2, text='+', width=3, command=lambda: self.zoom_by(1)).pack(side='left', padx=1)
        ttk.Button(bar2, text='Fit', width=4, command=self.fit_view).pack(side='left', padx=1)
        ttk.Button(bar2, text='Center Sel.', command=lambda: self.center_node()).pack(side='left', padx=1)
        ttk.Label(bar2, text='Ctrl+wheel zoom, middle-drag pan, Ctrl+F find',
                  foreground='#666').pack(side='left', padx=8)

        body = ttk.Frame(self)
        body.pack(fill='both', expand=True)

        # side panel with scrollable inner frame
        side = ttk.Frame(body, width=350)
        side.pack(side='right', fill='y', padx=(6, 0))
        side.pack_propagate(False)
        self.side_canvas = tk.Canvas(side, width=340, highlightthickness=0)
        sb = ttk.Scrollbar(side, orient='vertical', command=self.side_canvas.yview)
        self.side_canvas.configure(yscrollcommand=sb.set)
        self.side_canvas.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')
        self.side_inner = ttk.Frame(self.side_canvas, padding=(2, 2))
        self.side_win = self.side_canvas.create_window((0, 0), window=self.side_inner, anchor='nw')
        self.side_inner.bind('<Configure>', self._side_configure)
        self.side_canvas.bind('<Configure>', self._side_canvas_configure)

        # canvas
        cv_wrap = ttk.Frame(body)
        cv_wrap.pack(side='left', fill='both', expand=True)
        self.canvas = tk.Canvas(cv_wrap, background='#14171c', highlightthickness=0,
                                takefocus=True)
        xs = ttk.Scrollbar(cv_wrap, orient='horizontal', command=self.canvas.xview)
        ys = ttk.Scrollbar(cv_wrap, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=xs.set, yscrollcommand=ys.set)
        self.canvas.grid(row=0, column=0, sticky='nsew')
        ys.grid(row=0, column=1, sticky='ns')
        xs.grid(row=1, column=0, sticky='ew')
        cv_wrap.rowconfigure(0, weight=1)
        cv_wrap.columnconfigure(0, weight=1)

        self.canvas.bind('<ButtonPress-1>', self._on_press)
        self.canvas.bind('<B1-Motion>', self._on_motion)
        self.canvas.bind('<ButtonRelease-1>', self._on_release)
        self.canvas.bind('<ButtonPress-3>', self._on_right)
        self.canvas.bind('<ButtonPress-2>', self._on_pan_start)
        self.canvas.bind('<B2-Motion>', self._on_pan)
        self.canvas.bind('<ButtonRelease-2>', self._on_pan_end)
        self.canvas.bind('<Motion>', self._on_hover)
        self.canvas.bind('<MouseWheel>', self._on_wheel)
        self.canvas.bind('<Control-MouseWheel>', self._on_ctrl_wheel)
        self.canvas.bind('<Shift-MouseWheel>', self._on_shift_wheel)
        self.canvas.bind('<Control-f>', self._focus_search)
        self.canvas.bind('<Control-F>', self._focus_search)
        self.canvas.bind('<Control-plus>', lambda e: self.zoom_by(1))
        self.canvas.bind('<Control-equal>', lambda e: self.zoom_by(1))
        self.canvas.bind('<Control-minus>', lambda e: self.zoom_by(-1))
        self.canvas.bind('<Control-0>', lambda e: self.fit_view())
        self.canvas.bind('<plus>', lambda e: self.zoom_by(1))
        self.canvas.bind('<equal>', lambda e: self.zoom_by(1))
        self.canvas.bind('<minus>', lambda e: self.zoom_by(-1))
        self.canvas.bind('<Escape>', self._on_escape)
        self.canvas.bind('<Delete>', lambda e: self.delete_selected())
        self.canvas.bind('<BackSpace>', lambda e: self.delete_selected())
        self.canvas.bind('<Key-f>', lambda e: self.find_next(1))
        self.canvas.bind('<Key-F>', lambda e: self.find_next(1))
        self.side_canvas.bind('<MouseWheel>', self._side_wheel)

    def _side_configure(self, _e=None):
        self.side_canvas.configure(scrollregion=self.side_canvas.bbox('all'))

    def _side_canvas_configure(self, e):
        self.side_canvas.itemconfigure(self.side_win, width=e.width)

    def _side_wheel(self, e):
        self.side_canvas.yview_scroll(int(-1 * (e.delta / 120.0)), 'units')

    def _on_wheel(self, e):
        self.canvas.yview_scroll(int(-1 * (e.delta / 120.0)), 'units')

    def _on_shift_wheel(self, e):
        self.canvas.xview_scroll(int(-1 * (e.delta / 120.0)), 'units')
        return 'break'

    def _on_ctrl_wheel(self, e):
        self.zoom_by(e.delta / 120.0, anchor=(e.x, e.y))
        return 'break'

    def _focus_search(self, _e=None):
        self.search_entry.focus_set()
        self.search_entry.selection_range(0, 'end')
        return 'break'

    # ------------------------------------------------------------ zoom / pan
    ZOOM_MIN = 0.3
    ZOOM_MAX = 2.5
    ZOOM_STEP = 1.15

    def _set_scale(self, scale):
        scale = max(self.ZOOM_MIN, min(self.ZOOM_MAX, scale))
        if abs(scale - self.scale) < 1e-6:
            return False
        self.scale = scale
        self.redraw()
        self._update_zoom_label()
        return True

    def _update_zoom_label(self):
        try:
            self.zoom_lbl.configure(text='{}%'.format(int(round(self.scale * 100))))
        except Exception:
            pass

    def zoom_by(self, steps, anchor=None):
        old = self.scale
        new = max(self.ZOOM_MIN, min(self.ZOOM_MAX, old * (self.ZOOM_STEP ** steps)))
        if abs(new - old) < 1e-6:
            return
        cv = self.canvas
        if anchor is None:
            ax = cv.winfo_width() / 2.0
            ay = cv.winfo_height() / 2.0
        else:
            ax, ay = anchor
        wx = cv.canvasx(ax) / old
        wy = cv.canvasy(ay) / old
        self.scale = new
        self.redraw()
        self.update_idletasks()
        bbox = cv.bbox('all') or (0, 0, 1, 1)
        sw = max(1, bbox[2])
        sh = max(1, bbox[3])
        cv.xview_moveto(max(0.0, (wx * new - ax) / sw))
        cv.yview_moveto(max(0.0, (wy * new - ay) / sh))
        self._update_zoom_label()

    def fit_view(self):
        if self.graph is None or not self.node_rects:
            return
        self.update_idletasks()
        cv = self.canvas
        vw = max(80, cv.winfo_width() - 24)
        vh = max(80, cv.winfo_height() - 24)
        minx = min(r[1] for r in self.node_rects)
        miny = min(r[2] for r in self.node_rects)
        maxx = max(r[3] for r in self.node_rects)
        maxy = max(r[4] for r in self.node_rects)
        w = max(1, maxx - minx)
        h = max(1, maxy - miny)
        scale = min(vw / float(w), vh / float(h))
        scale = max(self.ZOOM_MIN, min(self.ZOOM_MAX, scale))
        self.scale = scale
        self.redraw()
        self.update_idletasks()
        self._update_zoom_label()
        bbox = cv.bbox('all') or (0, 0, 1, 1)
        sw = max(1, bbox[2])
        sh = max(1, bbox[3])
        left = minx * scale - 18
        top = miny * scale - 18
        cv.xview_moveto(max(0.0, left / sw))
        cv.yview_moveto(max(0.0, top / sh))

    def center_node(self, nid=None):
        if self.graph is None:
            return
        if nid is None:
            nid = self.selected_id
        if nid is None or nid not in self.pos:
            return
        node = self._node_by_id(nid)
        if node is None:
            return
        x, y = self.pos[nid]
        h = self._node_height(node)
        cx = (x + NODE_W / 2.0) * self.scale
        cy = (y + h / 2.0) * self.scale
        cv = self.canvas
        cv.update_idletasks()
        bbox = cv.bbox('all') or (0, 0, 1, 1)
        sw = max(1, bbox[2])
        sh = max(1, bbox[3])
        vw = max(1, cv.winfo_width())
        vh = max(1, cv.winfo_height())
        cv.xview_moveto(max(0.0, min(1.0, (cx - vw / 2.0) / sw)))
        cv.yview_moveto(max(0.0, min(1.0, (cy - vh / 2.0) / sh)))

    def _on_pan_start(self, e):
        self._pan = (e.x, e.y, self.canvas.canvasx(0), self.canvas.canvasy(0))
        self.canvas.configure(cursor='fleur')
        return 'break'

    def _on_pan(self, e):
        if self._pan is None:
            return 'break'
        sx, sy, ox, oy = self._pan
        bbox = self.canvas.bbox('all') or (0, 0, 1, 1)
        sw = max(1, bbox[2])
        sh = max(1, bbox[3])
        nx = ox - (e.x - sx)
        ny = oy - (e.y - sy)
        self.canvas.xview_moveto(max(0.0, min(1.0, nx / sw)))
        self.canvas.yview_moveto(max(0.0, min(1.0, ny / sh)))
        return 'break'

    def _on_pan_end(self, _e=None):
        self._pan = None
        self.canvas.configure(cursor='')

    # ------------------------------------------------------------ search / nodes
    def _node_haystack(self, node):
        parts = [node.get('class') or '', str(node.get('id')), '#' + str(node.get('id'))]
        for v in node.get('values', []):
            parts.append(v.get('name') or '')
            parts.append(G.value_display(v))
            if v.get('data_stringhash'):
                parts.append(v['data_stringhash'])
        ins, outs = self._pins_for(node)
        parts.extend(ins)
        parts.extend(outs)
        return ' '.join(parts).lower()

    def _node_matches_tokens(self, node, toks, hay=None):
        if hay is None:
            hay = self._node_haystack(node)
        for t in toks:
            if t.startswith('#') and t[1:].isdigit():
                if str(node['id']) != t[1:]:
                    return False
            elif t not in hay:
                return False
        return True

    def _refresh_search(self, redraw=True):
        q = self.search_var.get().strip().lower()
        matches = []
        if q and self.graph is not None:
            toks = q.split()
            for n in self.graph['nodes']:
                if self._node_matches_tokens(n, toks):
                    matches.append(n['id'])
        self.matches = matches
        if not matches:
            self.match_index = 0
        else:
            self.match_index = min(self.match_index, len(matches) - 1)
        self._update_match_label()
        if redraw:
            self.redraw()

    def _update_match_label(self):
        q = self.search_var.get().strip()
        if not q:
            self.match_lbl.configure(text='')
        elif self.matches:
            self.match_lbl.configure(text='{} / {} match'.format(
                self.match_index + 1, len(self.matches)))
        else:
            self.match_lbl.configure(text='no match')

    def _on_search_key(self, _e=None):
        if self.search_var.get().strip() != getattr(self, '_last_query', ''):
            self._last_query = self.search_var.get().strip()
            self.match_index = 0
            self._refresh_search(True)

    def _on_search_enter(self, _e=None):
        self.find_next(1)
        return 'break'

    def _on_search_escape(self, _e=None):
        self.search_var.set('')
        self._last_query = ''
        self.matches = []
        self.match_index = 0
        self._update_match_label()
        self.redraw()
        self.canvas.focus_set()

    def find_next(self, direction=1):
        if self.graph is None:
            return
        if not self.search_var.get().strip():
            self._focus_search()
            return
        if not self.matches:
            self._refresh_search(False)
        if not self.matches:
            return
        self.match_index = (self.match_index + direction) % len(self.matches)
        nid = self.matches[self.match_index]
        self._update_match_label()
        self._go_to_node(nid)

    def _go_to_node(self, nid):
        if nid is None or self._node_by_id(nid) is None:
            return
        if not self._apply_edits(True):
            return
        self.selected_id = nid
        self.selected_conn = None
        self.pending_pin = None
        self._fill_side()
        self.redraw()
        self.center_node(nid)
        if self.app is not None:
            self.app.set_status('Jumped to node #{} ({})'.format(nid, self._node_by_id(nid)['class']))

    def node_list_dialog(self):
        if self.graph is None:
            return
        top = tk.Toplevel(self)
        top.title('Nodes - jump to node')
        top.transient(self.winfo_toplevel())
        top.geometry('560x620')
        top.grab_set()
        ttk.Label(top, text='Search by class, node id (#12), value or pin name:').pack(anchor='w', padx=8, pady=(8, 2))
        search = tk.StringVar()
        ent = ttk.Entry(top, textvariable=search)
        ent.pack(fill='x', padx=8)
        mid = ttk.Frame(top)
        mid.pack(fill='both', expand=True, padx=8, pady=6)
        lb = tk.Listbox(mid, font=('Consolas', 9), exportselection=False)
        sb = ttk.Scrollbar(mid, orient='vertical', command=lb.yview)
        lb.configure(yscrollcommand=sb.set)
        lb.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')
        info = ttk.Label(top, wraplength=530, justify='left', foreground='#444')
        info.pack(anchor='w', padx=8)
        count_lbl = ttk.Label(top, text='', foreground='#666')
        count_lbl.pack(anchor='w', padx=8, pady=(4, 0))
        btns = ttk.Frame(top)
        btns.pack(fill='x', padx=8, pady=8)

        shown = []

        def refresh(*_a):
            q = search.get().strip().lower()
            toks = q.split()
            lb.delete(0, 'end')
            shown.clear()
            for node in sorted(self.graph['nodes'], key=lambda n: n['id']):
                if not self._node_matches_tokens(node, toks):
                    continue
                shown.append(node['id'])
                vals = ', '.join('{}={}'.format(v.get('name'), G.value_display(v))
                                 for v in node.get('values', []))
                txt = '#{:<5} {:<28} {}'.format(node['id'], node['class'], _short(vals, 40))
                lb.insert('end', txt)
            count_lbl.configure(text='{} of {} nodes'.format(len(shown), len(self.graph['nodes'])))
            if lb.size():
                lb.selection_set(0)
                show_sel()
            else:
                info.configure(text='No node matches.')

        def sel_id():
            sel = lb.curselection()
            if not sel:
                return None
            idx = sel[0]
            return shown[idx] if 0 <= idx < len(shown) else None

        def show_sel(*_a):
            nid = sel_id()
            node = self._node_by_id(nid) if nid is not None else None
            if node is None:
                info.configure(text='')
                return
            vals = ['  {} = {} ({})'.format(v.get('name'), G.value_display(v), v.get('type'))
                    for v in node.get('values', [])]
            conns = ['  {} -> node {}.{}'.format(c.get('from_pin'), c.get('to_node_id'), c.get('to_pin'))
                     for c in node.get('connections', [])]
            lines = ['Node #{}  {}'.format(nid, node['class'])]
            lines.extend(vals or ['  (no values)'])
            if conns:
                lines.append('Connections:')
                lines.extend(conns[:8])
            info.configure(text='\n'.join(lines))

        def do_jump(_e=None):
            nid = sel_id()
            if nid is None:
                return
            top.destroy()
            self._go_to_node(nid)
            self._refresh_search(True)

        search.trace_add('write', refresh)
        lb.bind('<<ListboxSelect>>', show_sel)
        lb.bind('<Double-Button-1>', do_jump)
        lb.bind('<Return>', do_jump)
        lb.bind('<Escape>', lambda e: top.destroy())
        ent.bind('<Return>', lambda e: do_jump())
        ent.bind('<Down>', lambda e: lb.focus_set())
        ent.bind('<Escape>', lambda e: top.destroy())
        ttk.Button(btns, text='Jump to Node', command=do_jump).pack(side='left')
        ttk.Button(btns, text='Cancel', command=top.destroy).pack(side='right')
        refresh()
        ent.focus_set()

    # ------------------------------------------------------------ model load
    def load(self, initial=False):
        self._loading = True
        try:
            with open(self.path, 'rb') as f:
                raw = f.read()
            self.graph = G.parse_binary(raw)
        except Exception as e:
            self.graph = None
            self._loading = False
            messagebox.showerror(APP_NAME, 'Cannot read graph:\n{}'.format(e))
            if not initial:
                return
            raise
        self.selected_id = None
        self.selected_conn = None
        self.pending_pin = None
        self.dirty = False
        self.pos = {}
        self.scale = 1.0
        self.search_var.set('')
        self._last_query = ''
        self.matches = []
        self.match_index = 0
        self._update_match_label()
        self._update_zoom_label()
        self._auto_layout()
        self._fill_side()
        self.redraw()
        self._loading = False
        self._update_title()
        self.after(60, self._fit_if_ready)
        if self.app is not None:
            self.app.set_status('Node graph editor: {} ({} nodes, {} connections)'.format(
                os.path.basename(self.path), self.graph['node_count'],
                self.graph['connection_count']))

    def _update_title(self):
        if self.graph is None:
            self.lbl.configure(text='')
            return
        n = len(self.graph['nodes'])
        c = sum(len(x['connections']) for x in self.graph['nodes'])
        dirty = '  [edited]' if self.dirty else ''
        extra = '  (no node catalog: Add Node disabled)' if self.catalog is None else ''
        self.lbl.configure(text='{} nodes, {} connections{}'.format(n, c, dirty) + extra)

    def reload_click(self):
        if self.dirty and not messagebox.askyesno(APP_NAME, 'Discard unsaved graph edits and reload the file?'):
            return
        try:
            self.load()
        except Exception:
            pass

    def auto_layout_click(self):
        if self.graph is None:
            return
        self._auto_layout()
        self.redraw()
        self.fit_view()

    def _fit_if_ready(self):
        try:
            if self.winfo_exists() and self.canvas.winfo_width() > 50:
                self.fit_view()
        except Exception:
            pass

    # ------------------------------------------------------------ layout
    def _node_by_id(self, nid):
        for n in self.graph['nodes']:
            if n['id'] == nid:
                return n
        return None

    def _class_pins(self, cls, key):
        if self.catalog:
            info = self.catalog['classes'].get(cls)
            if info:
                return [p['name'] for p in info.get(key, [])]
        return []

    def _pins_for(self, node):
        outs = list(self._class_pins(node['class'], 'output_pins'))
        for c in node['connections']:
            if c.get('from_pin') and c['from_pin'] not in outs:
                outs.append(c['from_pin'])
        ins = list(self._class_pins(node['class'], 'input_pins'))
        nid = node['id']
        for src in self.graph['nodes']:
            for c in src['connections']:
                if c.get('to_node_id') == nid and c.get('to_pin') and c['to_pin'] not in ins:
                    ins.append(c['to_pin'])
        return ins, outs

    def _node_height(self, node):
        ins, outs = self._pins_for(node)
        rows = max(len(ins), len(outs)) + len(node.get('values', []))
        return HEADER_H + rows * ROW_H + NODE_PAD

    def _auto_layout(self):
        nodes = self.graph['nodes']
        n = len(nodes)
        cols = max(1, min(5, int(math.ceil(math.sqrt(max(1, n) * 0.9)))))
        col_y = [GRID_Y] * cols
        self.pos = {}
        for i, node in enumerate(nodes):
            col = i % cols
            x = GRID_X + col * (NODE_W + 90)
            y = col_y[col]
            self.pos[node['id']] = [x, y]
            col_y[col] = y + self._node_height(node) + 34

    # ------------------------------------------------------------ drawing
    def redraw(self):
        cv = self.canvas
        cv.delete('all')
        self.pin_hits = []
        self.node_rects = []
        self.edge_hits = []
        self.pin_pos = {}
        if self.graph is None:
            return
        nodes = self.graph['nodes']
        by_id = {n['id']: n for n in nodes}
        S = self.scale

        def fs(base):
            return max(6, int(round(base * S)))

        def sx(v):
            return v * S

        pr = max(2.0, 4.0 * S)
        query = self.search_var.get().strip()
        match_set = set(self.matches) if query else set()

        # Geometry first: pin positions (world coordinates) for every node.
        geom = {}
        for node in nodes:
            nid = node['id']
            x, y = self.pos.get(nid, [GRID_X, GRID_Y])
            w = NODE_W
            ins, outs = self._pins_for(node)
            pin_rows = max(len(ins), len(outs))
            h = HEADER_H + (pin_rows + len(node['values'])) * ROW_H + NODE_PAD
            geom[nid] = (x, y, w, h, ins, outs, pin_rows)
            for i, pin in enumerate(ins):
                py = y + HEADER_H + i * ROW_H + ROW_H // 2
                self.pin_pos[(nid, 'in', pin)] = (x, py)
            for i, pin in enumerate(outs):
                py = y + HEADER_H + i * ROW_H + ROW_H // 2
                self.pin_pos[(nid, 'out', pin)] = (x + w, py)

        # Edges (drawn in screen coordinates, hit-test data in world coordinates).
        for src in nodes:
            sid = src['id']
            for ci, c in enumerate(src['connections']):
                tgt = by_id.get(c.get('to_node_id'))
                p1 = self.pin_pos.get((sid, 'out', c.get('from_pin')))
                if p1 is None:
                    g = geom.get(sid)
                    p1 = (g[0] + g[2], g[1] + g[3] / 2.0) if g else (0, 0)
                if tgt is not None:
                    p2 = self.pin_pos.get((tgt['id'], 'in', c.get('to_pin')))
                    if p2 is None:
                        g = geom.get(tgt['id'])
                        p2 = (g[0], g[1] + g[3] / 2.0) if g else p1
                else:
                    p2 = p1
                sel = self.selected_conn == (sid, ci)
                color = '#ffd166' if sel else '#7f8a9e'
                width = max(1, int(round((3 if sel else 2) * S)))
                x1, y1 = sx(p1[0]), sx(p1[1])
                x2, y2 = sx(p2[0]), sx(p2[1])
                dx = max(40 * S, abs(x2 - x1) * 0.45)
                cv.create_line(x1, y1, x1 + dx, y1, x2 - dx, y2, x2, y2,
                               smooth=True, fill=color, width=width, tags='edge')
                ah = max(4.0, 8.0 * S)
                if x2 >= x1:
                    cv.create_polygon(x2, y2, x2 - ah, y2 - ah / 2.0, x2 - ah, y2 + ah / 2.0,
                                      fill=color, outline=color)
                else:
                    cv.create_polygon(x2, y2, x2 + ah, y2 - ah / 2.0, x2 + ah, y2 + ah / 2.0,
                                      fill=color, outline=color)
                self.edge_hits.append((sid, ci, p1[0], p1[1], p2[0], p2[1]))

        # Pending connection line.
        if self.pending_pin is not None:
            pk = (self.pending_pin[0], 'out', self.pending_pin[1])
            p0 = self.pin_pos.get(pk)
            if p0 is not None:
                mx, my = self._mouse
                cv.create_line(sx(p0[0]), sx(p0[1]), sx(mx), sx(my), fill='#ffd166',
                               width=max(1, int(round(2 * S))), dash=(4, 3))

        # Nodes.
        for node in nodes:
            nid = node['id']
            if nid not in geom:
                continue
            x, y, w, h, ins, outs, pin_rows = geom[nid]
            selected = (self.selected_id == nid)
            found = nid in match_set
            outline = '#ffd166' if selected else ('#4dd0e1' if found else '#4a5364')
            cv.create_rectangle(sx(x), sx(y), sx(x + w), sx(y + h),
                                fill='#252b35', outline=outline,
                                width=max(1, int(round((2 if (selected or found) else 1) * S))),
                                tags='node')
            cv.create_rectangle(sx(x), sx(y), sx(x + w), sx(y + HEADER_H),
                                fill='#3d4b63' if selected else '#303a4c',
                                outline='', tags='node')
            title = '{}  #{}'.format(node['class'] or '0x{:08x}'.format(node.get('class_hash') or 0), nid)
            if node.get('is_variable'):
                title += ' [var]'
            cv.create_text(sx(x + 7), sx(y + HEADER_H / 2.0), text=_short(title, 31), anchor='w',
                           fill='#eef2f8', font=('Segoe UI', fs(9), 'bold'))
            # pins
            for i, pin in enumerate(ins):
                py = y + HEADER_H + i * ROW_H + ROW_H // 2
                cv.create_oval(sx(x) - pr, sx(py) - pr, sx(x) + pr, sx(py) + pr,
                               fill='#65c77a', outline='#0e1116', tags='pin')
                cv.create_text(sx(x + 9), sx(py), text=_short(pin, 14), anchor='w',
                               fill='#9ed7ab', font=('Segoe UI', fs(8)))
                self.pin_hits.append(('in', nid, pin, x, py))
            for i, pin in enumerate(outs):
                py = y + HEADER_H + i * ROW_H + ROW_H // 2
                active = self.pending_pin == (nid, pin)
                cv.create_oval(sx(x + w) - pr, sx(py) - pr, sx(x + w) + pr, sx(py) + pr,
                               fill='#ffd166' if active else '#6aa9ff',
                               outline='#0e1116', tags='pin')
                cv.create_text(sx(x + w - 9), sx(py), text=_short(pin, 14), anchor='e',
                               fill='#a9c9f7', font=('Segoe UI', fs(8)))
                self.pin_hits.append(('out', nid, pin, x + w, py))
            # values
            vy = y + HEADER_H + pin_rows * ROW_H
            for v in node.get('values', []):
                txt = '{} = {}'.format(v.get('name') or '?', G.value_display(v))
                cv.create_text(sx(x + 8), sx(vy + ROW_H // 2), text=_short(txt, 36), anchor='w',
                               fill='#d7dde7', font=('Consolas', fs(8)))
                vy += ROW_H
            self.node_rects.append((nid, x, y, x + w, y + h))

        # scrollregion in screen coordinates
        maxx = (max([r[3] for r in self.node_rects] + [600]) + 80) * S
        maxy = (max([r[4] for r in self.node_rects] + [400]) + 80) * S
        cv.configure(scrollregion=(0, 0, maxx, maxy))

    # ------------------------------------------------------------ hit tests
    def _hit_pin(self, x, y, radius=None):
        if radius is None:
            radius = 10.0 / max(self.scale, 0.15)
        best = None
        for kind, nid, pin, px, py in reversed(self.pin_hits):
            if abs(px - x) <= radius and abs(py - y) <= radius:
                best = (kind, nid, pin)
                break
        return best

    def _hit_node(self, x, y):
        for nid, x1, y1, x2, y2 in reversed(self.node_rects):
            if x1 <= x <= x2 and y1 <= y <= y2:
                return nid
        return None

    def _hit_edge(self, x, y, radius=None):
        if radius is None:
            radius = 8.0 / max(self.scale, 0.15)
        best = None
        bestd = radius
        for sid, ci, x1, y1, x2, y2 in self.edge_hits:
            d = _dist_seg(x, y, x1, y1, x2, y2)
            if d <= bestd:
                bestd = d
                best = (sid, ci)
        return best

    def _event_xy(self, e):
        return (self.canvas.canvasx(e.x) / self.scale,
                self.canvas.canvasy(e.y) / self.scale)

    def _on_hover(self, e):
        self._mouse = self._event_xy(e)
        if self.pending_pin is not None:
            self.redraw()

    def _on_escape(self, _e=None):
        if self.pending_pin is not None:
            self.pending_pin = None
            self.redraw()
            return
        self.selected_conn = None
        self.selected_id = None
        self._fill_side()
        self.redraw()

    def _on_right(self, e):
        self.pending_pin = None
        self.redraw()

    # ------------------------------------------------------------ mouse
    def _on_press(self, e):
        self.canvas.focus_set()
        x, y = self._event_xy(e)
        self._mouse = (x, y)
        pin = self._hit_pin(x, y)
        if pin is not None:
            kind, nid, pname = pin
            if kind == 'out':
                # start a new link from this output pin
                self.pending_pin = (nid, pname)
                self.selected_conn = None
                self.redraw()
                return
            if kind == 'in' and self.pending_pin is not None:
                self._connect_pending(nid, pname)
                return
            # plain input pin click: just select the node
            self._select_node(nid)
            return
        if self.pending_pin is not None:
            self.pending_pin = None
            self.redraw()
            return
        nid = self._hit_node(x, y)
        if nid is not None:
            self._select_node(nid)
            self._drag = (nid, x - self.pos[nid][0], y - self.pos[nid][1], x, y, False)
            return
        edge = self._hit_edge(x, y)
        if edge is not None:
            if self._apply_edits(True):
                self.selected_conn = edge
                self.selected_id = None
                self._fill_side()
                self.redraw()
            return
        # empty click
        if self._apply_edits(True):
            self.selected_id = None
            self.selected_conn = None
            self._fill_side()
            self.redraw()

    def _on_motion(self, e):
        x, y = self._event_xy(e)
        self._mouse = (x, y)
        if self._drag is not None:
            nid, ox, oy, sx0, sy0, moved = self._drag
            if not moved and (abs(x - sx0) > 3.0 / max(self.scale, 0.1) or abs(y - sy0) > 3.0 / max(self.scale, 0.1)):
                moved = True
            self._drag = (nid, ox, oy, sx0, sy0, moved)
            if moved:
                self.pos[nid] = [x - ox, y - oy]
                self.redraw()
        elif self.pending_pin is not None:
            pass

    def _on_release(self, e):
        x, y = self._event_xy(e)
        self._mouse = (x, y)
        drag = self._drag
        self._drag = None
        if drag is not None and drag[5]:
            return
        if self.pending_pin is not None:
            pin = self._hit_pin(x, y, radius=12.0 / max(self.scale, 0.15))
            if pin is not None and pin[0] == 'in':
                self._connect_pending(pin[1], pin[2])
            self.redraw()

    def _connect_pending(self, tgt_id, tgt_pin):
        src_id, src_pin = self.pending_pin
        self.pending_pin = None
        if src_id == tgt_id:
            messagebox.showinfo(APP_NAME, 'A node cannot connect to itself.', parent=self)
            self.redraw()
            return
        if not self._apply_edits(True):
            self.redraw()
            return
        src = self._node_by_id(src_id)
        tgt = self._node_by_id(tgt_id)
        if src is None or tgt is None:
            self.redraw()
            return
        for c in src['connections']:
            if (c.get('to_node_id') == tgt_id and c.get('from_pin') == src_pin
                    and c.get('to_pin') == tgt_pin):
                messagebox.showinfo(APP_NAME, 'That connection already exists.', parent=self)
                self.redraw()
                return
        src['connections'].append({
            'from_pin': src_pin,
            'from_pin_hash': G.hash32(src_pin),
            'to_node_id': tgt_id,
            'to_pin': tgt_pin,
            'to_pin_hash': G.hash32(tgt_pin),
        })
        self.graph['connection_count'] = sum(len(x['connections']) for x in self.graph['nodes'])
        self.dirty = True
        self.selected_id = src_id
        self.selected_conn = None
        self._fill_side()
        self.redraw()
        self._update_title()
        if self.app is not None:
            self.app.set_status('Added connection {} -> node {}:{}'.format(
                src_pin, tgt_id, tgt_pin))

    def _select_node(self, nid):
        if self.selected_id == nid:
            return
        if not self._apply_edits(True):
            return
        self.selected_id = nid
        self.selected_conn = None
        self._fill_side()
        self.redraw()

    # ------------------------------------------------------------ side panel
    def _bind_side_wheels(self, widget=None):
        if widget is None:
            widget = self.side_inner
        try:
            widget.bind('<MouseWheel>', self._side_wheel, add='+')
        except Exception:
            pass
        for c in widget.winfo_children():
            self._bind_side_wheels(c)

    def _fill_side(self):
        for w in self.side_inner.winfo_children():
            w.destroy()
        self.value_widgets = []
        self.isvar_var = None
        inner = self.side_inner
        self.after_idle(self._bind_side_wheels)
        if self.graph is None:
            ttk.Label(inner, text='No graph loaded.').pack(anchor='w')
            return
        if self.selected_conn is not None:
            sid, ci = self.selected_conn
            src = self._node_by_id(sid)
            if src is not None and 0 <= ci < len(src['connections']):
                c = src['connections'][ci]
                tgt = self._node_by_id(c.get('to_node_id'))
                ttk.Label(inner, text='Selected connection', font=('Segoe UI', 10, 'bold')).pack(anchor='w', pady=(2, 4))
                ttk.Label(inner, text='Node {} {} . {}  ->  node {} {} . {}'.format(
                    sid, src['class'], c.get('from_pin'), c.get('to_node_id'),
                    tgt['class'] if tgt else '?', c.get('to_pin')),
                    wraplength=320, justify='left').pack(anchor='w')
                ttk.Button(inner, text='Delete Connection',
                           command=lambda: self._remove_out(sid, ci)).pack(anchor='w', pady=6)
                ttk.Label(inner, text='Start hash: 0x{:08x}\nEnd hash: 0x{:08x}'.format(
                    c.get('from_pin_hash') or 0, c.get('to_pin_hash') or 0),
                    justify='left', foreground='#666').pack(anchor='w', pady=(4, 0))
                return
            self.selected_conn = None
        node = self._node_by_id(self.selected_id) if self.selected_id is not None else None
        if node is None:
            ttk.Label(inner, text='Node graph editor\n', font=('Segoe UI', 10, 'bold')).pack(anchor='w')
            ttk.Label(inner, wraplength=330, justify='left', text=(
                'Click a node to edit its values and connections.\n\n'
                'Drag a node to move it.\n'
                'Click an output pin (blue, right edge), then click an input pin '
                '(green, left edge) to add a connection. Esc cancels.\n'
                'Click a connection line or a node, then Delete removes it.\n'
                'Use Add Node... to insert a new node class from the catalog.\n\n'
                'Compile buttons on the top bar write a new .graphc file. '
                'Values are applied before compile.')).pack(anchor='w')
            ttk.Separator(inner, orient='horizontal').pack(fill='x', pady=8)
            if self.catalog is None:
                ttk.Label(inner, foreground='#a33', wraplength=330, justify='left',
                          text='Node catalog not loaded: ' + str(self.catalog_error)).pack(anchor='w')
            else:
                ttk.Label(inner, text='Catalog: {} classes, {} source graphs'.format(
                    len(self.catalog['classes']), self.catalog.get('source_graphs', 0))).pack(anchor='w')
            return

        nid = node['id']
        ttk.Label(inner, text='Node #{}  {}'.format(nid, node['class']),
                  font=('Segoe UI', 10, 'bold')).pack(anchor='w', pady=(2, 2))
        self.isvar_var = tk.BooleanVar(value=bool(node.get('is_variable')))
        ttk.Checkbutton(inner, text='IsVariable', variable=self.isvar_var).pack(anchor='w')
        ttk.Separator(inner, orient='horizontal').pack(fill='x', pady=5)

        values = node.get('values', [])
        choices = {}
        if self.catalog:
            info = self.catalog['classes'].get(node['class']) or {}
            for it in info.get('values', []):
                if it.get('choices'):
                    choices[it['name']] = it['choices']
        if not values:
            ttk.Label(inner, text='(no values)', foreground='#666').pack(anchor='w')
        for v in values:
            vtype = (v.get('type') or '').upper()
            lf = ttk.LabelFrame(inner, text='{}  [{}]'.format(v.get('name'), vtype), padding=4)
            lf.pack(fill='x', pady=3)
            rec = {'value': v, 'type': vtype}
            if vtype == 'BOOL':
                var = tk.BooleanVar(value=(v.get('data_int') or 0) != 0)
                ttk.Checkbutton(lf, text='true', variable=var).pack(anchor='w')
                rec['var'] = var
            elif vtype in ('INT', 'UINT', 'GAMEOBJECT'):
                var = tk.StringVar(value=str(v.get('data_int') or 0))
                ttk.Entry(lf, textvariable=var, width=36).pack(anchor='w')
                rec['var'] = var
            elif vtype == 'FLOAT':
                f = v.get('data_float')
                if f is None:
                    f = 0.0
                var = tk.StringVar(value=str(f))
                ttk.Entry(lf, textvariable=var, width=36).pack(anchor='w')
                rec['var'] = var
            elif vtype in G.HASH_TYPES:
                names = list(choices.get(v.get('name'), []))
                cur = v.get('data_stringhash') or ''
                if cur and cur not in names:
                    names.insert(0, cur)
                if not names:
                    names = ['']
                var = tk.StringVar(value=cur if cur else '')
                ttk.Combobox(lf, textvariable=var, values=names, width=34).pack(anchor='w')
                if v.get('data_stringhash_value') not in (None, G.DEADBEEF):
                    ttk.Label(lf, text='hash: 0x{:08x}'.format(v.get('data_stringhash_value') or 0),
                              foreground='#666').pack(anchor='w')
                rec['var'] = var
            elif vtype in ('VECTOR3F', 'FLOAT3'):
                vec = list(v.get('data_vector3f') or [0.0, 0.0, 0.0])
                vec += [0.0] * (3 - len(vec))
                row = ttk.Frame(lf)
                row.pack(anchor='w')
                vars_ = []
                for i in range(3):
                    var = tk.StringVar(value=str(vec[i]))
                    ttk.Label(row, text='xyz'[i] + ':').pack(side='left')
                    ttk.Entry(row, textvariable=var, width=10).pack(side='left', padx=(1, 6))
                    vars_.append(var)
                rec['vars'] = vars_
            elif vtype in ('BYTECODE', 'BYTE', 'BYTES', 'RAW', 'B'):
                b = v.get('data_string') or b''
                if isinstance(b, str):
                    b = b.encode('latin-1', 'replace')
                var = tk.StringVar(value=b.hex())
                ttk.Entry(lf, textvariable=var, width=36).pack(anchor='w')
                ttk.Label(lf, text='hex bytes ({})'.format(len(b)), foreground='#666').pack(anchor='w')
                rec['var'] = var
            else:  # STRING and unknown
                b = v.get('data_string') or b''
                if isinstance(b, bytes):
                    try:
                        s = b.decode('utf-8')
                    except UnicodeDecodeError:
                        s = b.decode('latin-1', 'replace')
                else:
                    s = str(b)
                var = tk.StringVar(value=s)
                ttk.Entry(lf, textvariable=var, width=36).pack(anchor='w')
                rec['var'] = var
            self.value_widgets.append(rec)

        apply_row = ttk.Frame(inner)
        apply_row.pack(fill='x', pady=4)
        ttk.Button(apply_row, text='Apply Values', command=self.apply_click).pack(side='left')
        ttk.Button(apply_row, text='Delete Node', command=self.delete_selected).pack(side='right')

        ttk.Separator(inner, orient='horizontal').pack(fill='x', pady=5)
        ttk.Label(inner, text='Outgoing connections', font=('Segoe UI', 9, 'bold')).pack(anchor='w')
        conns = node.get('connections', [])
        if not conns:
            ttk.Label(inner, text='(none)', foreground='#666').pack(anchor='w')
        for ci, c in enumerate(conns):
            tgt = self._node_by_id(c.get('to_node_id'))
            row = ttk.Frame(inner)
            row.pack(fill='x', pady=1)
            txt = '{} -> node {}:{}.{}'.format(
                c.get('from_pin'), c.get('to_node_id'),
                tgt['class'] if tgt else '?', c.get('to_pin'))
            ttk.Label(row, text=_short(txt, 38), width=34).pack(side='left')
            ttk.Button(row, text='Remove', width=7,
                       command=lambda sid=nid, idx=ci: self._remove_out(sid, idx)).pack(side='right')
        ttk.Separator(inner, orient='horizontal').pack(fill='x', pady=5)
        ttk.Label(inner, text='Incoming connections', font=('Segoe UI', 9, 'bold')).pack(anchor='w')
        incoming = []
        for src in self.graph['nodes']:
            for ci, c in enumerate(src['connections']):
                if c.get('to_node_id') == nid:
                    incoming.append((src, ci, c))
        if not incoming:
            ttk.Label(inner, text='(none)', foreground='#666').pack(anchor='w')
        for src, ci, c in incoming:
            row = ttk.Frame(inner)
            row.pack(fill='x', pady=1)
            txt = 'node {}:{}.{} -> {}'.format(
                src['id'], src['class'], c.get('from_pin'), c.get('to_pin'))
            ttk.Label(row, text=_short(txt, 38), width=34).pack(side='left')
            ttk.Button(row, text='Remove', width=7,
                       command=lambda sid=src['id'], idx=ci: self._remove_out(sid, idx)).pack(side='right')

    def _collect_edits(self):
        node = self._node_by_id(self.selected_id) if self.selected_id is not None else None
        if node is None:
            return True
        new_vals = {}
        for rec in self.value_widgets:
            v = rec['value']
            t = rec['type']
            name = v.get('name')
            try:
                if t == 'BOOL':
                    new_vals[id(v)] = {'data_int': 1 if rec['var'].get() else 0}
                elif t in ('INT', 'UINT', 'GAMEOBJECT'):
                    new_vals[id(v)] = {'data_int': int(str(rec['var'].get()).strip(), 0)}
                elif t == 'FLOAT':
                    new_vals[id(v)] = {'data_float': float(str(rec['var'].get()).strip()),
                                       'data_int': 0}
                elif t in G.HASH_TYPES:
                    s = str(rec['var'].get()).strip()
                    new_vals[id(v)] = {
                        'data_stringhash': s,
                        'data_stringhash_value': G.hash32(s) if s else G.DEADBEEF,
                        'data_int': 0,
                    }
                elif t in ('VECTOR3F', 'FLOAT3'):
                    vec = [float(str(x.get()).strip()) for x in rec['vars']]
                    new_vals[id(v)] = {'data_vector3f': vec, 'data_float': 0.0}
                elif t in ('BYTECODE', 'BYTE', 'BYTES', 'RAW', 'B'):
                    hx = ''.join(str(rec['var'].get()).split())
                    if len(hx) % 2:
                        raise ValueError('odd number of hex digits')
                    new_vals[id(v)] = {'data_string': bytes.fromhex(hx)}
                else:
                    s = str(rec['var'].get())
                    if '\x00' in s:
                        raise ValueError('NUL character is not allowed')
                    new_vals[id(v)] = {'data_string': s.encode('utf-8')}
            except Exception as e:
                raise ValueError('{} ({}): {}'.format(name, t, e))
        for rec in self.value_widgets:
            v = rec['value']
            v.update(new_vals[id(v)])
        if self.isvar_var is not None:
            node['is_variable'] = bool(self.isvar_var.get())
        return True

    def _apply_edits(self, show_errors=False):
        old = getattr(self, '_snapshot', None)
        try:
            self._collect_edits()
        except ValueError as e:
            if show_errors:
                messagebox.showerror(APP_NAME, 'Value error:\n{}'.format(e), parent=self)
            return False
        return True

    def apply_click(self):
        if self._apply_edits(True):
            self.dirty = True
            self._fill_side()
            self.redraw()
            self._update_title()
            if self.app is not None:
                self.app.set_status('Applied value edits on node {}.'.format(self.selected_id))

    # ------------------------------------------------------------ edits
    def _remove_out(self, src_id, idx):
        if not self._apply_edits(True):
            return
        src = self._node_by_id(src_id)
        if src is None or not (0 <= idx < len(src['connections'])):
            return
        src['connections'].pop(idx)
        self.graph['connection_count'] = sum(len(x['connections']) for x in self.graph['nodes'])
        self.dirty = True
        self.selected_conn = None
        self._fill_side()
        self.redraw()
        self._update_title()

    def delete_selected(self):
        if self.graph is None:
            return
        if self.selected_conn is not None:
            sid, ci = self.selected_conn
            self._remove_out(sid, ci)
            return
        if self.selected_id is None:
            return
        nid = self.selected_id
        node = self._node_by_id(nid)
        if node is None:
            return
        if not self._apply_edits(True):
            return
        incoming = sum(1 for s in self.graph['nodes'] for c in s['connections']
                       if c.get('to_node_id') == nid)
        outgoing = len(node['connections'])
        if not messagebox.askyesno(APP_NAME, 'Delete node #{} ({})?\n{} outgoing and {} incoming connection(s) will also be removed.'.format(
                nid, node['class'], outgoing, incoming), parent=self):
            return
        self.graph['nodes'] = [n for n in self.graph['nodes'] if n['id'] != nid]
        for n in self.graph['nodes']:
            n['connections'] = [c for c in n['connections'] if c.get('to_node_id') != nid]
        self.graph['node_count'] = len(self.graph['nodes'])
        self.graph['connection_count'] = sum(len(x['connections']) for x in self.graph['nodes'])
        self.selected_id = None
        self.selected_conn = None
        self.pending_pin = None
        self.pos.pop(nid, None)
        self.dirty = True
        self._fill_side()
        self._update_title()
        self._refresh_search(True)
        if self.app is not None:
            self.app.set_status('Deleted node #{} ({})'.format(nid, node['class']))

    def add_node_dialog(self):
        if self.graph is None:
            return
        if self.catalog is None:
            messagebox.showerror(APP_NAME, 'Node catalog is not available:\n{}'.format(self.catalog_error))
            return
        top = tk.Toplevel(self)
        top.title('Add node')
        top.transient(self.winfo_toplevel())
        top.geometry('520x640')
        top.grab_set()
        names = sorted(self.catalog['classes'])
        ttk.Label(top, text='Search by class, value, pin or type (for example ONEVENT, RECEIVED, BOOL):').pack(
            anchor='w', padx=8, pady=(8, 2))
        search = tk.StringVar()
        ent = ttk.Entry(top, textvariable=search)
        ent.pack(fill='x', padx=8)
        opt = ttk.Frame(top)
        opt.pack(fill='x', padx=8, pady=(3, 0))
        sort_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt, text='Most used first', variable=sort_var,
                        command=lambda: refresh()).pack(side='left')
        count_lbl = ttk.Label(opt, text='', foreground='#666')
        count_lbl.pack(side='right')
        mid = ttk.Frame(top)
        mid.pack(fill='both', expand=True, padx=8, pady=6)
        lb = tk.Listbox(mid, font=('Consolas', 9), exportselection=False)
        sb = ttk.Scrollbar(mid, orient='vertical', command=lb.yview)
        lb.configure(yscrollcommand=sb.set)
        lb.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')
        info = ttk.Label(top, wraplength=480, justify='left', foreground='#555')
        info.pack(anchor='w', padx=8)
        btns = ttk.Frame(top)
        btns.pack(fill='x', padx=8, pady=8)
        shown = []

        def class_hay(n):
            cl = self.catalog['classes'][n]
            parts = [n]
            for v in cl.get('values', []):
                parts.append(v.get('name') or '')
                parts.append(v.get('type') or '')
                parts.extend(v.get('choices') or [])
            parts.extend(p.get('name', '') for p in cl.get('output_pins', []))
            parts.extend(p.get('name', '') for p in cl.get('input_pins', []))
            return ' '.join(parts).lower()

        def refresh(*_a):
            q = search.get().strip().lower()
            toks = q.split()
            if sort_var.get():
                order = sorted(names, key=lambda n: (-self.catalog['classes'][n].get('count', 0), n))
            else:
                order = names
            lb.delete(0, 'end')
            shown.clear()
            for n in order:
                if all(t in class_hay(n) for t in toks):
                    shown.append(n)
                    lb.insert('end', '{}  (x{})'.format(n, self.catalog['classes'][n].get('count', 0)))
            count_lbl.configure(text='{} of {} classes'.format(len(shown), len(names)))
            if lb.size():
                lb.selection_set(0)
                lb.see(0)
                show_sel()
            else:
                info.configure(text='No class matches. Try a class name, value name, pin name or value type.')

        def sel_name():
            sel = lb.curselection()
            if not sel:
                return None
            idx = sel[0]
            return shown[idx] if 0 <= idx < len(shown) else None

        def show_sel(*_a):
            n = sel_name()
            if not n:
                info.configure(text='')
                return
            cl = self.catalog['classes'][n]
            parts = [n, 'hash 0x{:08x}'.format(cl.get('hash', G.hash32(n))),
                     'used {}x'.format(cl.get('count', 0))]
            vs = []
            for v in cl.get('values', []):
                s = '{} ({})'.format(v.get('name'), v.get('type'))
                ch = v.get('choices') or []
                if ch:
                    s += ' choices: ' + ', '.join(ch[:6]) + ('...' if len(ch) > 6 else '')
                vs.append(s)
            parts.append('values: ' + ('; '.join(vs) if vs else '(none)'))
            op = [p['name'] for p in cl.get('output_pins', [])]
            ip = [p['name'] for p in cl.get('input_pins', [])]
            if op:
                parts.append('out pins: ' + ', '.join(op))
            if ip:
                parts.append('in pins: ' + ', '.join(ip))
            info.configure(text='\n'.join(parts))

        def do_add(_e=None):
            n = sel_name()
            if not n:
                return
            top.destroy()
            self._create_node(n)

        search.trace_add('write', refresh)
        lb.bind('<<ListboxSelect>>', show_sel)
        lb.bind('<Double-Button-1>', do_add)
        lb.bind('<Return>', do_add)
        lb.bind('<Escape>', lambda e: top.destroy())
        ent.bind('<Return>', lambda e: do_add())
        ent.bind('<Down>', lambda e: lb.focus_set())
        ent.bind('<Escape>', lambda e: top.destroy())
        ttk.Button(btns, text='Add Node', command=do_add).pack(side='left')
        ttk.Button(btns, text='Cancel', command=top.destroy).pack(side='right')
        refresh()
        ent.focus_set()

    def _create_node(self, class_name):
        if not self._apply_edits(True):
            return
        ids = [n['id'] for n in self.graph['nodes']]
        nid = (max(ids) + 1) if ids else 1
        while nid in ids:
            nid += 1
        if nid > 0xFFFFFFFF:
            messagebox.showerror(APP_NAME, 'No free node id.')
            return
        try:
            node = G.make_node_from_catalog(self.catalog, class_name, nid)
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Cannot create node: {}'.format(e))
            return
        self.graph['nodes'].append(node)
        self.graph['node_count'] = len(self.graph['nodes'])
        # place near selected node or at first free column spot
        if self.selected_id is not None and self.selected_id in self.pos:
            sx, sy = self.pos[self.selected_id]
            self.pos[nid] = [sx + NODE_W + 90, sy]
        else:
            self.pos[nid] = [GRID_X + (len(ids) % 4) * (NODE_W + 90),
                             GRID_Y + (len(ids) // 4) * 220]
        self.dirty = True
        self.selected_id = nid
        self.selected_conn = None
        self.pending_pin = None
        self._fill_side()
        self._refresh_search(False)
        self.redraw()
        self._update_title()
        self.center_node(nid)
        if self.app is not None:
            self.app.set_status('Added node #{} ({})'.format(nid, class_name))

    # ------------------------------------------------------------ compile
    def validate_click(self):
        if not self._apply_edits(True) or self.graph is None:
            return
        problems = G.validate_graph(self.graph)
        if problems:
            messagebox.showerror(APP_NAME, 'Graph has problems:\n' + '\n'.join(problems[:12]))
        else:
            messagebox.showinfo(APP_NAME, 'Graph is valid: {} nodes, {} connections.'.format(
                len(self.graph['nodes']),
                sum(len(x['connections']) for x in self.graph['nodes'])))

    def compile_bytes(self):
        if self.graph is None:
            return None
        if not self._apply_edits(True):
            return None
        problems = G.validate_graph(self.graph)
        if problems:
            messagebox.showerror(APP_NAME, 'Cannot compile graph:\n' + '\n'.join(problems[:12]))
            return None
        try:
            return G.serialize(self.graph)
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Compile failed:\n{}'.format(e))
            return None

    def compile_save(self):
        blob = self.compile_bytes()
        if blob is None:
            return
        base = os.path.basename(self.path or 'graph.graphc')
        out = filedialog.asksaveasfilename(initialfile=base, defaultextension='.graphc',
                                           filetypes=[('GraphLib graph', '*.graphc'), ('All files', '*.*')])
        if not out:
            return
        try:
            with open(out, 'wb') as f:
                f.write(blob)
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Save failed: {}'.format(e))
            return
        # verify the written bytes parse back
        try:
            with open(out, 'rb') as f:
                g2 = G.parse_binary(f.read())
            msg = 'saved {} nodes, {} connections'.format(len(g2['nodes']), g2['connection_count'])
        except Exception as e:
            msg = 'saved (re-read failed: {})'.format(e)
        if self.app is not None:
            self.app.set_status('Compiled graph -> {} ({}, {} bytes)'.format(out, msg, len(blob)))
        messagebox.showinfo(APP_NAME, 'Compiled graph saved:\n{}\n\n{} ({} bytes).'.format(out, msg, len(blob)))

    def compile_overwrite(self):
        if self.graph is None or not self.path:
            return
        if not messagebox.askyesno(APP_NAME, 'Compile graph edits into {}?\nA .bak copy will be made.'.format(
                os.path.basename(self.path)), parent=self):
            return
        blob = self.compile_bytes()
        if blob is None:
            return
        try:
            bak = self.path + '.bak'
            if not os.path.exists(bak):
                with open(self.path, 'rb') as fi, open(bak, 'wb') as fo:
                    fo.write(fi.read())
            with open(self.path, 'wb') as f:
                f.write(blob)
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Write failed: {}'.format(e))
            return
        self.dirty = False
        # keep model in sync with the written bytes
        try:
            with open(self.path, 'rb') as f:
                saved = G.parse_binary(f.read())
            self.graph = saved
            self.selected_id = None
            self.selected_conn = None
            self.pending_pin = None
            self._fill_side()
            self.redraw()
        except Exception:
            pass
        self._update_title()
        if self.app is not None:
            self.app.set_status('Compiled graph into {} ({} bytes, backup at .bak)'.format(self.path, len(blob)))


class GraphcPanel(ttk.Frame):
    """Top-level .graphc view: node graph editor + readable/ADF text views."""

    VIEWS = ('Node graph editor', 'Readable graph', 'Exact editable ADF data')

    def __init__(self, master, app, path, rel, deca):
        super().__init__(master)
        self.app = app
        self.path = path
        self.rel = rel
        self.deca = deca
        self.current_view = self.VIEWS[0]
        self.legacy = None
        self.legacy_holder = None
        self.notes = None

        bar = ttk.Frame(self)
        bar.pack(side='top', fill='x', padx=6, pady=(6, 4))
        ttk.Label(bar, text='View:').pack(side='left')
        self.view_box = ttk.Combobox(bar, state='readonly', width=26, values=list(self.VIEWS))
        self.view_box.current(0)
        self.view_box.bind('<<ComboboxSelected>>', self._view_changed)
        self.view_box.pack(side='left', padx=4)
        ttk.Button(bar, text='Compile & Save As...', command=self.compile_save).pack(side='left', padx=2)
        ttk.Button(bar, text='Compile & Overwrite Original', command=self.compile_overwrite).pack(side='left', padx=2)
        ttk.Button(bar, text='Open raw in hex',
                   command=lambda: self.app.open_hex_window(self.path)).pack(side='left', padx=2)
        self.note = ttk.Label(bar, text='Node graph editor: edit nodes, values and connections, then compile.')
        self.note.pack(side='left', padx=8)

        self.holder = ttk.Frame(self)
        self.holder.pack(fill='both', expand=True, padx=6, pady=(0, 6))
        self.editor = NodeGraphEditor(self.holder, self, path)
        self.editor.pack(fill='both', expand=True)
        # hidden notes widget used for AI context in editor mode
        self.notes = tk.Text(self, height=1, width=1)
        self.notes.insert('1.0', 'Node graph editor active. Graph: {}'.format(rel))

    # ------------------------------------------------------------ view switch
    def _ensure_legacy(self):
        if self.legacy is not None:
            return
        rel = self.rel
        views = [
            {'name': 'Readable graph',
             'loader': lambda r=rel: gz_scripts.decode_graph(self.deca.dump(r, 'adf'), r),
             'note': 'Readable script graph (nodes, values, connections). Read-only listing; '
                     'use Node graph editor to change structure, or Exact editable ADF data to patch text.',
             'compiler': None},
            {'name': 'Exact editable ADF data',
             'loader': lambda r=rel: self.deca.dump(r, 'adf'),
             'note': 'Exact GraphLib ADF replica. Edit existing values in place (same-length strings), then Compile.',
             'compiler': lambda text, r=rel: self.deca.compile_adf(r, text)},
        ]
        self.legacy_holder = ttk.Frame(self.holder)
        self.legacy = ReadablePanel(self.legacy_holder, self.app, self.path, views[0]['loader'], views=views)
        self.legacy.pack(fill='both', expand=True)

    def _view_changed(self, _e=None):
        name = self.VIEWS[self.view_box.current()]
        if name == self.current_view:
            return
        if self.current_view == 'Node graph editor':
            if not self.editor._apply_edits(True):
                self.view_box.current(self.VIEWS.index(self.current_view))
                return
        self.current_view = name
        if name == 'Node graph editor':
            if self.legacy_holder is not None:
                self.legacy_holder.pack_forget()
            self.editor.pack(fill='both', expand=True)
            self.note.configure(text='Node graph editor: edit nodes, values and connections, then compile.')
        else:
            self._ensure_legacy()
            self.editor.pack_forget()
            self.legacy_holder.pack(fill='both', expand=True)
            idx = 0 if name == 'Readable graph' else 1
            if self.legacy.views and self.legacy.view_box.current() != idx:
                self.legacy.view_box.current(idx)
                self.legacy._view_changed()
            self.note.configure(text='{} view.'.format(name))

    @property
    def text(self):
        """Text widget for the AI panel context and legacy apply-to-editor."""
        if self.current_view != 'Node graph editor' and self.legacy is not None:
            return self.legacy.text
        return self.notes

    def compile_save(self):
        if self.current_view == 'Node graph editor':
            self.editor.compile_save()
        elif self.legacy is not None:
            self.legacy.compile_save()

    def compile_overwrite(self):
        if self.current_view == 'Node graph editor':
            self.editor.compile_overwrite()
        elif self.legacy is not None:
            self.legacy.compile_overwrite()


# imported lazily to avoid a circular import at module load
def _readable_panel_cls():
    import gz_asset_studio
    return gz_asset_studio.ReadablePanel


class _ReadablePanelProxy:
    def __call__(self, *a, **k):
        return _readable_panel_cls()(*a, **k)


ReadablePanel = _ReadablePanelProxy()
