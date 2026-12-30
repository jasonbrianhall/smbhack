#!/usr/bin/env python3
"""Build the two-way scrolling SMB hack from your own ROM.

  python3 tools/build.py "Super Mario Bros. (JU) (PRG0) [!].nes" [out.nes] [--bps patch.bps]

Needs cc65 (ca65 and ld65) on the PATH. The ROM must be the plain JU PRG0
dump with its 16-byte iNES header (CRC32 3337EC46).

The result is an MMC3 cartridge (mapper 4) with 64 KB of PRG:
  bank 0  game $8000-$9FFF      bank 2  new code (hack/twoway.s, runs at $A000)
  bank 1  game $A000-$BFFF      bank 3  the levels (room to grow), 4-5 free
  bank 6  game $C000-$DFFF      bank 7  game $E000-$FFFF
and 8 KB of work RAM at $6000. The game's banks are only changed by the
hooks listed in HOOKS below.
"""
import os, re, subprocess, sys, tempfile, zlib
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import bps

ORIG_CRC = 0x3337EC46

# The levels move to bank 3 (at $A000 while the game reads them), with room
# to grow: area data $A000-$B3FF, enemy data $B400-$BFFF. Their pointer tables
# stay where they are, in bank 0.
AREA_LO, AREA_HI, ENEMY_LO, ENEMY_HI, N_AREAS = 0x9D2C, 0x9D4E, 0x9CE4, 0x9D06, 34
OLD_AREA, OLD_ENEMY = (0xA1AF, 0xAEDB), (0x9D70, 0xA1AF)
NEW_AREA, NEW_ENEMY = 0xA000, 0xB400

def move_levels(prg):
    """(bank 3 with the levels, prg with the pointer tables changed)"""
    bank3 = bytearray(b'\xFF' * 0x2000)
    for (lo, hi), new, (tlo, thi) in (((OLD_AREA), NEW_AREA, (AREA_LO, AREA_HI)),
                                      ((OLD_ENEMY), NEW_ENEMY, (ENEMY_LO, ENEMY_HI))):
        bank3[new - 0xA000:new - 0xA000 + hi - lo] = prg[lo - 0x8000:hi - 0x8000]
        for k in range(N_AREAS):
            a = prg[tlo - 0x8000 + k] | prg[thi - 0x8000 + k] << 8
            assert lo <= a < hi, 'level pointer outside the level data'
            a = a - lo + new
            prg[tlo - 0x8000 + k] = a & 0xFF
            prg[thi - 0x8000 + k] = a >> 8
    return bytes(bank3)

def assemble():
    """Assemble hack/twoway.s: returns (8 KB bank, {label: address})."""
    hack = os.path.join(ROOT, 'hack')
    with tempfile.TemporaryDirectory() as t:
        obj, out, lbl = (os.path.join(t, n) for n in ('tw.o', 'bank2.bin', 'tw.lbl'))
        subprocess.check_call(['ca65', '-g', os.path.join(hack, 'twoway.s'), '-o', obj])
        subprocess.check_call(['ld65', '-C', os.path.join(hack, 'bank2.cfg'), obj, '-o', out, '-Ln', lbl])
        bank = open(out, 'rb').read()
        labels = {}
        for line in open(lbl):
            m = re.match(r'al ([0-9A-F]+) \.(\w+)', line)
            if m:
                labels[m.group(2)] = int(m.group(1), 16)
    assert len(bank) == 0x2000
    return bank, labels

def w(a):
    return bytes([a & 0xff, a >> 8])

