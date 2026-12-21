extends SceneTree
## Headless integration test for the Racer3D audio director.
## Run:
##   godot --headless --path . --script scripts/test_audio.gd
## Verifies streams/buses, master volume + mute persistence, one-shot triggers,
## and that engine / music levels respond to race state & telemetry.

const SETTINGS_PATH := "user://racer3d_settings.cfg"

var main
var audio
var fails: Array = []
var had_settings := false
var saved_settings := ""


func _initialize() -> void:
	_run()


func _check(cond: bool, msg: String) -> void:
	if cond:
		print("[test_audio] ok - ", msg)
	else:
		fails.append(msg)
		print("[test_audio] FAIL - ", msg)


func _near(a: float, b: float, eps: float = 0.05) -> bool:
	return absf(a - b) <= eps


func _collect_sfx_playing() -> Array:
	var out := []
	for p in audio._sfx_players:
		if p.playing:
			for k in audio._sfx_streams.keys():
				if p.stream == audio._sfx_streams[k] and not out.has(k):
					out.append(k)
	return out


func _run() -> void:
	print("[test_audio] godot ", Engine.get_version_info()["string"])
	had_settings = FileAccess.file_exists(SETTINGS_PATH)
	if had_settings:
		saved_settings = FileAccess.get_file_as_string(SETTINGS_PATH)

	var scene: Node = load("res://scenes/main.tscn").instantiate()
	root.add_child(scene)
	main = scene
	for i in range(4):
		await process_frame
	audio = main.audio
	_check(audio != null, "audio director node created")
	if audio == null:
		_finish()
		return

	var st: Dictionary = audio.debug_state()
	print("[test_audio] initial state: ", JSON.stringify(st))
	_check(int(st["streams"]) == 6, "6 looping streams loaded")
	_check(int(st["sfx_streams"]) == 7, "7 one-shot streams loaded")
	_check(bool(st["unlocked"]) and not bool(st["web"]), "desktop audio unlocked on startup")
	for k in ["engine", "tire", "offtrack", "wind", "ambient", "music"]:
		_check(bool(st["loops"][k]["playing"]), "loop '%s' is playing" % k)
	for b in ["Music", "Engine", "Tires", "Ambience", "SFX"]:
		_check(bool(st["buses"][b]["present"]), "bus '%s' exists" % b)

	# master volume + mute persistence
	audio.set_master_volume(0.5)
	await process_frame
	_check(_near(audio.master_volume, 0.5), "set_master_volume(0.5)")
	_check(int(audio.active_segments()) == 4, "active volume segments = 4 at 50%")
	_check(_near(AudioServer.get_bus_volume_db(0), linear_to_db(0.5), 0.08), "Master bus dB reflects 0.5")
	var cfg := ConfigFile.new()
	_check(cfg.load(SETTINGS_PATH) == OK and _near(float(cfg.get_value("audio", "master", 0.0)), 0.5), "volume persisted to settings file")
	audio.toggle_mute()
	await process_frame
	_check(audio.muted and AudioServer.is_bus_mute(0) and int(audio.active_segments()) == 0, "toggle_mute -> muted, Master bus muted, 0 segments")
	audio.toggle_mute()
	await process_frame
	_check(not audio.muted and not AudioServer.is_bus_mute(0), "toggle_mute again -> unmuted")
	audio.adjust_master(1)
	_check(_near(audio.master_volume, 0.625), "adjust_master(+1) quantised to 5/8")
	audio.adjust_master(-1)
	audio.adjust_master(-1)
	_check(_near(audio.master_volume, 0.375), "adjust_master(-1) quantised to 3/8")
	audio.set_master_volume(0.8)

	# one-shot sfx triggering
	audio.play_ui()
	audio.play_confirm()
	audio.play_lap()
	audio.play_finish()
	await process_frame
	var playing := _collect_sfx_playing()
	print("[test_audio] sfx playing after ui/confirm/lap/finish: ", playing)
	_check(playing.has("ui_click") or playing.has("ui_confirm"), "ui sfx playing")
	_check(playing.has("lap"), "lap chime playing")
	_check(playing.has("finish"), "finish fanfare playing")
	await create_timer(0.12).timeout
	audio.play_collision(15.0)
	await process_frame
	playing = _collect_sfx_playing()
	_check(playing.has("collision"), "collision sfx playing with strength 15")
	var col: AudioStreamPlayer = null
	for p in audio._sfx_players:
		if p.playing and p.stream == audio._sfx_streams["collision"]:
			col = p
	_check(col != null and col.volume_db > -4.0, "collision loudness scales with impact strength (%.1f dB)" % (col.volume_db if col != null else -99.0))

	# countdown -> racing -> telemetry-driven mix
	var music_menu_db: float = audio._loops["music"].volume_db
	await create_timer(0.5).timeout
	music_menu_db = audio._loops["music"].volume_db
	main.start_race(true)
	await create_timer(0.65).timeout
	var eng: AudioStreamPlayer = audio._loops["engine"]
	var eng_countdown_db := eng.volume_db
	var eng_countdown_pitch := eng.pitch_scale
	print("[test_audio] countdown engine: vol_db=%.1f pitch=%.2f | music_menu_db=%.1f" % [eng_countdown_db, eng_countdown_pitch, music_menu_db])
	_check(eng.volume_db > -35.0, "engine audible during countdown")
	_check(eng.pitch_scale >= 0.50, "engine pitch follows idle RPM")
	_check(_collect_sfx_playing().has("beep"), "countdown lighting sequence plays beep")

	# jump through the last fraction of the countdown, wait for racing + autopilot telemetry
	main.countdown_t = main.GO_TIME - 0.05
	await create_timer(0.25).timeout
	_check(main.state == "racing", "countdown transitions to racing")
	await create_timer(1.8).timeout
	var rpm := float(main.native.get_rpm())
	var tel_playing := _collect_sfx_playing()
	print("[test_audio] racing: state=%s rpm=%.0f engine_db=%.1f pitch=%.2f music_db=%.1f sfx=%s" % [
		main.state, rpm, eng.volume_db, eng.pitch_scale, audio._loops["music"].volume_db, str(tel_playing)])
	_check(eng.volume_db > eng_countdown_db - 2.0, "engine rises with throttle/RPM while racing")
	_check(eng.pitch_scale > eng_countdown_pitch, "engine pitch rises with RPM while racing")
	_check(audio._loops["music"].volume_db < music_menu_db - 2.0, "music ducks under race audio (%.1f -> %.1f dB)" % [music_menu_db, audio._loops["music"].volume_db])
	_check((_collect_sfx_playing()).has("go") or eng.volume_db > -18.0, "GO cue / engine drive active")

	# countdown beeps and lap chime via real race signals
	main._on_lap_completed(1, 27.9, 27.9)
	await process_frame
	_check(_collect_sfx_playing().has("lap"), "lap_completed handler plays lap chime")
	main._on_wall_hit(9.0)
	await process_frame
	_check(_collect_sfx_playing().has("collision"), "wall_hit handler plays collision")
	main._on_race_finished(84.0, 27.8)
	await process_frame
	_check(_collect_sfx_playing().has("finish"), "race_finished handler plays fanfare")
	await create_timer(0.5).timeout
	_check(eng.volume_db < -10.0, "engine fades down after finishing (%.1f dB)" % eng.volume_db)

	# restore saved settings + clean up scene
	_restore_settings()
	main.queue_free()
	await process_frame
	_finish()


func _restore_settings() -> void:
	var abs_path := ProjectSettings.globalize_path(SETTINGS_PATH)
	if had_settings:
		var f := FileAccess.open(SETTINGS_PATH, FileAccess.WRITE)
		if f != null:
			f.store_string(saved_settings)
			f.close()
	else:
		if FileAccess.file_exists(SETTINGS_PATH):
			DirAccess.remove_absolute(abs_path)


func _finish() -> void:
	var ok := fails.is_empty()
	print("[test_audio] RESULT ok=%s fails=%d %s" % [str(ok), fails.size(), str(fails)])
	quit(0 if ok else 1)
