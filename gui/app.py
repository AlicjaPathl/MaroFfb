 #!/usr/bin/env python3
import sys
import os
import json
import math
import platform
import threading
from datetime import datetime

try:
    import psutil as _psutil
    _PSUTIL_OK = True
except ImportError:
    _psutil = None  # type: ignore
    _PSUTIL_OK = False

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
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
    QListWidgetItem,
    QLineEdit,
    QProgressBar,
    QFileDialog,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QMessageBox,
    QInputDialog,
    QCheckBox,
)

try:
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWebEngineCore import (
        QWebEngineProfile,
        QWebEnginePage,
        QWebEngineSettings,
    )
    WEBENGINE_AVAILABLE = True
except ImportError:
    QWebEngineView = None  # type: ignore
    QWebEngineProfile = None  # type: ignore
    QWebEnginePage = None  # type: ignore
    QWebEngineSettings = None  # type: ignore
    WEBENGINE_AVAILABLE = False

from ffbOs import get_device_manager
from ffbEngine import FFBPhysicsEngine
from ffbOs.game import FSBridge
from radioEngine.engine import RadioEngine
from radioEngine.broadcaster import RadioBroadcaster
from radioEngine.sync import RadioSyncState, RadioUDPServer
from radioEngine.ad_guard import RadioAdGuard as AdGuard
from radioEngine.audio_manager import RadioAudioManager
from radioEngine.js_injector import RadioJSInjector
from ffbOs.connect.discovery import GameDiscovery, GameEntry, GamePlatform
from ffbOs.connect.installer import ModInstaller, InstallStatus
from ffbOs.connect.protocol import MaroProtocol
from ffbOs.connect.version import APP_NAME, APP_VERSION, get_version_string
from ffbOs.connect.auto_updater import GitHubUpdater, UpdateInfo, install_first_run, is_installed, is_running_from_install_dir


