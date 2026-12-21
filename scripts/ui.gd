extends Control
## Racer3D interface: start menu, HUD (timing tower, minimap, instrument cluster),
## start lights and results sheet.  Everything is drawn procedurally in _draw()
## with two local DIN typefaces and a strict palette (carbon / paper / racing
## yellow / signal red).

const INK := Color(0.047, 0.05, 0.056)
const PAPER := Color("f0ece2")
const YELLOW := Color("f2b100")
const RED := Color("e2392a")
const GREY := Color("9c988f")

const MENU_ITEMS := ["START RACE", "HOW TO PLAY", "QUIT"]


## Game version (single source: /VERSION -> project.godot config/version).
static func _ver() -> String:
	return str(ProjectSettings.get_setting("application/config/version", "0.0.0"))
const RESULT_ITEMS := ["RACE AGAIN", "BACK TO MENU", "QUIT"]

var main
var fd: FontFile      # DIN Condensed Bold: display numerals & titles
var fa: FontFile      # DIN Alternate Bold: labels & body
var f_sp: FontVariation
var f_sp_wide: FontVariation
var f_sp_tight: FontVariation

var menu_index := 0
var result_index := 0
var help_open := false
var menu_hover := -1
var result_hover := -1
var menu_rects: Array = []
var result_rects: Array = []

var banner_text := ""
var banner_color := PAPER
var banner_t := 0.0
var banner_dur := 2.2

# minimap projection cache
var map_ready := false
var map_pts := PackedVector2Array()
var map_scale := 1.0
var map_min := Vector2.ZERO
var map_org := Vector2.ZERO
var map_box := Rect2()

var _time := 0.0

# responsive / safe-area state
var _safe := {"l": 0.0, "t": 0.0, "r": 0.0, "b": 0.0}
var _safe_timer := 0.0

# clickable audio / settings widgets (canvas coordinates)
var audio_mute_rect := Rect2()
var audio_bar_rects: Array = []
var gfx_rect := Rect2()
var touch_rect := Rect2()

# virtual touch controls
var _touch_actions := {}      # touch index -> action id
var _mouse_action := ""
var _pad_rects := {}
var _util_rects := {}
var _last_screen_touch_ms := -100000


func _ready() -> void:
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_STOP
	focus_mode = Control.FOCUS_NONE
	_refresh_safe()
	fd = load("res://assets/fonts/DINCondensedBold.ttf")
	fa = load("res://assets/fonts/DINAlternateBold.ttf")
	f_sp = FontVariation.new()
	f_sp.base_font = fa
	f_sp.spacing_glyph = 2
	f_sp_wide = FontVariation.new()
	f_sp_wide.base_font = fa
	f_sp_wide.spacing_glyph = 4
	f_sp_tight = FontVariation.new()
	f_sp_tight.base_font = fa
	f_sp_tight.spacing_glyph = 1


# --------------------------------------------------------------------------- safe area / helpers

func _refresh_safe() -> void:
	_safe = {"l": 0.0, "t": 0.0, "r": 0.0, "b": 0.0}
	var scr := DisplayServer.window_get_size()
	if scr.x <= 0 or scr.y <= 0:
		return
	var sa := DisplayServer.get_display_safe_area()
	if sa.size.x <= 0 or sa.size.y <= 0:
		return
	var l := float(maxi(sa.position.x, 0))
	var t := float(maxi(sa.position.y, 0))
	var r := float(maxi(scr.x - sa.end.x, 0))
	var b := float(maxi(scr.y - sa.end.y, 0))
	if l + r >= scr.x - 8.0 or t + b >= scr.y - 8.0:
		return
	var W := size.x
	var H := size.y
	if W <= 0.0 or H <= 0.0:
		return
	_safe.l = l / scr.x * W
	_safe.t = t / scr.y * H
	_safe.r = r / scr.x * W
	_safe.b = b / scr.y * H


func _safe_l() -> float:
	return float(_safe.l)


func _safe_t() -> float:
	return float(_safe.t)


func _safe_r() -> float:
	return float(_safe.r)


func _safe_b() -> float:
	return float(_safe.b)


func _a(c: Color, alpha: float) -> Color:
	return Color(c.r, c.g, c.b, alpha)


func _s(font: Font, s: String, sz: int) -> float:
	return font.get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, sz).x


func _txt(font: Font, pos: Vector2, s: String, sz: int, col: Color, align: int = HORIZONTAL_ALIGNMENT_LEFT, width: float = -1.0) -> void:
	draw_string(font, pos, s, align, width, sz, col)


func _tracked(pos: Vector2, s: String, sz: int, col: Color, wide: bool = false) -> void:
	draw_string(f_sp_wide if wide else f_sp, pos, s, HORIZONTAL_ALIGNMENT_LEFT, -1, sz, col)


func _tracked_r(right_x: float, y: float, s: String, sz: int, col: Color, wide: bool = false) -> void:
	var f: FontVariation = f_sp_wide if wide else f_sp
	var w: float = f.get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, sz).x
	draw_string(f, Vector2(right_x - w, y), s, HORIZONTAL_ALIGNMENT_LEFT, -1, sz, col)


func _tracked_c(center_x: float, y: float, s: String, sz: int, col: Color, wide: bool = false) -> void:
	var f: FontVariation = f_sp_wide if wide else f_sp
	var w: float = f.get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, sz).x
	draw_string(f, Vector2(center_x - w * 0.5, y), s, HORIZONTAL_ALIGNMENT_LEFT, -1, sz, col)


func _rule(x0: float, y: float, x1: float, alpha: float = 0.2, w: float = 1.0) -> void:
	draw_line(Vector2(x0, y), Vector2(x1, y), _a(PAPER, alpha), w)


static func fmt_time(t: float) -> String:
	if t <= 0.0:
		return "-:--.---"
	var m := int(t / 60.0)
	var s := t - m * 60.0
	return "%d:%06.3f" % [m, s]


func show_banner(text: String, col: Color = PAPER, dur: float = 2.2) -> void:
	banner_text = text
	banner_color = col
	banner_dur = dur
	banner_t = dur


func reset_ui() -> void:
	banner_t = 0.0
	help_open = false
	result_index = 0
	result_hover = -1
	menu_index = 0


# --------------------------------------------------------------------------- per-frame

func _process(delta: float) -> void:
	_time += delta
	if banner_t > 0.0:
		banner_t = maxf(banner_t - delta, 0.0)
	_safe_timer += delta
	if _safe_timer > 0.25:
		_safe_timer = 0.0
		_refresh_safe()
	if main != null and not _touch_state_active():
		if not _touch_actions.is_empty() or _mouse_action != "":
			_touch_actions.clear()
			_mouse_action = ""
			_apply_touch_state()
	if main != null and main.native != null and not map_ready:
		_build_map(main.native)
	queue_redraw()


func _build_map(n) -> void:
	var pts: PackedVector2Array = n.get_track_points()
	if pts.size() < 3:
		return
	var mn := Vector2(1e9, 1e9)
	var mx := Vector2(-1e9, -1e9)
	for p in pts:
		mn.x = minf(mn.x, p.x)
		mn.y = minf(mn.y, p.y)
		mx.x = maxf(mx.x, p.x)
		mx.y = maxf(mx.y, p.y)
	var box_w := 208.0
	var box_h := 112.0
	var sc := minf(box_w / (mx.x - mn.x), box_h / (mx.y - mn.y))
	map_scale = sc
	map_min = mn
	map_org = Vector2(-(mn.x + mx.x) * 0.5 * sc, -(mn.y + mx.y) * 0.5 * sc)
	map_pts = PackedVector2Array()
	for p in pts:
		map_pts.append(p * sc + map_org)
	map_pts.append(map_pts[0])
	map_ready = true


func _map_pos(x: float, z: float) -> Vector2:
	return Vector2(x, z) * map_scale + map_org


