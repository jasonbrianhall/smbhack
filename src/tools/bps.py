#!/usr/bin/env python3
"""Make and apply BPS patches (the format Flips, beat and most patchers read).

  python3 bps.py apply  patch.bps original.nes out.nes
  python3 bps.py create original.nes modified.nes patch.bps

Bytes that the modified file shares with the original, even at another
offset, are stored as copies from the original, so a patch made here holds
only what is new.
"""
import sys, zlib

def _num(n):
    out = bytearray()
    while True:
        x = n & 0x7f
        n >>= 7
        if n == 0:
            out.append(0x80 | x)
            return bytes(out)
        out.append(x)
        n -= 1

def _read_num(d, p):
    n, shift = 0, 1
    while True:
        x = d[p]; p += 1
        n += (x & 0x7f) * shift
        if x & 0x80:
            return n, p
        shift <<= 7
        n += shift

def create(src, dst, meta=b''):
    out = bytearray(b'BPS1')
    out += _num(len(src)) + _num(len(dst)) + _num(len(meta)) + meta
    K = 6
    index = {}
    for i in range(len(src) - K + 1):
        index.setdefault(src[i:i + K], []).append(i)
    pos = 0
    lit = bytearray()
    src_rel = 0
    def flush():
        nonlocal lit
        if lit:
            out.extend(_num(((len(lit) - 1) << 2) | 1))
            out.extend(lit)
            lit = bytearray()
    while pos < len(dst):
        # same place in the original
        n = 0
        while pos + n < len(dst) and pos + n < len(src) and src[pos + n] == dst[pos + n]:
            n += 1
        if n >= 4:
            flush()
            out.extend(_num(((n - 1) << 2) | 0))
            pos += n
            continue
        # somewhere else in the original
        best, best_at = 0, 0
        for cand in index.get(bytes(dst[pos:pos + K]), [])[:64]:
            m = 0
            while pos + m < len(dst) and cand + m < len(src) and src[cand + m] == dst[pos + m]:
                m += 1
            if m > best:
                best, best_at = m, cand
        if best >= 8:
            flush()
            out.extend(_num(((best - 1) << 2) | 2))
            rel = best_at - src_rel
            out.extend(_num((abs(rel) << 1) | (1 if rel < 0 else 0)))
            src_rel = best_at + best
            pos += best
            continue
        lit.append(dst[pos])
        pos += 1
    flush()
    for crc in (zlib.crc32(src), zlib.crc32(dst)):
        out += crc.to_bytes(4, 'little')
    out += zlib.crc32(bytes(out)).to_bytes(4, 'little')
    return bytes(out)

def apply(patch, src):
    if patch[:4] != b'BPS1':
        raise ValueError('not a BPS patch')
    if zlib.crc32(patch[:-4]) != int.from_bytes(patch[-4:], 'little'):
        raise ValueError('the patch file is damaged')
    if zlib.crc32(src) != int.from_bytes(patch[-12:-8], 'little'):
        raise ValueError('this is not the ROM the patch was made for '
                         '(it needs Super Mario Bros. (JU) (PRG0), with its 16-byte header)')
    p = 4
    ssize, p = _read_num(patch, p)
    tsize, p = _read_num(patch, p)
    msize, p = _read_num(patch, p)
    p += msize
    out = bytearray()
    src_rel = tgt_rel = 0
    end = len(patch) - 12
    while p < end:
        d, p = _read_num(patch, p)
        cmd, n = d & 3, (d >> 2) + 1
        if cmd == 0:
            out += src[len(out):len(out) + n]
        elif cmd == 1:
            out += patch[p:p + n]; p += n
        else:
            off, p = _read_num(patch, p)
            off = -(off >> 1) if off & 1 else off >> 1
            if cmd == 2:
                src_rel += off
                out += src[src_rel:src_rel + n]; src_rel += n
            else:
                tgt_rel += off
                for _ in range(n):
                    out.append(out[tgt_rel]); tgt_rel += 1
    if len(out) != tsize or zlib.crc32(bytes(out)) != int.from_bytes(patch[-8:-4], 'little'):
        raise ValueError('patching failed (wrong result)')
    return bytes(out)

if __name__ == '__main__':
    if len(sys.argv) == 5 and sys.argv[1] == 'apply':
        out = apply(open(sys.argv[2], 'rb').read(), open(sys.argv[3], 'rb').read())
        open(sys.argv[4], 'wb').write(out)
        print('wrote', sys.argv[4])
    elif len(sys.argv) == 5 and sys.argv[1] == 'create':
        p = create(open(sys.argv[2], 'rb').read(), open(sys.argv[3], 'rb').read())
        open(sys.argv[4], 'wb').write(p)
        print('wrote', sys.argv[4], len(p), 'bytes')
    else:
        print(__doc__)
        sys.exit(2)
