"""MaroFFB Radio Engine sub-package.

Modules:
  - engine: RadioEngine & RadioSlot management
  - audio_manager: Discord/Signal anti-echo browser audio mute
  - js_injector: Resilient JS injection for YouTube & YT Music (sync, ad-skip, anti-pause)
  - broadcaster: Host sync broadcaster (UDP & FS XML command bridge)
  - sync: Client time-drift synchronizer
  - ad_guard: Automatic ad detector and skipper
  - presets: Curated radio stations and streams
  - models: RadioTrack and RadioStation data structures
  - yt_playlist: Playlist parsing utilities
"""

from .engine import RadioEngine, RadioSlot
from .audio_manager import RadioAudioManager, VOICE_APP_PROCESSES
from .js_injector import RadioJSInjector
from .models import RadioTrack, RadioStation
from .presets import BUILTIN_STATIONS
from .broadcaster import RadioBroadcaster
from .sync import RadioUDPServer, RadioSyncState, RadioPacket, PKT_RADIO_SYNC
from .ad_guard import RadioAdGuard
from .yt_playlist import YTPlaylistApp

__all__ = [
    "RadioEngine",
    "RadioSlot",
    "RadioAudioManager",
    "VOICE_APP_PROCESSES",
    "RadioJSInjector",
    "RadioTrack",
    "RadioStation",
    "BUILTIN_STATIONS",
    "RadioBroadcaster",
    "RadioUDPServer",
    "RadioSyncState",
    "RadioPacket",
    "PKT_RADIO_SYNC",
    "RadioAdGuard",
    "YTPlaylistApp",
]
