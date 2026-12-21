extends Node3D
## Racer3D — main scene controller.
## Builds the world (sky/sun, track.glb, car.glb, chase camera, UI) and wires
## input to the native `RaceNative` node (godot-rust/gdext), which owns the
## vehicle physics, track limits, lap counting and timing.

const TOTAL_LAPS := 3
const COUNTDOWN_START := 0.55
const COUNTDOWN_INTERVAL := 0.52
const GO_TIME := 3.35
const WHEEL_R := 0.362
const UiScript := preload("res://scripts/ui.gd")
const TreesScript := preload("res://scripts/trees.gd")

var native: Node
var native_backend := "rust"   # "rust" (gdext) or "gdscript" (web fallback)
var car: Node3D
var car_body: MeshInstance3D
var wheels := {}
var wheel_spin := 0.0
var cam: Camera3D
var ui: Control
var env: Environment
var sun: DirectionalLight3D
var fill_light: DirectionalLight3D
var trees: Node3D

var state := "menu"          # menu | countdown | racing | finished
var total_laps := TOTAL_LAPS
var countdown_t := 0.0
var lights_on := 0
var go_flash := 0.0

# camera state
var cam_mode := 0            # 0 chase, 1 hood
var cam_look := Vector3.ZERO
var menu_t := 0.0
var finish_t := 0.0
var finish_ang0 := 0.0
var cam_shake := 0.0

# car materials we animate / tune at runtime
var tail_mat: StandardMaterial3D

# command line
var arg_demo := false
var arg_shots := ""
var arg_laps := TOTAL_LAPS

# screenshot automation
var shot_stage := 0
var shot_t := 0.0
var shot_busy := false
var shot_count := 0
var shot_go_pending := false


func _ready() -> void:
	_parse_args()
	_setup_environment()
	_setup_track()
	_setup_trees()
	_setup_car()
	_setup_camera()
	_setup_native()
	_setup_ui()
	total_laps = arg_laps
	_go_menu_state()
	print("[main] Racer3D ready | state=menu | laps=%d | demo=%s | shots=%s" % [total_laps, str(arg_demo), arg_shots])
	if arg_demo and arg_shots == "":
		# attract / headless demo mode: jump straight onto the grid and race with the native autopilot
		call_deferred("start_race", true)


func _parse_args() -> void:
	for a in OS.get_cmdline_user_args():
		if a == "--demo":
			arg_demo = true
		elif a.begins_with("--shots="):
			arg_shots = a.substr(8)
		elif a.begins_with("--laps="):
			arg_laps = clampi(int(a.substr(7)), 1, 9)


# --------------------------------------------------------------------------- world setup

func _setup_environment() -> void:
	var we := WorldEnvironment.new()
	we.name = "WorldEnvironment"
	env = Environment.new()
	var sky := Sky.new()
	var sm := ProceduralSkyMaterial.new()
	sm.sky_top_color = Color(0.095, 0.25, 0.58)
	sm.sky_horizon_color = Color(0.58, 0.70, 0.84)
	sm.sky_curve = 0.11
	sm.sky_energy_multiplier = 1.0
	sm.ground_bottom_color = Color(0.10, 0.12, 0.11)
	sm.ground_horizon_color = Color(0.58, 0.68, 0.80)
	sm.ground_curve = 0.05
	sm.sun_angle_max = 14.0
	sm.sun_curve = 0.08
	sky.sky_material = sm
	sky.radiance_size = Sky.RADIANCE_SIZE_256
	sky.process_mode = Sky.PROCESS_MODE_QUALITY
	env.background_mode = Environment.BG_SKY
	env.sky = sky
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.ambient_light_energy = 1.0
	env.ambient_light_sky_contribution = 1.0
	env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	env.tonemap_mode = Environment.TONE_MAPPER_ACES
	env.tonemap_exposure = 1.0
	env.tonemap_white = 6.0
	env.ssao_enabled = true
	env.ssao_radius = 1.6
	env.ssao_intensity = 2.0
	env.ssao_power = 1.6
	env.ssao_detail = 0.6
	env.ssao_horizon = 0.06
	env.glow_enabled = true
	env.glow_intensity = 0.42
	env.glow_strength = 1.0
	env.glow_bloom = 0.04
	env.glow_hdr_threshold = 1.05
	env.glow_blend_mode = Environment.GLOW_BLEND_MODE_SCREEN
	env.fog_enabled = true
	env.fog_light_color = Color(0.62, 0.72, 0.85)
	env.fog_light_energy = 0.9
	env.fog_density = 0.0007
	env.fog_sky_affect = 0.0
	env.fog_aerial_perspective = 0.55
	env.adjustment_enabled = true
	env.adjustment_brightness = 1.0
	env.adjustment_contrast = 1.06
	env.adjustment_saturation = 1.06
	we.environment = env
	add_child(we)

	sun = DirectionalLight3D.new()
	sun.name = "Sun"
	sun.rotation_degrees = Vector3(-42.0, -42.0, 0.0)
	sun.light_color = Color(1.0, 0.94, 0.85)
	sun.light_energy = 1.45
	sun.shadow_enabled = true
	sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS
	sun.directional_shadow_max_distance = 260.0
	sun.directional_shadow_split_1 = 0.06
	sun.directional_shadow_split_2 = 0.17
	sun.directional_shadow_split_3 = 0.42
	sun.directional_shadow_blend_splits = true
	sun.shadow_bias = 0.05
	sun.shadow_normal_bias = 1.6
	sun.shadow_blur = 1.2
	sun.light_angular_distance = 0.7
	add_child(sun)

	fill_light = DirectionalLight3D.new()
	fill_light.name = "SkyFill"
	fill_light.rotation_degrees = Vector3(-28.0, 138.0, 0.0)
	fill_light.light_color = Color(0.72, 0.82, 1.0)
	fill_light.light_energy = 0.24
	fill_light.shadow_enabled = false
	add_child(fill_light)


