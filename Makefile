aBUILD_DIR = build
COMMON_SRC = maroFfbCommon
PORT_FS22_DIR = portFs/fs22
PORT_FS25_DIR = portFs/fs25

include $(PORT_FS22_DIR)/port.mk
include $(PORT_FS25_DIR)/port.mk

COMMON_FILES := $(shell find $(COMMON_SRC) -type f 2>/dev/null)
FS22_PORT_FILES := $(shell find $(PORT_FS22_DIR) -type f ! -name "port.mk" 2>/dev/null)
FS25_PORT_FILES := $(shell find $(PORT_FS25_DIR) -type f ! -name "port.mk" 2>/dev/null)

PYTHON := $(shell if [ -x .venv/Scripts/python.exe ]; then echo .venv/Scripts/python.exe; elif [ -x .venv/bin/python ]; then echo .venv/bin/python; else echo python3; fi)

.PHONY: all mods clean fs22 fs25 maroffb maroffb_fs22 maroffb_fs25 add add_fs22 add_fs25 check validate

all:
	@$(PYTHON) build.py release-all

mods: fs22 fs25

validate:
	@$(PYTHON) build.py validate

fs22: $(PORT_FS22_ZIP)
maroffb_fs22: fs22

fs25: $(PORT_FS25_ZIP)
maroffb_fs25: fs25
maroffb: fs25

$(PORT_FS22_ZIP): $(COMMON_FILES) $(FS22_PORT_FILES)
	@echo "Building $@ (common + $(PORT_FS22_DIR))..."
	@python3 -c "import os, zipfile; common='$(COMMON_SRC)'; port='$(PORT_FS22_DIR)'; target='$@'; os.makedirs(os.path.dirname(target), exist_ok=True); files={}; [files.update({os.path.relpath(os.path.join(r,f), common): os.path.join(r,f)}) for r,_,fs in os.walk(common) for f in fs]; [files.update({os.path.relpath(os.path.join(r,f), port): os.path.join(r,f)}) for r,_,fs in os.walk(port) for f in fs if f != 'port.mk']; z=zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED); [z.write(src, rel) for rel, src in sorted(files.items())]; z.close(); print('Archive created:', target)"

$(PORT_FS25_ZIP): $(COMMON_FILES) $(FS25_PORT_FILES)
	@echo "Building $@ (common + $(PORT_FS25_DIR))..."
	@python3 -c "import os, zipfile; common='$(COMMON_SRC)'; port='$(PORT_FS25_DIR)'; target='$@'; os.makedirs(os.path.dirname(target), exist_ok=True); files={}; [files.update({os.path.relpath(os.path.join(r,f), common): os.path.join(r,f)}) for r,_,fs in os.walk(common) for f in fs]; [files.update({os.path.relpath(os.path.join(r,f), port): os.path.join(r,f)}) for r,_,fs in os.walk(port) for f in fs if f != 'port.mk']; z=zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED); [z.write(src, rel) for rel, src in sorted(files.items())]; z.close(); print('Archive created:', target)"

add_fs22: fs22
	@mkdir -p "$(MODS_DEST_FS22)"
	@cp -v "$(PORT_FS22_ZIP)" "$(MODS_DEST_FS22)/"
	@echo "FS22 mod successfully copied to $(MODS_DEST_FS22)/"

add_fs25: fs25
	@mkdir -p "$(MODS_DEST_FS25)"
	@cp -v "$(PORT_FS25_ZIP)" "$(MODS_DEST_FS25)/"
	@echo "FS25 mod successfully copied to $(MODS_DEST_FS25)/"

add: add_fs25

check:
	@python3 build.py check
	@luac -p $(COMMON_SRC)/scripts/*.lua $(PORT_FS22_DIR)/scripts/*.lua $(PORT_FS25_DIR)/scripts/*.lua
	@xmllint --noout $(COMMON_SRC)/l10n/*.xml $(PORT_FS22_DIR)/modDesc.xml $(PORT_FS25_DIR)/modDesc.xml
	@echo "All syntax checks passed!"

clean:
	rm -rf $(BUILD_DIR)
