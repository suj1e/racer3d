extends SceneTree
## Headless integration test for mobile / touch support, quality tiers and
## responsive content scaling.
## Run:
##   godot --headless --path . --script scripts/test_mobile.gd
## Force touch + low quality internally so it is self-contained (the user's
## settings file is snapshotted and restored).

const SETTINGS_PATH := "user://racer3d_settings.cfg"

var main
var ui
var fails: Array = []
var had_settings := false
var saved_settings := ""


func _initialize() -> void:
	_run()


func _check(cond: bool, msg: String) -> void:
	if cond:
		print("[test_mobile] ok - ", msg)
	else:
		fails.append(msg)
		print("[test_mobile] FAIL - ", msg)


func _frames(n: int) -> void:
	for i in range(n):
		await process_frame


func _phys(n: int) -> void:
	for i in range(n):
		await physics_frame


func _touch(index: int, pos: Vector2, pressed: bool) -> void:
	var ev := InputEventScreenTouch.new()
	ev.index = index
	# convert logical canvas coords -> headless window coords (stretch transform)
	var wsize := Vector2(root.size)
	if ui != null and ui.size.x > 0.0 and ui.size.y > 0.0:
		ev.position = pos * wsize / ui.size
	else:
		ev.position = pos
	ev.pressed = pressed
	Input.parse_input_event(ev)


func _touch_release(index: int, pos: Vector2) -> void:
	_touch(index, pos, false)


func _mouse_button(pos: Vector2, pressed: bool) -> void:
	var ev := InputEventMouseButton.new()
	ev.device = 0
	ev.button_index = MOUSE_BUTTON_LEFT
	ev.pressed = pressed
	if ui != null and ui.size.x > 0.0 and ui.size.y > 0.0:
		ev.position = pos * Vector2(root.size) / ui.size
	else:
		ev.position = pos
	Input.parse_input_event(ev)