func _setup_track() -> void:
	var track_scene: PackedScene = load("res://assets/models/track.glb")
	var track: Node3D = track_scene.instantiate()
	track.name = "Track"
	add_child(track)
	var meshes := 0
	for mi in track.find_children("*", "MeshInstance3D", true, false):
		meshes += 1
		var mesh: Mesh = mi.mesh
		if mesh == null:
			continue
		for i in range(mesh.get_surface_count()):
			var mat = mesh.surface_get_material(i)
			if mat is StandardMaterial3D:
				var nm: String = mat.resource_name
				if nm == "RubberDecal":
					mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
					mat.cull_mode = BaseMaterial3D.CULL_DISABLED
					mat.shading_mode = BaseMaterial3D.SHADING_MODE_PER_PIXEL
					mat.render_priority = 1
					mat.roughness = 0.9
	print("[main] track loaded: %d mesh instance(s), %d children" % [meshes, track.get_child_count()])


func _setup_trees() -> void:
	trees = TreesScript.new()
	trees.name = "Trees"
	add_child(trees)
	trees.build(0)


func _setup_car() -> void:
	var car_scene: PackedScene = load("res://assets/models/car.glb")
	car = car_scene.instantiate()
	car.name = "Car"
	add_child(car)
	for wname in ["Wheel_FL", "Wheel_FR", "Wheel_RL", "Wheel_RR"]:
		var n := car.find_child(wname, true, false)
		if n != null:
			wheels[wname] = n
	car_body = car.find_child("Body", true, false)
	_tune_car_materials()
	print("[main] car loaded: body=%s wheels=%d" % [str(car_body != null), wheels.size()])


