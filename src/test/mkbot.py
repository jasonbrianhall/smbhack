# make a harness script: start 1-1, then hop right (or left) with star power
import sys
def start():
    return ["run 60","run 2 S","run 170"]
def hop(frames, d, shot_every=0, prefix='/tmp/f', peeks=()):
    out=[]
    for i in range(frames):
        b = d + 'B' + ('A' if (i % 32) < 26 else '')
        out.append("poke 079F 30")
        out.append("run 1 " + b)
        if shot_every and i % shot_every == shot_every-1:
            out.append("shot %s%04d_%s.ppm" % (prefix, i, d))
            for p in peeks: out.append("peek %s" % p)
    return out
