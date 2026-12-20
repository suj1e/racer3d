//! Racer3D native game logic (godot-rust / gdext).
//!
//! `RaceNative` owns the whole gameplay simulation of the race car:
//!   * vehicle dynamics (engine curve, brakes, drag, downforce, tyre grip circle,
//!     lateral slip / handbrake drift, off-track grip loss),
//!   * track localisation against the circuit centreline (nearest point on the
//!     closed polyline -> arc-length `s`, signed lateral offset `d`),
//!   * barrier collision with restitution + speed scrub,
//!   * start/finish line crossing, lap counting, lap/best/total timing,
//!   * HUD data (speed, rpm, gear, slip, steering angle, lap times),
//!   * an optional autopilot (pure-pursuit steering + curvature based braking)
//!     used for the attract mode and the automated headless race test.
//!
//! The Godot side only reads input devices, feeds `set_controls()`, and renders
//! the state returned by the getters.  Circuit geometry comes from
//! `track_data.rs`, generated from `blender/track_def.py` (single source of truth
//! shared with the Blender asset builder).

use godot::classes::{Engine, Node};
use godot::prelude::*;

mod track_data;
use track_data::{CENTERLINE, GRID_OFFSET, HALF_WIDTH, TRACK_LEN, WALL_OFFSET};

const N: usize = CENTERLINE.len();
const WHEELBASE: f32 = 2.65;
const MASS: f32 = 1250.0;
const G: f32 = 9.81;
/// Maximum lateral offset of the car centre before the barrier stops it.
const WALL_LIMIT: f32 = WALL_OFFSET - 1.0;
/// Beyond this lateral offset the car is on grass / run-off.
const OFFROAD_LIMIT: f32 = HALF_WIDTH + 0.30;
/// Hard speed limiter (rev limiter in top gear), m/s (~216 km/h).
const V_MAX: f32 = 60.0;
/// Peak engine power, W.
const POWER: f32 = 300_000.0;

#[derive(Clone, Copy, Default)]
struct Loc {
    s: f32,
    lateral: f32,
    tx: f32,
    tz: f32,
    idx: usize,
}

/// Interpolated pose on the centreline at arc-length `s`.
fn centre_pose(s: f32) -> (f32, f32, f32, f32, usize) {
    let s = s.rem_euclid(TRACK_LEN);
    let mut lo = 0usize;
    let mut hi = N - 1;
    while lo < hi {
        let mid = (lo + hi + 1) / 2;
        if CENTERLINE[mid].2 <= s {
            lo = mid;
        } else {
            hi = mid - 1;
        }
    }
    let i = lo;
    let a = CENTERLINE[i];
    let b = if i + 1 < N { CENTERLINE[i + 1] } else { (CENTERLINE[0].0, CENTERLINE[0].1, TRACK_LEN) };
    let ds = (b.2 - a.2).max(1e-6);
    let t = ((s - a.2) / ds).clamp(0.0, 1.0);
    let x = a.0 + (b.0 - a.0) * t;
    let z = a.1 + (b.1 - a.1) * t;
    let dx = b.0 - a.0;
    let dz = b.1 - a.1;
    let l = (dx * dx + dz * dz).sqrt().max(1e-6);
    (x, z, dx / l, dz / l, i)
}

/// Point on the centreline at `s`, shifted `lateral` metres to the right.
fn track_point(s: f32, lateral: f32) -> (f32, f32) {
    let (x, z, tx, tz, _) = centre_pose(s);
    // right normal of tangent (tx, tz) in (x, z) with z pointing "down" on the map
    (x - tz * lateral, z + tx * lateral)
}

