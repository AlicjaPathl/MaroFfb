# MaroFFB Studio v3.0.0

Zaawansowany system **Force Feedback**, **H-Shiftera (18 biegów + D/N/R)**, **synchronizowanego radia multiplayer (YT Music)** oraz **czatu graczy (grupowy + gospodarstwa)** dla **Farming Simulator 22** i **Farming Simulator 25** na **Windows** i **Linux**.

---

## Pobieranie i uruchomienie

Gotowe pliki znajdują się w zakładce **[GitHub Releases](https://github.com/AlicjaPathl/MaroFfb/releases)**:

- **Windows 10 / 11 (x64):** pobierz i uruchom `MaroFFB_Studio_Windows.exe` *(nie wymaga Pythona ani instalatora)*.
- **Linux (x86_64):**
  ```bash
  chmod +x MaroFFB_Studio_Linux
  ./MaroFFB_Studio_Linux
  ```
- **Mody FS22 i FS25:**
  1. Uruchom **MaroFFB Studio**, otwórz zakładkę **Instalator (FS22 & FS25)** i kliknij **Zainstaluj we wszystkich**, **lub**
  2. Ręcznie skopiuj `FS22_maroFfb.zip` / `FS25_maroFfb.zip` do katalogu `mods/` gry (`Documents/My Games/FarmingSimulator202X/mods/`).

---

## Lokalizacja konfiguracji i logów
- **Konfiguracja profili FFB:**
  - Windows: `%APPDATA%\MaroFFB_Studio\maroffb_profiles.json`
  - Linux: `~/.config/MaroFFB_Studio/maroffb_profiles.json`
- **Ustawienia moda w grze:** `Documents/My Games/FarmingSimulator202X/modSettings/maroFfb.xml` (edytowalne też w grze pod **ESC → Ustawienia**).
- **Weryfikacja sum SHA256:** `sha256sum -c SHA256SUMS.txt`

## Budowanie lokalne
```bash
python -m venv .venv
pip install -r requirements.txt
python build.py check
python build.py validate
python -m unittest discover -s tests -v
python build.py release-all
```
