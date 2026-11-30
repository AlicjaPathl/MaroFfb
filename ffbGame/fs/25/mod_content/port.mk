# Build configuration for Farming Simulator 25 port
PORT_FS25_NAME = FS25_maroFfb
PORT_FS25_ZIP = $(BUILD_DIR)/maroffb_fs25/FS25_maroFfb.zip

ifeq ($(wildcard /home/neon),)
MODS_DEST_FS25 ?= $(HOME)/Desktop/FS25 Mody
else
MODS_DEST_FS25 ?= /home/neon/Desktop/FS25 Mody
endif