func _tune_car_materials() -> void:
	for mi in car.find_children("*", "MeshInstance3D", true, false):
		var mesh: Mesh = mi.mesh
		if mesh == null:
			continue
		for i in range(mesh.get_surface_count()):
			var src = mesh.surface_get_material(i)
			if not (src is StandardMaterial3D):
				continue
			var mat: StandardMaterial3D = src.duplicate()
			var nm: String = src.resource_name
			match nm:
				"Glass":
					mat.albedo_color = Color(0.035, 0.045, 0.055, 0.72)
					mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
					mat.metallic = 0.45
					mat.roughness = 0.04
					mat.cull_mode = BaseMaterial3D.CULL_DISABLED
					mat.clearcoat_enabled = true
					mat.clearcoat = 1.0
					mat.clearcoat_roughness = 0.03
				"Paint_Yellow":
					mat.albedo_color = Color(0.925, 0.56, 0.015)
					mat.metallic = 0.18
					mat.roughness = 0.3
					mat.clearcoat_enabled = true
					mat.clearcoat = 1.0
					mat.clearcoat_roughness = 0.03
				"Carbon":
					mat.metallic = 0.2
					mat.roughness = 0.3
					mat.clearcoat_enabled = true
					mat.clearcoat = 0.9
					mat.clearcoat_roughness = 0.04
				"Carbon_Matte":
					mat.metallic = 0.15
					mat.clearcoat_enabled = false
				"Rim_Dark":
					mat.albedo_color = Color(0.5, 0.5, 0.52)
					mat.metallic = 1.0
					mat.roughness = 0.27
				"Taillight_Red":
					mat.emission_enabled = true
					mat.emission = Color(1.0, 0.07, 0.035)
					mat.emission_energy_multiplier = 1.2
					tail_mat = mat
				"Headlight_Lens":
					mat.emission_enabled = true
					mat.emission = Color(0.6, 0.76, 1.0)
					mat.emission_energy_multiplier = 0.6
				"DRL_LED":
					mat.emission_enabled = true
					mat.emission = Color(0.85, 0.93, 1.0)
					mat.emission_energy_multiplier = 3.0
			mesh.surface_set_material(i, mat)


func _setup_camera() -> void:
	cam = Camera3D.new()
	cam.name = "ChaseCamera"
	cam.fov = 62.0
	cam.near = 0.15
	cam.far = 1800.0
	cam.current = true
	add_child(cam)


func _setup_native() -> void:
	if ClassDB.class_exists("RaceNative"):
		native = ClassDB.instantiate("RaceNative")
		native_backend = "rust"
	else:
		# Web exports cannot load the desktop gdext dylib: use the GDScript port
		# of the same simulation (scripts/race_native_gd.gd). Desktop keeps Rust.
		print("[main] RaceNative gdext not registered — using GDScript fallback (web build)")
		native = load("res://scripts/race_native_gd.gd").new()
		native_backend = "gdscript"
	native.name = "RaceNative"
	add_child(native)
	native.race_started.connect(_on_race_started)
	native.lap_completed.connect(_on_lap_completed)
	native.race_finished.connect(_on_race_finished)
	native.wall_hit.connect(_on_wall_hit)
	native.off_track_changed.connect(_on_off_track_changed)
	print("[main] native node: ", native.get_helper_version())


func _setup_ui() -> void:
	ui = UiScript.new()
	ui.name = "UI"
	ui.main = self
	add_child(ui)


# --------------------------------------------------------------------------- race flow

func _go_menu_state() -> void:
	state = "menu"
	lights_on = 0
	go_flash = 0.0
	menu_t = 0.0
	_sync_car_visuals(0.0)
	_position_menu_camera()
	if ui != null:
		ui.reset_ui()


func go_menu() -> void:
	native.set_autopilot(false)
	native.reset_race(total_laps)
	native.set_controls_locked(true)
	_go_menu_state()
	print("[main] back to menu")


func quit_game() -> void:
	get_tree().quit()


func start_race(use_autopilot: bool) -> void:
	state = "countdown"
	countdown_t = 0.0
	lights_on = 0
	go_flash = 0.0
	cam_mode = 0
	cam_shake = 0.0
	native.reset_race(total_laps)
	native.set_autopilot(use_autopilot or arg_demo)
	native.set_controls_locked(true)
	if ui != null:
		ui.reset_ui()
	_sync_car_visuals(0.0)
	_snap_chase_camera()
	print("[main] start_race: laps=%d autopilot=%s" % [total_laps, str(use_autopilot or arg_demo)])


func _process(delta: float) -> void:
	if native == null:
		return
	match state:
		"menu":
			menu_t += delta
			_position_menu_camera()
		"countdown":
			countdown_t += delta
			var n_lit := 0
			for i in range(5):
				if countdown_t >= COUNTDOWN_START + i * COUNTDOWN_INTERVAL:
					n_lit = i + 1
			lights_on = n_lit if countdown_t < GO_TIME else 0
			if countdown_t >= GO_TIME:
				state = "racing"
				lights_on = 0
				go_flash = 0.9
				shot_go_pending = true
				native.set_controls_locked(false)
				print("[main] GO")
			_update_chase_camera(delta)
		"racing":
			go_flash = maxf(go_flash - delta, 0.0)
			_update_chase_camera(delta)
		"finished":
			go_flash = 0.0
			finish_t += delta
			_update_orbit_camera(delta)
	_sync_car_visuals(delta)
	_update_car_lights()
	if arg_shots != "":
		_process_shots(delta)


