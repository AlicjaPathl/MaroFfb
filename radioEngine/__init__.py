"""
radioEngine — System radia MaroFFB.

Zarządza kanałami radiowymi, slotami kont YT i broadcastem muzyki do FS.
Każdy slot (konto YT) może hostować DOKŁADNIE 1 kanał.
Aby hostować więcej kanałów, musisz dodać kolejne konta (profile przeglądarki).

Nowe komponenty v1.1:
- sync.py     : Protokół synchronizacji P2P (RadioSyncState, RadioUDPServer, RadioPacket)
- ad_guard.py : Detekcja reklam YT + koordynacja pauzy multiplayer
"""

from radioEngine.engine import RadioEngine, RadioSlot
from radioEngine.broadcaster import RadioBroadcaster
from radioEngine.sync import RadioSyncState, RadioUDPServer, RadioPacket
from radioEngine.ad_guard import AdGuard

__all__ = [
    "RadioEngine", "RadioSlot", "RadioBroadcaster",
    "RadioSyncState", "RadioUDPServer", "RadioPacket",
    "AdGuard",
]