# --------------------------------------------------------------------------- audio / settings widgets

func _audio_widget_width(h: float, big: bool) -> float:
	var bar_w := 9.0 if big else 7.0
	var gap := 4.0 if big else 3.0
	return h + 8.0 + 8.0 * bar_w + 7.0 * gap


func _draw_speaker_icon(c: Vector2, s: float, col: Color, muted: bool) -> void:
	var pts := PackedVector2Array([
		c + Vector2(-s * 0.95, -s * 0.28), c + Vector2(-s * 0.50, -s * 0.28),
		c + Vector2(-s * 0.05, -s * 0.72), c + Vector2(-s * 0.05, s * 0.72),
		c + Vector2(-s * 0.50, s * 0.28), c + Vector2(-s * 0.95, s * 0.28),
	])
	draw_colored_polygon(pts, col)
	if muted:
		draw_line(c + Vector2(s * 0.26, -s * 0.34), c + Vector2(s * 0.86, s * 0.34), col, maxf(2.0, s * 0.15), true)
		draw_line(c + Vector2(s * 0.86, -s * 0.34), c + Vector2(s * 0.26, s * 0.34), col, maxf(2.0, s * 0.15), true)
	else:
		draw_arc(c + Vector2(s * 0.06, 0.0), s * 0.44, -0.75, 0.75, 10, col, maxf(1.5, s * 0.14), true)
		draw_arc(c + Vector2(s * 0.06, 0.0), s * 0.84, -0.62, 0.62, 12, col, maxf(1.5, s * 0.12), true)


func _draw_audio_widget(x: float, y: float, h: float, big: bool) -> float:
	var w := _audio_widget_width(h, big)
	audio_mute_rect = Rect2(x, y, h, h)
	audio_bar_rects.clear()
	var muted: bool = main != null and main.audio != null and bool(main.audio.muted)
	var active: int = int(main.audio.active_segments()) if (main != null and main.audio != null) else 0
	# mute button
	draw_rect(audio_mute_rect, Color(0.035, 0.04, 0.045, 0.80))
	draw_rect(audio_mute_rect, _a(RED if muted else PAPER, 0.95 if muted else 0.28), false, 1.8 if big else 1.5)
	_draw_speaker_icon(audio_mute_rect.get_center(), h * 0.27, RED if muted else (YELLOW if active > 0 else PAPER), muted)
	# volume segments
	var bar_w := 9.0 if big else 7.0
	var gap := 4.0 if big else 3.0
	var bx0 := x + h + 8.0
	var segs := 8
	for i in range(segs):
		var bx := bx0 + i * (bar_w + gap)
		audio_bar_rects.append(Rect2(bx, y, bar_w, h))
		var bh := h * (0.30 + 0.06 * i)
		var r := Rect2(bx, y + (h - bh) * 0.5, bar_w, bh)
		if i < active and not muted:
			draw_rect(r, YELLOW if i < 6 else RED)
		else:
			draw_rect(r, _a(PAPER, 0.18))
	return w


func _draw_text_button(r: Rect2, label: String, active: bool, big: bool) -> void:
	draw_rect(r, Color(0.035, 0.04, 0.045, 0.80))
	draw_rect(r, _a(YELLOW if active else PAPER, 0.85 if active else 0.28), false, 1.8 if big else 1.5)
	var fs := clampi(int(round(r.size.y * 0.36)), 11, 20)
	var tw := _s(fa, label, fs)
	_txt(fa, Vector2(r.position.x + (r.size.x - tw) * 0.5, r.position.y + r.size.y * 0.5 + fs * 0.34), label, fs, YELLOW if active else PAPER)


func _draw_settings_row(x: float, y: float, h: float, right: float, big: bool) -> void:
	_draw_audio_widget(x, y, h, big)
	var gap := 8.0
	var fs := 16 if big else 13
	var gfx_label: String = "GFX  " + String(main.quality_label())
	var touch_label: String = "TOUCH  " + String(main.touch_pref_label())
	var gw := maxf(136.0 if big else 110.0, _s(fa, gfx_label, fs) + 26.0)
	var tw := maxf(136.0 if big else 110.0, _s(fa, touch_label, fs) + 26.0)
	touch_rect = Rect2(right - tw, y, tw, h)
	gfx_rect = Rect2(touch_rect.position.x - gap - gw, y, gw, h)
	_draw_text_button(gfx_rect, gfx_label, main.quality_pref != 0, big)
	_draw_text_button(touch_rect, touch_label, main.touch_pref != "auto", big)


func _handle_audio_click(p: Vector2) -> bool:
	if main == null or main.audio == null:
		return false
	if main.state == "menu" and help_open:
		return false
	if audio_mute_rect.size.x <= 0.0:
		return false
	if audio_mute_rect.has_point(p):
		main.audio.toggle_mute()
		main.audio.play_ui()
		queue_redraw()
		return true
	for i in range(audio_bar_rects.size()):
		if (audio_bar_rects[i] as Rect2).has_point(p):
			main.audio.set_master_volume(float(i + 1) / float(main.audio.VOLUME_SEGMENTS))
			main.audio.play_ui()
			queue_redraw()
			return true
	return false


func _handle_menu_settings_click(p: Vector2) -> bool:
	if main == null or main.state != "menu" or help_open:
		return false
	if gfx_rect.size.x > 0.0 and gfx_rect.has_point(p):
		main.cycle_quality()
		if main.audio != null:
			main.audio.play_ui()
		queue_redraw()
		return true
	if touch_rect.size.x > 0.0 and touch_rect.has_point(p):
		main.cycle_touch_pref()
		if main.audio != null:
			main.audio.play_ui()
		queue_redraw()
		return true
	return false


# --------------------------------------------------------------------------- touch controls

func _touch_ui_visible() -> bool:
	return main != null and main.touch_active and (main.state == "countdown" or main.state == "racing")


func _touch_state_active() -> bool:
	return main != null and (main.state == "countdown" or main.state == "racing")


func reset_touch() -> void:
	_touch_actions.clear()
	_mouse_action = ""
	_apply_touch_state()


func _touch_layout() -> Dictionary:
	var W := size.x
	var H := size.y
	var sl := _safe_l()
	var sr := _safe_r()
	var sb := _safe_b()
	var m := 14.0
	var gap := 10.0
	var base_y := H - sb - 12.0
	var sw := 96.0
	var sh := 96.0
	var left_r := Rect2(m + sl, base_y - sh - 12.0, sw, sh)
	var right_r := Rect2(left_r.end.x + gap, base_y - sh - 12.0, sw, sh)
	var gas_w := 116.0
	var gas_h := 132.0
	var gas_r := Rect2(W - sr - m - gas_w, base_y - gas_h, gas_w, gas_h)
	var brake_w := 88.0
	var brake_h := 92.0
	var brake_r := Rect2(gas_r.position.x - gap - brake_w, base_y - brake_h, brake_w, brake_h)
	var hb_w := 88.0
	var hb_h := 64.0
	var hb_r := Rect2(brake_r.position.x, brake_r.position.y - gap - hb_h, hb_w, hb_h)
	var uw := 80.0
	var uh := 58.0
	var ug := 8.0
	var total := uw * 3.0 + ug * 2.0
	var ux := W * 0.5 - total * 0.5
	var min_x := right_r.end.x + 8.0
	var max_x := brake_r.position.x - 8.0 - total
	if min_x <= max_x:
		ux = clampf(ux, min_x, max_x)
	var uy := base_y - uh - 10.0
	return {
		"left": left_r, "right": right_r, "gas": gas_r, "brake": brake_r, "hb": hb_r,
		"auto": Rect2(ux, uy, uw, uh),
		"cam": Rect2(ux + uw + ug, uy, uw, uh),
		"menu": Rect2(ux + 2.0 * (uw + ug), uy, uw, uh),
	}


