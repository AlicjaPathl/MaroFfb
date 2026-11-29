#!/usr/bin/env python3
import sys
import os

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QFrame,
    QListWidget,
    QListWidgetItem,
    QSplitter,
    QLineEdit,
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


class YTPlaylistApp(QMainWindow):
    """
    Aplikacja YouTube / YouTube Music z zachowaniem sesji (YouTube Premium),
    obsługą playlist, logowania i odtwarzania w tle.
    """

    def __init__(self):
        super().__init__()
        self.setObjectName("YTWindow")
        self.setWindowTitle("YT Playlist & Music Player — Premium Edition")
        self.resize(1180, 760)
        self.setMinimumSize(900, 600)

        self.browser = None
        self.web_page = None
        self.profile = None

        if WEBENGINE_AVAILABLE:
            profile_dir = os.path.expanduser("~/.local/share/MaroFFB_YT/profile")
            self.profile = QWebEngineProfile("MaroFFB_YT_Profile", self)
            try:
                os.makedirs(profile_dir, exist_ok=True)
                self.profile.setPersistentStoragePath(profile_dir)
                self.profile.setPersistentCookiesPolicy(
                    QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies
                )
            except OSError:
                pass

            self.web_page = QWebEnginePage(self.profile, self)
            settings = self.web_page.settings()
            settings.setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
            settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
            settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
            settings.setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, True)

        self.init_ui()
        self.load_stylesheet()

        if WEBENGINE_AVAILABLE:
            self.go_yt_music_playlists()

    def init_ui(self):
        central_widget = QWidget()
        central_widget.setObjectName("YTCentralWidget")
        self.setCentralWidget(central_widget)

        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # --- GÓRNY PASEK KONTROLNY / HEADER ---
        header_frame = QFrame()
        header_frame.setObjectName("ActionBar")
        header_layout = QHBoxLayout(header_frame)
        header_layout.setContentsMargins(16, 10, 16, 10)
        header_layout.setSpacing(12)

        title_lbl = QLabel("YT MUSIC")
        title_lbl.setObjectName("YTTitle")
        header_layout.addWidget(title_lbl)

        badge_lbl = QLabel("PREMIUM & PLAYLISTS")
        badge_lbl.setObjectName("YTBadge")
        header_layout.addWidget(badge_lbl)

        header_layout.addSpacing(16)

        self.btn_yt_music = QPushButton("YT Music (Playlisty)")
        self.btn_yt_music.setObjectName("NavBtnPrimary")
        self.btn_yt_music.setCursor(Qt.PointingHandCursor)
        self.btn_yt_music.clicked.connect(self.go_yt_music_playlists)
        header_layout.addWidget(self.btn_yt_music)

        self.btn_yt_regular = QPushButton("YouTube Standard")
        self.btn_yt_regular.setObjectName("NavBtn")
        self.btn_yt_regular.setCursor(Qt.PointingHandCursor)
        self.btn_yt_regular.clicked.connect(self.go_yt_regular_playlists)
        header_layout.addWidget(self.btn_yt_regular)

        self.btn_login = QPushButton("Zaloguj się (Konto Google)")
        self.btn_login.setObjectName("NavBtn")
        self.btn_login.setCursor(Qt.PointingHandCursor)
        self.btn_login.clicked.connect(self.go_login)
        header_layout.addWidget(self.btn_login)

        header_layout.addStretch()

        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("Wklej link do playlisty lub wideo YouTube...")
        self.url_input.setFixedHeight(32)
        self.url_input.setFixedWidth(280)
        self.url_input.returnPressed.connect(self.load_custom_url)
        header_layout.addWidget(self.url_input)

        self.btn_load_url = QPushButton("Odtwórz")
        self.btn_load_url.setObjectName("NavBtn")
        self.btn_load_url.setCursor(Qt.PointingHandCursor)
        self.btn_load_url.clicked.connect(self.load_custom_url)
        header_layout.addWidget(self.btn_load_url)

        main_layout.addWidget(header_frame)

        # --- GŁÓWNY WIDOK: BOCZNY PASEK + PRZEGLĄDARKA ---
        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(1)

        sidebar_frame = QFrame()
        sidebar_frame.setObjectName("SidebarCard")
        sidebar_layout = QVBoxLayout(sidebar_frame)
        sidebar_layout.setContentsMargins(12, 14, 12, 14)
        sidebar_layout.setSpacing(10)

        lbl_side = QLabel("Szybka Nawigacja")
        lbl_side.setObjectName("SectionHeader")
        sidebar_layout.addWidget(lbl_side)

        self.quick_list = QListWidget()
        self.quick_list.setObjectName("QuickList")

        self.nav_items = [
            ("Moja Biblioteka (Playlisty)", "https://music.youtube.com/library/playlists"),
            ("Polubione utwory (Liked)", "https://music.youtube.com/playlist?list=LM"),
            ("Główna YouTube Music", "https://music.youtube.com/"),
            ("Odkrywaj (Explore)", "https://music.youtube.com/explore"),
            ("YouTube - Playlisty konta", "https://www.youtube.com/feed/library"),
            ("Historia odtwarzania", "https://music.youtube.com/history"),
        ]

        for title, _ in self.nav_items:
            self.quick_list.addItem(QListWidgetItem(title))

        self.quick_list.currentRowChanged.connect(self.on_quick_nav_selected)
        sidebar_layout.addWidget(self.quick_list)

        lbl_info = QLabel("Zaloguj się raz, a sesja i konto Premium pozostaną zapamiętane.")
        lbl_info.setObjectName("YTHint")
        lbl_info.setWordWrap(True)
        sidebar_layout.addWidget(lbl_info)

        sidebar_frame.setFixedWidth(240)
        splitter.addWidget(sidebar_frame)

        if WEBENGINE_AVAILABLE:
            self.browser = QWebEngineView()
            self.browser.setPage(self.web_page)
            self.browser.titleChanged.connect(self.on_title_changed)
            self.browser.urlChanged.connect(self.on_url_changed)
            splitter.addWidget(self.browser)
        else:
            fallback = QFrame()
            fallback.setObjectName("SidebarCard")
            fb_layout = QVBoxLayout(fallback)
            fb_layout.setAlignment(Qt.AlignCenter)
            fb_lbl = QLabel(
                "Moduł QtWebEngineWidgets nie jest zainstalowany.\n"
                "Zainstaluj PySide6-Addons lub użyj przycisku powyżej, aby otworzyć link w przeglądarce."
            )
            fb_lbl.setAlignment(Qt.AlignCenter)
            fb_lbl.setWordWrap(True)
            fb_layout.addWidget(fb_lbl)
            splitter.addWidget(fallback)

        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        main_layout.addWidget(splitter, stretch=1)

        # --- DOLNY PASEK ODTWARZACZA ---
        player_bar = QFrame()
        player_bar.setObjectName("PlayerBar")
        player_layout = QHBoxLayout(player_bar)
        player_layout.setContentsMargins(16, 8, 16, 8)

        self.lbl_now_playing = QLabel("Status: Gotowy")
        self.lbl_now_playing.setObjectName("PlayerTitle")
        player_layout.addWidget(self.lbl_now_playing)

        player_layout.addStretch()

        btn_back = QPushButton("◀")
        btn_back.setObjectName("NavBtn")
        btn_back.setFixedWidth(36)
        btn_back.setEnabled(WEBENGINE_AVAILABLE)
        if self.browser:
            btn_back.clicked.connect(self.browser.back)
        player_layout.addWidget(btn_back)

        btn_forward = QPushButton("▶")
        btn_forward.setObjectName("NavBtn")
        btn_forward.setFixedWidth(36)
        btn_forward.setEnabled(WEBENGINE_AVAILABLE)
        if self.browser:
            btn_forward.clicked.connect(self.browser.forward)
        player_layout.addWidget(btn_forward)

        btn_reload = QPushButton("⟳")
        btn_reload.setObjectName("NavBtn")
        btn_reload.setFixedWidth(36)
        btn_reload.setEnabled(WEBENGINE_AVAILABLE)
        if self.browser:
            btn_reload.clicked.connect(self.browser.reload)
        player_layout.addWidget(btn_reload)

        main_layout.addWidget(player_bar)

    def load_stylesheet(self):
        base_dir = os.path.dirname(os.path.abspath(__file__))
        css_path = os.path.join(base_dir, "ffbCreatorFile", "css", "yt.qss")
        if os.path.exists(css_path):
            with open(css_path, "r", encoding="utf-8") as f:
                self.setStyleSheet(f.read())

    def _open_url(self, url_str: str):
        qurl = QUrl(url_str)
        if self.browser is not None:
            self.browser.load(qurl)
        else:
            QDesktopServices.openUrl(qurl)

    def go_yt_music_playlists(self):
        self._open_url("https://music.youtube.com/library/playlists")

    def go_yt_regular_playlists(self):
        self._open_url("https://www.youtube.com/feed/library")

    def go_login(self):
        self._open_url("https://accounts.google.com/ServiceLogin?service=youtube")

    def on_quick_nav_selected(self, index):
        if 0 <= index < len(self.nav_items):
            self._open_url(self.nav_items[index][1])

    def load_custom_url(self):
        raw = self.url_input.text().strip()
        if not raw:
            return
        if not raw.startswith("http://") and not raw.startswith("https://"):
            raw = "https://" + raw
        self._open_url(raw)

    def on_title_changed(self, title):
        clean_title = title.replace(" - YouTube Music", "").replace(" - YouTube", "")
        self.lbl_now_playing.setText(f"Odtwarzacz: {clean_title}")

    def on_url_changed(self, qurl):
        self.url_input.setText(qurl.toString())

    def closeEvent(self, event):
        if self.browser is not None:
            self.browser.setPage(None)
        if self.web_page is not None:
            self.web_page.deleteLater()
            self.web_page = None
        super().closeEvent(event)


def main():
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (
        "--autoplay-policy=no-user-gesture-required --enable-features=AudioServiceOutOfProcess"
    )
    app = QApplication(sys.argv)
    window = YTPlaylistApp()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
