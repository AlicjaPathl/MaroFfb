// QL Game Script — Euro Truck Simulator 2 / American Truck Simulator
// MaroFFB QL Engine v3.0  |  game: ets2_ats

// ── Telemetry Inputs ───────────────────────────────────────────────────────
in float speed_kmh      : @0x10;
in float steer_norm     : @0x14;
in float engine_rpm     : @0x18;
in float gear_index     : @0x1C;
in float slip_fl        : @0x20;
in float slip_fr        : @0x24;
in float accel_lat      : @0x30;
in float accel_lon      : @0x34;

// ── Hardware & Config Uniforms ─────────────────────────────────────────────
uniform float hw_boost       = 1.0;
uniform float hw_gamma       = 1.0;
uniform float truck_weight   = 20.0;    // tonnes (empty + payload)
uniform float trailer_weight = 24.0;   // trailer mass tonnes
uniform float retarder_level = 0.0;    // 0..4 retarder notch
uniform float ps_ratio       = 0.60;   // power-steering assist ratio

// ── Output Channels ────────────────────────────────────────────────────────
out float out_force;
out float out_centering;
out float out_engine_vibe;
out float out_damper;
out float out_event;

// ── Helpers ────────────────────────────────────────────────────────────────
float rpm_norm() {
    return clamp((engine_rpm - 400.0) / (2200.0 - 400.0), 0.0, 1.0);
}

float total_mass() {
    return truck_weight + trailer_weight;
}

float highway_resist(float spd) {
    // High-speed straight stability — truckers feel wheel pull under air drag
    float aero = spd * spd * 0.00018;
    return aero * 3200.0;
}

float retarder_feel() {
    // Retarder loads the front axle — heavy pull when braking with retarder
    return retarder_level * 2500.0 * clamp(speed_kmh / 60.0, 0.0, 1.0);
}

float diesel_harmonics(float t) {
    // Inline-6 diesel: strong 3rd-order vibration
    float h3 = sin(t * 18.849) * 0.60;
    float h6 = sin(t * 37.699 + 1.4) * 0.28;
    float h9 = sin(t * 56.548 + 2.8) * 0.12;
    return (h3 + h6 + h9) * rpm_norm() * 0.80;
}

// ── Main Cyclic Update ─────────────────────────────────────────────────────
void update(float dt) {
    float t    = get_time();
    float spd  = clamp(speed_kmh / 100.0, 0.0, 1.0);
    float mass = total_mass();
    float slip = (slip_fl + slip_fr) * 0.5;

    // Self-aligning torque — huge mass makes steering very heavy
    float assist = max(0.55, 1.65 - ps_ratio * 0.60);
    float sat    = steer_norm * spd * mass * 0.012 * assist;
    out_centering = clamp(sat * 14000.0, -22000.0, 22000.0);

    // Highway resistance + retarder
    float resist = highway_resist(speed_kmh) + retarder_feel();

    // Lateral pendulum effect from trailer
    float trailer_swing = accel_lat * trailer_weight * 0.5 * 2000.0;

    // Diesel vibration
    out_engine_vibe = diesel_harmonics(t) * 900.0 * hw_boost;

    // Damping — big rigs need very strong damping
    out_damper = -steer_norm * spd * 6000.0 * mass * 0.015;

    // Primary force
    float primary = out_centering + resist + trailer_swing;
    out_force = clamp(primary * hw_boost, -32767.0, 32767.0);
}

// ── Event Handlers ─────────────────────────────────────────────────────────
on gear_shift(float new_gear) {
    // Air-shift thump on big truck gearbox
    out_event = clamp(3200.0 * hw_boost, -32767.0, 32767.0);
}

on retarder_change(float new_level) {
    // Retarder engage pulse
    float pulse = new_level * 2000.0;
    out_event = clamp(pulse, -32767.0, 32767.0);
    // Update retarder_level uniform for next frame
    retarder_level = new_level;
}

on pothole(float depth) {
    out_event = clamp(depth * 12000.0 * hw_boost, -32767.0, 32767.0);
}

on trailer_swing(float yaw_rate) {
    // Severe trailer sway — push counter-steer impulse
    float anti = -yaw_rate * trailer_weight * 180.0;
    out_event = clamp(anti, -32767.0, 32767.0);
}