func _sync_touch_rects() -> void:
	var lay := _touch_layout()
	_pad_rects = {"left": lay["left"], "right": lay["right"], "gas": lay["gas"], "brake": lay["brake"], "hb": lay["hb"]}
	_util_rects = {"auto": lay["auto"], "cam": lay["cam"], "menu": lay["menu"]}


func _touch_action_at(pos: Vector2) -> String:
	for k in _pad_rects.keys():
		if (_pad_rects[k] as Rect2).has_point(pos):
			return String(k)
	return ""


func _util_at(pos: Vector2) -> String:
	for k in _util_rects.keys():
		if (_util_rects[k] as Rect2).has_point(pos):
			return String(k)
	return ""


func _action_pressed(action: String) -> bool:
	if _mouse_action == action:
		return true
	for id in _touch_actions.values():
		if String(id) == action:
			return true
	return false


func _apply_touch_state() -> void:
	if main == null:
		return
	var st := 0.0
	var th := 0.0
	var br := 0.0
	var hb := false
	for id in _touch_actions.values():
		match String(id):
			"left": st -= 1.0
			"right": st += 1.0
			"gas": th = 1.0
			"brake": br = 1.0
			"hb": hb = true
	match _mouse_action:
		"left": st -= 1.0
		"right": st += 1.0
		"gas": th = 1.0
		"brake": br = 1.0
		"hb": hb = true
	main.touch_steer = clampf(st, -1.0, 1.0)
	main.touch_throttle = th
	main.touch_brake = br
	main.touch_handbrake = hb


func _do_util(which: String) -> void:
	if main == null:
		return
	match which:
		"auto":
			if main.state == "racing" or main.state == "countdown":
				main.toggle_autopilot()
				queue_redraw()
		"cam":
			if main.state == "racing":
				main.toggle_camera()
				queue_redraw()
		"menu":
			if main.audio != null:
				main.audio.play_ui()
			main.go_menu()
			queue_redraw()


func _input(event: InputEvent) -> void:
	if main == null:
		return
	if event is InputEventScreenTouch:
		_last_screen_touch_ms = Time.get_ticks_msec()
		main.notify_touch_used()
		if not _touch_ui_visible():
			return
		_sync_touch_rects()
		var pos: Vector2 = event.position
		if event.pressed:
			var act := _touch_action_at(pos)
			if act != "":
				_touch_actions[event.index] = act
				_apply_touch_state()
				get_viewport().set_input_as_handled()
				queue_redraw()
			else:
				var u := _util_at(pos)
				if u != "":
					_do_util(u)
					get_viewport().set_input_as_handled()
		else:
			if _touch_actions.has(event.index):
				_touch_actions.erase(event.index)
				_apply_touch_state()
				get_viewport().set_input_as_handled()
				queue_redraw()
	elif event is InputEventScreenDrag:
		if _touch_actions.has(event.index):
			get_viewport().set_input_as_handled()
	elif event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT:
		# Godot synthesizes mouse events with device -1 from screen touches;
		# those are already handled above as multi-touch ScreenTouch events.
		if event.device == -1:
			return
		if Time.get_ticks_msec() - _last_screen_touch_ms < 600:
			return
		if not _touch_ui_visible():
			return
		_sync_touch_rects()
		if event.pressed:
			var act2 := _touch_action_at(event.position)
			if act2 != "":
				_mouse_action = act2
				_apply_touch_state()
				get_viewport().set_input_as_handled()
				queue_redraw()
			else:
				var u2 := _util_at(event.position)
				if u2 != "":
					_do_util(u2)
					get_viewport().set_input_as_handled()
		else:
			if _mouse_action != "":
				_mouse_action = ""
				_apply_touch_state()
				get_viewport().set_input_as_handled()
				queue_redraw()


func _draw_touch_pad_base(r: Rect2, pressed: bool, accent: Color) -> void:
	var bg := Color(0.035, 0.04, 0.045, 0.60)
	if pressed:
		bg = Color(accent.r, accent.g, accent.b, 0.34)
	draw_rect(r, bg)
	draw_rect(r, _a(accent if pressed else PAPER, 0.92 if pressed else 0.36), false, 2.5 if pressed else 2.0)
	# small corner ticks for a cockpit-instrument feel
	var c := _a(accent, 0.85 if pressed else 0.45)
	var t := 10.0
	draw_line(r.position, r.position + Vector2(t, 0), c, 2.0)
	draw_line(r.position, r.position + Vector2(0, t), c, 2.0)
	draw_line(Vector2(r.end.x, r.position.y), Vector2(r.end.x - t, r.position.y), c, 2.0)
	draw_line(Vector2(r.end.x, r.position.y), Vector2(r.end.x, r.position.y + t), c, 2.0)


func _draw_touch_controls() -> void:
	if main == null or not _touch_ui_visible():
		return
	_sync_touch_rects()
	# steering pads (left)
	var l_r: Rect2 = _pad_rects["left"]
	var r_r: Rect2 = _pad_rects["right"]
	_draw_touch_pad_base(l_r, _action_pressed("left"), PAPER)
	_draw_touch_pad_base(r_r, _action_pressed("right"), PAPER)
	var lc := l_r.get_center() + Vector2(0, -6)
	var rc := r_r.get_center() + Vector2(0, -6)
	var lcol := YELLOW if _action_pressed("left") else PAPER
	var rcol := YELLOW if _action_pressed("right") else PAPER
	draw_colored_polygon(PackedVector2Array([lc + Vector2(-20, 0), lc + Vector2(14, -22), lc + Vector2(14, 22)]), lcol)
	draw_colored_polygon(PackedVector2Array([rc + Vector2(20, 0), rc + Vector2(-14, -22), rc + Vector2(-14, 22)]), rcol)
	_tracked_c(l_r.get_center().x, l_r.end.y - 9.0, "STEER", 10, _a(PAPER, 0.70))
	_tracked_c(r_r.get_center().x, r_r.end.y - 9.0, "STEER", 10, _a(PAPER, 0.70))
	# pedals (right)
	var g_r: Rect2 = _pad_rects["gas"]
	var b_r: Rect2 = _pad_rects["brake"]
	var h_r: Rect2 = _pad_rects["hb"]
	_draw_touch_pad_base(g_r, _action_pressed("gas"), YELLOW)
	_draw_touch_pad_base(b_r, _action_pressed("brake"), RED)
	_draw_touch_pad_base(h_r, _action_pressed("hb"), YELLOW)
	var gcol := YELLOW if _action_pressed("gas") else PAPER
	var bcol := RED if _action_pressed("brake") else PAPER
	var hcol := YELLOW if _action_pressed("hb") else PAPER
	_tracked_c(g_r.get_center().x, g_r.get_center().y + 9.0, "GAS", 26, gcol, true)
	_tracked_c(b_r.get_center().x, b_r.get_center().y + 7.0, "BRAKE", 21, bcol)
	_tracked_c(h_r.get_center().x, h_r.get_center().y + 6.0, "DRIFT", 19, hcol)
	# utility buttons
	var a_r: Rect2 = _util_rects["auto"]
	var c_r: Rect2 = _util_rects["cam"]
	var m_r: Rect2 = _util_rects["menu"]
	var auto_on: bool = main.native != null and bool(main.native.is_autopilot())
	_draw_util_button(a_r, "AUTO", auto_on)
	_draw_util_button(c_r, "CAM", false)
	_draw_util_button(m_r, "MENU", false)


func _draw_util_button(r: Rect2, label: String, active: bool) -> void:
	if active:
		draw_rect(r, _a(YELLOW, 0.90))
		draw_rect(r, YELLOW, false, 2.0)
		_tracked_c(r.get_center().x, r.get_center().y + 7.0, label, 18, INK, true)
	else:
		draw_rect(r, Color(0.035, 0.04, 0.045, 0.72))
		draw_rect(r, _a(PAPER, 0.42), false, 2.0)
		_tracked_c(r.get_center().x, r.get_center().y + 7.0, label, 18, PAPER, true)


