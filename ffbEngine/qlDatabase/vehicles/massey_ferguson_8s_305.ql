// QL Vehicle Script — Massey Ferguson 8S.305
// Category: tractor_large  |  ID: massey_ferguson_8s_305
// MaroFFB QL Engine v3.0

// ── Telemetry Inputs ───────────────────────────────────────────────────────
in float speed_kmh    : @0x10;
in float steer_norm   : @0x14;
in float engine_rpm   : @0x18;
in float gear_index   : @0x1C;
in float slip_fl      : @0x20;
in float slip_fr      : @0x24;
in float accel_lat    : @0x30;
in float accel_lon    : @0x34;

// ── Hardware Uniforms ──────────────────────────────────────────────────────
uniform float hw_boost  = 1.0;
uniform float hw_gamma  = 1.0;

// ── Vehicle Parameters ─────────────────────────────────────────────────────
uniform float power_hp          = 305.0;
uniform float weight_t          = 11.0;
uniform float steer_lock_deg    = 420.0;  // full lock angle
uniform float ps_boost          = 0.62;    // power steering 0=heavy..1=light
uniform float cylinders         = 6.0;
uniform float rpm_idle          = 800.0;
uniform float rpm_max           = 2300.0;
uniform float vibe_scale        = 0.63;
uniform float gear_kick         = 0.58;
uniform float gear_count        = 32.0;
uniform float mass_sense        = 0.76; // mass → centering weight
uniform float lt_boost          = 1.28;

// ── Output Channels ────────────────────────────────────────────────────────
out float out_force;         // primary torque
out float out_engine_vibe;   // engine vibration channel
out float out_centering;     // self-aligning torque trim
out float out_event;         // transient impulse

// ── Helpers ────────────────────────────────────────────────────────────────
float rpm_norm() {
    return clamp((engine_rpm - rpm_idle) / (rpm_max - rpm_idle), 0.0, 1.0);
}

float speed_norm() {
    return clamp(speed_kmh / 100.0, 0.0, 1.0);
}

// Engine vibration with cylinder firing harmonics
float engine_harmonics(float t) {
    float base   = cylinders * 0.5;
    float h1     = sin(t * base * 6.283) * 0.55;
    float h2     = sin(t * base * 12.566 + 0.8) * 0.28;
    float h3     = sin(t * base * 18.849 + 1.6) * 0.12;
    float h4     = sin(t * base * 25.132 + 2.3) * 0.05;
    return (h1 + h2 + h3 + h4) * rpm_norm() * vibe_scale;
}

// Power-steering assist reduces centering proportionally
float assist_factor() {
    return max(0.60, 1.50 - ps_boost * 0.50);
}

// ── Main Cyclic Update ─────────────────────────────────────────────────────
void update(float dt) {
    float t    = get_time();
    float spd  = speed_norm();
    float rpmn = rpm_norm();
    float slip = (slip_fl + slip_fr) * 0.5;

    // Engine vibration
    out_engine_vibe = engine_harmonics(t) * 800.0 * hw_boost;

    // Self-aligning torque (centering)
    float sat = steer_norm * spd * mass_sense * weight_t * assist_factor();
    out_centering = clamp(sat * 12000.0, -18000.0, 18000.0);

    // Lateral load transfer feel
    float lat_feel = accel_lat * weight_t * 0.4 * assist_factor();

    // Slip vibration
    float slip_kick = 0.0;
    if (slip > 0.15) {
        slip_kick = sin(t * 8.0) * slip * 5000.0 * hw_boost;
    }

    // Primary force composition
    float primary = out_centering + lat_feel * 3000.0 + slip_kick;
    out_force = clamp(primary * lt_boost * hw_boost, -32767.0, 32767.0);
}

// ── Event Handlers ─────────────────────────────────────────────────────────
on gear_shift(float new_gear) {
    float kick = gear_kick * 4000.0 * lt_boost * hw_boost;
    out_event = clamp(kick, -32767.0, 32767.0);
}

on collision(float impact_g) {
    float impulse = impact_g * 8000.0 * lt_boost;
    out_event = clamp(impulse, -32767.0, 32767.0);
}

on wheel_lift(float duration_s) {
    // Wheel in the air — lose centering feedback
    out_centering = out_centering * 0.1;
}
