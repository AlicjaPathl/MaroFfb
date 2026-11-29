BUILD_DIR = build
MODS_DEST_FS22 = /home/neon/Desktop/FS22 Mody

SRC_MAROFFB_FS22 = maroFfbFS22SRC
TARGET_MAROFFB_FS22 = $(BUILD_DIR)/maroffb_fs22/FS22_maroFfb.zip

.PHONY: all clean maroffb_fs22 add_fs22

all: maroffb_fs22

maroffb_fs22: $(TARGET_MAROFFB_FS22)

$(TARGET_MAROFFB_FS22): $(shell find $(SRC_MAROFFB_FS22) -type f 2>/dev/null)
	@mkdir -p $(BUILD_DIR)/maroffb_fs22
	@echo "Building $@ from $(SRC_MAROFFB_FS22)..."
	@python3 -c "import os, zipfile; src = '$(SRC_MAROFFB_FS22)'; target = '$(TARGET_MAROFFB_FS22)'; os.makedirs(os.path.dirname(target), exist_ok=True); z = zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED); [z.write(os.path.join(r, f), os.path.relpath(os.path.join(r, f), src)) for r, d, fs in os.walk(src) for f in fs]; z.close(); print('Archive created:', target)"

add_fs22: maroffb_fs22
	@mkdir -p "$(MODS_DEST_FS22)"
	@cp -v "$(TARGET_MAROFFB_FS22)" "$(MODS_DEST_FS22)/"
	@echo "FS22 mod successfully copied to $(MODS_DEST_FS22)/"

clean:
	rm -rf $(BUILD_DIR)