# --------------------------------------------------------------------------- draw

func _draw() -> void:
	if main == null:
		return
	gfx_rect = Rect2()
	touch_rect = Rect2()
	if not _touch_state_active():
		audio_mute_rect = Rect2()
		audio_bar_rects.clear()
	var st: String = main.state
	if st == "menu":
		_draw_menu()
		if help_open:
			_draw_help()
	elif st == "countdown" or st == "racing":
		_draw_hud_scaled()
		if st == "countdown":
			_draw_lights()
		if main.go_flash > 0.0:
			_draw_go()
		_draw_banner()
		_draw_hud_audio()
		if _touch_ui_visible():
			_draw_touch_controls()
	elif st == "finished":
		_draw_results()


# --------------------------------------------------------------------------- start menu

func _draw_menu() -> void:
	var W := size.x
	var H := size.y
	var narrow := W < 1000.0
	var touch: bool = main.touch_active
	var sl := _safe_l()
	var sr := _safe_r()
	var sb := _safe_b()
	var st := _safe_t()
	var pw := W if narrow else clampf(W * 0.475, 560.0, 700.0)
	# carbon panel with a hairline edge and a yellow spine
	draw_rect(Rect2(0, 0, pw, H), Color(0.045, 0.048, 0.054, 0.94))
	if not narrow:
		draw_rect(Rect2(pw, 0, 1.5, H), _a(PAPER, 0.18))
	draw_rect(Rect2(pw - 5.0, 0, 4.0, H), YELLOW)
	var x := (36.0 if narrow else 56.0) + sl
	var rx := pw - (36.0 if narrow else 56.0) - sr
	var oy := st
	if H > 800.0:
		oy += clampf((H - 720.0) * 0.26, 0.0, 220.0)

	# masthead
	draw_rect(Rect2(x, 50.0 + oy, 10, 10), YELLOW)
	_tracked(Vector2(x + 22, 61 + oy), "ROUND 01 / SPRINT", 14, PAPER, true)
	_tracked_r(rx, 61 + oy, "RACER3D RACEWAY", 14, GREY)
	_rule(x, 84 + oy, rx, 0.2)

	# title block
	_tracked(Vector2(x, 132 + oy), "CIRCUIT 01  /  584.8 M  /  3 LAPS", 14, GREY, true)
	var title := "RACER3D"
	var ts := int(minf(178.0, 100.0 * (rx - x + 6.0) / _s(fd, title, 100)))
	_txt(fd, Vector2(x - 5, 280 + oy), title, ts, PAPER)
	var sub := "GT SPRINT"
	var sub_sz := 46
	_txt(fd, Vector2(x, 334 + oy), sub, sub_sz, YELLOW)
	var sx := x + _s(fd, sub, sub_sz) + 22.0
	if sx + 180.0 < rx:
		draw_rect(Rect2(sx, 306 + oy, 78, 4), YELLOW)
		_tracked(Vector2(sx + 96, 317 + oy), "CAR 07 / RACER3D GT", 13, GREY)

	# menu list (bigger touch targets on touch devices)
	menu_rects.clear()
	var step := 78.0 if touch else 54.0
	var row_h := 70.0 if touch else 48.0
	var my := (420.0 if touch else 438.0) + oy
	var sel_idx := menu_hover if (menu_hover >= 0 and not help_open) else menu_index
	for i in range(MENU_ITEMS.size()):
		var top := my + i * step - (44.0 if touch else 36.0)
		var r := Rect2(x - 16, top, rx - x + 32, row_h)
		menu_rects.append(r)
		var sel := (i == sel_idx) and not help_open
		if sel:
			draw_rect(r, _a(PAPER, 0.055))
			draw_rect(Rect2(x - 16, top + 8, 4, row_h - 16), YELLOW)
		var baseline := top + (47.0 if touch else 36.0)
		_txt(fa, Vector2(x, baseline), "%02d" % (i + 1), 19, YELLOW if sel else GREY)
		_txt(fa, Vector2(x + 54, baseline), MENU_ITEMS[i], 30 if touch else 28, YELLOW if sel else _a(PAPER, 0.84))
		if sel:
			draw_rect(Rect2(rx - 10, baseline - 22, 10, 10), YELLOW)

	# footer: audio + quality/touch controls + build credit
	if touch:
		_rule(x, H - 102.0 - sb, rx, 0.2)
		_draw_settings_row(x, H - 96.0 - sb, 50.0, rx, true)
		var tag_t := "V%s  /  TOUCH CONTROLS ACTIVE" % _ver()
		_tracked(Vector2(x, H - 18.0 - sb), tag_t, 11, GREY)
		_tracked_r(rx, H - 18.0 - sb, "AUTO ON SCREEN  /  T SWITCHES", 11, GREY)
	else:
		_rule(x, H - 124.0 - sb, rx, 0.2)
		_draw_settings_row(x, H - 118.0 - sb, 38.0, rx, false)
		_rule(x, H - 70.0 - sb, rx, 0.12)
		var hint := "W/S THROTTLE-BRAKE   A/D STEER   SPACE DRIFT   C CAM   P AUTO   M MUTE   -/= VOL   G GFX   T TOUCH   ESC MENU"
		var hs := 13
		while hs > 8 and _s(fd, hint, hs) > (rx - x):
			hs -= 1
		_txt(fd, Vector2(x, H - 48.0 - sb), hint, hs, _a(PAPER, 0.76))
		var build_tag := "V%s  /  GODOT 4.8  /  GODOT-RUST GDEXT 0.5.6  /  120 HZ" % _ver()
		if main.native_backend == "gdscript":
			build_tag = "V%s  /  GODOT 4.8 WEB  /  GDSCRIPT FALLBACK  /  120 HZ" % _ver()
		_tracked(Vector2(x, H - 20.0 - sb), build_tag, 11, GREY)
		_tracked_r(rx, H - 20.0 - sb, "ENTER SELECT", 11, GREY)
		if not narrow:
			_tracked_r(W - 36.0 - sr, H - 20.0 - sb, "LIVE GRID  /  RACER3D RACEWAY", 11, _a(PAPER, 0.78))


