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
const AudioScript := preload("res://scripts/audio.gd")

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
var audio: Node

var state := "menu"          # menu | countdown | racing | finished
var total_laps := TOTAL_LAPS
var countdown_t := 0.0
var lights_on := 0
var lights_prev := 0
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

# display / quality / mobile
const SETTINGS_PATH := "user://racer3d_settings.cfg"
const QUALITY_AUTO := 0
const QUALITY_HIGH := 1
const QUALITY_MEDIUM := 2
const QUALITY_LOW := 3
const QUALITY_ACTIVE_NAMES := ["HIGH", "MED", "LOW"]
var quality_pref := QUALITY_AUTO      # auto/high/medium/low preference
var quality_level := 0                # resolved: 0 high, 1 medium, 2 low
var touch_pref := "auto"              # auto | on | off
var touch_active := false
var touch_detected := false
var touch_steer := 0.0
var touch_throttle := 0.0
var touch_brake := 0.0
var touch_handbrake := false
var arg_quality := ""
var arg_touch := ""
var window_fullscreen := false


func _ready() -> void:
	_parse_args()
	_load_display_settings()
	_setup_environment()
	_setup_track()
	_setup_trees()
	_setup_car()
	_setup_camera()
	_setup_native()
	_setup_audio()
	_setup_ui()
	_apply_quality()
	_update_content_scale()
	get_viewport().size_changed.connect(_on_viewport_size_changed)
	total_laps = arg_laps
	_go_menu_state()
	print("[main] Racer3D ready | state=menu | laps=%d | demo=%s | shots=%s | backend=%s | quality=%s | touch=%s" % [
		total_laps, str(arg_demo), arg_shots, native_backend, quality_label(), str(touch_active)])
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
		elif a.begins_with("--quality="):
			arg_quality = a.substr(10).to_lower()
		elif a == "--touch":
			arg_touch = "on"
		elif a == "--no-touch":
			arg_touch = "off"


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
	trees.build(quality_level)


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


# --------------------------------------------------------------------------- display, quality, mobile

func _font_fallback_marker() -> void:
	pass


func _detect_touch() -> bool:
	if OS.has_feature("mobile"):
		return true
	if OS.has_feature("web"):
		# Use primary-pointer + mobile-UA heuristics rather than maxTouchPoints alone:
		# desktop Chrome on touch laptops (and headless Chrome) report touch points
		# even when the primary pointer is a mouse.
		var coarse = JavaScriptBridge.eval("(() => { try { return !!(window.matchMedia && window.matchMedia('(pointer: coarse)').matches); } catch (e) { return false; } })()")
		var mobile_ua = JavaScriptBridge.eval("(() => { try { return /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent || ''); } catch (e) { return false; } })()")
		var max_touch = int(JavaScriptBridge.eval("(() => { try { return navigator.maxTouchPoints || 0; } catch (e) { return 0; } })()"))
		var is_touch: bool = bool(coarse) or (bool(mobile_ua) and max_touch > 0)
		print("[display] web touch probe: pointer_coarse=%s mobile_ua=%s max_touch=%d -> %s" % [str(bool(coarse)), str(bool(mobile_ua)), max_touch, str(is_touch)])
		return is_touch
	if DisplayServer.is_touchscreen_available():
		return true
	return false


func _parse_quality_arg(v: String) -> int:
	match v:
		"auto": return QUALITY_AUTO
		"high": return QUALITY_HIGH
		"medium", "med": return QUALITY_MEDIUM
		"low": return QUALITY_LOW
	return -1


