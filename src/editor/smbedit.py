#!/usr/bin/env python3
"""SMB level editor for Super Mario Bros. (JU) (PRG0) and the two-way scrolling hack.

  python3 smbedit.py [rom.nes]

Needs Python 3 with Tk (python3-tk on Debian/Ubuntu; included with the
python.org installers on Windows). Levels are drawn by running the game's own
level code from the ROM you open, so what you see is what the game draws.

Mouse: click an object or enemy to select it, drag to move it.
Keys:  arrows move the selection, + and - change its size, Delete removes it,
       Ctrl+Z undoes, Ctrl+S saves, B adds a block object, E adds an enemy.
"""
import json, os, subprocess, sys, tempfile
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smbrom import (Rom, RomError, Renderer, Level, AreaObject, Enemy, SMALL, LARGE, ROW12,
                    ROW13, ROW15, ENEMY_NAMES, SHORT, TYPE_NAMES, AREA_OFFSETS, WORLD_OFFSETS)

SCALE = 2
CELL = 16 * SCALE
ROWS = 13                     # playfield rows the game draws
BAND = 4                      # rows under it for the special objects (rows 12-15)
CONFIG = os.path.join(os.path.expanduser('~'), '.smbedit.json')

# every object kind the panel offers: (label, kind, num)
OBJECT_CHOICES = ([('Block: ' + n, 'small', i) for i, n in enumerate(SMALL)] +
                  [('Big: ' + n, 'large', i) for i, n in enumerate(LARGE)] +
                  [('Ground: ' + n, 'row12', i) for i, n in enumerate(ROW12)] +
                  [('Structure: ' + n, 'row15', i) for i, n in enumerate(ROW15)] +
                  [('Special: ' + n, 'row13', i) for i, n in enumerate(ROW13)] +
                  [('Change scenery/terrain', 'attr', 0)])
ENEMY_CHOICES = [('%02X %s' % (k, v), k) for k, v in sorted(ENEMY_NAMES.items())]

TIMER = ['None', '400', '300', '200']
START = ['0: top of the screen', '1: high', '2: on the ground (usual)', '3: middle',
         '4', '5', '6', '7']
BACKGROUND = ['0: none', '1', '2', '3', '4: night sky', '5: snow', '6: night snow', '7: grey sky']
STYLE = ['Trees', 'Mushrooms', 'Cannons', 'Clouds']
SCENERY = ['None', 'Clouds', 'Hills', 'Fences/trees']


