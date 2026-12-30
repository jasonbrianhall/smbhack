"""Super Mario Bros. (JU) (PRG0) level data: read, decode, encode, draw, write.

Works on your original ROM (NROM, mapper 0) and on the two-way scrolling
hack built from it (MMC3, mapper 4): the levels sit at the same CPU
addresses in both. Everything is read from the ROM you open; nothing of the
game is stored here.
"""
import zlib
from cpu6502 import CPU

# ------------------------------------------------------------ where things are (PRG0)
WORLD_OFFSETS   = 0x9CB4    # WorldAddrOffsets, 8 bytes
AREA_OFFSETS    = 0x9CBC    # AreaAddrOffsets
ENEMY_HOFFSETS  = 0x9CE0    # EnemyAddrHOffsets, 4 bytes (per area type)
ENEMY_LO        = 0x9CE4    # EnemyDataAddrLow, 34 bytes
ENEMY_HI        = 0x9D06
AREA_HOFFSETS   = 0x9D28    # AreaDataHOffsets, 4 bytes
AREA_LO         = 0x9D2C    # AreaDataAddrLow, 34 bytes
AREA_HI         = 0x9D4E
N_AREAS         = 34
GET_AREA_ADDRS  = 0x9C22    # GetAreaDataAddrs
AREA_PARSER     = 0x93FC    # AreaParserCore
INC_COLUMN      = 0x92DB    # IncrementColumnPos
MT_GFX_CODE     = 0x88AE    # RenderAreaGraphics (reads the metatile tables)
AREA_REGION     = (0xA1AF, 0xAEDB)     # all area data, back to back in PRG0
ENEMY_REGION    = (0x9D70, 0xA1AF)     # all enemy data
HACK_AREA_REGION  = (0xA000, 0xB400)   # the two-way hack: bank 3
HACK_ENEMY_REGION = (0xB400, 0xC000)
LOOP_WORLDS     = 0xC06B    # LoopCmdWorldNumber
LOOP_OFFSETS    = 0x9BF8    # AreaDataOfsLoopback
LOOP_ENTRIES    = 11
PALETTES        = {0: 0x8CA4, 1: 0x8CC8, 2: 0x8CEC, 3: 0x8D10}   # VRAM buffers per area type
START_CODE      = 0x8FE4    # InitializeArea (for checks only)

TYPE_NAMES = ['Water', 'Ground', 'Underground', 'Castle']

# what each area object is (see decode_area); size is 'len' (1-16) or None
SMALL = ['?-block (power-up)', '?-block (coin)', 'Hidden coin block', 'Hidden 1-up block',
         'Brick (power-up)', 'Brick (vine)', 'Brick (star)', 'Brick (coins)', 'Brick (1-up)',
         'Sideways pipe', 'Used block', 'Jumpspring']
LARGE = ['Warp pipe', 'Platform (area style)', 'Row of bricks', 'Row of solid blocks',
         'Row of coins', 'Column of bricks', 'Column of solid blocks', 'Pipe']
ROW12 = ['Hole', 'Pulley rope', 'Bridge (high)', 'Bridge (middle)', 'Bridge (low)',
         'Hole with water', '?-block row (high)', '?-block row (low)']
ROW15 = ['Rope (endless)', 'Balance rope', 'Castle', 'Staircase', 'Exit pipe (sideways)',
         'Flag balls']
ROW13 = ['Intro pipe', 'Flagpole', 'Axe', 'Chain', 'Bowser bridge', 'Scroll stop (warp zone)',
         'Scroll stop', 'Scroll stop (2)', 'Flying cheep-cheeps start', 'Bullet bills / cheep-cheeps start',
         'Stop cheep-cheeps / bullet bills', 'Loop command']

