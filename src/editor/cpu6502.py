"""A small 6502 interpreter (official opcodes, no decimal mode: the NES has none).

Used by the editor to run the game's own level parser from your ROM, so
levels look exactly as the game draws them.
"""

class CPU:
    def __init__(self, read, write):
        self.read = read        # read(addr) -> byte
        self.write = write      # write(addr, byte)
        self.a = self.x = self.y = 0
        self.s = 0xFD
        self.c = self.z = self.i = self.d = self.v = self.n = 0
        self.pc = 0
        self.steps = 0

    # ---------------------------------------------------------------- helpers
    def push(self, v):
        self.write(0x100 | self.s, v & 0xFF)
        self.s = (self.s - 1) & 0xFF

    def pull(self):
        self.s = (self.s + 1) & 0xFF
        return self.read(0x100 | self.s)

    def getp(self):
        return (self.c | self.z << 1 | self.i << 2 | self.d << 3 | 0x30 |
                self.v << 6 | self.n << 7)

    def setp(self, p):
        self.c = p & 1; self.z = p >> 1 & 1; self.i = p >> 2 & 1
        self.d = p >> 3 & 1; self.v = p >> 6 & 1; self.n = p >> 7 & 1

    def call(self, addr, limit=2000000):
        """JSR to addr and run until it returns."""
        self.push(0xFF); self.push(0xFE)      # returns to $FFFF
        self.pc = addr
        n = 0
        while self.pc != 0xFFFF:
            self.step()
            n += 1
            if n > limit:
                raise RuntimeError('6502 code ran too long at $%04X' % self.pc)
        self.steps += n

    # ---------------------------------------------------------------- one instruction
    def step(self):
        rd = self.read
        pc = self.pc
        op = rd(pc)
        m = MODES[op]
        # effective address
        if m == IMP or m == ACC:
            ea = None; self.pc = pc + 1
        elif m == IMM:
            ea = pc + 1; self.pc = pc + 2
        elif m == ZP:
            ea = rd(pc + 1); self.pc = pc + 2
        elif m == ZPX:
            ea = (rd(pc + 1) + self.x) & 0xFF; self.pc = pc + 2
        elif m == ZPY:
            ea = (rd(pc + 1) + self.y) & 0xFF; self.pc = pc + 2
        elif m == ABS:
            ea = rd(pc + 1) | rd(pc + 2) << 8; self.pc = pc + 3
        elif m == ABX:
            ea = ((rd(pc + 1) | rd(pc + 2) << 8) + self.x) & 0xFFFF; self.pc = pc + 3
        elif m == ABY:
            ea = ((rd(pc + 1) | rd(pc + 2) << 8) + self.y) & 0xFFFF; self.pc = pc + 3
        elif m == IZX:
            z = (rd(pc + 1) + self.x) & 0xFF
            ea = rd(z) | rd((z + 1) & 0xFF) << 8; self.pc = pc + 2
        elif m == IZY:
            z = rd(pc + 1)
            ea = ((rd(z) | rd((z + 1) & 0xFF) << 8) + self.y) & 0xFFFF; self.pc = pc + 2
        elif m == IND:
            p = rd(pc + 1) | rd(pc + 2) << 8
            ea = rd(p) | rd((p & 0xFF00) | ((p + 1) & 0xFF)) << 8; self.pc = pc + 3
        else:  # REL
            off = rd(pc + 1)
            ea = (pc + 2 + (off - 256 if off & 0x80 else off)) & 0xFFFF
            self.pc = pc + 2
        OPS[op](self, ea)


IMP, ACC, IMM, ZP, ZPX, ZPY, ABS, ABX, ABY, IZX, IZY, IND, REL = range(13)
MODES = [None] * 256
OPS = [None] * 256

def _bad(cpu, ea):
    raise RuntimeError('unknown opcode $%02X at $%04X' % (cpu.read((cpu.pc - 1) & 0xFFFF), cpu.pc))

def _setzn(cpu, v):
    cpu.z = 1 if v == 0 else 0
    cpu.n = v >> 7

def _adc(cpu, v):
    r = cpu.a + v + cpu.c
    cpu.v = 1 if (~(cpu.a ^ v) & (cpu.a ^ r) & 0x80) else 0
    cpu.c = 1 if r > 0xFF else 0
    cpu.a = r & 0xFF
    _setzn(cpu, cpu.a)

def _cmp(cpu, reg, v):
    r = (reg - v) & 0x1FF
    cpu.c = 1 if reg >= v else 0
    _setzn(cpu, r & 0xFF)

def _branch(flag, want):
    def f(cpu, ea):
        if getattr(cpu, flag) == want:
            cpu.pc = ea
    return f

def _rmw(fn):
    def f(cpu, ea):
        if ea is None:
            cpu.a = fn(cpu, cpu.a)
        else:
            cpu.write(ea, fn(cpu, cpu.read(ea)))
    return f

