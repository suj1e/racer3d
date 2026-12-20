extends Node
## RaceNativeGD — pure-GDScript port of the Rust gdext `RaceNative` class.
##
## Web browsers cannot load the desktop gdext dylib, so `main.gd` falls back to
## this node whenever `RaceNative` is not registered in ClassDB (Web build, or
## a desktop run before `cargo build`). Desktop builds keep using the Rust
## implementation — both expose the same signals, methods and physics model:
##   * vehicle dynamics (engine curve, brakes, drag, downforce, grip circle,
##     lateral slip / handbrake drift, off-track grip loss),
##   * circuit localisation on the closed centreline (arc-length `s`, signed
##     lateral offset), barrier collision with restitution + speed scrub,
##   * start/finish crossing, lap counting, lap/best/total timing,
##   * HUD getters, autopilot (pure pursuit + curvature braking), telemetry.
## The maths mirrors rust/src/lib.rs line for line; centreline data comes from
## scripts/track_data.gd (generated from the same blender/track_def.py).

signal race_started
signal lap_completed(lap: int, lap_time: float, best_lap: float)
signal race_finished(total_time: float, best_lap: float)
signal wall_hit(strength: float)
signal off_track_changed(off_track: bool)

const TrackData := preload("res://scripts/track_data.gd")
const N := TrackData.COUNT
const TRACK_LEN := TrackData.TRACK_LEN
const HALF_WIDTH := TrackData.HALF_WIDTH
const WALL_OFFSET := TrackData.WALL_OFFSET
const GRID_OFFSET := TrackData.GRID_OFFSET

const WHEELBASE := 2.65
const MASS := 1250.0
const G := 9.81
## Maximum lateral offset of the car centre before the barrier stops it.
const WALL_LIMIT := WALL_OFFSET - 1.0
## Beyond this lateral offset the car is on grass / run-off.
const OFFROAD_LIMIT := HALF_WIDTH + 0.30
## Hard speed limiter (rev limiter in top gear), m/s (~216 km/h).
const V_MAX := 60.0
## Peak engine power, W.
const POWER := 300000.0

# ---- centreline tables ----
var cx := PackedFloat32Array()
var cz := PackedFloat32Array()
var cs := PackedFloat32Array()
var kappa := PackedFloat32Array()

# ---- driver inputs (set from GDScript) ----
var in_throttle := 0.0
var in_brake := 0.0
var in_steer := 0.0
var in_handbrake := false
var controls_locked := true
var autopilot := false
var telemetry_logging := true

# ---- vehicle state ----
var pos_x := 0.0
var pos_z := 0.0
var yaw := 0.0
var v_long := 0.0
var v_lat := 0.0
var yaw_rate := 0.0
var steer_angle := 0.0
var throttle_applied := 0.0
var brake_applied := 0.0

# ---- circuit localisation ----
var s := 0.0
var prev_s := 0.0
var lateral := 0.0
var on_track := true
var offroad := false
var loc_idx := -1

# ---- race state ----
var total_laps := 3
var lap := 0
var race_started_flag := false
var finished := false
var race_time := 0.0
var lap_time := 0.0
var last_lap := 0.0
var best_lap := 0.0
var total_time := 0.0
var lap_times: Array[float] = []
var wall_hits := 0
var wall_cooldown := 0.0

# ---- telemetry ----
var log_timer := 0.0
var steps := 0


func _init() -> void:
	cx.resize(N)
	cz.resize(N)
	cs.resize(N)
	kappa.resize(N)
	var flat := PackedFloat32Array(TrackData.CENTERLINE)
	for i in N:
		cx[i] = flat[i * 3]
		cz[i] = flat[i * 3 + 1]
		cs[i] = flat[i * 3 + 2]
	# Curvature at each centreline vertex (finite difference of tangents).
	for i in N:
		var ip := (i + N - 1) % N
		var inx := (i + 1) % N
		var a0 := atan2(cz[i] - cz[ip], cx[i] - cx[ip])
		var a1 := atan2(cz[inx] - cz[i], cx[inx] - cx[i])
		var ds_prev := cs[i] + TRACK_LEN - cs[ip] if i == 0 else cs[i] - cs[ip]
		var ds_next := cs[inx] + TRACK_LEN - cs[i] if inx == 0 else cs[inx] - cs[i]
		kappa[i] = _wrap_angle(a1 - a0) / ((ds_prev + ds_next) * 0.5)


