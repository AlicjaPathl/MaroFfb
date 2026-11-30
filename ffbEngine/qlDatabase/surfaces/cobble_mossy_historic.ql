// QL Surface Script — Bruk Zabytkowy Omszały
// Category: cobble  |  ID: cobble_mossy_historic
// Compiled for MaroFFB QL Engine v3.0

// ── Telemetry Inputs ───────────────────────────────────────────────────────
in float speed_kmh      : @0x10;   // km/h  0..250
in float steer_norm     : @0x14;   // normalized -1..1
in float engine_rpm     : @0x18;   // RPM
in float gear_index     : @0x1C;   // current gear
in float slip_fl        : @0x20;   // wheel slip front-left
in float slip_fr        : @0x24;
in float slip_rl        : @0x28;
in float slip_rl2       : @0x2C;
in float accel_lat      : @0x30;   // lateral g
in float accel_lon      : @0x34;   // longitudinal g

// ── Hardware Uniforms ──────────────────────────────────────────────────────
uniform float hw_boost    = 1.0;   // injected by compiler for low-torque wheels
uniform float hw_gamma    = 1.0;

// ── Surface Parameters ─────────────────────────────────────────────────────
uniform float friction_s  = 0.700;
uniform float friction_k  = 0.560;
uniform float drag        = 1.580;
uniform float r_freq      = 16.00;  // roughness noise frequency (Hz)
uniform float r_amp       = 560.0;   // roughness amplitude
uniform float b_freq      = 7.80;        // bump frequency
uniform float b_amp       = 1250.0;         // bump amplitude
uniform float slip_thr    = 0.180;         // slip loss threshold
uniform float slip_amp    = 10000.0;         // slip rumble amplitude
uniform float slip_freq   = 7.80;        // slip rumble frequency
uniform float lt_boost    = 1.82;         // low-torque boost multiplier

// ── Output Channels ────────────────────────────────────────────────────────
out float out_force;           // primary steering torque  (-32767..32767)
out float out_terrain_rumble;  // surface texture channel
out float out_event;           // transient impulse (potholes, ruts, curbs)

// ── Helper Functions ───────────────────────────────────────────────────────
float noise(float t, float freq) {
    return sin(t * freq) * 0.6 + sin(t * freq * 2.73 + 1.1) * 0.3
         + sin(t * freq * 5.17 + 2.4) * 0.1;
}

float speed_factor(float spd) {
    return clamp(spd / 30.0, 0.0, 1.0);
}

float slip_avg() {
    return (slip_fl + slip_fr + slip_rl + slip_rl2) * 0.25;
}

// ── Main Cyclic Update ─────────────────────────────────────────────────────
void update(float dt) {
    float t      = get_time();
    float spdf   = speed_factor(speed_kmh);
    float slip   = slip_avg();

    // Surface roughness rumble
    float roughness = noise(t, r_freq) * r_amp * spdf;

    // Periodic bump pattern
    float bump = sin(t * b_freq * 6.283) * b_amp * spdf;

    // Steering resistance (friction drag scaled by speed and lateral accel)
    float resist = drag * clamp(speed_kmh * 0.04, 0.5, 4.0)
                       * (1.0 + abs(accel_lat) * 0.3)
                       * friction_s;

    // Combined surface channel
    out_terrain_rumble = (roughness + bump) * hw_boost;

    // Slip rumble
    float slip_rumble = 0.0;
    if (slip > slip_thr) {
        slip_rumble = sin(t * slip_freq * 6.283) * slip_amp
                    * clamp((slip - slip_thr) / 0.15, 0.0, 1.0);
    }

    // Primary force: resist + surface feel
    out_force = clamp((resist + roughness * 0.4 + slip_rumble) * lt_boost * hw_boost,
                      -32767.0, 32767.0);
}

// ── Event Handlers ─────────────────────────────────────────────────────────
on pothole(float depth) {
    // Sharp impulse scaled by pothole depth
    float kick = depth * b_amp * 2.5 * lt_boost;
    out_event = clamp(kick, -32767.0, 32767.0);
}

on curb(float height) {
    out_event = clamp(height * b_amp * 1.8, -32767.0, 32767.0);
}
