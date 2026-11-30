// ==============================================================================
// QL – Force Feedback Scripting Language
// Model: Ciągnik Rolniczy / Heavy Tractor FFB Script
// Obsługuje model cykliczny (update) oraz zdarzeniowy (on)
// Kompilowany do binarnego formatu .ffb dla konkretnej kierownicy
// ==============================================================================

// Rejestry wejściowe z telemetrii
in float speed_kmh      : @0x10;
in float steer_norm     : @0x14;
in float engine_rpm     : @0x18;
in float4 wheel_slip    : @0x20;

// Konfigurowalne parametry FFB
uniform float terrain_bump_amp    = 650.0;
uniform float centering_stiffness = 1800.0;
uniform float engine_vibe_scale   = 1.35;
uniform float shift_kick_power    = 2400.0;

// Funkcja pomocnicza: obliczanie oporu podłoża
float calculate_terrain_bump(float speed, float t) {
    float spd_factor = max(0.1, speed / 25.0);
    return sin(t * 4.5 * spd_factor * 6.28) * terrain_bump_amp;
}

// Model cykliczny: wywoływany w każdej klatce FFB (1000 Hz)
void update(float dt) {
    float t = get_time();

    // 1. Siła centrowania w zakręcie
    float centering = -steer_norm * centering_stiffness * (1.0 + min(2.0, speed_kmh * 0.02));

    // 2. Chropowatość terenu
    float bump = calculate_terrain_bump(speed_kmh, t);

    // 3. Wibracje silnika
    float vibe = sin(t * (engine_rpm / 60.0) * 3.0 * 6.28) * 350.0 * engine_vibe_scale;

    // 4. Sumowanie i zapis do rejestru wyjściowego
    float total = centering + bump + vibe;
    out_force = clamp(total, -32767.0, 32767.0);
}

// Model zdarzeniowy: natychmiastowa reakcja na zmianę biegu
on gear_change(int old_gear, int new_gear) {
    // Szarpnięcie skrzyni biegów pod obciążeniem
    float direction = 1.0;
    if (new_gear < old_gear) {
        direction = -1.0;
    }
    out_force = direction * shift_kick_power;
}

// Model zdarzeniowy: uderzenie w przeszkodę
on collision(float impulse) {
    out_force = clamp(impulse * 3.5, -32767.0, 32767.0);
}

// Model zdarzeniowy: utrata przyczepności (buksowanie w błocie)
on slip_loss(float ratio) {
    // Zmniejszenie oporu kierownicy o 60% przy buksowaniu kół
    centering_stiffness = centering_stiffness * (1.0 - clamp(ratio, 0.0, 0.6));
}
