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


func _ready() -> void:
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_STOP
	focus_mode = Control.FOCUS_NONE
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


# --------------------------------------------------------------------------- helpers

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


# --------------------------------------------------------------------------- draw

func _draw() -> void:
	if main == null:
		return
	var st: String = main.state
	if st == "menu":
		_draw_menu()
		if help_open:
			_draw_help()
	elif st == "countdown" or st == "racing":
		_draw_hud()
		if st == "countdown":
			_draw_lights()
		if main.go_flash > 0.0:
			_draw_go()
		_draw_banner()
	elif st == "finished":
		_draw_results()


# --------------------------------------------------------------------------- start menu

func _draw_menu() -> void:
	var W := size.x
	var H := size.y
	var pw := clampf(W * 0.475, 560.0, 700.0)
	# carbon panel with a hairline edge and a yellow spine
	draw_rect(Rect2(0, 0, pw, H), Color(0.045, 0.048, 0.054, 0.94))
	draw_rect(Rect2(pw, 0, 1.5, H), _a(PAPER, 0.18))
	draw_rect(Rect2(pw - 5.0, 0, 4.0, H), YELLOW)
	var x := 56.0
	var rx := pw - 56.0

	# masthead
	draw_rect(Rect2(x, 50, 10, 10), YELLOW)
	_tracked(Vector2(x + 22, 61), "ROUND 01 / SPRINT", 14, PAPER, true)
	_tracked_r(rx, 61, "RACER3D RACEWAY", 14, GREY)
	_rule(x, 84, rx, 0.2)

	# title block
	_tracked(Vector2(x, 132), "CIRCUIT 01  /  584.8 M  /  3 LAPS", 14, GREY, true)
	var title := "RACER3D"
	var ts := int(minf(178.0, 100.0 * (rx - x + 6.0) / _s(fd, title, 100)))
	_txt(fd, Vector2(x - 5, 280), title, ts, PAPER)

	var sub := "GT SPRINT"
	var sub_sz := 46
	_txt(fd, Vector2(x, 334), sub, sub_sz, YELLOW)
	var sx := x + _s(fd, sub, sub_sz) + 22.0
	draw_rect(Rect2(sx, 306, 78, 4), YELLOW)
	_tracked(Vector2(sx + 96, 317), "CAR 07 / RACER3D GT", 13, GREY)

	# menu list
	menu_rects.clear()
	var my := 438.0
	var rh := 54.0
	var sel_idx := menu_hover if (menu_hover >= 0 and not help_open) else menu_index
	for i in range(MENU_ITEMS.size()):
		var r := Rect2(x - 16, my - 36 + i * rh, rx - x + 32, rh - 6)
		menu_rects.append(r)
		var sel := (i == sel_idx) and not help_open
		if sel:
			draw_rect(r, _a(PAPER, 0.055))
			draw_rect(Rect2(x - 16, my - 30 + i * rh, 4, 38), YELLOW)
		_txt(fa, Vector2(x, my + i * rh), "%02d" % (i + 1), 19, YELLOW if sel else GREY)
		_txt(fa, Vector2(x + 54, my + i * rh), MENU_ITEMS[i], 28, YELLOW if sel else _a(PAPER, 0.84))
		if sel:
			draw_rect(Rect2(rx - 10, my - 23 + i * rh, 10, 10), YELLOW)

	# footer: controls & build credit
	_rule(x, H - 122, rx, 0.2)
	_tracked(Vector2(x, H - 94), "W / S  THROTTLE - BRAKE     A / D  STEER     SPACE  HANDBRAKE", 12, _a(PAPER, 0.74))
	_tracked(Vector2(x, H - 70), "C  CAMERA     P  AUTOPILOT     ENTER  SELECT     ESC  BACK", 12, _a(PAPER, 0.74))
	_rule(x, H - 50, rx, 0.12)
	var build_tag := "V%s  /  GODOT 4.8  /  GODOT-RUST GDEXT 0.5.6  /  120 HZ" % _ver()
	if main != null and main.native_backend == "gdscript":
		build_tag = "V%s  /  GODOT 4.8 WEB  /  GDSCRIPT FALLBACK  /  120 HZ" % _ver()
	_tracked(Vector2(x, H - 26), build_tag, 11, GREY)

	# caption on the live scene (right side)
	_tracked_r(W - 36, H - 26, "LIVE GRID  /  RACER3D RACEWAY", 11, _a(PAPER, 0.78))