def hooks(L):
    """(address, bytes the game has there, new bytes)"""
    return [
        # Start: switch the new bank in and set the cartridge up
        # (replaces: lda #$0f / sta $4015 / lda #$06 / sta $2001 / jsr MoveAllSpritesOffscreen)
        (0x803C, bytes.fromhex('A90F8D1540A9068D012020 2082'.replace(' ', '')),
                 bytes.fromhex('A9078D0080A9028D018020') + w(L['Init'])),
        # InitializeArea: lda #$0b / sta ColumnSets / jsr GetAreaDataAddrs ->
        # the same, with the levels read from bank 3, and start the copy for the new area
        (0x902A, bytes.fromhex('A90B8D1E07 20229C'.replace(' ', '')), b'\x20' + w(L['T_AreaInit']) + b'\xEA' * 5),
        # AreaParserTasks: both AreaParserCore entries -> parse and keep the column
        (0x92D1, bytes.fromhex('FC93'), w(L['T_Core'])),
        (0x92D9, bytes.fromhex('FC93'), w(L['T_Core'])),
        # UpdScrollVar, after its VRAM buffer check -> new column logic
        (0xAF76, bytes.fromhex('AD1F07'), b'\x4C' + w(L['T_Upd'])),
        # ScrollHandler -> camera that also scrolls left
        (0xAF93, bytes.fromhex('ADFF06'), b'\x4C' + w(L['T_Scroll'])),
        # GameMenuRoutine: ldy #0 / lda SavedJoypad1Bits -> also the optional rules
        (0x8245, bytes.fromhex('A000ADFC06'), b'\x20' + w(L['T_Menu']) + b'\xEA' * 2),
        # RunNormalEnemies: lda #0 / sta Enemy_SprAttrib,x -> not for a carried shell
        (0xC8E0, bytes.fromhex('A9009DC503'), b'\x20' + w(L['T_Enemy']) + b'\xEA' * 2),
        # PlayerEnemyCollision: jmp ShellOrBlockDefeat with the star on
        (0xD88F, bytes.fromhex('4C95D7'), b'\x4C' + w(L['T_Star'])),
        # kicking a shell: lda #8 / sta Square1SoundQueue -> or pick it up
        (0xD8D3, bytes.fromhex('A90885FF'), b'\x20' + w(L['T_Kick']) + b'\xEA'),
        # VineObjectHandler: jsr EraseEnemyObject -> remember the vine
        (0xB98D, bytes.fromhex('2098C9'), b'\x20' + w(L['T_Vine'])),
        # ProcessEnemyData: jsr InitEnemyObject -> also note which record it was
        (0xC20E, bytes.fromhex('2026C2'), b'\x20' + w(L['T_Spawn'])),
        # enemy groups: jsr (init) -> also note the record
        (0xC77C, bytes.fromhex('206CC2'), b'\x20' + w(L['T_Group'])),
        # OffscreenBoundsCheck: jsr EraseEnemyObject -> remember it can come back
        (0xD6D2, bytes.fromhex('2098C9'), b'\x20' + w(L['T_TooFar'])),
    ]

def build(rom):
    if zlib.crc32(rom) != ORIG_CRC:
        raise SystemExit('This is not Super Mario Bros. (JU) (PRG0) with a 16-byte header '
                         '(CRC32 %08X, expected %08X).' % (zlib.crc32(rom), ORIG_CRC))
    prg = bytearray(rom[16:16 + 0x8000])
    chr_ = rom[16 + 0x8000:]
    bank, L = assemble()
    for addr, old, new in hooks(L):
        o = addr - 0x8000
        if bytes(prg[o:o + len(old)]) != old:
            raise SystemExit('unexpected bytes at $%04X' % addr)
        assert len(new) == len(old)
        prg[o:o + len(new)] = new
    levels = move_levels(prg)
    free = b'\xFF' * 0x2000
    newprg = prg[0:0x4000] + bank + levels + free * 2 + prg[0x4000:0x8000]
    header = b'NES\x1a' + bytes([4, 1, 0x41, 0x00]) + bytes(8)
    return header + newprg + chr_

def main():
    args = [a for a in sys.argv[1:]]
    patch = None
    labels_out = None
    if '--labels' in args:
        i = args.index('--labels'); labels_out = args[i + 1]; del args[i:i + 2]
    if '--bps' in args:
        i = args.index('--bps'); patch = args[i + 1]; del args[i:i + 2]
    if not args:
        print(__doc__); sys.exit(2)
    rom = open(args[0], 'rb').read()
    out = build(rom)
    if labels_out:
        import json
        json.dump(assemble()[1], open(labels_out, 'w'), indent=0)
    dest = args[1] if len(args) > 1 else 'smb-twoway.nes'
    open(dest, 'wb').write(out)
    print('wrote', dest)
    if patch:
        p = bps.create(rom, out)
        assert bps.apply(p, rom) == out
        open(patch, 'wb').write(p)
        print('wrote', patch, len(p), 'bytes')

if __name__ == '__main__':
    main()