ENEMY_NAMES = {
    0x00: 'Green Koopa', 0x01: 'Red Koopa (falls off)', 0x02: 'Buzzy Beetle', 0x03: 'Red Koopa',
    0x04: 'Green Koopa (stays)', 0x05: 'Hammer Bro', 0x06: 'Goomba', 0x07: 'Blooper',
    0x08: 'Bullet Bill', 0x09: '(unused 09)', 0x0A: 'Grey Cheep-cheep', 0x0B: 'Red Cheep-cheep',
    0x0C: 'Podoboo', 0x0D: 'Piranha Plant', 0x0E: 'Green Paratroopa (jumps)', 0x0F: 'Red Paratroopa',
    0x10: 'Green Paratroopa (flies)', 0x11: 'Lakitu', 0x12: 'Spiny', 0x13: '(unused 13)',
    0x14: 'Flying cheep-cheeps', 0x15: 'Bowser flame', 0x16: 'Fireworks',
    0x17: 'Bullet bills / cheep-cheeps', 0x18: 'Stop frenzy', 0x19: '(unused 19)', 0x1A: '(unused 1A)',
    0x1B: 'Firebar (cw)', 0x1C: 'Firebar (fast cw)', 0x1D: 'Firebar (ccw)', 0x1E: 'Firebar (fast ccw)',
    0x1F: 'Long firebar', 0x20: '(unused 20)', 0x21: '(unused 21)', 0x22: '(unused 22)',
    0x23: '(unused 23)', 0x24: 'Balance lift', 0x25: 'Lift (up and down)', 0x26: 'Lift (up)',
    0x27: 'Lift (down)', 0x28: 'Lift (sideways)', 0x29: 'Lift (falls)', 0x2A: 'Lift (right)',
    0x2B: 'Short lift (up)', 0x2C: 'Short lift (down)', 0x2D: 'Bowser', 0x2E: 'Power-up (unused)',
    0x2F: 'Vine', 0x30: 'Flagpole flag', 0x31: 'Star flag', 0x32: 'Jumpspring',
    0x33: 'Bullet Bill cannon', 0x34: 'Warp zone', 0x35: 'Toad / Princess', 0x36: '(unused 36)',
    0x37: '2 Goombas (high)', 0x38: '3 Goombas (high)', 0x39: '2 Goombas (low)', 0x3A: '3 Goombas (low)',
    0x3B: '2 Green Koopas (high)', 0x3C: '3 Green Koopas (high)', 0x3D: '2 Green Koopas (low)',
    0x3E: '3 Green Koopas (low)', 0x3F: '(unused 3F)',
}
SHORT = {0x00: 'Koopa', 0x01: 'Koopa', 0x02: 'Buzzy', 0x03: 'Red Koopa', 0x04: 'Koopa', 0x05: 'Hammer',
         0x06: 'Goomba', 0x07: 'Blooper', 0x0A: 'Cheep', 0x0B: 'Cheep', 0x0C: 'Podoboo', 0x0D: 'Piranha',
         0x0E: 'Paratroopa', 0x0F: 'Paratroopa', 0x10: 'Paratroopa', 0x11: 'Lakitu', 0x2D: 'Bowser'}

# a standard NES palette (2C02), RGB
NES_RGB = [
    (84, 84, 84), (0, 30, 116), (8, 16, 144), (48, 0, 136), (68, 0, 100), (92, 0, 48), (84, 4, 0), (60, 24, 0),
    (32, 42, 0), (8, 58, 0), (0, 64, 0), (0, 60, 0), (0, 50, 60), (0, 0, 0), (0, 0, 0), (0, 0, 0),
    (152, 150, 152), (8, 76, 196), (48, 50, 236), (92, 30, 228), (136, 20, 176), (160, 20, 100), (152, 34, 32), (120, 60, 0),
    (84, 90, 0), (40, 114, 0), (8, 124, 0), (0, 118, 40), (0, 102, 120), (0, 0, 0), (0, 0, 0), (0, 0, 0),
    (236, 238, 236), (76, 154, 236), (120, 124, 236), (176, 98, 236), (228, 84, 236), (236, 88, 180), (236, 106, 100), (212, 136, 32),
    (160, 170, 0), (116, 196, 0), (76, 208, 32), (56, 204, 108), (56, 180, 204), (60, 60, 60), (0, 0, 0), (0, 0, 0),
    (236, 238, 236), (168, 204, 236), (188, 188, 236), (212, 178, 236), (236, 174, 236), (236, 174, 212), (236, 180, 176), (228, 196, 144),
    (204, 210, 120), (180, 222, 120), (168, 226, 144), (152, 226, 180), (160, 214, 228), (160, 162, 160), (0, 0, 0), (0, 0, 0),
]


class RomError(Exception):
    pass