/// Nearest point on the closed centreline (full search: 585 segments, cheap).
fn locate(px: f32, pz: f32) -> Loc {
    let mut best = Loc::default();
    let mut best_d2 = f32::MAX;
    for i in 0..N {
        let a = CENTERLINE[i];
        let b = if i + 1 < N { CENTERLINE[i + 1] } else { (CENTERLINE[0].0, CENTERLINE[0].1, TRACK_LEN) };
        let abx = b.0 - a.0;
        let abz = b.1 - a.1;
        let len2 = abx * abx + abz * abz;
        let ds = b.2 - a.2;
        let t = (((px - a.0) * abx + (pz - a.1) * abz) / len2).clamp(0.0, 1.0);
        let qx = a.0 + abx * t;
        let qz = a.1 + abz * t;
        let dx = px - qx;
        let dz = pz - qz;
        let d2 = dx * dx + dz * dz;
        if d2 < best_d2 {
            best_d2 = d2;
            let l = len2.sqrt();
            let tx = abx / l;
            let tz = abz / l;
            best = Loc {
                s: (a.2 + ds * t).rem_euclid(TRACK_LEN),
                lateral: dx * (-tz) + dz * tx,
                tx,
                tz,
                idx: i,
            };
        }
    }
    best
}

fn wrap_angle(a: f32) -> f32 {
    let mut a = a;
    while a > std::f32::consts::PI {
        a -= std::f32::consts::TAU;
    }
    while a < -std::f32::consts::PI {
        a += std::f32::consts::TAU;
    }
    a
}

fn max_steer_at(speed: f32) -> f32 {
    0.52 / (1.0 + speed * 0.055)
}

#[derive(GodotClass)]
#[class(base=Node)]
pub struct RaceNative {
    base: Base<Node>,

    // ---- driver inputs (set from GDScript) ----
    in_throttle: f32,
    in_brake: f32,
    in_steer: f32,
    in_handbrake: bool,
    controls_locked: bool,
    autopilot: bool,
    telemetry_logging: bool,

    // ---- vehicle state ----
    pos_x: f32,
    pos_z: f32,
    yaw: f32,
    v_long: f32,
    v_lat: f32,
    yaw_rate: f32,
    steer_angle: f32,
    throttle_applied: f32,
    brake_applied: f32,

    // ---- circuit localisation ----
    s: f32,
    prev_s: f32,
    lateral: f32,
    on_track: bool,
    offroad: bool,
    kappa: Vec<f32>,

    // ---- race state ----
    total_laps: i32,
    lap: i32,
    race_started: bool,
    finished: bool,
    race_time: f64,
    lap_time: f64,
    last_lap: f64,
    best_lap: f64,
    total_time: f64,
    lap_times: Vec<f64>,
    wall_hits: u32,
    wall_cooldown: f32,

    // ---- telemetry ----
    log_timer: f32,
    steps: u64,
}

#[godot_api]
impl RaceNative {
    #[signal]
    fn race_started();

    #[signal]
    fn lap_completed(lap: i32, lap_time: f64, best_lap: f64);

    #[signal]
    fn race_finished(total_time: f64, best_lap: f64);

    #[signal]
    fn wall_hit(strength: f64);

    #[signal]
    fn off_track_changed(off_track: bool);

    /// Reset the car to the grid, lock the controls and arm the race.
    #[func]
    fn reset_race(&mut self, total_laps: i32) {
        self.total_laps = total_laps.clamp(1, 99);
        let s0 = (TRACK_LEN - GRID_OFFSET).rem_euclid(TRACK_LEN);
        let (x, z, tx, tz, _) = centre_pose(s0);
        let lateral0 = -2.5f32;
        self.pos_x = x - tz * lateral0;
        self.pos_z = z + tx * lateral0;
        self.yaw = tz.atan2(tx);
        self.v_long = 0.0;
        self.v_lat = 0.0;
        self.yaw_rate = 0.0;
        self.steer_angle = 0.0;
        self.in_throttle = 0.0;
        self.in_brake = 0.0;
        self.in_steer = 0.0;
        self.in_handbrake = false;
        self.throttle_applied = 0.0;
        self.brake_applied = 0.0;
        self.controls_locked = true;
        self.s = s0;
        self.prev_s = s0;
        self.lateral = lateral0;
        self.on_track = true;
        self.offroad = false;
        self.lap = 0;
        self.race_started = false;
        self.finished = false;
        self.race_time = 0.0;
        self.lap_time = 0.0;
        self.last_lap = 0.0;
        self.best_lap = 0.0;
        self.total_time = 0.0;
        self.lap_times.clear();
        self.wall_hits = 0;
        self.wall_cooldown = 0.0;
        self.log_timer = 0.0;
        self.steps = 0;
        self.refresh_surface();
        godot_print!(
            "[racer3d-native] reset_race: laps={} grid_s={:.2}m lateral={:.2}m yaw={:.3}rad autopilot={}",
            self.total_laps, self.s, self.lateral, self.yaw, self.autopilot
        );
    }