class FFBMainWindow(QMainWindow):
    _sig_update_checked = Signal(object, bool)
    _sig_update_progress = Signal(int, str)
    _sig_update_finished = Signal(bool, str)
    _sig_ql_log = Signal(str)
    _sig_ql_compile_finished = Signal(bool, int, int)

    def __init__(self):
        super().__init__()
        # Inicjalizacja modularnych silników OS, FS i FFB
        self.device_manager = get_device_manager()
        self.fs_bridge = FSBridge(udp_port=49800)
        self.physics_engine = FFBPhysicsEngine()

        # Radio Engine
        self.radio_engine = RadioEngine(parent=self)
        self.radio_broadcaster = RadioBroadcaster(self.fs_bridge)

        # MaroRadio — synchronizacja P2P przez FS22 Lua
        self.radio_sync_state = RadioSyncState()
        self.radio_udp = RadioUDPServer(state=self.radio_sync_state, port=49801)
        self.radio_udp.on("radio_sync", self._on_udp_radio_sync)
        self.radio_udp.on("ad_pause", self._on_udp_ad_pause)
        self.radio_udp.on("ad_resume", self._on_udp_ad_resume)
        self.radio_udp.on("ping_ack", self._on_udp_ping_ack)
        self.radio_udp.start()
        self.ad_guard = AdGuard(udp_server=self.radio_udp, state=self.radio_sync_state)
        self.audio_manager = RadioAudioManager()
        # Banner reklamowy — widoczny/ukryty przez GUI
        self._ad_banner_visible = False

        # Connect Engine — wykrywanie gier, instalacja modów i auto-aktualizacje
        self.game_discovery = GameDiscovery()
        self.mod_installer = ModInstaller()
        self.maro_protocol = MaroProtocol()
        self.updater = GitHubUpdater(current_version=APP_VERSION, auto_update=True)
        self._pending_update: UpdateInfo | None = None
        self._discovered_games: list = []   # List[GameEntry]

        self._sig_update_checked.connect(self._on_update_checked_ui)
        self._sig_update_progress.connect(self._on_update_progress_ui)
        self._sig_update_finished.connect(self._on_update_finished_ui)
        self._sig_ql_log.connect(self._ql_append_log)
        self._sig_ql_compile_finished.connect(self._ql_on_compile_finished)

        # First-run install: jeśli nie jesteśmy zainstalowani w stałej lokalizacji, proponuj instalację
        if getattr(sys, "frozen", False) and not is_installed() and not is_running_from_install_dir():
            QTimer.singleShot(1000, self._prompt_first_run_install)

        self.autoffb_enabled = True
        self.manual_sim_speed = 30.0
        self.is_channel_host = True
        self.current_channel = "1.00"
        self.radio_mode = "HOST"  # "HOST" lub "CLIENT"
        self.last_synced_url = ""
        self.last_synced_pos = -1.0
        self._radio_browser_muted = False  # True = wyciszona przeglądarka YT (anty-pogłos)
        self._radio_auto_mute_active = False  # auto-wykryto Discord/Signal
        # Mapowanie kanał→nazwa_hosta (żeby zablokować 2. hosta na tym samym kanale)
        self._channel_host_registry: dict[str, str] = {}
        self.log_history = []
        self._seen_chat_keys = set()
        self._chat_scope = "group"
        self._last_bottom_state = None
        self._last_conn_state = None

        # Timery (uruchamiane dopiero po pełnej inicjalizacji UI)
        self.telemetry_timer = QTimer(self)
        self.telemetry_timer.setInterval(20)
        self.telemetry_timer.timeout.connect(self.read_telemetry_loop)

        self.sim_timer = QTimer(self)
        self.sim_timer.setInterval(20)
        self.sim_timer.timeout.connect(self.update_terrain_simulation)

        self.host_broadcast_timer = QTimer(self)
        self.host_broadcast_timer.setInterval(1000)
        self.host_broadcast_timer.timeout.connect(self._radio_broadcast_tick)

        # Timer do odpytywania stanu radia z Lua (co 1s)
        self.radio_state_timer = QTimer(self)
        self.radio_state_timer.setInterval(1000)
        self.radio_state_timer.timeout.connect(self._radio_poll_state)

        # Timer detekcji reklam w przeglądarce (co 1s)
        self.ad_guard_timer = QTimer(self)
        self.ad_guard_timer.setInterval(1000)
        self.ad_guard_timer.timeout.connect(self._ad_guard_tick)

        # Timer auto-mute Discord/Signal (co 3s)
        self.auto_mute_timer = QTimer(self)
        self.auto_mute_timer.setInterval(3000)
        self.auto_mute_timer.timeout.connect(self._radio_auto_mute_check)

        # Odtwarzanie scenariuszy po kompilacji QL (50 ms)
        self.ql_play_timer = QTimer(self)
        self.ql_play_timer.setInterval(50)
        self.ql_play_timer.timeout.connect(self._ql_play_tick)
        self._ql_round = 0
        self._ql_batch: list = []
        self._ql_scene_index = 0
        self._ql_scene_elapsed = 0.0
        self._ql_play_t = 0.0
        self._ql_busy = False
        self._ql_accepted = False

        self.init_ui()
        self._populate_ql_selectors()
        self.load_stylesheet()
        self._load_user_profile()
        self.refresh_devices()
        self._scan_games()
        self.update_bottom_status_bar(False)
        self.append_log(f"Aplikacja {APP_NAME} v{APP_VERSION} uruchomiona (FS22 & FS25).")

        self.telemetry_timer.start()
        self.host_broadcast_timer.start()
        self.radio_state_timer.start()
        self.ad_guard_timer.start()
        self.auto_mute_timer.start()

        # Automatyczne sprawdzenie aktualizacji na GitHub po starcie aplikacji
        QTimer.singleShot(2500, lambda: self._check_for_updates(silent=True))

        # Podepnij AdGuard do przeglądarki pierwszego slotu (jeśli WebEngine dostępny)
        if WEBENGINE_AVAILABLE and self.radio_engine.slots:
            first_slot = self.radio_engine.slots[0]
            if first_slot.page is not None:
                self.ad_guard.set_page(first_slot.page)
            self.ad_guard.on_track_change = self._on_radio_track_change
            self.ad_guard.on_ad_event = self._on_ad_event

    @staticmethod
    def _repolish(widget):
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    def _create_metric_tile(self, title_text: str, initial_value: str) -> tuple:
        tile = QFrame()
        tile.setObjectName("MetricTile")
        tile_layout = QVBoxLayout(tile)
        tile_layout.setContentsMargins(14, 12, 14, 12)
        tile_layout.setSpacing(4)

        lbl_title = QLabel(title_text)
        lbl_title.setObjectName("MetricTileLabel")
        lbl_val = QLabel(initial_value)
        lbl_val.setObjectName("MetricTileValue")

        tile_layout.addWidget(lbl_title)
        tile_layout.addWidget(lbl_val)
        return tile, lbl_val

    def init_ui(self):
        self.setWindowTitle("MaroFFB & Steering Wheel Studio — FS22 & FS25 Bridge")
        self.resize(1020, 760)
        self.setMinimumSize(860, 640)

        central_widget = QWidget()
        central_widget.setObjectName("CentralWidget")
        self.setCentralWidget(central_widget)

        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Content Area
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(24, 18, 24, 12)
        content_layout.setSpacing(14)

        # Header
        header_row = QHBoxLayout()
        header_row.setSpacing(12)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("MAROFFB STUDIO v1.0.0")
        title.setObjectName("TitleLabel")
        subtitle = QLabel("Force Feedback, Shifter Bridge, Radio Sync & Mod Installer (FS22 & FS25)")
        subtitle.setObjectName("SubtitleLabel")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header_row.addLayout(title_col)
        header_row.addStretch()

        backend_name = "Linux evdev" if platform.system() != "Windows" else "Windows DirectInput"
        self.lbl_platform_pill = QLabel(f"OS ENGINE: {backend_name}")
        self.lbl_platform_pill.setObjectName("VersionPill")
        header_row.addWidget(self.lbl_platform_pill, alignment=Qt.AlignVCenter)

        self.lbl_wheel_pill = QLabel("● KIEROWNICA: ROZŁĄCZONA")
        self.lbl_wheel_pill.setObjectName("WheelStatusPill")
        self.lbl_wheel_pill.setProperty("connected", "false")
        header_row.addWidget(self.lbl_wheel_pill, alignment=Qt.AlignVCenter)

        content_layout.addLayout(header_row)

        # Global Hardware Connection Bar (dostępny z każdej zakładki)
        hw_bar = QFrame()
        hw_bar.setObjectName("HardwareBar")
        hw_layout = QHBoxLayout(hw_bar)
        hw_layout.setContentsMargins(14, 10, 14, 10)
        hw_layout.setSpacing(10)

        lbl_hw = QLabel("KIEROWNICA FFB:")
        lbl_hw.setObjectName("SectionHeader")
        hw_layout.addWidget(lbl_hw)

        self.device_combo = QComboBox()
        self.device_combo.setMinimumWidth(260)
        hw_layout.addWidget(self.device_combo, stretch=1)

        self.btn_refresh = QPushButton("Odśwież")
        self.btn_refresh.setCursor(Qt.PointingHandCursor)
        self.btn_refresh.clicked.connect(self.refresh_devices)
        hw_layout.addWidget(self.btn_refresh)

        self.btn_connect = QPushButton("Połącz")
        self.btn_connect.setObjectName("PrimaryButton")
        self.btn_connect.setCursor(Qt.PointingHandCursor)
        self.btn_connect.clicked.connect(self.toggle_connection)
        hw_layout.addWidget(self.btn_connect)

        content_layout.addWidget(hw_bar)

        # Tabs Widget
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)

        self.tab_fs = QWidget()
        self.init_tab_fs()
        self.tabs.addTab(self.tab_fs, "Telemetria Gry (Live)")

        self.tab_radio = QWidget()
        self.init_tab_radio()
        self.tabs.addTab(self.tab_radio, "📻 RADIO")

        self.tab_chat = QWidget()
        self.init_tab_chat()
        self.tabs.addTab(self.tab_chat, "💬 Czat Graczy")

        self.tab_terrain = QWidget()
        self.init_tab_terrain()
        self.tabs.addTab(self.tab_terrain, "Silnik Terenu")

        self.tab_constant = QWidget()
        self.init_tab_constant()
        self.tabs.addTab(self.tab_constant, "Stałe FFB (Direct)")

        self.tab_profiles = QWidget()
        self.init_tab_profiles()
        self.tabs.addTab(self.tab_profiles, "Profile Symulatora")

        self.tab_installer = QWidget()
        self.init_tab_installer()
        self.tabs.addTab(self.tab_installer, "📦 Instalator (FS22 & FS25)")

        self.tab_diagnostics = QWidget()
        self.init_tab_diagnostics()
        self.tabs.addTab(self.tab_diagnostics, "Diagnostyka & Logi")

        self.tab_ql_compile = QWidget()
        self.init_tab_ql_compile()
        self.tabs.addTab(self.tab_ql_compile, "⚙️ Kompilacja QL")

        content_layout.addWidget(self.tabs, stretch=1)
        main_layout.addWidget(content_widget, stretch=1)

        # Dolny dynamiczny pasek stanu
        self.bottom_bar = QFrame()
        self.bottom_bar.setObjectName("BottomBarDefault")
        bottom_layout = QHBoxLayout(self.bottom_bar)
        bottom_layout.setContentsMargins(20, 9, 20, 9)

        self.lbl_bottom_status = QLabel("Inicjalizacja połączenia...")
        self.lbl_bottom_status.setObjectName("BottomBarText")
        bottom_layout.addWidget(self.lbl_bottom_status, stretch=1)

        self.lbl_bottom_wheel = QLabel("Urządzenie: Brak")
        self.lbl_bottom_wheel.setObjectName("BottomBarWheel")
        self.lbl_bottom_wheel.setProperty("connected", "false")
        bottom_layout.addWidget(self.lbl_bottom_wheel)

        main_layout.addWidget(self.bottom_bar)

    def init_tab_fs(self):
        layout = QVBoxLayout(self.tab_fs)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)

        card = QFrame()
        card.setObjectName("Card")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(18, 16, 18, 16)
        c_layout.setSpacing(14)

        header_row = QHBoxLayout()
        title = QLabel("Mostek Telemetrii Czasu Rzeczywistego (< 1 ms)")
        title.setObjectName("SectionHeader")
        header_row.addWidget(title)
        header_row.addStretch()

        self.lbl_conn_indicator = QLabel("● OCZEKIWANIE NA GRĘ")
        self.lbl_conn_indicator.setObjectName("UdpStatusOffline")
        header_row.addWidget(self.lbl_conn_indicator)
        c_layout.addLayout(header_row)

        grid = QGridLayout()
        grid.setSpacing(12)

        t1, self.val_fs_speed = self._create_metric_tile("Prędkość pojazdu", "0.0 km/h")
        t2, self.val_fs_rpm = self._create_metric_tile("Obroty silnika", "0 RPM")
        t3, self.val_fs_gear = self._create_metric_tile("Bieg w grze", "Luz (N)")
        t4, self.val_fs_splitter = self._create_metric_tile("Zakres Splittera", "+0")
        t5, self.val_fs_phys = self._create_metric_tile("Shifter fizyczny", "Neutral (N)")
        t6, self.val_fs_slip = self._create_metric_tile("Uślizg kół (Slip)", "0.0 %")
        t7, self.val_fs_steer = self._create_metric_tile("Kąt skrętu", "0.00")
        t8, self.val_fs_mass = self._create_metric_tile("Masa zestawu", "0.0 t")

        grid.addWidget(t1, 0, 0)
        grid.addWidget(t2, 0, 1)
        grid.addWidget(t3, 0, 2)
        grid.addWidget(t4, 0, 3)
        grid.addWidget(t5, 1, 0)
        grid.addWidget(t6, 1, 1)
        grid.addWidget(t7, 1, 2)
        grid.addWidget(t8, 1, 3)

        c_layout.addLayout(grid)

        # Wskaźnik siły FFB na żywo
        torque_row = QHBoxLayout()
        torque_row.setSpacing(12)
        lbl_torque = QLabel("WYJŚCIE FFB (LIVE):")
        lbl_torque.setObjectName("MutedLabel")
        torque_row.addWidget(lbl_torque)

        self.fs_torque_bar = QProgressBar()
        self.fs_torque_bar.setObjectName("TorqueBar")
        self.fs_torque_bar.setRange(0, 100)
        self.fs_torque_bar.setValue(0)
        self.fs_torque_bar.setFormat("0% (0)")
        torque_row.addWidget(self.fs_torque_bar, stretch=1)
        c_layout.addLayout(torque_row)

        # Panel rozkładu składowych FFB
        breakdown_card = QFrame()
        breakdown_card.setObjectName("TelemetryCard")
        bd_layout = QHBoxLayout(breakdown_card)
        bd_layout.setContentsMargins(14, 8, 14, 8)
        bd_layout.setSpacing(18)

        bd_title = QLabel("Składowe FFB:")
        bd_title.setObjectName("MutedLabel")
        bd_layout.addWidget(bd_title)

        self.lbl_ffb_terrain = QLabel("Nawierzchnia:   0")
        self.lbl_ffb_terrain.setObjectName("ValueBadge")
        bd_layout.addWidget(self.lbl_ffb_terrain)

        self.lbl_ffb_engine = QLabel("Silnik RPM:   0")
        self.lbl_ffb_engine.setObjectName("ValueBadge")
        bd_layout.addWidget(self.lbl_ffb_engine)

        self.lbl_ffb_centering = QLabel("Centrowanie:  0")
        self.lbl_ffb_centering.setObjectName("ValueBadge")
        bd_layout.addWidget(self.lbl_ffb_centering)

        self.lbl_ffb_damper = QLabel("Tłumik:       0")
        self.lbl_ffb_damper.setObjectName("ValueBadge")
        bd_layout.addWidget(self.lbl_ffb_damper)

        self.lbl_ffb_shift = QLabel("Zmiana biegu: 0")
        self.lbl_ffb_shift.setObjectName("ValueBadge")
        bd_layout.addWidget(self.lbl_ffb_shift)

        bd_layout.addStretch()
        c_layout.addWidget(breakdown_card)

        # Szybka regulacja centrowania kierownicy i nawierzchni na głównym ekranie
        quick_ffb_card = QFrame()
        quick_ffb_card.setObjectName("TelemetryCard")
        qf_layout = QHBoxLayout(quick_ffb_card)
        qf_layout.setContentsMargins(14, 10, 14, 10)
        qf_layout.setSpacing(14)

        lbl_fs_center = QLabel("Siła centrowania kierownicy:")
        lbl_fs_center.setObjectName("MutedLabel")
        qf_layout.addWidget(lbl_fs_center)

        self.slider_fs_centering = QSlider(Qt.Horizontal)
        self.slider_fs_centering.setRange(0, 200)
        self.slider_fs_centering.setValue(100)
        self.slider_fs_centering.setMinimumWidth(140)
        self.slider_fs_centering.valueChanged.connect(self._on_centering_gain_changed)
        qf_layout.addWidget(self.slider_fs_centering, stretch=1)

        self.lbl_fs_centering_badge = QLabel("100 %")
        self.lbl_fs_centering_badge.setObjectName("ValueBadge")
        self.lbl_fs_centering_badge.setFixedWidth(72)
        self.lbl_fs_centering_badge.setAlignment(Qt.AlignCenter)
        qf_layout.addWidget(self.lbl_fs_centering_badge)

        lbl_fs_terr = QLabel("Nawierzchnia (.ql):")
        lbl_fs_terr.setObjectName("MutedLabel")
        qf_layout.addWidget(lbl_fs_terr)

        self.combo_fs_terrain = QComboBox()
        self.combo_fs_terrain.currentIndexChanged.connect(self._on_fs_terrain_changed)
        qf_layout.addWidget(self.combo_fs_terrain)

        lbl_fs_veh = QLabel("Pojazd (.ql):")
        lbl_fs_veh.setObjectName("MutedLabel")
        qf_layout.addWidget(lbl_fs_veh)

        self.combo_fs_vehicle = QComboBox()
        self.combo_fs_vehicle.currentIndexChanged.connect(self._on_vehicle_changed)
        qf_layout.addWidget(self.combo_fs_vehicle)

        c_layout.addWidget(quick_ffb_card)

        opt_box = QFrame()
        opt_box.setObjectName("TelemetryCard")
        opt_layout = QHBoxLayout(opt_box)
        opt_layout.setContentsMargins(14, 10, 14, 10)

        self.lbl_ffb_auto_state = QLabel("Tryb Force Feedback: ffbEngine.compute (Aktywny)")
        self.lbl_ffb_auto_state.setObjectName("FfbActiveLabel")
        opt_layout.addWidget(self.lbl_ffb_auto_state)
        opt_layout.addStretch()

        self.btn_toggle_autoffb = QPushButton("Wstrzymaj FFB z Gry")
        self.btn_toggle_autoffb.setObjectName("StopButton")
        self.btn_toggle_autoffb.setCursor(Qt.PointingHandCursor)
        self.btn_toggle_autoffb.clicked.connect(self.toggle_autoffb)
        opt_layout.addWidget(self.btn_toggle_autoffb)

        c_layout.addWidget(opt_box)
        layout.addWidget(card)



    def init_tab_chat(self):
        """Zakładka CZAT — czat grupowy (wszyscy) i gospodarstwa (farma) z nickami z gry."""
        layout = QVBoxLayout(self.tab_chat)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        top_card = QFrame()
        top_card.setObjectName("Card")
        t_layout = QHBoxLayout(top_card)
        t_layout.setContentsMargins(16, 10, 16, 10)
        t_layout.setSpacing(10)

        lbl_title = QLabel("💬 Czat Multiplayer (FS22 & FS25)")
        lbl_title.setObjectName("SectionHeader")
        t_layout.addWidget(lbl_title)
        t_layout.addStretch()

        self.lbl_chat_identity = QLabel("Gracz: — | Gospodarstwo: —")
        self.lbl_chat_identity.setObjectName("ValueBadge")
        t_layout.addWidget(self.lbl_chat_identity)
        layout.addWidget(top_card)

        scope_row = QHBoxLayout()
        scope_row.setSpacing(10)

        self.btn_chat_group = QPushButton("🌍 Czat Grupowy (Wszyscy)")
        self.btn_chat_group.setObjectName("PrimaryButton")
        self.btn_chat_group.setCursor(Qt.PointingHandCursor)
        self.btn_chat_group.clicked.connect(lambda: self._set_chat_scope("group"))
        scope_row.addWidget(self.btn_chat_group)

        self.btn_chat_farm = QPushButton("🚜 Czat Gospodarstwa (Farma)")
        self.btn_chat_farm.setObjectName("PresetChip")
        self.btn_chat_farm.setCursor(Qt.PointingHandCursor)
        self.btn_chat_farm.clicked.connect(lambda: self._set_chat_scope("farm"))
        scope_row.addWidget(self.btn_chat_farm)

        scope_row.addStretch()
        layout.addLayout(scope_row)

        self.chat_view = QTextEdit()
        self.chat_view.setReadOnly(True)
        self.chat_view.setPlaceholderText("Brak wiadomości. Wpisz wiadomość poniżej, aby wysłać ją przez mod FS...")
        layout.addWidget(self.chat_view, stretch=1)

        input_row = QHBoxLayout()
        input_row.setSpacing(10)

        self.input_chat_msg = QLineEdit()
        self.input_chat_msg.setPlaceholderText("Napisz wiadomość do graczy (Enter wysyła)...")
        self.input_chat_msg.returnPressed.connect(self._send_chat_message)
        input_row.addWidget(self.input_chat_msg, stretch=1)

        btn_send = QPushButton("Wyślij")
        btn_send.setObjectName("PrimaryButton")
        btn_send.setCursor(Qt.PointingHandCursor)
        btn_send.clicked.connect(self._send_chat_message)
        input_row.addWidget(btn_send)

        layout.addLayout(input_row)

    def _set_chat_scope(self, scope: str):
        self._chat_scope = scope
        if scope == "group":
            self.btn_chat_group.setObjectName("PrimaryButton")
            self.btn_chat_farm.setObjectName("PresetChip")
        else:
            self.btn_chat_group.setObjectName("PresetChip")
            self.btn_chat_farm.setObjectName("PrimaryButton")
        self._repolish(self.btn_chat_group)
        self._repolish(self.btn_chat_farm)

    def _send_chat_message(self):
        text = self.input_chat_msg.text().strip()
        if not text:
            return
        self.input_chat_msg.clear()
        self.fs_bridge.send_chat_message(self._chat_scope, text)

    def _poll_chat_tick(self):
        messages = self.fs_bridge.poll_chat_messages()
        if not messages or not hasattr(self, "chat_view"):
            return
        for msg in messages:
            key = (msg.get("ts"), msg.get("scope"), msg.get("sender"), msg.get("text"))
            if key in self._seen_chat_keys:
                continue
            self._seen_chat_keys.add(key)
            scope = msg.get("scope", "group")
            sender = msg.get("sender", "Gracz")
            farm_name = msg.get("farmName", "")
            text = msg.get("text", "")
            badge = "[GRUPA]" if scope == "group" else f"[FARMA {farm_name or msg.get('farmId', '')}]"
            color = "#38bdf8" if scope == "group" else "#4ade80"
            self.chat_view.append(
                f'<span style="color:{color};font-weight:bold;">{badge}</span> '
                f'<b>{sender}:</b> {text}'
            )

    def init_tab_radio(self):
        """Zakładka RADIO — hostuj kanał (pobieraj muzykę z YT i wysyłaj do FS) lub słuchaj."""
        layout = QVBoxLayout(self.tab_radio)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        # ── Górny pasek: kanał + rola ──
        channel_card = QFrame()
        channel_card.setObjectName("Card")
        ch_layout = QHBoxLayout(channel_card)
        ch_layout.setContentsMargins(16, 12, 16, 12)
        ch_layout.setSpacing(10)

        lbl_ch_icon = QLabel("📻 KANAŁ:")
        lbl_ch_icon.setObjectName("SectionHeader")
        ch_layout.addWidget(lbl_ch_icon)

        self.input_channel = QLineEdit("1.00")
        self.input_channel.setObjectName("ChannelInput")
        self.input_channel.setFixedWidth(78)
        self.input_channel.setAlignment(Qt.AlignCenter)
        self.input_channel.setInputMask("9.99")
        self.input_channel.returnPressed.connect(self._radio_apply_channel)
        ch_layout.addWidget(self.input_channel)

        self.btn_set_channel = QPushButton("Ustaw")
        self.btn_set_channel.setObjectName("NavBtn")
        self.btn_set_channel.setCursor(Qt.PointingHandCursor)
        self.btn_set_channel.clicked.connect(self._radio_apply_channel)
        ch_layout.addWidget(self.btn_set_channel)

        for freq in ["1.00", "1.50", "2.00", "3.00"]:
            chip = QPushButton(freq)
            chip.setObjectName("PresetChip")
            chip.setCursor(Qt.PointingHandCursor)
            chip.clicked.connect(lambda checked=False, f=freq: self._radio_select_preset(f))
            ch_layout.addWidget(chip)

        ch_layout.addSpacing(14)

        # Przycisk roli: HOST / CLIENT
        self.btn_radio_mode = QPushButton("🎙️ NADAJNIK (Host)")
        self.btn_radio_mode.setObjectName("RadioHostButton")
        self.btn_radio_mode.setCursor(Qt.PointingHandCursor)
        self.btn_radio_mode.clicked.connect(self._radio_toggle_mode)
        ch_layout.addWidget(self.btn_radio_mode)

        ch_layout.addStretch()

        self.lbl_radio_status = QLabel("Gotowy — wybierz kanał i tryb")
        self.lbl_radio_status.setObjectName("SyncStatusLabel")
        ch_layout.addWidget(self.lbl_radio_status)

        layout.addWidget(channel_card)

        # ── Pasek stanu połączenia z modem FS ──
        conn_card = QFrame()
        conn_card.setObjectName("RadioConnCard")
        conn_layout = QHBoxLayout(conn_card)
        conn_layout.setContentsMargins(16, 8, 16, 8)
        conn_layout.setSpacing(10)

        self.lbl_radio_conn = QLabel("● SPRAWDZANIE POŁĄCZENIA Z MODEM FS...")
        self.lbl_radio_conn.setObjectName("RadioConnLabel")
        conn_layout.addWidget(self.lbl_radio_conn)

        conn_layout.addStretch()

        self.lbl_radio_track = QLabel("")
        self.lbl_radio_track.setObjectName("RadioTrackLabel")
        conn_layout.addWidget(self.lbl_radio_track)

        layout.addWidget(conn_card)

        # ── Główny panel: HOST = zarządzanie kontami | CLIENT = status odbiornika ──
        self.radio_host_panel = QWidget()
        self._init_radio_host_panel()

        self.radio_client_panel = QWidget()
        self._init_radio_client_panel()

        self.radio_host_panel.setVisible(True)
        self.radio_client_panel.setVisible(False)

        layout.addWidget(self.radio_host_panel)
        layout.addWidget(self.radio_client_panel)

        # ── Wspólna przeglądarka YT Music (widoczna dla Hosta i Klienta, sterowana przez Pythona) ──
        if WEBENGINE_AVAILABLE:
            default_slot = self.radio_engine.slots[0]
            default_slot.create_browser()
            default_slot.load_yt_music()
            self.radio_browser_container = QWidget()
            self.radio_browser_layout = QVBoxLayout(self.radio_browser_container)
            self.radio_browser_layout.setContentsMargins(0, 0, 0, 0)
            if default_slot.browser is not None:
                self.radio_browser_layout.addWidget(default_slot.browser)

            # ── Pasek anty-pogłos ──
            mute_bar = QFrame()
            mute_bar.setObjectName("Card")
            mute_layout = QHBoxLayout(mute_bar)
            mute_layout.setContentsMargins(14, 6, 14, 6)
            mute_layout.setSpacing(10)

            # Wskaźnik auto-mute (zielony/czerwony)
            self.lbl_mute_indicator = QLabel("🟢 Anty-pogłos: NIEAKTYWNY")
            self.lbl_mute_indicator.setObjectName("RadioConnLabel")
            mute_layout.addWidget(self.lbl_mute_indicator)

            self.btn_radio_mute = QPushButton("🎙️ Wycisz przeglądarkę (anty-pogłos Discord/Signal)")
            self.btn_radio_mute.setObjectName("PresetChip")
            self.btn_radio_mute.setCursor(Qt.PointingHandCursor)
            self.btn_radio_mute.setCheckable(True)
            self.btn_radio_mute.setChecked(False)
            self.btn_radio_mute.clicked.connect(self._radio_toggle_browser_mute)
            mute_layout.addWidget(self.btn_radio_mute)

            lbl_mute_hint = QLabel(
                "Auto: Discord/Signal aktywne → wycisza przeglądarkę. "
                "Synchronizacja JS nadal działa — muzyka nie trafia do mikrofonu."
            )
            lbl_mute_hint.setObjectName("MutedLabel")
            lbl_mute_hint.setWordWrap(True)
            mute_layout.addWidget(lbl_mute_hint, stretch=1)

            self.radio_browser_layout.addWidget(mute_bar)
            layout.addWidget(self.radio_browser_container, stretch=1)
        else:
            fallback_card = QFrame()
            fallback_card.setObjectName("Card")
            fb_layout = QVBoxLayout(fallback_card)
            fb_layout.setContentsMargins(24, 36, 24, 36)
            fb_layout.setSpacing(14)
            fb_layout.setAlignment(Qt.AlignCenter)

            fb_title = QLabel("Wbudowana przeglądarka YouTube Music niedostępna")
            fb_title.setObjectName("SectionHeader")
            fb_title.setAlignment(Qt.AlignCenter)
            fb_layout.addWidget(fb_title)

            fb_desc = QLabel(
                "Moduł QtWebEngineWidgets nie jest zainstalowany w bieżącym środowisku Pythona.\n"
                "Zainstaluj pakiet 'PySide6-Addons', aby korzystać z wbudowanego odtwarzacza YT Music,\n"
                "lub otwórz YouTube Music w zewnętrznej przeglądarce."
            )
            fb_desc.setAlignment(Qt.AlignCenter)
            fb_desc.setWordWrap(True)
            fb_layout.addWidget(fb_desc)

            btn_open_ext = QPushButton("Otwórz YouTube Music w przeglądarce")
            btn_open_ext.setObjectName("PrimaryButton")
            btn_open_ext.setCursor(Qt.PointingHandCursor)
            btn_open_ext.clicked.connect(
                lambda: QDesktopServices.openUrl(QUrl("https://music.youtube.com/library/playlists"))
            )
            fb_layout.addWidget(btn_open_ext, alignment=Qt.AlignCenter)
            layout.addWidget(fallback_card, stretch=1)

    def _init_radio_host_panel(self):
        """Panel HOST: przyciski broadcast + zarządzanie kontami YT."""
        layout = QVBoxLayout(self.radio_host_panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # Akcje hosta
        action_card = QFrame()
        action_card.setObjectName("Card")
        a_layout = QHBoxLayout(action_card)
        a_layout.setContentsMargins(14, 10, 14, 10)
        a_layout.setSpacing(10)

        self.btn_start_broadcast = QPushButton("🔊 Nadawaj Radio")
        self.btn_start_broadcast.setObjectName("SuccessButton")
        self.btn_start_broadcast.setCursor(Qt.PointingHandCursor)
        self.btn_start_broadcast.clicked.connect(self._radio_start_broadcast)
        a_layout.addWidget(self.btn_start_broadcast)

        self.btn_stop_broadcast = QPushButton("⏹ Zatrzymaj Nadawanie")
        self.btn_stop_broadcast.setObjectName("StopButton")
        self.btn_stop_broadcast.setCursor(Qt.PointingHandCursor)
        self.btn_stop_broadcast.setEnabled(False)
        self.btn_stop_broadcast.clicked.connect(self._radio_stop_broadcast)
        a_layout.addWidget(self.btn_stop_broadcast)

        a_layout.addStretch()

        # Zarządzanie kontami / slotami
        lbl_accounts = QLabel("Konta YT:")
        lbl_accounts.setObjectName("MutedLabel")
        a_layout.addWidget(lbl_accounts)

        self.combo_radio_accounts = QComboBox()
        self.combo_radio_accounts.setMinimumWidth(160)
        self._refresh_radio_accounts_combo()
        a_layout.addWidget(self.combo_radio_accounts)

        self.btn_add_account = QPushButton("+ Dodaj konto")
        self.btn_add_account.setObjectName("PresetChip")
        self.btn_add_account.setCursor(Qt.PointingHandCursor)
        self.btn_add_account.clicked.connect(self._radio_add_account)
        a_layout.addWidget(self.btn_add_account)

        self.btn_remove_account = QPushButton("— Usuń")
        self.btn_remove_account.setObjectName("PresetChip")
        self.btn_remove_account.setCursor(Qt.PointingHandCursor)
        self.btn_remove_account.clicked.connect(self._radio_remove_account)
        a_layout.addWidget(self.btn_remove_account)

        layout.addWidget(action_card)

    def _init_radio_client_panel(self):
        """Panel CLIENT: kompaktowy odbiornik — okładka, tytuł, czas, głośność, przyciski klienta."""
        layout = QVBoxLayout(self.radio_client_panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # ── Górna karta: info o aktualnym utworze ──
        info_card = QFrame()
        info_card.setObjectName("Card")
        info_layout = QHBoxLayout(info_card)
        info_layout.setContentsMargins(14, 10, 14, 10)
        info_layout.setSpacing(14)

        # Okładka (placeholder, zmieniana JS-em via AdGuard)
        self.lbl_client_cover = QLabel("🎵")
        self.lbl_client_cover.setFixedSize(56, 56)
        self.lbl_client_cover.setAlignment(Qt.AlignCenter)
        self.lbl_client_cover.setObjectName("ClientCoverArt")
        info_layout.addWidget(self.lbl_client_cover)

        # Tytuł + host + kanał (strona lewa)
        meta_col = QVBoxLayout()
        meta_col.setSpacing(2)

        self.lbl_client_track = QLabel("Oczekiwanie na transmisję hosta...")
        self.lbl_client_track.setObjectName("RadioClientTrack")
        self.lbl_client_track.setWordWrap(True)
        meta_col.addWidget(self.lbl_client_track)

        self.lbl_client_host = QLabel("Host: —")
        self.lbl_client_host.setObjectName("MutedLabel")
        meta_col.addWidget(self.lbl_client_host)

        self.lbl_client_channel = QLabel("📻 Kanał: 1.00 MHz")
        self.lbl_client_channel.setObjectName("RadioClientChannel")
        meta_col.addWidget(self.lbl_client_channel)

        info_layout.addLayout(meta_col, stretch=1)

        # Pozycja + czas (prawa strona)
        time_col = QVBoxLayout()
        time_col.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self.lbl_client_pos = QLabel("0:00")
        self.lbl_client_pos.setObjectName("ClientTimeLabel")
        self.lbl_client_pos.setAlignment(Qt.AlignRight)
        time_col.addWidget(self.lbl_client_pos)

        self.lbl_client_ping = QLabel("Ping: — ms")
        self.lbl_client_ping.setObjectName("MutedLabel")
        self.lbl_client_ping.setAlignment(Qt.AlignRight)
        time_col.addWidget(self.lbl_client_ping)

        info_layout.addLayout(time_col)
        layout.addWidget(info_card)

        # ── Dolna karta: przyciski klienta ──
        ctrl_card = QFrame()
        ctrl_card.setObjectName("Card")
        ctrl_layout = QHBoxLayout(ctrl_card)
        ctrl_layout.setContentsMargins(14, 8, 14, 8)
        ctrl_layout.setSpacing(10)

        # Pauza lokalna (tylko lokalnie, host wycofa za chwilę)
        self.btn_client_pause = QPushButton("⏸ Pauza")
        self.btn_client_pause.setObjectName("PresetChip")
        self.btn_client_pause.setCursor(Qt.PointingHandCursor)
        self.btn_client_pause.setCheckable(True)
        self.btn_client_pause.clicked.connect(self._radio_client_local_pause)
        ctrl_layout.addWidget(self.btn_client_pause)

        # Re-sync ręczny
        btn_resync = QPushButton("🔄 Synchronizuj")
        btn_resync.setObjectName("NavBtn")
        btn_resync.setCursor(Qt.PointingHandCursor)
        btn_resync.clicked.connect(self._radio_client_force_resync)
        ctrl_layout.addWidget(btn_resync)

        ctrl_layout.addSpacing(14)

        # Głośność (suwak 0–100)
        lbl_vol = QLabel("🔊")
        lbl_vol.setObjectName("MutedLabel")
        ctrl_layout.addWidget(lbl_vol)

        self.slider_client_volume = QSlider(Qt.Horizontal)
        self.slider_client_volume.setRange(0, 100)
        self.slider_client_volume.setValue(80)
        self.slider_client_volume.setFixedWidth(110)
        self.slider_client_volume.setObjectName("VolumeSlider")
        self.slider_client_volume.valueChanged.connect(self._radio_client_set_volume)
        ctrl_layout.addWidget(self.slider_client_volume)

        ctrl_layout.addSpacing(14)

        # Zmień kanał (tylko klient zmienia swój kanał, nie muzykę)
        lbl_ch = QLabel("Kanał:")
        lbl_ch.setObjectName("MutedLabel")
        ctrl_layout.addWidget(lbl_ch)

        self.input_client_channel = QLineEdit("1.00")
        self.input_client_channel.setObjectName("ChannelInput")
        self.input_client_channel.setFixedWidth(68)
        self.input_client_channel.setAlignment(Qt.AlignCenter)
        self.input_client_channel.returnPressed.connect(self._radio_client_change_channel)
        ctrl_layout.addWidget(self.input_client_channel)

        btn_ch = QPushButton("OK")
        btn_ch.setObjectName("PresetChip")
        btn_ch.setCursor(Qt.PointingHandCursor)
        btn_ch.clicked.connect(self._radio_client_change_channel)
        ctrl_layout.addWidget(btn_ch)

        ctrl_layout.addSpacing(14)

        # Zmień hosta (odłącz od aktualnego i szukaj nowego na kanale)
        btn_switch_host = QPushButton("🔀 Zmień hosta")
        btn_switch_host.setObjectName("PresetChip")
        btn_switch_host.setCursor(Qt.PointingHandCursor)
        btn_switch_host.clicked.connect(self._radio_client_switch_host)
        ctrl_layout.addWidget(btn_switch_host)

        ctrl_layout.addStretch()

        # Otwórz YT Music ręcznie
        btn_yt_login = QPushButton("🔑 YT Music")
        btn_yt_login.setObjectName("PresetChip")
        btn_yt_login.setCursor(Qt.PointingHandCursor)
        btn_yt_login.clicked.connect(
            lambda: self.radio_engine.slots[0].load_yt_music() if self.radio_engine.slots else None
        )
        ctrl_layout.addWidget(btn_yt_login)

        layout.addWidget(ctrl_card)

    # ── Akcje Radio ──

    def _radio_select_preset(self, freq: str):
        self.input_channel.setText(freq)
        self._radio_apply_channel()

    def _radio_apply_channel(self):
        ch = self.input_channel.text().strip()
        if ch:
            self.current_channel = ch
            # Zasada: 1 kanał = max 1 host. Jeśli na kanale już nadaje inny host, zmuś do bycia klientem
            if self.radio_mode == "HOST":
                active_host = self.radio_sync_state.host_name if self.radio_sync_state.channel == ch else ""
                if active_host and not self.is_channel_host:
                    self.append_log(f"UWAGA: Kanał {ch} MHz ma już aktywnego hosta '{active_host}'. Przełączono w tryb ODBIORNIKA.")
                    self.radio_mode = "CLIENT"
                    self.is_channel_host = False
                    self.btn_radio_mode.setText("📡 ODBIORNIK (Client)")
                    self.btn_radio_mode.setObjectName("RadioClientButton")
                    self.radio_host_panel.setVisible(False)
                    self.radio_client_panel.setVisible(True)
                    self._repolish(self.btn_radio_mode)

            role_txt = "NADAJNIK" if self.radio_mode == "HOST" else "ODBIORNIK"
            self.lbl_radio_status.setText(f"Kanał: {self.current_channel} MHz ({role_txt})")
            self.lbl_client_channel.setText(f"Kanał: {self.current_channel} MHz")
            self.radio_broadcaster.send_channel_announce(
                self.current_channel, self.radio_mode == "HOST"
            )
            self.append_log(f"Radio przełączone na kanał {self.current_channel} MHz ({role_txt}).")

    def _radio_toggle_mode(self):
        """Przełączanie między HOST a CLIENT.
        Zasada: 1 kanał = maksymalnie 1 host!
        Tylko host może zmieniać muzykę. Reszta dopasowuje się do hosta (nigdy na odwrót).
        """
        if self.radio_mode == "HOST":
            # Zatrzymaj ewentualny broadcast
            self._radio_stop_broadcast()
            self.radio_mode = "CLIENT"
            self.is_channel_host = False
            self.last_synced_url = ""
            self.last_synced_pos = -1.0
            self.btn_radio_mode.setText("📡 ODBIORNIK (Client)")
            self.btn_radio_mode.setObjectName("RadioClientButton")
            self.radio_host_panel.setVisible(False)
            self.radio_client_panel.setVisible(True)
            self.lbl_radio_status.setText(f"Słuchasz kanału {self.current_channel} MHz")
            self.append_log("Radio przełączone w tryb ODBIORNIKA (dopasowujesz się do hosta).")
        else:
            # Sprawdź czy kanał nie jest już hostowany przez innego gracza
            active_host = self.radio_sync_state.host_name if self.radio_sync_state.channel == self.current_channel else ""
            if active_host and not self.is_channel_host:
                QMessageBox.warning(
                    self,
                    "Kanał zajęty (1 Kanał = 1 Host)",
                    f"Kanał {self.current_channel} MHz jest już zajęty przez hosta '{active_host}'.\n\n"
                    "Zasady MaroRadio:\n"
                    "• 1 kanał = maksymalnie 1 host (nie więcej)!\n"
                    "• Tylko host ma uprawnienia do zmiany i pauzowania muzyki.\n"
                    "• Wszyscy pozostali gracze dopasowują się do hosta."
                )
                return

            self.radio_mode = "HOST"
            self.is_channel_host = True
            self.btn_radio_mode.setText("🎙️ NADAJNIK (Host)")
            self.btn_radio_mode.setObjectName("RadioHostButton")
            self.radio_host_panel.setVisible(True)
            self.radio_client_panel.setVisible(False)
            self.lbl_radio_status.setText(f"Nadajesz na kanale {self.current_channel} MHz")
            self.append_log("Radio przełączone w tryb NADAJNIKA (jesteś jedynym hostem kanału).")
        self._repolish(self.btn_radio_mode)
        self._radio_apply_channel()

    def _radio_start_broadcast(self):
        """Sprawdza połączenie z modem FS i rozpoczyna nadawanie."""
        ch = self.current_channel

        # Zasada: 1 kanał = 1 host (nie więcej!)
        active_host = self.radio_sync_state.host_name if self.radio_sync_state.channel == ch else ""
        if active_host and not self.is_channel_host:
            QMessageBox.warning(
                self,
                "Błąd nadawania (1 Kanał = 1 Host)",
                f"Nie można rozpocząć nadawania: na kanale {ch} MHz nadaje już host '{active_host}'!\n"
                "Tylko host ma prawo zmieniać i nadawać muzykę. Reszta dopasowuje się jako odbiorcy."
            )
            return

        if not self.radio_engine.can_host(ch):
            # Może kanał jest już hostowany lub brak wolnych slotów
            if self.radio_engine.is_channel_hosted(ch):
                self.append_log(f"BŁĄD: Kanał {ch} jest już hostowany. Zatrzymaj go najpierw.")
            else:
                self.append_log("BŁĄD: Brak wolnych kont YT. Dodaj konto, aby hostować kolejny kanał.")
            return

        # Sprawdź połączenie z FS
        conn = self.radio_broadcaster.check_connection()
        if conn == self.radio_broadcaster.STATE_NO_MOD:
            self.lbl_radio_conn.setText("● BRAK MODU FS22/FS25 — Użyj zakładki 'Instalator (FS22 & FS25)'")
            self.lbl_radio_conn.setObjectName("RadioConnError")
            self._repolish(self.lbl_radio_conn)
            self.append_log("UWAGA: Nie wykryto modu MaroFFB w grze. Nadawanie mimo to rozpoczęte.")

        slot = self.radio_engine.start_hosting(ch)
        if slot is None:
            self.append_log("BŁĄD: Nie udało się uruchomić nadawania (problem z przeglądarką).")
            return

        # Pokaż przeglądarkę slotu
        self._radio_show_slot_browser(slot)

        self.btn_start_broadcast.setEnabled(False)
        self.btn_stop_broadcast.setEnabled(True)
        self.lbl_radio_conn.setText(f"● NADAWANIE na kanale {ch} MHz")
        self.lbl_radio_conn.setObjectName("RadioConnBroadcasting")
        self._repolish(self.lbl_radio_conn)
        self.append_log(f"Rozpoczęto nadawanie na kanale {ch} MHz (konto: {slot.profile_name}).")

    def _radio_stop_broadcast(self):
        """Zatrzymuje nadawanie na bieżącym kanale."""
        ch = self.current_channel
        if self.radio_engine.is_channel_hosted(ch):
            self.radio_engine.stop_hosting(ch)
            self.append_log(f"Zatrzymano nadawanie na kanale {ch} MHz.")

        self.btn_start_broadcast.setEnabled(True)
        self.btn_stop_broadcast.setEnabled(False)
        self.lbl_radio_conn.setText("● NADAWANIE ZATRZYMANE")
        self.lbl_radio_conn.setObjectName("RadioConnLabel")
        self._repolish(self.lbl_radio_conn)
        self.lbl_radio_track.setText("")

    def _radio_show_slot_browser(self, slot):
        """Pokazuje przeglądarkę danego slotu w panelu hosta."""
        if not WEBENGINE_AVAILABLE or not hasattr(self, "radio_browser_layout"):
            return
        # Usuń obecne widgety z kontenera
        while self.radio_browser_layout.count():
            item = self.radio_browser_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)

        if slot.browser is not None:
            self.radio_browser_layout.addWidget(slot.browser)
        if slot.page is not None:
            self.ad_guard.set_page(slot.page)

    def _radio_add_account(self):
        """Dodaje nowe konto YT (nowy slot z osobnym profilem przeglądarki)."""
        idx = len(self.radio_engine.slots) + 1
        name = f"Konto_{idx}"
        slot = self.radio_engine.add_account(name)
        self._refresh_radio_accounts_combo()
        self.append_log(f"Dodano nowe konto YT: '{name}'. Możesz hostować dodatkowy kanał.")

    def _radio_remove_account(self):
        """Usuwa zaznaczone konto YT (nie można usunąć jedynego)."""
        idx = self.combo_radio_accounts.currentIndex()
        if idx < 0:
            return
        if len(self.radio_engine.slots) <= 1:
            self.append_log("UWAGA: Nie można usunąć jedynego konta YT.")
            return
        name = self.radio_engine.slots[idx].profile_name
        if self.radio_engine.remove_account(idx):
            self._refresh_radio_accounts_combo()
            self.append_log(f"Usunięto konto YT: '{name}'.")

    def _refresh_radio_accounts_combo(self):
        """Odświeża listę kont w combo box."""
        self.combo_radio_accounts.clear()
        for slot in self.radio_engine.slots:
            status = f" [📡 {slot.channel}]" if slot.is_hosting else " [Wolne]"
            self.combo_radio_accounts.addItem(f"{slot.profile_name}{status}")

    def _radio_broadcast_tick(self):
        """Wywoływane co 1s — cykliczne wysyłanie stanu muzyki z hosta do FS."""
        if self.radio_mode != "HOST":
            return

        active_slot = self.radio_engine.get_active_slot()
        if active_slot is None:
            return

        def _on_status(state: str, track: str, pos: float, playing: bool):
            if state == self.radio_broadcaster.STATE_NO_MOD:
                self.lbl_radio_conn.setText("● BRAK MODU FS — Muzyka nie trafia do gry")
                self.lbl_radio_conn.setObjectName("RadioConnError")
            elif state == self.radio_broadcaster.STATE_BROADCASTING:
                self.lbl_radio_conn.setText(f"● NADAWANIE AKTYWNE — kanał {self.current_channel} MHz")
                self.lbl_radio_conn.setObjectName("RadioConnBroadcasting")
                play_sym = "▶" if playing else "⏸"
                self.lbl_radio_track.setText(f"{play_sym} {track} [{pos:.0f}s]")
            elif state == self.radio_broadcaster.STATE_WAITING:
                self.lbl_radio_conn.setText("● OCZEKIWANIE NA GRĘ — Mod zainstalowany, uruchom grę")
                self.lbl_radio_conn.setObjectName("RadioConnWaiting")
            self._repolish(self.lbl_radio_conn)

            # Wyślij też komendę radio_state do Lua przez fs_bridge (nowy protokół)
            live_url = self.radio_broadcaster.last_url or self.radio_sync_state.url
            if state in (self.radio_broadcaster.STATE_BROADCASTING, self.radio_broadcaster.STATE_WAITING):
                self.fs_bridge.send_radio_command(
                    "radio_state",
                    channel=self.current_channel,
                    track=track,
                    url=live_url,
                    pos_ms=round(pos * 1000),
                    playing=playing,
                    isHost=True,
                )

        self.radio_broadcaster.broadcast_tick(
            active_slot, self.current_channel, on_status=_on_status
        )

    def _radio_poll_state(self):
        """Co 1s odczytuje stan radia i czatu z Lua i aktualizuje GUI."""
        self._poll_chat_tick()
        state = self.fs_bridge.poll_radio_state()
        if state is None:
            return

        pkt_type = state.get("type", "")
        if pkt_type != "radio_sync":
            return

        channel = str(state.get("channel", "1.00"))
        track = str(state.get("track", ""))
        url = str(state.get("url", ""))
        pos_ms = float(state.get("pos_ms", 0.0))
        playing = bool(state.get("playing", False))
        host_name = str(state.get("host", ""))
        is_host = bool(state.get("isHost", False))
        is_ad = bool(state.get("ad", False))
        ad_by = str(state.get("adBy", ""))
        ad_rem_ms = float(state.get("adRemainingMs", 0.0))

        # Aktualizuj stan synchronizacji
        self.radio_sync_state.update_from_sync(url, track, pos_ms, playing, host_name, channel)
        self.radio_sync_state.host_name = host_name

        # Aktualizuj UI panelu klienta
        if hasattr(self, "lbl_client_track"):
            if track:
                play_sym = "▶" if playing else "⏸"
                self.lbl_client_track.setText(f"{play_sym} {track}")
            else:
                self.lbl_client_track.setText("Brak audycji — oczekiwanie na hosta...")
            if host_name:
                self.lbl_client_host.setText(f"Host: {host_name}")
            else:
                self.lbl_client_host.setText("Host: —")
            pos_s = int(pos_ms / 1000)
            self.lbl_client_pos.setText(f"Pozycja: {pos_s}s | Ping offset: {self.radio_sync_state.ping_offset_ms:.0f} ms")
            self.lbl_client_channel.setText(f"Kanał: {channel} MHz")

        # Reklama
        if is_ad and not self._ad_banner_visible:
            self._show_ad_banner(ad_by, ad_rem_ms)
            self.ad_guard.pause_playback()
        elif not is_ad and self._ad_banner_visible:
            self._hide_ad_banner()
            self.ad_guard.resume_at(pos_ms + self.radio_sync_state.ping_offset_ms)

        # Aktualizuj status połączenia radia w trybie CLIENT (nie nadpisuj bannera reklamy)
        if self.radio_mode == "CLIENT" and not self._ad_banner_visible and hasattr(self, "lbl_radio_conn"):
            if url:
                self.lbl_radio_conn.setText(f"● ODBIORNIK AKTYWNY — kanał {channel} MHz (steruje YT)")
                self.lbl_radio_conn.setObjectName("RadioConnBroadcasting")
            else:
                self.lbl_radio_conn.setText(f"● POŁĄCZONO Z GRĄ — oczekiwanie na transmisję hosta ({channel} MHz)")
                self.lbl_radio_conn.setObjectName("RadioConnWaiting")
            self._repolish(self.lbl_radio_conn)

        # Automatyczne odtwarzanie u klienta (Python steruje wbudowanym YT Music)
        if url and self.radio_mode == "CLIENT" and WEBENGINE_AVAILABLE:
            self._radio_client_sync_playback(url, pos_ms, playing)

    @staticmethod
    def _build_yt_sync_js(target_sec: float, playing: bool, max_drift_sec: float = 0.5) -> str:
        """Buduje skrypt JS synchronizujący pozycję i stan odtwarzania w YT Music.

        max_drift_sec=0  → zawsze seekuje (używane przy zmianie URL)
        max_drift_sec>0  → seekuje tylko gdy drift przekracza próg (domyślnie 0.5 s)

        Gdy host gra (playing=True), klient ZAWSZE wznawia odtwarzanie —
        ręczna pauza po stronie klienta jest natychmiast korygowana przy
        kolejnym ticku (co 1 s).
        """
        play_flag = "true" if playing else "false"
        return f"""
        (function() {{
            var v = document.querySelector('video');
            if (!v) return;
            var drift = Math.abs(v.currentTime - {target_sec:.3f});
            if ({max_drift_sec:.3f} <= 0 || drift > {max_drift_sec:.3f}) {{
                v.currentTime = {target_sec:.3f};
            }}
            if ({play_flag}) {{
                // Wymuszaj wznowienie nawet jeśli klient ręcznie pauzował
                if (v.paused || v.ended) {{
                    var btn = document.querySelector(
                        'ytmusic-player-bar #play-pause-button, #play-pause-button, .ytp-play-button'
                    );
                    if (btn) btn.click();
                    v.play().catch(function(){{}});
                }}
            }} else {{
                if (!v.paused) v.pause();
            }}
        }})();
        """

    def _radio_client_sync_playback(self, url: str, pos_ms: float, playing: bool):
        """Synchronizuje odtwarzanie YT u klienta z danymi od hosta (Python steruje playerem)."""
        if not self.radio_engine.slots:
            return
        slot = self.radio_engine.slots[0]
        if slot.browser is None:
            slot.create_browser()
            if slot.browser is not None and hasattr(self, "radio_browser_layout"):
                self.radio_browser_layout.addWidget(slot.browser)
            if slot.page is not None:
                self.ad_guard.set_page(slot.page)

        if slot.page is None:
            return

        target_sec = max(0.0, (pos_ms + self.radio_sync_state.ping_offset_ms) / 1000.0)

        # Załaduj URL jeśli się zmienił — seek od razu po załadowaniu strony
        if url != self.last_synced_url:
            self.last_synced_url = url
            self.last_synced_pos = pos_ms / 1000.0
            # Zastosuj muting jeśli aktywny
            if WEBENGINE_AVAILABLE and slot.page is not None:
                slot.page.setAudioMuted(self._radio_browser_muted)
            slot.browser.load(QUrl(url))
            QTimer.singleShot(
                2800,
                lambda: slot.page and slot.page.runJavaScript(
                    self._build_yt_sync_js(target_sec, playing, max_drift_sec=0.0)
                ),
            )
        else:
            # Drift 0.5 s — klient nie może manualnie pauzować/seekować,
            # bo przy każdym ticku (1 s) host wymusi powrót do właściwego miejsca
            slot.page.runJavaScript(self._build_yt_sync_js(target_sec, playing, max_drift_sec=0.5))

    def _radio_toggle_browser_mute(self):
        """Wycisza / odkłącza audio przeglądarki YT Music (anty-pogłos Discord/Signal).

        Gdy włączone:
        - Przeglądarka YT Music gra cicho (Chromium audio muted)
        - Synchronizacja pozycji i pauz NADAL działa (JS injection)
        - Muzyka nie trafia do mikrofonu i nie powoduje pogłosu

        Gdy wyłączone:
        - Normalne odtwarzanie przez głośniki / słuchawki
        """
        self._radio_browser_muted = self.btn_radio_mute.isChecked()
        label = "🔇 Przeglądarka wyciszona (anty-pogłos aktywny)" if self._radio_browser_muted \
            else "🎙️ Wycisz przeglądarkę (anty-pogłos Discord/Signal)"
        self.btn_radio_mute.setText(label)
        self.btn_radio_mute.setObjectName("StopButton" if self._radio_browser_muted else "PresetChip")
        self._repolish(self.btn_radio_mute)

        # Zastosuj na wszystkich otwartych slotach
        for slot in self.radio_engine.slots:
            if slot.page is not None:
                slot.page.setAudioMuted(self._radio_browser_muted)

        state = "WYCISZONO przeglądarkę YT (anty-pogłos)" if self._radio_browser_muted \
            else "Dźwięk przeglądarki YT WŁĄCZONY"
        self.append_log(f"Radio: {state}")

    def _ad_guard_tick(self):
        """Co 1s sprawdza reklamę w przeglądarce (HOST i CLIENT)."""
        self.ad_guard.set_host(self.radio_mode == "HOST")
        self.ad_guard.tick()

    def _radio_auto_mute_check(self):
        """Co 3s sprawdza uruchomione aplikacje głosowe (Discord/Signal) i automatycznie wycisza przeglądarkę YT,
        dzięki czemu muzyka nie trafia do mikrofonu i nie powoduje echa/pogłosu na kanale głosowym.
        Synchronizacja JS nadal działa w tle w 100%.
        """
        if not hasattr(self, "audio_manager"):
            return
        detected = self.audio_manager.detect_active_voice_apps()
        if detected:
            apps_str = ", ".join(detected)
            if not self._radio_auto_mute_active:
                self._radio_auto_mute_active = True
                self.append_log(f"🎙️ Auto-Mute: Wykryto aplikację głosową ({apps_str}) — automatycznie wyciszono przeglądarkę YT (brak pogłosu).")

            # Automatycznie wycisz dźwięk przeglądarki jeśli nie jest jeszcze wyciszona
            if not self._radio_browser_muted:
                self._radio_browser_muted = True
                if hasattr(self, "btn_radio_mute"):
                    self.btn_radio_mute.setChecked(True)
                    self.btn_radio_mute.setText(f"🔇 Wyciszono automatycznie ({apps_str})")
                    self.btn_radio_mute.setObjectName("StopButton")
                    self._repolish(self.btn_radio_mute)
                for slot in self.radio_engine.slots:
                    if slot.page is not None:
                        slot.page.setAudioMuted(True)
        else:
            if self._radio_auto_mute_active:
                self._radio_auto_mute_active = False
                self.append_log("🎙️ Auto-Mute: Aplikacje głosowe nieaktywne — przywrócono dźwięk przeglądarki.")
                self._radio_browser_muted = False
                if hasattr(self, "btn_radio_mute"):
                    self.btn_radio_mute.setChecked(False)
                    self.btn_radio_mute.setText("🎙️ Wycisz przeglądarkę (anty-pogłos Discord/Signal)")
                    self.btn_radio_mute.setObjectName("PresetChip")
                    self._repolish(self.btn_radio_mute)
                for slot in self.radio_engine.slots:
                    if slot.page is not None:
                        slot.page.setAudioMuted(False)

    def _radio_client_local_pause(self):
        """Lokalna pauza/wznowienie odtwarzacza po stronie klienta."""
        if not hasattr(self, "radio_engine") or not self.radio_engine.slots:
            return
        slot = self.radio_engine.slots[0]
        if slot.page is None:
            return
        is_paused = self.btn_client_pause.isChecked() if hasattr(self, "btn_client_pause") else False
        js = "var v = document.querySelector('video'); if (v) { v.pause(); }" if is_paused else "var v = document.querySelector('video'); if (v) { v.play().catch(function(){}); }"
        slot.page.runJavaScript(js)
        if hasattr(self, "btn_client_pause"):
            self.btn_client_pause.setText("▶ Wznów" if is_paused else "⏸ Pauza")

    def _radio_client_force_resync(self):
        """Wymusza natychmiastową synchronizację z pozycją hosta (próg driftu = 0)."""
        if self.radio_mode != "CLIENT":
            return
        url = self.radio_sync_state.url or self.last_synced_url
        pos_ms = self.radio_sync_state.get_current_pos_ms()
        playing = self.radio_sync_state.is_playing
        if url and WEBENGINE_AVAILABLE and self.radio_engine.slots:
            slot = self.radio_engine.slots[0]
            if slot.page is not None:
                target_sec = max(0.0, pos_ms / 1000.0)
                slot.page.runJavaScript(self._build_yt_sync_js(target_sec, playing, max_drift_sec=0.0))
                self.append_log(f"Radio: Wymuszono synchronizację klienta ({target_sec:.1f} s).")

    def _radio_client_set_volume(self, val: int):
        """Ustawia głośność odtwarzacza po stronie klienta (0–100%)."""
        if hasattr(self, "lbl_client_vol"):
            self.lbl_client_vol.setText(f"{val}%")
        if hasattr(self, "radio_engine") and self.radio_engine.slots:
            slot = self.radio_engine.slots[0]
            if slot.page is not None:
                vol_float = max(0.0, min(1.0, val / 100.0))
                js = f"var v = document.querySelector('video'); if (v) {{ v.volume = {vol_float:.2f}; }}"
                slot.page.runJavaScript(js)

    def _radio_client_change_channel(self):
        """Dostrojenie odbiornika klienta do wybranego kanału."""
        if hasattr(self, "input_client_channel"):
            ch = self.input_client_channel.text().strip()
            if ch:
                self.current_channel = ch
                self.radio_sync_state.channel = ch
                if hasattr(self, "lbl_client_channel"):
                    self.lbl_client_channel.setText(f"Kanał: {ch} MHz")
                self.append_log(f"Radio (Klient): Dostrojono odbiornik do kanału {ch} MHz.")

    def _radio_client_switch_host(self):
        """Odłącza od aktualnego hosta i wyszukuje nowego nadawcę na kanale."""
        self.radio_sync_state.host_name = ""
        self.radio_sync_state.url = ""
        self.last_synced_url = ""
        if hasattr(self, "lbl_client_host"):
            self.lbl_client_host.setText("Host: Szukanie...")
        self.append_log("Radio (Klient): Odłączono od hosta — wyszukiwanie transmisji...")

    def _on_radio_track_change(self, title: str, url: str, pos_ms: float, playing: bool):
        """Callback AdGuard — zmiana tytułu/URL."""
        self.radio_sync_state.url = url
        self.radio_sync_state.track_name = title
        if hasattr(self, "lbl_radio_track"):
            sym = "▶" if playing else "⏸"
            self.lbl_radio_track.setText(f"{sym} {title}")

    def _on_ad_event(self, event: str, duration_ms: float):
        """Callback AdGuard — start/koniec reklamy."""
        if event == "start":
            # Wyślij do Lua przez plik
            self.fs_bridge.send_radio_command(
                "ad_start",
                channel=self.current_channel,
                duration_ms=duration_ms,
            )
            self._show_ad_banner("Ty", duration_ms)
            self.append_log(f"⚠️ Reklama wykryta! Powiadamianie graczy ({duration_ms/1000:.0f}s).")
        elif event == "end":
            # Wyślij RESUME z aktualną pozycją muzyki
            current_pos = self.radio_sync_state.get_current_pos_ms()
            self.fs_bridge.send_radio_command(
                "ad_resume",
                channel=self.current_channel,
                pos_ms=current_pos,
            )
            self._hide_ad_banner()
            self.append_log("✅ Reklama zakończona. Wysłano RESUME do wszystkich graczy.")

    def _show_ad_banner(self, by: str, duration_ms: float):
        """Pokazuje banner o reklamie w zakładce Radio."""
        self._ad_banner_visible = True
        dur_s = int(duration_ms / 1000)
        if hasattr(self, "lbl_radio_conn"):
            self.lbl_radio_conn.setText(
                f"⚠️ REKLAMA u gracza '{by}' ({dur_s}s) — wszyscy pauzy..."
            )
            self.lbl_radio_conn.setObjectName("RadioConnError")
            self._repolish(self.lbl_radio_conn)
        self.append_log(f"📢 Reklama: gracz '{by}' ma reklamę ({dur_s}s). Muzyka wstrzymana.")

    def _hide_ad_banner(self):
        """Chowa banner reklamowy."""
        self._ad_banner_visible = False
        active = self.radio_engine.get_active_slot()
        if hasattr(self, "lbl_radio_conn"):
            if active:
                self.lbl_radio_conn.setText(f"● NADAWANIE AKTYWNE — kanał {self.current_channel} MHz")
                self.lbl_radio_conn.setObjectName("RadioConnBroadcasting")
            else:
                self.lbl_radio_conn.setText("● GOTOWY")
                self.lbl_radio_conn.setObjectName("RadioConnLabel")
            self._repolish(self.lbl_radio_conn)

    def _on_udp_radio_sync(self, pkt: dict, addr):
        """Callback gdy RadioUDPServer otrzyma radio_sync z Lua przez UDP."""
        self.radio_sync_state.update_from_sync(
            url=pkt.get("url", ""),
            track_name=pkt.get("track", ""),
            pos_ms=float(pkt.get("pos_ms", 0.0)),
            is_playing=bool(pkt.get("playing", False)),
            host_name=pkt.get("host", ""),
            channel=pkt.get("channel", "1.00"),
        )
        if hasattr(self, "lbl_client_track"):
            track = pkt.get("track", "")
            if track:
                play_sym = "▶" if pkt.get("playing", False) else "⏸"
                self.lbl_client_track.setText(f"{play_sym} {track}")
            host_name = pkt.get("host", "")
            if host_name:
                self.lbl_client_host.setText(f"Host: {host_name}")
            else:
                self.lbl_client_host.setText("Host: —")
            pos_ms = float(pkt.get("pos_ms", 0.0))
            pos_s = int(pos_ms / 1000)
            self.lbl_client_pos.setText(f"Pozycja: {pos_s}s | Ping offset: {self.radio_sync_state.ping_offset_ms:.0f} ms")
            self.lbl_client_channel.setText(f"Kanał: {pkt.get('channel', '1.00')} MHz")

    def _on_udp_ad_pause(self, pkt: dict, addr):
        """Callback gdy RadioUDPServer otrzyma ad_pause z Lua przez UDP."""
        if not self._ad_banner_visible:
            self._show_ad_banner(pkt.get("by", "?"), float(pkt.get("duration_ms", 30000)))
            self.ad_guard.pause_playback()

    def _on_udp_ad_resume(self, pkt: dict, addr):
        """Callback gdy RadioUDPServer otrzyma ad_resume z Lua przez UDP."""
        if self._ad_banner_visible:
            self._hide_ad_banner()
            self.ad_guard.resume_at(float(pkt.get("pos_ms", 0.0)))

    def _on_udp_ping_ack(self, pkt: dict, addr):
        """Callback gdy RadioUDPServer otrzyma ping_ack z Lua przez UDP."""
        pass  # ping offset is already updated inside RadioUDPServer._dispatch

    def toggle_autoffb(self):
        self.autoffb_enabled = not self.autoffb_enabled
        if self.autoffb_enabled:
            self.btn_toggle_autoffb.setText("Wstrzymaj FFB z Gry")
            self.btn_toggle_autoffb.setObjectName("StopButton")
            self.lbl_ffb_auto_state.setText("Tryb Force Feedback: ffbEngine.compute (Aktywny)")
            self.lbl_ffb_auto_state.setObjectName("FfbActiveLabel")
            self.append_log("Wznowiono automatyczny Force Feedback z telemetrii gry.")
        else:
            self.btn_toggle_autoffb.setText("Wznów FFB z Gry")
            self.btn_toggle_autoffb.setObjectName("SuccessButton")
            self.lbl_ffb_auto_state.setText("Tryb Force Feedback: WSTRZYMANY")
            self.lbl_ffb_auto_state.setObjectName("FfbPausedLabel")
            self.device_manager.stop_force()
            self.fs_torque_bar.setValue(0)
            self.fs_torque_bar.setFormat("0% (WSTRZYMANY)")
            self.append_log("Wstrzymano Force Feedback z gry.")

        self._repolish(self.btn_toggle_autoffb)
        self._repolish(self.lbl_ffb_auto_state)

    def update_bottom_status_bar(self, connected: bool, game_name: str = None):
        fs22_mod, fs25_mod = self.fs_bridge.check_installed_mods()
        state_key = (connected, game_name, fs22_mod, fs25_mod)
        if state_key == self._last_bottom_state:
            return
        self._last_bottom_state = state_key

        any_mod_installed = fs22_mod or fs25_mod
        if connected:
            self.bottom_bar.setObjectName("BottomBarConnected")
            self.lbl_bottom_status.setText(
                f"✓ POŁĄCZONO Z {game_name} — Mostek FSBridge aktywny (< 1 ms)"
            )
        elif not any_mod_installed:
            self.bottom_bar.setObjectName("BottomBarNoMod")
            self.lbl_bottom_status.setText(
                "● BRAK ZAINSTALOWANYCH MODÓW (FS22 / FS25) — Użyj zakładki Instalator lub 'python build.py install'"
            )
        else:
            self.bottom_bar.setObjectName("BottomBarError")
            mod_info = []
            if fs22_mod:
                mod_info.append("FS22")
            if fs25_mod:
                mod_info.append("FS25")
            installed_str = " & ".join(mod_info)
            self.lbl_bottom_status.setText(
                f"● OCZEKIWANIE NA GRĘ — Wykryto mod: {installed_str}. Uruchom grę i wsiądź do pojazdu."
            )

        self._repolish(self.bottom_bar)

    def read_telemetry_loop(self):
        connected, data = self.fs_bridge.poll_telemetry()

        if connected and data:
            game = self.fs_bridge.active_game or "FS22"
            if self._last_conn_state != (True, game):
                self._last_conn_state = (True, game)
                self.lbl_conn_indicator.setText(f"● POŁĄCZONO: {game}")
                self.lbl_conn_indicator.setObjectName("UdpStatusOnline")
                self._repolish(self.lbl_conn_indicator)
                self.append_log(f"Połączono z telemetrią gry {game}.")

            self.update_bottom_status_bar(True, game)

            speed = float(data.get("speed", 0.0))
            rpm = int(float(data.get("rpm", 0)))
            gear = int(data.get("gear", 0))
            phys = int(data.get("physGear", 0))
            splitter = int(data.get("splitter", 0))
            slip = float(data.get("slip", 0.0))
            steer = float(data.get("steer", 0.0))
            mass = float(data.get("mass", 0.0))

            self.val_fs_speed.setText(f"{speed:.1f} km/h")
            self.val_fs_rpm.setText(f"{rpm} RPM")
            self.val_fs_gear.setText(f"Bieg {gear}" if gear > 0 else "Luz (N)")
            self.val_fs_splitter.setText(f"+{splitter}")
            self.val_fs_phys.setText(f"Pozycja {phys}" if phys > 0 else "Neutral (N)")
            self.val_fs_slip.setText(f"{slip * 100:.1f} %")
            self.val_fs_steer.setText(f"{steer:+.2f}")
            self.val_fs_mass.setText(f"{mass:.1f} t")

            player_name = str(data.get("playerName", "") or "")
            farm_name = str(data.get("farmName", "") or "")
            farm_id = int(data.get("farmId", 0) or 0)
            if player_name and hasattr(self, "lbl_chat_identity"):
                farm_disp = farm_name if farm_name else (f"ID {farm_id}" if farm_id > 0 else "Brak")
                self.lbl_chat_identity.setText(f"Gracz: {player_name} | Gospodarstwo: {farm_disp}")

            # Przeliczenie FFB przez silnik ffbEngine i wysłanie przez ffbOs
            if self.autoffb_enabled and not self.sim_timer.isActive():
                calculated_force = self.physics_engine.apply_to_device(self.device_manager, data)
                pct = int((abs(calculated_force) / 32767.0) * 100)
                self.fs_torque_bar.setValue(pct)
                self.fs_torque_bar.setFormat(f"{pct}% ({calculated_force:+d})")

                # Aktualizacja rozkładu składowych FFB
                bd = self.physics_engine.get_last_breakdown()
                if hasattr(self, 'lbl_ffb_terrain'):
                    self.lbl_ffb_terrain.setText(f"Nawierzchnia: {bd['terrain']:+d}")
                    self.lbl_ffb_engine.setText(f"Silnik RPM:   {bd['engine']:+d}")
                    self.lbl_ffb_centering.setText(f"Centrowanie:  {bd['centering']:+d}")
                    self.lbl_ffb_damper.setText(f"Tłumik:       {bd['damper']:+d}")
                    self.lbl_ffb_shift.setText(f"Zmiana biegu: {bd['shift']:+d}")

            # Synchronizacja muzyki w trybie ODBIORNIKA (gdy nie jesteśmy hostem)
            if not self.is_channel_host:
                music_url = str(data.get("musicUrl", "") or "")
                music_pos = float(data.get("musicPos", 0.0))
                music_track = str(data.get("musicTrack", "") or "")
                music_sender = str(data.get("musicSender") or data.get("musicHost") or "Host")
                music_playing = bool(data.get("musicPlaying", False))
                music_channel = str(data.get("channel", "") or "")

                # Zaktualizuj etykiety w panelu klienta
                if music_track:
                    self.lbl_client_track.setText(f"♪ {music_track}")
                if music_sender:
                    self.lbl_client_host.setText(f"Host: {music_sender}")
                if music_pos > 0:
                    self.lbl_client_pos.setText(f"Pozycja: {music_pos:.0f}s")
                if music_channel:
                    self.lbl_client_channel.setText(f"Kanał: {music_channel} MHz")

                # Natychmiastowa zmiana utworu z telemetrii (ciągła synchronizacja pozycji co 1s w _radio_poll_state)
                if music_url.startswith("http") and music_url != self.last_synced_url and WEBENGINE_AVAILABLE:
                    self._radio_client_sync_playback(music_url, music_pos * 1000.0, music_playing)
        else:
            if self._last_conn_state != (False, None):
                self._last_conn_state = (False, None)
                self.lbl_conn_indicator.setText("● OCZEKIWANIE NA GRĘ")
                self.lbl_conn_indicator.setObjectName("UdpStatusOffline")
                self._repolish(self.lbl_conn_indicator)
                self.fs_torque_bar.setValue(0)
                self.fs_torque_bar.setFormat("0% (0)")
            self.update_bottom_status_bar(False)

    def init_tab_terrain(self):
        main_tab_layout = QHBoxLayout(self.tab_terrain)
        main_tab_layout.setContentsMargins(16, 16, 16, 16)
        main_tab_layout.setSpacing(16)

        left_panel = QFrame()
        left_panel.setObjectName("Card")
        left_panel.setFixedWidth(300)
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
            {"title": "2. Ciągnik z kosiarką na łące", "terrain": "grass", "speed": 18},
            {"title": "3. Tir z naczepą na autostradzie", "terrain": "asphalt", "speed": 90},
            {"title": "4. Tir na żwirowni (Gravel)", "terrain": "gravel", "speed": 40},
            {"title": "5. Tir na błotnistym polu", "terrain": "field", "speed": 15},
            {"title": "6. Auto terenowe (4x4 Szuter)", "terrain": "gravel", "speed": 35},
            {"title": "7. Osobówka na trasie ekspresowej", "terrain": "asphalt", "speed": 130},
            {"title": "8. Osobówka na drodze szutrowej", "terrain": "gravel", "speed": 65},
            {"title": "9. Kombajn podczas koszenia trawy", "terrain": "grass", "speed": 8},
            {"title": "10. Ciężki pług na glinie", "terrain": "field", "speed": 10},
        ]

        for p in self.presets_data:
            self.preset_list.addItem(QListWidgetItem(p["title"]))

        self.preset_list.currentRowChanged.connect(self.on_preset_selected)
        left_layout.addWidget(self.preset_list)
        main_tab_layout.addWidget(left_panel)

        right_panel = QFrame()
        right_panel.setObjectName("Card")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(20, 18, 20, 18)
        right_layout.setSpacing(16)

        lbl_config_title = QLabel("Konfiguracja Symulatora Terenu (ffbEngine)")
        lbl_config_title.setObjectName("SectionHeader")
        right_layout.addWidget(lbl_config_title)

        grid = QGridLayout()
        grid.setSpacing(12)

        grid.addWidget(QLabel("Moduł nawierzchni (.ql):"), 0, 0)
        self.combo_terrain_module = QComboBox()
        self.combo_terrain_module.currentIndexChanged.connect(self.on_terrain_module_changed)
        grid.addWidget(self.combo_terrain_module, 0, 1)

        grid.addWidget(QLabel("Profil pojazdu (.ql):"), 1, 0)
        self.combo_vehicle_module = QComboBox()
        self.combo_vehicle_module.currentIndexChanged.connect(self._on_vehicle_changed)
        grid.addWidget(self.combo_vehicle_module, 1, 1)

        grid.addWidget(QLabel("Prędkość testowa:"), 2, 0)
        speed_row = QHBoxLayout()
        self.slider_speed = QSlider(Qt.Horizontal)
        self.slider_speed.setRange(0, 160)
        self.slider_speed.setValue(30)
        self.slider_speed.valueChanged.connect(self.on_speed_changed)
        speed_row.addWidget(self.slider_speed, stretch=1)

        self.lbl_speed_val = QLabel("30 km/h")
        self.lbl_speed_val.setObjectName("ValueBadge")
        self.lbl_speed_val.setFixedWidth(86)
        self.lbl_speed_val.setAlignment(Qt.AlignCenter)
        speed_row.addWidget(self.lbl_speed_val)
        grid.addLayout(speed_row, 2, 1)

        right_layout.addLayout(grid)

        hud_card = QFrame()
        hud_card.setObjectName("SimDisplay")
        hud_layout = QGridLayout(hud_card)
        hud_layout.setContentsMargins(14, 12, 14, 12)
        hud_layout.setSpacing(14)

        lbl_hud1 = QLabel("Generowany Opór")
        lbl_hud1.setObjectName("SimMetricTitle")
        self.val_hud_resistance = QLabel("0.0 N")
        self.val_hud_resistance.setObjectName("SimMetricValue")

        lbl_hud2 = QLabel("Klasa Nawierzchni")
        lbl_hud2.setObjectName("SimMetricTitle")
        self.val_hud_class = QLabel(self.physics_engine.active_terrain.__class__.__name__)
        self.val_hud_class.setObjectName("SimMetricValue")

        lbl_hud3 = QLabel("Sygnał ffbOs")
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

        self.terrain_torque_bar = QProgressBar()
        self.terrain_torque_bar.setObjectName("TorqueBar")
        self.terrain_torque_bar.setRange(0, 100)
        self.terrain_torque_bar.setValue(0)
        self.terrain_torque_bar.setFormat("Obciążenie symulacji: 0%")
        right_layout.addWidget(self.terrain_torque_bar)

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
        at = self.physics_engine.active_terrain
        hud_txt = getattr(getattr(at, "ql_model", None), "name", at.__class__.__name__)
        self.val_hud_class.setText(str(hud_txt))
        if hasattr(self, "combo_fs_terrain"):
            self.combo_fs_terrain.blockSignals(True)
            for idx in range(self.combo_fs_terrain.count()):
                if self.combo_fs_terrain.itemData(idx) == key:
                    self.combo_fs_terrain.setCurrentIndex(idx)
                    break
            self.combo_fs_terrain.blockSignals(False)

    def _on_fs_terrain_changed(self):
        key = self.combo_fs_terrain.currentData()
        self.physics_engine.set_terrain(key)
        at = self.physics_engine.active_terrain
        hud_txt = getattr(getattr(at, "ql_model", None), "name", at.__class__.__name__)
        if hasattr(self, "val_hud_class"):
            self.val_hud_class.setText(str(hud_txt))
        if hasattr(self, "combo_terrain_module"):
            self.combo_terrain_module.blockSignals(True)
            for idx in range(self.combo_terrain_module.count()):
                if self.combo_terrain_module.itemData(idx) == key:
                    self.combo_terrain_module.setCurrentIndex(idx)
                    break
            self.combo_terrain_module.blockSignals(False)
        self.append_log(f"Zmieniono profil nawierzchni FFB na: {self.combo_fs_terrain.currentText()}.")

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
            self.btn_toggle_sim.setText("Symulacja AKTYWNA (Wstrzymaj)")
            self.btn_toggle_sim.setObjectName("SuccessButton")
            self._repolish(self.btn_toggle_sim)
            self.append_log("Uruchomiono ręczną symulację terenu.")

    def stop_terrain_simulation(self):
        if self.sim_timer.isActive():
            self.sim_timer.stop()
            self.append_log("Zatrzymano symulację terenu.")
        self.btn_toggle_sim.setText("Uruchom Symulację Terenu")
        self.btn_toggle_sim.setObjectName("PrimaryButton")
        self._repolish(self.btn_toggle_sim)
        self.device_manager.stop_force()
        self.val_hud_resistance.setText("0.0 N")
        self.val_hud_evdev.setText("0")
        self.terrain_torque_bar.setValue(0)
        self.terrain_torque_bar.setFormat("Obciążenie symulacji: 0%")

    def update_terrain_simulation(self):
        dummy_telemetry = {
            "speed": self.manual_sim_speed,
            "rpm": 1600.0,
            "slip": 0.05,
            "mass": 4.5,
            "steer": 0.0,
        }
        force = self.physics_engine.apply_to_device(self.device_manager, dummy_telemetry, dt=0.02)

        self.val_hud_resistance.setText(f"{abs(force) / 400.0:.1f} N")
        self.val_hud_evdev.setText(f"{force:+d}")
        pct = int((abs(force) / 32767.0) * 100)
        self.terrain_torque_bar.setValue(pct)
        self.terrain_torque_bar.setFormat(f"Obciążenie symulacji: {pct}%")

    def init_tab_constant(self):
        layout = QVBoxLayout(self.tab_constant)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(16)

        force_card = QFrame()
        force_card.setObjectName("Card")
        force_layout = QVBoxLayout(force_card)
        force_layout.setContentsMargins(20, 18, 20, 18)
        force_layout.setSpacing(18)

        force_title = QLabel("Stała Siła Oporu / Test Silnika FFB (Constant Force)")
        force_title.setObjectName("SectionHeader")
        force_layout.addWidget(force_title)

        slider_row = QHBoxLayout()
        slider_row.setSpacing(14)

        lbl_min = QLabel("-100% (Lewo)")
        lbl_min.setObjectName("MutedLabel")
        slider_row.addWidget(lbl_min)

        self.slider_force = QSlider(Qt.Horizontal)
        self.slider_force.setRange(-100, 100)
        self.slider_force.setValue(0)
        self.slider_force.setTickPosition(QSlider.TicksBelow)
        self.slider_force.setTickInterval(25)
        self.slider_force.valueChanged.connect(self.on_slider_changed)
        slider_row.addWidget(self.slider_force, stretch=1)

        lbl_max = QLabel("+100% (Prawo)")
        lbl_max.setObjectName("MutedLabel")
        slider_row.addWidget(lbl_max)

        self.lbl_value_badge = QLabel("0 %  (0)")
        self.lbl_value_badge.setObjectName("ValueBadge")
        self.lbl_value_badge.setFixedWidth(135)
        self.lbl_value_badge.setAlignment(Qt.AlignCenter)
        slider_row.addWidget(self.lbl_value_badge)

        force_layout.addLayout(slider_row)

        self.direct_torque_bar = QProgressBar()
        self.direct_torque_bar.setObjectName("TorqueBar")
        self.direct_torque_bar.setRange(0, 100)
        self.direct_torque_bar.setValue(0)
        self.direct_torque_bar.setFormat("Siła bezpośrednia: 0%")
        force_layout.addWidget(self.direct_torque_bar)

        presets_row = QHBoxLayout()
        presets_row.setSpacing(8)
        preset_lbl = QLabel("Szybkie nastawy:")
        preset_lbl.setObjectName("MutedLabel")
        presets_row.addWidget(preset_lbl)

        for val in [-75, -50, -25, 0, 25, 50, 75]:
            btn = QPushButton(f"{val:+d}%" if val != 0 else "0%")
            btn.setObjectName("PresetChip")
            btn.setCursor(Qt.PointingHandCursor)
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
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(16)

        card = QFrame()
        card.setObjectName("Card")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(20, 18, 20, 18)
        c_layout.setSpacing(16)

        header_row = QHBoxLayout()
        title = QLabel("Profile Symulatora & Strojenie Sił (ffbEngine)")
        title.setObjectName("SectionHeader")
        header_row.addWidget(title)
        header_row.addStretch()

        for label, g, v, c in [
            ("Ciągnik / Pole", 120, 135, 90),
            ("Ciężarówka / Trasa", 95, 85, 130),
            ("Domyślny 100%", 100, 100, 100),
        ]:
            btn = QPushButton(label)
            btn.setObjectName("PresetChip")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, gg=g, vv=v, cc=c, ll=label: self._apply_profile_preset(ll, gg, vv, cc))
            header_row.addWidget(btn)

        c_layout.addLayout(header_row)

        grid = QGridLayout()
        grid.setSpacing(14)

        grid.addWidget(QLabel("Maksymalny kąt obrotu kierownicy:"), 0, 0)
        self.combo_deg = QComboBox()
        self.combo_deg.addItems(["900°", "1080°", "720°", "540°", "360°"])
        self.combo_deg.currentTextChanged.connect(
            lambda txt: self.append_log(f"Wybrano profil kąta obrotu: {txt}")
        )
        grid.addWidget(self.combo_deg, 0, 1, 1, 2)

        # Ogólne wzmocnienie FFB
        grid.addWidget(QLabel("Ogólne wzmocnienie FFB:"), 1, 0)
        self.slider_gain = QSlider(Qt.Horizontal)
        self.slider_gain.setRange(0, 200)
        self.slider_gain.setValue(100)
        self.lbl_gain_badge = QLabel("100 %")
        self.lbl_gain_badge.setObjectName("ValueBadge")
        self.lbl_gain_badge.setFixedWidth(78)
        self.lbl_gain_badge.setAlignment(Qt.AlignCenter)
        self.slider_gain.valueChanged.connect(self._on_overall_gain_changed)
        grid.addWidget(self.slider_gain, 1, 1)
        grid.addWidget(self.lbl_gain_badge, 1, 2)

        # Wibracje silnika (Engine RPM)
        grid.addWidget(QLabel("Wibracje silnika (Engine RPM):"), 2, 0)
        self.slider_vibe = QSlider(Qt.Horizontal)
        self.slider_vibe.setRange(0, 200)
        self.slider_vibe.setValue(100)
        self.lbl_vibe_badge = QLabel("100 %")
        self.lbl_vibe_badge.setObjectName("ValueBadge")
        self.lbl_vibe_badge.setFixedWidth(78)
        self.lbl_vibe_badge.setAlignment(Qt.AlignCenter)
        self.slider_vibe.valueChanged.connect(self._on_vibe_gain_changed)
        grid.addWidget(self.slider_vibe, 2, 1)
        grid.addWidget(self.lbl_vibe_badge, 2, 2)

        # Siła centrowania kierownicy
        grid.addWidget(QLabel("Siła centrowania kierownicy:"), 3, 0)
        self.slider_centering = QSlider(Qt.Horizontal)
        self.slider_centering.setRange(0, 200)
        self.slider_centering.setValue(100)
        self.lbl_centering_badge = QLabel("100 %")
        self.lbl_centering_badge.setObjectName("ValueBadge")
        self.lbl_centering_badge.setFixedWidth(78)
        self.lbl_centering_badge.setAlignment(Qt.AlignCenter)
        self.slider_centering.valueChanged.connect(self._on_centering_gain_changed)
        grid.addWidget(self.slider_centering, 3, 1)
        grid.addWidget(self.lbl_centering_badge, 3, 2)

        # Tłumienie kierownicy (Damper)
        grid.addWidget(QLabel("Tłumienie kierownicy (Damper):"), 4, 0)
        self.slider_damper = QSlider(Qt.Horizontal)
        self.slider_damper.setRange(0, 200)
        self.slider_damper.setValue(100)
        self.lbl_damper_badge = QLabel("100 %")
        self.lbl_damper_badge.setObjectName("ValueBadge")
        self.lbl_damper_badge.setFixedWidth(78)
        self.lbl_damper_badge.setAlignment(Qt.AlignCenter)
        self.slider_damper.valueChanged.connect(self._on_damper_gain_changed)
        grid.addWidget(self.slider_damper, 4, 1)
        grid.addWidget(self.lbl_damper_badge, 4, 2)

        # Wzmocnienie dla kierownic 1.6–1.8 Nm (Mega Odczucia)
        self.chk_low_torque_boost = QCheckBox("Wzmocnienie dla kierownic 1.6–1.8 Nm (Mega Odczucia)")
        self.chk_low_torque_boost.setChecked(self.physics_engine.config.low_torque_boost_enabled)
        self.chk_low_torque_boost.toggled.connect(self._on_low_torque_boost_toggled)
        grid.addWidget(self.chk_low_torque_boost, 5, 0, 1, 3)

        grid.addWidget(QLabel("Mnożnik niskiego momentu (Booster):"), 6, 0)
        self.slider_low_torque_boost = QSlider(Qt.Horizontal)
        self.slider_low_torque_boost.setRange(100, 250)
        self.slider_low_torque_boost.setValue(int(self.physics_engine.config.low_torque_boost_factor * 100))
        self.lbl_low_torque_boost_badge = QLabel(f"{self.physics_engine.config.low_torque_boost_factor:.2f}x")
        self.lbl_low_torque_boost_badge.setObjectName("ValueBadge")
        self.lbl_low_torque_boost_badge.setFixedWidth(78)
        self.lbl_low_torque_boost_badge.setAlignment(Qt.AlignCenter)
        self.slider_low_torque_boost.valueChanged.connect(self._on_low_torque_boost_factor_changed)
        grid.addWidget(self.slider_low_torque_boost, 6, 1)
        grid.addWidget(self.lbl_low_torque_boost_badge, 6, 2)

        c_layout.addLayout(grid)

        action_row = QHBoxLayout()
        action_row.setSpacing(10)
        self.lbl_profile_status = QLabel("Profil gotowy — zmiany możesz zapisać lokalnie.")
        self.lbl_profile_status.setObjectName("MutedLabel")
        action_row.addWidget(self.lbl_profile_status, stretch=1)

        btn_reset_prof = QPushButton("Resetuj (100%)")
        btn_reset_prof.setCursor(Qt.PointingHandCursor)
        btn_reset_prof.clicked.connect(lambda: self._apply_profile_preset("Domyślny 100%", 100, 100, 100))
        action_row.addWidget(btn_reset_prof)

        btn_save_prof = QPushButton("💾 Zapisz Profil")
        btn_save_prof.setObjectName("PrimaryButton")
        btn_save_prof.setCursor(Qt.PointingHandCursor)
        btn_save_prof.clicked.connect(self._save_user_profile)
        action_row.addWidget(btn_save_prof)

        c_layout.addLayout(action_row)
        layout.addWidget(card)

    def _on_overall_gain_changed(self, value: int):
        self.physics_engine.overall_gain = value / 100.0
        self.lbl_gain_badge.setText(f"{value} %")
        self.device_manager.set_gain(min(100, value))

    def _on_vibe_gain_changed(self, value: int):
        self.physics_engine.engine_vibration_gain = value / 100.0
        self.lbl_vibe_badge.setText(f"{value} %")

    def _on_centering_gain_changed(self, value: int):
        self.physics_engine.centering_gain = value / 100.0
        self.lbl_centering_badge.setText(f"{value} %")
        if hasattr(self, "slider_centering") and self.slider_centering.value() != value:
            self.slider_centering.blockSignals(True)
            self.slider_centering.setValue(value)
            self.slider_centering.blockSignals(False)
        if hasattr(self, "slider_fs_centering"):
            if self.slider_fs_centering.value() != value:
                self.slider_fs_centering.blockSignals(True)
                self.slider_fs_centering.setValue(value)
                self.slider_fs_centering.blockSignals(False)
            self.lbl_fs_centering_badge.setText(f"{value} %")
        self.device_manager.set_autocenter(min(100, int(value * 0.5)))

    def _on_damper_gain_changed(self, value: int):
        self.physics_engine.damper_gain = value / 100.0
        self.lbl_damper_badge.setText(f"{value} %")

    def _on_low_torque_boost_toggled(self, checked: bool):
        self.physics_engine.config.low_torque_boost_enabled = bool(checked)
        self.append_log(f"Wzmocnienie dla kierownic 1.6–1.8 Nm: {'WŁĄCZONE' if checked else 'WYŁĄCZONE'}.")

    def _on_low_torque_boost_factor_changed(self, value: int):
        factor = round(value / 100.0, 2)
        self.physics_engine.config.low_torque_boost_factor = factor
        self.lbl_low_torque_boost_badge.setText(f"{factor:.2f}x")

    def _on_vehicle_changed(self):
        sender = self.sender()
        if sender is not None:
            v_id = sender.currentData()
        elif hasattr(self, "combo_fs_vehicle"):
            v_id = self.combo_fs_vehicle.currentData()
        else:
            v_id = None

        if not v_id:
            return

        self.physics_engine.set_vehicle_profile(v_id)
        other = getattr(self, "combo_vehicle_module", None) if sender == getattr(self, "combo_fs_vehicle", None) else getattr(self, "combo_fs_vehicle", None)
        if other is not None:
            other.blockSignals(True)
            for idx in range(other.count()):
                if other.itemData(idx) == v_id:
                    other.setCurrentIndex(idx)
                    break
            other.blockSignals(False)

        veh = self.physics_engine.active_vehicle_profile
        name = veh.name if veh else v_id
        self.append_log(f"Zmieniono profil pojazdu FFB (.ql) na: {name}.")

    def _populate_ql_selectors(self):
        # 100 Surfaces
        surfaces = []
        if hasattr(self.physics_engine, "ql_manager") and self.physics_engine.ql_manager.surfaces:
            for s_id, s_mod in sorted(self.physics_engine.ql_manager.surfaces.items(), key=lambda x: (x[1].category, x[1].name)):
                surfaces.append((f"[{s_mod.category.upper()}] {s_mod.name}", s_id))
        else:
            surfaces = [
                ("Asfalt / Autostrada", "asphalt"),
                ("Trawa / Łąka", "grass"),
                ("Szuter / Żwir", "gravel"),
                ("Zaorane pole", "field"),
            ]

        for combo in (getattr(self, "combo_fs_terrain", None), getattr(self, "combo_terrain_module", None)):
            if combo is not None:
                combo.blockSignals(True)
                combo.clear()
                for label, sid in surfaces:
                    combo.addItem(label, sid)
                combo.blockSignals(False)

        # 100 Vehicles
        vehicles = []
        if hasattr(self.physics_engine, "ql_manager") and self.physics_engine.ql_manager.vehicles:
            for v_id, v_mod in sorted(self.physics_engine.ql_manager.vehicles.items(), key=lambda x: (x[1].category, x[1].name)):
                vehicles.append((f"[{v_mod.category.upper()}] {v_mod.name}", v_id))

        for combo in (getattr(self, "combo_fs_vehicle", None), getattr(self, "combo_vehicle_module", None)):
            if combo is not None:
                combo.blockSignals(True)
                combo.clear()
                for label, vid in vehicles:
                    combo.addItem(label, vid)
                combo.blockSignals(False)

    def _apply_profile_preset(self, name: str, gain: int, vibe: int, centering: int, damper: int = 100):
        self.slider_gain.setValue(gain)
        self.slider_vibe.setValue(vibe)
        self.slider_centering.setValue(centering)
        self.slider_damper.setValue(damper)
        self.append_log(f"Zastosowano profil '{name}' (Gain: {gain}%, RPM: {vibe}%, Centr: {centering}%, Damper: {damper}%).")

    def _get_profile_path(self) -> str:
        # Zapisuj konfigurację w katalogu użytkownika (bezpieczne dla AppImage, /usr/bin, Program Files)
        if platform.system() == "Windows":
            base_cfg = os.environ.get("APPDATA") or os.path.expanduser("~")
            cfg_dir = os.path.join(base_cfg, "MaroFFB_Studio")
        else:
            xdg_cfg = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
            cfg_dir = os.path.join(xdg_cfg, "MaroFFB_Studio")
        try:
            os.makedirs(cfg_dir, exist_ok=True)
            return os.path.join(cfg_dir, "maroffb_profiles.json")
        except OSError:
            return os.path.join(os.path.dirname(os.path.abspath(__file__)), "maroffb_profiles.json")

    def _save_user_profile(self):
        payload = {
            "deg": self.combo_deg.currentText(),
            "gain": self.slider_gain.value(),
            "vibe": self.slider_vibe.value(),
            "centering": self.slider_centering.value(),
            "damper": self.slider_damper.value(),
            "channel": self.current_channel,
            "low_torque_boost": self.chk_low_torque_boost.isChecked() if hasattr(self, "chk_low_torque_boost") else True,
            "low_torque_factor": self.slider_low_torque_boost.value() if hasattr(self, "slider_low_torque_boost") else 145,
        }
        try:
            with open(self._get_profile_path(), "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
            self.lbl_profile_status.setText("✓ Zapisano profil lokalnie (maroffb_profiles.json).")
            self.append_log("Zapisano ustawienia profilu do maroffb_profiles.json.")
        except Exception as exc:
            self.lbl_profile_status.setText(f"Błąd zapisu: {exc}")

    def _load_user_profile(self):
        path = self._get_profile_path()
        if not os.path.isfile(path):
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if "deg" in data:
                idx = self.combo_deg.findText(str(data["deg"]))
                if idx >= 0:
                    self.combo_deg.setCurrentIndex(idx)
            if "gain" in data:
                self.slider_gain.setValue(int(data["gain"]))
            if "vibe" in data:
                self.slider_vibe.setValue(int(data["vibe"]))
            if "centering" in data:
                self.slider_centering.setValue(int(data["centering"]))
            if "damper" in data:
                self.slider_damper.setValue(int(data["damper"]))
            if "channel" in data and hasattr(self, "input_channel"):
                self.current_channel = str(data["channel"])
                self.input_channel.setText(self.current_channel)
            if "low_torque_boost" in data and hasattr(self, "chk_low_torque_boost"):
                self.chk_low_torque_boost.setChecked(bool(data["low_torque_boost"]))
            if "low_torque_factor" in data and hasattr(self, "slider_low_torque_boost"):
                self.slider_low_torque_boost.setValue(int(data["low_torque_factor"]))
            self.lbl_profile_status.setText("✓ Wczytano zapisany profil.")
        except Exception:
            pass

    def init_tab_installer(self):
        layout = QVBoxLayout(self.tab_installer)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)

        card = QFrame()
        card.setObjectName("Card")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(20, 18, 20, 18)
        c_layout.setSpacing(12)

        top_row = QHBoxLayout()
        header = QLabel("Wykryte Instalacje Farming Simulator 22 & 25")
        header.setObjectName("SectionHeader")
        top_row.addWidget(header)
        top_row.addStretch()

        btn_scan = QPushButton("🔍 Skanuj ponownie")
        btn_scan.setCursor(Qt.PointingHandCursor)
        btn_scan.clicked.connect(self._scan_games)
        top_row.addWidget(btn_scan)

        btn_manual = QPushButton("📁 Dodaj folder gry...")
        btn_manual.setCursor(Qt.PointingHandCursor)
        btn_manual.clicked.connect(self._add_manual_game)
        top_row.addWidget(btn_manual)
        c_layout.addLayout(top_row)

        self.list_games = QListWidget()
        self.list_games.setMinimumHeight(210)
        c_layout.addWidget(self.list_games)

        self.prog_install = QProgressBar()
        self.prog_install.setRange(0, 100)
        self.prog_install.setValue(0)
        c_layout.addWidget(self.prog_install)

        self.lbl_install_status = QLabel("Gotowy do instalacji modów FS22 i FS25.")
        self.lbl_install_status.setObjectName("SyncStatusLabel")
        c_layout.addWidget(self.lbl_install_status)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        btn_install_sel = QPushButton("⬇️ Zainstaluj / Aktualizuj wybrany")
        btn_install_sel.setObjectName("PrimaryButton")
        btn_install_sel.setCursor(Qt.PointingHandCursor)
        btn_install_sel.clicked.connect(self._install_selected_game)
        btn_row.addWidget(btn_install_sel)

        btn_install_all = QPushButton("🚀 Zainstaluj we wszystkich (FS22 & FS25)")
        btn_install_all.setObjectName("SuccessButton")
        btn_install_all.setCursor(Qt.PointingHandCursor)
        btn_install_all.clicked.connect(self._install_all_games)
        btn_row.addWidget(btn_install_all)

        btn_uninstall = QPushButton("🗑️ Odinstaluj wybrany")
        btn_uninstall.setObjectName("StopButton")
        btn_uninstall.setCursor(Qt.PointingHandCursor)
        btn_uninstall.clicked.connect(self._uninstall_selected_game)
        btn_row.addWidget(btn_uninstall)

        c_layout.addLayout(btn_row)
        layout.addWidget(card, stretch=1)

        # Karta automatycznych aktualizacji z GitHub
        upd_card = QFrame()
        upd_card.setObjectName("Card")
        u_layout = QVBoxLayout(upd_card)
        u_layout.setContentsMargins(20, 14, 20, 14)
        u_layout.setSpacing(10)

        u_top = QHBoxLayout()
        u_title = QLabel("Aktualizacje MaroFFB Studio (GitHub Releases)")
        u_title.setObjectName("SectionHeader")
        u_top.addWidget(u_title)
        u_top.addStretch()

        self.lbl_update_version = QLabel(f"Wersja: v{APP_VERSION}")
        self.lbl_update_version.setObjectName("ValueBadge")
        u_top.addWidget(self.lbl_update_version)
        u_layout.addLayout(u_top)

        self.lbl_update_status = QLabel("Sprawdzanie dostępności nowej wersji na GitHub...")
        self.lbl_update_status.setObjectName("MutedLabel")
        u_layout.addWidget(self.lbl_update_status)

        self.prog_update = QProgressBar()
        self.prog_update.setRange(0, 100)
        self.prog_update.setValue(0)
        self.prog_update.setVisible(False)
        u_layout.addWidget(self.prog_update)

        u_btns = QHBoxLayout()
        u_btns.setSpacing(10)

        self.btn_check_update = QPushButton("🔄 Sprawdź aktualizacje (GitHub)")
        self.btn_check_update.setCursor(Qt.PointingHandCursor)
        self.btn_check_update.clicked.connect(lambda: self._check_for_updates(silent=False))
        u_btns.addWidget(self.btn_check_update)

        self.btn_apply_update = QPushButton("⬇️ Pobierz i zaktualizuj")
        self.btn_apply_update.setObjectName("SuccessButton")
        self.btn_apply_update.setCursor(Qt.PointingHandCursor)
        self.btn_apply_update.setEnabled(False)
        self.btn_apply_update.clicked.connect(self._download_and_apply_update)
        u_btns.addWidget(self.btn_apply_update)
        u_btns.addStretch()

        u_layout.addLayout(u_btns)
        layout.addWidget(upd_card)

    def _check_for_updates(self, silent: bool = False):
        if hasattr(self, "btn_check_update"):
            self.btn_check_update.setEnabled(False)
        if hasattr(self, "lbl_update_status"):
            self.lbl_update_status.setText("Łączenie z github.com/AlicjaPathl/MaroFfb...")

        def _worker():
            info = self.updater.check_for_update()
            self._sig_update_checked.emit(info, silent)

        threading.Thread(target=_worker, daemon=True, name="MaroUpdateCheck").start()

    def _on_update_checked_ui(self, info: UpdateInfo, silent: bool):
        if hasattr(self, "btn_check_update"):
            self.btn_check_update.setEnabled(True)

        if info.error:
            if hasattr(self, "lbl_update_status"):
                self.lbl_update_status.setText(f"Nie udało się sprawdzić aktualizacji: {info.error}")
            if not silent:
                self.append_log(f"Błąd sprawdzania aktualizacji GitHub: {info.error}")
            return

        if info.available:
            self._pending_update = info
            asset_desc = f" ({info.asset_name})" if info.asset_name else ""
            if hasattr(self, "lbl_update_status"):
                self.lbl_update_status.setText(
                    f"✨ Dostępna nowa wersja: v{info.latest_version}{asset_desc}"
                )
            if hasattr(self, "btn_apply_update"):
                self.btn_apply_update.setEnabled(bool(info.asset_url))
            self.append_log(f"Znaleziono nową wersję MaroFFB Studio v{info.latest_version} na GitHub.")

            if info.asset_url:
                reply = QMessageBox.question(
                    self,
                    "Dostępna aktualizacja MaroFFB Studio",
                    f"Dostępna jest nowa wersja v{info.latest_version} (obecna: v{info.current_version}).\n"
                    f"Pakiet: {info.asset_name}\n\n"
                    "Czy chcesz teraz automatycznie pobrać i zainstalować aktualizację?",
                    QMessageBox.Yes | QMessageBox.No,
                )
                if reply == QMessageBox.Yes:
                    self._download_and_apply_update()
        else:
            self._pending_update = None
            if hasattr(self, "lbl_update_status"):
                self.lbl_update_status.setText(
                    f"✓ Masz najnowszą wersję (v{info.current_version})."
                )
            if hasattr(self, "btn_apply_update"):
                self.btn_apply_update.setEnabled(False)
            if not silent:
                self.append_log(f"Aplikacja jest aktualna (v{info.current_version}).")

    def _download_and_apply_update(self):
        info = self._pending_update
        if not info or not info.asset_url:
            return
        self.btn_apply_update.setEnabled(False)
        self.btn_check_update.setEnabled(False)
        self.prog_update.setVisible(True)
        self.prog_update.setValue(0)
        self.lbl_update_status.setText(f"Pobieranie {info.asset_name}...")

        def _worker():
            try:
                path = self.updater.download_asset(
                    info.asset_url,
                    info.asset_name,
                    expected_sha256=info.expected_sha256,
                    progress_cb=lambda pct, msg: self._sig_update_progress.emit(pct, msg),
                )
                should_quit, msg = self.updater.apply_update(path)
                self._sig_update_finished.emit(should_quit, msg)
            except Exception as exc:
                self._sig_update_finished.emit(False, f"Błąd aktualizacji: {exc}")

        threading.Thread(target=_worker, daemon=True, name="MaroUpdateDownload").start()

    def _on_update_progress_ui(self, pct: int, msg: str):
        self.prog_update.setValue(pct)
        self.lbl_update_status.setText(msg)

    def _on_update_finished_ui(self, should_quit: bool, msg: str):
        self.btn_check_update.setEnabled(True)
        self.lbl_update_status.setText(msg)
        self.append_log(msg)
        if should_quit:
            QApplication.quit()
        else:
            self.btn_apply_update.setEnabled(self._pending_update is not None)

    def _prompt_first_run_install(self):
        """Proponuje instalację aplikacji w stałej lokalizacji przy pierwszym uruchomieniu .exe."""
        if is_installed() or is_running_from_install_dir():
            return
        reply = QMessageBox.question(
            self,
            f"Instalacja {APP_NAME}",
            f"Czy chcesz zainstalować {APP_NAME} v{APP_VERSION} w stałym folderze systemowym "
            "i utworzyć skróty (Menu Start / Pulpit)?\n\n"
            "Ułatwi to automatyczne aktualizacje w przyszłości.",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        ok, msg = install_first_run(sys.executable)
        self.append_log(f"Instalacja aplikacji: {msg}")
        if ok:
            QMessageBox.information(self, f"Instalacja {APP_NAME}", msg)
        else:
            QMessageBox.warning(self, f"Instalacja {APP_NAME}", msg)

    def _scan_games(self):
        self._discovered_games = self.game_discovery.scan()
        self._refresh_games_list()

    def _refresh_games_list(self):
        self.list_games.clear()
        if not self._discovered_games:
            self.list_games.addItem("Nie znaleziono instalacji FS22/FS25. Użyj 'Dodaj folder gry...'.")
            return
        for entry in self._discovered_games:
            installed = self.mod_installer.is_installed(entry)
            ver = self.mod_installer.get_installed_version(entry) if installed else None
            badge = f"✓ Zainstalowano (v{ver})" if installed and ver else ("✓ Zainstalowano" if installed else "○ Brak moda")
            item = QListWidgetItem(f"[{entry.game_id}] {entry.platform_label}  |  {badge}  —  {entry.mods_dir}")
            self.list_games.addItem(item)
        if self.list_games.count() > 0:
            self.list_games.setCurrentRow(0)

    def _add_manual_game(self):
        folder = QFileDialog.getExistingDirectory(self, "Wybierz katalog danych gry (z folderem mods/)")
        if not folder:
            return
        game_id = "FS25" if "2025" in folder or "25" in os.path.basename(folder) else "FS22"
        entry = self.game_discovery.add_manual(game_id, folder)
        self.fs_bridge.register_game_dir(entry.game_id, entry.game_dir)
        self._discovered_games.append(entry)
        self._refresh_games_list()
        self.append_log(f"Dodano ręcznie {entry.game_id}: {entry.mods_dir}")

    def _install_selected_game(self):
        idx = self.list_games.currentRow()
        if idx < 0 or idx >= len(self._discovered_games):
            return
        entry = self._discovered_games[idx]
        self.mod_installer.progress_cb = lambda p, m: (self.prog_install.setValue(p), self.lbl_install_status.setText(m))
        res = self.mod_installer.install(entry)
        self.lbl_install_status.setText(res.message)
        self.append_log(f"[{entry.game_id}] {res.message}")
        self._refresh_games_list()
        self._last_bottom_state = None
        self.update_bottom_status_bar(False)

    def _install_all_games(self):
        if not self._discovered_games:
            self.lbl_install_status.setText("Brak wykrytych instalacji do zainstalowania.")
            return
        self.mod_installer.progress_cb = lambda p, m: (self.prog_install.setValue(p), self.lbl_install_status.setText(m))
        for entry in self._discovered_games:
            res = self.mod_installer.install(entry)
            self.append_log(f"[{entry.game_id}] {res.message}")
        self.lbl_install_status.setText(f"Zakończono instalację dla {len(self._discovered_games)} wykrytych instalacji.")
        self._refresh_games_list()
        self._last_bottom_state = None
        self.update_bottom_status_bar(False)

    def _uninstall_selected_game(self):
        idx = self.list_games.currentRow()
        if idx < 0 or idx >= len(self._discovered_games):
            return
        entry = self._discovered_games[idx]
        res = self.mod_installer.uninstall(entry)
        self.prog_install.setValue(100 if res.status == InstallStatus.REMOVED else 0)
        self.lbl_install_status.setText(res.message)
        self.append_log(f"[{entry.game_id}] {res.message}")
        self._refresh_games_list()
        self._last_bottom_state = None
        self.update_bottom_status_bar(False)

    # Pula scenariuszy odtwarzanych na kierownicy po kompilacji.
    # Każda odrzucona runda bierze kolejną trójkę i kompiluje od nowa.
    _QL_SCENARIO_POOL = [
        {"title": "Autostrada, prosta", "terrain": "asphalt", "speed": 90, "steer": 0.02, "slip": 0.0, "rpm": 1650, "mass": 18.0, "seconds": 5},
        {"title": "Łagodny zakręt na szutrze", "terrain": "gravel", "speed": 42, "steer": 0.38, "slip": 0.08, "rpm": 1900, "mass": 12.0, "seconds": 5},
        {"title": "Zaorane pole, wolno", "terrain": "field", "speed": 12, "steer": 0.18, "slip": 0.22, "rpm": 1450, "mass": 8.5, "seconds": 5},
        {"title": "Błoto i buksowanie", "terrain": "mud", "speed": 8, "steer": 0.28, "slip": 0.45, "rpm": 1300, "mass": 9.0, "seconds": 5},
        {"title": "Łąka, kosiarka", "terrain": "grass", "speed": 16, "steer": 0.12, "slip": 0.06, "rpm": 2100, "mass": 6.0, "seconds": 5},
        {"title": "Ostry zakręt na asfalcie", "terrain": "asphalt", "speed": 55, "steer": 0.72, "slip": 0.14, "rpm": 2400, "mass": 4.2, "seconds": 5},
        {"title": "Głęboka koleina", "terrain": "field", "speed": 7, "steer": 0.55, "slip": 0.38, "rpm": 1100, "mass": 14.0, "seconds": 6},
        {"title": "Szuter, szybszy przejazd", "terrain": "gravel", "speed": 68, "steer": 0.22, "slip": 0.11, "rpm": 2200, "mass": 3.5, "seconds": 5},
        {"title": "Trawa, ślizg w zakręcie", "terrain": "grass", "speed": 28, "steer": 0.48, "slip": 0.30, "rpm": 1800, "mass": 5.5, "seconds": 5},
    ]

    def init_tab_ql_compile(self):
        layout = QVBoxLayout(self.tab_ql_compile)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)

        header = QHBoxLayout()
        title = QLabel("Kompilacja QL — testy odczucia")
        title.setObjectName("SectionHeader")
        header.addWidget(title)
        header.addStretch()
        self.lbl_ql_status = QLabel("● DO ZROBIENIA")
        self.lbl_ql_status.setObjectName("UdpStatusOffline")
        header.addWidget(self.lbl_ql_status)
        layout.addLayout(header)

        hint = QLabel(
            "Najpierw kompiluje się cała baza QL, potem odtwarzają się trzy scenariusze na kierownicy. "
            "Jeśli odczucie jest dobre, kliknij Dobrze. Jeśli nie — dostajesz kolejną trójkę, wszystko kompiluje się od nowa i grasz jeszcze raz."
        )
        hint.setObjectName("MutedLabel")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        body = QHBoxLayout()
        body.setSpacing(14)

        left = QFrame()
        left.setObjectName("Card")
        left.setFixedWidth(320)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(14, 14, 14, 14)
        left_layout.setSpacing(10)

        lbl_tests = QLabel("Testy do zrobienia")
        lbl_tests.setObjectName("SectionHeader")
        left_layout.addWidget(lbl_tests)

        self.ql_test_list = QListWidget()
        self.ql_test_list.setObjectName("PresetList")
        left_layout.addWidget(self.ql_test_list, stretch=1)

        wheel_row = QVBoxLayout()
        wheel_row.setSpacing(6)
        lbl_wheel = QLabel("Kierownica docelowa kompilacji")
        lbl_wheel.setObjectName("MutedLabel")
        wheel_row.addWidget(lbl_wheel)
        self.combo_ql_wheel = QComboBox()
        from ffbEngine.ql.compiler import KNOWN_WHEEL_PROFILES
        for key, profile in KNOWN_WHEEL_PROFILES.items():
            self.combo_ql_wheel.addItem(f"{profile.display_name}", key)
        guess = self._ql_guess_wheel_id()
        guess_idx = self.combo_ql_wheel.findData(guess)
        if guess_idx >= 0:
            self.combo_ql_wheel.setCurrentIndex(guess_idx)
        wheel_row.addWidget(self.combo_ql_wheel)
        left_layout.addLayout(wheel_row)

        body.addWidget(left)

        right = QFrame()
        right.setObjectName("Card")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(16, 14, 16, 14)
        right_layout.setSpacing(10)

        self.lbl_ql_now = QLabel("Czekam na kompilację.")
        self.lbl_ql_now.setObjectName("SectionHeader")
        self.lbl_ql_now.setWordWrap(True)
        right_layout.addWidget(self.lbl_ql_now)

        self.ql_progress = QProgressBar()
        self.ql_progress.setRange(0, 100)
        self.ql_progress.setValue(0)
        self.ql_progress.setFormat("Gotowe do kompilacji")
        right_layout.addWidget(self.ql_progress)

        self.ql_force_bar = QProgressBar()
        self.ql_force_bar.setObjectName("TorqueBar")
        self.ql_force_bar.setRange(0, 100)
        self.ql_force_bar.setValue(0)
        self.ql_force_bar.setFormat("Siła FFB: 0")
        right_layout.addWidget(self.ql_force_bar)

        self.ql_log = QTextEdit()
        self.ql_log.setObjectName("InfoConsole")
        self.ql_log.setReadOnly(True)
        right_layout.addWidget(self.ql_log, stretch=1)

        body.addWidget(right, stretch=1)
        layout.addLayout(body, stretch=1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)

        self.btn_ql_run = QPushButton("Kompiluj i graj")
        self.btn_ql_run.setObjectName("PrimaryButton")
        self.btn_ql_run.setCursor(Qt.PointingHandCursor)
        self.btn_ql_run.clicked.connect(self._ql_start_compile)
        btn_row.addWidget(self.btn_ql_run)

        self.btn_ql_good = QPushButton("Dobrze")
        self.btn_ql_good.setObjectName("SuccessButton")
        self.btn_ql_good.setCursor(Qt.PointingHandCursor)
        self.btn_ql_good.setEnabled(False)
        self.btn_ql_good.clicked.connect(self._ql_accept)
        btn_row.addWidget(self.btn_ql_good)

        self.btn_ql_again = QPushButton("Jeszcze raz")
        self.btn_ql_again.setCursor(Qt.PointingHandCursor)
        self.btn_ql_again.setEnabled(False)
        self.btn_ql_again.clicked.connect(self._ql_reject_and_replay)
        btn_row.addWidget(self.btn_ql_again)

        layout.addLayout(btn_row)

        self._ql_build_batch(self._ql_round)
        self._ql_refresh_test_list()

    def _ql_guess_wheel_id(self) -> str:
        name = (getattr(self.device_manager, "device_name", "") or "").lower()
        text = ""
        if hasattr(self, "device_combo"):
            text = (self.device_combo.currentText() or "").lower()
        blob = f"{name} {text}"
        if "cobra" in blob:
            return "cobra_gt987"
        if "driving force" in blob or "dfgt" in blob:
            return "logitech_dfgt"
        if "g29" in blob or "g920" in blob or "g923" in blob:
            return "logitech_g29"
        if "t300" in blob or "t150" in blob or "thrustmaster" in blob:
            return "thrustmaster_t300"
        if "fanatec" in blob or "csl" in blob or "moza" in blob:
            return "fanatec_csl_dd"
        if "simucube" in blob:
            return "simucube_pro"
        return "generic_1_8nm"

    def _ql_build_batch(self, round_index: int):
        pool = self._QL_SCENARIO_POOL
        start = (round_index * 3) % len(pool)
        self._ql_batch = [dict(pool[(start + i) % len(pool)]) for i in range(3)]
        for i, scene in enumerate(self._ql_batch):
            scene["title"] = f"Runda {round_index + 1}: {scene['title']}"
            scene["_done"] = False
            scene["_index"] = i

    def _ql_refresh_test_list(self, active: int = -1):
        self.ql_test_list.clear()
        for i, scene in enumerate(self._ql_batch):
            if scene.get("_done"):
                mark = "✓"
            elif i == active:
                mark = "▶"
            else:
                mark = "○"
            self.ql_test_list.addItem(QListWidgetItem(f"{mark}  {scene['title']}"))
        if 0 <= active < self.ql_test_list.count():
            self.ql_test_list.setCurrentRow(active)

    def _ql_set_status(self, text: str, offline: bool):
        self.lbl_ql_status.setText(text)
        self.lbl_ql_status.setObjectName("UdpStatusOffline" if offline else "UdpStatusOnline")
        self._repolish(self.lbl_ql_status)

    def _ql_append_log(self, line: str):
        self.ql_log.append(line)

    def _ql_output_dir(self) -> str:
        out = os.path.join(os.path.dirname(self._get_profile_path()), "ql_build")
        os.makedirs(out, exist_ok=True)
        return out

    def _ql_start_compile(self):
        if self._ql_busy:
            return
        if self.ql_play_timer.isActive():
            self.ql_play_timer.stop()
            self.device_manager.stop_force()
        self._ql_busy = True
        self._ql_accepted = False
        self.btn_ql_run.setEnabled(False)
        self.btn_ql_good.setEnabled(False)
        self.btn_ql_again.setEnabled(False)
        self.combo_ql_wheel.setEnabled(False)
        self.ql_force_bar.setValue(0)
        self.ql_force_bar.setFormat("Siła FFB: 0")
        self.ql_progress.setValue(4)
        self.ql_progress.setFormat("Kompilacja bazy QL…")
        self._ql_set_status("● KOMPILACJA", True)
        self.lbl_ql_now.setText(f"Runda {self._ql_round + 1}: kompiluję skrypty i bazę QL.")
        for scene in self._ql_batch:
            scene["_done"] = False
        self._ql_refresh_test_list()
        self._ql_append_log(f"— Runda {self._ql_round + 1}: kompilacja —")

        wheel_id = self.combo_ql_wheel.currentData() or "generic_1_8nm"
        out_dir = self._ql_output_dir()
        root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "ffbEngine", "qlDatabase"))
        threading.Thread(
            target=self._ql_compile_worker,
            args=(wheel_id, out_dir, root),
            daemon=True,
        ).start()

    def _ql_compile_worker(self, wheel_id: str, out_dir: str, root: str):
        compiled = 0
        errors = 0
        try:
            from ffbEngine.ql.compiler import QLBinaryCompiler, KNOWN_WHEEL_PROFILES
            from ffbEngine.qlScripts.validator import QLValidator

            wheel = KNOWN_WHEEL_PROFILES.get(wheel_id, KNOWN_WHEEL_PROFILES["generic_1_8nm"])
            compiler = QLBinaryCompiler(target_wheel=wheel)
            self._sig_ql_log.emit(f"Kierownica: {wheel.display_name} ({wheel.peak_torque_nm} Nm)")

            scripts_dir = os.path.join(root, "scripts")
            script_files = []
            if os.path.isdir(scripts_dir):
                script_files = sorted(
                    os.path.join(scripts_dir, name)
                    for name in os.listdir(scripts_dir)
                    if name.endswith(".ql")
                )
            if not script_files:
                errors += 1
                self._sig_ql_log.emit("BŁĄD: brak skryptów .ql w qlDatabase/scripts.")
            for path in script_files:
                name = os.path.basename(path)
                dest = os.path.join(out_dir, os.path.splitext(name)[0] + ".ffb")
                try:
                    compiler.compile_file(path, output_ffb_path=dest)
                    compiled += 1
                    self._sig_ql_log.emit(f"OK  {name} → {os.path.basename(dest)}")
                except Exception as exc:
                    errors += 1
                    self._sig_ql_log.emit(f"BŁĄD  {name}: {exc}")

            validator = QLValidator()
            checked = 0
            for folder in ("surfaces", "vehicles"):
                folder_path = os.path.join(root, folder)
                if not os.path.isdir(folder_path):
                    continue
                for name in sorted(os.listdir(folder_path)):
                    if not name.endswith(".ql"):
                        continue
                    path = os.path.join(folder_path, name)
                    result = validator.validate_file(path)
                    checked += 1
                    if not result.is_valid:
                        errors += 1
                        self._sig_ql_log.emit(result.summary())
            self._sig_ql_log.emit(
                f"Baza QL: sprawdzono {checked} plików nawierzchni i pojazdów, błędów: {errors}."
            )
            self._sig_ql_compile_finished.emit(errors == 0 and compiled > 0, compiled, errors)
        except Exception as exc:
            self._sig_ql_log.emit(f"BŁĄD kompilacji: {exc}")
            self._sig_ql_compile_finished.emit(False, compiled, errors + 1)

    def _ql_on_compile_finished(self, ok: bool, compiled: int, errors: int):
        if not ok:
            self._ql_busy = False
            self.btn_ql_run.setEnabled(True)
            self.btn_ql_again.setEnabled(True)
            self.combo_ql_wheel.setEnabled(True)
            self.ql_progress.setValue(0)
            self.ql_progress.setFormat(f"Kompilacja nieudana ({errors} błędów)")
            self._ql_set_status("● BŁĄD KOMPILACJI", True)
            self.lbl_ql_now.setText("Popraw błędy i kliknij Kompiluj i graj albo Jeszcze raz.")
            self.append_log(f"Kompilacja QL nieudana: {compiled} skryptów, {errors} błędów.")
            return
        self.ql_progress.setValue(32)
        self.ql_progress.setFormat(f"Skompilowano {compiled} skryptów. Odtwarzanie scenariuszy…")
        self._ql_set_status("● GRA", False)
        self.append_log(f"Kompilacja QL OK ({compiled} skryptów). Start scenariuszy, runda {self._ql_round + 1}.")
        self._ql_begin_play()

    def _ql_resolve_surface(self, key: str) -> str:
        terrains = self.physics_engine.terrain_registry.terrains
        if key in terrains:
            return key
        for name in terrains:
            if name.startswith(f"{key}_") or name.startswith(key):
                return name
        return "asphalt"

    def _ql_begin_play(self):
        if self.sim_timer.isActive():
            self.stop_terrain_simulation()
        self._ql_scene_index = 0
        self._ql_scene_elapsed = 0.0
        self._ql_play_t = 0.0
        self._ql_apply_scene(0)
        self.ql_play_timer.start()

    def _ql_apply_scene(self, index: int):
        scene = self._ql_batch[index]
        surface = self._ql_resolve_surface(scene["terrain"])
        self.physics_engine.set_terrain(surface)
        self.lbl_ql_now.setText(f"Gram: {scene['title']}  ·  {scene['speed']} km/h")
        self._ql_refresh_test_list(active=index)
        self._ql_append_log(f"Scenariusz {index + 1}/3: {scene['title']}")

    def _ql_play_tick(self):
        if self._ql_scene_index >= len(self._ql_batch):
            self._ql_finish_play()
            return
        scene = self._ql_batch[self._ql_scene_index]
        dt = 0.05
        self._ql_play_t += dt
        self._ql_scene_elapsed += dt
        wobble = math.sin(self._ql_play_t * 1.6)
        steer = scene["steer"] * wobble
        slip = scene["slip"] * (0.75 + 0.25 * abs(wobble))
        telemetry = {
            "speed": float(scene["speed"]),
            "rpm": float(scene["rpm"]),
            "slip": float(slip),
            "mass": float(scene["mass"]),
            "steer": float(steer),
        }
        force = self.physics_engine.apply_to_device(self.device_manager, telemetry, dt=dt)
        pct = int(min(100, abs(force) / 32767.0 * 100))
        self.ql_force_bar.setValue(pct)
        self.ql_force_bar.setFormat(f"Siła FFB: {force:+d}")
        done_scenes = self._ql_scene_index + min(1.0, self._ql_scene_elapsed / max(0.1, scene["seconds"]))
        play_pct = 32 + int(68 * done_scenes / max(1, len(self._ql_batch)))
        self.ql_progress.setValue(min(100, play_pct))
        self.ql_progress.setFormat(f"{scene['title']}  ({int(self._ql_scene_elapsed)} / {scene['seconds']} s)")
        if self._ql_scene_elapsed >= scene["seconds"]:
            scene["_done"] = True
            self._ql_scene_index += 1
            self._ql_scene_elapsed = 0.0
            if self._ql_scene_index < len(self._ql_batch):
                self._ql_apply_scene(self._ql_scene_index)
            else:
                self._ql_finish_play()

    def _ql_finish_play(self):
        if self.ql_play_timer.isActive():
            self.ql_play_timer.stop()
        self.device_manager.stop_force()
        self._ql_busy = False
        self.btn_ql_run.setEnabled(True)
        self.btn_ql_good.setEnabled(True)
        self.btn_ql_again.setEnabled(True)
        self.combo_ql_wheel.setEnabled(True)
        self.ql_progress.setValue(100)
        self.ql_progress.setFormat("Oceń odczucie")
        self.ql_force_bar.setValue(0)
        self.ql_force_bar.setFormat("Siła FFB: 0")
        self._ql_refresh_test_list()
        self._ql_set_status("● OCENA", True)
        self.lbl_ql_now.setText("Jak odczucie? Dobrze — zostawiamy. Jeszcze raz — nowa trójka, rekompilacja i gra.")
        self._ql_append_log("Koniec scenariuszy. Czekam na Dobrze albo Jeszcze raz.")

    def _ql_accept(self):
        self._ql_accepted = True
        self.btn_ql_good.setEnabled(False)
        self._ql_set_status("● DOBRZE", False)
        self.lbl_ql_now.setText(f"Runda {self._ql_round + 1} zaakceptowana.")
        self.ql_progress.setFormat("Zaakceptowano")
        self._ql_append_log("Dobrze — ta kompilacja zostaje.")
        self.append_log(f"Kompilacja QL: zaakceptowano rundę {self._ql_round + 1}.")

    def _ql_reject_and_replay(self):
        if self._ql_busy:
            return
        if self.ql_play_timer.isActive():
            self.ql_play_timer.stop()
            self.device_manager.stop_force()
        self._ql_round += 1
        self._ql_build_batch(self._ql_round)
        self._ql_refresh_test_list()
        self._ql_append_log("Nie zostawiamy tej rundy. Nowe testy, rekompilacja i gra.")
        self._ql_start_compile()

    def init_tab_diagnostics(self):
        layout = QVBoxLayout(self.tab_diagnostics)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)

        card = QFrame()
        card.setObjectName("Card")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(18, 16, 18, 16)
        c_layout.setSpacing(12)

        top_row = QHBoxLayout()
        title = QLabel("Diagnostyka Sprzętu & Dziennik Zdarzeń")
        title.setObjectName("SectionHeader")
        top_row.addWidget(title)
        top_row.addStretch()

        btn_refresh_diag = QPushButton("Odśwież raport")
        btn_refresh_diag.setCursor(Qt.PointingHandCursor)
        btn_refresh_diag.clicked.connect(lambda: self.update_diagnostics(self.device_combo.currentData()))
        top_row.addWidget(btn_refresh_diag)

        btn_clear_log = QPushButton("Wyczyść logi")
        btn_clear_log.setCursor(Qt.PointingHandCursor)
        btn_clear_log.clicked.connect(self.clear_logs)
        top_row.addWidget(btn_clear_log)
        c_layout.addLayout(top_row)

        self.console_info = QTextEdit()
        self.console_info.setObjectName("InfoConsole")
        self.console_info.setReadOnly(True)
        c_layout.addWidget(self.console_info)

        layout.addWidget(card)

    def append_log(self, message: str):
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_history.append(f"[{ts}] {message}")
        if len(self.log_history) > 150:
            self.log_history = self.log_history[-150:]
        self.update_diagnostics(self.device_combo.currentData() if hasattr(self, "device_combo") else None)

    def clear_logs(self):
        self.log_history.clear()
        self.update_diagnostics(self.device_combo.currentData())

    def load_stylesheet(self):
        base_dir = os.path.dirname(os.path.abspath(__file__))
        css_dir = os.path.join(base_dir, "gui", "styles")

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

        if not getattr(self.device_manager, "available", True):
            err = getattr(self.device_manager, "init_error", "Brak wsparcia")
            self.device_combo.addItem(f"Niedostępne ({err})", None)
            self.update_diagnostics(None)
            return

        if not devices:
            self.device_combo.addItem("Nie znaleziono urządzeń wejściowych", None)
            self.update_diagnostics(None)
            return

        ff_index = -1
        for idx, (path, name, has_ff) in enumerate(devices):
            prefix = "[FFB] " if has_ff else "[HID] "
            self.device_combo.addItem(f"{prefix}{name} ({path})", path)
            if has_ff and ff_index == -1:
                ff_index = idx

        target_idx = ff_index if ff_index >= 0 else 0
        self.device_combo.setCurrentIndex(target_idx)
        self.update_diagnostics(devices[target_idx][0])

    def update_diagnostics(self, path):
        if not hasattr(self, "console_info"):
            return

        caps = self.device_manager.get_device_capabilities()
        fs22_mod, fs25_mod = self.fs_bridge.check_installed_mods()
        effects = ", ".join(caps.get("supported_effects", [])) or "Brak / Niepołączono"
        init_err = getattr(self.device_manager, "init_error", "")

        lines = [
            "=== RAPORT SYSTEMOWY MAROFFB ===",
            f"Menedżer urządzeń : {self.device_manager.__class__.__name__}",
            f"Backend dostępny  : {'TAK' if caps.get('available') else 'NIE (' + init_err + ')'}",
            f"Wybrana ścieżka   : {path or 'Brak'}",
            f"Połączone urządz. : {caps.get('name')} (Slottów efektów: {caps.get('ff_effects_count')})",
            f"Wspierane EV_FF   : {effects}",
            f"Mostek FS         : {self.fs_bridge.__class__.__name__} (UDP:{self.fs_bridge.udp_port})",
            f"Zainstalowane mody: FS22={'TAK' if fs22_mod else 'NIE'}, FS25={'TAK' if fs25_mod else 'NIE'}",
            f"Moduły terenu     : {', '.join(self.physics_engine.terrains.keys())}",
            "-" * 54,
            "=== DZIENNIK ZDARZEŃ ===",
        ]
        lines.extend(self.log_history or ["Brak zarejestrowanych zdarzeń."])
        self.console_info.setText("\n".join(lines))

    def _set_wheel_connected_ui(self, connected: bool, dev_name: str = ""):
        if connected:
            self.btn_connect.setText("Rozłącz")
            self.btn_connect.setObjectName("StopButton")
            self.lbl_wheel_pill.setText(f"● KIEROWNICA: {dev_name}")
            self.lbl_wheel_pill.setProperty("connected", "true")
            self.lbl_bottom_wheel.setText(f"Kierownica: {dev_name}")
            self.lbl_bottom_wheel.setProperty("connected", "true")
        else:
            self.btn_connect.setText("Połącz")
            self.btn_connect.setObjectName("PrimaryButton")
            self.lbl_wheel_pill.setText("● KIEROWNICA: ROZŁĄCZONA")
            self.lbl_wheel_pill.setProperty("connected", "false")
            self.lbl_bottom_wheel.setText("Kierownica: Odłączona")
            self.lbl_bottom_wheel.setProperty("connected", "false")

        self._repolish(self.btn_connect)
        self._repolish(self.lbl_wheel_pill)
        self._repolish(self.lbl_bottom_wheel)

    def toggle_connection(self):
        if getattr(self.device_manager, "device", None):
            self.stop_terrain_simulation()
            self.device_manager.close()
            self._set_wheel_connected_ui(False)
            self.append_log("Rozłączono kierownicę FFB.")
        else:
            path = self.device_combo.currentData()
            if not path:
                self.append_log("BŁĄD: Nie wybrano poprawnego urządzenia wejściowego.")
                return
            ok, msg = self.device_manager.open_device(path)
            if ok:
                dev_name = getattr(self.device_manager, "device_name", path)
                self._set_wheel_connected_ui(True, dev_name)
                self.append_log(msg)
            else:
                self._set_wheel_connected_ui(False)
                self.append_log(f"BŁĄD POŁĄCZENIA: {msg}")
                self.tabs.setCurrentWidget(self.tab_diagnostics)

    def on_slider_changed(self, value):
        evdev_level = int((value / 100.0) * 32767)
        sign = "+" if value > 0 else ""
        self.lbl_value_badge.setText(f"{sign}{value} %  ({evdev_level})")
        self.direct_torque_bar.setValue(abs(value))
        self.direct_torque_bar.setFormat(f"Siła bezpośrednia: {sign}{value}% ({evdev_level})")

        if getattr(self.device_manager, "is_active", False) and not self.sim_timer.isActive():
            self.apply_force()

    def apply_force(self):
        percent = self.slider_force.value()
        level = int((percent / 100.0) * 32767)
        ok = self.device_manager.send_constant_force(level)
        if not ok:
            self.append_log("UWAGA: Aby wysłać stałą siłę, najpierw połącz kierownicę FFB.")

    def stop_force(self):
        self.device_manager.stop_force()
        self.slider_force.setValue(0)
        self.direct_torque_bar.setValue(0)
        self.direct_torque_bar.setFormat("Siła bezpośrednia: 0%")

    def closeEvent(self, event):
        self.telemetry_timer.stop()
        self.host_broadcast_timer.stop()
        if self.ql_play_timer.isActive():
            self.ql_play_timer.stop()
        self.stop_terrain_simulation()
        self.device_manager.close()
        self.fs_bridge.close()
        # Wyczyść wszystkie zasoby przeglądarek radiowych (RadioEngine)
        self.radio_engine.cleanup_all()
        super().closeEvent(event)


def main():
    if "--version" in sys.argv or "-V" in sys.argv:
        print(get_version_string())
        sys.exit(0)
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (
        "--autoplay-policy=no-user-gesture-required --enable-features=AudioServiceOutOfProcess --log-level=3"
    )
    app = QApplication(sys.argv)
    window = FFBMainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