class Rom:
    def __init__(self, data):
        if data[:4] != b'NES\x1a':
            raise RomError('not an iNES ROM')
        self.data = bytearray(data)
        prg = data[4] * 0x4000
        self.mapper = (data[6] >> 4) | (data[7] & 0xF0)
        if self.mapper == 0 and prg == 0x8000:
            self.kind = 'original'
            self.prg_off = {0x8000: 16, 0xA000: 16 + 0x2000, 0xC000: 16 + 0x4000, 0xE000: 16 + 0x6000}
        elif self.mapper == 4 and prg == 0x10000:
            self.kind = 'two-way hack'
            self.prg_off = {0x8000: 16, 0xA000: 16 + 0x2000, 0xC000: 16 + 0xC000, 0xE000: 16 + 0xE000}
        else:
            raise RomError('this is not Super Mario Bros. (JU) (PRG0) or the two-way hack of it')
        self.chr_off = 16 + prg
        # where the level data is: the hack keeps it in bank 3, which the game
        # maps at $A000 while it reads levels
        self.lvl_off = dict(self.prg_off)
        if self.kind == 'two-way hack':
            self.lvl_off[0xA000] = 16 + 0x6000
        # a quick check that this is PRG0: GetAreaDataAddrs as expected
        if self.read(GET_AREA_ADDRS, 3) != bytes.fromhex('AD5007'):
            raise RomError('the level code is not where PRG0 has it (another version of the game?)')

    # CPU address <-> file
    def off(self, addr):
        return self.prg_off[addr & 0xE000] + (addr & 0x1FFF)

    def byte(self, addr):
        return self.data[self.off(addr)]

    def read(self, addr, n):
        return bytes(self.byte(addr + i) for i in range(n))

    def write(self, addr, bs):
        for i, b in enumerate(bs):
            self.data[self.off(addr + i)] = b

    def lbyte(self, addr):
        return self.data[self.lvl_off[addr & 0xE000] + (addr & 0x1FFF)]

    def lread(self, addr, n):
        return bytes(self.lbyte(addr + i) for i in range(n))

    def lwrite(self, addr, bs):
        for i, b in enumerate(bs):
            a = addr + i
            self.data[self.lvl_off[a & 0xE000] + (a & 0x1FFF)] = b

    def chr_byte(self, i):
        return self.data[self.chr_off + i]

    # -------------------------------------------------------- the areas
    def area_types(self):
        h = self.read(AREA_HOFFSETS, 4)
        counts = [(h[i + 1] if i < 3 else N_AREAS) - h[i] for i in range(4)]
        return h, counts

    def area_list(self):
        """[(pointer byte, type, index, label)] for every area the tables hold."""
        h, counts = self.area_types()
        names = self.world_names()
        out = []
        for t in range(4):
            for i in range(counts[t]):
                ptr = (t << 5) | i
                used = names.get(ptr, [])
                label = '%s %d' % (TYPE_NAMES[t], i)
                if used:
                    label += '  (' + ', '.join(used) + ')'
                out.append((ptr, t, i, label))
        return out

    def world_names(self):
        """area pointer -> ['1-1', ...] from the world tables"""
        w = self.read(WORLD_OFFSETS, 8)
        out = {}
        for world in range(8):
            start = w[world]
            end = w[world + 1] if world < 7 else w[world] + 5
            level = 1
            for k in range(start, min(end, start + 6)):
                p = self.byte(AREA_OFFSETS + k) & 0x7F
                # world 1, 2, 4, 7 level 2 has a pipe intro area first
                name = '%d-%d' % (world + 1, level)
                if world in (0, 1, 3, 6) and level == 2 and (p >> 5) == 1 and k == start + 1:
                    name += ' intro'
                    out.setdefault(p, []).append(name)
                    continue
                out.setdefault(p, []).append(name)
                level += 1
        return out

    def area_addr(self, ptr):
        t, i = (ptr >> 5) & 3, ptr & 0x1F
        k = self.byte(AREA_HOFFSETS + t) + i
        return self.byte(AREA_LO + k) | self.byte(AREA_HI + k) << 8, k

    def enemy_addr(self, ptr):
        t, i = (ptr >> 5) & 3, ptr & 0x1F
        k = self.byte(ENEMY_HOFFSETS + t) + i
        return self.byte(ENEMY_LO + k) | self.byte(ENEMY_HI + k) << 8, k

    def raw_area(self, addr):
        out = bytearray(self.lread(addr, 2))
        a = addr + 2
        while True:
            b = self.lbyte(a)
            out.append(b)
            if b == 0xFD:
                return bytes(out)
            out.append(self.lbyte(a + 1))
            a += 2

    def raw_enemies(self, addr):
        out = bytearray()
        a = addr
        while True:
            b = self.lbyte(a)
            out.append(b)
            if b == 0xFF:
                return bytes(out)
            n = 3 if (b & 0x0F) == 0x0E else 2
            out += self.lread(a + 1, n - 1)
            a += n

    def load_level(self, ptr):
        aaddr, _ = self.area_addr(ptr)
        eaddr, _ = self.enemy_addr(ptr)
        lv = Level.decode(self.raw_area(aaddr), self.raw_enemies(eaddr))
        lv.ptr = ptr
        return lv

    # -------------------------------------------------------- saving: pack all levels again
    def blocks(self):
        """All area and enemy data blocks: {kind: [(addr, bytes, [table index...])]}"""
        out = {}
        for kind, lo, hi, raw in (('area', AREA_LO, AREA_HI, self.raw_area),
                                  ('enemy', ENEMY_LO, ENEMY_HI, self.raw_enemies)):
            seen = {}
            for k in range(N_AREAS):
                addr = self.byte(lo + k) | self.byte(hi + k) << 8
                seen.setdefault(addr, []).append(k)
            out[kind] = sorted((a, raw(a), ks) for a, ks in seen.items())
        return out

    def regions(self):
        """The ROM space for level data (where PRG0 keeps it), checked against
        the blocks the tables point at."""
        reg = ({'area': AREA_REGION, 'enemy': ENEMY_REGION} if self.kind == 'original'
               else {'area': HACK_AREA_REGION, 'enemy': HACK_ENEMY_REGION})
        for kind, bl in self.blocks().items():
            lo, hi = reg[kind]
            for a, d, _ in bl:
                if a < lo or a + len(d) > hi:
                    raise RomError('%s data at $%04X is outside the level data space' % (kind, a))
        return reg

    def _old_regions(self):
        reg = {}
        for kind, bl in self.blocks().items():
            start = bl[0][0]
            end = start
            for a, d, _ in bl:
                if a > end:
                    raise RomError('%s data is not one block (gap at $%04X)' % (kind, end))
                end = max(end, a + len(d))     # (an empty list can share the end byte)
            reg[kind] = (start, end)
        return reg

    def loop_fix(self, changed):
        """Castle loops send the parser back to a fixed offset in the area data
        (AreaDataOfsLoopback). Point those at the same objects in the new data."""
        names = self.world_names()
        for y in range(LOOP_ENTRIES):
            world = self.byte(LOOP_WORLDS + y)
            ptr = next((p for p, ns in names.items() if ('%d-4' % (world + 1)) in ns), None)
            if ptr not in changed:
                continue
            lv = changed[ptr]
            old = self.byte(LOOP_OFFSETS + y)
            where = {}
            lv.encode(where)
            new = None
            for o in lv.objects:
                if o.src_pc == old:
                    new = where[('pc', id(o))]
                elif o.src == old:
                    new = where[id(o)]
            if new is None:     # that object is gone: the first one after it
                cands = [o for o in lv.objects if o.src is not None and o.src > old]
                if not cands:
                    continue
                t = min(cands, key=lambda o: o.src)
                new = where.get(('pc', id(t)), where[id(t)])
            self.write(LOOP_OFFSETS + y, bytes([new]))

    def save_levels(self, changed):
        """changed: {ptr: Level}. Repacks every area's data into the same space."""
        self.loop_fix(changed)
        reg = self.regions()
        bl = self.blocks()
        for kind, lo, hi in (('area', AREA_LO, AREA_HI), ('enemy', ENEMY_LO, ENEMY_HI)):
            start, end = reg[kind]
            datas = []          # [bytes, table indexes, shares the end byte before it]
            prev_end = None
            for a, d, ks in bl[kind]:
                datas.append([d, list(ks), prev_end is not None and a < prev_end and len(d) == 1])
                prev_end = a + len(d) if prev_end is None else max(prev_end, a + len(d))
            for ptr, lv in changed.items():
                area, enemies = lv.encode()
                k = (self.area_addr(ptr) if kind == 'area' else self.enemy_addr(ptr))[1]
                new = area if kind == 'area' else enemies
                for item in datas:
                    if k in item[1]:
                        if len(item[1]) > 1:   # shared with another area: split it off
                            item[1].remove(k)
                            datas.append([new, [k], False])
                        else:
                            item[0] = new
                            item[2] = item[2] and len(new) == 1
                        break
            total = sum(len(d) for d, _, share in datas if not share)
            if total > end - start:
                raise RomError('the levels need %d more bytes of %s data than the ROM has room for'
                               % (total - (end - start), kind))
            a = start
            for d, ks, share in datas:
                if share:
                    at = a - 1          # an empty list: the end byte of the one before
                else:
                    at = a
                    self.lwrite(a, d)
                    a += len(d)
                for k in ks:
                    self.write(lo + k, bytes([at & 0xFF]))
                    self.write(hi + k, bytes([at >> 8]))
            self.lwrite(a, b'\xFF' * (end - a))   # free space
        return self.space()

    def space(self, changed=None):
        """{kind: (bytes used, bytes there are)}, with the changed levels"""
        reg = self.regions()
        bl = self.blocks()
        out = {}
        for kind in ('area', 'enemy'):
            start, end = reg[kind]
            sizes = {}
            for a, d, ks in bl[kind]:
                for k in ks:
                    sizes[k] = (a, len(d))
            for ptr, lv in (changed or {}).items():
                k = (self.area_addr(ptr) if kind == 'area' else self.enemy_addr(ptr))[1]
                area, en = lv.encode()
                sizes[k] = (('new', k), len(area if kind == 'area' else en))
            uniq = {}
            for a, n in sizes.values():
                uniq[a] = n
            # (an empty list sharing the end byte of the one before costs nothing)
            ends = {a + n - 1 for a, n in uniq.items() if isinstance(a, int) and n > 1}
            used = sum(n for a, n in uniq.items() if not (n == 1 and a in ends))
            out[kind] = (used, end - start)
        return out

    def checksum(self):
        return zlib.crc32(bytes(self.data))


