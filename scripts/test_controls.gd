extends SceneTree
# Headless physics test for MANUAL driving of the native RaceNative node:
# throttle, steering, handbrake drift, brakes, barrier collision, lap timing start.
# (The autopilot race is covered separately by scripts/test_race.gd.)

var native
var wall_hits := 0
var off_events := 0
var walls_strength := 0.0
var started_sig := 0

func _initialize():
	print("[test_controls] godot ", Engine.get_version_info()["string"])
	if "--gd" in OS.get_cmdline_user_args():
		print("[test] backend = GDScript fallback (race_native_gd.gd)")
		native = load("res://scripts/race_native_gd.gd").new()
	else:
		native = ClassDB.instantiate("RaceNative")
	root.add_child(native)
	native.wall_hit.connect(_on_wall)
	native.off_track_changed.connect(_on_off)
	native.race_started.connect(_on_started)
	native.set_telemetry_logging(false)
	_run()

func _on_wall(strength): wall_hits += 1; walls_strength = max(walls_strength, strength)
func _on_off(_o): off_events += 1
func _on_started(): started_sig += 1

func _wait(frames: int):
	for i in range(frames):
		await physics_frame

func _reset(locked: bool):
	native.reset_race(2)
	native.set_autopilot(false)
	native.set_controls_locked(locked)

func _run():
	var ok := true

	# ---------------- A. locked controls + throttle + start line ----------------
	_reset(true)
	native.set_controls(1.0, 0.0, 0.0, false)
	await _wait(60)
	var v_locked: float = native.get_speed_kmh()
	print("[test_controls] A locked: speed=%.2f km/h grid_s=%.2f lap=%d" % [v_locked, native.get_track_position(), native.get_lap()])
	if v_locked > 1.0: ok = false
	native.set_controls_locked(false)
	native.set_controls(1.0, 0.0, 0.0, false)
	await _wait(480)
	var v_accel: float = native.get_speed_kmh()
	print("[test_controls] A 4.0s full throttle: speed=%.1f km/h s=%.1f m lap=%d started=%s race_time=%.3f" % [v_accel, native.get_track_position(), native.get_lap(), str(native.is_race_started()), native.get_race_time()])
	if v_accel < 100.0 or int(native.get_lap()) != 1 or not native.is_race_started() or started_sig != 1: ok = false

	# ---------------- B. steering left / right ----------------
	_reset(false)
	native.set_controls(1.0, 0.0, 0.0, false)
	await _wait(420)
	var h0: float = native.get_heading()
	var v_steer: float = native.get_speed_kmh()
	native.set_controls(0.6, 0.0, 1.0, false)
	await _wait(44)
	var h_right: float = native.get_heading()
	native.set_controls(0.6, 0.0, -1.0, false)
	await _wait(80)
	var h_left: float = native.get_heading()
	print("[test_controls] B steering @%.0f km/h: heading %.3f -> right %.3f -> left %.3f rad, lateral=%+.2f m" % [v_steer, h0, h_right, h_left, native.get_lateral()])
	if h_right <= h0 + 0.04: ok = false
	if h_left >= h_right - 0.08: ok = false

	# ---------------- C. handbrake drift ----------------
	# normal grip reference
	_reset(false)
	native.set_controls(1.0, 0.0, 0.0, false)
	await _wait(300)
	var v_hb_test: float = native.get_speed_kmh()
	native.set_controls(0.6, 0.0, 0.8, false)
	var slip_normal := 0.0
	for i in range(72):
		await physics_frame
		slip_normal = max(slip_normal, float(native.get_slip()))
	var hb_hits_start := wall_hits
	# handbrake version
	_reset(false)
	native.set_controls(1.0, 0.0, 0.0, false)
	await _wait(300)
	native.set_controls(0.6, 0.0, 0.8, false)
	var slip_max := 0.0
	for i in range(72):
		native.set_controls(0.55, 0.0, 0.8, true)
		await physics_frame
		slip_max = max(slip_max, float(native.get_slip()))
	var v_after_hb: float = native.get_speed_kmh()
	print("[test_controls] C handbrake @%.0f km/h: normal max slip=%.2f m/s, handbrake max slip=%.2f m/s, speed after=%.1f km/h, wall_hits=%d" % [v_hb_test, slip_normal, slip_max, v_after_hb, wall_hits - hb_hits_start])
	if slip_normal > 2.2: ok = false
	if slip_max < 1.6 or slip_max <= slip_normal * 1.4: ok = false

	# ---------------- D. brakes ----------------
	_reset(false)
	native.set_controls(1.0, 0.0, 0.0, false)
	await _wait(420)
	var v_before_brake: float = native.get_speed_kmh()
	native.set_controls(0.0, 1.0, 0.0, false)
	await _wait(420)
	var v_stop: float = native.get_speed_kmh()
	print("[test_controls] D brake: %.1f km/h -> %.2f km/h in 3.5 s" % [v_before_brake, v_stop])
	if v_stop > 6.0: ok = false

	# ---------------- E. barrier collision ----------------
	wall_hits = 0
	walls_strength = 0.0
	_reset(false)
	native.set_controls(1.0, 0.0, 0.0, false)
	await _wait(360)
	var v_pre: float = native.get_speed_kmh()
	native.set_controls(0.9, 0.0, 1.0, false)
	var guard := 0
	while wall_hits == 0 and guard < 700:
		await physics_frame
		guard += 1
	var hits_at_impact := wall_hits
	var v_hit: float = native.get_speed_kmh()
	var lat_hit: float = native.get_lateral()
	var v_impact: float = walls_strength
	# ease off the steering and keep rolling along the barrier for 1.8 s:
	# the car must recover speed and the native layer must not spam wall_hit
	native.set_controls(0.8, 0.0, 0.22, false)
	await _wait(216)
	var v_leaning: float = native.get_speed_kmh()
	var hits_end := wall_hits
	print("[test_controls] E barrier: pre=%.1f km/h impact=%.1f m/s speed_after=%.1f km/h lat=%+.2f hits=%d | easing off 1.8s: speed=%.1f km/h hits=%d" % [v_pre, v_impact, v_hit, lat_hit, hits_at_impact, v_leaning, hits_end])
	if hits_at_impact == 0 or v_impact < 1.0: ok = false
	if hits_at_impact > 2: ok = false
	if v_hit > v_pre * 0.9: ok = false
	if v_leaning < 30.0: ok = false
	if hits_end > hits_at_impact + 2: ok = false

	print("[test_controls] RESULT ok=%s off_events=%d steps=%d" % [str(ok), off_events, native.get_physics_steps()])
	quit(0 if ok else 1)
