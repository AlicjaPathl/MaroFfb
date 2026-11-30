# Raport Projektu: MaroFfb v1.0.0 (FS22 & FS25)

## 1. Podsumowanie
**MaroFfb v1.0.0** to kompletny, dwuplatformowy ekosystem obsługi fizycznego shiftera, sprzętowego Force Feedback oraz zsynchronizowanego radia dla **Farming Simulator 22** i **Farming Simulator 25**. Projekt łączy wspólny rdzeń modu Lua (`maroFfbCommon/`) z portami dla obu wersji gry (`portFs/fs22/`, `portFs/fs25/`) oraz aplikacją desktopową **ffbGui.py** (PySide6).

---

## 2. Zrealizowane Elementy

### A. Mod do gier FS22 i FS25 (`maroFfbCommon/` + `portFs/`)
- **Budowane paczki wynikowe:**
  - `build/maroffb_fs22/FS22_maroFfb.zip` (`descVersion="63"`)
  - `build/maroffb_fs25/FS25_maroFfb.zip` (`descVersion="92"`)
- **Mechanizmy:**
  1. **Splitter biegów (+0, +6, +12, +18)** – zapętlane przełączanie zakresów oraz przeliczanie `Bieg = Splitter + Shifter`.
  2. **Shifter fizyczny 1–8 & automatyczny luz (Neutral)**.
  3. **Obsługa automatu (D / N / R)** – pozycje 1 = Drive, 2 = Neutral, 3 = Reverse.
  4. **Ustawienia w menu `ESC` (`maroFfbSettings.lua`)** – trwały zapis do `modSettings/maroFfb.xml` oraz szybki podgląd pod `Ctrl + /`.
  5. **Telemetria `MaroProtocol v2` (`< 1 ms`)** – zapis do `/dev/shm/maroffb_telemetry.json` lub `modSettings/maroffb_telemetry.json` z cache'owaniem ścieżki.
  6. **Radio kanałowe Multiplayer (`MaroMusicSyncEvent.lua`)** – synchronizacja kanałów `1.00–3.00 MHz` między graczami.

### B. Aplikacja desktopowa: `ffbGui.py` (PySide6)
- **Zakładka `Telemetria Gry (Live)`** – podgląd prędkości, RPM, biegu, splittera, poślizgu, skrętu, masy, kierunku oraz pasek siły FFB na żywo.
- **Zakładka `📻 RADIO`** – zarządzanie slotami kont YouTube (`radioEngine/`) i nadawanie do gry.
- **Zakładka `Silnik Terenu`** – 10 gotowych scenariuszy symulacji nawierzchni (`ffbEngine/`).
- **Zakładka `Stałe FFB (Direct)`** – bezpośrednie testy siły stałej (`-100%` do `+100%`) i centrowania.
- **Zakładka `Profile Symulatora`** – regulacja `Overall Gain`, `Engine Vibe`, `Centering Gain` z trwałym zapisem profili.
- **Zakładka `📦 Instalator (FS22 & FS25)`** – wykrywanie instalacji gry (`connectEngine/discovery.py`) oraz instalacja/aktualizacja/deinstalacja modów (`connectEngine/installer.py`).
- **Zakładka `Diagnostyka & Logi`** – raport sprzętowy (`evdev` na Linuksie / `WinMM` na Windowsie) oraz dziennik zdarzeń.

### C. System budowania i testy (`build.py`, `Makefile`, `tests/`)
- `python build.py check` – walidacja składni wszystkich plików Python i XML.
- `python build.py all` – budowanie paczek `FS22_maroFfb.zip` i `FS25_maroFfb.zip`.
- `python build.py install` – automatyczna instalacja do wykrytych folderów `mods/` dla FS22 i FS25.
- `python -m unittest discover -s tests` – testy jednostkowe protokołu, silnika FFB, instalatora i budowania.