# ------------------------------------------------------------ one area
class AreaObject:
    """x: absolute column (page * 16 + column), y: row 0-15, kind/num as below.
    kind 'small' (num 0-11), 'large' (num 0-7, size 1-16), 'row12' (num 0-7, size),
    'row15' (num 0-5, size), 'row13' (num 0-11), 'attr' (the raw second byte)."""
    def __init__(self, x, y, kind, num, size=1, raw2=None):
        self.x, self.y, self.kind, self.num, self.size = x, y, kind, num, size
        self.raw2 = raw2        # for 'attr' (row 14) and odd bytes we keep as is
        self.src = None         # offset in the ROM's data it was read from (after the header)
        self.src_pc = None      # offset of the page control just before it, if it had one

    def name(self):
        if self.kind == 'small': return SMALL[self.num]
        if self.kind == 'large': return LARGE[self.num]
        if self.kind == 'row12': return ROW12[self.num]
        if self.kind == 'row15': return ROW15[self.num] if self.num < len(ROW15) else 'Row 15 object %d' % self.num
        if self.kind == 'row13': return ROW13[self.num] if self.num < len(ROW13) else 'Special %d' % self.num
        if self.kind == 'attr': return 'Change scenery/terrain'
        return '?'

    def has_size(self):
        return self.kind in ('large', 'row12', 'row15')

    def second_byte(self):
        if self.kind == 'small':
            return self.num & 0x0F
        if self.kind == 'large':
            n = self.num
            if n == 0:        # warp pipe: pipe with the usage bit
                return 0x70 | 0x08 | ((self.size - 1) & 0x07)
            if n == 7:
                return 0x70 | ((self.size - 1) & 0x07)
            return (n << 4) | ((self.size - 1) & 0x0F)
        if self.kind in ('row12', 'row15'):
            return (self.num << 4) | ((self.size - 1) & 0x0F)
        if self.kind == 'row13':
            return 0x40 | self.num
        return self.raw2 & 0x7F

    def copy(self):
        o = AreaObject(self.x, self.y, self.kind, self.num, self.size, self.raw2)
        o.src, o.src_pc = self.src, self.src_pc
        return o