func _load_display_settings() -> void:
	var cfg := ConfigFile.new()
	var err := cfg.load(SETTINGS_PATH)
	if err == OK:
		quality_pref = int(cfg.get_value("display", "quality", QUALITY_AUTO))
		touch_pref = str(cfg.get_value("display", "touch", "auto"))
		print("[display] settings loaded from %s: quality_pref=%d touch_pref=%s" % [SETTINGS_PATH, quality_pref, touch_pref])
	if arg_quality != "":
		var q := _parse_quality_arg(arg_quality)
		if q >= 0:
			quality_pref = q
	elif OS.has_feature("web"):
		# allow URL query overrides for web builds: ?quality=low&touch=on
		var qs := str(JavaScriptBridge.eval("(function(){try{var p=new URLSearchParams(window.location.search);return p.get('quality')||'';}catch(e){return '';}})()")) if OS.has_feature("web") else ""
		if qs != "":
			var q2 := _parse_quality_arg(qs.to_lower())
			if q2 >= 0:
				quality_pref = q2
	if arg_touch != "":
		touch_pref = arg_touch
	elif OS.has_feature("web"):
		var ts := str(JavaScriptBridge.eval("(function(){try{var p=new URLSearchParams(window.location.search);return p.get('touch')||'';}catch(e){return '';}})()"))
		if ts == "on" or ts == "off" or ts == "auto":
			touch_pref = ts
	if touch_pref != "auto" and touch_pref != "on" and touch_pref != "off":
		touch_pref = "auto"
	touch_detected = _detect_touch()
	_refresh_touch_active()
	quality_level = _resolve_quality()
	print("[display] touch_detected=%s touch_pref=%s touch_active=%s quality_pref=%s active=%s" % [
		str(touch_detected), touch_pref, str(touch_active), _pref_name(quality_pref), QUALITY_ACTIVE_NAMES[quality_level]])


func _pref_name(pref: int) -> String:
	return ["AUTO", "HIGH", "MEDIUM", "LOW"][clampi(pref, 0, 3)]


func _resolve_quality() -> int:
	if quality_pref == QUALITY_HIGH:
		return 0
	if quality_pref == QUALITY_MEDIUM:
		return 1
	if quality_pref == QUALITY_LOW:
		return 2
	# auto: phones / touch-capable web -> low; other web (desktop browser) -> medium; native desktop -> high
	if OS.has_feature("mobile") or (OS.has_feature("web") and (touch_detected or touch_active)):
		return 2
	if OS.has_feature("web"):
		return 1
	return 0


func _refresh_touch_active() -> void:
	match touch_pref:
		"on": touch_active = true
		"off": touch_active = false
		_: touch_active = touch_detected


func notify_touch_used() -> void:
	if not touch_detected:
		touch_detected = true
	if touch_pref == "auto" and not touch_active:
		touch_active = true
		print("[display] touch input detected -> touch controls enabled")
		if ui != null:
			ui.queue_redraw()


func _save_display_settings() -> void:
	var cfg := ConfigFile.new()
	cfg.load(SETTINGS_PATH)
	cfg.set_value("display", "quality", quality_pref)
	cfg.set_value("display", "touch", touch_pref)
	var err := cfg.save(SETTINGS_PATH)
	if err != OK:
		push_warning("[display] could not save settings (err %d)" % err)


func quality_label() -> String:
	if quality_pref == QUALITY_AUTO:
		return "AUTO:" + QUALITY_ACTIVE_NAMES[quality_level]
	return QUALITY_ACTIVE_NAMES[quality_pref - 1]


func touch_pref_label() -> String:
	return touch_pref.to_upper()


func cycle_quality() -> void:
	quality_pref = (quality_pref + 1) % 4
	quality_level = _resolve_quality()
	_apply_quality()
	_save_display_settings()
	print("[quality] pref=%s active=%s" % [_pref_name(quality_pref), QUALITY_ACTIVE_NAMES[quality_level]])


func set_quality_pref(pref: int) -> void:
	quality_pref = clampi(pref, 0, 3)
	quality_level = _resolve_quality()
	_apply_quality()
	_save_display_settings()
	print("[quality] pref=%s active=%s" % [_pref_name(quality_pref), QUALITY_ACTIVE_NAMES[quality_level]])


