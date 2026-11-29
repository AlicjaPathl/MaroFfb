#!/usr/bin/env python3
import sys
import os
import json
import math
import random
import time
import socket
import evdev
from evdev import ecodes

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QComboBox,
    QSlider,
    QFrame,
    QTabWidget,
    QTextEdit,
    QGridLayout,
    QListWidget,
    QListWidgetItem
)


class FFBController:
    """Manages evdev connection and hardware force feedback effects."""

    def __init__(self):
        self.device = None
        self.device_path = None
        self.effect_id = -1
        self.is_active = False

    def open_device(self, path):
        self.close()
        try:
            self.device = evdev.InputDevice(path)
            self.device_path = path
            caps = self.device.capabilities()
            if ecodes.EV_FF not in caps:
                return False, f"Urządzenie {self.device.name} nie obsługuje Force Feedback (EV_FF)."
            return True, f"Połączono: {self.device.name}"
        except Exception as e:
            self.device = None
            self.device_path = None
            return False, str(e)

    def close(self):
        self.stop_constant_force()
        if self.device:
            try:
                self.device.close()
            except Exception:
                pass
            self.device = None
            self.device_path = None

    def apply_constant_force(self, level):
        if not self.device:
            return False, "Brak połączonego urządzenia."

        try:
            level = max(-32767, min(32767, int(level)))

            effect = evdev.ff.Effect(
                ecodes.FF_CONSTANT,
                -1 if self.effect_id < 0 else self.effect_id,
                16384,  # Direction
                evdev.ff.Trigger(0, 0),
                evdev.ff.Replay(0, 0),  # Infinite duration
                evdev.ff.EffectType(
                    ff_constant_effect=evdev.ff.Constant(
                        level=level,
                        envelope=evdev.ff.Envelope(0, 0, 0, 0)
                    )
                )
            )

            self.effect_id = self.device.upload_effect(effect)

            play_event = evdev.InputEvent(
                sec=0,
                usec=0,
                type=ecodes.EV_FF,
                code=self.effect_id,
                value=1
            )
            self.device.write_event(play_event)
            self.is_active = True
            return True, f"Zaaplikowano siłę: {level}"
        except Exception as e:
            return False, f"Błąd wgrywania efektu: {e}"

    def stop_constant_force(self):
        if self.device and self.effect_id >= 0 and self.is_active:
            try:
                stop_event = evdev.InputEvent(
                    sec=0,
                    usec=0,
                    type=ecodes.EV_FF,
                    code=self.effect_id,
                    value=0
                )
                self.device.write_event(stop_event)
                self.device.erase_effect(self.effect_id)
            except Exception:
                pass
            self.effect_id = -1
            self.is_active = False


class FFBMainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.controller = FFBController()

        # Shared Memory & Telemetry Paths
        self.telemetry_paths = [
            "/dev/shm/maroffb_telemetry.json",
            "/home/neon/dyski/nvme/SteamLibrary/steamapps/compatdata/1248130/pfx/drive_c/users/steamuser/Documents/My Games/FarmingSimulator2022/modSettings/maroffb_telemetry.json",
            "/home/neon/.local/share/Steam/steamapps/compatdata/2300320/pfx/drive_c/users/steamuser/Documents/My Games/FarmingSimulator2025/modSettings/maroffb_telemetry.json",
        ]
        self.udp_port = 49800
        self.udp_sock = None
        self.init_udp_socket()

        # Telemetry State Tracking
        self.last_telemetry_receipt = 0.0
        self.connected_game = None

        # Known mod paths for FS22 and FS25
        self.fs22_mod_paths = [
            "/home/neon/Desktop/FS22 Mody/FS22_maroFfb.zip",
            "/home/neon/Desktop/FS22 Mody/FS22_maroFfb",
            "/home/neon/dyski/nvme/SteamLibrary/steamapps/compatdata/1248130/pfx/drive_c/users/steamuser/Documents/My Games/FarmingSimulator2022/mods/FS22_maroFfb.zip",
            "/home/neon/dyski/nvme/SteamLibrary/steamapps/compatdata/1248130/pfx/drive_c/users/steamuser/Documents/My Games/FarmingSimulator2022/mods/FS22_maroFfb"
        ]
        self.fs25_mod_paths = [
            "/home/neon/Desktop/FS25 Mody/FS25_maroFfb.zip",
            "/home/neon/Desktop/FS25 Mody/FS25_maroFfb",
            "/home/neon/.local/share/Steam/steamapps/compatdata/2300320/pfx/drive_c/users/steamuser/Documents/My Games/FarmingSimulator2025/mods/FS25_maroFfb.zip",
            "/home/neon/.local/share/Steam/steamapps/compatdata/2300320/pfx/drive_c/users/steamuser/Documents/My Games/FarmingSimulator2025/mods/FS25_maroFfb"
        ]

        # Telemetry poll loop (runs at 50 Hz = 20ms)
        self.telemetry_timer = QTimer(self)
        self.telemetry_timer.setInterval(20)
        self.telemetry_timer.timeout.connect(self.read_telemetry_loop)
        self.telemetry_timer.start()

        # Terrain Simulation State
        self.sim_timer = QTimer(self)
        self.sim_timer.setInterval(20)  # 50 Hz physics update loop
        self.sim_timer.timeout.connect(self.update_terrain_simulation)
        self.sim_step = 0.0

        self.init_ui()
        self.load_stylesheet()
        self.refresh_devices()

    def check_mods_installed(self):
        fs22_installed = any(os.path.exists(p) for p in self.fs22_mod_paths)
        fs25_installed = any(os.path.exists(p) for p in self.fs25_mod_paths)
        return fs22_installed, fs25_installed

    def init_udp_socket(self):
        try:
            self.udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp_sock.bind(("127.0.0.1", self.udp_port))
            self.udp_sock.setblocking(False)
        except Exception as e:
            self.udp_sock = None
            print(f"UDP init warning (Port {self.udp_port}): {e}")

    def init_ui(self):
        self.setWindowTitle("MaroFFB & Steering Wheel Studio — FS22 & FS25 Bridge")
        self.resize(920, 720)
        self.setMinimumSize(800, 600)

        central_widget = QWidget()
        central_widget.setObjectName("CentralWidget")
        self.setCentralWidget(central_widget)

        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Content Area
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(28, 22, 28, 14)
        content_layout.setSpacing(16)

        # Header
        header_layout = QVBoxLayout()
        header_layout.setSpacing(4)
        title = QLabel("MAROFFB STUDIO")
        title.setObjectName("TitleLabel")
        subtitle = QLabel("FS22 & FS25 Ultra Low-Latency Telemetry Bridge (< 1ms), Shifter + FFB Controller")
        subtitle.setObjectName("SubtitleLabel")
        header_layout.addWidget(title)
        header_layout.addWidget(subtitle)
        content_layout.addLayout(header_layout)

        # Tabs Widget
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)

        # Tab 1: Telemetria FS22 / FS25 na żywo
        self.tab_fs = QWidget()
        self.init_tab_fs()
        self.tabs.addTab(self.tab_fs, "Telemetria Gry (Live)")

        # Tab 2: Symulator terenu (Terrain)
        self.tab_terrain = QWidget()
        self.init_tab_terrain()
        self.tabs.addTab(self.tab_terrain, "Symulator Terenu (Terrain)")

        # Tab 3: Stałe FFB (Direct)
        self.tab_constant = QWidget()
        self.init_tab_constant()
        self.tabs.addTab(self.tab_constant, "Stałe FFB (Direct)")

        # Tab 4: Profile Symulatora
        self.tab_profiles = QWidget()
        self.init_tab_profiles()
        self.tabs.addTab(self.tab_profiles, "Profile Symulatora")

        # Tab 5: Diagnostyka
        self.tab_diagnostics = QWidget()
        self.init_tab_diagnostics()
        self.tabs.addTab(self.tab_diagnostics, "Diagnostyka & Logi")

        content_layout.addWidget(self.tabs, stretch=1)
        main_layout.addWidget(content_widget, stretch=1)

        # BOTTOM DYNAMIC STATUS BAR (Black: No mod / Red: Failed / Green: Connected)
        self.bottom_bar = QFrame()
        self.bottom_bar.setObjectName("BottomBarDefault")
        bottom_layout = QHBoxLayout(self.bottom_bar)
        bottom_layout.setContentsMargins(20, 10, 20, 10)

        self.lbl_bottom_status = QLabel("Inicjalizacja połączenia...")
        self.lbl_bottom_status.setObjectName("BottomBarText")
        bottom_layout.addWidget(self.lbl_bottom_status)

        main_layout.addWidget(self.bottom_bar)

    # ---------------- TAB 1: FS TELEMETRY BRIDGE ----------------
    def init_tab_fs(self):
        layout = QVBoxLayout(self.tab_fs)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        card = QFrame()
        card.setObjectName("Card")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(18, 16, 18, 16)
        c_layout.setSpacing(16)

        header_row = QHBoxLayout()
        title = QLabel("Mostek Danych Telemetrycznych (Priorytet: FS22 -> FS25)")
        title.setObjectName("SectionHeader")
        header_row.addWidget(title)
        header_row.addStretch()

        self.lbl_conn_indicator = QLabel("● OCZEKIWANIE NA GRĘ")
        self.lbl_conn_indicator.setObjectName("UdpStatusOffline")
        header_row.addWidget(self.lbl_conn_indicator)
        c_layout.addLayout(header_row)

        grid = QGridLayout()
        grid.setSpacing(14)

        grid.addWidget(QLabel("Prędkość (km/h):"), 0, 0)
        self.val_fs_speed = QLabel("0.0 km/h")
        self.val_fs_speed.setObjectName("SimMetricValue")
        grid.addWidget(self.val_fs_speed, 0, 1)

        grid.addWidget(QLabel("Obroty silnika (RPM):"), 0, 2)
        self.val_fs_rpm = QLabel("0 RPM")
        self.val_fs_rpm.setObjectName("SimMetricValue")
        grid.addWidget(self.val_fs_rpm, 0, 3)

        grid.addWidget(QLabel("Aktualny Bieg w Grze:"), 1, 0)
        self.val_fs_gear = QLabel("0 (Neutral)")
        self.val_fs_gear.setObjectName("SimMetricValue")
        grid.addWidget(self.val_fs_gear, 1, 1)

        grid.addWidget(QLabel("Stan Splittera / Nakładki:"), 1, 2)
        self.val_fs_splitter = QLabel("+0")
        self.val_fs_splitter.setObjectName("SimMetricValue")
        grid.addWidget(self.val_fs_splitter, 1, 3)

        grid.addWidget(QLabel("Fizyczny Bieg Shiftera:"), 2, 0)
        self.val_fs_phys = QLabel("Luz (N)")
        self.val_fs_phys.setObjectName("SimMetricValue")
        grid.addWidget(self.val_fs_phys, 2, 1)

        grid.addWidget(QLabel("Uślizg Kół (Slip):"), 2, 2)
        self.val_fs_slip = QLabel("0.00 %")
        self.val_fs_slip.setObjectName("SimMetricValue")
        grid.addWidget(self.val_fs_slip, 2, 3)

        c_layout.addLayout(grid)

        opt_box = QFrame()
        opt_box.setObjectName("TelemetryCard")
        opt_layout = QHBoxLayout(opt_box)
        opt_layout.setContentsMargins(12, 10, 12, 10)

        self.lbl_ffb_auto_state = QLabel("Tryb Force Feedback z Gry: AKTYWNY (Auto FFB oparty o telemetrię)")
        self.lbl_ffb_auto_state.setStyleSheet("color: #38bdf8; font-weight: 600;")
        opt_layout.addWidget(self.lbl_ffb_auto_state)
        opt_layout.addStretch()

        self.btn_toggle_autoffb = QPushButton("Wstrzymaj FFB z Gry")
        self.btn_toggle_autoffb.setCursor(Qt.PointingHandCursor)
        self.btn_toggle_autoffb.clicked.connect(self.toggle_autoffb)
        opt_layout.addWidget(self.btn_toggle_autoffb)

        c_layout.addWidget(opt_box)
        layout.addWidget(card)
        layout.addStretch()

        self.autoffb_enabled = True

    def toggle_autoffb(self):
        self.autoffb_enabled = not self.autoffb_enabled
        if self.autoffb_enabled:
            self.btn_toggle_autoffb.setText("Wstrzymaj FFB z Gry")
            self.lbl_ffb_auto_state.setText("Tryb Force Feedback z Gry: AKTYWNY")
            self.lbl_ffb_auto_state.setStyleSheet("color: #38bdf8; font-weight: 600;")
        else:
            self.btn_toggle_autoffb.setText("Wznów FFB z Gry")
            self.lbl_ffb_auto_state.setText("Tryb Force Feedback z Gry: WSTRZYMANY")
            self.lbl_ffb_auto_state.setStyleSheet("color: #94a3b8; font-weight: 600;")
            self.controller.stop_constant_force()

    def update_bottom_status_bar(self, connected, game_name=None):
        """
        State logic:
        1. Connected -> Green (#BottomBarConnected)
        2. Disconnected, mod installed -> Red (#BottomBarError)
        3. Disconnected, no mod installed -> Black (#BottomBarNoMod)
        """
        fs22_mod, fs25_mod = self.check_mods_installed()
        any_mod_installed = fs22_mod or fs25_mod

        if connected:
            self.bottom_bar.setObjectName("BottomBarConnected")
            self.lbl_bottom_status.setText(f"✓ POŁĄCZONO Z {game_name} — Odbieranie telemetrii na żywo (< 1 ms)")
        else:
            if not any_mod_installed:
                # Black bar: no mod installed
                self.bottom_bar.setObjectName("BottomBarNoMod")
                self.lbl_bottom_status.setText("● BRAK ZAINSTALOWANYCH MODÓW (Wpisz 'make add_fs22' lub 'make add')")
            else:
                # Red bar: mod installed, but failed to connect
                self.bottom_bar.setObjectName("BottomBarError")
                mod_info = []
                if fs22_mod:
                    mod_info.append("FS22")
                if fs25_mod:
                    mod_info.append("FS25")
                installed_str = " & ".join(mod_info)
                self.lbl_bottom_status.setText(f"✕ NIE UDAŁO SIĘ POŁĄCZYĆ — Sprawdzono: FS22, następnie FS25 (Wykryto mod dla: {installed_str}). Uruchom grę.")

        # Re-apply styles
        self.bottom_bar.setStyle(self.bottom_bar.style())

    def read_telemetry_loop(self):
        data = None
        now = time.time()

        # 1. Read from RAM shared memory or game modSettings
        for p in self.telemetry_paths:
            if os.path.exists(p):
                try:
                    mtime = os.path.getmtime(p)
                    # Check if telemetry was written recently (within last 2.0 seconds)
                    if now - mtime < 2.0:
                        with open(p, "r", encoding="utf-8") as f:
                            content = f.read().strip()
                        if content:
                            data = json.loads(content)
                            break
                except Exception:
                    pass

        # 2. Check UDP Port 49800 as fallback
        if self.udp_sock and not data:
            try:
                pkt, _ = self.udp_sock.recvfrom(2048)
                if pkt:
                    data = json.loads(pkt.decode("utf-8"))
            except BlockingIOError:
                pass
            except Exception:
                pass

        if data:
            self.last_telemetry_receipt = now
            game_detected = data.get("game", "FS25")
            if "FS22" in str(data):
                game_detected = "FS22"

            self.connected_game = game_detected
            self.lbl_conn_indicator.setText(f"● POŁĄCZONO: {game_detected}")
            self.lbl_conn_indicator.setObjectName("UdpStatusOnline")
            self.lbl_conn_indicator.setStyle(self.lbl_conn_indicator.style())

            self.update_bottom_status_bar(True, game_detected)

            speed = data.get("speed", 0.0)
            rpm = data.get("rpm", 0)
            gear = data.get("gear", 0)
            phys = data.get("physGear", 0)
            splitter = data.get("splitter", 0)
            slip = data.get("slip", 0.0)

            self.val_fs_speed.setText(f"{speed:.1f} km/h")
            self.val_fs_rpm.setText(f"{rpm} RPM")
            self.val_fs_gear.setText(f"Bieg {gear}" if gear > 0 else "Luz (Neutral)")
            self.val_fs_splitter.setText(f"+{splitter}")
            self.val_fs_phys.setText(f"Pozycja {phys}" if phys > 0 else "Neutral (N)")
            self.val_fs_slip.setText(f"{slip * 100:.1f} %")

            # FFB calculation
            if self.autoffb_enabled and self.controller.device and not self.sim_timer.isActive():
                centering_torque = int((speed / 60.0) * 8000)
                slip_jolt = int(slip * 12000)
                engine_vibration = int(math.sin(rpm * 0.05) * 600) if rpm > 500 else 0
                calculated_force = centering_torque + slip_jolt + engine_vibration
                self.controller.apply_constant_force(calculated_force)
        else:
            # Check timeout (if no data for > 1.5 seconds)
            if now - self.last_telemetry_receipt > 1.5:
                self.connected_game = None
                self.lbl_conn_indicator.setText("● ROZŁĄCZONO")
                self.lbl_conn_indicator.setObjectName("UdpStatusOffline")
                self.lbl_conn_indicator.setStyle(self.lbl_conn_indicator.style())
                self.update_bottom_status_bar(False)

    # ---------------- TAB 2: TERRAIN SIMULATION ----------------
    def init_tab_terrain(self):
        main_tab_layout = QHBoxLayout(self.tab_terrain)
        main_tab_layout.setContentsMargins(16, 16, 16, 16)
        main_tab_layout.setSpacing(18)

        left_panel = QFrame()
        left_panel.setObjectName("Card")
        left_panel.setFixedWidth(290)
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(14, 14, 14, 14)
        left_layout.setSpacing(10)

        lbl_presets_title = QLabel("10 Gotowych Przykładow")
        lbl_presets_title.setObjectName("SectionHeader")
        left_layout.addWidget(lbl_presets_title)

        self.preset_list = QListWidget()
        self.preset_list.setObjectName("PresetList")

        self.presets_data = [
            {"title": "1. Ciągnik na zaoranym polu", "vehicle": "Ciągnik rolniczy (Tractor)", "terrain": "Zaorane pole (Głębokie bruzdy)", "speed": 12},
            {"title": "2. Ciągnik z pługiem na ściernisku", "vehicle": "Ciągnik rolniczy (Tractor)", "terrain": "Ściernisko / Twarda ziemia", "speed": 18},
            {"title": "3. Tir z naczepą na autostradzie", "vehicle": "Ciężarówka (Tir / Truck)", "terrain": "Gładki asfalt (Autostrada)", "speed": 90},
            {"title": "4. Tir na nierównej drodze", "vehicle": "Ciężarówka (Tir / Truck)", "terrain": "Kocie łby / Bruk", "speed": 40},
            {"title": "5. Tir na placu budowy (Błoto)", "vehicle": "Ciężarówka (Tir / Truck)", "terrain": "Głębokie błoto / Grząski grunt", "speed": 15},
            {"title": "6. Auto terenowe (Off-Road 4x4)", "vehicle": "Samochód terenowy (4x4)", "terrain": "Kamienisty szlak górski", "speed": 35},
            {"title": "7. Osobówka w trasie ekspresowej", "vehicle": "Samochód osobowy", "terrain": "Gładki asfalt (Autostrada)", "speed": 130},
            {"title": "8. Osobówka na drodze szutrowej", "vehicle": "Samochód osobowy", "terrain": "Droga żwirowa / Szuter", "speed": 65},
            {"title": "9. Kombajn podczas zbioru", "vehicle": "Kombajn zbożowy (Harvester)", "terrain": "Ściernisko / Twarda ziemia", "speed": 8},
            {"title": "10. Ładowarka kołowa na żwirowni", "vehicle": "Ciężki sprzęt / Ładowarka", "terrain": "Kamienisty szlak górski", "speed": 20},
        ]

        for p in self.presets_data:
            item = QListWidgetItem(p["title"])
            self.preset_list.addItem(item)

        self.preset_list.currentRowChanged.connect(self.on_preset_selected)
        left_layout.addWidget(self.preset_list)
        main_tab_layout.addWidget(left_panel)

        right_panel = QFrame()
        right_panel.setObjectName("Card")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(20, 18, 20, 18)
        right_layout.setSpacing(16)

        lbl_config_title = QLabel("Parametry Symulacji Środowiska")
        lbl_config_title.setObjectName("SectionHeader")
        right_layout.addWidget(lbl_config_title)

        grid = QGridLayout()
        grid.setSpacing(12)

        grid.addWidget(QLabel("Typ pojazdu:"), 0, 0)
        self.combo_vehicle = QComboBox()
        self.vehicles_config = {
            "Ciągnik rolniczy (Tractor)": {"mass": 3.0, "resistance": 1.4, "damping": 1.2},
            "Ciężarówka (Tir / Truck)": {"mass": 3.8, "resistance": 1.5, "damping": 1.5},
            "Samochód terenowy (4x4)": {"mass": 1.8, "resistance": 1.0, "damping": 0.9},
            "Samochód osobowy": {"mass": 1.0, "resistance": 0.8, "damping": 0.7},
            "Kombajn zbożowy (Harvester)": {"mass": 4.5, "resistance": 1.8, "damping": 1.6},
            "Ciężki sprzęt / Ładowarka": {"mass": 4.0, "resistance": 2.0, "damping": 1.4},
        }
        self.combo_vehicle.addItems(list(self.vehicles_config.keys()))
        grid.addWidget(self.combo_vehicle, 0, 1)

        grid.addWidget(QLabel("Nawierzchnia / Teren:"), 1, 0)
        self.combo_terrain = QComboBox()
        self.terrains_config = {
            "Gładki asfalt (Autostrada)": {"bumpiness": 0.08, "freq": 1.0, "resistance": 0.5},
            "Droga żwirowa / Szuter": {"bumpiness": 0.65, "freq": 3.2, "resistance": 1.2},
            "Kocie łby / Bruk": {"bumpiness": 1.35, "freq": 4.5, "resistance": 1.4},
            "Zaorane pole (Głębokie bruzdy)": {"bumpiness": 2.20, "freq": 1.8, "resistance": 2.2},
            "Ściernisko / Twarda ziemia": {"bumpiness": 0.90, "freq": 2.5, "resistance": 1.1},
            "Głębokie błoto / Grząski grunt": {"bumpiness": 1.80, "freq": 1.2, "resistance": 2.8},
            "Kamienisty szlak górski": {"bumpiness": 2.50, "freq": 2.8, "resistance": 1.9},
        }
        self.combo_terrain.addItems(list(self.terrains_config.keys()))
        grid.addWidget(self.combo_terrain, 1, 1)

        grid.addWidget(QLabel("Prędkość pojazdu:"), 2, 0)
        speed_row = QHBoxLayout()
        self.slider_speed = QSlider(Qt.Horizontal)
        self.slider_speed.setRange(0, 160)
        self.slider_speed.setValue(30)
        self.slider_speed.valueChanged.connect(self.on_speed_changed)
        speed_row.addWidget(self.slider_speed, stretch=1)

        self.lbl_speed_val = QLabel("30 km/h")
        self.lbl_speed_val.setObjectName("ValueBadge")
        self.lbl_speed_val.setFixedWidth(80)
        self.lbl_speed_val.setAlignment(Qt.AlignCenter)
        speed_row.addWidget(self.lbl_speed_val)
        grid.addLayout(speed_row, 2, 1)

        right_layout.addLayout(grid)

        hud_card = QFrame()
        hud_card.setObjectName("SimDisplay")
        hud_layout = QGridLayout(hud_card)
        hud_layout.setContentsMargins(14, 12, 14, 12)
        hud_layout.setSpacing(14)

        lbl_hud1 = QLabel("Generowany Opór Terenu")
        lbl_hud1.setObjectName("SimMetricTitle")
        self.val_hud_resistance = QLabel("0.0 N")
        self.val_hud_resistance.setObjectName("SimMetricValue")

        lbl_hud2 = QLabel("Częstotliwość Wybojów")
        lbl_hud2.setObjectName("SimMetricTitle")
        self.val_hud_freq = QLabel("0 Hz")
        self.val_hud_freq.setObjectName("SimMetricValue")

        lbl_hud3 = QLabel("Sygnał evdev FF")
        lbl_hud3.setObjectName("SimMetricTitle")
        self.val_hud_evdev = QLabel("0")
        self.val_hud_evdev.setObjectName("SimMetricValue")

        hud_layout.addWidget(lbl_hud1, 0, 0)
        hud_layout.addWidget(self.val_hud_resistance, 1, 0)
        hud_layout.addWidget(lbl_hud2, 0, 1)
        hud_layout.addWidget(self.val_hud_freq, 1, 1)
        hud_layout.addWidget(lbl_hud3, 0, 2)
        hud_layout.addWidget(self.val_hud_evdev, 1, 2)

        right_layout.addWidget(hud_card)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)

        self.btn_toggle_sim = QPushButton("Uruchom Symulację Terenu")
        self.btn_toggle_sim.setObjectName("PrimaryButton")
        self.btn_toggle_sim.setCursor(Qt.PointingHandCursor)
        self.btn_toggle_sim.clicked.connect(self.toggle_terrain_simulation)
        btn_row.addWidget(self.btn_toggle_sim)

        self.btn_stop_sim = QPushButton("Zatrzymaj Symulację")
        self.btn_stop_sim.setObjectName("StopButton")
        self.btn_stop_sim.setCursor(Qt.PointingHandCursor)
        self.btn_stop_sim.clicked.connect(self.stop_terrain_simulation)
        btn_row.addWidget(self.btn_stop_sim)

        right_layout.addLayout(btn_row)
        right_layout.addStretch()

        main_tab_layout.addWidget(right_panel, stretch=1)

    def on_preset_selected(self, index):
        if index < 0 or index >= len(self.presets_data):
            return
        preset = self.presets_data[index]
        self.combo_vehicle.setCurrentText(preset["vehicle"])
        self.combo_terrain.setCurrentText(preset["terrain"])
        self.slider_speed.setValue(preset["speed"])

    def on_speed_changed(self, val):
        self.lbl_speed_val.setText(f"{val} km/h")

    def toggle_terrain_simulation(self):
        if not self.controller.device:
            self.lbl_bottom_status.setText("Najpierw połącz się z kierownicą w zakładce 'Stałe FFB'!")
            return

        if self.sim_timer.isActive():
            self.stop_terrain_simulation()
        else:
            self.sim_timer.start()
            self.btn_toggle_sim.setText("Symulacja AKTYWNA (Kliknij by wstrzymać)")

    def stop_terrain_simulation(self):
        self.sim_timer.stop()
        self.btn_toggle_sim.setText("Uruchom Symulację Terenu")
        self.controller.stop_constant_force()
        self.val_hud_resistance.setText("0.0 N")
        self.val_hud_freq.setText("0 Hz")
        self.val_hud_evdev.setText("0")

    def update_terrain_simulation(self):
        if not self.controller.device:
            self.stop_terrain_simulation()
            return

        vehicle_name = self.combo_vehicle.currentText()
        terrain_name = self.combo_terrain.currentText()
        speed = self.slider_speed.value()

        v_data = self.vehicles_config.get(vehicle_name, {"mass": 1.0, "resistance": 1.0, "damping": 1.0})
        t_data = self.terrains_config.get(terrain_name, {"bumpiness": 0.5, "freq": 2.0, "resistance": 1.0})

        if speed <= 0:
            static_force = int(1200 * v_data["resistance"])
            self.controller.apply_constant_force(static_force)
            self.val_hud_resistance.setText(f"{static_force / 500:.1f} N")
            self.val_hud_freq.setText("0 Hz")
            self.val_hud_evdev.setText(str(static_force))
            return

        speed_factor = speed / 50.0
        self.sim_step += 0.08 * t_data["freq"] * speed_factor

        primary_wave = math.sin(self.sim_step)
        secondary_wave = math.sin(self.sim_step * 2.3) * 0.4
        random_jolt = (random.random() - 0.5) * 0.3 * t_data["bumpiness"]

        bump_intensity = (primary_wave + secondary_wave + random_jolt) * t_data["bumpiness"] * 5500
        resistance_base = t_data["resistance"] * v_data["resistance"] * 2500

        total_evdev_force = int((bump_intensity + (primary_wave * resistance_base)) * (v_data["mass"] / 2.0))
        total_evdev_force = max(-32767, min(32767, total_evdev_force))

        self.controller.apply_constant_force(total_evdev_force)

        calc_freq = int(t_data["freq"] * speed_factor * 8)
        self.val_hud_resistance.setText(f"{abs(total_evdev_force) / 400:.1f} N")
        self.val_hud_freq.setText(f"{calc_freq} Hz")
        self.val_hud_evdev.setText(f"{total_evdev_force}")

    # ---------------- TAB 3: CONSTANT FORCE ----------------
    def init_tab_constant(self):
        layout = QVBoxLayout(self.tab_constant)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        dev_card = QFrame()
        dev_card.setObjectName("Card")
        dev_layout = QVBoxLayout(dev_card)
        dev_layout.setContentsMargins(18, 16, 18, 16)
        dev_layout.setSpacing(12)

        dev_title = QLabel("Wybór urządzenia wejściowego")
        dev_title.setObjectName("SectionHeader")
        dev_layout.addWidget(dev_title)

        dev_row = QHBoxLayout()
        dev_row.setSpacing(12)

        self.device_combo = QComboBox()
        self.device_combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        dev_row.addWidget(self.device_combo, stretch=1)

        self.btn_refresh = QPushButton("Odśwież")
        self.btn_refresh.setCursor(Qt.PointingHandCursor)
        self.btn_refresh.clicked.connect(self.refresh_devices)
        dev_row.addWidget(self.btn_refresh)

        self.btn_connect = QPushButton("Połącz")
        self.btn_connect.setCursor(Qt.PointingHandCursor)
        self.btn_connect.setObjectName("PrimaryButton")
        self.btn_connect.clicked.connect(self.toggle_connection)
        dev_row.addWidget(self.btn_connect)

        dev_layout.addLayout(dev_row)
        layout.addWidget(dev_card)

        force_card = QFrame()
        force_card.setObjectName("Card")
        force_layout = QVBoxLayout(force_card)
        force_layout.setContentsMargins(18, 16, 18, 16)
        force_layout.setSpacing(16)

        force_title = QLabel("Stała siła oporu / centrowania (Constant Force)")
        force_title.setObjectName("SectionHeader")
        force_layout.addWidget(force_title)

        slider_row = QHBoxLayout()
        slider_row.setSpacing(16)

        lbl_min = QLabel("-100% (Lewo)")
        lbl_min.setStyleSheet("color: #64748b; font-weight: 600;")
        slider_row.addWidget(lbl_min)

        self.slider_force = QSlider(Qt.Horizontal)
        self.slider_force.setRange(-100, 100)
        self.slider_force.setValue(0)
        self.slider_force.setTickPosition(QSlider.TicksBelow)
        self.slider_force.setTickInterval(25)
        self.slider_force.valueChanged.connect(self.on_slider_changed)
        slider_row.addWidget(self.slider_force, stretch=1)

        lbl_max = QLabel("+100% (Prawo)")
        lbl_max.setStyleSheet("color: #64748b; font-weight: 600;")
        slider_row.addWidget(lbl_max)

        self.lbl_value_badge = QLabel("0 %  (0)")
        self.lbl_value_badge.setObjectName("ValueBadge")
        self.lbl_value_badge.setFixedWidth(130)
        self.lbl_value_badge.setAlignment(Qt.AlignCenter)
        slider_row.addWidget(self.lbl_value_badge)

        force_layout.addLayout(slider_row)

        presets_row = QHBoxLayout()
        presets_row.setSpacing(8)
        preset_lbl = QLabel("Szybkie nastawy:")
        preset_lbl.setStyleSheet("color: #64748b; font-size: 12px;")
        presets_row.addWidget(preset_lbl)

        for val in [-75, -50, -25, 0, 25, 50, 75]:
            btn = QPushButton(f"{val}%")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(28)
            btn.clicked.connect(lambda checked=False, v=val: self.slider_force.setValue(v))
            presets_row.addWidget(btn)

        presets_row.addStretch()
        force_layout.addLayout(presets_row)

        action_row = QHBoxLayout()
        action_row.setSpacing(12)

        self.btn_center = QPushButton("Wycentruj (0%)")
        self.btn_center.setCursor(Qt.PointingHandCursor)
        self.btn_center.clicked.connect(lambda: self.slider_force.setValue(0))
        action_row.addWidget(self.btn_center)

        action_row.addStretch()

        self.btn_apply = QPushButton("Zastosuj siłę")
        self.btn_apply.setObjectName("PrimaryButton")
        self.btn_apply.setCursor(Qt.PointingHandCursor)
        self.btn_apply.clicked.connect(self.apply_force)
        action_row.addWidget(self.btn_apply)

        self.btn_stop = QPushButton("Zatrzymaj / Zwolnij")
        self.btn_stop.setObjectName("StopButton")
        self.btn_stop.setCursor(Qt.PointingHandCursor)
        self.btn_stop.clicked.connect(self.stop_force)
        action_row.addWidget(self.btn_stop)

        force_layout.addLayout(action_row)
        layout.addWidget(force_card)
        layout.addStretch()

    # ---------------- TAB 4: PROFILES ----------------
    def init_tab_profiles(self):
        layout = QVBoxLayout(self.tab_profiles)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        card = QFrame()
        card.setObjectName("Card")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(18, 16, 18, 16)
        c_layout.setSpacing(14)

        title = QLabel("Profile symulatora & Efekty dynamiczne")
        title.setObjectName("SectionHeader")
        c_layout.addWidget(title)

        grid = QGridLayout()
        grid.setSpacing(12)

        grid.addWidget(QLabel("Maksymalny kąt obrotu (st.):"), 0, 0)
        combo_deg = QComboBox()
        combo_deg.addItems(["900°", "1080°", "540°", "360°"])
        grid.addWidget(combo_deg, 0, 1)

        grid.addWidget(QLabel("Ogólne tłumienie (Damper):"), 1, 0)
        slider_damper = QSlider(Qt.Horizontal)
        slider_damper.setRange(0, 100)
        slider_damper.setValue(30)
        grid.addWidget(slider_damper, 1, 1)

        grid.addWidget(QLabel("Tarcie mechaniczne (Friction):"), 2, 0)
        slider_friction = QSlider(Qt.Horizontal)
        slider_friction.setRange(0, 100)
        slider_friction.setValue(20)
        grid.addWidget(slider_friction, 2, 1)

        c_layout.addLayout(grid)
        layout.addWidget(card)
        layout.addStretch()

    # ---------------- TAB 5: DIAGNOSTICS ----------------
    def init_tab_diagnostics(self):
        layout = QVBoxLayout(self.tab_diagnostics)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        card = QFrame()
        card.setObjectName("Card")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(18, 16, 18, 16)
        c_layout.setSpacing(10)

        title = QLabel("Raport możliwości urządzenia")
        title.setObjectName("SectionHeader")
        c_layout.addWidget(title)

        self.console_info = QTextEdit()
        self.console_info.setObjectName("InfoConsole")
        self.console_info.setReadOnly(True)
        c_layout.addWidget(self.console_info)

        layout.addWidget(card)

    def load_stylesheet(self):
        base_dir = os.path.dirname(os.path.abspath(__file__))
        css_dir = os.path.join(base_dir, "ffbCreatorFile", "css")

        combined_qss = []
        if os.path.isdir(css_dir):
            for file_name in sorted(os.listdir(css_dir)):
                if file_name.endswith(".qss"):
                    file_path = os.path.join(css_dir, file_name)
                    try:
                        with open(file_path, "r", encoding="utf-8") as f:
                            combined_qss.append(f.read())
                    except Exception as e:
                        print(f"Error loading {file_name}: {e}")

        if combined_qss:
            self.setStyleSheet("\n\n".join(combined_qss))

    def refresh_devices(self):
        self.device_combo.clear()
        devices = []
        try:
            for path in evdev.list_devices():
                dev = evdev.InputDevice(path)
                caps = dev.capabilities()
                has_ff = ecodes.EV_FF in caps
                devices.append((path, dev.name, has_ff))
        except Exception as e:
            return

        if not devices:
            self.device_combo.addItem("Nie znaleziono urządzeń wejściowych", None)
            return

        ff_index = -1
        for idx, (path, name, has_ff) in enumerate(devices):
            prefix = "[FFB] " if has_ff else ""
            self.device_combo.addItem(f"{prefix}{name} ({path})", path)
            if has_ff and ff_index == -1:
                ff_index = idx

        if ff_index >= 0:
            self.device_combo.setCurrentIndex(ff_index)
            self.update_diagnostics(devices[ff_index][0])

    def update_diagnostics(self, path):
        try:
            dev = evdev.InputDevice(path)
            caps = dev.capabilities()
            lines = [
                f"Nazwa: {dev.name}",
                f"Ścieżka: {dev.path}",
                f"Fizyczna lokalizacja: {dev.phys}",
                f"Unikalny ID: {dev.uniq}",
                f"Wersja sterownika: {dev.version}",
                "-" * 40,
                "Obsługiwane efekty Force Feedback (EV_FF):"
            ]
            if ecodes.EV_FF in caps:
                for eff in caps[ecodes.EV_FF]:
                    eff_name = ecodes.FF.get(eff, str(eff))
                    lines.append(f"  • {eff_name}")
            else:
                lines.append("  (Brak wsparcia EV_FF)")

            self.console_info.setText("\n".join(lines))
        except Exception as e:
            self.console_info.setText(f"Błąd odczytu: {e}")

    def toggle_connection(self):
        if self.controller.device:
            self.stop_terrain_simulation()
            self.controller.close()
            self.btn_connect.setText("Połącz")
        else:
            path = self.device_combo.currentData()
            if not path:
                return
            ok, msg = self.controller.open_device(path)
            if ok:
                self.btn_connect.setText("Rozłącz")
                self.update_diagnostics(path)

    def on_slider_changed(self, value):
        evdev_level = int((value / 100.0) * 32767)
        sign = "+" if value > 0 else ""
        self.lbl_value_badge.setText(f"{sign}{value} %  ({evdev_level})")

        if self.controller.is_active and not self.sim_timer.isActive() and not self.autoffb_enabled:
            self.apply_force()

    def apply_force(self):
        if not self.controller.device:
            return
        percent = self.slider_force.value()
        level = int((percent / 100.0) * 32767)
        self.controller.apply_constant_force(level)

    def stop_force(self):
        self.controller.stop_constant_force()
        self.slider_force.setValue(0)

    def closeEvent(self, event):
        self.stop_terrain_simulation()
        self.controller.close()
        if self.udp_sock:
            try:
                self.udp_sock.close()
            except Exception:
                pass
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    window = FFBMainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