func _ready() -> void:
	print("[racer3d-gd] RaceNative (GDScript web fallback) ready | Godot %s | circuit %.2f m, %d centreline points, %d physics ticks/s" % [
		str(Engine.get_version_info().get("string", "")), TRACK_LEN, N, Engine.physics_ticks_per_second])
	reset_race(3)


func _physics_process(delta: float) -> void:
	var dt := clampf(delta, 0.001, 0.05)
	_step(dt)


# ------------------------------------------------------------------ public API

## Reset the car to the grid, lock the controls and arm the race.
func reset_race(laps: int) -> void:
	total_laps = clampi(laps, 1, 99)
	var s0 := fposmod(TRACK_LEN - GRID_OFFSET, TRACK_LEN)
	var cp := _centre_pose(s0)
	var lateral0 := -2.5
	pos_x = cp[0] - cp[3] * lateral0
	pos_z = cp[1] + cp[2] * lateral0
	yaw = atan2(cp[3], cp[2])
	v_long = 0.0
	v_lat = 0.0
	yaw_rate = 0.0
	steer_angle = 0.0
	in_throttle = 0.0
	in_brake = 0.0
	in_steer = 0.0
	in_handbrake = false
	throttle_applied = 0.0
	brake_applied = 0.0
	controls_locked = true
	s = s0
	prev_s = s0
	lateral = lateral0
	on_track = true
	offroad = false
	lap = 0
	race_started_flag = false
	finished = false
	race_time = 0.0
	lap_time = 0.0
	last_lap = 0.0
	best_lap = 0.0
	total_time = 0.0
	lap_times.clear()
	wall_hits = 0
	wall_cooldown = 0.0
	log_timer = 0.0
	steps = 0
	loc_idx = -1
	_refresh_surface()
	print("[racer3d-gd] reset_race: laps=%d grid_s=%.2fm lateral=%.2fm yaw=%.3frad autopilot=%s" % [
		total_laps, s, lateral, yaw, str(autopilot)])


## Lock (countdown / menus) or release (green light) the driver controls.
func set_controls_locked(locked: bool) -> void:
	controls_locked = locked
	if locked:
		in_throttle = 0.0
		in_brake = 1.0
		in_steer = 0.0
		in_handbrake = false


func is_controls_locked() -> bool:
	return controls_locked


## Called by GDScript every physics tick (throttle 0..1, brake 0..1,
## steer -1..1 where +1 = right, handbrake).
func set_controls(throttle: float, brake: float, steer: float, handbrake: bool) -> void:
	in_throttle = clampf(throttle, 0.0, 1.0)
	in_brake = clampf(brake, 0.0, 1.0)
	in_steer = clampf(steer, -1.0, 1.0)
	in_handbrake = handbrake


## Enable/disable the built-in autopilot (pure-pursuit + curvature braking).
func set_autopilot(enabled: bool) -> void:
	autopilot = enabled
	print("[racer3d-gd] autopilot=%s" % str(enabled))


func is_autopilot() -> bool:
	return autopilot


func set_telemetry_logging(enabled: bool) -> void:
	telemetry_logging = enabled


# ------------------------------------------------------------------ HUD API

func get_speed_kmh() -> float:
	return sqrt(v_long * v_long + v_lat * v_lat) * 3.6


func get_speed_ms() -> float:
	return v_long


func get_slip() -> float:
	return absf(v_lat)


func get_x() -> float:
	return pos_x


func get_z() -> float:
	return pos_z


func get_heading() -> float:
	return yaw


## Rotation around Godot's +Y axis so that the model (facing -Z) matches `yaw`.
func get_rotation_y() -> float:
	return -yaw - PI * 0.5


func get_steer_angle() -> float:
	return steer_angle


func get_throttle_applied() -> float:
	return throttle_applied


func get_brake_applied() -> float:
	return brake_applied