    /// Lock (countdown / menus) or release (green light) the driver controls.
    #[func]
    fn set_controls_locked(&mut self, locked: bool) {
        self.controls_locked = locked;
        if locked {
            self.in_throttle = 0.0;
            self.in_brake = 1.0;
            self.in_steer = 0.0;
            self.in_handbrake = false;
        }
    }

    #[func]
    fn is_controls_locked(&self) -> bool {
        self.controls_locked
    }

    /// Called by GDScript every physics tick (throttle 0..1, brake 0..1,
    /// steer -1..1 where +1 = right, handbrake).
    #[func]
    fn set_controls(&mut self, throttle: f32, brake: f32, steer: f32, handbrake: bool) {
        self.in_throttle = throttle.clamp(0.0, 1.0);
        self.in_brake = brake.clamp(0.0, 1.0);
        self.in_steer = steer.clamp(-1.0, 1.0);
        self.in_handbrake = handbrake;
    }

    /// Enable/disable the built-in autopilot (pure-pursuit + curvature braking).
    #[func]
    fn set_autopilot(&mut self, enabled: bool) {
        self.autopilot = enabled;
        godot_print!("[racer3d-native] autopilot={}", enabled);
    }

    #[func]
    fn is_autopilot(&self) -> bool {
        self.autopilot
    }

    #[func]
    fn set_telemetry_logging(&mut self, enabled: bool) {
        self.telemetry_logging = enabled;
    }

    // ------------------------------------------------------------------ HUD API

    #[func]
    fn get_speed_kmh(&self) -> f64 {
        ((self.v_long * self.v_long + self.v_lat * self.v_lat).sqrt() * 3.6) as f64
    }

    #[func]
    fn get_speed_ms(&self) -> f64 {
        self.v_long as f64
    }

    #[func]
    fn get_slip(&self) -> f64 {
        self.v_lat.abs() as f64
    }

    #[func]
    fn get_x(&self) -> f64 {
        self.pos_x as f64
    }

    #[func]
    fn get_z(&self) -> f64 {
        self.pos_z as f64
    }

    #[func]
    fn get_heading(&self) -> f64 {
        self.yaw as f64
    }

    /// Rotation around Godot's +Y axis so that the model (facing -Z) matches `yaw`.
    #[func]
    fn get_rotation_y(&self) -> f64 {
        (-self.yaw - std::f32::consts::FRAC_PI_2) as f64
    }

    #[func]
    fn get_steer_angle(&self) -> f64 {
        self.steer_angle as f64
    }

    #[func]
    fn get_throttle_applied(&self) -> f64 {
        self.throttle_applied as f64
    }

    #[func]
    fn get_brake_applied(&self) -> f64 {
        self.brake_applied as f64
    }