func cycle_touch_pref() -> void:
	match touch_pref:
		"auto": touch_pref = "on"
		"on": touch_pref = "off"
		_: touch_pref = "auto"
	_refresh_touch_active()
	if not touch_active:
		touch_steer = 0.0
		touch_throttle = 0.0
		touch_brake = 0.0
		touch_handbrake = false
		if ui != null:
			ui.reset_touch()
	_save_display_settings()
	print("[display] touch_pref=%s touch_active=%s" % [touch_pref, str(touch_active)])


func _apply_quality() -> void:
	var high := quality_level == 0
	var medium := quality_level == 1
	var low := quality_level >= 2
	if env != null:
		env.ssao_enabled = high
		env.glow_enabled = not low
		env.ssao_radius = 1.6 if high else 1.2
		env.ssao_intensity = 2.0 if high else 1.4
	if sun != null:
		sun.shadow_enabled = not low
		if high:
			sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS
			sun.directional_shadow_max_distance = 260.0
			sun.directional_shadow_split_1 = 0.06
			sun.directional_shadow_split_2 = 0.17
			sun.directional_shadow_split_3 = 0.42
			sun.shadow_blur = 1.2
			sun.light_angular_distance = 0.7
		elif medium:
			sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
			sun.directional_shadow_max_distance = 165.0
			sun.directional_shadow_split_1 = 0.12
			sun.directional_shadow_split_2 = 0.30
			sun.directional_shadow_split_3 = 0.65
			sun.shadow_blur = 1.6
			sun.light_angular_distance = 1.1
		else:
			sun.directional_shadow_max_distance = 100.0
	RenderingServer.directional_shadow_atlas_set_size(4096 if high else (2048 if medium else 1024), true)
	var vp := get_viewport()
	if vp != null:
		vp.msaa_3d = Viewport.MSAA_4X if high else (Viewport.MSAA_2X if medium else Viewport.MSAA_DISABLED)
		vp.scaling_3d_scale = 1.0 if high else (0.84 if medium else 0.68)
		vp.scaling_3d_mode = Viewport.SCALING_3D_MODE_BILINEAR
	if trees != null:
		trees.set_quality(quality_level)
	print("[quality] active=%s shadows=%s atlas=%d msaa=%d 3d_scale=%.2f far_trees=%s" % [
		QUALITY_ACTIVE_NAMES[quality_level], str(sun != null and sun.shadow_enabled),
		4096 if high else (2048 if medium else 1024), vp.msaa_3d if vp != null else -1,
		vp.scaling_3d_scale if vp != null else -1.0, str(not low)])


func _on_viewport_size_changed() -> void:
	_update_content_scale()
	if ui != null:
		ui.queue_redraw()


func _update_content_scale() -> void:
	if not is_inside_tree():
		return
	var win := get_window()
	if win == null:
		return
	var sz := win.size
	if sz.x <= 0 or sz.y <= 0:
		return
	var portrait := sz.y > sz.x
	var target := Vector2i(720, 1280) if portrait else Vector2i(1280, 720)
	if win.content_scale_size != target:
		win.content_scale_size = target
		print("[display] content_scale_size=%s window=%s orientation=%s" % [str(target), str(sz), "portrait" if portrait else "landscape"])


func toggle_touch_ui() -> void:
	cycle_touch_pref()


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


func _setup_audio() -> void:
	audio = AudioScript.new()
	audio.main = self
	audio.name = "Audio"
	add_child(audio)


func _setup_ui() -> void:
	ui = UiScript.new()
	ui.name = "UI"
	ui.main = self
	add_child(ui)


# --------------------------------------------------------------------------- race flow

