# SMB two-way scrolling hack and level editor

For Super Mario Bros. (JU) (PRG0), CRC32 3337EC46. No ROM data is included.

## Play
Apply `smb-twoway.bps` to your ROM with Flips, or:

    python3 src/tools/bps.py apply smb-twoway.bps smb.nes smb-twoway.nes

The result is an MMC3 (mapper 4) ROM with 8KB of work RAM. Walk left and the
screen follows; blocks you hit, coins and enemies come back as they were.

### Optional rules
On the title screen, Left and Right pick the rules (under the top score):
- NORMAL RULES: the game as it was.
- HOLD SHELLS: hold B when you touch a stomped koopa or buzzy beetle to carry it,
  as in SMB3. Let go of B to kick it. It wakes up if you hold it too long.
- STAR 1UPS: each enemy you hit with a star is worth more (100, 200, 400, 800,
  1000, 2000, 4000, 8000), then every one is a 1-up until the star runs out.
- HOLD AND 1UP: both.

To start with other rules, change `RULES_AT_START` in `src/hack/twoway.s`.

## Build it yourself (needs cc65 and Python 3)

    make ROM=path/to/smb.nes

This assembles `src/hack/twoway.s` with ca65/ld65, patches your ROM into
`smb-twoway.nes` and writes `smb-twoway.bps`. Change the assembly and run
make again for a new patch. `make editor` opens the level editor.

## Level editor (Python 3 with tkinter)

    python3 src/editor/smbedit.py smb-twoway.nes

Drag objects, B adds an object, E adds an enemy, Delete removes, Ctrl+Z undoes.
File > Play this area starts a copy of the ROM in your emulator with 1-1
replaced by the area you're editing. Use it on the hack ROM: the original
ROM has no free level space, so there you can only move things around.

## Limits
- In castles that loop, you can scroll back only to where the last loop started.
- Scrolling back reaches at most 30 screens behind you.
- Piranha plants, springboards and vines come back too. An enemy waits for a free
  slot: the game can only have five at a time.
- After coming up from a pipe or restarting at the halfway point, you can
  walk back to the start of the level, and the enemies there come in from
  the left edge (up to 64 of them).

## Also here
- `nes2cpp/`: fix for `make asm` on this ROM (duplicate @skip labels), for git am.
- `src/test/`: headless warpnes runner and the checks I used.