    #[func]
    fn get_rpm(&self) -> f64 {
        let kmh = (self.v_long.abs() * 3.6).max(0.0);
        if kmh < 2.0 {
            return (1100.0 + self.throttle_applied * 3200.0) as f64;
        }
        const BOUNDS: [(f32, f32, f32); 6] = [
            (0.0, 55.0, 1.0),
            (55.0, 92.0, 2.0),
            (92.0, 132.0, 3.0),
            (132.0, 174.0, 4.0),
            (174.0, 218.0, 5.0),
            (218.0, 280.0, 6.0),
        ];
        for (lo, hi, _) in BOUNDS {
            if kmh < hi {
                let frac = ((kmh - lo) / (hi - lo)).clamp(0.0, 1.0);
                let rpm = 3600.0 + frac * 4200.0 + self.throttle_applied * 350.0;
                return rpm.min(8200.0) as f64;
            }
        }
        7800.0
    }

    #[func]
    fn get_gear(&self) -> i32 {
        let kmh = self.v_long.abs() * 3.6;
        if kmh < 2.0 {
            return 0;
        }
        if kmh < 55.0 {
            1
        } else if kmh < 92.0 {
            2
        } else if kmh < 132.0 {
            3
        } else if kmh < 174.0 {
            4
        } else if kmh < 218.0 {
            5
        } else {
            6
        }
    }

    #[func]
    fn get_lap(&self) -> i32 {
        self.lap
    }

    #[func]
    fn get_total_laps(&self) -> i32 {
        self.total_laps
    }

    #[func]
    fn get_race_time(&self) -> f64 {
        self.race_time
    }

    #[func]
    fn get_lap_time(&self) -> f64 {
        self.lap_time
    }

    #[func]
    fn get_last_lap(&self) -> f64 {
        self.last_lap
    }

    #[func]
    fn get_best_lap(&self) -> f64 {
        self.best_lap
    }

    #[func]
    fn get_total_time(&self) -> f64 {
        self.total_time
    }

    #[func]
    fn get_lap_times(&self) -> PackedFloat64Array {
        let mut out = PackedFloat64Array::new();
        for t in &self.lap_times {
            out.push(*t);
        }
        out
    }

    #[func]
    fn get_progress(&self) -> f64 {
        (self.s / TRACK_LEN) as f64
    }

    #[func]
    fn get_lateral(&self) -> f64 {
        self.lateral as f64
    }

    #[func]
    fn get_track_position(&self) -> f64 {
        self.s as f64
    }

    #[func]
    fn is_off_track(&self) -> bool {
        self.offroad
    }

    #[func]
    fn is_race_started(&self) -> bool {
        self.race_started
    }

    #[func]
    fn is_finished(&self) -> bool {
        self.finished
    }

    #[func]
    fn get_wall_hits(&self) -> i32 {
        self.wall_hits as i32
    }

    #[func]
    fn get_physics_steps(&self) -> i64 {
        self.steps as i64
    }

    /// Closed centreline (x, z) in Godot world coordinates, for the minimap.
    #[func]
    fn get_track_points(&self) -> PackedVector2Array {
        let mut out = PackedVector2Array::new();
        for p in CENTERLINE.iter() {
            out.push(Vector2::new(p.0, p.1));
        }
        out
    }

    #[func]
    fn get_track_length(&self) -> f64 {
        TRACK_LEN as f64
    }

    #[func]
    fn get_half_width(&self) -> f64 {
        HALF_WIDTH as f64
    }

    #[func]
    fn get_helper_version(&self) -> GString {
        GString::from(format!(

            "racer3d_native {} | gdext {} | godot {}",
            env!("CARGO_PKG_VERSION"),
            "godot 0.5.6",
            Engine::singleton().get_version_info().get("string").map(|v| v.to::<GString>()).unwrap_or_default()
        ).as_str())
    }
}

