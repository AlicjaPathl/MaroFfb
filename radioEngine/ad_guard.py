"""
radioEngine/ad_guard.py
Detekcja reklam w YouTube Music (QWebEngineView) + koordynacja pauzy multiplayer.

Mechanizm:
1. Co 1s sprawdza JS na stronie YT Music czy video ma klasę reklamy
2. Gdy wykryje reklamę → wysyła PKT_AD_START do Lua przez UDP
3. Lua rozgłasza PKT_AD_PAUSE do wszystkich graczy
4. Gdy reklama kończy się → wysyła PKT_AD_RESUME z dokładnym timestampem ms
5. Wszyscy gracze wznawiają od tego samego punktu
"""
import json
import time
from typing import Optional, Callable


# JavaScript do wstrzyknięcia w przeglądarkę YT Music
# Wykrywa reklamę i zwraca jej stan
_JS_CHECK_AD = """
(function() {
    var video = document.querySelector('video');
    if (!video) return JSON.stringify({ ad: false, duration: 0, pos: 0, playing: false, title: '', url: window.location.href });

    // YT Music używa tych klas dla reklam
    var isAd = (
        document.querySelector('.ad-showing') !== null ||
        document.querySelector('[class*="ad-interrupting"]') !== null ||
        document.querySelector('.ytp-ad-player-overlay') !== null ||
        (video.duration > 0 && video.duration < 35 && document.querySelector('.ytp-ad-skip-button') !== null)
    );

    // Czas trwania reklamy
    var adDuration = 0;
    if (isAd) {
        var skipBtn = document.querySelector('.ytp-ad-skip-button, .ytp-ad-skip-button-modern, .ytp-skip-ad-button, button.ytp-ad-skip-button-modern, .videoAdUiSkipButton');
        if (skipBtn) {
            try { skipBtn.click(); } catch(e) {}
        }
        adDuration = Math.round((video.duration || 30) * 1000);
        var remaining = document.querySelector('.ytp-ad-duration-remaining');
        if (remaining && remaining.textContent) {
            var parts = remaining.textContent.trim().split(':');
            if (parts.length === 2) {
                adDuration = (parseInt(parts[0]) * 60 + parseInt(parts[1])) * 1000;
            }
        }
    }

    var titleEl = document.querySelector('ytmusic-player-bar .title');
    var title = titleEl ? titleEl.textContent.trim() : document.title.replace(' - YouTube Music','').replace(' - YouTube','').trim();

    return JSON.stringify({
        ad: isAd,
        duration: adDuration,
        pos: Math.round((video.currentTime || 0) * 1000),
        playing: !video.paused,
        title: title,
        url: window.location.href
    });
})();
"""

_JS_SEEK_AND_PLAY = """
(function(posMs) {
    var video = document.querySelector('video');
    if (video) {
        video.currentTime = posMs / 1000.0;
        video.play().catch(function(){});
    }
})(%d);
"""

_JS_PAUSE = """
(function() {
    var video = document.querySelector('video');
    if (video) { video.pause(); }
})();
"""


class AdGuard:
    """
    Monitoruje stronę YT Music w QWebEngineView i koordynuje pauzy reklamowe
    przez RadioUDPServer.
    """

    def __init__(self, udp_server, state):
        """
        udp_server: RadioUDPServer — do wysyłania komend
        state: RadioSyncState — wspólny stan synchronizacji
        """
        self.udp = udp_server
        self.state = state

        self._page = None          # QWebEnginePage — ustawiane przez GUI
        self._is_host = False
        self._ad_in_progress = False
        self._ad_start_wall: float = 0.0
        self._ad_duration_ms: float = 0.0

        # Callback wywoływany gdy zmieni się tytuł/URL (dla GUI)
        self.on_track_change: Optional[Callable] = None
        # Callback dla powiadomień reklamowych (dla GUI)
        self.on_ad_event: Optional[Callable] = None

    def set_page(self, page):
        """Ustaw stronę QWebEngine do monitorowania."""
        self._page = page

    def set_host(self, is_host: bool):
        self._is_host = is_host

    def tick(self):
        """
        Wywoływana co 1 sekundę przez timer w GUI.
        Sprawdza stan reklamy i odtwarzania.
        """
        if self._page is None:
            return
        self._page.runJavaScript(_JS_CHECK_AD, self._on_js_result)

    def _on_js_result(self, result):
        if isinstance(result, str) and result.startswith("{"):
            try:
                result = json.loads(result)
            except Exception:
                result = None
        if not isinstance(result, dict):
            return

        is_ad = bool(result.get("ad", False))
        duration_ms = float(result.get("duration", 30000))
        pos_ms = float(result.get("pos", 0))
        playing = bool(result.get("playing", False))
        title = str(result.get("title", ""))
        url = str(result.get("url", ""))

        # Powiadom GUI o zmianie tytułu
        if self.on_track_change and (title or url):
            self.on_track_change(title, url, pos_ms, playing)

        # Obsługa reklamy
        if is_ad and not self._ad_in_progress:
            self._ad_in_progress = True
            self._ad_start_wall = time.time()
            self._ad_duration_ms = duration_ms if duration_ms > 0 else 30000

            # Powiadom innych graczy przez Lua
            self.udp.send(
                "ad_start",
                duration_ms=self._ad_duration_ms,
                by=self.state.host_name or "Gracz",
            )
            if self.on_ad_event:
                self.on_ad_event("start", self._ad_duration_ms)

        elif not is_ad and self._ad_in_progress:
            # Reklama skończyła się
            self._ad_in_progress = False
            elapsed_ms = (time.time() - self._ad_start_wall) * 1000.0

            # Jeśli jesteśmy hostem — wysyłamy RESUME z pozycją muzyki
            if self._is_host:
                resume_pos = self.state.get_current_pos_ms() + elapsed_ms
                self.udp.send(
                    "ad_resume",
                    pos_ms=resume_pos,
                    channel=self.state.channel,
                )
                # Seek lokalnie do właściwej pozycji
                if self._page:
                    self._page.runJavaScript(_JS_SEEK_AND_PLAY % int(resume_pos))

            if self.on_ad_event:
                self.on_ad_event("end", 0)

    def pause_playback(self):
        """Zatrzymaj odtwarzanie (wywołanie przez GUI gdy PKT_AD_PAUSE przychodzi)."""
        if self._page:
            self._page.runJavaScript(_JS_PAUSE)

    def resume_at(self, pos_ms: float):
        """Wznów odtwarzanie od pozycji pos_ms (wywołanie po PKT_AD_RESUME)."""
        if self._page:
            self._page.runJavaScript(_JS_SEEK_AND_PLAY % int(pos_ms))

    def get_playback_state(self, callback):
        """
        Asynchronicznie pobiera stan odtwarzania.
        callback(dict): {pos_ms, playing, title, url}
        """
        if self._page is None:
            callback({"pos_ms": 0, "playing": False, "title": "", "url": ""})
            return

        def _wrap(result):
            if isinstance(result, dict):
                callback({
                    "pos_ms": result.get("pos", 0),
                    "playing": result.get("playing", False),
                    "title": result.get("title", ""),
                    "url": result.get("url", ""),
                })
            else:
                callback({"pos_ms": 0, "playing": False, "title": "", "url": ""})

        self._page.runJavaScript(_JS_CHECK_AD, _wrap)


RadioAdGuard = AdGuard
__all__ = ["AdGuard", "RadioAdGuard"]

