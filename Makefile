BUILD_DIR = build
PYTHON := $(shell if [ -x .venv/Scripts/python.exe ]; then echo .venv/Scripts/python.exe; elif [ -x .venv/bin/python ]; then echo python3; fi)

.PHONY: all mods clean fs22 fs25 maroffb maroffb_fs22 maroffb_fs25 add add_fs22 add_fs25 check validate release build-app

# Default target - build all mods
all: mods

# Build both FS22 and FS25 mods
mods: fs22 fs25

# Build FS22 mod
fs22:
	@$(PYTHON) build.py fs22

# Build FS25 mod
fs25:
	@$(PYTHON) build.py fs25

# Aliases
maroffb_fs22: fs22
maroffb_fs25: fs25
maroffb: fs25

# Validate mods
validate:
	@$(PYTHON) build.py validate

# Syntax check
check:
	@$(PYTHON) build.py check

# Build release (mods + binary + artifacts)
release:
	@$(PYTHON) build.py release

# Build application binary only
build-app:
	@$(PYTHON) build.py build-app

# Install mods to discovered game installations
install:
	@$(PYTHON) build.py install

install-fs22:
	@$(PYTHON) build.py install-fs22

install-fs25:
	@$(PYTHON) build.py install-fs25

# Clean build directory
clean:
	@$(PYTHON) build.py clean
	@rm -rf $(BUILD_DIR)