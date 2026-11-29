# MaroFFB Studio v2.0.0

Zaawansowany system **Force Feedback**, **H-Shiftera (18 biegów + D/N/R)** oraz **synchronizowanego radia multiplayer (YT Music)** dla **Farming Simulator 22** i **Farming Simulator 25** na **Windows** i **Linux**.

---

## Pobieranie i instalacja

Gotowe paczki znajdują się w zakładce **[GitHub Releases](https://github.com/AlicjaPathl/MaroFfb/releases)**:

### Windows 10 / 11 (x64)
- **Wersja przenośna (bez instalatora):** pobierz i uruchom `MaroFFB_Studio_Windows.exe`.
- **Instalator Windows:** pobierz i uruchom `MaroFFB_Studio_Setup.exe` (tworzy skróty w Menu Start/Pulpicie i deinstalator).
- *Nie wymaga instalowania Pythona.*

### Linux
- **Debian / Ubuntu (`.deb`):**
  ```bash
  sudo apt update && sudo apt install ./maroffb-studio_2.0.0_amd64.deb
  ```
- **Fedora (`.rpm`):**
  ```bash
  sudo dnf install ./maroffb-studio-2.0.0-1.x86_64.rpm
  ```
- **Arch Linux / CachyOS (`.pkg.tar.zst`):**
  ```bash
  sudo pacman -U ./maroffb-studio-2.0.0-1-x86_64.pkg.tar.zst
  ```
- **AppImage (uniwersalny, bez instalacji):**
  ```bash
  chmod +x MaroFFB_Studio-x86_64.AppImage
  ./MaroFFB_Studio-x86_64.AppImage
  ```
- **Flatpak:**
  ```bash
  flatpak install --user MaroFFB_Studio-x86_64.flatpak
  flatpak run io.github.alicyapathl.MaroFFB
  ```
- **Samodzielna binarka Linux:**
  ```bash
  chmod +x MaroFFB_Studio_Linux
  ./MaroFFB_Studio_Linux
  ```

### Mody FS22 i FS25
1. Uruchom **MaroFFB Studio**, otwórz zakładkę **Instalator (FS22 & FS25)** i kliknij **Zainstaluj we wszystkich**, **lub**
2. Ręcznie skopiuj `FS22_maroFfb.zip` / `FS25_maroFfb.zip` do katalogu `mods/` gry:
   - **FS22:** `Documents/My Games/FarmingSimulator2022/mods/`
   - **FS25:** `Documents/My Games/FarmingSimulator2025/mods/`

---

## Lokalizacja konfiguracji i logów
- **Konfiguracja profili FFB:**
  - Windows: `%APPDATA%\MaroFFB_Studio\maroffb_profiles.json`
  - Linux: `~/.config/MaroFFB_Studio/maroffb_profiles.json`
- **Ustawienia moda w grze:** `Documents/My Games/FarmingSimulator202X/modSettings/maroFfb.xml` (edytowalne też w grze pod **ESC → Ustawienia**).
- **Logi na żywo:** zakładka **Diagnostyka & Logi** w aplikacji.

## Rozwiązywanie typowych problemów
- **Brak FFB na kierownicy w Linuxie:** upewnij się, że użytkownik należy do grupy `input` (`sudo usermod -aG input $USER` i przeloguj się).
- **Gra nie łączy się z aplikacją:** sprawdź czy mod `FS22_maroFfb.zip` / `FS25_maroFfb.zip` jest aktywowany na liście modów przy uruchamianiu zapisu oraz czy port UDP `49800` nie jest blokowany lokalnie.
- **Weryfikacja sum SHA256:**
  ```bash
  sha256sum -c SHA256SUMS.txt
  ```

## Odinstalowywanie
- **Windows Setup:** Panel sterowania / Ustawienia → Aplikacje → *MaroFFB Studio* → Odinstaluj (dane użytkownika w `%APPDATA%` pozostają nienaruszone).
- **Debian/Ubuntu:** `sudo apt remove maroffb-studio`
- **Fedora:** `sudo dnf remove maroffb-studio`
- **Arch/CachyOS:** `sudo pacman -R maroffb-studio`
- **Flatpak:** `flatpak uninstall io.github.alicyapathl.MaroFFB`

---

## Instrukcja developerska i budowanie lokalne

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate | Linux: source .venv/bin/activate
pip install -r requirements.txt

# Testy, sprawdzenie składni i walidacja modów
python build.py check
python build.py validate
python -m unittest discover -s tests -v

# Budowa i instalacja modów do lokalnych gier
python build.py install

# Uruchomienie GUI
python ffbGui.py
```

### Tworzenie wydania (Release)
1. Zaktualizuj wersję w [`connectEngine/version.py`](connectEngine/version.py) oraz [`RELEASE_NOTES.md`](RELEASE_NOTES.md).
2. Wypchnij tag semantyczny `vX.Y.Z`:
   ```bash
   git tag v2.0.0
   git push origin v2.0.0
   ```
3. Workflow [`.github/workflows/release.yml`](.github/workflows/release.yml) automatycznie zbuduje, przetestuje, wygeneruje `SHA256SUMS.txt` + `sbom.cdx.json` i opublikuje GitHub Release.