func get_rpm() -> float:
	var kmh := maxf(absf(v_long) * 3.6, 0.0)
	if kmh < 2.0:
		return 1100.0 + throttle_applied * 3200.0
	const BOUNDS := [0.0, 55.0, 92.0, 132.0, 174.0, 218.0, 281.0]
	for i in range(BOUNDS.size() - 1):
		var lo: float = BOUNDS[i]
		var hi: float = BOUNDS[i + 1]
		if kmh < hi:
			var frac := clampf((kmh - lo) / (hi - lo), 0.0, 1.0)
			var rpm := 3600.0 + frac * 4200.0 + throttle_applied * 350.0
			return minf(rpm, 8200.0)
	return 7800.0


func get_gear() -> int:
	var kmh := absf(v_long) * 3.6
	if kmh < 2.0:
		return 0
	if kmh < 55.0:
		return 1
	if kmh < 92.0:
		return 2
	if kmh < 132.0:
		return 3
	if kmh < 174.0:
		return 4
	if kmh < 218.0:
		return 5
	return 6


func get_lap() -> int:
	return lap


func get_total_laps() -> int:
	return total_laps


func get_race_time() -> float:
	return race_time


func get_lap_time() -> float:
	return lap_time


func get_last_lap() -> float:
	return last_lap


func get_best_lap() -> float:
	return best_lap


func get_total_time() -> float:
	return total_time


func get_lap_times() -> PackedFloat64Array:
	return PackedFloat64Array(lap_times)


func get_progress() -> float:
	return s / TRACK_LEN


func get_lateral() -> float:
	return lateral


func get_track_position() -> float:
	return s


func is_off_track() -> bool:
	return offroad


func is_race_started() -> bool:
	return race_started_flag


func is_finished() -> bool:
	return finished


func get_wall_hits() -> int:
	return wall_hits


func get_physics_steps() -> int:
	return steps


## Closed centreline (x, z) in Godot world coordinates, for the minimap.
func get_track_points() -> PackedVector2Array:
	var out := PackedVector2Array()
	out.resize(N)
	for i in N:
		out[i] = Vector2(cx[i], cz[i])
	return out


func get_track_length() -> float:
	return TRACK_LEN


func get_half_width() -> float:
	return HALF_WIDTH


func get_helper_version() -> String:
	return "racer3d_gd_fallback 0.1.0 | gdscript (web) | godot %s" % str(Engine.get_version_info().get("string", ""))


# ------------------------------------------------------------------ internals

func _wrap_angle(a: float) -> float:
	while a > PI:
		a -= TAU
	while a < -PI:
		a += TAU
	return a


func _max_steer_at(speed: float) -> float:
	return 0.52 / (1.0 + speed * 0.055)


func _centre_pose(s_at: float) -> Array:
	var ss := fposmod(s_at, TRACK_LEN)
	var lo := 0
	var hi := N - 1
	while lo < hi:
		var mid := (lo + hi + 1) >> 1
		if cs[mid] <= ss:
			lo = mid
		else:
			hi = mid - 1
	var i := lo
	var j := (i + 1) % N
	var bs := cs[j] if j > 0 else TRACK_LEN
	var ax := cx[i]
	var az := cz[i]
	var bx := cx[j]
	var bz := cz[j]
	var ds := maxf(bs - cs[i], 1e-6)
	var t := clampf((ss - cs[i]) / ds, 0.0, 1.0)
	var dx := bx - ax
	var dz := bz - az
	var l := maxf(sqrt(dx * dx + dz * dz), 1e-6)
	return [ax + dx * t, az + dz * t, dx / l, dz / l, i]


## Point on the centreline at `s`, shifted `lat` metres to the right.
func _track_point(s_at: float, lat: float) -> Vector2:
	var cp := _centre_pose(s_at)
	return Vector2(cp[0] - cp[3] * lat, cp[1] + cp[2] * lat)


