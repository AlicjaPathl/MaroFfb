"""JavaScript code generators for Chromium WebEngine control of YouTube & YouTube Music."""


class RadioJSInjector:
    """Generates robust JS snippets injected into QWebEnginePage."""

    @staticmethod
    def build_sync_js(target_sec: float, playing: bool, max_drift_sec: float = 0.5) -> str:
        """Builds resilient YouTube/YT Music synchronization script.

        - max_drift_sec <= 0: unconditional seek (e.g. on URL change)
        - max_drift_sec > 0: seeks only when difference exceeds threshold
        - Auto-resync: if client manually pauses or video ends, forces play to stay in sync with host!
        """
        play_clause = ""
        if playing:
            play_clause = """
                if (v.paused || v.ended) {
                    v.play().catch(function(e){ console.log('[RadioSync] play error:', e); });
                }
            """
        else:
            play_clause = """
                if (!v.paused) {
                    v.pause();
                }
            """

        return f"""
        (function() {{
            var v = document.querySelector('video');
            if (!v) return;
            var drift = Math.abs(v.currentTime - {target_sec:.3f});
            if ({max_drift_sec:.3f} <= 0 || drift > {max_drift_sec:.3f}) {{
                v.currentTime = {target_sec:.3f};
            }}
            {play_clause}
        }})();
        """

    @staticmethod
    def build_ad_skip_js() -> str:
        """Fast ad detector and skipper: clicks skip buttons, fast-forwards unskippable ads."""
        return """
        (function() {
            var v = document.querySelector('video');
            var isAd = document.querySelector('.ad-showing, .ad-interrupting, ytd-player-legacy-desktop-watch-ads-renderer') !== null;

            // 1. Click skip buttons if available
            var skipSelectors = [
                '.ytp-ad-skip-button',
                '.ytp-ad-skip-button-modern',
                '.ytp-ad-skip-button-slot button',
                '.ytp-skip-ad-button',
                'button.ytp-ad-skip-button-modern',
                '.videoAdUiSkipButton',
                '#skip-button\\\\:5 button'
            ];
            for (var i = 0; i < skipSelectors.length; i++) {
                var btn = document.querySelector(skipSelectors[i]);
                if (btn && btn.offsetParent !== null) {
                    btn.click();
                    return { isAd: true, skipped: true };
                }
            }

            // 2. If unskippable ad is currently playing: speed up x16 to finish quickly
            if (isAd && v) {
                try {
                    v.playbackRate = 16.0;
                    v.muted = true;
                } catch(e) {}
                return { isAd: true, speedup: true };
            } else if (v && v.playbackRate > 2.0) {
                // Restore normal playback speed when ad finishes
                v.playbackRate = 1.0;
            }

            return { isAd: false, skipped: false };
        })();
        """

    @staticmethod
    def build_anti_pause_js() -> str:
        """Dismisses 'Video paused. Continue watching?' and 'Are you still watching?' prompts."""
        return """
        (function() {
            // Dismiss YouTube "Still watching?" confirm dialogs
            var confirmBtn = document.querySelector('yt-confirm-dialog-renderer #confirm-button button, .yt-spec-button-shape-next--filled');
            if (confirmBtn && confirmBtn.offsetParent !== null) {
                confirmBtn.click();
            }
        })();
        """

    @staticmethod
    def build_track_info_extractor_js() -> str:
        """Extracts current song title, artist, duration, current time and play state from YT / YT Music."""
        return """
        (function() {
            var v = document.querySelector('video');
            var title = "";
            var artist = "";

            // Check YT Music metadata
            var ytmTitle = document.querySelector('ytmusic-player-bar .title');
            var ytmByline = document.querySelector('ytmusic-player-bar .byline a');
            if (ytmTitle) {
                title = ytmTitle.textContent.trim();
                if (ytmByline) artist = ytmByline.textContent.trim();
            }

            // Fallback to standard YouTube
            if (!title) {
                var ytTitle = document.querySelector('h1.ytd-watch-metadata yt-formatted-string, #title h1 yt-formatted-string');
                if (ytTitle) title = ytTitle.textContent.trim();
                var ytChannel = document.querySelector('ytd-channel-name a');
                if (ytChannel) artist = ytChannel.textContent.trim();
            }

            return {
                title: title,
                artist: artist,
                currentTime: v ? v.currentTime : 0.0,
                duration: v ? v.duration : 0.0,
                paused: v ? v.paused : true,
                ended: v ? v.ended : false
            };
        })();
        """

    @staticmethod
    def build_anti_echo_js() -> str:
        """Prevents duplicate/background <video> or <audio> elements from echoing."""
        return """
        (function() {
            var media = document.querySelectorAll('video, audio');
            if (!media || media.length <= 1) return;
            var primary = document.querySelector('#movie_player video, video');
            for (var i = 0; i < media.length; i++) {
                if (media[i] !== primary) {
                    try {
                        media[i].muted = true;
                        if (!media[i].paused) media[i].pause();
                    } catch(e) {}
                }
            }
        })();
        """