class Enemy:
    """x: absolute pixel column / 16 (page * 16 + column), y: row 0-13.
    kind 'enemy' (num = id, hard = only in the second quest) or
    'pointer' (pipe destination: area = pointer, world 0-7, page)."""
    def __init__(self, x, y, num, hard=False, kind='enemy', area=0, world=0, page=0):
        self.x, self.y, self.num, self.hard = x, y, num, hard
        self.kind, self.area, self.world, self.page = kind, area, world, page
        self.skip = None        # (first byte, page bit) of the ROM's page skip before it

    def name(self):
        if self.kind == 'pointer':
            return 'Pipe/vine goes to area %02X (world %d, page %d)' % (self.area, self.world + 1, self.page)
        return ENEMY_NAMES.get(self.num, 'Enemy %02X' % self.num) + (' [2nd quest]' if self.hard else '')

    def copy(self):
        e = Enemy(self.x, self.y, self.num, self.hard, self.kind, self.area, self.world, self.page)
        e.skip = self.skip
        return e


class Level:
    def __init__(self):
        self.header = bytearray(2)
        self.objects = []
        self.enemies = []
        self.ptr = None

    # header fields
    FIELDS = {
        'timer':      (0, 6, 3),    # byte, shift, mask
        'start':      (0, 3, 7),
        'background': (0, 0, 7),
        'style':      (1, 6, 3),
        'scenery':    (1, 4, 3),
        'terrain':    (1, 0, 15),
    }

    def get(self, f):
        b, sh, m = self.FIELDS[f]
        return (self.header[b] >> sh) & m

    def set(self, f, v):
        b, sh, m = self.FIELDS[f]
        self.header[b] = (self.header[b] & ~(m << sh) & 0xFF) | ((v & m) << sh)

    @staticmethod
    def decode(area, enemies):
        lv = Level()
        lv.header = bytearray(area[:2])
        page = 0
        i = 2
        pc = None
        while area[i] != 0xFD:
            b0, b1 = area[i], area[i + 1]
            src = i - 2
            i += 2
            if b1 & 0x80:
                page += 1
            col, row = b0 >> 4, b0 & 0x0F
            if row == 0x0D and not (b1 & 0x40):     # page control
                page = b1 & 0x1F
                pc = src
                continue
            x = page * 16 + col
            if row == 0x0E:
                lv.objects.append(AreaObject(x, row, 'attr', 0, raw2=b1))
                lv.objects[-1].src = src
                lv.objects[-1].src_pc, pc = pc, None
            elif row == 0x0D:
                lv.objects.append(AreaObject(x, row, 'row13', b1 & 0x3F))
                lv.objects[-1].src = src
                lv.objects[-1].src_pc, pc = pc, None
            elif row == 0x0C:
                lv.objects.append(AreaObject(x, row, 'row12', (b1 >> 4) & 7, (b1 & 0x0F) + 1))
                lv.objects[-1].src = src
                lv.objects[-1].src_pc, pc = pc, None
            elif row == 0x0F:
                lv.objects.append(AreaObject(x, row, 'row15', (b1 >> 4) & 7, (b1 & 0x0F) + 1))
                lv.objects[-1].src = src
                lv.objects[-1].src_pc, pc = pc, None
            elif (b1 & 0x70) == 0:
                lv.objects.append(AreaObject(x, row, 'small', b1 & 0x0F))
                lv.objects[-1].src = src
                lv.objects[-1].src_pc, pc = pc, None
            elif (b1 & 0x70) == 0x70:
                warp = bool(b1 & 0x08)
                lv.objects.append(AreaObject(x, row, 'large', 0 if warp else 7, (b1 & 0x07) + 1))
                lv.objects[-1].src = src
                lv.objects[-1].src_pc, pc = pc, None
            else:
                lv.objects.append(AreaObject(x, row, 'large', (b1 >> 4) & 7, (b1 & 0x0F) + 1))
                lv.objects[-1].src = src
                lv.objects[-1].src_pc, pc = pc, None
        page = 0
        i = 0
        skip_flag = False
        while enemies[i] != 0xFF:
            b0, b1 = enemies[i], enemies[i + 1]
            col, row = b0 >> 4, b0 & 0x0F
            if (b1 & 0x80) and not skip_flag:
                page += 1
            if row == 0x0F:                     # page skip
                page = b1 & 0x3F
                skip_flag = True
                skip_byte0 = b0
                skip_hi = b1 & 0xC0
                i += 2
                continue
            x = page * 16 + col
            was_skip = skip_flag
            skip_flag = False
            if row == 0x0E:
                b2 = enemies[i + 2]
                lv.enemies.append(Enemy(x, row, 0, kind='pointer', area=b1 & 0x7F,
                                        world=b2 >> 5, page=b2 & 0x1F))
                i += 3
            else:
                lv.enemies.append(Enemy(x, row, b1 & 0x3F, hard=bool(b1 & 0x40)))
                i += 2
            if was_skip:        # keep the ROM's page skip (and its spare bits) when saving
                lv.enemies[-1].skip = (skip_byte0, b1 & 0x80, skip_hi)
        return lv

    # the game reads both lists in order; the ROM's own order is kept (a few
    # levels rely on it), and place() puts a moved or new item where it belongs
    def sorted_objects(self):
        return self.objects

    def sorted_enemies(self):
        return self.enemies

    def place(self, item):
        lst = self.enemies if isinstance(item, Enemy) else self.objects
        if item in lst:
            lst.remove(item)
        i = 0
        while i < len(lst) and lst[i].x <= item.x:
            i += 1
        lst.insert(i, item)

    def encode(self, where=None):
        """(area bytes, enemy bytes). where: dict filled with object -> offset after the header"""
        out = bytearray(self.header)
        page = 0
        for o in self.sorted_objects():
            p, col = o.x >> 4, o.x & 15
            flag = 0
            if o.src_pc is not None or (p != page and p != page + 1):
                # page control: kept where the ROM had one (castle loops go
                # back to them), and for jumps of more than one page
                if where is not None:
                    where[('pc', id(o))] = len(out) - 2
                out += bytes([0x0D, p & 0x1F])
            elif p == page + 1:
                flag = 0x80
            page = p
            if where is not None:
                where[id(o)] = len(out) - 2
            out += bytes([(col << 4) | (o.y & 0x0F), flag | o.second_byte()])
        out.append(0xFD)
        en = bytearray()
        page = 0
        for e in self.sorted_enemies():
            p, col = e.x >> 4, e.x & 15
            flag = 0
            if e.skip is not None or (p != page and p != page + 1):
                b0, keep, hi = e.skip if e.skip is not None else (0x0F, 0, 0)
                en += bytes([b0 | 0x0F, hi | (p & 0x3F)])  # page skip
                flag = keep                             # (the game ignores it here)
            elif p == page + 1:
                flag = 0x80
            page = p
            if e.kind == 'pointer':
                en += bytes([(col << 4) | 0x0E, flag | (e.area & 0x7F), (e.world << 5) | (e.page & 0x1F)])
            else:
                en += bytes([(col << 4) | (e.y & 0x0F), flag | (0x40 if e.hard else 0) | (e.num & 0x3F)])
        en.append(0xFF)
        return bytes(out), bytes(en)

    def copy(self):
        lv = Level()
        lv.header = bytearray(self.header)
        lv.objects = [o.copy() for o in self.objects]
        lv.enemies = [e.copy() for e in self.enemies]
        lv.ptr = self.ptr
        return lv

    def problems(self):
        """Things the game can't do, as text."""
        out = []
        cols = {}
        for o in self.objects:
            cols.setdefault(o.x, []).append(o)
        for x, os_ in cols.items():
            if len(os_) > 3:
                out.append('Page %d column %d starts %d objects; the game starts at most 3 in a column.'
                           % (x >> 4, x & 15, len(os_)))
        if self.objects and max(o.x for o in self.objects) >> 4 > 31:
            out.append('Objects past page 31 are not possible.')
        return out


