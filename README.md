# MaroFfb

Zaawansowany mostek telemetrii, obsługa fizycznego shiftera i sprzętowego Force Feedback (evdev) dla gier **Farming Simulator 22** oraz **Farming Simulator 25**.

## Funkcjonalności

- **Splitter biegów (+0, +6, +12, +18)** – rozszerzenie zakresów biegów shiftera z zapętlaniem `0 -> 6 -> 12 -> 18 -> 0`.
- **Obsługa automatów (D / N / R)** – pozycje shiftera automatycznie sterują kierunkiem jazdy (1 = Drive, 2 = Neutral, 3 = Reverse).
- **Automatyczny bieg jałowy (Neutral)** – wykrywanie pozycji luzu po zwolnieniu biegów.
- **Ultraniska latencja (< 1 ms)** – eksport danych przez pamięć współdzieloną (`/dev/shm` / `modSettings`) oraz port UDP `49800`.
- **Aplikacja GUI (PySide6 + evdev)** – interfejs ze wskaźnikami telemetrii na żywo, profilem symulacji terenu (10 gotowych scenariuszy) oraz bezpośrednim sterowaniem silnikiem FFB kierownicy.
- **Modularne arkusze stylów QSS** – w katalogu `ffbCreatorFile/css/`.

## Struktura projektu

- `maroFfbFS22SRC/` – źródła modu dla Farming Simulator 22
- `maroFfbFS25SRC/` – źródła modu dla Farming Simulator 25
- `extraGearsFS25SRC/` – bazowe źródła ExtraGears dla FS25
- `ffbCreatorFile/css/` – arkusze stylów QSS interfejsu
- `ffbGui.py` – aplikacja kontrolera Force Feedback i telemetrii
- `Makefile` – automatyzacja budowania i instalacji paczek `.zip`

## Budowanie i instalacja

```bash
# Zbudowanie wszystkich paczek .zip
make all

# Instalacja do folderów modów na Pulpicie
make add       # FS25
make add_fs22  # FS22

# Uruchomienie aplikacji FFB
python3 ffbGui.py
```