func _draw_help() -> void:
	var W := size.x
	var H := size.y
	draw_rect(Rect2(0, 0, W, H), Color(0.02, 0.022, 0.026, 0.66))
	var hw := minf(W - 100.0, 900.0)
	var hh := 540.0
	var hx := (W - hw) * 0.5
	var hy := (H - hh) * 0.5
	draw_rect(Rect2(hx, hy, hw, hh), Color(0.047, 0.05, 0.056, 0.985))
	draw_rect(Rect2(hx, hy, hw, 4), YELLOW)
	draw_rect(Rect2(hx, hy, hw, hh), _a(PAPER, 0.16), false, 1.0)
	_tracked(Vector2(hx + 48, hy + 44), "RACER3D / DRIVER BRIEFING", 13, GREY, true)
	_txt(fd, Vector2(hx + 46, hy + 108), "HOW TO PLAY", 62, PAPER)
	_rule(hx + 48, hy + 130, hx + hw - 48, 0.2)

	var lx := hx + 48.0
	var ly := hy + 176.0
	_tracked(Vector2(lx, ly - 30), "CONTROLS", 13, YELLOW, true)
	var keys := [
		["W / UP", "THROTTLE"],
		["S / DOWN", "BRAKE  /  REVERSE"],
		["A  D  /  LEFT  RIGHT", "STEER"],
		["SPACE", "HANDBRAKE  (DRIFT)"],
		["C", "CHASE  /  HOOD CAMERA"],
		["P", "AUTOPILOT  ON  /  OFF"],
		["R", "RESTART RACE"],
		["ESC", "BACK TO MENU"],
	]
	for i in range(keys.size()):
		var y := ly + i * 36.0
		_txt(fa, Vector2(lx, y), keys[i][0], 20, YELLOW)
		_txt(fa, Vector2(lx + 236, y), keys[i][1], 20, _a(PAPER, 0.86))
		if i < keys.size() - 1:
			_rule(lx, y + 11, lx + 380, 0.08)

	var rx := hx + 470.0
	_tracked(Vector2(rx, ly - 30), "THE RACE", 13, YELLOW, true)
	var notes := [
		"3 laps of Racer3D Raceway: 584.8 m, 8 turns.",
		"Five start lights. The clock starts when you",
		"cross the start/finish line. First one across",
		"after 3 laps wins the sprint.",
		"",
		"Kerbs are slower. Grass has almost no grip.",
		"Barriers are solid: contact scrubs speed and",
		"emits a contact signal from the simulation.",
		"Best lap is kept for the session.",
		"",
	]
	if main != null and main.native_backend == "gdscript":
		notes.append("Web build: vehicle dynamics, track limits,")
		notes.append("lap timing and telemetry run in a GDScript")
		notes.append("port of the Rust model (same physics, 120 Hz).")
	else:
		notes.append("All vehicle dynamics, track limits, lap timing")
		notes.append("and HUD telemetry are computed in Rust and")
		notes.append("streamed to Godot through GDExtension.")
	for i in range(notes.size()):
		_txt(fa, Vector2(rx, ly + i * 25.0 + 6), notes[i], 18, _a(PAPER, 0.86))

	_rule(hx + 48, hy + hh - 54, hx + hw - 48, 0.2)
	_tracked(Vector2(hx + 48, hy + hh - 26), "ENTER / ESC  CLOSE", 12, YELLOW, true)
	_tracked_r(hx + hw - 48, hy + hh - 26, "WHEEL  BASE 2.66 M  /  MASS 1250 KG", 11, GREY)


# --------------------------------------------------------------------------- HUD