class Editor:
    def __init__(self, root, path=None):
        self.root = root
        self.rom = None
        self.path = None
        self.levels = {}          # area pointer -> Level being edited
        self.changed = set()
        self.undo = {}            # area pointer -> [Level]
        self.ptr = None
        self.sel = None           # AreaObject or Enemy
        self.drag = None
        self.img = None
        self.cfg = self.load_cfg()
        root.title('SMB level editor')
        self.build()
        if path:
            self.open(path)

    # ------------------------------------------------------------ window
    def build(self):
        r = self.root
        m = tk.Menu(r)
        f = tk.Menu(m, tearoff=0)
        f.add_command(label='Open ROM...', command=self.ask_open, accelerator='Ctrl+O')
        f.add_command(label='Save ROM', command=self.save, accelerator='Ctrl+S')
        f.add_command(label='Save ROM as...', command=self.save_as)
        f.add_separator()
        f.add_command(label='Export this area...', command=self.export)
        f.add_command(label='Import into this area...', command=self.import_)
        f.add_separator()
        f.add_command(label='Play this area in an emulator...', command=self.play)
        f.add_separator()
        f.add_command(label='Quit', command=self.quit)
        m.add_cascade(label='File', menu=f)
        e = tk.Menu(m, tearoff=0)
        e.add_command(label='Undo', command=self.do_undo, accelerator='Ctrl+Z')
        e.add_command(label='Add object', command=self.add_object, accelerator='B')
        e.add_command(label='Add enemy', command=self.add_enemy, accelerator='E')
        e.add_command(label='Add pipe destination', command=self.add_pointer)
        e.add_command(label='Delete', command=self.delete, accelerator='Del')
        e.add_separator()
        e.add_command(label='Revert this area', command=self.revert)
        m.add_cascade(label='Edit', menu=e)
        r.config(menu=m)

        top = ttk.Frame(r)
        top.pack(side=tk.TOP, fill=tk.X)
        ttk.Label(top, text='Area:').pack(side=tk.LEFT, padx=4)
        self.area_box = ttk.Combobox(top, state='readonly', width=52)
        self.area_box.pack(side=tk.LEFT)
        self.area_box.bind('<<ComboboxSelected>>', lambda ev: self.select_area(self.area_box.current()))
        self.show_en = tk.BooleanVar(value=True)
        ttk.Checkbutton(top, text='Enemies', variable=self.show_en, command=self.redraw).pack(side=tk.LEFT, padx=8)
        self.space_lbl = ttk.Label(top, text='')
        self.space_lbl.pack(side=tk.RIGHT, padx=6)

        mid = ttk.Frame(r)
        mid.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        cf = ttk.Frame(mid)
        cf.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.canvas = tk.Canvas(cf, height=(ROWS + BAND) * CELL, bg='#202020', highlightthickness=0)
        hs = ttk.Scrollbar(cf, orient=tk.HORIZONTAL, command=self.canvas.xview)
        self.canvas.configure(xscrollcommand=hs.set)
        self.canvas.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        hs.pack(side=tk.TOP, fill=tk.X)
        self.canvas.bind('<Button-1>', self.click)
        self.canvas.bind('<B1-Motion>', self.motion)
        self.canvas.bind('<ButtonRelease-1>', self.release)
        self.canvas.bind('<Motion>', self.hover)
        self.canvas.bind('<Shift-MouseWheel>', lambda ev: self.canvas.xview_scroll(-ev.delta // 40, 'units'))
        self.canvas.bind('<MouseWheel>', lambda ev: self.canvas.xview_scroll(-ev.delta // 40, 'units'))
        self.canvas.bind('<Button-4>', lambda ev: self.canvas.xview_scroll(-3, 'units'))
        self.canvas.bind('<Button-5>', lambda ev: self.canvas.xview_scroll(3, 'units'))

        side = ttk.Frame(mid, width=300)
        side.pack(side=tk.RIGHT, fill=tk.Y)
        side.pack_propagate(False)
        self.side = side
        # area settings
        hf = ttk.LabelFrame(side, text='Area settings')
        hf.pack(side=tk.TOP, fill=tk.X, padx=4, pady=4)
        self.hvars = {}
        for i, (key, label, values) in enumerate([('timer', 'Time', TIMER), ('start', 'Mario starts', START),
                                                  ('background', 'Background', BACKGROUND),
                                                  ('style', 'Platforms', STYLE), ('scenery', 'Scenery', SCENERY),
                                                  ('terrain', 'Ground pattern', [str(n) for n in range(16)])]):
            ttk.Label(hf, text=label).grid(row=i, column=0, sticky='w', padx=2)
            cb = ttk.Combobox(hf, state='readonly', values=values, width=22)
            cb.grid(row=i, column=1, sticky='we', padx=2, pady=1)
            cb.bind('<<ComboboxSelected>>', lambda ev, k=key: self.set_header(k))
            self.hvars[key] = cb
        # selection
        self.pf = ttk.LabelFrame(side, text='Selected')
        self.pf.pack(side=tk.TOP, fill=tk.X, padx=4, pady=4)
        bf = ttk.Frame(side)
        bf.pack(side=tk.TOP, fill=tk.X, padx=4)
        ttk.Button(bf, text='Add object', command=self.add_object).pack(side=tk.LEFT)
        ttk.Button(bf, text='Add enemy', command=self.add_enemy).pack(side=tk.LEFT, padx=4)
        ttk.Button(bf, text='Delete', command=self.delete).pack(side=tk.LEFT)
        self.prob = tk.Text(side, height=8, wrap='word', relief='flat', bg=r.cget('bg'))
        self.prob.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=4, pady=4)
        self.status = ttk.Label(r, text='Open your Super Mario Bros. (JU) (PRG0) ROM, or the two-way hack built from it.',
                                anchor='w')
        self.status.pack(side=tk.BOTTOM, fill=tk.X)

        for seq, fn in (('<Control-o>', self.ask_open), ('<Control-s>', self.save), ('<Control-z>', self.do_undo),
                        ('<Delete>', self.delete), ('<BackSpace>', self.delete), ('b', self.add_object),
                        ('e', self.add_enemy), ('<Left>', lambda: self.nudge(-1, 0)), ('<Right>', lambda: self.nudge(1, 0)),
                        ('<Up>', lambda: self.nudge(0, -1)), ('<Down>', lambda: self.nudge(0, 1)),
                        ('+', lambda: self.resize(1)), ('=', lambda: self.resize(1)), ('-', lambda: self.resize(-1))):
            r.bind(seq, lambda ev, fn=fn: None if isinstance(ev.widget, (ttk.Entry, tk.Entry, ttk.Spinbox, tk.Spinbox)) else fn())
        r.protocol('WM_DELETE_WINDOW', self.quit)

    # ------------------------------------------------------------ files
    def load_cfg(self):
        try:
            return json.load(open(CONFIG))
        except Exception:
            return {}

    def save_cfg(self):
        try:
            json.dump(self.cfg, open(CONFIG, 'w'), indent=1)
        except Exception:
            pass

    def ask_open(self):
        p = filedialog.askopenfilename(title='Open ROM', filetypes=[('NES ROM', '*.nes'), ('All files', '*')])
        if p:
            self.open(p)

    def open(self, path):
        if self.changed and not messagebox.askyesno('Open ROM', 'Your changes to this ROM are not saved. Open another anyway?'):
            return
        try:
            self.rom = Rom(open(path, 'rb').read())
        except (OSError, RomError) as ex:
            messagebox.showerror('Open ROM', str(ex))
            return
        self.path = path
        self.levels, self.changed, self.undo = {}, set(), {}
        self.renderer = Renderer(self.rom)
        self.areas = self.rom.area_list()
        self.area_box['values'] = [a[3] for a in self.areas]
        self.root.title('SMB level editor - %s (%s)' % (os.path.basename(path), self.rom.kind))
        self.select_area(next((i for i, a in enumerate(self.areas) if a[0] == 0x25), 0))

    def save(self):
        if not self.rom:
            return
        self.save_to(self.path)

    def save_as(self):
        if not self.rom:
            return
        p = filedialog.asksaveasfilename(title='Save ROM as', defaultextension='.nes',
                                         filetypes=[('NES ROM', '*.nes')])
        if p:
            self.save_to(p)
            self.path = p

    def save_to(self, path):
        try:
            self.rom.save_levels({p: self.levels[p] for p in self.changed})
            open(path, 'wb').write(self.rom.data)
        except (OSError, RomError) as ex:
            messagebox.showerror('Save ROM', str(ex))
            return
        self.changed = set()
        # what was saved is now what the ROM holds
        self.levels = {p: self.rom.load_level(p) for p in self.levels}
        self.sel = None
        self.refresh()
        self.say('Saved %s.' % os.path.basename(path))

    def export(self):
        if not self.rom:
            return
        p = filedialog.asksaveasfilename(title='Export area', defaultextension='.json', filetypes=[('Area', '*.json')])
        if not p:
            return
        a, e = self.level.encode()
        json.dump({'smb_area': 1, 'type': self.ptr >> 5 & 3, 'area': a.hex(), 'enemies': e.hex()},
                  open(p, 'w'), indent=1)
        self.say('Exported to %s.' % os.path.basename(p))

    def import_(self):
        if not self.rom:
            return
        p = filedialog.askopenfilename(title='Import area', filetypes=[('Area', '*.json')])
        if not p:
            return
        try:
            d = json.load(open(p))
            lv = Level.decode(bytes.fromhex(d['area']), bytes.fromhex(d['enemies']))
        except Exception as ex:
            messagebox.showerror('Import area', 'That file is not an exported area (%s).' % ex)
            return
        if d.get('type') != (self.ptr >> 5 & 3):
            if not messagebox.askyesno('Import area', 'That area was made for a %s area and this is a %s area. Import anyway?'
                                       % (TYPE_NAMES[d.get('type', 1)], TYPE_NAMES[self.ptr >> 5 & 3])):
                return
        self.push_undo()
        lv.ptr = self.ptr
        self.levels[self.ptr] = lv
        self.changed.add(self.ptr)
        self.sel = None
        self.refresh()

    def play(self):
        """Start the game at this area: a copy of the ROM where 1-1 is this area."""
        if not self.rom:
            return
        emu = self.cfg.get('emulator')
        if not emu or not os.path.exists(emu):
            emu = filedialog.askopenfilename(title='Choose your emulator (for example warpnes)')
            if not emu:
                return
            self.cfg['emulator'] = emu
            self.save_cfg()
        test = Rom(bytes(self.rom.data))
        try:
            test.save_levels({p: self.levels[p] for p in self.changed})
        except RomError as ex:
            messagebox.showerror('Play', str(ex))
            return
        first = test.byte(WORLD_OFFSETS)       # world 1's first level
        test.write(AREA_OFFSETS + first, bytes([self.ptr]))
        out = os.path.join(tempfile.gettempdir(), 'smbedit-play.nes')
        open(out, 'wb').write(test.data)
        try:
            subprocess.Popen([emu, out])
        except OSError as ex:
            messagebox.showerror('Play', 'Could not start %s (%s).' % (emu, ex))
            self.cfg.pop('emulator', None)
            self.save_cfg()
            return
        self.say('Started %s. Press Start: world 1-1 is this area in that copy.' % os.path.basename(emu))

    def quit(self):
        if self.changed and not messagebox.askyesno('Quit', 'Your changes are not saved. Quit anyway?'):
            return
        self.root.destroy()

    # ------------------------------------------------------------ the area
    @property
    def level(self):
        return self.levels[self.ptr]

    def select_area(self, i):
        if i < 0:
            return
        self.area_box.current(i)
        self.ptr = self.areas[i][0]
        if self.ptr not in self.levels:
            self.levels[self.ptr] = self.rom.load_level(self.ptr)
        self.sel = None
        self.refresh()
        self.canvas.xview_moveto(0)

    def push_undo(self):
        self.undo.setdefault(self.ptr, []).append(self.level.copy())
        del self.undo[self.ptr][:-100]

    def do_undo(self):
        st = self.undo.get(self.ptr)
        if not st:
            return
        self.levels[self.ptr] = st.pop()
        self.changed.add(self.ptr)
        self.sel = None
        self.refresh()

    def revert(self):
        if not self.rom:
            return
        self.push_undo()
        self.levels[self.ptr] = self.rom.load_level(self.ptr)
        self.changed.discard(self.ptr)
        self.sel = None
        self.refresh()

    def touched(self):
        self.changed.add(self.ptr)

    def refresh(self):
        """draw the area again (after any change) and update the panels"""
        lv = self.level
        world = 0
        try:
            self.cols = self.renderer.columns(lv, world)
        except RuntimeError as ex:
            self.cols = [bytes(13)] * 32
            self.say('The game\'s level code stopped on this data (%s).' % ex)
        ppm = self.renderer.picture(self.cols, self.ptr >> 5 & 3, lv.get('background'))
        self.img = tk.PhotoImage(data=ppm, format='PPM').zoom(SCALE)
        for k, cb in self.hvars.items():
            cb.current(lv.get(k))
        self.redraw()
        self.show_sel()
        self.show_space()

    def redraw(self):
        c = self.canvas
        c.delete('all')
        w = len(self.cols) * CELL
        c.create_image(0, 0, image=self.img, anchor='nw')
        c.create_rectangle(0, ROWS * CELL, w, (ROWS + BAND) * CELL, fill='#303030', outline='')
        for i, t in enumerate(['holes, bridges, ?-rows', 'specials', 'scenery changes', 'structures']):
            c.create_text(4, (ROWS + i) * CELL + CELL // 2, text=t, anchor='w', fill='#808080',
                          font=('TkDefaultFont', 8))
        for p in range(len(self.cols) // 16 + 1):
            x = p * 16 * CELL
            c.create_line(x, 0, x, (ROWS + BAND) * CELL, fill='#ffffff', dash=(2, 6))
            c.create_text(x + 3, 3, text='page %d' % p, anchor='nw', fill='#ffffff', font=('TkDefaultFont', 8))
        for o in self.level.objects:
            self.draw_object(o)
        if self.show_en.get():
            for e in self.level.enemies:
                self.draw_enemy(e)
        c.configure(scrollregion=(0, 0, w, (ROWS + BAND) * CELL))

    def obj_box(self, o):
        """canvas rectangle of an object's marker"""
        x = o.x * CELL
        if o.kind in ('row12', 'row13', 'attr', 'row15'):
            band = {'row12': 0, 'row13': 1, 'attr': 2, 'row15': 3}[o.kind]
            y = (ROWS + band) * CELL
            w = CELL * (o.size if o.has_size() else 1)
            return x, y, x + w, y + CELL
        y = o.y * CELL
        w = CELL * (o.size if (o.kind == 'large' and o.num in (1, 2, 3, 4)) else 1)
        h = CELL * (o.size if (o.kind == 'large' and o.num in (5, 6)) else 1)
        return x, y, x + w, y + h

    def draw_object(self, o):
        x0, y0, x1, y1 = self.obj_box(o)
        selected = o is self.sel
        col = '#ffff00' if selected else {'small': '#ffffff', 'large': '#40c0ff', 'row12': '#c080ff',
                                          'row13': '#ff4060', 'attr': '#80ff80', 'row15': '#ffc0c0'}[o.kind]
        self.canvas.create_rectangle(x0 + 1, y0 + 1, x1 - 1, y1 - 1, outline=col, width=4 if selected else 2,
                                     dash=() if selected else (4, 2))
        if o.kind in ('row12', 'row13', 'attr', 'row15'):
            self.canvas.create_text(x0 + 3, y0 + CELL // 2, text=o.name(), anchor='w', fill=col,
                                    font=('TkDefaultFont', 8))

    def enemy_box(self, e):
        x = e.x * CELL
        if e.kind == 'pointer':
            y = 0
        else:
            y = max(0, e.y - 2) * CELL + CELL // 4   # enemy rows count from the top of the screen
        return x, y, x + CELL, y + CELL

    def draw_enemy(self, e):
        x0, y0, x1, y1 = self.enemy_box(e)
        selected = e is self.sel
        col = '#ffff00' if selected else ('#00ffff' if e.kind == 'pointer' else '#ff40ff')
        self.canvas.create_oval(x0 + 3, y0 + 3, x1 - 3, y1 - 3, outline=col, width=3 if selected else 2)
        label = 'to %02X' % e.area if e.kind == 'pointer' else SHORT.get(e.num, '%02X' % e.num)
        if e.hard:
            label += '*'
        self.canvas.create_text((x0 + x1) // 2, y0 - 1, text=label, anchor='s', fill=col, font=('TkDefaultFont', 8))

    def show_space(self):
        sp = self.rom.space({p: self.levels[p] for p in self.changed})
        a, e = sp['area'], sp['enemy']
        over = a[0] > a[1] or e[0] > e[1]
        self.space_lbl.config(text='Room: objects %d of %d bytes, enemies %d of %d' % (a[0], a[1], e[0], e[1]),
                              foreground='red' if over else '')
        probs = self.level.problems()
        for c, o in self.renderer.late[:6]:
            probs.append('%s at page %d column %d: the game only starts it at column %d of page %d, '
                         'because more objects are in progress there than it keeps (three).'
                         % (o.name(), o.x >> 4, o.x & 15, c & 15, c >> 4))
        if over:
            probs.insert(0, 'All the levels together are bigger than the space the ROM has for them. '
                            'Remove something before saving.')
        self.prob.delete('1.0', tk.END)
        self.prob.insert('1.0', '\n'.join(probs) if probs else 'No problems found in this area.')

    def say(self, text):
        self.status.config(text=text)

    # ------------------------------------------------------------ selecting and moving
    def item_at(self, cx, cy):
        hits = []
        if self.show_en.get():
            for e in self.level.enemies:
                x0, y0, x1, y1 = self.enemy_box(e)
                if x0 <= cx < x1 and y0 <= cy < y1:
                    hits.append(e)
        for o in self.level.objects:
            x0, y0, x1, y1 = self.obj_box(o)
            if x0 <= cx < x1 and y0 <= cy < y1:
                hits.append(o)
        if not hits:
            return None
        # click again to cycle through things on the same spot
        if self.sel in hits:
            return hits[(hits.index(self.sel) + 1) % len(hits)]
        return hits[0]

    def click(self, ev):
        self.canvas.focus_set()
        cx, cy = self.canvas.canvasx(ev.x), self.canvas.canvasy(ev.y)
        self.sel = self.item_at(cx, cy)
        self.drag = None
        if self.sel is not None:
            self.drag = (cx, cy, self.sel.x, self.sel.y, False)
        self.redraw()
        self.show_sel()

    def motion(self, ev):
        if not self.drag or self.sel is None:
            return
        cx, cy = self.canvas.canvasx(ev.x), self.canvas.canvasy(ev.y)
        x0, y0, ox, oy, moved = self.drag
        nx = max(0, min(32 * 16 - 1, ox + int((cx - x0) // CELL)))
        ny = oy + int((cy - y0) // CELL)
        if isinstance(self.sel, Enemy):
            ny = max(0, min(13, ny)) if self.sel.kind == 'enemy' else self.sel.y
        elif self.sel.kind in ('small', 'large'):
            ny = max(0, min(11, ny))
        else:
            ny = self.sel.y
        if (nx, ny) != (self.sel.x, self.sel.y):
            if not moved:
                self.push_undo()
            self.sel.x, self.sel.y = nx, ny
            self.drag = (x0, y0, ox, oy, True)
            self.redraw()

    def release(self, ev):
        if self.drag and self.drag[4]:
            self.level.place(self.sel)
            self.touched()
            self.refresh()
        self.drag = None

    def hover(self, ev):
        if not self.rom:
            return
        cx, cy = self.canvas.canvasx(ev.x), self.canvas.canvasy(ev.y)
        col, row = int(cx // CELL), int(cy // CELL)
        it = self.item_at(cx, cy) if self.sel is None else None
        text = 'Page %d, column %d, row %d' % (col >> 4, col & 15, row)
        if it is not None:
            text += ':  ' + it.name()
        self.say(text)

    def nudge(self, dx, dy):
        s = self.sel
        if s is None:
            return
        nx = max(0, min(32 * 16 - 1, s.x + dx))
        ny = s.y + dy
        if isinstance(s, Enemy):
            ny = max(0, min(13, ny)) if s.kind == 'enemy' else s.y
        elif s.kind in ('small', 'large'):
            ny = max(0, min(11, ny))
        else:
            ny = s.y
        self.push_undo()
        s.x, s.y = nx, ny
        if dx:
            self.level.place(s)
        self.touched()
        self.refresh()

    def resize(self, d):
        s = self.sel
        if s is None or isinstance(s, Enemy) or not s.has_size():
            return
        top = 8 if (s.kind == 'large' and s.num in (0, 7)) else 16
        n = max(1, min(top, s.size + d))
        if n != s.size:
            self.push_undo()
            s.size = n
            self.touched()
            self.refresh()

    def delete(self):
        s = self.sel
        if s is None:
            return
        self.push_undo()
        (self.level.enemies if isinstance(s, Enemy) else self.level.objects).remove(s)
        self.sel = None
        self.touched()
        self.refresh()

    def view_x(self):
        """column at the middle of the view"""
        a, b = self.canvas.xview()
        return int((a + b) / 2 * len(self.cols))

    def add_object(self):
        if not self.rom:
            return
        self.push_undo()
        o = AreaObject(self.view_x(), 7, 'large', 2, 3)    # three bricks
        self.level.place(o)
        self.sel = o
        self.touched()
        self.refresh()

    def add_enemy(self):
        if not self.rom:
            return
        self.push_undo()
        e = Enemy(self.view_x(), 11, 0x06)                # a goomba
        self.level.place(e)
        self.sel = e
        self.touched()
        self.refresh()

    def add_pointer(self):
        if not self.rom:
            return
        self.push_undo()
        e = Enemy(self.view_x(), 14, 0, kind='pointer', area=self.ptr, world=0, page=0)
        self.level.place(e)
        self.sel = e
        self.touched()
        self.refresh()

    def set_header(self, key):
        v = self.hvars[key].current()
        if v != self.level.get(key):
            self.push_undo()
            self.level.set(key, v)
            self.touched()
            self.refresh()

    # ------------------------------------------------------------ the selection panel
    def show_sel(self):
        for w in self.pf.winfo_children():
            w.destroy()
        s = self.sel
        if s is None:
            ttk.Label(self.pf, text='Click an object or enemy.').pack(anchor='w', padx=4, pady=4)
            return
        g = ttk.Frame(self.pf)
        g.pack(fill=tk.X, padx=2, pady=2)
        row = [0]

        def line(label, widget):
            ttk.Label(g, text=label).grid(row=row[0], column=0, sticky='w')
            widget.grid(row=row[0], column=1, sticky='we', pady=1)
            row[0] += 1

        def spin(lo, hi, value, apply):
            sp = ttk.Spinbox(g, from_=lo, to=hi, width=6)
            sp.set(value)
            def done(ev=None):
                try:
                    v = int(sp.get())
                except ValueError:
                    return
                v = max(lo, min(hi, v))
                self.push_undo()
                apply(v)
                self.touched()
                self.refresh()
            sp.bind('<Return>', done)
            sp.bind('<FocusOut>', done)
            sp.configure(command=done)
            return sp

        def setattr_(name):
            return lambda v: setattr(s, name, v)

        if isinstance(s, Enemy):
            if s.kind == 'pointer':
                labels = [a[3] for a in self.areas]
                cb = ttk.Combobox(g, state='readonly', values=labels, width=26)
                idx = next((i for i, a in enumerate(self.areas) if a[0] == s.area), -1)
                if idx >= 0:
                    cb.current(idx)
                cb.bind('<<ComboboxSelected>>', lambda ev: self.apply(lambda: setattr(s, 'area', self.areas[cb.current()][0])))
                line('Goes to', cb)
                line('In world', spin(1, 8, s.world + 1, lambda v: setattr(s, 'world', v - 1)))
                line('At page', spin(0, 31, s.page, setattr_('page')))
            else:
                cb = ttk.Combobox(g, state='readonly', values=[c[0] for c in ENEMY_CHOICES], width=26)
                cb.current(next(i for i, c in enumerate(ENEMY_CHOICES) if c[1] == s.num))
                cb.bind('<<ComboboxSelected>>', lambda ev: self.apply(lambda: setattr(s, 'num', ENEMY_CHOICES[cb.current()][1])))
                line('Enemy', cb)
                hv = tk.BooleanVar(value=s.hard)
                ttk.Checkbutton(g, text='Only in the second quest', variable=hv,
                                command=lambda: self.apply(lambda: setattr(s, 'hard', hv.get()))).grid(
                                    row=row[0], column=0, columnspan=2, sticky='w')
                row[0] += 1
                line('Row (0-13)', spin(0, 13, s.y, setattr_('y')))
        else:
            cb = ttk.Combobox(g, state='readonly', values=[c[0] for c in OBJECT_CHOICES], width=26)
            cb.current(next((i for i, c in enumerate(OBJECT_CHOICES) if c[1] == s.kind and c[2] == s.num), 0))
            def kind_changed(ev):
                lab, kind, num = OBJECT_CHOICES[cb.current()]
                def f():
                    s.kind, s.num = kind, num
                    s.y = {'row12': 12, 'row13': 13, 'attr': 14, 'row15': 15}.get(kind, min(s.y, 11))
                    if kind == 'attr' and s.raw2 is None:
                        s.raw2 = 0x01
                self.apply(f)
            cb.bind('<<ComboboxSelected>>', kind_changed)
            line('Object', cb)
            if s.kind in ('small', 'large'):
                line('Row (0-11)', spin(0, 11, s.y, setattr_('y')))
            if s.has_size():
                top = 8 if (s.kind == 'large' and s.num in (0, 7)) else 16
                line('Size', spin(1, top, s.size, setattr_('size')))
            if s.kind == 'attr':
                if s.raw2 & 0x40:
                    line('Foreground/background (0-7)', spin(0, 7, s.raw2 & 7,
                                                              lambda v: setattr(s, 'raw2', 0x40 | v)))
                else:
                    line('Ground pattern (0-15)', spin(0, 15, s.raw2 & 15,
                                                       lambda v: setattr(s, 'raw2', (s.raw2 & 0x30) | v)))
                    line('Scenery (0-3)', spin(0, 3, (s.raw2 >> 4) & 3,
                                               lambda v: setattr(s, 'raw2', (s.raw2 & 0x0F) | (v << 4))))
        def setx(v):
            s.x = v
            self.level.place(s)
        line('Page', spin(0, 31, s.x >> 4, lambda v: setx((v << 4) | (s.x & 15))))
        line('Column (0-15)', spin(0, 15, s.x & 15, lambda v: setx((s.x & ~15) | v)))
        g.columnconfigure(1, weight=1)

    def apply(self, fn):
        self.push_undo()
        fn()
        self.touched()
        self.refresh()


def main():
    root = tk.Tk()
    root.geometry('1280x720')
    Editor(root, sys.argv[1] if len(sys.argv) > 1 else None)
    root.mainloop()


if __name__ == '__main__':
    main()
