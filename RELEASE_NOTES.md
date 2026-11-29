# MaroFFB Studio v2.0.3

**Data wydania:** 2026-11-29  
**Repozytorium:** https://github.com/AlicjaPathl/MaroFfb

---

## Zawartość wydania
- **Windows (binarka przenośna):** `MaroFFB_Studio_Windows.exe`
- **Linux (samodzielna binarka):** `MaroFFB_Studio_Linux`
- **Mody:** `FS22_maroFfb.zip`, `FS25_maroFfb.zip`
- **Integralność:** `SHA256SUMS.txt`, `sbom.cdx.json`

## Nowe funkcje i poprawki (względem v2.0.0)
- **Naprawione Radio YT Music (`PySide6 6.12`):** przejście na `JSON.stringify` w `runJavaScript()`, dzięki czemu Host poprawnie wysyła tytuł, URL i pozycję utworu, a Klient otrzymuje muzykę zamiast „Brak audycji”.
- **Widoczny odtwarzacz YT Music u Klienta:** wspólna przeglądarka YT Music jest widoczna zarówno dla Hosta, jak i Klienta, i automatycznie sterowana przez Pythona.
- **Pauza reklamowa (`AdGuard`):** wykrywanie reklam po stronie Hosta i Klienta oraz poprawny banner/wznowienie po reklamie.
- **Nowa zakładka 💬 Czat Graczy:** czat grupowy (wszyscy gracze) i czat gospodarstwa (tylko farma) z automatycznym pobieraniem nicku i farmy z FS22/FS25 (`MaroChatEvent.lua`).
- **Lepsze wykrywanie FS22/FS25 na Linuxie:** `FSBridge` korzysta z `GameDiscovery` (`libraryfolders.vdf`, Flatpak Steam, Heroic, Legendary) oraz ręcznie dodanych folderów gier.
- **Uproszczona dystrybucja:** rezygnacja z instalatorów (Setup/DEB/RPM/Arch/Flatpak) na rzecz samodzielnych binarek dla Windows i Linux + paczek modów FS22/FS25.

## Uruchomienie
- **Windows:** uruchom `MaroFFB_Studio_Windows.exe`.
- **Linux:** `chmod +x MaroFFB_Studio_Linux && ./MaroFFB_Studio_Linux`
- **Mody FS22 / FS25:** zainstaluj przez zakładkę *Instalator* w aplikacji lub skopiuj `FS22_maroFfb.zip` / `FS25_maroFfb.zip` do folderu `mods/` gry.