#[godot_api]
impl INode for RaceNative {
    fn init(base: Base<Node>) -> Self {
        // Curvature at each centreline vertex (finite difference of tangents).
        let mut kappa = vec![0.0f32; N];
        for i in 0..N {
            let p = CENTERLINE[(i + N - 1) % N];
            let c = CENTERLINE[i];
            let n = CENTERLINE[(i + 1) % N];
            let a0 = (c.1 - p.1).atan2(c.0 - p.0);
            let a1 = (n.1 - c.1).atan2(n.0 - c.0);
            let ds_prev = if i == 0 { c.2 + TRACK_LEN - p.2 } else { c.2 - p.2 };
            let ds_next = if i + 1 == N { n.2 + TRACK_LEN - c.2 } else { n.2 - c.2 };
            kappa[i] = wrap_angle(a1 - a0) / ((ds_prev + ds_next) * 0.5);
        }
        Self {
            base,
            in_throttle: 0.0,
            in_brake: 0.0,
            in_steer: 0.0,
            in_handbrake: false,
            controls_locked: true,
            autopilot: false,
            telemetry_logging: true,
            pos_x: 0.0,
            pos_z: 0.0,
            yaw: 0.0,
            v_long: 0.0,
            v_lat: 0.0,
            yaw_rate: 0.0,
            steer_angle: 0.0,
            throttle_applied: 0.0,
            brake_applied: 0.0,
            s: 0.0,
            prev_s: 0.0,
            lateral: 0.0,
            on_track: true,
            offroad: false,
            kappa,
            total_laps: 3,
            lap: 0,
            race_started: false,
            finished: false,
            race_time: 0.0,
            lap_time: 0.0,
            last_lap: 0.0,
            best_lap: 0.0,
            total_time: 0.0,
            lap_times: Vec::new(),
            wall_hits: 0,
            wall_cooldown: 0.0,
            log_timer: 0.0,
            steps: 0,
        }
    }

    fn ready(&mut self) {
        let info = Engine::singleton().get_version_info();
        godot_print!(
            "[racer3d-native] RaceNative ready | gdext 0.5.6 (API 4.7) on Godot {} | circuit {:.2} m, {} centreline points, {} native physics ticks/s",
            info.get("string").map(|v| v.to::<GString>()).unwrap_or_default(),
            TRACK_LEN,
            N,
            Engine::singleton().get_physics_ticks_per_second()
        );
        self.reset_race(3);
    }

    fn physics_process(&mut self, delta: f64) {
        let dt = (delta as f32).clamp(0.001, 0.05);
        self.step(dt);
    }
}

impl RaceNative {
    fn kappa_at(&self, s: f32) -> f32 {
        let u = s.rem_euclid(TRACK_LEN) / TRACK_LEN * N as f32;
        self.kappa[(u as usize) % N]
    }

    fn refresh_surface(&mut self) {
        let was_offroad = self.offroad;
        self.on_track = self.lateral.abs() <= HALF_WIDTH;
        self.offroad = self.lateral.abs() > OFFROAD_LIMIT;
        let offroad = self.offroad;
        if was_offroad != offroad {
            godot_print!(
                "[racer3d-native] {} at s={:.1}m lateral={:+.2}m speed={:.0}km/h",
                if offroad { "OFF-TRACK" } else { "BACK ON TRACK" },
                self.s, self.lateral, self.get_speed_kmh()
            );
            self.base_mut().emit_signal("off_track_changed", &[offroad.to_variant()]);
        }
    }

