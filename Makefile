# Build the two-way scrolling hack from source with cc65 (ca65 + ld65).
#   make ROM=path/to/smb.nes     -> smb-twoway.nes and smb-twoway.bps
#   make editor                  -> opens the level editor on smb-twoway.nes
ROM ?= smb.nes
PY  ?= python3

all: smb-twoway.nes

smb-twoway.nes: src/hack/twoway.s src/hack/bank2.cfg src/tools/build.py $(ROM)
	$(PY) src/tools/build.py "$(ROM)" smb-twoway.nes --bps smb-twoway.bps

editor: smb-twoway.nes
	$(PY) src/editor/smbedit.py smb-twoway.nes

clean:
	rm -f smb-twoway.nes smb-twoway.bps

.PHONY: all editor clean
