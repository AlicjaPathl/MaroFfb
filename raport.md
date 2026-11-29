# Raport Projektu: maroFfb & ffbGui (FS25)

## 1. Podsumowanie
Projekt został przekształcony w zintegrowany ekosystem obsługi biegów oraz sprzętowego Force Feedback dla **Farming Simulator 25**. Oryginalny mod *Extra Gears* z FS22 został przepisany i połączony z nowym systemem **maroFfb**, a aplikacja graficzna **ffbGui.py** (PySide6 + evdev) zapewnia bezpośrednie sterowanie kierownicą oraz odbiór telemetrii z gry.

---

## 2. Zrealizowane Elementy

### A. Mod do gry FS25: `maroFfb`
- **Lokalizacja źródeł:** `maroFfbFS25SRC/`
- **Paczka wynikowa:** `build/maroffb/FS25_maroFfb.zip`
- **Integracja mechanizmów:**
  1. **Splitter biegów (+0, +6, +12, +18):**
     - Sekwencyjne przełączanie przyciskami UP/DOWN.
     - Pełna pętla: `0` $\rightarrow$ `6` $\rightarrow$ `12` $\rightarrow$ `18` $\rightarrow$ `0`.
     - Przeliczanie: $\text{Bieg w grze} = \text{Splitter} + \text{Fizyczny bieg shiftera}$.
  2. **Shifter fizyczny & Bieg jałowy (Neutral):**
     - Obsługa pozycji 1–8.
     - Automatyczne wykrywanie luzu (gdy żaden bieg nie jest wbity $\rightarrow$ `gear = 0`).
  3. **Obsługa Automata (D / N / R na shifterze):**
     - Bieg 1 = **D** (Drive, kierunek do przodu `direction = 1`).
     - Bieg 2 = **N** (Neutral, bieg jałowy).
     - Bieg 3 = **R** (Reverse, bieg wsteczny `direction = -1`).
     - Pełna zgodność z manualnym nawrotnikiem FS25.
  4. **HUD w grze:**
     - Umieszczony w prawym dolnym rogu ekranu (`Splitter: +12 | Fiz: 4 (Bieg 16)`).
  5. **Menu ustawień pod `Ctrl + /`:**
     - Nakładkowe menu w stylu Courseplay z podglądem parametrów i stanu modułu.
  6. **Mostek telemetrii w RAM (`< 1 ms` latencji):**
     - Eksport danych do `/dev/shm/maroffb_telemetry.json` (zmierzony czas zapisu/odczytu: ok. **0.1 ms**).

### B. Aplikacja sterująca: `ffbGui.py` (PySide6 + evdev)
- **Modułowa stylistyka (`ffbCreatorFile/css/`):**
  - `base.qss` – okno główne i typografia.
  - `tabs.qss` – stylizacja zakładek.
  - `buttons.qss` – przyciski akcji i zatrzymania.
  - `inputs.qss` – listy i suwaki z gradientami.
  - `panels.qss` – karty i ramki informacyjne.
  - `terrain.qss` – HUD telemetrii i lista presetów.
  - `udp.qss` – wskaźniki połączenia telemetrycznego.
- **Dostępne zakładki:**
  1. **Telemetria FS25 (Live):** Odbiór danych w czasie rzeczywistym z RAM / UDP 49800 oraz automatyczne generowanie sił FFB (opór od prędkości i masy, drgania od obrotów silnika, wstrząsy przy poślizgu kół).
  2. **Symulator Terenu (Terrain):** 10 gotowych scenariuszy (m.in. ciągnik w bruzdach, tir na autostradzie/bruku/błocie, kombajn, 4x4) i fizyczna symulacja nierówności na kierownicy.
  3. **Stałe FFB (Direct):** Ręczny suwak siły stałej (-100% .. +100%) z szybkimi nastawami i centrowaniem.
  4. **Profile Symulatora:** Nastawy kąta obrotu, tłumienia i tarcia.
  5. **Diagnostyka & Logi:** Pełny raport sprzętowy evdev (wspierane efekty FFB, stan urządzenia).

### C. System budowania: `Makefile`
- `make` / `make all` – buduje wszystkie mody (FS25 i FS22).
- `make maroffb` – buduje wyłącznie paczkę `FS25_maroFfb.zip`.
- `make maroffb_fs22` – buduje wyłącznie paczkę `FS22_maroFfb.zip`.
- `make add` – kompiluje mod FS25 i automatycznie kopiuje go do katalogu `/home/neon/Desktop/FS25 Mody/`.
- `make add_fs22` – kompiluje mod FS22 i automatycznie kopiuje go do katalogu `/home/neon/Desktop/FS22 Mody/`.
- `make clean` – czyści katalog `build/`.

---

## 3. Instrukcja Uruchomienia

1. **Wdrożenie modu do gry:**
   ```bash
   make add
   ```
2. **Uruchomienie panelu FFB:**
   ```bash
   python3 ffbGui.py
   ```
3. **W grze FS25:**
   - Aktywuj mod **maroFfb** na liście modyfikacji.
   - Użyj skrótu `Ctrl + /`, aby wywołać okno kontrolne modu w kabinie pojazdu.
