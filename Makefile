BUILD_DIR = build
MODS_DEST_FS25 = /home/neon/Desktop/FS25 Mody
MODS_DEST_FS22 = /home/neon/Desktop/FS22 Mody

SRC_EXTRAGEARS = extraGearsFS25SRC
SRC_FFBCREATOR = ffbCreatorFS25SRC
SRC_MAROFFB_FS25 = maroFfbFS25SRC
SRC_MAROFFB_FS22 = maroFfbFS22SRC

TARGET_EXTRAGEARS = $(BUILD_DIR)/extragears/FS25_ExtraGears.zip
TARGET_FFBCREATOR = $(BUILD_DIR)/ffbcreator/FS25_ffbCreator.zip
TARGET_MAROFFB_FS25 = $(BUILD_DIR)/maroffb/FS25_maroFfb.zip
TARGET_MAROFFB_FS22 = $(BUILD_DIR)/maroffb_fs22/FS22_maroFfb.zip

.PHONY: all clean extragears ffbcreator maroffb maroffb_fs22 add add_fs22

all: maroffb maroffb_fs22 extragears ffbcreator

maroffb: $(TARGET_MAROFFB_FS25)

maroffb_fs22: $(TARGET_MAROFFB_FS22)

extragears: $(TARGET_EXTRAGEARS)

ffbcreator: $(TARGET_FFBCREATOR)

$(TARGET_MAROFFB_FS25): $(shell find $(SRC_MAROFFB_FS25) -type f 2>/dev/null)
	@mkdir -p $(BUILD_DIR)/maroffb
	@echo "Building $@ from $(SRC_MAROFFB_FS25)..."
	@python3 -c "import os, zipfile; src = '$(SRC_MAROFFB_FS25)'; target = '$(TARGET_MAROFFB_FS25)'; os.makedirs(os.path.dirname(target), exist_ok=True); z = zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED); [z.write(os.path.join(r, f), os.path.relpath(os.path.join(r, f), src)) for r, d, fs in os.walk(src) for f in fs]; z.close(); print('Archive created:', target)"

$(TARGET_MAROFFB_FS22): $(shell find $(SRC_MAROFFB_FS22) -type f 2>/dev/null)
	@mkdir -p $(BUILD_DIR)/maroffb_fs22
	@echo "Building $@ from $(SRC_MAROFFB_FS22)..."
	@python3 -c "import os, zipfile; src = '$(SRC_MAROFFB_FS22)'; target = '$(TARGET_MAROFFB_FS22)'; os.makedirs(os.path.dirname(target), exist_ok=True); z = zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED); [z.write(os.path.join(r, f), os.path.relpath(os.path.join(r, f), src)) for r, d, fs in os.walk(src) for f in fs]; z.close(); print('Archive created:', target)"

$(TARGET_EXTRAGEARS): $(shell find $(SRC_EXTRAGEARS) -type f 2>/dev/null)
	@mkdir -p $(BUILD_DIR)/extragears
	@echo "Building $@ from $(SRC_EXTRAGEARS)..."
	@python3 -c "import os, zipfile; src = '$(SRC_EXTRAGEARS)'; target = '$(TARGET_EXTRAGEARS)'; os.makedirs(os.path.dirname(target), exist_ok=True); z = zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED); [z.write(os.path.join(r, f), os.path.relpath(os.path.join(r, f), src)) for r, d, fs in os.walk(src) for f in fs]; z.close(); print('Archive created:', target)"

$(TARGET_FFBCREATOR): $(shell find $(SRC_FFBCREATOR) -type f 2>/dev/null)
	@mkdir -p $(BUILD_DIR)/ffbcreator
	@echo "Building $@ from $(SRC_FFBCREATOR)..."
	@python3 -c "import os, zipfile; src = '$(SRC_FFBCREATOR)'; target = '$(TARGET_FFBCREATOR)'; os.makedirs(os.path.dirname(target), exist_ok=True); z = zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED); [z.write(os.path.join(r, f), os.path.relpath(os.path.join(r, f), src)) for r, d, fs in os.walk(src) for f in fs]; z.close(); print('Archive created:', target)"

add: maroffb
	@mkdir -p "$(MODS_DEST_FS25)"
	@cp -v "$(TARGET_MAROFFB_FS25)" "$(MODS_DEST_FS25)/"
	@echo "FS25 mod successfully copied to $(MODS_DEST_FS25)/"

add_fs22: maroffb_fs22
	@mkdir -p "$(MODS_DEST_FS22)"
	@cp -v "$(TARGET_MAROFFB_FS22)" "$(MODS_DEST_FS22)/"
	@echo "FS22 mod successfully copied to $(MODS_DEST_FS22)/"

clean:
	rm -rf $(BUILD_DIR)