func _draw_hud() -> void:
	var W := size.x
	var H := size.y
	var n = main.native
	var lap := int(n.get_lap())
	var total := int(n.get_total_laps())
	var cur := float(n.get_lap_time())
	var best := float(n.get_best_lap())
	var last := float(n.get_last_lap())

	# ---- timing block (top left) ----
	var x0 := 62.0
	var y0 := 62.0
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
	var mx := W - 44.0 - mw
	var my := 36.0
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
		# start / finish tick
		var p0 := map_pts[0] + org
		var p1 := map_pts[1] + org
		var d := (p1 - p0).normalized()
		var perp := Vector2(-d.y, d.x)
		draw_line(p0 - perp * 4.5, p0 + perp * 4.5, YELLOW, 3.0)
		# car marker
		var cp := _map_pos(float(n.get_x()), float(n.get_z())) + org
		var ry := float(n.get_rotation_y())
		var fwd := Vector2(-sin(ry), -cos(ry))
		draw_circle(cp, 7.0, INK)
		draw_line(cp, cp + fwd * 14.0, YELLOW, 2.6, true)
		draw_circle(cp, 4.4, YELLOW)
		# lap progress bar
		var p := clampf(float(n.get_progress()), 0.0, 1.0)
		var bx := mx + 14.0
		var bw := mw - 28.0
		draw_line(Vector2(bx, my + mh - 14), Vector2(bx + bw, my + mh - 14), _a(PAPER, 0.16), 2.0)
		draw_line(Vector2(bx, my + mh - 14), Vector2(bx + bw * p, my + mh - 14), YELLOW, 2.0)

	# ---- instrument cluster (bottom right) ----
	var rx := W - 44.0
	var by := H - 34.0
	var kmh := float(n.get_speed_kmh())
	var rpm := float(n.get_rpm())
	var gear := int(n.get_gear())
	var thr := float(n.get_throttle_applied())
	var brk := float(n.get_brake_applied())

	# rpm strip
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

	# gear
	_tracked(Vector2(rx - 500, by - 118), "GEAR", 12, GREY, true)
	_txt(fd, Vector2(rx - 502, by - 14), str(gear) if gear > 0 else "N", 104, YELLOW)

	# speed
	var spd_s := str(int(round(kmh)))
	_txt(fd, Vector2(rx - 130 - 320, by - 4), spd_s, 138, PAPER, HORIZONTAL_ALIGNMENT_RIGHT, 320)
	_txt(fa, Vector2(rx - 110, H - 44), "KM/H", 24, GREY)

	# pedal traces (thin bars under the gear)
	var py := by - 2.0
	draw_line(Vector2(rx - 500, py), Vector2(rx - 392, py), _a(PAPER, 0.16), 3.0)
	draw_line(Vector2(rx - 500, py), Vector2(rx - 500 + 108.0 * thr, py), YELLOW, 3.0)
	draw_line(Vector2(rx - 380, py), Vector2(rx - 272, py), _a(PAPER, 0.16), 3.0)
	draw_line(Vector2(rx - 380, py), Vector2(rx - 380 + 108.0 * brk, py), RED, 3.0)
	_tracked(Vector2(rx - 500, py - 12), "THR", 10, GREY)
	_tracked(Vector2(rx - 380, py - 12), "BRK", 10, GREY)

	# off-track warning
	if bool(n.is_off_track()):
		draw_rect(Rect2(W * 0.5 - 92, 92, 184, 34), RED)
		_tracked_c(W * 0.5, 115, "OFF TRACK", 15, PAPER, true)

	# bottom-left status
	var phys_tag := "NATIVE PHYSICS  /  GODOT-RUST GDEXT 0.5.6  /  120 HZ"
	if main != null and main.native_backend == "gdscript":
		phys_tag = "GDSCRIPT WEB PHYSICS  /  120 HZ FIXED STEP"
	var tag := "AUTOPILOT ON  /  P TO TAKE OVER" if bool(n.is_autopilot()) else phys_tag
	_tracked(Vector2(44, H - 44), tag, 11, YELLOW if bool(n.is_autopilot()) else GREY)
	var cam_tag := "CAM: HOOD" if main.cam_mode == 1 else "CAM: CHASE"
	_tracked(Vector2(44, H - 66), cam_tag + "  /  C TO SWITCH     ESC MENU", 11, _a(GREY, 0.9))


