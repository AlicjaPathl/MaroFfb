// QL Game Script — BeamNG.drive (soft-body physics)
// MaroFFB QL Engine v3.0  |  game: beamng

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
uniform float hw_boost       = 1.0;
uniform float hw_gamma       = 1.0;
uniform float vehicle_mass   = 2.0;    // tonnes
uniform float beam_stress    = 0.0;    // 0..1 structural deformation level
uniform float tyre_pressure  = 1.0;   // 0.5=flat..1.0=nominal..1.5=over
uniform float suspension_dmg = 0.0;  // 0..1 suspension damage

// ── Output Channels ────────────────────────────────────────────────────────
out float out_force;
out float out_centering;
out float out_engine_vibe;
out float out_terrain_rumble;
out float out_event;
out float out_damper;

// ── Helpers ────────────────────────────────────────────────────────────────
float rpm_norm() {
    return clamp((engine_rpm - 500.0) / (7000.0 - 500.0), 0.0, 1.0);
}

float slip_avg() {
    return (slip_fl + slip_fr + slip_rl + slip_rr) * 0.25;
}

// Flat tyre simulation — irregular rumble, loss of centering
float flat_tyre_effect(float t) {
    float flat = clamp(1.0 - tyre_pressure, 0.0, 0.5) * 2.0;
    if (flat > 0.1) {
        float wobble = sin(t * 7.0 + 0.3) * 0.6 + sin(t * 11.0) * 0.4;
        return wobble * flat * speed_kmh * 150.0;
    }
    return 0.0;
}

// Soft-body chassis flex — deformation transfers to steering column
float chassis_flex(float t) {
    return beam_stress * sin(t * 4.5) * 2500.0;
}

// Suspension damage — wandering, shimmy
float suspension_shimmy(float t) {
    return suspension_dmg * (sin(t * 9.0) * 0.6 + sin(t * 23.0) * 0.4) * 4000.0;
}

float dirt_road_texture(float t, float spd) {
    return (sin(t * 11.0) * 0.5 + sin(t * 29.7 + 1.2) * 0.3
          + sin(t * 53.1 + 2.5) * 0.2) * spd * 400.0;
}

// ── Main Cyclic Update ─────────────────────────────────────────────────────
void update(float dt) {
    float t    = get_time();
    float spd  = clamp(speed_kmh / 80.0, 0.0, 1.0);
    float slip = slip_avg();

    // Self-aligning torque
    float sat = steer_norm * spd * vehicle_mass * 0.014;
    out_centering = clamp(sat * 13000.0 * hw_boost, -20000.0, 20000.0);

    // Engine
    float h1 = sin(t * engine_rpm * 0.001) * rpm_norm() * 0.6;
    float h2 = sin(t * engine_rpm * 0.002 + 1.0) * rpm_norm() * 0.3;
    out_engine_vibe = (h1 + h2) * 700.0 * hw_boost;

    // Surface
    out_terrain_rumble = (dirt_road_texture(t, spd) + flat_tyre_effect(t)) * hw_boost;

    // Structural
    float structural = chassis_flex(t) + suspension_shimmy(t);

    // Damper
    out_damper = -steer_norm * spd * 4500.0;

    // Slip kick
    float slip_kick = 0.0;
    if (slip > 0.18) {
        slip_kick = sin(t * 10.0) * (slip - 0.18) / 0.12 * 5000.0 * hw_boost;
    }

    // Primary
    float primary = out_centering + structural + slip_kick;
    out_force = clamp(primary * hw_boost, -32767.0, 32767.0);
}

// ── Event Handlers ─────────────────────────────────────────────────────────
on gear_shift(float new_gear) {
    out_event = clamp(3800.0 * hw_boost, -32767.0, 32767.0);
}

on collision(float impact_g) {
    // Soft-body crumple — multi-stage impact
    float impulse = impact_g * 9000.0;
    if (impact_g > 5.0) {
        // Severe — snap the wheel
        impulse = impulse * 2.2;
    }
    out_event = clamp(impulse * hw_boost, -32767.0, 32767.0);
}

on tyre_blowout(float which_tyre) {
    float side = 1.0;
    if (which_tyre > 1.5) { side = -1.0; }
    out_event = clamp(side * 25000.0, -32767.0, 32767.0);
    tyre_pressure = 0.0;
}

on beam_break(float stress_level) {
    beam_stress = stress_level;
    float shock = stress_level * 7000.0;
    out_event = clamp(shock * hw_boost, -32767.0, 32767.0);
}

on suspension_hit(float impact_force) {
    float kick = impact_force * 6000.0 * hw_boost;
    out_event = clamp(kick, -32767.0, 32767.0);
}

on pothole(float depth) {
    out_event = clamp(depth * 11000.0 * hw_boost, -32767.0, 32767.0);
}