func _physics_process(_delta: float) -> void:
	if native == null:
		return
	if state == "racing" and not bool(native.is_autopilot()):
		var throttle := 0.0
		var brake := 0.0
		var steer := 0.0
		if Input.is_physical_key_pressed(KEY_W) or Input.is_physical_key_pressed(KEY_UP):
			throttle = 1.0
		if Input.is_physical_key_pressed(KEY_S) or Input.is_physical_key_pressed(KEY_DOWN):
			brake = 1.0
		if Input.is_physical_key_pressed(KEY_D) or Input.is_physical_key_pressed(KEY_RIGHT):
			steer += 1.0
		if Input.is_physical_key_pressed(KEY_A) or Input.is_physical_key_pressed(KEY_LEFT):
			steer -= 1.0
		var hb := Input.is_physical_key_pressed(KEY_SPACE)
		native.set_controls(throttle, brake, steer, hb)
	else:
		native.set_controls(0.0, 0.0, 0.0, false)


func _unhandled_input(event: InputEvent) -> void:
	if native == null:
		return
	if event is InputEventKey and event.pressed and not event.echo:
		var k: int = event.physical_keycode
		# UI menus first
		if state == "menu" or state == "finished":
			if ui.handle_key(event):
				get_viewport().set_input_as_handled()
				return
		if state == "racing" or state == "countdown":
			match k:
				KEY_ESCAPE:
					go_menu()
				KEY_C:
					if state == "racing":
						cam_mode = 1 - cam_mode
						if cam_mode == 1:
							_snap_hood_camera()
						else:
							_snap_chase_camera()
				KEY_P:
					var ap: bool = not bool(native.is_autopilot())
					native.set_autopilot(ap)
					if ap:
						native.set_controls(0.0, 0.0, 0.0, false)
					ui.show_banner("AUTOPILOT ON" if ap else "MANUAL CONTROL", Color("f2b100") if ap else Color("f0ece2"), 1.6)
				KEY_R:
					start_race(false)


# --------------------------------------------------------------------------- native signals

func _on_race_started() -> void:
	print("[main] signal race_started")
	ui.show_banner("TIMING STARTED", Color("f0ece2"), 1.6)


func _on_lap_completed(lap: int, lap_time: float, best_lap: float) -> void:
	var is_best: bool = lap_time <= best_lap + 0.0005
	print("[main] signal lap_completed lap=%d time=%.3f best=%.3f" % [lap, lap_time, best_lap])
	var txt := "LAP %d  /  %s" % [lap, ui.fmt_time(lap_time)]
	if is_best:
		txt += "  /  BEST"
	var col := Color("f2b100") if is_best else Color("f0ece2")
	if not bool(native.is_finished()) and int(native.get_lap()) == total_laps:
		ui.show_banner("FINAL LAP  /  " + txt, col, 2.6)
	else:
		ui.show_banner(txt, col, 2.4)


func _on_race_finished(total_time: float, best_lap: float) -> void:
	state = "finished"
	finish_t = 0.0
	go_flash = 0.0
	var cp := _car_pos()
	finish_ang0 = atan2(cam.global_position.z - cp.z, cam.global_position.x - cp.x)
	ui.banner_t = 0.0
	ui.result_index = 0
	ui.result_hover = -1
	print("[main] signal race_finished total=%.3f best=%.3f" % [total_time, best_lap])


func _on_wall_hit(strength: float) -> void:
	cam_shake = maxf(cam_shake, clampf(strength * 0.028, 0.06, 0.45))


func _on_off_track_changed(off: bool) -> void:
	print("[main] off_track=", off)


# --------------------------------------------------------------------------- visuals

func _car_pos() -> Vector3:
	return Vector3(float(native.get_x()), 0.0, float(native.get_z()))


