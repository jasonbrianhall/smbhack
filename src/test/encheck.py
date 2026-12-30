# Enemy bookkeeping over a float run: report record state changes and slots.
import json, os, sys
L = json.load(open(os.environ.get('LABELS', 'labels.json')))
W = lambda n: L[n] - 0x6000 + 0x1000
RS = 0x6200 - 0x6000 + 0x1000
n = len([f for f in os.listdir('/tmp/nt') if f.isdigit()])
prev = None; events = []
for i in range(n):
    d = open('/tmp/nt/%05d' % i, 'rb').read(); ram = d[0x800:0x1000]
    st = d[RS:RS + 256]
    if prev is not None:
        for r in range(256):
            if st[r] != prev[r]:
                events.append((i, r, prev[r], st[r], ram[0x71A], ram[0x71C]))
    prev = st
names = {0: 'none', 1: 'on', 2: 'left', 3: 'dead'}
for e in events[:60]:
    print('frame %4d rec %02X %s -> %s  (screen page %d x %02X)' % (e[0], e[1], names[e[2]], names[e[3]], e[4], e[5]))
print(len(events), 'changes')