## Nearest point on the closed centreline. `hint` limits the scan to a window
## around the previous segment index (±12 m, far more than one 0.05 s tick can
## travel); hint < 0 does a full 585-segment search.
func _locate(px: float, pz: float, hint: int) -> Array:
	var best_d2 := INF
	var best_s := 0.0
	var best_lat := 0.0
	var best_tx := 0.0
	var best_tz := 0.0
	var best_i := 0
	var i0 := 0
	var i1 := N - 1
	if hint >= 0:
		i0 = hint - 12
		i1 = hint + 12
	for ii in range(i0, i1 + 1):
		var i := posmod(ii, N)
		var j := (i + 1) % N
		var ax := cx[i]
		var az := cz[i]
		var abx := cx[j] - ax
		var abz := cz[j] - az
		var len2 := abx * abx + abz * abz
		var bs := cs[j] if j > 0 else TRACK_LEN
		var ds := bs - cs[i]
		var t := clampf(((px - ax) * abx + (pz - az) * abz) / len2, 0.0, 1.0)
		var dx := px - (ax + abx * t)
		var dz := pz - (az + abz * t)
		var d2 := dx * dx + dz * dz
		if d2 < best_d2:
			best_d2 = d2
			var l := sqrt(len2)
			var tx := abx / l
			var tz := abz / l
			best_s = fposmod(cs[i] + ds * t, TRACK_LEN)
			best_lat = dx * (-tz) + dz * tx
			best_tx = tx
			best_tz = tz
			best_i = i
	return [best_s, best_lat, best_tx, best_tz, best_i]


func _kappa_at(s_at: float) -> float:
	var u := fposmod(s_at, TRACK_LEN) / TRACK_LEN * N
	return kappa[(int(u)) % N]


func _refresh_surface() -> void:
	var was_offroad := offroad
	on_track = absf(lateral) <= HALF_WIDTH
	offroad = absf(lateral) > OFFROAD_LIMIT
	if was_offroad != offroad:
		print("[racer3d-gd] %s at s=%.1fm lateral=%+.2fm speed=%.0fkm/h" % [
			"OFF-TRACK" if offroad else "BACK ON TRACK", s, lateral, get_speed_kmh()])
		off_track_changed.emit(offroad)


func _autopilot_inputs() -> Vector3:
	var speed := maxf(v_long, 0.0)
	var ld := clampf(8.0 + speed * 0.52, 8.0, 36.0)
	var target_lat := clampf(-0.32 * lateral, -2.0, 2.0)
	var lp := _track_point(s + ld, target_lat)
	var fx := cos(yaw)
	var fz := sin(yaw)
	var dx := lp.x - pos_x
	var dz := lp.y - pos_z
	var cross := fx * dz - fz * dx
	var dot := fx * dx + fz * dz
	var alpha := atan2(cross, dot)
	var dist := maxf(sqrt(dx * dx + dz * dz), 4.0)
	var ms := _max_steer_at(speed)
	var sa := atan(2.0 * WHEELBASE * sin(alpha) / dist)
	var steer := clampf(sa / ms, -1.0, 1.0)

	# Braking-point planning: slowest corner reachable within braking distance.
	var a_brake := 8.0
	var a_lat := 10.2
	var v_target := V_MAX
	var scan := clampf((speed * speed) / (2.0 * 6.0) + 26.0, 24.0, 175.0)
	var d := 0.0
	while d < scan:
		var k := maxf(absf(_kappa_at(s + d + 1.5)), 1e-4)
		var v_corner := minf(sqrt(a_lat / k), V_MAX)
		var allowed := sqrt(v_corner * v_corner + 2.0 * a_brake * d)
		if allowed < v_target:
			v_target = allowed
		d += 2.0
	var err := v_target - speed
	if err >= 0.0:
		return Vector3(clampf(err * 0.55, 0.0, 1.0), 0.0, steer)
	return Vector3(0.0, clampf((-err) * 0.32, 0.0, 1.0), steer)