func _sync_car_visuals(delta: float) -> void:
	if car == null or native == null:
		return
	car.position = _car_pos()
	var ry := float(native.get_rotation_y())
	car.rotation = Vector3(0.0, ry, 0.0)
	var v := float(native.get_speed_ms())
	wheel_spin -= v / WHEEL_R * delta
	var steer := float(native.get_steer_angle())
	if wheels.has("Wheel_FL"):
		wheels["Wheel_FL"].rotation = Vector3(wheel_spin, -steer, 0.0)
	if wheels.has("Wheel_FR"):
		wheels["Wheel_FR"].rotation = Vector3(wheel_spin, -steer, 0.0)
	if wheels.has("Wheel_RL"):
		wheels["Wheel_RL"].rotation = Vector3(wheel_spin, 0.0, 0.0)
	if wheels.has("Wheel_RR"):
		wheels["Wheel_RR"].rotation = Vector3(wheel_spin, 0.0, 0.0)


func _update_car_lights() -> void:
	if tail_mat == null:
		return
	var braking: bool = float(native.get_brake_applied()) > 0.1
	var target := 3.4 if braking else 1.2
	if state == "menu" or state == "countdown":
		target = 1.6
	tail_mat.emission_energy_multiplier = lerpf(tail_mat.emission_energy_multiplier, target, 0.35)


# --------------------------------------------------------------------------- cameras

func _snap_chase_camera() -> void:
	var cp := _car_pos()
	var ry := float(native.get_rotation_y())
	var fwd := Vector3(-sin(ry), 0.0, -cos(ry))
	cam.global_position = cp - fwd * 5.75 + Vector3(0.0, 1.95, 0.0)
	cam_look = cp + fwd * 2.2 + Vector3(0.0, 0.92, 0.0)
	cam.look_at(cam_look, Vector3.UP)
	cam.fov = 61.0
	cam.h_offset = 0.0
	cam.v_offset = 0.0


func _snap_hood_camera() -> void:
	var cp := _car_pos()
	var ry := float(native.get_rotation_y())
	var fwd := Vector3(-sin(ry), 0.0, -cos(ry))
	cam.global_position = cp + fwd * 1.74 + Vector3(0.0, 1.0, 0.0)
	cam_look = cp + fwd * 24.0 + Vector3(0.0, 0.82, 0.0)
	cam.look_at(cam_look, Vector3.UP)
	cam.fov = 70.0
	cam.h_offset = 0.0


func _update_chase_camera(delta: float) -> void:
	var cp := _car_pos()
	var ry := float(native.get_rotation_y())
	var fwd := Vector3(-sin(ry), 0.0, -cos(ry))
	var spd := clampf(float(native.get_speed_kmh()) / 190.0, 0.0, 1.0)
	if cam_shake > 0.0:
		cam_shake = maxf(cam_shake - delta * 1.6, 0.0)
	if cam_mode == 1:
		var target := cp + fwd * 1.74 + Vector3(0.0, 1.0, 0.0)
		cam.global_position = cam.global_position.lerp(target, 1.0 - exp(-30.0 * delta))
		var look := cp + fwd * 24.0 + Vector3(0.0, 0.82, 0.0)
		cam_look = cam_look.lerp(look, 1.0 - exp(-18.0 * delta))
		cam.fov = lerpf(cam.fov, 70.0 + 6.0 * spd, 1.0 - exp(-5.0 * delta))
		cam.h_offset = lerpf(cam.h_offset, 0.0, 1.0 - exp(-8.0 * delta))
	else:
		var dist := 5.65 + 1.25 * spd
		var height := 1.86 + 0.26 * spd
		var desired := cp - fwd * dist + Vector3(0.0, height, 0.0)
		if cam_shake > 0.0:
			desired += Vector3(sin(Time.get_ticks_msec() * 0.071), cos(Time.get_ticks_msec() * 0.053), 0.0) * cam_shake * 0.25
		cam.global_position = cam.global_position.lerp(desired, 1.0 - exp(-4.6 * delta))
		var look_target := cp + fwd * (2.2 + 4.8 * spd) + Vector3(0.0, 0.92, 0.0)
		cam_look = cam_look.lerp(look_target, 1.0 - exp(-7.5 * delta))
		cam.fov = lerpf(cam.fov, 61.0 + 9.0 * spd, 1.0 - exp(-4.0 * delta))
		cam.h_offset = lerpf(cam.h_offset, 0.0, 1.0 - exp(-8.0 * delta))
	var up := Vector3.UP
	if cam_mode == 0 and cam_shake > 0.0:
		up = Vector3(sin(Time.get_ticks_msec() * 0.061) * cam_shake * 0.04, 1.0, 0.0).normalized()
	cam.look_at(cam_look, up)


