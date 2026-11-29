# Build configuration for Farming Simulator 22 port
PORT_FS22_NAME = FS22_maroFfb
PORT_FS22_ZIP = $(BUILD_DIR)/maroffb_fs22/FS22_maroFfb.zip

ifeq ($(wildcard /home/neon),)
MODS_DEST_FS22 ?= $(HOME)/Desktop/FS22 Mody
else
MODS_DEST_FS22 ?= /home/neon/Desktop/FS22 Mody
endif