    fn autopilot_inputs(&self) -> (f32, f32, f32) {
        let speed = self.v_long.max(0.0);
        let ld = (8.0 + speed * 0.52).clamp(8.0, 36.0);
        let target_lat = (-0.32 * self.lateral).clamp(-2.0, 2.0);
        let (lx, lz) = track_point(self.s + ld, target_lat);
        let fx = self.yaw.cos();
        let fz = self.yaw.sin();
        let dx = lx - self.pos_x;
        let dz = lz - self.pos_z;
        let cross = fx * dz - fz * dx;
        let dot = fx * dx + fz * dz;
        let alpha = cross.atan2(dot);
        let dist = (dx * dx + dz * dz).sqrt().max(4.0);
        let ms = max_steer_at(speed);
        let steer_angle = (2.0 * WHEELBASE * alpha.sin() / dist).atan();
        let steer = (steer_angle / ms).clamp(-1.0, 1.0);

        // Braking-point planning: slowest corner reachable within braking distance.
        let a_brake = 8.0f32;
        let a_lat = 10.2f32;
        let mut v_target = V_MAX;
        let scan = ((speed * speed) / (2.0 * 6.0) + 26.0).clamp(24.0, 175.0);
        let mut d = 0.0f32;
        while d < scan {
            let k = self.kappa_at(self.s + d + 1.5).abs().max(1e-4);
            let v_corner = (a_lat / k).sqrt().min(V_MAX);
            let allowed = (v_corner * v_corner + 2.0 * a_brake * d).sqrt();
            if allowed < v_target {
                v_target = allowed;
            }
            d += 2.0;
        }
        let err = v_target - speed;
        if err >= 0.0 {
            ((err * 0.55).clamp(0.0, 1.0), 0.0, steer)
        } else {
            (0.0, ((-err) * 0.32).clamp(0.0, 1.0), steer)
        }
    }

