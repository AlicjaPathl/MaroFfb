#!/usr/bin/env python3
import sys
import os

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

from osEngine import get_device_manager, FSBridge
from ffbEngine.engine import FFBPhysicsEngine

from PySide6.QtCore import QUrl
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebEngineCore import QWebEngineProfile, QWebEnginePage, QWebEngineSettings


class FFBMainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        # Inicjalizacja modularnych silników OS, FS i FFB
        self.device_manager = get_device_manager()
        self.fs_bridge = FSBridge(udp_port=49800)
        self.physics_engine = FFBPhysicsEngine()

        # Pętla telemetrii (50 Hz = 20ms)
        self.telemetry_timer = QTimer(self)
        self.telemetry_timer.setInterval(20)
        self.telemetry_timer.timeout.connect(self.read_telemetry_loop)
        self.telemetry_timer.start()

        # Symulator manualny / podgląd
        self.sim_timer = QTimer(self)
        self.sim_timer.setInterval(20)
        self.sim_timer.timeout.connect(self.update_terrain_simulation)
        self.manual_sim_speed = 30.0

        self.init_ui()
        self.load_stylesheet()
        self.refresh_devices()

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
        subtitle = QLabel("Modular FFB & OS Engine (Linux evdev / Windows DirectInput / FS Bridge)")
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

        # Tab 2: Synchronizacja Muzyki YT & FS (Discord/Spotify Sync)
        self.tab_yt = QWidget()
        self.init_tab_yt()
        self.tabs.addTab(self.tab_yt, "YT Music Sync (Wspólna Muzyka)")

        # Tab 3: Symulator terenu (ffbEngine)
        self.tab_terrain = QWidget()
        self.init_tab_terrain()
        self.tabs.addTab(self.tab_terrain, "Silnik Terenu (ffbEngine)")

        # Tab 4: Stałe FFB (Direct)
        self.tab_constant = QWidget()
        self.init_tab_constant()
        self.tabs.addTab(self.tab_constant, "Stałe FFB (Direct)")

        # Tab 5: Profile Symulatora
        self.tab_profiles = QWidget()
        self.init_tab_profiles()
        self.tabs.addTab(self.tab_profiles, "Profile Symulatora")

        # Tab 6: Diagnostyka
        self.tab_diagnostics = QWidget()
        self.init_tab_diagnostics()
        self.tabs.addTab(self.tab_diagnostics, "Diagnostyka & Logi")

        content_layout.addWidget(self.tabs, stretch=1)
        main_layout.addWidget(content_widget, stretch=1)

        # Dolny dynamiczny pasek stanu
        self.bottom_bar = QFrame()
        self.bottom_bar.setObjectName("BottomBarDefault")
        bottom_layout = QHBoxLayout(self.bottom_bar)
        bottom_layout.setContentsMargins(20, 10, 20, 10)

        self.lbl_bottom_status = QLabel("Inicjalizacja połączenia...")
        self.lbl_bottom_status.setObjectName("BottomBarText")
        bottom_layout.addWidget(self.lbl_bottom_status)

        main_layout.addWidget(self.bottom_bar)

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
        title = QLabel("Mostek Danych Telemetrycznych (osEngine.fs -> ffbEngine)")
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

        self.lbl_ffb_auto_state = QLabel("Tryb Force Feedback: ffbEngine.compute (Aktywny)")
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

    def init_tab_yt(self):
        """Zakładka integracji YouTube Music z wyborem kanału X.YZ i rolą Hosta / Odbiornika."""
        layout = QVBoxLayout(self.tab_yt)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        # Panel wyboru kanału radiowego i roli
        channel_card = QFrame()
        channel_card.setObjectName("Card")
        ch_layout = QHBoxLayout(channel_card)
        ch_layout.setContentsMargins(16, 12, 16, 12)
        ch_layout.setSpacing(12)

        lbl_ch_icon = QLabel("📻 KANAŁ:")
        lbl_ch_icon.setObjectName("SectionHeader")
        ch_layout.addWidget(lbl_ch_icon)

        self.input_channel = QLineEdit("1.00")
        self.input_channel.setFixedWidth(75)
        self.input_channel.setAlignment(Qt.AlignCenter)
        self.input_channel.setStyleSheet("font-size: 15px; font-weight: 800; color: #38bdf8; background-color: #11141c; border: 1px solid #2c3547; border-radius: 6px; padding: 4px;")
        self.input_channel.setInputMask("9.99")
        ch_layout.addWidget(self.input_channel)

        self.btn_set_channel = QPushButton("Ustaw Kanał")
        self.btn_set_channel.setObjectName("NavBtn")
        self.btn_set_channel.setCursor(Qt.PointingHandCursor)
        self.btn_set_channel.clicked.connect(self.apply_channel_change)
        ch_layout.addWidget(self.btn_set_channel)

        ch_layout.addSpacing(16)

        self.btn_host_toggle = QPushButton("Rola: NADAJNIK (Host)")
        self.btn_host_toggle.setObjectName("PrimaryButton")
        self.btn_host_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_host_toggle.clicked.connect(self.toggle_host_role)
        ch_layout.addWidget(self.btn_host_toggle)

        ch_layout.addStretch()

        self.lbl_sync_status = QLabel("Stan: Gotowy do transmisji na kanale 1.00")
        self.lbl_sync_status.setStyleSheet("color: #94a3b8; font-weight: 600; font-size: 12px;")
        ch_layout.addWidget(self.lbl_sync_status)

        layout.addWidget(channel_card)

        # WebEngine Browser dla YouTube Music / Premium
        profile_dir = os.path.expanduser("~/.local/share/MaroFFB_YT/profile")
        os.makedirs(profile_dir, exist_ok=True)
        self.yt_profile = QWebEngineProfile("MaroFFB_YT_Embedded", self)
        self.yt_profile.setPersistentStoragePath(profile_dir)
        self.yt_profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)

        self.yt_page = QWebEnginePage(self.yt_profile, self)
        s = self.yt_page.settings()
        s.setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        s.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        s.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)

        self.yt_browser = QWebEngineView()
        self.yt_browser.setPage(self.yt_page)
        self.yt_browser.load(QUrl("https://music.youtube.com/library/playlists"))
        layout.addWidget(self.yt_browser, stretch=1)

        # Śledzenie synchronizacji
        self.is_channel_host = True
        self.current_channel = "1.00"
        self.last_synced_url = ""
        self.last_synced_pos = -1.0

        # Pętla nadawcza Hosta (co 1 sekunda aktualizuje stan w FS)
        self.host_broadcast_timer = QTimer(self)
        self.host_broadcast_timer.setInterval(1000)
        self.host_broadcast_timer.timeout.connect(self.auto_broadcast_if_host)
        self.host_broadcast_timer.start()

    def apply_channel_change(self):
        ch = self.input_channel.text().strip()
        if ch:
            self.current_channel = ch
            self.fs_bridge.broadcast_music("", "", 0, False, channel=self.current_channel, is_host=self.is_channel_host)
            self.lbl_sync_status.setText(f"Przełączono na kanał: {self.current_channel} MHz")

    def toggle_host_role(self):
        self.is_channel_host = not self.is_channel_host
        if self.is_channel_host:
            self.btn_host_toggle.setText("Rola: NADAJNIK (Host)")
            self.btn_host_toggle.setStyleSheet("background: #0284c7; color: white;")
            self.lbl_sync_status.setText(f"Jesteś HOSTEM kanału {self.current_channel} (FS przesyła Twoją muzykę reszcie)")
        else:
            self.btn_host_toggle.setText("Rola: ODBIORNIK (Słuchacz)")
            self.btn_host_toggle.setStyleSheet("background: #202634; color: #94a3b8;")
            self.lbl_sync_status.setText(f"Słuchasz kanału {self.current_channel} (Dźwięk leci przez radio FS)")

        self.apply_channel_change()

    def auto_broadcast_if_host(self):
        """Jeśli jesteśmy hostem, automatycznie pobieramy stan YouTube i synchronizujemy co 1 sekundę z serwerem FS."""
        if not self.is_channel_host:
            return

        current_url = self.yt_browser.url().toString()
        title = self.yt_browser.title().replace(" - YouTube Music", "").replace(" - YouTube", "").strip()
        if not current_url.startswith("http"):
            return

        js_code = """
        (function() {
            var v = document.querySelector('video');
            if (v) {
                return { pos: v.currentTime, playing: !v.paused };
            }
            return { pos: 0, playing: false };
        })();
        """
        def on_video_state(res):
            pos = 0.0
            playing = True
            if isinstance(res, dict):
                pos = float(res.get("pos", 0.0))
                playing = bool(res.get("playing", True))

            self.fs_bridge.broadcast_music(title, current_url, pos, playing, channel=self.current_channel, is_host=True)

        self.yt_page.runJavaScript(js_code, on_video_state)

    def toggle_autoffb(self):
        self.autoffb_enabled = not self.autoffb_enabled
        if self.autoffb_enabled:
            self.btn_toggle_autoffb.setText("Wstrzymaj FFB z Gry")
            self.lbl_ffb_auto_state.setText("Tryb Force Feedback: ffbEngine.compute (Aktywny)")
            self.lbl_ffb_auto_state.setStyleSheet("color: #38bdf8; font-weight: 600;")
        else:
            self.btn_toggle_autoffb.setText("Wznów FFB z Gry")
            self.lbl_ffb_auto_state.setText("Tryb Force Feedback: WSTRZYMANY")
            self.lbl_ffb_auto_state.setStyleSheet("color: #94a3b8; font-weight: 600;")
            self.device_manager.stop_force()

    def update_bottom_status_bar(self, connected, game_name=None):
        fs22_mod, fs25_mod = self.fs_bridge.check_installed_mods()
        any_mod_installed = fs22_mod or fs25_mod

        if connected:
            self.bottom_bar.setObjectName("BottomBarConnected")
            self.lbl_bottom_status.setText(f"✓ POŁĄCZONO Z {game_name} — Mostek osEngine aktywny (< 1 ms)")
        else:
            if not any_mod_installed:
                self.bottom_bar.setObjectName("BottomBarNoMod")
                self.lbl_bottom_status.setText("● BRAK ZAINSTALOWANYCH MODÓW (Wpisz 'make add_fs22' lub 'make add')")
            else:
                self.bottom_bar.setObjectName("BottomBarError")
                mod_info = []
                if fs22_mod:
                    mod_info.append("FS22")
                if fs25_mod:
                    mod_info.append("FS25")
                installed_str = " & ".join(mod_info)
                self.lbl_bottom_status.setText(f"✕ NIE UDAŁO SIĘ POŁĄCZYĆ — Sprawdzono: FS22, następnie FS25 (Wykryto mod dla: {installed_str}). Uruchom grę.")

        self.bottom_bar.setStyle(self.bottom_bar.style())

    def read_telemetry_loop(self):
        connected, data = self.fs_bridge.poll_telemetry()

        if connected and data:
            game = self.fs_bridge.active_game or "FS"
            self.lbl_conn_indicator.setText(f"● POŁĄCZONO: {game}")
            self.lbl_conn_indicator.setObjectName("UdpStatusOnline")
            self.lbl_conn_indicator.setStyle(self.lbl_conn_indicator.style())

            self.update_bottom_status_bar(True, game)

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

            # Przeliczenie FFB przez silnik ffbEngine i wysłanie przez osEngine
            if self.autoffb_enabled and not self.sim_timer.isActive():
                calculated_force = self.physics_engine.compute(data)
                self.device_manager.send_constant_force(calculated_force)

            # Obsługa synchronizacji muzyki multiplayer co do 1 sekundy
            if getattr(self, "auto_sync_enabled", False):
                music_url = data.get("musicUrl", "")
                music_pos = float(data.get("musicPos", 0.0))
                music_track = data.get("musicTrack", "")
                music_sender = data.get("musicSender", "")
                music_playing = bool(data.get("musicPlaying", False))

                if music_url and music_url.startswith("http"):
                    # Jeśli inny gracz zmienił utwór
                    if music_url != self.last_synced_url:
                        self.last_synced_url = music_url
                        self.last_synced_pos = music_pos
                        self.yt_browser.load(QUrl(music_url))
                        self.lbl_sync_status.setText(f"♪ Gracz '{music_sender}' włączył: {music_track}")
                    else:
                        # Synchronizacja czasu utworu (co do 1 sekundy)
                        if abs(music_pos - self.last_synced_pos) >= 1.0:
                            self.last_synced_pos = music_pos
                            js_sync = f"""
                            (function() {{
                                var v = document.querySelector('video');
                                if (v) {{
                                    if (Math.abs(v.currentTime - {music_pos}) > 1.2) {{
                                        v.currentTime = {music_pos};
                                    }}
                                    if ({'true' if music_playing else 'false'}) {{
                                        if (v.paused) v.play();
                                    }} else {{
                                        if (!v.paused) v.pause();
                                    }}
                                }}
                            }})();
                            """
                            self.yt_page.runJavaScript(js_sync)
                            self.lbl_sync_status.setText(f"♪ Wspólne Radio ({music_sender}): {music_track} [{music_pos:.0f}s]")
        else:
            self.lbl_conn_indicator.setText("● ROZŁĄCZONO")
            self.lbl_conn_indicator.setObjectName("UdpStatusOffline")
            self.lbl_conn_indicator.setStyle(self.lbl_conn_indicator.style())
            self.update_bottom_status_bar(False)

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

        lbl_presets_title = QLabel("10 Gotowych Scenariuszy")
        lbl_presets_title.setObjectName("SectionHeader")
        left_layout.addWidget(lbl_presets_title)

        self.preset_list = QListWidget()
        self.preset_list.setObjectName("PresetList")

        self.presets_data = [
            {"title": "1. Ciągnik na zaoranym polu", "terrain": "field", "speed": 12},
            {"title": "2. Ciągnik z kosiarką na łące (Grass)", "terrain": "grass", "speed": 18},
            {"title": "3. Tir z naczepą na autostradzie", "terrain": "asphalt", "speed": 90},
            {"title": "4. Tir na żwirowni (Gravel)", "terrain": "gravel", "speed": 40},
            {"title": "5. Tir na błotnistym polu", "terrain": "field", "speed": 15},
            {"title": "6. Auto terenowe (4x4 Gravel)", "terrain": "gravel", "speed": 35},
            {"title": "7. Osobówka w trasie ekspresowej", "terrain": "asphalt", "speed": 130},
            {"title": "8. Osobówka na drodze szutrowej", "terrain": "gravel", "speed": 65},
            {"title": "9. Kombajn podczas koszenia trawy", "terrain": "grass", "speed": 8},
            {"title": "10. Ciężki pług na glinie", "terrain": "field", "speed": 10},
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

        lbl_config_title = QLabel("Konfiguracja ffbEngine (terrain/grass.py, field.py itd.)")
        lbl_config_title.setObjectName("SectionHeader")
        right_layout.addWidget(lbl_config_title)

        grid = QGridLayout()
        grid.setSpacing(12)

        grid.addWidget(QLabel("Moduł nawierzchni:"), 0, 0)
        self.combo_terrain_module = QComboBox()
        self.combo_terrain_module.addItem("Trawa / Łąka (grass.py)", "grass")
        self.combo_terrain_module.addItem("Zaorane pole (field.py)", "field")
        self.combo_terrain_module.addItem("Gładki asfalt (asphalt.py)", "asphalt")
        self.combo_terrain_module.addItem("Szuter / Żwir (gravel.py)", "gravel")
        self.combo_terrain_module.currentIndexChanged.connect(self.on_terrain_module_changed)
        grid.addWidget(self.combo_terrain_module, 0, 1)

        grid.addWidget(QLabel("Prędkość testowa:"), 1, 0)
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
        grid.addLayout(speed_row, 1, 1)

        right_layout.addLayout(grid)

        # Telemetria HUD
        hud_card = QFrame()
        hud_card.setObjectName("SimDisplay")
        hud_layout = QGridLayout(hud_card)
        hud_layout.setContentsMargins(14, 12, 14, 12)
        hud_layout.setSpacing(14)

        lbl_hud1 = QLabel("Generowany Opór (ffbEngine)")
        lbl_hud1.setObjectName("SimMetricTitle")
        self.val_hud_resistance = QLabel("0.0 N")
        self.val_hud_resistance.setObjectName("SimMetricValue")

        lbl_hud2 = QLabel("Aktywna Klasa Nawierzchni")
        lbl_hud2.setObjectName("SimMetricTitle")
        self.val_hud_class = QLabel("FieldTerrain")
        self.val_hud_class.setObjectName("SimMetricValue")

        lbl_hud3 = QLabel("Sygnał wyjściowy osEngine")
        lbl_hud3.setObjectName("SimMetricTitle")
        self.val_hud_evdev = QLabel("0")
        self.val_hud_evdev.setObjectName("SimMetricValue")

        hud_layout.addWidget(lbl_hud1, 0, 0)
        hud_layout.addWidget(self.val_hud_resistance, 1, 0)
        hud_layout.addWidget(lbl_hud2, 0, 1)
        hud_layout.addWidget(self.val_hud_class, 1, 1)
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

    def on_terrain_module_changed(self):
        key = self.combo_terrain_module.currentData()
        self.physics_engine.set_terrain(key)
        self.val_hud_class.setText(self.physics_engine.active_terrain.__class__.__name__)

    def on_preset_selected(self, index):
        if index < 0 or index >= len(self.presets_data):
            return
        preset = self.presets_data[index]
        t_key = preset["terrain"]
        for idx in range(self.combo_terrain_module.count()):
            if self.combo_terrain_module.itemData(idx) == t_key:
                self.combo_terrain_module.setCurrentIndex(idx)
                break
        self.slider_speed.setValue(preset["speed"])

    def on_speed_changed(self, val):
        self.lbl_speed_val.setText(f"{val} km/h")
        self.manual_sim_speed = float(val)

    def toggle_terrain_simulation(self):
        if self.sim_timer.isActive():
            self.stop_terrain_simulation()
        else:
            self.sim_timer.start()
            self.btn_toggle_sim.setText("Symulacja AKTYWNA (Kliknij by wstrzymać)")

    def stop_terrain_simulation(self):
        self.sim_timer.stop()
        self.btn_toggle_sim.setText("Uruchom Symulację Terenu")
        self.device_manager.stop_force()
        self.val_hud_resistance.setText("0.0 N")
        self.val_hud_evdev.setText("0")

    def update_terrain_simulation(self):
        dummy_telemetry = {
            "speed": self.manual_sim_speed,
            "rpm": 1600.0,
            "slip": 0.05,
            "mass": 4.5
        }
        force = self.physics_engine.compute(dummy_telemetry, dt=0.02)
        self.device_manager.send_constant_force(force)

        self.val_hud_resistance.setText(f"{abs(force) / 400:.1f} N")
        self.val_hud_evdev.setText(str(force))

    def init_tab_constant(self):
        layout = QVBoxLayout(self.tab_constant)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        dev_card = QFrame()
        dev_card.setObjectName("Card")
        dev_layout = QVBoxLayout(dev_card)
        dev_layout.setContentsMargins(18, 16, 18, 16)
        dev_layout.setSpacing(12)

        dev_title = QLabel("Wybór urządzenia wejściowego (osEngine)")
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

    def init_tab_profiles(self):
        layout = QVBoxLayout(self.tab_profiles)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        card = QFrame()
        card.setObjectName("Card")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(18, 16, 18, 16)
        c_layout.setSpacing(14)

        title = QLabel("Profile symulatora & Efekty dynamiczne (ffbEngine Gain)")
        title.setObjectName("SectionHeader")
        c_layout.addWidget(title)

        grid = QGridLayout()
        grid.setSpacing(12)

        grid.addWidget(QLabel("Maksymalny kąt obrotu (st.):"), 0, 0)
        combo_deg = QComboBox()
        combo_deg.addItems(["900°", "1080°", "540°", "360°"])
        grid.addWidget(combo_deg, 0, 1)

        grid.addWidget(QLabel("Ogólne wzmocnienie FFB:"), 1, 0)
        slider_gain = QSlider(Qt.Horizontal)
        slider_gain.setRange(0, 200)
        slider_gain.setValue(100)
        slider_gain.valueChanged.connect(lambda v: setattr(self.physics_engine, "overall_gain", v / 100.0))
        grid.addWidget(slider_gain, 1, 1)

        grid.addWidget(QLabel("Wibracje silnika (Engine RPM):"), 2, 0)
        slider_vibe = QSlider(Qt.Horizontal)
        slider_vibe.setRange(0, 200)
        slider_vibe.setValue(100)
        slider_vibe.valueChanged.connect(lambda v: setattr(self.physics_engine, "engine_vibration_gain", v / 100.0))
        grid.addWidget(slider_vibe, 2, 1)

        c_layout.addLayout(grid)
        layout.addWidget(card)
        layout.addStretch()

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
        devices = self.device_manager.list_ffb_devices()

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
        # Aktualizacja logu diagnostycznego
        lines = [
            f"Menedżer urządzeń: {self.device_manager.__class__.__name__}",
            f"Ścieżka urządzenia: {path}",
            f"Mostek FS: {self.fs_bridge.__class__.__name__}",
            f"Dostępne moduły terenu: {list(self.physics_engine.terrains.keys())}",
            "-" * 40,
        ]
        self.console_info.setText("\n".join(lines))

    def toggle_connection(self):
        if getattr(self.device_manager, "device", None) or getattr(self.device_manager, "is_active", False):
            self.stop_terrain_simulation()
            self.device_manager.close()
            self.btn_connect.setText("Połącz")
        else:
            path = self.device_combo.currentData()
            if not path:
                return
            ok, msg = self.device_manager.open_device(path)
            if ok:
                self.btn_connect.setText("Rozłącz")
                self.update_diagnostics(path)

    def on_slider_changed(self, value):
        evdev_level = int((value / 100.0) * 32767)
        sign = "+" if value > 0 else ""
        self.lbl_value_badge.setText(f"{sign}{value} %  ({evdev_level})")

        if getattr(self.device_manager, "is_active", False) and not self.sim_timer.isActive() and not self.autoffb_enabled:
            self.apply_force()

    def apply_force(self):
        percent = self.slider_force.value()
        level = int((percent / 100.0) * 32767)
        self.device_manager.send_constant_force(level)

    def stop_force(self):
        self.device_manager.stop_force()
        self.slider_force.setValue(0)

    def closeEvent(self, event):
        self.stop_terrain_simulation()
        self.device_manager.close()
        self.fs_bridge.close()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    window = FFBMainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