func _draw_help() -> void:
	var W := size.x
	var H := size.y
	var sl := _safe_l()
	var sr := _safe_r()
	var st := _safe_t()
	var sb := _safe_b()
	draw_rect(Rect2(0, 0, W, H), Color(0.02, 0.022, 0.026, 0.70))
	var sw := W - sl - sr
	var sh := H - st - sb
	var wide := sw >= 900.0
	var hw := minf(sw - 48.0, 900.0) if wide else minf(sw - 28.0, 680.0)
	var hh := minf(sh - 36.0, 600.0) if wide else minf(sh - 24.0, 920.0)
	var hx := sl + (sw - hw) * 0.5
	var hy := st + (sh - hh) * 0.5
	draw_rect(Rect2(hx, hy, hw, hh), Color(0.047, 0.05, 0.056, 0.985))
	draw_rect(Rect2(hx, hy, hw, 4), YELLOW)
	draw_rect(Rect2(hx, hy, hw, hh), _a(PAPER, 0.16), false, 1.0)
	_tracked(Vector2(hx + 40, hy + 40), "RACER3D / DRIVER BRIEFING", 13, GREY, true)
	_txt(fd, Vector2(hx + 38, hy + 100), "HOW TO PLAY", 60, PAPER)
	_rule(hx + 40, hy + 122, hx + hw - 40, 0.2)

	var keys := [
		["W / UP", "THROTTLE"],
		["S / DOWN", "BRAKE / REVERSE"],
		["A  D  /  LEFT  RIGHT", "STEER"],
		["SPACE", "HANDBRAKE (DRIFT)"],
		["C", "CHASE / HOOD CAMERA"],
		["P", "AUTOPILOT ON / OFF"],
		["R", "RESTART RACE"],
		["M  /  -  =", "MUTE / VOLUME"],
		["G  /  T", "GRAPHICS / TOUCH CONTROLS"],
		["F11", "FULLSCREEN"],
		["ESC", "BACK TO MENU"],
	]
	var notes := [
		"3 laps of Racer3D Raceway: 584.8 m, 8 turns.",
		"Five start lights. The clock starts when you",
		"cross the start/finish line. First one across",
		"after 3 laps wins the sprint.",
		"",
		"Kerbs are slower. Grass has almost no grip.",
		"Barriers are solid: contact scrubs speed and",
		"fires a collision signal + sound.",
		"Best lap is kept for the session.",
		"",
		"TOUCH: steer pads bottom-left, GAS / BRAKE /",
		"DRIFT bottom-right, AUTO / CAM / MENU centre.",
		"DRIFT or AUTO are the mobile assists.",
	]
	if main != null and main.native_backend == "gdscript":
		notes.append("Web: physics, timing and telemetry run in a")
		notes.append("GDScript port of the Rust model (120 Hz).")
	else:
		notes.append("Native: vehicle dynamics, timing and telemetry")
		notes.append("run in Rust via godot-rust gdextension.")

	if wide:
		var lx := hx + 44.0
		var ly := hy + 168.0
		_tracked(Vector2(lx, ly - 28), "CONTROLS", 13, YELLOW, true)
		var row_h := 29.0
		for i in range(keys.size()):
			var y := ly + i * row_h
			_txt(fa, Vector2(lx, y), keys[i][0], 17, YELLOW)
			_txt(fa, Vector2(lx + 222.0, y), keys[i][1], 17, _a(PAPER, 0.86))
			if i < keys.size() - 1:
				_rule(lx, y + 9, lx + 380, 0.08)
		var rx := hx + 460.0
		var ry := hy + 168.0
		_tracked(Vector2(rx, ry - 28), "THE RACE & AUDIO", 13, YELLOW, true)
		for i in range(notes.size()):
			_txt(fa, Vector2(rx, ry + i * 21.0), notes[i], 15, _a(PAPER, 0.86))
	else:
		var cx := hx + 30.0
		var cy := hy + 146.0
		_tracked(Vector2(cx, cy), "CONTROLS", 13, YELLOW, true)
		cy += 24.0
		var total_lines := keys.size() + notes.size() + 3
		var row_h := clampf((hh - 200.0) / float(total_lines), 15.0, 31.0)
		var fs := int(clampf(row_h * 0.62, 11.0, 19.0))
		var key_col := clampf(hw * 0.42, 150.0, 260.0)
		for i in range(keys.size()):
			_txt(fa, Vector2(cx, cy + i * row_h), keys[i][0], fs + 1, YELLOW)
			_txt(fa, Vector2(cx + key_col, cy + i * row_h), keys[i][1], fs + 1, _a(PAPER, 0.86))
			if i < keys.size() - 1:
				_rule(cx, cy + i * row_h + row_h * 0.32, hx + hw - 30, 0.08)
		cy += keys.size() * row_h + row_h * 0.8
		_tracked(Vector2(cx, cy), "THE RACE & AUDIO", 13, YELLOW, true)
		cy += row_h * 1.0
		for i in range(notes.size()):
			if notes[i] == "":
				continue
			_txt(fa, Vector2(cx, cy + i * row_h * 1.06), notes[i], fs, _a(PAPER, 0.86))

	_rule(hx + 40, hy + hh - 48, hx + hw - 40, 0.2)
	_tracked(Vector2(hx + 40, hy + hh - 22), "ENTER / ESC  CLOSE", 12, YELLOW, true)
	_tracked_r(hx + hw - 40, hy + hh - 22, "WHEELBASE 2.66 M  /  MASS 1250 KG", 11, GREY)


# --------------------------------------------------------------------------- HUD

func _draw_hud_scaled() -> void:
	var W := size.x
	var H := size.y
	var hs := 1.0
	if W < 1080.0:
		hs = clampf(W / 900.0, 0.62, 0.95)
	draw_set_transform(Vector2.ZERO, 0.0, Vector2(hs, hs))
	_draw_hud(W / hs, H / hs, hs)
	draw_set_transform(Vector2.ZERO, 0.0, Vector2.ONE)