func _go_menu_state() -> void:
	state = "menu"
	touch_steer = 0.0
	touch_throttle = 0.0
	touch_brake = 0.0
	touch_handbrake = false
	if ui != null:
		ui.reset_touch()
	lights_on = 0
	lights_prev = 0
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
	touch_steer = 0.0
	touch_throttle = 0.0
	touch_brake = 0.0
	touch_handbrake = false
	if ui != null:
		ui.reset_touch()
	countdown_t = 0.0
	lights_on = 0
	lights_prev = 0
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
			if n_lit > lights_prev:
				for i in range(n_lit - lights_prev):
					if audio != null:
						audio.play_beep()
				lights_prev = n_lit
			lights_on = n_lit if countdown_t < GO_TIME else 0
			if countdown_t >= GO_TIME:
				state = "racing"
				lights_on = 0
				go_flash = 0.9
				shot_go_pending = true
				native.set_controls_locked(false)
				if audio != null:
					audio.play_go()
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
		if touch_active:
			throttle = maxf(throttle, touch_throttle)
			brake = maxf(brake, touch_brake)
			if absf(touch_steer) > 0.01:
				steer = clampf(steer + touch_steer, -1.0, 1.0)
			hb = hb or touch_handbrake
		native.set_controls(throttle, brake, steer, hb)
	else:
		native.set_controls(0.0, 0.0, 0.0, false)


func toggle_camera() -> void:
	if state != "racing":
		return
	cam_mode = 1 - cam_mode
	if cam_mode == 1:
		_snap_hood_camera()
	else:
		_snap_chase_camera()
	if audio != null:
		audio.play_ui()
	if ui != null:
		ui.queue_redraw()


func toggle_autopilot() -> void:
	if state != "racing" and state != "countdown":
		return
	var ap: bool = not bool(native.is_autopilot())
	native.set_autopilot(ap)
	if ap:
		native.set_controls(0.0, 0.0, 0.0, false)
	if ui != null:
		ui.show_banner("AUTOPILOT ON" if ap else "MANUAL CONTROL", Color("f2b100") if ap else Color("f0ece2"), 1.6)
	if audio != null:
		audio.play_ui()


func _unhandled_input(event: InputEvent) -> void:
	if native == null:
		return
	if event is InputEventKey and event.pressed and not event.echo:
		var k: int = event.physical_keycode
		if k == KEY_M:
			if audio != null:
				audio.toggle_mute()
				if ui != null:
					ui.show_banner("SOUND MUTED" if audio.muted else "SOUND ON", Color("f2b100") if audio.muted else Color("f0ece2"), 1.4)
				ui.queue_redraw()
			return
		if k == KEY_MINUS or k == KEY_KP_SUBTRACT or k == KEY_EQUAL or k == KEY_KP_ADD:
			if audio != null:
				audio.adjust_master(-1 if (k == KEY_MINUS or k == KEY_KP_SUBTRACT) else 1)
				if ui != null:
					ui.show_banner("VOLUME  %d%%" % int(round(audio.master_volume * 100.0)), Color("f0ece2"), 1.2)
					ui.queue_redraw()
			return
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
	if audio != null:
		audio.play_lap()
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
	touch_steer = 0.0
	touch_throttle = 0.0
	touch_brake = 0.0
	touch_handbrake = false
	if ui != null:
		ui.reset_touch()
	finish_t = 0.0
	go_flash = 0.0
	var cp := _car_pos()
	finish_ang0 = atan2(cam.global_position.z - cp.z, cam.global_position.x - cp.x)
	ui.banner_t = 0.0
	ui.result_index = 0
	ui.result_hover = -1
	print("[main] signal race_finished total=%.3f best=%.3f" % [total_time, best_lap])
	if audio != null:
		audio.play_finish()


func _on_wall_hit(strength: float) -> void:
	cam_shake = maxf(cam_shake, clampf(strength * 0.028, 0.06, 0.45))
	if audio != null:
		audio.play_collision(strength)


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


func is_handbrake_active() -> bool:
	if native == null:
		return false
	return Input.is_physical_key_pressed(KEY_SPACE) or (touch_active and touch_handbrake)


func is_touch_ui_active() -> bool:
	return touch_active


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