func _position_menu_camera() -> void:
	var cp := _car_pos()
	var ang := -0.62 + 0.30 * sin(menu_t * 0.22)
	var r := 6.5
	cam.global_position = cp + Vector3(cos(ang) * r, 1.38 + 0.10 * sin(menu_t * 0.17), sin(ang) * r)
	cam_look = cp + Vector3(0.0, 0.56, 0.0)
	cam.look_at(cam_look, Vector3.UP)
	cam.fov = 46.0
	cam.h_offset = -2.05


func _update_orbit_camera(_delta: float) -> void:
	var cp := _car_pos()
	var ang := finish_ang0 + 0.16 * finish_t
	var r := 6.3
	cam.global_position = cp + Vector3(cos(ang) * r, 1.42 + 0.08 * sin(finish_t * 0.5), sin(ang) * r)
	cam_look = cam_look.lerp(cp + Vector3(0.0, 0.56, 0.0), 1.0 - exp(-5.0 * _delta))
	cam.look_at(cam_look, Vector3.UP)
	cam.fov = lerpf(cam.fov, 46.0, 1.0 - exp(-3.0 * _delta))
	cam.h_offset = lerpf(cam.h_offset, 2.15, 1.0 - exp(-3.0 * _delta))


# --------------------------------------------------------------------------- automated screenshots

func _capture(shot_name: String) -> void:
	if shot_busy:
		return
	shot_busy = true
	await RenderingServer.frame_post_draw
	var img := get_viewport().get_texture().get_image()
	DirAccess.make_dir_recursive_absolute(arg_shots)
	var path := arg_shots.path_join(shot_name)
	var err := img.save_png(path)
	print("[shots] saved %s (%dx%d) err=%d" % [path, img.get_width(), img.get_height(), err])
	shot_count += 1
	shot_busy = false


func _process_shots(delta: float) -> void:
	shot_t += delta
	if shot_t > 210.0:
		print("[shots] TIMEOUT at stage %d" % shot_stage)
		get_tree().quit(1)
		return
	if shot_busy:
		return
	var s := float(native.get_track_position())
	var lap := int(native.get_lap())
	match shot_stage:
		0:
			if shot_t > 2.4:
				_capture("01_menu.png")
				shot_stage = 1
				shot_t = 0.0
		1:
			if shot_t > 0.45:
				start_race(true)
				shot_stage = 2
				shot_t = 0.0
		2:
			if state == "racing" and shot_go_pending:
				shot_go_pending = false
				_capture("02_race_go.png")
				shot_stage = 3
				shot_t = 0.0
		3:
			if state == "racing" and go_flash <= 0.02 and s > 52.0 and s < 74.0:
				_capture("03_race_straight.png")
				shot_stage = 4
				shot_t = 0.0
		4:
			if state == "racing" and s > 140.0 and s < 156.0:
				_capture("04_race_turn1.png")
				shot_stage = 5
				shot_t = 0.0
		5:
			if state == "racing" and s > 272.0 and s < 292.0:
				_capture("05_race_backstraight.png")
				shot_stage = 6
				shot_t = 0.0
		6:
			if shot_t > 0.55:
				cam_mode = 1
				_snap_hood_camera()
				shot_stage = 7
				shot_t = 0.0
		7:
			if shot_t > 0.55:
				_capture("06_race_hoodcam.png")
				shot_stage = 8
				shot_t = 0.0
		8:
			if shot_t > 0.4:
				cam_mode = 0
				_snap_chase_camera()
				shot_stage = 9
				shot_t = 0.0
		9:
			if state == "racing" and s > 337.0 and s < 352.0:
				_capture("07_race_chicane.png")
				shot_stage = 10
				shot_t = 0.0
		10:
			if state == "racing" and lap == total_laps and s > 566.0 and s < 580.0:
				_capture("08_final_lap.png")
				shot_stage = 11
				shot_t = 0.0
		11:
			if state == "finished" and shot_t > 2.6:
				_capture("09_results.png")
				shot_stage = 12
				shot_t = 0.0
		12:
			if shot_t > 0.8:
				print("[shots] DONE (%d screenshots) total=%.3f best=%.3f wall_hits=%d" % [shot_count, float(native.get_total_time()), float(native.get_best_lap()), int(native.get_wall_hits())])
				shot_stage = 13
				get_tree().quit(0)
