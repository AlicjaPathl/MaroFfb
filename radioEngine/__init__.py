"""
radioEngine — System radia MaroFFB.

Zarządza kanałami radiowymi, slotami kont YT i broadcastem muzyki do FS.
Każdy slot (konto YT) może hostować DOKŁADNIE 1 kanał.
Aby hostować więcej kanałów, musisz dodać kolejne konta (profile przeglądarki).
"""

from radioEngine.engine import RadioEngine, RadioSlot
from radioEngine.broadcaster import RadioBroadcaster

__all__ = ["RadioEngine", "RadioSlot", "RadioBroadcaster"]
