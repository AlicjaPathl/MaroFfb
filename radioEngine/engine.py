"""
RadioEngine — silnik zarządzania kanałami radiowymi i slotami kont YT.

Zasada: 1 slot (konto YT) = max 1 hostowany kanał.
Dodanie drugiego konta pozwala hostować drugi kanał.
"""
import os
import json
from typing import List, Optional, Dict, Any

try:
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWebEngineCore import (
        QWebEngineProfile,
        QWebEnginePage,
        QWebEngineSettings,
    )
    from PySide6.QtCore import QUrl

    WEBENGINE_OK = True
except ImportError:
    QWebEngineView = None  # type: ignore[misc]
    QWebEngineProfile = None  # type: ignore[misc]
    QWebEnginePage = None  # type: ignore[misc]
    QWebEngineSettings = None  # type: ignore[misc]
    WEBENGINE_OK = False


class RadioSlot:
    """
    Pojedynczy slot — reprezentuje jedno konto YT / profil przeglądarki.
    Może hostować co najwyżej 1 kanał radiowy.
    """

    def __init__(self, profile_name: str, profile_dir: str, parent=None):
        self.profile_name: str = profile_name
        self.profile_dir: str = profile_dir
        self.channel: Optional[str] = None  # np. "1.00"
        self.is_hosting: bool = False

        # WebEngine objects — tworzone leniwie w create_browser()
        self.profile: Any = None
        self.page: Any = None
        self.browser: Any = None
        self._parent = parent

    @property
    def is_free(self) -> bool:
        return not self.is_hosting

    def create_browser(self) -> bool:
        """Tworzy instancję QWebEngineView z dedykowanym profilem. Zwraca True jeśli sukces."""
        if not WEBENGINE_OK:
            return False
        if self.browser is not None:
            return True  # już utworzona

        self.profile = QWebEngineProfile(f"MaroFFB_Radio_{self.profile_name}", self._parent)
        try:
            cache_dir = os.path.join(self.profile_dir, "cache")
            os.makedirs(self.profile_dir, exist_ok=True)
            os.makedirs(cache_dir, exist_ok=True)
            self.profile.setPersistentStoragePath(self.profile_dir)
            self.profile.setCachePath(cache_dir)
            self.profile.setPersistentCookiesPolicy(
                QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies
            )
        except OSError:
            pass

        self.browser = QWebEngineView()
        self.page = QWebEnginePage(self.profile, self.browser)
        s = self.page.settings()
        s.setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        s.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        s.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
        self.browser.setPage(self.page)
        return True

    def start_hosting(self, channel: str):
        """Rozpocznij hostowanie kanału. Wymaga wcześniejszego create_browser()."""
        self.channel = channel
        self.is_hosting = True

    def stop_hosting(self):
        """Zakończ hostowanie."""
        self.channel = None
        self.is_hosting = False

    def load_yt_music(self):
        """Ładuje stronę YT Music w przeglądarce slotu."""
        if self.browser is not None:
            self.browser.load(QUrl("https://music.youtube.com/library/playlists"))

    def get_playback_state(self, callback):
        """
        Pobiera asynchronicznie stan odtwarzania z przeglądarki.
        callback(dict) z kluczami: pos, playing, title, url
        """
        if self.page is None:
            callback({"pos": 0.0, "playing": False, "title": "", "url": ""})
            return

        js = """
        (function() {
            var v = document.querySelector('video');
            var url = window.location.href;
            if (url.indexOf('watch?v=') === -1) {
                var mp = document.querySelector('#movie_player');
                if (mp && typeof mp.getVideoData === 'function') {
                    var vd = mp.getVideoData();
                    if (vd && vd.video_id) {
                        url = 'https://music.youtube.com/watch?v=' + vd.video_id;
                    }
                }
            }
            if (url.indexOf('watch?v=') === -1) {
                var linkEl = document.querySelector('ytmusic-player-bar a[href*="watch?v="], a.ytp-title-link[href*="watch?v="], a.yt-simple-endpoint[href*="watch?v="]');
                if (linkEl && linkEl.href) {
                    url = linkEl.href;
                }
            }
            var titleEl = document.querySelector('ytmusic-player-bar .title');
            var title = titleEl ? titleEl.textContent.trim() : document.title.replace(' - YouTube Music', '').replace(' - YouTube', '').trim();
            return JSON.stringify({
                pos: v ? (v.currentTime || 0) : 0,
                playing: v ? (!v.paused && !v.ended) : false,
                title: title,
                url: url
            });
        })();
        """

        def _on_result(res):
            if isinstance(res, str) and res.startswith("{"):
                try:
                    res = json.loads(res)
                except Exception:
                    res = None
            if isinstance(res, dict):
                callback(res)
            else:
                callback({"pos": 0.0, "playing": False, "title": "", "url": ""})

        self.page.runJavaScript(js, _on_result)

    def cleanup(self):
        """Czyści zasoby przeglądarki przy zamykaniu."""
        if self.browser is not None:
            self.browser.setPage(None)
        if self.page is not None:
            self.page.deleteLater()
            self.page = None
        self.browser = None
        self.profile = None