func _step(dt: float) -> void:
	steps += 1

	# -------- controls --------
	# Controls lock (grid / countdown) always wins, even over the autopilot.
	var throttle := 0.0
	var brake := 0.0
	var steer := 0.0
	var handbrake := false
	if controls_locked:
		throttle = 0.0
		brake = 1.0
		steer = 0.0
		handbrake = false
	elif autopilot and not finished:
		var ai := _autopilot_inputs()
		throttle = ai.x
		brake = ai.y
		steer = ai.z
		handbrake = false
	elif finished:
		throttle = 0.0
		brake = 1.0
		steer = 0.0
		handbrake = false
	else:
		throttle = in_throttle
		brake = in_brake
		steer = in_steer
		handbrake = in_handbrake
	if finished:
		# hold the car on the brakes after the flag, but let it coast to a stop
		throttle = 0.0
		brake = maxf(brake, 0.6)
		steer = 0.0
	throttle_applied = throttle
	brake_applied = brake

	# -------- surface state from previous localisation --------
	var lat_abs := absf(lateral)
	var on_curb := lat_abs > HALF_WIDTH - 0.15 and lat_abs <= OFFROAD_LIMIT

	# -------- steering --------
	var speed := absf(v_long)
	var ms := _max_steer_at(speed)
	var target_steer := steer * ms
	steer_angle += (target_steer - steer_angle) * (1.0 - exp(-dt * 11.0))

	# -------- longitudinal forces --------
	var v := v_long
	var downforce := 0.5 * 1.2 * 1.9 * v * v
	var load := MASS * G + downforce
	var mu := 1.38
	if offroad:
		mu = 0.62
	elif on_curb:
		mu = 1.15
	var drive_limit := 11500.0 * minf(mu, 1.2)
	var f_long := throttle * minf(minf(POWER * throttle / maxf(absf(v), 7.0), drive_limit), POWER / 7.0)
	var brake_force := 15500.0 * brake
	var reverse_mode := brake > 0.05 and throttle < 0.05 and v <= 0.6 and not finished
	if brake > 0.05 and not reverse_mode:
		f_long -= brake_force
	if handbrake:
		f_long -= 5200.0
	# Rev limiter near V_MAX.
	if v > V_MAX - 3.0:
		var cut := clampf((V_MAX - v) / 3.0, 0.0, 1.0)
		if f_long > 0.0:
			f_long *= cut
		if v > V_MAX:
			f_long -= (v - V_MAX) * 2500.0
	var grip_long := mu * load
	f_long = clampf(f_long, -grip_long, grip_long)

	var drag := 0.43 * v * v
	var roll := 196.0
	if offroad:
		roll = 1500.0
	elif on_curb:
		roll = 260.0
	var engine_brake := (240.0 + 12.0 * v) if (throttle < 0.05 and v > 1.0) else 0.0
	var resist := drag + roll + engine_brake
	var resist_dir := v / (absf(v) + 0.35)
	var new_v := v + (f_long / MASS - resist / MASS * resist_dir) * dt
	if brake > 0.05 and not reverse_mode and v > 0.0 and new_v < 0.0:
		new_v = 0.0
	if reverse_mode:
		new_v = maxf(new_v, -9.0)
	if offroad:
		new_v = clampf(new_v, -12.0, 32.0)
	v_long = new_v

	# -------- lateral / yaw --------
	var speed_abs := absf(v_long)
	var grip := 8.8
	if offroad:
		grip = 4.5
	elif handbrake:
		grip = 1.5
	elif on_curb:
		grip = 7.5
	var target_yaw_rate := v_long * tan(steer_angle) / WHEELBASE
	var a_lat_max := mu * (G + downforce / MASS) * (0.72 if handbrake else 0.94)
	var max_yaw_rate := a_lat_max / maxf(speed_abs, 2.0)
	if absf(target_yaw_rate) > max_yaw_rate:
		target_yaw_rate = signf(target_yaw_rate) * max_yaw_rate
	var yaw_resp := 7.0 if handbrake else 9.0
	yaw_rate += (target_yaw_rate - yaw_rate) * (1.0 - exp(-yaw_resp * dt))
	v_lat += (-v_long * yaw_rate - v_lat * grip) * dt

	# -------- integrate pose --------
	var fx := cos(yaw)
	var fz := sin(yaw)
	var rx := -fz
	var rz := fx
	pos_x += (fx * v_long + rx * v_lat) * dt
	pos_z += (fz * v_long + rz * v_lat) * dt
	yaw = _wrap_angle(yaw + yaw_rate * dt)

	# -------- locate on circuit --------
	prev_s = s
	var loc := _locate(pos_x, pos_z, loc_idx)
	s = loc[0]
	lateral = loc[1]
	var tx: float = loc[2]
	var tz: float = loc[3]
	loc_idx = loc[4]

	# -------- barrier collision --------
	if wall_cooldown > 1e-9:
		wall_cooldown -= dt
	if wall_cooldown <= 0.0:
		wall_cooldown = 0.0
	if absf(lateral) > WALL_LIMIT:
		var sgn := signf(lateral)
		var nx := -tz * sgn
		var nz := tx * sgn
		var excess := absf(lateral) - WALL_LIMIT
		pos_x -= nx * excess
		pos_z -= nz * excess
		lateral = sgn * WALL_LIMIT

		var vx := fx * v_long + rx * v_lat
		var vz := fz * v_long + rz * v_lat
		var vn := vx * nx + vz * nz
		if vn > 0.0:
			# cancel the velocity component into the barrier (small restitution)
			var restitution := 0.16
			var vx2 := vx - (1.0 + restitution) * vn * nx
			var vz2 := vz - (1.0 + restitution) * vn * nz

			# steer the body back parallel to the barrier (in the direction of travel)
			var vt := vx * tx + vz * tz
			var dir := 1.0 if vt >= 0.0 else -1.0
			var desired := atan2(tz * dir, tx * dir)
			var dyaw := _wrap_angle(desired - yaw)
			var align := 0.20

			if vn > 1.0 and wall_cooldown <= 0.0:
				# a real impact: scrub speed, settle the yaw and report it once
				wall_cooldown = 0.35
				var scrub := clampf(0.05 + 0.017 * vn, 0.05, 0.45)
				vx2 *= 1.0 - scrub
				vz2 *= 1.0 - scrub
				yaw_rate *= 0.5
				align = 0.34
				wall_hits += 1
				print("[racer3d-gd] WALL HIT #%d at s=%.1fm side=%s impact=%.1f m/s -> %.0f km/h" % [
					wall_hits, s, "right" if sgn > 0.0 else "left", vn,
					sqrt(vx2 * vx2 + vz2 * vz2) * 3.6])
				wall_hit.emit(vn)
			yaw = _wrap_angle(yaw + dyaw * align)
			# re-express the post-collision world velocity in the aligned body frame
			var fx2 := cos(yaw)
			var fz2 := sin(yaw)
			var rx2 := -fz2
			var rz2 := fx2
			v_long = vx2 * fx2 + vz2 * fz2
			v_lat = vx2 * rx2 + vz2 * rz2
			var into := yaw_rate * signf(dyaw)
			if into > 0.0:
				yaw_rate *= 0.7
	_refresh_surface()

	# -------- start/finish line, laps, timing --------
	if race_started_flag and not finished:
		race_time += dt
		lap_time += dt
	var forward_dot := fx * tx + fz * tz
	var line_cross := prev_s > TRACK_LEN * 0.72 and s < TRACK_LEN * 0.28 and forward_dot > 0.25
	if line_cross and not finished:
		if not race_started_flag:
			race_started_flag = true
			lap = 1
			race_time = 0.0
			lap_time = 0.0
			print("[racer3d-gd] START/FINISH crossed at speed %.1f km/h -> lap 1/%d timing started" % [
				get_speed_kmh(), total_laps])
			race_started.emit()
		else:
			var completed := lap
			var lt := lap_time
			last_lap = lt
			lap_times.append(lt)
			if best_lap <= 0.0 or lt < best_lap:
				best_lap = lt
			print("[racer3d-gd] LAP %d complete: %.3fs (best %.3fs) at %.1f km/h" % [
				completed, lt, best_lap, get_speed_kmh()])
			lap_completed.emit(completed, lt, best_lap)
			if completed >= total_laps:
				finished = true
				total_time = race_time
				print("[racer3d-gd] RACE FINISHED: %d laps in %.3fs, best lap %.3fs, wall hits %d" % [
					completed, total_time, best_lap, wall_hits])
				race_finished.emit(total_time, best_lap)
			else:
				lap += 1
				lap_time = 0.0

	# -------- periodic telemetry (proof that the sim is running in GDScript on Web) --------
	if telemetry_logging:
		log_timer += dt
		if log_timer >= 1.0:
			log_timer -= 1.0
			print("[racer3d-gd][telemetry] t=%.2fs lap=%d/%d s=%.1fm lat=%+.2fm v=%.1fkm/h rpm=%.0f gear=%d slip=%.1f steps=%d" % [
				race_time, lap, total_laps, s, lateral, get_speed_kmh(), get_rpm(), get_gear(), absf(v_lat), steps])