func _draw_lights() -> void:
	var W := size.x
	var pw := 420.0
	var ph := 124.0
	var px := W * 0.5 - pw * 0.5
	var py := 84.0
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
	_txt(fd, Vector2(W * 0.5 - tw * 0.5, 240), "GO", 170, col)
	draw_rect(Rect2(W * 0.5 - tw * 0.5, 256, tw, 5), col)


func _draw_banner() -> void:
	if banner_t <= 0.0 or banner_text == "":
		return
	var W := size.x
	var a := clampf(banner_t / 0.25, 0.0, 1.0)
	var tw := _s(fd, banner_text, 30)
	var bw := maxf(tw + 76.0, 320.0)
	var x := W * 0.5 - bw * 0.5
	var y := 24.0
	draw_rect(Rect2(x, y, bw, 50), Color(0.04, 0.045, 0.05, 0.86 * a))
	draw_rect(Rect2(x, y + 50, bw, 2), _a(banner_color, a))
	_txt(fd, Vector2(x, y + 37), banner_text, 30, _a(banner_color if banner_color == YELLOW else PAPER, a), HORIZONTAL_ALIGNMENT_CENTER, bw)


# --------------------------------------------------------------------------- results

func _draw_results() -> void:
	var W := size.x
	var H := size.y
	var n = main.native
	var rw := clampf(W * 0.41, 490.0, 560.0)
	var x0 := W - rw
	draw_rect(Rect2(x0, 0, rw, H), Color(0.04, 0.043, 0.048, 0.94))
	draw_rect(Rect2(x0, 0, 4, H), YELLOW)
	draw_rect(Rect2(x0, 0, 1.5, H), _a(PAPER, 0.18))
	var x := x0 + 52.0
	var rx := W - 52.0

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

	# actions
	result_rects.clear()
	var sel_idx := result_hover if result_hover >= 0 else result_index
	var ry := H - 148.0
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
	_tracked(Vector2(x, H - 22), "R  RACE AGAIN     ESC  MENU     Q  QUIT", 11, GREY)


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
		var moved := false
		if main.state == "menu" and not help_open:
			var h := _menu_hit(event.position)
			if h != menu_hover:
				menu_hover = h
		elif main.state == "finished":
			var h2 := _result_hit(event.position)
			if h2 != result_hover:
				result_hover = h2
	elif event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
		if main.state == "menu" and not help_open:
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
			main.start_race(false)
		1:
			help_open = true
		2:
			main.quit_game()


func _activate_result(idx: int) -> void:
	match idx:
		0:
			main.start_race(false)
		1:
			main.go_menu()
		2:
			main.quit_game()


## Called from main._unhandled_input for key events. Returns true if consumed.
func handle_key(event: InputEventKey) -> bool:
	var k := event.physical_keycode
	if main.state == "menu":
		if help_open:
			if k == KEY_ESCAPE or k == KEY_ENTER or k == KEY_KP_ENTER or k == KEY_SPACE:
				help_open = false
				return true
			return false
		match k:
			KEY_UP, KEY_W:
				menu_index = (menu_index + MENU_ITEMS.size() - 1) % MENU_ITEMS.size()
				menu_hover = -1
				return true
			KEY_DOWN, KEY_S:
				menu_index = (menu_index + 1) % MENU_ITEMS.size()
				menu_hover = -1
				return true
			KEY_ENTER, KEY_KP_ENTER, KEY_SPACE:
				_activate_menu(menu_index)
				return true
	elif main.state == "finished":
		match k:
			KEY_UP, KEY_W:
				result_index = (result_index + RESULT_ITEMS.size() - 1) % RESULT_ITEMS.size()
				result_hover = -1
				return true
			KEY_DOWN, KEY_S:
				result_index = (result_index + 1) % RESULT_ITEMS.size()
				result_hover = -1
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
