// QL Game Script — Assetto Corsa / Assetto Corsa Competizione
// MaroFFB QL Engine v3.0  |  game: assetto_corsa

// ── Telemetry Inputs ───────────────────────────────────────────────────────
in float speed_kmh      : @0x10;
in float steer_norm     : @0x14;
in float engine_rpm     : @0x18;
in float gear_index     : @0x1C;
in float slip_fl        : @0x20;
in float slip_fr        : @0x24;
in float slip_rl        : @0x28;
in float slip_rr        : @0x2C;
in float accel_lat      : @0x30;
in float accel_lon      : @0x34;

// ── Hardware & Config Uniforms ─────────────────────────────────────────────
uniform float hw_boost      = 1.0;
uniform float hw_gamma      = 1.0;
uniform float car_mass      = 1.4;     // tonnes
uniform float aero_df       = 0.60;    // downforce coefficient 0..1
uniform float tyre_slip_peak= 0.12;    // Pacejka peak slip angle
uniform float abs_active    = 0.0;     // 1 when ABS modulating
uniform float kerb_height   = 0.0;     // current kerb height m

// ── Output Channels ────────────────────────────────────────────────────────
out float out_force;
out float out_centering;
out float out_engine_vibe;
out float out_terrain_rumble;
out float out_event;

// ── Helpers ────────────────────────────────────────────────────────────────
float rpm_norm() {
    return clamp((engine_rpm - 1000.0) / (8500.0 - 1000.0), 0.0, 1.0);
}

// Pacejka magic formula approximation for lateral force
float pacejka_lat(float slip_angle) {
    float B = 10.0;
    float C = 1.9;
    float D = 1.0;
    float E = 0.97;
    float x = slip_angle;
    return D * sin(C * atan(B * x - E * (B * x - atan(B * x))));
}

float combined_slip() {
    return (slip_fl + slip_fr + slip_rl + slip_rr) * 0.25;
}

// Speed-dependent pneumatic trail (reduces to zero at high slip)
float pneumatic_trail(float slip) {
    return max(0.0, 1.0 - slip / tyre_slip_peak) * 0.055;
}

float aligning_torque(float spd, float slip) {
    float trail = pneumatic_trail(slip);
    float lat_f = pacejka_lat(steer_norm * 0.4) * car_mass * 9.81;
    float sat   = lat_f * trail * spd * 1.5;
    return sat;
}

// Aero downforce increases cornering loads
float aero_load(float spd) {
    return 1.0 + aero_df * spd * spd * 0.004;
}

// ABS chatter through the pedal (and slightly through steering)
float abs_chatter(float t) {
    return abs_active * sin(t * 90.0) * 800.0;
}

// ── Main Cyclic Update ─────────────────────────────────────────────────────
void update(float dt) {
    float t    = get_time();
    float spd  = clamp(speed_kmh / 150.0, 0.0, 1.0);
    float slip = combined_slip();
    float aero = aero_load(spd);

    // Self-aligning torque (Pacejka-based)
    float sat = aligning_torque(spd, slip) * aero;
    out_centering = clamp(sat * 20000.0 * hw_boost, -32767.0, 32767.0);

    // High-revving engine vibration (racing car)
    float vibe = sin(t * engine_rpm * 0.0012) * rpm_norm() * 500.0;
    float vibe2 = sin(t * engine_rpm * 0.0024 + 1.0) * rpm_norm() * 200.0;
    out_engine_vibe = (vibe + vibe2 + abs_chatter(t)) * hw_boost;

    // Surface texture at high speed
    float texture = sin(t * 25.0) * 0.4 + sin(t * 61.3 + 1.1) * 0.2;
    out_terrain_rumble = texture * spd * 600.0 * hw_boost;

    // Slip feel — approaching limit
    float slip_feel = 0.0;
    if (slip > tyre_slip_peak * 0.7) {
        float over = (slip - tyre_slip_peak * 0.7) / (tyre_slip_peak * 0.3);
        slip_feel = sin(t * 12.0) * over * 3000.0;
    }

    // Kerb rumble
    float kerb_feel = kerb_height * 15000.0 * sin(t * 35.0) * hw_boost;

    // Primary force
    float primary = out_centering + slip_feel + kerb_feel;
    out_force = clamp(primary * hw_boost, -32767.0, 32767.0);
}

// ── Event Handlers ─────────────────────────────────────────────────────────
on gear_shift(float new_gear) {
    // Sequential shift snap
    out_event = clamp(5500.0 * hw_boost, -32767.0, 32767.0);
}

on kerb(float height) {
    kerb_height = height;
    out_event = clamp(height * 18000.0 * hw_boost, -32767.0, 32767.0);
}

on abs_trigger(float intensity) {
    abs_active = intensity;
}

on tyre_blowout(float which_tyre) {
    // Sudden loss of contact — massive pull to one side
    float side = 1.0;
    if (which_tyre > 1.5) { side = -1.0; }
    out_event = clamp(side * 28000.0, -32767.0, 32767.0);
}

on oversteer(float yaw_rate) {
    // Counter-steer demand
    float counter = -yaw_rate * 1200.0 * hw_boost;
    out_event = clamp(counter, -32767.0, 32767.0);
}
