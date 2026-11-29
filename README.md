# MaroFfb v1.0.0

Zaawansowany mostek telemetrii, obsługa fizycznego shiftera, sprzętowego Force Feedback (`evdev` na Linuksie / `WinMM` na Windowsie) oraz zsynchronizowanego radia multiplayer dla gier **Farming Simulator 22** oraz **Farming Simulator 25**.

## Funkcjonalności

- **Wspólny mod FS22 & FS25** – jeden rdzeń (`maroFfbCommon/`) i dedykowane adaptery portów (`portFs/fs22/`, `portFs/fs25/`).
- **Splitter biegów (+0, +6, +12, +18)** – rozszerzenie zakresów biegów shiftera z zapętlaniem `0 -> 6 -> 12 -> 18 -> 0`.
- **Obsługa automatów (D / N / R)** – pozycje shiftera automatycznie sterują kierunkiem jazdy (`1 = Drive`, `2 = Neutral`, `3 = Reverse`).
- **Ustawienia moda pod klawiszem `ESC`** – sekcja **MaroFFB** w zakładce ustawień gry (FS22 i FS25), zapisywana automatycznie w `modSettings/maroFfb.xml`.
- **Protokół MaroProtocol v2 (< 1 ms)** – eksport danych przez `/dev/shm`, `modSettings/` oraz port UDP `49800`.
- **Radio kanałowe (YouTube + Multiplayer Sync)** – hostowanie kanałów (`1.00–3.00 MHz`) i synchronizacja w grze przez `MaroMusicSyncEvent`.
- **Studio GUI (PySide6)** – telemetria na żywo, 10 scenariuszy terenu, bezpośrednie testy FFB, zapisywane profile symulatora, radio oraz wbudowany **Instalator Modów (FS22 & FS25)**.

## Struktura projektu

- `maroFfbCommon/` – wspólny kod modu dla FS22 i FS25 (logika biegów, telemetria, radio, ustawienia pod `ESC`, tłumaczenia `l10n/`).
- `portFs/fs22/` – adaptery i `modDesc.xml` (`descVersion="63"`) dla **Farming Simulator 22**.
- `portFs/fs25/` – adaptery i `modDesc.xml` (`descVersion="92"`) dla **Farming Simulator 25**.
- `ffbEngine/` – silnik fizyki FFB i modele nawierzchni (`asphalt`, `field`, `grass`, `gravel`).
- `osEngine/` – mostek telemetrii (`fs.py`) i obsługa urządzeń (`linux.py`, `windows.py`).
- `connectEngine/` – wykrywanie instalacji gier (`discovery.py`), instalator modów (`installer.py`) i `MaroProtocol v2` (`protocol.py`).
- `radioEngine/` – sloty przeglądarek YT i broadcaster komend do gry.
- `ffbCreatorFile/css/` – modularne arkusze stylów QSS.
- `ffbGui.py` – główna aplikacja GUI (`MaroFFB & Steering Wheel Studio`).
- `build.py` / `Makefile` – budowanie, walidacja składni i automatyczna instalacja modów.

## Budowanie, instalacja i uruchomienie

```bash
# Sprawdzenie składni i testów jednostkowych
python build.py check
python -m unittest discover -s tests

# Zbudowanie paczek FS22_maroFfb.zip oraz FS25_maroFfb.zip
python build.py all

# Automatyczne wykrycie FS22 i FS25 oraz instalacja modów do mods/
python build.py install

# Uruchomienie aplikacji Studio FFB
python ffbGui.py
```