func _draw_hud(W: float, H: float, hs: float) -> void:
	var n = main.native
	var lap := int(n.get_lap())
	var total := int(n.get_total_laps())
	var cur := float(n.get_lap_time())
	var best := float(n.get_best_lap())
	var last := float(n.get_last_lap())
	var sl := _safe_l() / hs
	var st := _safe_t() / hs
	var sr := _safe_r() / hs
	var sb := _safe_b() / hs
	var touch_on: bool = main.touch_active

	# ---- timing block (top left) ----
	var x0 := 62.0 + sl
	var y0 := 62.0 + st
	draw_rect(Rect2(x0 - 22, y0 - 28, 448, 166), Color(0.035, 0.04, 0.045, 0.66))
	draw_rect(Rect2(x0 - 22, y0 - 28, 4, 166), YELLOW)
	_tracked(Vector2(x0 + 6, y0 + 2), "LAP", 12, GREY, true)
	var lap_s := str(maxi(lap, 0))
	_txt(fd, Vector2(x0 + 2, y0 + 72), lap_s, 86, PAPER if lap > 0 else _a(PAPER, 0.4))
	var lw := _s(fd, lap_s, 86)
	_txt(fd, Vector2(x0 + lw + 10, y0 + 70), "/%d" % total, 36, GREY)
	draw_line(Vector2(x0 + 160, y0 - 4), Vector2(x0 + 160, y0 + 74), _a(PAPER, 0.2), 1.0)
	_tracked(Vector2(x0 + 182, y0 + 2), "CURRENT LAP", 12, GREY, true)
	_txt(fd, Vector2(x0 + 182, y0 + 68), fmt_time(cur) if lap > 0 else "-:--.---", 56, PAPER)
	draw_line(Vector2(x0 + 6, y0 + 92), Vector2(x0 + 402, y0 + 92), _a(PAPER, 0.18), 1.0)
	_tracked(Vector2(x0 + 6, y0 + 118), "BEST", 12, GREY, true)
	_txt(fd, Vector2(x0 + 72, y0 + 122), fmt_time(best), 34, YELLOW if best > 0.0 else _a(GREY, 0.65))
	_tracked(Vector2(x0 + 232, y0 + 118), "LAST", 12, GREY, true)
	_txt(fd, Vector2(x0 + 294, y0 + 122), fmt_time(last), 34, PAPER if last > 0.0 else _a(GREY, 0.65))

	# ---- minimap (top right) ----
	var mw := 236.0
	var mh := 178.0
	var mx := W - 44.0 - sr - mw
	var my := 36.0 + st
	draw_rect(Rect2(mx, my, mw, mh), Color(0.035, 0.04, 0.045, 0.66))
	draw_rect(Rect2(mx, my, 46, 3), YELLOW)
	_tracked(Vector2(mx + 14, my + 26), "CIRCUIT 01", 11, GREY)
	_tracked_r(mx + mw - 14, my + 26, "584.8 M", 11, GREY)
	if map_ready:
		var org := Vector2(mx + mw * 0.5, my + 94.0)
		var shifted := PackedVector2Array()
		for p in map_pts:
			shifted.append(p + org)
		draw_polyline(shifted, _a(PAPER, 0.88), 2.4, true)
		var p0 := map_pts[0] + org
		var p1 := map_pts[1] + org
		var d := (p1 - p0).normalized()
		var perp := Vector2(-d.y, d.x)
		draw_line(p0 - perp * 4.5, p0 + perp * 4.5, YELLOW, 3.0)
		var cp := _map_pos(float(n.get_x()), float(n.get_z())) + org
		var ry := float(n.get_rotation_y())
		var fwd := Vector2(-sin(ry), -cos(ry))
		draw_circle(cp, 7.0, INK)
		draw_line(cp, cp + fwd * 14.0, YELLOW, 2.6, true)
		draw_circle(cp, 4.4, YELLOW)
		var p := clampf(float(n.get_progress()), 0.0, 1.0)
		var bx := mx + 14.0
		var bw := mw - 28.0
		draw_line(Vector2(bx, my + mh - 14), Vector2(bx + bw, my + mh - 14), _a(PAPER, 0.16), 2.0)
		draw_line(Vector2(bx, my + mh - 14), Vector2(bx + bw * p, my + mh - 14), YELLOW, 2.0)

	# ---- instrument cluster (bottom right, lifted above touch pedals when needed) ----
	var rx := W - 44.0 - sr
	var lift := (160.0 if touch_on else 0.0) / hs
	var by := H - 34.0 - sb - lift
	var kmh := float(n.get_speed_kmh())
	var rpm := float(n.get_rpm())
	var gear := int(n.get_gear())
	var thr := float(n.get_throttle_applied())
	var brk := float(n.get_brake_applied())

	var segs := 44
	var sw := 7.2
	var gap := 2.8
	var bw2 := segs * sw + (segs - 1) * gap
	var bx2 := rx - bw2
	var bry := by - 152.0
	draw_rect(Rect2(bx2 - 12, bry - 34, bw2 + 24, 96), Color(0.035, 0.04, 0.045, 0.55))
	_tracked(Vector2(bx2, bry - 10), "RPM  x1000", 11, GREY)
	var frac := clampf((rpm - 900.0) / (8200.0 - 900.0), 0.0, 1.0)
	var lit := int(round(frac * segs))
	for i in range(segs):
		var c := Color(1, 1, 1, 0.10)
		if i < lit:
			c = PAPER if i < 30 else (YELLOW if i < 38 else RED)
		draw_rect(Rect2(bx2 + i * (sw + gap), bry, sw, 13), c)
	for k in range(8):
		var tx := bx2 + bw2 * (k + 1) / 8.0
		_txt(fa, Vector2(tx - 12, bry + 32), str(k + 1), 13, _a(PAPER, 0.55), HORIZONTAL_ALIGNMENT_CENTER, 24)

	_tracked(Vector2(rx - 500, by - 118), "GEAR", 12, GREY, true)
	_txt(fd, Vector2(rx - 502, by - 14), str(gear) if gear > 0 else "N", 104, YELLOW)
	var spd_s := str(int(round(kmh)))
	_txt(fd, Vector2(rx - 130 - 320, by - 4), spd_s, 138, PAPER, HORIZONTAL_ALIGNMENT_RIGHT, 320)
	_txt(fa, Vector2(rx - 110, by - 10), "KM/H", 24, GREY)
	var py := by - 2.0
	draw_line(Vector2(rx - 500, py), Vector2(rx - 392, py), _a(PAPER, 0.16), 3.0)
	draw_line(Vector2(rx - 500, py), Vector2(rx - 500 + 108.0 * thr, py), YELLOW, 3.0)
	draw_line(Vector2(rx - 380, py), Vector2(rx - 272, py), _a(PAPER, 0.16), 3.0)
	draw_line(Vector2(rx - 380, py), Vector2(rx - 380 + 108.0 * brk, py), RED, 3.0)
	_tracked(Vector2(rx - 500, py - 12), "THR", 10, GREY)
	_tracked(Vector2(rx - 380, py - 12), "BRK", 10, GREY)

	if bool(n.is_off_track()):
		draw_rect(Rect2(W * 0.5 - 92, 92 + st, 184, 34), RED)
		_tracked_c(W * 0.5, 115 + st, "OFF TRACK", 15, PAPER, true)

	# bottom-left status (desktop + landscape touch; hidden on narrow/portrait where it would be tiny)
	if hs >= 0.85:
		var tag_y2 := H - (44.0 if not touch_on else 140.0) / hs - sb
		var tag_y1 := tag_y2 - 22.0
		var phys_tag := "NATIVE PHYSICS  /  GODOT-RUST GDEXT 0.5.6  /  120 HZ"
		if main.native_backend == "gdscript":
			phys_tag = "GDSCRIPT WEB PHYSICS  /  120 HZ FIXED STEP"
		var tag := "AUTOPILOT ON  /  P TO TAKE OVER" if bool(n.is_autopilot()) else phys_tag
		var lx0 := 44.0 + sl
		_tracked(Vector2(lx0, tag_y2), tag, 11, YELLOW if bool(n.is_autopilot()) else GREY)
		var cam_tag := "CAM: HOOD" if main.cam_mode == 1 else "CAM: CHASE"
		_tracked(Vector2(lx0, tag_y1), cam_tag + "  /  C TO SWITCH     ESC MENU", 11, _a(GREY, 0.9))


func _draw_hud_audio() -> void:
	if main == null or main.audio == null:
		return
	var W := size.x
	var hs := 1.0
	if W < 1080.0:
		hs = clampf(W / 900.0, 0.62, 0.95)
	var big: bool = main.touch_active
	var h := 48.0 if big else 36.0
	var w := _audio_widget_width(h, big)
	var margin_r := 14.0 if big else 44.0
	var x := W - _safe_r() - margin_r - w
	var y := _safe_t() + 214.0 * hs + (12.0 if big else 8.0)
	_draw_audio_widget(x, y, h, big)


func _draw_lights() -> void:
	var W := size.x
	var pw := 420.0
	var ph := 124.0
	var px := W * 0.5 - pw * 0.5
	var py := 84.0 + _safe_t()
	draw_rect(Rect2(px, py, pw, ph), Color(0.035, 0.038, 0.043, 0.90))
	draw_rect(Rect2(px, py, pw, 3), _a(PAPER, 0.25))
	for i in range(5):
		var cw := 50.0
		var ch := 86.0
		var gapx := 22.0
		var cx := W * 0.5 - (5 * cw + 4 * gapx) * 0.5 + i * (cw + gapx)
		var cy := py + 19.0
		draw_rect(Rect2(cx, cy, cw, ch), Color(0.018, 0.02, 0.023))
		draw_rect(Rect2(cx, cy, cw, ch), _a(PAPER, 0.22), false, 1.5)
		var on: bool = i < main.lights_on
		for k in range(2):
			var cc := Vector2(cx + cw * 0.5, cy + 24.0 + k * 38.0)
			if on:
				draw_circle(cc, 17.5, Color(1.0, 0.12, 0.06, 0.28))
				draw_circle(cc, 11.5, Color(1.0, 0.15, 0.07))
				draw_circle(cc + Vector2(-3, -3), 3.6, Color(1.0, 0.58, 0.42, 0.8))
			else:
				draw_circle(cc, 11.5, Color(0.115, 0.04, 0.036))
	_tracked(Vector2(px, py + ph + 24), "RACER3D RACEWAY", 11, GREY)
	_tracked_r(px + pw, py + ph + 24, "START SEQUENCE  /  3 LAPS", 11, GREY)


func _draw_go() -> void:
	var W := size.x
	var a := clampf(main.go_flash, 0.0, 1.0)
	var col := _a(YELLOW, clampf(a * 1.8, 0.0, 1.0))
	var tw := _s(fd, "GO", 170)
	var gy := minf(240.0 + _safe_t(), size.y * 0.36)
	_txt(fd, Vector2(W * 0.5 - tw * 0.5, gy), "GO", 170, col)
	draw_rect(Rect2(W * 0.5 - tw * 0.5, gy + 16, tw, 5), col)