def _asl(cpu, v):
    cpu.c = v >> 7; v = (v << 1) & 0xFF; _setzn(cpu, v); return v
def _lsr(cpu, v):
    cpu.c = v & 1; v >>= 1; _setzn(cpu, v); return v
def _rol(cpu, v):
    c = cpu.c; cpu.c = v >> 7; v = ((v << 1) | c) & 0xFF; _setzn(cpu, v); return v
def _ror(cpu, v):
    c = cpu.c; cpu.c = v & 1; v = (v >> 1) | (c << 7); _setzn(cpu, v); return v
def _inc(cpu, v):
    v = (v + 1) & 0xFF; _setzn(cpu, v); return v
def _dec(cpu, v):
    v = (v - 1) & 0xFF; _setzn(cpu, v); return v

def _def(name, table):
    fns = {
        'LDA': lambda c, ea: (setattr(c, 'a', c.read(ea)), _setzn(c, c.a)),
        'LDX': lambda c, ea: (setattr(c, 'x', c.read(ea)), _setzn(c, c.x)),
        'LDY': lambda c, ea: (setattr(c, 'y', c.read(ea)), _setzn(c, c.y)),
        'STA': lambda c, ea: c.write(ea, c.a),
        'STX': lambda c, ea: c.write(ea, c.x),
        'STY': lambda c, ea: c.write(ea, c.y),
        'ADC': lambda c, ea: _adc(c, c.read(ea)),
        'SBC': lambda c, ea: _adc(c, c.read(ea) ^ 0xFF),
        'AND': lambda c, ea: (setattr(c, 'a', c.a & c.read(ea)), _setzn(c, c.a)),
        'ORA': lambda c, ea: (setattr(c, 'a', c.a | c.read(ea)), _setzn(c, c.a)),
        'EOR': lambda c, ea: (setattr(c, 'a', c.a ^ c.read(ea)), _setzn(c, c.a)),
        'CMP': lambda c, ea: _cmp(c, c.a, c.read(ea)),
        'CPX': lambda c, ea: _cmp(c, c.x, c.read(ea)),
        'CPY': lambda c, ea: _cmp(c, c.y, c.read(ea)),
        'BIT': lambda c, ea: _bit(c, c.read(ea)),
        'ASL': _rmw(_asl), 'LSR': _rmw(_lsr), 'ROL': _rmw(_rol), 'ROR': _rmw(_ror),
        'INC': _rmw(_inc), 'DEC': _rmw(_dec),
        'INX': lambda c, ea: (setattr(c, 'x', (c.x + 1) & 0xFF), _setzn(c, c.x)),
        'INY': lambda c, ea: (setattr(c, 'y', (c.y + 1) & 0xFF), _setzn(c, c.y)),
        'DEX': lambda c, ea: (setattr(c, 'x', (c.x - 1) & 0xFF), _setzn(c, c.x)),
        'DEY': lambda c, ea: (setattr(c, 'y', (c.y - 1) & 0xFF), _setzn(c, c.y)),
        'TAX': lambda c, ea: (setattr(c, 'x', c.a), _setzn(c, c.x)),
        'TAY': lambda c, ea: (setattr(c, 'y', c.a), _setzn(c, c.y)),
        'TXA': lambda c, ea: (setattr(c, 'a', c.x), _setzn(c, c.a)),
        'TYA': lambda c, ea: (setattr(c, 'a', c.y), _setzn(c, c.a)),
        'TSX': lambda c, ea: (setattr(c, 'x', c.s), _setzn(c, c.x)),
        'TXS': lambda c, ea: setattr(c, 's', c.x),
        'PHA': lambda c, ea: c.push(c.a),
        'PHP': lambda c, ea: c.push(c.getp() | 0x10),
        'PLA': lambda c, ea: (setattr(c, 'a', c.pull()), _setzn(c, c.a)),
        'PLP': lambda c, ea: c.setp(c.pull()),
        'CLC': lambda c, ea: setattr(c, 'c', 0), 'SEC': lambda c, ea: setattr(c, 'c', 1),
        'CLI': lambda c, ea: setattr(c, 'i', 0), 'SEI': lambda c, ea: setattr(c, 'i', 1),
        'CLD': lambda c, ea: setattr(c, 'd', 0), 'SED': lambda c, ea: setattr(c, 'd', 1),
        'CLV': lambda c, ea: setattr(c, 'v', 0),
        'NOP': lambda c, ea: None,
        'JMP': lambda c, ea: setattr(c, 'pc', ea),
        'JSR': _jsr, 'RTS': _rts, 'RTI': _rti, 'BRK': _bad,
        'BPL': _branch('n', 0), 'BMI': _branch('n', 1), 'BVC': _branch('v', 0),
        'BVS': _branch('v', 1), 'BCC': _branch('c', 0), 'BCS': _branch('c', 1),
        'BNE': _branch('z', 0), 'BEQ': _branch('z', 1),
    }
    return fns[name]

