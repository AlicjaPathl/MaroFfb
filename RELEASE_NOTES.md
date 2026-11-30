# MaroFFB Studio v3.0.0

**Data wydania:** 2026-11-30  
**Repozytorium:** https://github.com/AlicjaPathl/MaroFfb

---

## Zawartość wydania
- **Windows (binarka przenośna):** `MaroFFB_Studio_Windows.exe`
- **Linux (samodzielna binarka):** `MaroFFB_Studio_Linux`
- **Mody (v3.0.0.0):** `FS22_maroFfb.zip`, `FS25_maroFfb.zip`
- **Integralność:** `SHA256SUMS.txt`, `sbom.cdx.json`

## Nowe funkcje i poprawki w v3.0.0
- **Pełna naprawa Radia i Czatu (`FSBridge`):** przywrócono kompletną komunikację plikową z modem Lua (`maroffb_music_cmd.xml`, `maroffb_radio_cmd.xml`, `maroffb_radio_state.json`, `maroffb_chat_out.xml`, `maroffb_chat_in.json`, `maroffb_telemetry.json`) oraz fallback UDP.
- **Poprawki `AdGuard` i przełączania slotów YT Music:** `AdGuard` automatycznie przepina się na aktywną przeglądarkę slotu przy zmianie konta/kanału.
- **Nowa modułowa architektura:** uporządkowane pakiety `ffbEngine/`, `ffbOs/`, `ffbGame/` (FS22 & FS25), `connectEngine/`, `radioEngine/` oraz style `gui/styles/`.
- **Poprawiona fizyka FFB na asfalcie:** ustabilizowano zachowanie kierownicy przy jeździe autostradowej oraz skalowanie masy pojazdu w różnych typach terenu.
- **Zaktualizowane CI/CD (GitHub Actions) i testy jednostkowe:** poprawiono paczkowanie `gui/styles`, `ffbGame` i `ffbOs` w PyInstaller oraz rozszerzono testy o roundtrip radia i czatu.

## Uruchomienie
- **Windows:** uruchom `MaroFFB_Studio_Windows.exe`.
- **Linux:** `chmod +x MaroFFB_Studio_Linux && ./MaroFFB_Studio_Linux`
- **Mody FS22 / FS25:** zainstaluj przez zakładkę *Instalator* w aplikacji lub skopiuj `FS22_maroFfb.zip` / `FS25_maroFfb.zip` do folderu `mods/` gry.
