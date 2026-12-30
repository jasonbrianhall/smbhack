# Run the hack with a movement pattern, dump state each frame, and check that
# every column drawn again from the copy matches how it looked when first drawn.
import json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(__file__))
from mkbot import start, hop
ROM, LBL = sys.argv[1], json.load(open(sys.argv[2]))
pattern = sys.argv[3] if len(sys.argv) > 3 else "R700,L700,R900"
extra = sys.argv[4] if len(sys.argv) > 4 else ""
lines = ["run 60"] + [l for l in extra.split(';') if l] + ["run 2 S", "run 170"]
n = 0
FLOAT = os.environ.get('FLOAT', '')
os.makedirs('/tmp/nt', exist_ok=True)
for part in pattern.split(','):
    d, k = part[0], int(part[1:])
    for i in range(k):
        b = d + 'B' + ('A' if (i % 32) < 26 else '')
        fl = ["poke 00CE %s" % FLOAT, "poke 009F 00", "poke 00B5 01", "poke 0716 01"] if FLOAT else []
        lines += ["poke 079F 30"] + fl + ["run 1 " + (d + 'B' if FLOAT else b), "dump /tmp/nt/%05d" % n]
        n += 1
lines.append("shot /tmp/nt/end.ppm")
open('/tmp/nt/script', 'w').write('\n'.join(lines) + '\n')
subprocess.run([os.environ.get('NESRUN', './nesrun'), ROM, '/tmp/nt/script'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
W = lambda name: LBL[name] - 0x6000 + 0x1000   # offset in dump of a work RAM label
first = {}
present = set()
restarts = 0; lastlife = None; lastfp = 0
stuck = 0; lastfc = -1
bad = 0; checked = 0; prev_idle = False
for i in range(n):
    d = open('/tmp/nt/%05d' % i, 'rb').read()
    nt, ram = d[:0x800], d[0x800:0x1000]
    idle = ram[0x71F] == 0 and d[W('MapStep')] == 0
    fp = d[W('Fpair')]
    if i and fp < lastfp - 1:      # castle loop: the parser went back
        first.clear(); present = set(); restarts += 1
    lastfp = fp
    life = (ram[0x75A], ram[0x75F], ram[0x75C], ram[0x760], ram[0x770])
    if life != lastlife:
        first.clear(); present = set(); restarts += 1
    lastlife = life
    if idle and prev_idle:
        lo, hi = d[W('WinLo')], d[W('WinHi')]
        now = set()
        for s in range(32):
            pg, col = d[W('SlotPage') + s], d[W('SlotCol') + s]
            if pg == 0xFF: continue
            pair = pg * 8 + col // 2
            if not (lo <= pair < hi): continue
            base = 0 if s < 16 else 0x400
            tc = (s & 15) * 2
            sig = []
            for row in range(4, 30):
                sig += [nt[base + row * 32 + tc], nt[base + row * 32 + tc + 1]]
            for row in range(4, 30, 2):
                a = nt[base + 0x3C0 + (row // 4) * 8 + tc // 4]
                sh = ((row % 4) // 2) * 4 + ((tc % 4) // 2) * 2
                sig.append((a >> sh) & 3)
            key = pg * 16 + col
            now.add(key)
            if key not in first or key in present:
                first[key] = (i, sig)
            else:
                checked += 1
                if first[key][1] != sig:
                    bad += 1
                    if bad <= 12:
                        diff = [r for r in range(26) if first[key][1][2*r:2*r+2] != sig[2*r:2*r+2]]
                        print('frame %d: page %d col %d differs from frame %d (tile rows %s, attr %s)' % (
                            i, pg, col, first[key][0], [r + 4 for r in diff], first[key][1][52:] != sig[52:]))
                first[key] = (i, sig)
        present = now
    prev_idle = idle
    fc = ram[0x09]
    if i and fc == lastfc:
        stuck += 1
    lastfc = fc
print('frame counter stood still in %d frames; area (re)starts %d' % (stuck, restarts))
print('frames %d, columns seen %d, columns drawn again %d, mismatches %d' % (n, len(first), checked, bad))