def _bit(cpu, v):
    cpu.z = 1 if (cpu.a & v) == 0 else 0
    cpu.n = v >> 7
    cpu.v = (v >> 6) & 1

def _jsr(cpu, ea):
    ret = (cpu.pc - 1) & 0xFFFF
    cpu.push(ret >> 8); cpu.push(ret & 0xFF)
    cpu.pc = ea

def _rts(cpu, ea):
    lo = cpu.pull(); hi = cpu.pull()
    cpu.pc = ((hi << 8) | lo) + 1 & 0xFFFF

def _rti(cpu, ea):
    cpu.setp(cpu.pull())
    lo = cpu.pull(); hi = cpu.pull()
    cpu.pc = (hi << 8) | lo

_TABLE = """
00 BRK IMP 01 ORA IZX 05 ORA ZP 06 ASL ZP 08 PHP IMP 09 ORA IMM 0A ASL ACC 0D ORA ABS 0E ASL ABS
10 BPL REL 11 ORA IZY 15 ORA ZPX 16 ASL ZPX 18 CLC IMP 19 ORA ABY 1D ORA ABX 1E ASL ABX
20 JSR ABS 21 AND IZX 24 BIT ZP 25 AND ZP 26 ROL ZP 28 PLP IMP 29 AND IMM 2A ROL ACC 2C BIT ABS 2D AND ABS 2E ROL ABS
30 BMI REL 31 AND IZY 35 AND ZPX 36 ROL ZPX 38 SEC IMP 39 AND ABY 3D AND ABX 3E ROL ABX
40 RTI IMP 41 EOR IZX 45 EOR ZP 46 LSR ZP 48 PHA IMP 49 EOR IMM 4A LSR ACC 4C JMP ABS 4D EOR ABS 4E LSR ABS
50 BVC REL 51 EOR IZY 55 EOR ZPX 56 LSR ZPX 58 CLI IMP 59 EOR ABY 5D EOR ABX 5E LSR ABX
60 RTS IMP 61 ADC IZX 65 ADC ZP 66 ROR ZP 68 PLA IMP 69 ADC IMM 6A ROR ACC 6C JMP IND 6D ADC ABS 6E ROR ABS
70 BVS REL 71 ADC IZY 75 ADC ZPX 76 ROR ZPX 78 SEI IMP 79 ADC ABY 7D ADC ABX 7E ROR ABX
81 STA IZX 84 STY ZP 85 STA ZP 86 STX ZP 88 DEY IMP 8A TXA IMP 8C STY ABS 8D STA ABS 8E STX ABS
90 BCC REL 91 STA IZY 94 STY ZPX 95 STA ZPX 96 STX ZPY 98 TYA IMP 99 STA ABY 9A TXS IMP 9D STA ABX
A0 LDY IMM A1 LDA IZX A2 LDX IMM A4 LDY ZP A5 LDA ZP A6 LDX ZP A8 TAY IMP A9 LDA IMM AA TAX IMP AC LDY ABS AD LDA ABS AE LDX ABS
B0 BCS REL B1 LDA IZY B4 LDY ZPX B5 LDA ZPX B6 LDX ZPY B8 CLV IMP B9 LDA ABY BA TSX IMP BC LDY ABX BD LDA ABX BE LDX ABY
C0 CPY IMM C1 CMP IZX C4 CPY ZP C5 CMP ZP C6 DEC ZP C8 INY IMP C9 CMP IMM CA DEX IMP CC CPY ABS CD CMP ABS CE DEC ABS
D0 BNE REL D1 CMP IZY D5 CMP ZPX D6 DEC ZPX D8 CLD IMP D9 CMP ABY DD CMP ABX DE DEC ABX
E0 CPX IMM E1 SBC IZX E4 CPX ZP E5 SBC ZP E6 INC ZP E8 INX IMP E9 SBC IMM EA NOP IMP EC CPX ABS ED SBC ABS EE INC ABS
F0 BEQ REL F1 SBC IZY F5 SBC ZPX F6 INC ZPX F8 SED IMP F9 SBC ABY FD SBC ABX FE INC ABX
"""
_modes = {n: i for i, n in enumerate('IMP ACC IMM ZP ZPX ZPY ABS ABX ABY IZX IZY IND REL'.split())}
for i in range(256):
    MODES[i] = IMP
    OPS[i] = _bad
_t = _TABLE.split()
for k in range(0, len(_t), 3):
    o = int(_t[k], 16)
    MODES[o] = _modes[_t[k + 2]]
    OPS[o] = _def(_t[k + 1], None)
# immediate operands are read from the instruction bytes: give IMM an address