    fn step(&mut self, dt: f32) {
        self.steps += 1;

        // -------- controls --------
        // Controls lock (grid / countdown) always wins, even over the autopilot.
        let (mut throttle, mut brake, mut steer, handbrake) = if self.controls_locked {
            (0.0, 1.0, 0.0, false)
        } else if self.autopilot && !self.finished {
            let (t, b, s) = self.autopilot_inputs();
            (t, b, s, false)
        } else if self.finished {
            (0.0, 1.0, 0.0, false)
        } else {
            (self.in_throttle, self.in_brake, self.in_steer, self.in_handbrake)
        };
        if self.finished {
            // hold the car on the brakes after the flag, but let it coast to a stop
            throttle = 0.0;
            brake = brake.max(0.6);
            steer = 0.0;
        }
        self.throttle_applied = throttle;
        self.brake_applied = brake;

        // -------- surface state from previous localisation --------
        let on_curb = self.lateral.abs() > HALF_WIDTH - 0.15 && self.lateral.abs() <= OFFROAD_LIMIT;
        let offroad = self.offroad;

        // -------- steering --------
        let speed = self.v_long.abs();
        let ms = max_steer_at(speed);
        let target_steer_angle = steer * ms;
        self.steer_angle += (target_steer_angle - self.steer_angle) * (1.0 - (-dt * 11.0).exp());

        // -------- longitudinal forces --------
        let v = self.v_long;
        let downforce = 0.5 * 1.2 * 1.9 * v * v;
        let load = MASS * G + downforce;
        let mu: f32 = if offroad { 0.62 } else if on_curb { 1.15 } else { 1.38 };
        let drive_limit = 11500.0 * mu.min(1.2);
        let mut f_long = throttle * (POWER * throttle / v.abs().max(7.0)).min(drive_limit).min(POWER / 7.0);
        let brake_force = 15500.0 * brake;
        let reverse_mode = brake > 0.05 && throttle < 0.05 && v <= 0.6 && !self.finished;
        if brake > 0.05 && !reverse_mode {
            f_long -= brake_force;
        }
        if handbrake {
            f_long -= 5200.0;
        }
        // Rev limiter near V_MAX.
        if v > V_MAX - 3.0 {
            let cut = ((V_MAX - v) / 3.0).clamp(0.0, 1.0);
            if f_long > 0.0 {
                f_long *= cut;
            }
            if v > V_MAX {
                f_long -= (v - V_MAX) * 2500.0;
            }
        }
        let grip_long = mu * load;
        f_long = f_long.clamp(-grip_long, grip_long);

        let drag = 0.43 * v * v;
        let roll = if offroad { 1500.0 } else if on_curb { 260.0 } else { 196.0 };
        let engine_brake = if throttle < 0.05 && v > 1.0 { 240.0 + 12.0 * v } else { 0.0 };
        let resist = drag + roll + engine_brake;
        let resist_dir = v / (v.abs() + 0.35);
        let mut new_v = v + (f_long / MASS - resist / MASS * resist_dir) * dt;
        if brake > 0.05 && !reverse_mode && v > 0.0 && new_v < 0.0 {
            new_v = 0.0;
        }
        if reverse_mode {
            new_v = new_v.max(-9.0);
        }
        if offroad {
            new_v = new_v.clamp(-12.0, 32.0);
        }
        self.v_long = new_v;

        // -------- lateral / yaw --------
        let speed_abs = self.v_long.abs();
        let grip = if offroad {
            4.5
        } else if handbrake {
            1.5
        } else if on_curb {
            7.5
        } else {
            8.8
        };
        let mut target_yaw_rate = self.v_long * self.steer_angle.tan() / WHEELBASE;
        let a_lat_max = mu * (G + downforce / MASS) * if handbrake { 0.72 } else { 0.94 };
        let max_yaw_rate = a_lat_max / speed_abs.max(2.0);
        if target_yaw_rate.abs() > max_yaw_rate {
            target_yaw_rate = target_yaw_rate.signum() * max_yaw_rate;
        }
        let yaw_resp = if handbrake { 7.0 } else { 9.0 };
        self.yaw_rate += (target_yaw_rate - self.yaw_rate) * (1.0 - (-yaw_resp * dt).exp());
        self.v_lat += (-self.v_long * self.yaw_rate - self.v_lat * grip) * dt;

        // -------- integrate pose --------
        let fx = self.yaw.cos();
        let fz = self.yaw.sin();
        let rx = -fz;
        let rz = fx;
        self.pos_x += (fx * self.v_long + rx * self.v_lat) * dt;
        self.pos_z += (fz * self.v_long + rz * self.v_lat) * dt;
        self.yaw = wrap_angle(self.yaw + self.yaw_rate * dt);

        // -------- locate on circuit --------
        self.prev_s = self.s;
        let loc = locate(self.pos_x, self.pos_z);
        self.s = loc.s;
        self.lateral = loc.lateral;
        let (tx, tz) = (loc.tx, loc.tz);

        // -------- barrier collision --------
        if self.wall_cooldown > 0.0 {
            self.wall_cooldown -= dt;
        }
        if self.lateral.abs() > WALL_LIMIT {
            let sign = self.lateral.signum();
            let nx = -tz * sign;
            let nz = tx * sign;
            let excess = self.lateral.abs() - WALL_LIMIT;
            self.pos_x -= nx * excess;
            self.pos_z -= nz * excess;
            self.lateral = sign * WALL_LIMIT;

            let vx = fx * self.v_long + rx * self.v_lat;
            let vz = fz * self.v_long + rz * self.v_lat;
            let vn = vx * nx + vz * nz;
            if vn > 0.0 {
                // cancel the velocity component into the barrier (small restitution)
                let restitution = 0.16;
                let mut vx2 = vx - (1.0 + restitution) * vn * nx;
                let mut vz2 = vz - (1.0 + restitution) * vn * nz;

                // steer the body back parallel to the barrier (in the direction of travel)
                let vt = vx * tx + vz * tz;
                let dir = if vt >= 0.0 { 1.0 } else { -1.0 };
                let desired = (tz * dir).atan2(tx * dir);
                let dyaw = wrap_angle(desired - self.yaw);
                let mut align = 0.20f32;

                if vn > 1.0 && self.wall_cooldown <= 0.0 {
                    // a real impact: scrub speed, settle the yaw and report it once
                    self.wall_cooldown = 0.35;
                    let scrub = (0.05 + 0.017 * vn).clamp(0.05, 0.45);
                    vx2 *= 1.0 - scrub;
                    vz2 *= 1.0 - scrub;
                    self.yaw_rate *= 0.5;
                    align = 0.34;
                    self.wall_hits += 1;
                    godot_print!(
                        "[racer3d-native] WALL HIT #{} at s={:.1}m side={} impact={:.1} m/s -> {:.0} km/h",
                        self.wall_hits,
                        self.s,
                        if sign > 0.0 { "right" } else { "left" },
                        vn,
                        ((vx2 * vx2 + vz2 * vz2).sqrt() * 3.6)
                    );
                    self.base_mut().emit_signal("wall_hit", &[(vn as f64).to_variant()]);
                }
                self.yaw = wrap_angle(self.yaw + dyaw * align);
                // re-express the post-collision world velocity in the aligned body frame
                let fx2 = self.yaw.cos();
                let fz2 = self.yaw.sin();
                let rx2 = -fz2;
                let rz2 = fx2;
                self.v_long = vx2 * fx2 + vz2 * fz2;
                self.v_lat = vx2 * rx2 + vz2 * rz2;
                let into = self.yaw_rate * dyaw.signum();
                if into > 0.0 {
                    self.yaw_rate *= 0.7;
                }
            }
        }
        self.refresh_surface();

        // -------- start/finish line, laps, timing --------
        if self.race_started && !self.finished {
            self.race_time += dt as f64;
            self.lap_time += dt as f64;
        }
        let forward_dot = fx * tx + fz * tz;
        let line_cross = self.prev_s > TRACK_LEN * 0.72 && self.s < TRACK_LEN * 0.28 && forward_dot > 0.25;
        if line_cross && !self.finished {
            if !self.race_started {
                self.race_started = true;
                self.lap = 1;
                self.race_time = 0.0;
                self.lap_time = 0.0;
                godot_print!(
                    "[racer3d-native] START/FINISH crossed at speed {:.1} km/h -> lap 1/{} timing started",
                    self.get_speed_kmh(), self.total_laps
                );
                self.base_mut().emit_signal("race_started", &[]);
            } else {
                let completed = self.lap;
                let lt = self.lap_time;
                self.last_lap = lt;
                self.lap_times.push(lt);
                if self.best_lap <= 0.0 || lt < self.best_lap {
                    self.best_lap = lt;
                }
                godot_print!(
                    "[racer3d-native] LAP {} complete: {:.3}s (best {:.3}s) at {:.1} km/h",
                    completed, lt, self.best_lap, self.get_speed_kmh()
                );
                let best = self.best_lap;
                self.base_mut().emit_signal(
                    "lap_completed",
                    &[completed.to_variant(), lt.to_variant(), best.to_variant()],
                );
                if completed >= self.total_laps {
                    self.finished = true;
                    self.total_time = self.race_time;
                    godot_print!(
                        "[racer3d-native] RACE FINISHED: {} laps in {:.3}s, best lap {:.3}s, wall hits {}",
                        completed, self.total_time, self.best_lap, self.wall_hits
                    );
                    let total = self.total_time;
                    let best = self.best_lap;
                    self.base_mut().emit_signal(
                        "race_finished",
                        &[total.to_variant(), best.to_variant()],
                    );
                } else {
                    self.lap += 1;
                    self.lap_time = 0.0;
                }
            }
        }

        // -------- periodic telemetry (proof that Rust owns the simulation) --------
        if self.telemetry_logging {
            self.log_timer += dt;
            if self.log_timer >= 1.0 {
                self.log_timer -= 1.0;
                godot_print!(
                    "[racer3d-native][telemetry] t={:.2}s lap={}/{} s={:.1}m lat={:+.2}m v={:.1}km/h rpm={:.0} gear={} slip={:.1} steps={}",
                    self.race_time, self.lap, self.total_laps, self.s, self.lateral, self.get_speed_kmh(),
                    self.get_rpm(), self.get_gear(), self.v_lat.abs(), self.steps
                );
            }
        }
    }
}

struct Racer3dNative;

#[gdextension]
unsafe impl ExtensionLibrary for Racer3dNative {}