func _draw_banner() -> void:
	if banner_t <= 0.0 or banner_text == "":
		return
	var W := size.x
	var a := clampf(banner_t / 0.25, 0.0, 1.0)
	var tw := _s(fd, banner_text, 30)
	var bw := maxf(tw + 76.0, 320.0)
	bw = minf(bw, W - 24.0 - _safe_l() - _safe_r())
	var x := W * 0.5 - bw * 0.5
	var y := 24.0 + _safe_t()
	draw_rect(Rect2(x, y, bw, 50), Color(0.04, 0.045, 0.05, 0.86 * a))
	draw_rect(Rect2(x, y + 50, bw, 2), _a(banner_color, a))
	var fs := 30
	if _s(fd, banner_text, fs) > bw - 20.0:
		fs = int(fs * (bw - 20.0) / maxf(_s(fd, banner_text, 30), 1.0))
	_txt(fd, Vector2(x, y + 37), banner_text, fs, _a(banner_color if banner_color == YELLOW else PAPER, a), HORIZONTAL_ALIGNMENT_CENTER, bw)


# --------------------------------------------------------------------------- results

func _draw_results() -> void:
	if size.x < 1000.0:
		_draw_results_narrow()
		return
	var W := size.x
	var H := size.y
	var sl := _safe_l()
	var sr := _safe_r()
	var sb := _safe_b()
	var n = main.native
	var rw := clampf(W * 0.41, 490.0, 560.0)
	var x0 := W - rw
	draw_rect(Rect2(x0, 0, rw, H), Color(0.04, 0.043, 0.048, 0.94))
	draw_rect(Rect2(x0, 0, 4, H), YELLOW)
	draw_rect(Rect2(x0, 0, 1.5, H), _a(PAPER, 0.18))
	var x := x0 + 52.0
	var rx := W - 52.0 - sr
	var touch: bool = main.touch_active

	# masthead
	draw_rect(Rect2(x, 44, 10, 10), YELLOW)
	_tracked(Vector2(x + 22, 55), "ROUND 01 / SPRINT", 13, PAPER, true)
	_tracked_r(rx, 55, "CHEQUERED FLAG  /  V%s" % _ver(), 13, GREY)
	_rule(x, 76, rx, 0.2)

	# title
	var ts := int(minf(72.0, 100.0 * (rx - x + 4.0) / _s(fd, "RACE COMPLETE", 100)))
	_txt(fd, Vector2(x - 3, 152), "RACE COMPLETE", ts, PAPER)

	# total time
	_tracked(Vector2(x, 190), "TOTAL TIME  /  3 LAPS", 12, GREY, true)
	var total := float(n.get_total_time())
	_txt(fd, Vector2(x - 2, 268), fmt_time(total), 86, YELLOW)

	# stats row
	var by := 312.0
	_tracked(Vector2(x, by), "BEST LAP", 11, GREY, true)
	_txt(fd, Vector2(x, by + 42), fmt_time(float(n.get_best_lap())), 40, PAPER)
	_tracked(Vector2(x + 214, by), "LAPS", 11, GREY, true)
	_txt(fd, Vector2(x + 214, by + 42), str(int(n.get_lap())), 40, PAPER)
	_tracked(Vector2(x + 304, by), "CONTACT", 11, GREY, true)
	_txt(fd, Vector2(x + 304, by + 42), str(int(n.get_wall_hits())), 40, PAPER if int(n.get_wall_hits()) == 0 else RED)
	_rule(x, 374, rx, 0.2)

	# lap table
	_tracked(Vector2(x, 400), "LAP TIMES", 11, GREY, true)
	_tracked_r(rx, 400, "BEST", 11, YELLOW)
	var times: PackedFloat64Array = n.get_lap_times()
	var best := float(n.get_best_lap())
	for i in range(times.size()):
		var y := 436.0 + i * 38.0
		var is_best := absf(times[i] - best) < 0.0005
		if is_best:
			draw_rect(Rect2(x - 16, y - 20, 3, 26), YELLOW)
		_txt(fa, Vector2(x, y), "LAP %02d" % (i + 1), 19, YELLOW if is_best else GREY)
		_txt(fd, Vector2(rx - 150, y + 2), fmt_time(times[i]), 32, YELLOW if is_best else PAPER, HORIZONTAL_ALIGNMENT_RIGHT, 150)
		if is_best:
			_tracked_r(rx, y - 2, "BEST", 10, YELLOW)

	# actions (compact horizontal bar for touch, original vertical list otherwise)
	result_rects.clear()
	var sel_idx := result_hover if result_hover >= 0 else result_index
	if touch:
		var gap := 10.0
		var row_h := 72.0
		var row_y := H - 16.0 - sb - row_h
		var bw := (rx - x - gap * 2.0) / 3.0
		for i in range(RESULT_ITEMS.size()):
			var r := Rect2(x + i * (bw + gap), row_y, bw, row_h)
			result_rects.append(r)
			var sel := i == sel_idx
			draw_rect(r, _a(PAPER, 0.10 if sel else 0.045))
			draw_rect(r, _a(YELLOW if sel else PAPER, 0.95 if sel else 0.22), false, 2.0 if sel else 1.5)
			var lbl: String = RESULT_ITEMS[i]
			var fs := 23
			var tw := _s(fd, lbl, fs)
			if tw > bw - 12.0:
				fs = int(fs * (bw - 12.0) / tw)
				tw = _s(fd, lbl, fs)
			_txt(fd, Vector2(r.position.x + (bw - tw) * 0.5, row_y + row_h * 0.5 + fs * 0.32), lbl, fs, YELLOW if sel else PAPER)
		_tracked(Vector2(x, row_y - 12.0), "R  RACE AGAIN     ESC  MENU     Q  QUIT", 11, GREY)
	else:
		var ry := H - 148.0 - sb
		for i in range(RESULT_ITEMS.size()):
			var r := Rect2(x - 16, ry - 30 + i * 42.0, rx - x + 32, 38)
			result_rects.append(r)
			var sel := i == sel_idx
			if sel:
				draw_rect(r, _a(PAPER, 0.055))
				draw_rect(Rect2(x - 16, ry - 25 + i * 42.0, 4, 28), YELLOW)
			_txt(fa, Vector2(x, ry + i * 42.0), "0%d" % (i + 1), 16, YELLOW if sel else GREY)
			_txt(fa, Vector2(x + 40, ry + i * 42.0), RESULT_ITEMS[i], 24, YELLOW if sel else _a(PAPER, 0.84))
			if sel:
				draw_rect(Rect2(rx - 10, ry - 19 + i * 42.0, 8, 8), YELLOW)
		_tracked(Vector2(x, H - 22.0 - sb), "R  RACE AGAIN     ESC  MENU     Q  QUIT", 11, GREY)

	# audio controls over the scene (bottom-left)
	var ah := 48.0 if touch else 36.0
	_draw_audio_widget(44.0 + sl, H - sb - (76.0 if touch else 54.0), ah, touch)
	if not touch:
		_tracked(Vector2(44.0 + sl, H - sb - 74.0), "M  MUTE     - / =  VOLUME", 10, _a(GREY, 0.9))


