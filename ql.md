# QL – Force Feedback Scripting Language

QL to prosty, kompilowany język programowania o składni zbliżonej do klasycznego C, przeznaczony do tworzenia skryptów sterujących silnikiem Force Feedback. Obsługuje podstawowe typy danych (`int`, `float`, `bool`, `void`), własne funkcje, warunki oraz dwa modele wykonywania kodu: cykliczny (`update()`) i zdarzeniowy (`on`). Skrypt określa zachowanie silnika w konkretnych sytuacjach, natomiast fizyką i generowaniem siły zajmuje się FFB Engine.

Pliki źródłowe `.ql` są kompilowane do własnego formatu binarnego `.ffb`. **Kompilacja odbywa się osobno dla konkretnego modelu kierownicy.** Kompilator wykrywa lub pyta użytkownika o docelową kierownicę, a następnie pobiera lub odczytuje jej API, dostępne możliwości, zakresy siły FFB, obsługiwane efekty i inne parametry sprzętowe. Na tej podstawie dostosowuje kompilację, sprawdza kompatybilność skryptu i generuje plik `.ffb` przeznaczony dla wybranego urządzenia.

Głównym celem QL jest prostota, wydajność, przewidywalność oraz możliwość tworzenia skryptów FFB niezależnie od konkretnej gry i modelu kierownicy.

---

## 1. Wprowadzenie do formatu `.ql` i kompilatora `.ffb`

Struktura plików projektu:
- `ffbEngine/qlDatabase/`: **Wyłącznie pliki `.ql`** (100 nawierzchni w `surfaces/`, 100 pojazdów w `vehicles/`, skrypty w `scripts/`).
- `ffbEngine/qlScripts/`: **Wyłącznie narzędzia `.py`** (`compiler_cli.py`, `validator.py`, `generator.py`, `benchmark.py`, `migrator.py`).
- `ffbEngine/ql/`: **Wyłącznie silnik kodu `.py`** (`compiler.py`, `vm.py`, `shader_parser.py`, `shader_ast.py`, `manager.py`, `models.py`).

### Jak skompilować skrypt `.ql` do binarnego `.ffb` dla wybranej kierownicy:
```bash
# Auto-detekcja podłączonej kierownicy:
python -m ffbEngine.qlScripts.compiler_cli ffbEngine/qlDatabase/scripts/tractor_ffb.ql

# Wymuszenie kompilacji pod kierownicę 1.6 - 1.8 Nm (Mega Odczucia):
python -m ffbEngine.qlScripts.compiler_cli ffbEngine/qlDatabase/scripts/tractor_ffb.ql -w generic_1_8nm -o ffbEngine/qlDatabase/scripts/tractor_ffb.ffb

# Kompilacja pod inną kierownicę (np. Logitech G29, Thrustmaster T300, Fanatec CSL DD):
python -m ffbEngine.qlScripts.compiler_cli ffbEngine/qlDatabase/scripts/tractor_ffb.ql -w logitech_g29
```

1. **Uniwersalności symulatorów**: Obsługa Farming Simulator (FS22, FS25), Euro Truck Simulator 2 / ATS, Assetto Corsa oraz BeamNG.drive poprzez zintegrowane adaptery telemetryczne.
2. **Kierownicach o niskim momencie obrotowym (1.6 – 1.8 Nm)**: Dedykowane sekcje wzmocnienia detali, kompensacji tarcia wewnętrznego przekładni zębatych/paskowych oraz eliminacji martwej strefy silnika bez obcinania szczytowej siły.
3. **Możliwości skalowania**: Od prostych, zwięzłych plików konfiguracyjnych (20–40 linii) po zaawansowane profile laboratoryjne liczące **1 000 – 1 500 linii kodu** zawierające wielopunktowe tablice krzywych Pacejki, wielowarstwowe profile gleby i widma częstotliwości drgań silnika.

---

## 2. Struktura Zaawansowanego Pliku `.ql`

Plik `.ql` opiera się na sekcjach ujętych w nawiasy kwadratowe `[nazwa_sekcji]`, komentarzach rozpoczynających się od `#` oraz parach `klucz = wartość`. Obsługuje wielowierszowe tablice punktów krzywych `[[x0, y0], [x1, y1], ...]`.

### Główne sekcje pliku `.ql`:

| Sekcja | Przeznaczenie |
| :--- | :--- |
| `[meta]` | Identyfikator, nazwa, wersja schematu, autor, kompatybilne symulatory |
| `[surface]` | Podstawowe parametry tarcia, chropowatości i oporu toczenia |
| `[multi_layer]` | Struktura gleby wielowarstwowej: warstwa wierzchnia, podglebie, wilgotność, głębokość koleiny |
| `[tire_model]` | Współczynniki Magic Formula (Pacejka '96 / 2002): siła poprzeczna $F_y$, moment samopowrotny $M_z$ |
| `[vehicle]` | Masa, rozstaw osi, rozkład mas przód/tył, moment bezwładności |
| `[steering_geometry]` | Kąt wyprzedzenia sworznia (caster), kąt pochylenia (KPI), promień zataczania (scrub radius), ślad pneumatyczny |
| `[suspension_kinematics]` | Sztywność sprężyn, tłumienie odbicia/dobicia, odbojniki progresywne (bump-stops) |
| `[drivetrain_harmonics]` | Liczba cylindrów, kolejność zapłonu, drgania biegu jałowego, szarpnięcie skrzyni biegów (shift kick) |
| `[low_torque_optimization]` | Specjalne parametry pod kierownice 1.6–1.8 Nm (gamma, booster, dither anty-tarciowy, filtr autostrady) |
| `[game_adapter:<gra>]` | Mapowanie specyficznych kanałów telemetrii danej gry (`fs22`, `fs25`, `ets2`, `ac`, `beamng`) |
| `[curve:<nazwa>]` | Dowolne tablice aproksymacji (np. krzywa hydraulicznego wspomagania, profil koleiny) |

---

## 3. Przewodnik: Jak Dodać Własną Nawierzchnię `.ql`

Aby dodać nową nawierzchnię (np. `błoto_po_deszczu.ql`):

1. **Utwórz plik** w katalogu:
   ```text
   ffbEngine/ql/database/surfaces/błoto_po_deszczu.ql
   ```
2. **Uzupełnij nagłówek i parametry fizyczne**:
   ```ini
   [meta]
   id = błoto_po_deszczu
   name = Gęste Błoto Polne po Deszczu
   category = mud
   version = 3.0.0
   author = MaroFFB Studio

   [surface]
   friction_static = 0.42
   friction_kinetic = 0.28
   roughness_frequency_hz = 14.5
   roughness_amplitude = 0.85
   bump_frequency_hz = 2.4
   bump_amplitude = 1.65
   sink_depth_factor = 2.40
   slip_threshold = 0.12

   [multi_layer]
   top_layer_type = liquid_mud
   top_layer_thickness_cm = 8.5
   base_layer_type = hard_clay
   base_layer_depth_cm = 20.0
   moisture_saturation = 0.92
   rut_forming_resistance = 0.35
   suction_drag_coefficient = 1.85

   [low_torque_optimization]
   boost_multiplier = 1.75
   min_force_floor = 1600.0
   deadzone_dither = 0.04
   highway_stabilizer = false
   ```
3. **Zwaliduj poprawność pliku**:
   Uruchom wbudowany walidator:
   ```bash
   python -m ffbEngine.qlScripts.validator ffbEngine/ql/database/surfaces/błoto_po_deszczu.ql
   ```
4. **Automatyczne wczytanie**: Plik zostanie natychmiast wykryty przez `QLManager` i pojawi się w rozwijanym menu GUI oraz telemetrii gry.

---

## 4. Przewodnik: Jak Dodać Własny Pojazd `.ql`

Aby dodać nowy pojazd (np. `ursus_1614.ql`):

1. **Utwórz plik** w katalogu:
   ```text
   ffbEngine/ql/database/vehicles/ursus_1614.ql
   ```
2. **Zdefiniuj geometrię i dynamikę**:
   ```ini
   [meta]
   id = ursus_1614
   name = Ursus 1614 Turbo (6 Cylindrów)
   category = heavy_tractors
   version = 3.0.0

   [vehicle]
   mass_tonnes = 6.45
   wheelbase_m = 2.69
   front_axle_load_ratio = 0.44
   center_of_gravity_height_m = 1.15

   [steering_geometry]
   steering_lock_deg = 800
   caster_angle_deg = 5.5
   kingpin_angle_deg = 7.0
   scrub_radius_mm = 45.0
   mechanical_trail_mm = 38.0
   pneumatic_trail_scale = 1.25
   power_steering_assist_ratio = 0.65
   hydraulic_damping = 0.45

   [drivetrain_harmonics]
   engine_cylinders = 6
   engine_idle_rpm = 750.0
   engine_vibration_scale = 1.45
   gear_shift_kick_intensity = 1.65
   clutch_bite_judder = 1.30

   [low_torque_optimization]
   wheel_torque_scale = 1.60
   centering_gamma = 0.70
   ```
3. Zwaliduj i przetestuj profil za pomocą narzędzia `ffbEngine/qlScripts/benchmark.py`.

---

## 5. Obsługa Wielu Symulatorów (Multi-Game Architecture)

System `.ql` posiada dedykowaną architekturę adapterów dla najpopularniejszych symulatorów:

### 1. Farming Simulator 22 & 25 (`[game_adapter:fs22]`, `[game_adapter:fs25]`)
- **Most telemetrii**: Bezpośredni port UDP / TCP z autorskim modem `FS22_maroFfb.zip` / `FS25_maroFfb.zip`.
- **Zmienne**: Uślizg każdego koła, typ podłoża (fizyka gleby FS), prędkość obrotowa WOM, obciążenie silnika, pozycja TUZ i osprzętu.

### 2. Euro Truck Simulator 2 / ATS (`[game_adapter:ets2]`)
- **Most telemetrii**: Pamięć współdzielona (Shared Memory SDK) lub telemetry server.
- **Kluczowe odczucia FFB**:
  - Dociążenie siodła naczepy i bezwładność 40-tonowego zestawu.
  - Zwalniacz (retarder) wywołujący drgania układu napędowego.
  - Skrzynia biegów 12–18 biegów z szarpnięciem pneumatycznym.
  - Luzy i pływanie kabiny na poduszkach pneumatycznych.

### 3. Assetto Corsa & ACC (`[game_adapter:ac]`)
- **Most telemetrii**: Pamięć współdzielona AC (`acpmf_physics`, `acpmf_graphics`).
- **Kluczowe odczucia FFB**:
  - Precyzyjny model opon Pacejka z ugięciem ścianki bocznej.
  - Docisk aerodynamiczny skalujący opór kierownicy przy prędkościach $200+\text{ km/h}$.
  - Pulsowanie pedału hamulca i kierownicy przy zadziałaniu systemu ABS.
  - Uderzenia tarek torowych (kerbs) z wysoką częstotliwością ($50–80\text{ Hz}$).

### 4. BeamNG.drive (`[game_adapter:beamng]`)
- **Most telemetrii**: Protokół OutGauge / OutSim przez gniazdo UDP.
- **Kluczowe odczucia FFB**:
  - Fale uderzeniowe deformacji nadwozia i zawieszenia w czasie rzeczywistym.
  - Pęknięcie drążka kierowniczego powodujące natychmiastowe ściąganie na bok.
  - Zablokowanie dyferencjałów na kamieniach i wyrywanie kierownicy.

---

## 6. Strojenie pod Kierownice 1.6 – 1.8 Nm (Mega Odczucia)

Kierownice o małym momencie szczytowym (np. Cobra GT987, Logitech Driving Force GT, Thrustmaster T80/T150) charakteryzują się:
- Tarciem mechanicznym zębatek i paska (tłumiącym drobne wibracje).
- Martwą strefą w centrum ($\pm 2^\circ - \pm 4^\circ$).
- Niewielkim zapasem siły do $1.8\text{ Nm}$ (gdzie liniowe skalowanie czyni subtelne efekty niewyczuwalnymi).

### Mechanizmy kompensacji w silniku `ffbEngine`:
1. **Krzywa nieliniowa potęgowa (Power Curve Gamma)**:
   $$F_{out} = \text{sign}(F_{in}) \cdot 32767 \cdot \left(\frac{|F_{in}|}{32767}\right)^{0.72} \cdot 1.45$$
   Podnosi sygnały słabe i średnie o **$40\% - 60\%$**, nie dopuszczając do wczesnego obcinania (clippingu) sił maksymalnych.
2. **Dither przełamania tarcia (Anti-Friction Dither)**:
   Generowanie mikroimpulsów o wysokiej częstotliwości ($120\text{ Hz}$) o niskiej amplitudzie, które likwidują opór statyczny przekładni kierownicy.
3. **Stabilizator autostradowy**:
   Poniżej progu siły $800$ jednostek i przy kącie skrętu $|steer| < 0.05$ aktywowany jest filtr wygładzający, który zapobiega myszkowaniu i wężykowaniu na prostej drodze.

---

## 7. Skrypty i Narzędzia (`ffbEngine/qlScripts/`)

W folderze [ffbEngine/qlScripts/](file:///c:/Users/neon/modsFs22/ffbEngine/qlScripts/) znajdują się gotowe narzędzia deweloperskie:

- `validator.py`: Weryfikacja poprawności składni, zakresów fizycznych i spójności tabel krzywych.
- `generator.py`: Generator pełnowymiarowych, zaawansowanych profili `.ql` liczących ponad 1 000 linii kodu.
- `benchmark.py`: Test wydajności silnika FFB przy częstotliwości $1000\text{ Hz}$ z symulacją kierownicy 1.6 Nm.
- `migrator.py`: Automatyczna konwersja starych plików `.ql` do standardu Multi-Section v3.0.

---

## 8. Język Skryptowy QL Shader (C + Lua/Python z Adresowaniem Rejestrów)

Format `.ql` obsługuje bezpośrednie pisanie programowalnych shaderów fizyki FFB. Składnia łączy prostotę Pythona/Lua z precyzją, typowaniem i adresowaniem rejestrów w stylu języka C / HLSL.

### Mapa Rejestrów Telemetrii (Pamięć Wejściowa):
- `@0x10`: `speed_kmh` (float) — Prędkość pojazdu w km/h
- `@0x14`: `steer_norm` (float) — Pozycja kierownicy (-1.0 do +1.0)
- `@0x18`: `engine_rpm` (float) — Obroty silnika
- `@0x1C`: `gear` (float/int) — Aktualne przełożenie skrzyni
- `@0x20` .. `@0x2C`: `wheel_slip[4]` (float4) — Poślizg kół FL, FR, RL, RR
- `@0x30`: `accel_lat` (float) — Przyspieszenie poprzeczne (G)
- `@0x34`: `accel_lon` (float) — Przyspieszenie wzdłużne (G)
- `@0x38`: `delta_time` (float) — Krok czasowy fizyki $dt$
- `@0x3C`: `sim_time` (float) — Całkowity czas symulacji
- `@0x80`: `out_force` (float) — Rejestr wyjściowy momentu FFB (-32767.0 do +32767.0)

### Przykładowy Shader Fizyki Nawierzchni (.ql):
```c
// MaroFFB QL Physics Shader Kernel
in float speed_kmh      : @0x10;
in float steer_angle    : @0x14;
in float4 wheel_slip    : @0x20;

// Konfigurowalne stałe (uniforms)
uniform float friction_kinetic = 0.65;
uniform float bump_frequency   = 4.2;
uniform float bump_amplitude   = 550.0;
uniform float low_torque_boost = 1.45;

void main() {
    float dt = get_dt();
    float t = get_time();

    // Średni poślizg osi kierowanej z wektora slip
    float front_slip = (wheel_slip[0] + wheel_slip[1]) * 0.5;

    // Proceduralna synteza fali chropowatości (jak w shaderze proceduralnym)
    float speed_scale = max(0.1, speed_kmh / 30.0);
    float wave = sin(t * bump_frequency * speed_scale * 6.28318) * bump_amplitude;
    float grip_drop = exp(-abs(front_slip) * 6.5);

    float raw_force = wave * (1.0 + front_slip * 1.8) * grip_drop;

    // Krzywa potęgowa dla kierownic 1.6 - 1.8 Nm (gamma 0.72)
    if (abs(raw_force) > 350.0) {
        float norm = clamp((abs(raw_force) - 350.0) / 32417.0, 0.0, 1.0);
        raw_force = sign(raw_force) * (350.0 + pow(norm, 0.72) * 32417.0) * low_torque_boost;
    }

    // Zapis do rejestru wyjściowego siły
    out_force = clamp(raw_force, -32767.0, 32767.0);
}
```

Silnik wirtualny `QLShaderVM` kompiluje taki kod i wykonuje go w czasie rzeczywistym z częstotliwością do **$75\ 000\text{ Hz}$**, gwarantując brak jakichkolwiek opóźnień w sygnale kierownicy.