class RadioEngine:
    """
    Główny silnik radia. Zarządza listą slotów (kont YT) i kanałami.

    Zasady:
    - 1 slot = max 1 kanał
    - Aby hostować na 2 kanałach trzeba 2 slotów (kont YT)
    - W trybie CLIENT nie potrzeba slotu — dane muzyczne przychodzą z FS telemetrii
    """

    BASE_PROFILE_DIR = (
        os.path.join(os.environ["LOCALAPPDATA"], "MaroFFB_Studio", "yt_profiles")
        if os.name == "nt" and os.environ.get("LOCALAPPDATA")
        else os.path.expanduser("~/.local/share/MaroFFB_YT")
    )

    def __init__(self, parent=None):
        self._parent = parent
        self.slots: List[RadioSlot] = []

        # Domyślne konto
        self.add_account("Domyślne")

    def add_account(self, name: str) -> RadioSlot:
        """Dodaje nowy slot / konto YT z dedykowanym profilem przeglądarki."""
        safe_name = name.replace(" ", "_").replace("/", "_")
        profile_dir = os.path.join(self.BASE_PROFILE_DIR, f"profile_{safe_name}")
        slot = RadioSlot(name, profile_dir, parent=self._parent)
        self.slots.append(slot)
        return slot

    def remove_account(self, index: int) -> bool:
        """Usuwa slot po indeksie. Nie pozwala usunąć ostatniego."""
        if index < 0 or index >= len(self.slots) or len(self.slots) <= 1:
            return False
        slot = self.slots[index]
        slot.stop_hosting()
        slot.cleanup()
        self.slots.pop(index)
        return True

    def get_hosted_channels(self) -> List[str]:
        """Zwraca listę aktualnie hostowanych kanałów."""
        return [s.channel for s in self.slots if s.is_hosting and s.channel]

    def is_channel_hosted(self, channel: str) -> bool:
        """Czy dany kanał jest już hostowany przez któryś slot?"""
        return channel in self.get_hosted_channels()

    def find_free_slot(self) -> Optional[RadioSlot]:
        """Znajduje pierwszy wolny slot."""
        for s in self.slots:
            if s.is_free:
                return s
        return None

    def find_hosting_slot(self, channel: str) -> Optional[RadioSlot]:
        """Znajduje slot hostujący dany kanał."""
        for s in self.slots:
            if s.is_hosting and s.channel == channel:
                return s
        return None

    def can_host(self, channel: str) -> bool:
        """Czy można zacząć hostować dany kanał? (jest wolny slot i kanał nie jest zajęty)"""
        if self.is_channel_hosted(channel):
            return False
        return self.find_free_slot() is not None

    def start_hosting(self, channel: str, slot_index: Optional[int] = None) -> Optional[RadioSlot]:
        """
        Rozpoczyna hostowanie kanału.
        Jeśli slot_index=None, bierze pierwszy wolny slot.
        Zwraca slot lub None jeśli nie można.
        """
        if self.is_channel_hosted(channel):
            return None

        if slot_index is not None:
            if slot_index < 0 or slot_index >= len(self.slots):
                return None
            slot = self.slots[slot_index]
            if not slot.is_free:
                return None
        else:
            slot = self.find_free_slot()
            if slot is None:
                return None

        # Upewnij się że przeglądarka jest gotowa
        if not slot.create_browser():
            return None

        slot.start_hosting(channel)
        current_url = slot.browser.url().toString() if slot.browser is not None else ""
        if "youtube.com" not in current_url:
            slot.load_yt_music()
        return slot

    def stop_hosting(self, channel: str) -> bool:
        """Zatrzymuje hostowanie na danym kanale."""
        slot = self.find_hosting_slot(channel)
        if slot is None:
            return False
        slot.stop_hosting()
        return True

    def get_active_slot(self) -> Optional[RadioSlot]:
        """Zwraca aktualnie hostujący slot (pierwszy aktywny)."""
        for s in self.slots:
            if s.is_hosting:
                return s
        return None

    def cleanup_all(self):
        """Czyści wszystkie zasoby przy zamykaniu aplikacji."""
        for slot in self.slots:
            slot.stop_hosting()
            slot.cleanup()