func _draw_results_narrow() -> void:
	var W := size.x
	var H := size.y
	var sl := _safe_l()
	var sr := _safe_r()
	var st := _safe_t()
	var sb := _safe_b()
	var n = main.native
	var touch: bool = main.touch_active
	draw_rect(Rect2(0, 0, W, H), Color(0.04, 0.043, 0.048, 0.965))
	draw_rect(Rect2(0, 0, W, 4), YELLOW)
	var x := 36.0 + sl
	var rx := W - 36.0 - sr

	draw_rect(Rect2(x, 36 + st, 10, 10), YELLOW)
	_tracked(Vector2(x + 22, 47 + st), "ROUND 01 / SPRINT", 13, PAPER, true)
	_tracked_r(rx, 47 + st, "CHEQUERED FLAG  /  V%s" % _ver(), 13, GREY)
	_rule(x, 68 + st, rx, 0.2)

	var ts := int(minf(74.0, 100.0 * (rx - x + 4.0) / _s(fd, "RACE COMPLETE", 100)))
	_txt(fd, Vector2(x - 2, 148 + st), "RACE COMPLETE", ts, PAPER)

	_tracked(Vector2(x, 188 + st), "TOTAL TIME  /  3 LAPS", 12, GREY, true)
	var total := float(n.get_total_time())
	_txt(fd, Vector2(x - 2, 272 + st), fmt_time(total), 92, YELLOW)

	var by := 330 + st
	_tracked(Vector2(x, by), "BEST LAP", 11, GREY, true)
	_txt(fd, Vector2(x, by + 48), fmt_time(float(n.get_best_lap())), 44, PAPER)
	_tracked(Vector2(x + 262, by), "LAPS", 11, GREY, true)
	_txt(fd, Vector2(x + 262, by + 48), str(int(n.get_lap())), 44, PAPER)
	_tracked(Vector2(x + 356, by), "CONTACT", 11, GREY, true)
	_txt(fd, Vector2(x + 356, by + 48), str(int(n.get_wall_hits())), 44, PAPER if int(n.get_wall_hits()) == 0 else RED)
	_rule(x, 402 + st, rx, 0.2)

	_tracked(Vector2(x, 432 + st), "LAP TIMES", 11, GREY, true)
	_tracked_r(rx, 432 + st, "BEST", 11, YELLOW)
	var times: PackedFloat64Array = n.get_lap_times()
	var best := float(n.get_best_lap())
	for i in range(times.size()):
		var y := 480 + st + i * 48.0
		var is_best := absf(times[i] - best) < 0.0005
		if is_best:
			draw_rect(Rect2(x - 14, y - 24, 4, 32), YELLOW)
		_txt(fa, Vector2(x, y), "LAP %02d" % (i + 1), 22, YELLOW if is_best else GREY)
		_txt(fd, Vector2(rx - 180, y + 2), fmt_time(times[i]), 40, YELLOW if is_best else PAPER, HORIZONTAL_ALIGNMENT_RIGHT, 180)
		if is_best:
			_tracked_r(rx, y - 2, "BEST", 11, YELLOW)

	# actions anchored at the bottom with generous touch rows
	result_rects.clear()
	var sel_idx := result_hover if result_hover >= 0 else result_index
	var row_h := 78.0 if touch else 56.0
	var gap_a := 12.0 if touch else 10.0
	var total_actions := RESULT_ITEMS.size() * row_h + (RESULT_ITEMS.size() - 1) * gap_a
	var ay := H - sb - 38.0 - total_actions
	var table_end := 480.0 + st + 3.0 * 48.0 + 16.0
	ay = maxf(ay, table_end + 96.0)
	for i in range(RESULT_ITEMS.size()):
		var r := Rect2(x - 12, ay + i * (row_h + gap_a), rx - x + 28, row_h)
		result_rects.append(r)
		var sel := i == sel_idx
		draw_rect(r, _a(PAPER, 0.10 if sel else 0.045))
		draw_rect(r, _a(YELLOW if sel else PAPER, 0.95 if sel else 0.22), false, 2.0 if sel else 1.5)
		if sel:
			draw_rect(Rect2(r.position.x, r.position.y + 10, 4, row_h - 20), YELLOW)
		var base := r.position.y + row_h * 0.5 + 9.0
		_txt(fa, Vector2(x + 4, base), "0%d" % (i + 1), 17, YELLOW if sel else GREY)
		_txt(fa, Vector2(x + 50, base), RESULT_ITEMS[i], 27, YELLOW if sel else _a(PAPER, 0.88))

	var ah := 48.0 if touch else 36.0
	var aw_y := ay - 18.0 - ah
	_draw_audio_widget(x, aw_y, ah, touch)
	_tracked_r(rx, aw_y + ah * 0.5 + 4.0, "R RACE AGAIN   ESC MENU   Q QUIT", 11, _a(GREY, 0.9))


# --------------------------------------------------------------------------- input (mouse + menu keys)

func _menu_hit(p: Vector2) -> int:
	for i in range(menu_rects.size()):
		if menu_rects[i].has_point(p):
			return i
	return -1


func _result_hit(p: Vector2) -> int:
	for i in range(result_rects.size()):
		if result_rects[i].has_point(p):
			return i
	return -1


func _gui_input(event: InputEvent) -> void:
	if main == null:
		return
	if event is InputEventMouseMotion:
		if main.state == "menu" and not help_open:
			var h := _menu_hit(event.position)
			if h != menu_hover:
				menu_hover = h
		elif main.state == "finished":
			var h2 := _result_hit(event.position)
			if h2 != result_hover:
				result_hover = h2
	elif event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
		if _handle_audio_click(event.position):
			return
		if main.state == "menu":
			if help_open:
				help_open = false
				if main.audio != null:
					main.audio.play_ui()
				queue_redraw()
				return
			if _handle_menu_settings_click(event.position):
				return
			var idx := _menu_hit(event.position)
			if idx >= 0:
				_activate_menu(idx)
		elif main.state == "finished":
			var idx2 := _result_hit(event.position)
			if idx2 >= 0:
				_activate_result(idx2)


func _activate_menu(idx: int) -> void:
	match idx:
		0:
			if main.audio != null:
				main.audio.play_confirm()
			main.start_race(false)
		1:
			if main.audio != null:
				main.audio.play_ui()
			help_open = true
		2:
			if main.audio != null:
				main.audio.play_ui()
			main.quit_game()


func _activate_result(idx: int) -> void:
	match idx:
		0:
			if main.audio != null:
				main.audio.play_confirm()
			main.start_race(false)
		1:
			if main.audio != null:
				main.audio.play_ui()
			main.go_menu()
		2:
			if main.audio != null:
				main.audio.play_ui()
			main.quit_game()


## Called from main._unhandled_input for key events. Returns true if consumed.
func handle_key(event: InputEventKey) -> bool:
	var k := event.physical_keycode
	if main.state == "menu":
		if help_open:
			if k == KEY_ESCAPE or k == KEY_ENTER or k == KEY_KP_ENTER or k == KEY_SPACE:
				help_open = false
				if main.audio != null:
					main.audio.play_ui()
				return true
			return false
		match k:
			KEY_UP, KEY_W:
				menu_index = (menu_index + MENU_ITEMS.size() - 1) % MENU_ITEMS.size()
				menu_hover = -1
				if main.audio != null:
					main.audio.play_ui()
				return true
			KEY_DOWN, KEY_S:
				menu_index = (menu_index + 1) % MENU_ITEMS.size()
				menu_hover = -1
				if main.audio != null:
					main.audio.play_ui()
				return true
			KEY_ENTER, KEY_KP_ENTER, KEY_SPACE:
				_activate_menu(menu_index)
				return true
	elif main.state == "finished":
		match k:
			KEY_UP, KEY_W:
				result_index = (result_index + RESULT_ITEMS.size() - 1) % RESULT_ITEMS.size()
				result_hover = -1
				if main.audio != null:
					main.audio.play_ui()
				return true
			KEY_DOWN, KEY_S:
				result_index = (result_index + 1) % RESULT_ITEMS.size()
				result_hover = -1
				if main.audio != null:
					main.audio.play_ui()
				return true
			KEY_ENTER, KEY_KP_ENTER, KEY_SPACE:
				_activate_result(result_index)
				return true
			KEY_R:
				main.start_race(false)
				return true
			KEY_ESCAPE:
				main.go_menu()
				return true
			KEY_Q:
				main.quit_game()
				return true
	return false