func _run() -> void:
	print("[test_mobile] godot ", Engine.get_version_info()["string"])
	had_settings = FileAccess.file_exists(SETTINGS_PATH)
	if had_settings:
		saved_settings = FileAccess.get_file_as_string(SETTINGS_PATH)

	root.size = Vector2i(1280, 720)
	var scene: Node = load("res://scenes/main.tscn").instantiate()
	# force test preconditions before _ready (CLI / settings may override)
	scene.arg_touch = "on"
	scene.arg_quality = "low"
	root.add_child(scene)
	main = scene
	await _frames(4)
	ui = main.ui
	if ui == null:
		print("[test_mobile] FAIL - main.ui missing")
		quit(1)
		return
	# headless windows default to 64x64: normalise to the 16:9 landscape base canvas
	root.size = Vector2i(1280, 720)
	main._on_viewport_size_changed()
	await _frames(3)
	ui._sync_touch_rects()
	print("[test_mobile] setup root.size=%s ui.size=%s content_scale_size=%s" % [root.size, ui.size, root.content_scale_size])

	# ---------- low quality preset applied on mobile auto target
	_check(main.touch_active and main.touch_pref == "on", "touch controls enabled (pref=on)")
	_check(main.quality_level == 2, "quality level resolved to LOW")
	_check(main.quality_label() == "LOW", "quality label reports LOW for explicit --quality=low")
	var sun: DirectionalLight3D = main.sun
	var env: Environment = main.env
	var vp: Viewport = main.get_viewport()
	_check(not sun.shadow_enabled, "low quality disables sun shadows")
	_check(not env.ssao_enabled and not env.glow_enabled, "low quality disables SSAO + glow")
	_check(vp.msaa_3d == Viewport.MSAA_DISABLED, "low quality disables MSAA")
	_check(absf(vp.scaling_3d_scale - 0.68) < 0.01, "low quality sets 3D resolution scale 0.68")
	var ts: Dictionary = main.trees.stats()
	_check(int(ts["near"]) > 150 and int(ts["far"]) > 100, "forest built (%d near, %d far)" % [ts["near"], ts["far"]])
	var far_visible := false
	for c in main.trees.far_chunks:
		if c.visible:
			far_visible = true
	_check(not far_visible, "low quality hides the far forest layer")
	var near_shadow := false
	for c in main.trees.near_chunks:
		if c.cast_shadow != GeometryInstance3D.SHADOW_CASTING_SETTING_OFF:
			near_shadow = true
	_check(not near_shadow, "low quality disables tree shadow casting")

	# ---------- touch HUD buttons layout sanity (logical canvas units)
	ui._sync_touch_rects()
	var lay: Dictionary = ui._touch_layout()
	var lr: Rect2 = lay["left"]
	var rr: Rect2 = lay["right"]
	var gr: Rect2 = lay["gas"]
	var br: Rect2 = lay["brake"]
	var hr: Rect2 = lay["hb"]
	var ar: Rect2 = lay["auto"]
	var cr: Rect2 = lay["cam"]
	var mr: Rect2 = lay["menu"]
	print("[test_mobile] layout W=%s H=%s left=%s right=%s gas=%s brake=%s hb=%s auto=%s cam=%s menu=%s" % [
		ui.size.x, ui.size.y, lr, rr, gr, br, hr, ar, cr, mr])
	_check(lr.size.x >= 80 and lr.size.y >= 80 and rr.size.x >= 80, "steer pads big enough for touch (>=80px logical)")
	_check(gr.size.x >= 100 and gr.size.y >= 110, "GAS pedal big enough (>=100x110 logical)")
	_check(br.size.x >= 80 and hr.size.x >= 80, "BRAKE / DRIFT pads big enough")
	_check(lr.end.x < gr.position.x and rr.end.x < br.position.x, "left steering clear of right pedals")
	_check(ar.position.x >= rr.end.x and mr.end.x <= br.position.x + 12.0, "utility buttons clear of steering / pedals")
	_check(gr.position.x + gr.size.x <= ui.size.x and ar.position.y + ar.size.y <= ui.size.y, "touch controls inside viewport")

	# ---------- start race, accelerate with injected touch, multi-touch steering
	main.start_race(false)
	await _frames(2)
	main.countdown_t = main.GO_TIME - 0.05
	await create_timer(0.25).timeout
	_check(main.state == "racing", "race state reached")
	_check(main.native.is_controls_locked() == false, "controls unlocked after GO")
	ui._sync_touch_rects()
	lay = ui._touch_layout()
	var gas_c: Vector2 = (lay["gas"] as Rect2).get_center()
	var left_c: Vector2 = (lay["left"] as Rect2).get_center()
	var right_c: Vector2 = (lay["right"] as Rect2).get_center()
	# touch = gas
	_touch(0, gas_c, true)
	await _frames(2)
	_check(absf(main.touch_throttle - 1.0) < 0.01, "touch GAS sets throttle=1")
	await _phys(55)
	var thr_applied := float(main.native.get_throttle_applied())
	var spd_after_gas := float(main.native.get_speed_kmh())
	print("[test_mobile] gas only: throttle_applied=%.2f speed=%.1f km/h touch_axes=(%.2f,%.2f,%.2f,%s)" % [
		thr_applied, spd_after_gas, main.touch_steer, main.touch_throttle, main.touch_brake, str(main.touch_handbrake)])
	_check(thr_applied > 0.5 and spd_after_gas > 8.0, "injected touch throttle drives the car")
	# multi-touch: add left steer while GAS still held
	_touch(1, left_c, true)
	await _frames(2)
	_check(absf(main.touch_steer + 1.0) < 0.01 and absf(main.touch_throttle - 1.0) < 0.01, "multi-touch: GAS + LEFT")
	_touch_release(1, left_c)
	_touch(1, right_c, true)
	await _frames(2)
	_check(absf(main.touch_steer - 1.0) < 0.01, "multi-touch: GAS + RIGHT")
	_touch_release(1, right_c)
	await _frames(2)
	_check(absf(main.touch_steer) < 0.01, "releasing steer resets steering")
	_touch_release(0, gas_c)
	await _frames(2)
	_check(absf(main.touch_throttle) < 0.01, "releasing GAS resets throttle")

	# brake + drift handbrake
	var brake_c: Vector2 = (lay["brake"] as Rect2).get_center()
	var hb_c: Vector2 = (lay["hb"] as Rect2).get_center()
	_touch(2, brake_c, true)
	await _frames(2)
	_check(absf(main.touch_brake - 1.0) < 0.01, "touch BRAKE sets brake=1")
	_touch_release(2, brake_c)
	_touch(3, hb_c, true)
	await _frames(2)
	_check(main.touch_handbrake and main.is_handbrake_active(), "touch DRIFT engages handbrake")
	_touch_release(3, hb_c)
	await _frames(2)
	_check(not main.touch_handbrake and not main.is_handbrake_active(), "releasing DRIFT disengages handbrake")

	# desktop mouse fallback on the touch pads (for testing touch UI with a mouse)
	await create_timer(0.7).timeout
	ui._sync_touch_rects()
	lay = ui._touch_layout()
	gas_c = (lay["gas"] as Rect2).get_center()
	_mouse_button(gas_c, true)
	await _frames(2)
	print("[test_mobile] mouse fallback: throttle=%.2f mouse_action=%s" % [main.touch_throttle, str(ui._mouse_action)])
	_check(absf(main.touch_throttle - 1.0) < 0.01, "desktop mouse press on GAS pad sets throttle=1")
	_mouse_button(gas_c, false)
	await _frames(2)
	_check(absf(main.touch_throttle) < 0.01, "desktop mouse release clears throttle")

	# utility buttons: AUTO, CAM, MENU
	var auto_c: Vector2 = (lay["auto"] as Rect2).get_center()
	_touch(4, auto_c, true)
	_touch_release(4, auto_c)
	await _frames(2)
	_check(bool(main.native.is_autopilot()), "AUTO button enables autopilot")
	_touch(5, auto_c, true)
	_touch_release(5, auto_c)
	await _frames(2)
	_check(not bool(main.native.is_autopilot()), "AUTO button disables autopilot")
	var cam_before: int = main.cam_mode
	var cam_c: Vector2 = (lay["cam"] as Rect2).get_center()
	_touch(6, cam_c, true)
	_touch_release(6, cam_c)
	await _frames(2)
	_check(main.cam_mode != cam_before, "CAM button toggles camera mode (%d -> %d)" % [cam_before, main.cam_mode])
	_check(absf(main.touch_throttle) < 0.01, "touch state not polluted by utility buttons")

	# real screen-touch fallback should unlock auto-detection on non-touch hosts
	main.touch_pref = "auto"
	main.touch_active = false
	main.notify_touch_used()
	_check(main.touch_active, "notify_touch_used enables touch UI in auto mode")

	# MENU button returns to menu and clears touch axes
	main.touch_active = true
	lay = ui._touch_layout()
	var menu_c: Vector2 = (lay["menu"] as Rect2).get_center()
	_touch(7, gas_c, true)  # hold gas before leaving
	_touch(8, menu_c, true)
	_touch_release(8, menu_c)
	_touch_release(7, gas_c)
	await _frames(3)
	_check(main.state == "menu", "MENU touch button returns to the menu")
	_check(absf(main.touch_throttle) < 0.01 and absf(main.touch_steer) < 0.01, "touch axes reset on menu return")

	# ---------- quality tiers cycle and apply
	main.set_quality_pref(0)
	await _frames(2)
	_check(main.quality_level == 0 and sun.shadow_enabled and env.ssao_enabled and env.glow_enabled, "HIGH: shadows/SSAO/glow on")
	_check(vp.msaa_3d == Viewport.MSAA_4X and absf(vp.scaling_3d_scale - 1.0) < 0.01, "HIGH: MSAA 4x, scale 1.0")
	_check(main.quality_label() == "AUTO:HIGH", "AUTO resolves to HIGH on desktop")
	main.set_quality_pref(2)
	await _frames(2)
	_check(main.quality_level == 1 and sun.shadow_enabled and not env.ssao_enabled and env.glow_enabled, "MEDIUM: shadows on, SSAO off, glow on")
	_check(vp.msaa_3d == Viewport.MSAA_2X and absf(vp.scaling_3d_scale - 0.84) < 0.01, "MEDIUM: MSAA 2x, scale 0.84")
	main.set_quality_pref(1)
	await _frames(2)
	_check(main.quality_level == 0, "explicit HIGH preference active")
	main.set_quality_pref(3)
	await _frames(2)
	_check(main.quality_level == 2, "explicit LOW preference active")
	main.cycle_quality()
	_check(main.quality_pref == 0 and main.quality_level == 0, "cycle_quality wraps LOW -> AUTO (HIGH on desktop)")
	main.cycle_quality()
	main.cycle_quality()
	main.cycle_quality()
	_check(main.quality_pref == 3 and main.quality_level == 2, "cycle_quality full loop returns to LOW")

	# ---------- responsive content scale: landscape <-> portrait
	var win: Window = root
	win.size = Vector2i(390, 844)
	await _frames(3)
	main._on_viewport_size_changed()
	await _frames(2)
	print("[test_mobile] portrait: window=%s content_scale_size=%s ui_size=%s" % [win.size, win.content_scale_size, ui.size])
	_check(win.content_scale_size == Vector2i(720, 1280), "portrait window switches base canvas to 720x1280")
	_check(ui.size.y > ui.size.x, "UI viewport becomes tall in portrait (%s)" % ui.size)
	ui._refresh_safe()
	_check(ui._safe_l() >= 0.0 and ui._safe_b() >= 0.0, "safe-area inset query executes without error")
	# touch layout remains in bounds after portrait switch
	ui._sync_touch_rects()
	var play_port: Dictionary = ui._touch_layout()
	var in_bounds := true
	for k in play_port.keys():
		var r: Rect2 = play_port[k]
		if r.position.x < -1.0 or r.position.y < -1.0 or r.end.x > ui.size.x + 1.0 or r.end.y > ui.size.y + 1.0:
			in_bounds = false
			print("[test_mobile] out of bounds in portrait: ", k, " ", r, " ui=", ui.size)
	_check(in_bounds, "touch controls remain inside portrait viewport (%s)" % ui.size)
	win.size = Vector2i(844, 390)
	await _frames(3)
	main._on_viewport_size_changed()
	await _frames(2)
	print("[test_mobile] landscape: window=%s content_scale_size=%s ui_size=%s" % [win.size, win.content_scale_size, ui.size])
	_check(win.content_scale_size == Vector2i(1280, 720), "landscape window restores base canvas to 1280x720")
	_check(ui.size.x > ui.size.y, "UI viewport becomes wide in landscape (%s)" % ui.size)
	ui._sync_touch_rects()
	var play_land: Dictionary = ui._touch_layout()
	var in_bounds_land := true
	for k in play_land.keys():
		var r2: Rect2 = play_land[k]
		if r2.position.x < -1.0 or r2.position.y < -1.0 or r2.end.x > ui.size.x + 1.0 or r2.end.y > ui.size.y + 1.0:
			in_bounds_land = false
	_check(in_bounds_land, "touch controls remain inside landscape viewport (%s)" % ui.size)

	# cleanup
	if had_settings:
		var f := FileAccess.open(SETTINGS_PATH, FileAccess.WRITE)
		if f != null:
			f.store_string(saved_settings)
			f.close()
	else:
		if FileAccess.file_exists(SETTINGS_PATH):
			DirAccess.remove_absolute(ProjectSettings.globalize_path(SETTINGS_PATH))
	main.queue_free()
	await _frames(2)
	var ok := fails.is_empty()
	print("[test_mobile] RESULT ok=%s fails=%d %s" % [str(ok), fails.size(), str(fails)])
	quit(0 if ok else 1)
