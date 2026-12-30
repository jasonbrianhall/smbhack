# Build the two-way scrolling hack from source with cc65 (ca65 + ld65).
#   make ROM=path/to/smb.nes     -> smb-twoway.nes and smb-twoway.bps
#   make editor                  -> opens the level editor on smb-twoway.nes
# The ROM's name can have spaces in it. It's always rebuilt (it takes a second),
# because make can't track a file whose name has spaces.
ROM ?= smb.nes
PY  ?= python3

all:
	$(PY) src/tools/build.py "$(ROM)" smb-twoway.nes --bps smb-twoway.bps

editor: all
	$(PY) src/editor/smbedit.py smb-twoway.nes

clean:
	rm -f smb-twoway.nes smb-twoway.bps

.PHONY: all editor clean