# ------------------------------------------------------------ drawing with the game's own parser
class Renderer:
    SCRATCH = 0x6000        # edited area data goes here for the parser

    def __init__(self, rom):
        self.rom = rom
        self.ram = bytearray(0x800)
        self.wram = bytearray(0x2000)
        self.cpu = CPU(self._read, self._write)
        # PRG as the CPU sees it (game banks)
        self.prg = bytearray(0x8000)
        for base in (0x8000, 0xA000, 0xC000, 0xE000):
            o = rom.prg_off[base]
            self.prg[base - 0x8000:base - 0x6000] = rom.data[o:o + 0x2000]
        self._tiles = {}
        self._mt = {}

    def _read(self, a):
        if a < 0x2000: return self.ram[a & 0x7FF]
        if a >= 0x8000: return self.prg[a - 0x8000]
        if 0x6000 <= a < 0x8000: return self.wram[a - 0x6000]
        return 0

    def _write(self, a, v):
        if a < 0x2000: self.ram[a & 0x7FF] = v
        elif 0x6000 <= a < 0x8000: self.wram[a - 0x6000] = v

    def columns(self, level, world=0, maxpages=33):
        """metatile numbers, [column][row 0-12], as the game would draw them.
        Also sets self.late: objects the game starts in a later column than
        placed (it keeps at most three objects in progress)."""
        where = {}
        area, _ = level.encode(where)
        byoff = sorted((off, o) for o in level.objects for off in [where.get(id(o))] if off is not None)
        self.late = []
        self.ram[:] = bytes(0x800)
        self.wram[:len(area)] = area
        self.ram[0x0750] = level.ptr if level.ptr is not None else 0x20
        self.ram[0x075F] = world
        self.cpu.s = 0xFD
        self.cpu.call(GET_AREA_ADDRS)
        # the parser reads our copy of the area (past its 2-byte header)
        a = self.SCRATCH + 2
        self.ram[0xE7], self.ram[0xE8] = a & 0xFF, a >> 8
        # header fields as GetAreaDataAddrs set them, but from the edited header
        h0, h1 = area[0], area[1]
        fg = h0 & 7
        self.ram[0x0741] = fg if fg < 4 else 0
        self.ram[0x0744] = fg if fg >= 4 else 0
        self.ram[0x0727] = h1 & 0x0F
        self.ram[0x0742] = (h1 >> 4) & 3
        st = h1 >> 6
        self.ram[0x0733] = 0 if st == 3 else st
        self.ram[0x0743] = 3 if st == 3 else 0
        self.ram[0x0730] = self.ram[0x0731] = self.ram[0x0732] = 0xFF
        cols = []
        last = max([o.x + (o.size if o.has_size() else 1) for o in level.objects] + [16])
        n = min(maxpages * 16, ((last >> 4) + 2) * 16)
        late = set()
        for c in range(n):
            self.cpu.call(AREA_PARSER)
            cols.append(bytes(self.ram[0x06A1:0x06AE]))
            done = self.ram[0x072C]          # AreaDataOffset: objects before it are started
            for off, o in byoff:
                if off >= done and o.x <= c and id(o) not in late and o.kind != 'attr':
                    late.add(id(o))
                    self.late.append((c, o))
            self.cpu.call(INC_COLUMN)
        return cols

    # ---------------------------------------------------- pictures
    def palette(self, area_type, background=0):
        buf = self.rom.read(PALETTES[area_type], 3 + 32)
        pal = list(buf[3:3 + 16])
        # the sky: by area type, or by the header's background setting (4-7)
        pal[0] = [0x0F, 0x22, 0x0F, 0x0F][background - 4] if background >= 4 else [0x22, 0x22, 0x0F, 0x0F][area_type]
        return pal

    def tile_rows(self, t, pal4):
        """8x8 tile t of the background pattern table, as 8 rows of RGB bytes"""
        key = (t, tuple(pal4))
        if key in self._tiles:
            return self._tiles[key]
        base = 0x1000 + t * 16
        rows = []
        for y in range(8):
            lo, hi = self.rom.chr_byte(base + y), self.rom.chr_byte(base + y + 8)
            row = bytearray()
            for x in range(8):
                c = ((lo >> (7 - x)) & 1) | (((hi >> (7 - x)) & 1) << 1)
                row += bytes(NES_RGB[pal4[c] & 0x3F])
            rows.append(bytes(row))
        self._tiles[key] = rows
        return rows

    def metatile_rows(self, mt, pal):
        """16 rows of 48 RGB bytes for metatile mt"""
        key = (mt, tuple(pal))
        if key in self._mt:
            return self._mt[key]
        # RenderAreaGraphics: tables of pointers per palette (2 MSB)
        code = self.rom.read(MT_GFX_CODE, 0x40)
        i = code.find(b'\xB9')          # lda MetatileGraphics_Low,y
        lo_tab = code[i + 1] | code[i + 2] << 8
        j = code.find(b'\xB9', i + 3)   # lda MetatileGraphics_High,y
        hi_tab = code[j + 1] | code[j + 2] << 8
        p = mt >> 6
        ptr = self.rom.byte(lo_tab + p) | self.rom.byte(hi_tab + p) << 8
        tiles = self.rom.read(ptr + (mt & 0x3F) * 4, 4)   # TL, BL, TR, BR
        pal4 = [pal[0]] + list(pal[p * 4 + 1:p * 4 + 4])
        tl, bl, tr, br = (self.tile_rows(t, pal4) for t in tiles)
        rows = [tl[y] + tr[y] for y in range(8)] + [bl[y] + br[y] for y in range(8)]
        self._mt[key] = rows
        return rows

    def picture(self, cols, area_type, background=0):
        """PPM bytes of the level (13 rows of metatiles, the playfield)"""
        pal = self.palette(area_type, background)
        w = len(cols) * 16
        lines = []
        for r in range(13):
            band = [self.metatile_rows(c[r], pal) for c in cols]
            for y in range(16):
                lines.append(b''.join(m[y] for m in band))
        return b'P6 %d %d 255\n' % (w, 13 * 16) + b''.join(lines)
