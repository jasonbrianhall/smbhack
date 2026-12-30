# (world, level) -> (world index, level index, area number) for the start pokes
INTRO = {1, 2, 4, 7}   # worlds whose level 2 has the pipe intro area
def area(world, level):
    a = level - 1
    if world in INTRO and level >= 2:
        a += 1
    return a
def pokes(world, level):
    return "poke 075F %02X;poke 075C %02X;poke 0760 %02X" % (world - 1, level - 1, area(world, level))
