# MaroFFB Studio v2.0.0

**Data wydania:** 2026-11-29  
**Repozytorium:** https://github.com/AlicjaPathl/MaroFfb

---

## Nowe funkcje
- **Jednolity silnik fizyki FFB (`ffbEngine`)** — wspólny dla FS22, FS25 i symulatora terenu, z rozkładem 5 składowych na żywo (Nawierzchnia, Silnik RPM, Centrowanie, Tłumik, Zmiana biegu).
- **Bezpośrednia regulacja centrowania kierownicy i nawierzchni** w głównej zakładce *Telemetria*.
- **MaroRadio P2P przez FS Lua + AdGuard** — synchronizacja YT Music w multiplayer przez serwer FS22/FS25 wraz z automatyczną pauzą na czas reklam.
- **Bezpieczny Auto-Updater GitHub** — weryfikacja sum `SHA256SUMS.txt`, obsługa Windows Setup/EXE, AppImage oraz przekazywanie pakietów DEB/RPM/Arch do systemowego menedżera pakietów.
- **Pełna dystrybucja wieloplatformowa**:
  - Windows: `MaroFFB_Studio_Windows.exe` (przenośny) oraz `MaroFFB_Studio_Setup.exe` (instalator Inno Setup)
  - Linux: `MaroFFB_Studio_Linux`, `MaroFFB_Studio-x86_64.AppImage`, `MaroFFB_Studio-x86_64.flatpak`, `.deb` (Debian/Ubuntu), `.rpm` (Fedora), `.pkg.tar.zst` (Arch Linux / CachyOS)
  - Mody: `FS22_maroFfb.zip`, `FS25_maroFfb.zip`
  - Integralność: `SHA256SUMS.txt` oraz `sbom.cdx.json`

## Poprawki
- Wyeliminowano gwałtowne bujanie kierownicą na boki przy pełnej prędkości na autostradzie (`AsphaltTerrain` + martwa strefa centrowania + tłumienie zależne od prędkości).
- Przeniesiono HUD biegów i radia nad prędkościomierz w prawym dolnym rogu ekranu.
- Naprawiono obsługę ustawień moda pod `ESC` w FS22 i FS25 (`BinaryOptionElement` / `CheckedOptionElement`).
- Konfiguracja użytkownika zapisywana jest w katalogu użytkownika (`%APPDATA%\MaroFFB_Studio` / `~/.config/MaroFFB_Studio`).

## Obsługiwane systemy i wymagania
- **Windows 10 / 11 (x64)** — DirectInput8, brak wymogu Pythona w gotowych binarkach.
- **Linux (x86_64)** — Debian/Ubuntu, Fedora, Arch Linux / CachyOS, AppImage, Flatpak (X11/Wayland, dostęp do `/dev/input/event*` dla `evdev`).

## Szybka instalacja
- **Windows (bez instalatora):** uruchom `MaroFFB_Studio_Windows.exe`.
- **Windows (instalator):** uruchom `MaroFFB_Studio_Setup.exe`.
- **Debian / Ubuntu:** `sudo apt install ./maroffb-studio_2.0.0_amd64.deb`
- **Fedora:** `sudo dnf install ./maroffb-studio-2.0.0-1.x86_64.rpm`
- **Arch / CachyOS:** `sudo pacman -U ./maroffb-studio-2.0.0-1-x86_64.pkg.tar.zst`
- **AppImage:** `chmod +x MaroFFB_Studio-x86_64.AppImage && ./MaroFFB_Studio-x86_64.AppImage`
- **Flatpak:** `flatpak install --user MaroFFB_Studio-x86_64.flatpak`
- **Mody FS22 / FS25:** skopiuj `FS22_maroFfb.zip` / `FS25_maroFfb.zip` do `Documents/My Games/FarmingSimulator2022/mods/` (lub użyj zakładki *Instalator* w aplikacji).

## Znane problemy
- Podpisywanie kodu Windows (`signtool`) jest opcjonalne i aktywuje się automatycznie po skonfigurowaniu sekretów certyfikatu w GitHub Actions.

