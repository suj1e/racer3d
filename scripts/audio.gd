extends Node
## Racer3D audio director.
##
## All sounds are synthesized by tools/gen_audio.py and loaded from
## assets/audio/*.wav.  Continuous loops (engine, tyre scrub, off-track
## rumble, wind, ambience, music) are modulated in real time from the
## native telemetry; one-shot effects use a small pooled AudioStreamPlayer
## set.  Master mute/volume persist to user://racer3d_settings.cfg.
##
## Web exports start audio on the first user gesture (browser autoplay
## policy): loops are created on load and started by _unlock() from _input().

const SETTINGS_PATH := "user://racer3d_settings.cfg"
const BUS_MUSIC := "Music"
const BUS_ENGINE := "Engine"
const BUS_TIRES := "Tires"
const BUS_AMBIENCE := "Ambience"
const BUS_SFX := "SFX"
const BUS_NOMINAL_DB := {
	BUS_MUSIC: -7.5,
	BUS_ENGINE: -5.0,
	BUS_TIRES: -5.5,
	BUS_AMBIENCE: -8.0,
	BUS_SFX: -4.0,
}
const VOLUME_SEGMENTS := 8

const LOOP_STREAMS := {
	"engine": "res://assets/audio/engine_loop.wav",
	"tire": "res://assets/audio/tire_skid.wav",
	"offtrack": "res://assets/audio/offtrack_loop.wav",
	"wind": "res://assets/audio/wind_loop.wav",
	"ambient": "res://assets/audio/ambient_loop.wav",
	"music": "res://assets/audio/music_loop.wav",
}
const SFX_STREAMS := {
	"collision": "res://assets/audio/collision.wav",
	"ui_click": "res://assets/audio/ui_click.wav",
	"ui_confirm": "res://assets/audio/ui_confirm.wav",
	"beep": "res://assets/audio/countdown_beep.wav",
	"go": "res://assets/audio/countdown_go.wav",
	"lap": "res://assets/audio/lap_chime.wav",
	"finish": "res://assets/audio/finish_fanfare.wav",
}

var main
var master_volume := 0.8
var muted := false
var unlocked := false
var is_web := false
var rng := RandomNumberGenerator.new()

var _streams := {}
var _loops := {}
var _sfx_players: Array[AudioStreamPlayer] = []
var _sfx_streams := {}
var _sfx_next := 0
var _loop_vol := {"engine": 0.0, "tire": 0.0, "offtrack": 0.0, "wind": 0.0, "ambient": 0.0, "music": 0.0}
var _last_handbrake := false


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	rng.seed = 20261221
	is_web = OS.has_feature("web")
	_load_settings()
	_ensure_buses()
	_load_streams()
	_make_players()
	_apply_audio_settings()
	print("[audio] ready | streams=%d loops=%d sfx=%d web=%s master=%.2f muted=%s" % [
		_streams.size(), _loops.size(), _sfx_streams.size(), str(is_web), master_volume, str(muted)])
	if is_web:
		print("[audio] browser autoplay guard active — first tap/key unlocks audio")
	else:
		_unlock()


func _input(event: InputEvent) -> void:
	if not is_web or unlocked:
		return
	if event is InputEventMouseButton or event is InputEventScreenTouch or event is InputEventKey or event is InputEventJoypadButton:
		_unlock()


func _unlock() -> void:
	if unlocked:
		return
	unlocked = true
	if is_web:
		# The build's head_include snippet keeps the page's AudioContext(s) and
		# resumes them synchronously on the first pointer/touch/key gesture;
		# call it again here for safety, then give the browser a beat to move
		# the context to "running" before asking AudioWorklets to start.
		JavaScriptBridge.eval("if (typeof window !== 'undefined' && window.__racer3dResumeAudio) { window.__racer3dResumeAudio(); }")
		await get_tree().create_timer(0.12).timeout
		if not is_inside_tree():
			return
	# Start every loop once; their volumes are faded in by update_audio().
	for key in _loops.keys():
		var p: AudioStreamPlayer = _loops[key]
		if p.stream != null and not p.playing:
			p.play()
	print("[audio] unlocked | loop playback: engine=%s tire=%s offtrack=%s wind=%s ambient=%s music=%s" % [
		str(_loops["engine"].playing), str(_loops["tire"].playing), str(_loops["offtrack"].playing),
		str(_loops["wind"].playing), str(_loops["ambient"].playing), str(_loops["music"].playing)])


# --------------------------------------------------------------------------- setup

func _ensure_buses() -> void:
	for nm in BUS_NOMINAL_DB.keys():
		var idx := AudioServer.get_bus_index(nm)
		if idx == -1:
			AudioServer.add_bus()
			idx = AudioServer.bus_count - 1
			AudioServer.set_bus_name(idx, nm)
			AudioServer.set_bus_send(idx, "Master")
		AudioServer.set_bus_volume_db(idx, float(BUS_NOMINAL_DB[nm]))
		AudioServer.set_bus_mute(idx, false)


func _load_streams() -> void:
	for key in LOOP_STREAMS.keys():
		var s: AudioStream = _load_audio(LOOP_STREAMS[key])
		if s == null:
			continue
		if s is AudioStreamWAV:
			var w := s as AudioStreamWAV
			w.loop_mode = AudioStreamWAV.LOOP_FORWARD
			w.loop_begin = 0
			w.loop_end = int(round(w.get_length() * w.mix_rate))
		_streams[key] = s
	for key in SFX_STREAMS.keys():
		var s: AudioStream = _load_audio(SFX_STREAMS[key])
		if s == null:
			continue
		if s is AudioStreamWAV:
			(s as AudioStreamWAV).loop_mode = AudioStreamWAV.LOOP_DISABLED
		_sfx_streams[key] = s


func _load_audio(path: String) -> AudioStream:
	var s = load(path)
	if s == null:
		push_warning("[audio] missing stream: %s" % path)
	return s as AudioStream


func _make_players() -> void:
	# One dedicated player per continuous loop.
	for key in _streams.keys():
		if not LOOP_STREAMS.has(key):
			continue
		var p := AudioStreamPlayer.new()
		p.name = "Loop_" + key.capitalize()
		p.stream = _streams[key]
		match key:
			"engine":
				p.bus = BUS_ENGINE
			"tire", "offtrack":
				p.bus = BUS_TIRES
			"wind", "ambient":
				p.bus = BUS_AMBIENCE
			"music":
				p.bus = BUS_MUSIC
			_:
				p.bus = "Master"
		p.volume_db = -80.0
		add_child(p)
		_loops[key] = p
	# Pooled one-shots so overlapping collisions/countdown beeps never cut each other.
	for i in range(8):
		var p := AudioStreamPlayer.new()
		p.name = "Sfx%02d" % i
		p.bus = BUS_SFX
		p.volume_db = 0.0
		add_child(p)
		_sfx_players.append(p)


func _apply_audio_settings() -> void:
	AudioServer.set_bus_mute(0, muted)
	var db := -80.0 if master_volume <= 0.001 else linear_to_db(master_volume)
	AudioServer.set_bus_volume_db(0, db)
	AudioServer.set_bus_mute(0, muted or master_volume <= 0.001)


func _load_settings() -> void:
	var cfg := ConfigFile.new()
	var err := cfg.load(SETTINGS_PATH)
	if err == OK:
		master_volume = clampf(float(cfg.get_value("audio", "master", 0.8)), 0.0, 1.0)
		muted = bool(cfg.get_value("audio", "muted", false))
		print("[audio] settings loaded from %s: master=%.2f muted=%s" % [SETTINGS_PATH, master_volume, str(muted)])


func _save_settings() -> void:
	var cfg := ConfigFile.new()
	cfg.load(SETTINGS_PATH)
	cfg.set_value("audio", "master", master_volume)
	cfg.set_value("audio", "muted", muted)
	var err := cfg.save(SETTINGS_PATH)
	if err != OK:
		push_warning("[audio] could not save settings (err %d)" % err)


# --------------------------------------------------------------------------- public controls

func set_master_volume(v: float, persist: bool = true) -> void:
	master_volume = clampf(v, 0.0, 1.0)
	if master_volume > 0.001 and muted:
		muted = false
	_apply_audio_settings()
	if persist:
		_save_settings()
	print("[audio] master=%.2f (%d/%d) muted=%s" % [master_volume, int(round(master_volume * VOLUME_SEGMENTS)), VOLUME_SEGMENTS, str(muted)])


func toggle_mute() -> bool:
	muted = not muted
	_apply_audio_settings()
	_save_settings()
	print("[audio] mute=%s master=%.2f" % [str(muted), master_volume])
	return muted


func adjust_master(steps: int) -> void:
	var q := int(round(master_volume * VOLUME_SEGMENTS)) + steps
	set_master_volume(clampf(float(q) / VOLUME_SEGMENTS, 0.0, 1.0))


func active_segments() -> int:
	if muted:
		return 0
	return int(round(master_volume * VOLUME_SEGMENTS))


func play_ui() -> void:
	_play_sfx("ui_click", -6.0, 1.0)


func play_confirm() -> void:
	_play_sfx("ui_confirm", -4.0, 1.0)


func play_beep() -> void:
	_play_sfx("beep", -2.0, 1.0)


func play_go() -> void:
	_play_sfx("go", 0.0, 1.0)


func play_lap() -> void:
	_play_sfx("lap", -2.0, 1.0)


func play_finish() -> void:
	_play_sfx("finish", 0.0, 1.0)


func play_collision(strength: float) -> void:
	var vol := lerpf(-13.0, 0.0, clampf(strength / 18.0, 0.0, 1.0))
	_play_sfx("collision", vol, rng.randf_range(0.90, 1.12))
	# brief tyre scuff right after impact
	if strength > 2.0:
		_flash_skid()


func _flash_skid() -> void:
	pass


func _play_sfx(key: String, vol_db: float, pitch: float) -> void:
	if not _sfx_streams.has(key):
		return
	var p: AudioStreamPlayer = null
	for i in range(_sfx_players.size()):
		var idx := (_sfx_next + i) % _sfx_players.size()
		if not _sfx_players[idx].playing:
			p = _sfx_players[idx]
			_sfx_next = (idx + 1) % _sfx_players.size()
			break
	if p == null:
		p = _sfx_players[_sfx_next]
		_sfx_next = (_sfx_next + 1) % _sfx_players.size()
	p.stream = _sfx_streams[key]
	p.volume_db = vol_db
	p.pitch_scale = pitch
	p.play()


# --------------------------------------------------------------------------- per-frame mix

func _process(delta: float) -> void:
	if main == null:
		return
	update_audio(delta)


func update_audio(delta: float) -> void:
	if not unlocked:
		return
	var n = main.native
	if n == null:
		return
	var state: String = main.state
	var racing := state == "racing"
	var driving := racing or state == "countdown" or state == "finished"
	var kmh: float = absf(float(n.get_speed_kmh()))
	var rpm: float = float(n.get_rpm())
	var throttle: float = float(n.get_throttle_applied())
	var slip: float = float(n.get_slip())
	var offroad: bool = bool(n.is_off_track())
	var autopilot: bool = bool(n.is_autopilot())
	var hb: bool = main.is_handbrake_active()

	# ---- engine: pitch follows RPM, loudness follows throttle/load
	var engine_target := 0.0
	if driving:
		engine_target = 0.18 + 0.34 * throttle + 0.16 * clampf(kmh / 200.0, 0.0, 1.0)
		if state == "countdown":
			engine_target = 0.13 + 0.12 * clampf((rpm - 900.0) / 3200.0, 0.0, 1.0)
		elif state == "finished":
			engine_target = 0.11
		elif autopilot:
			engine_target *= 0.92
		engine_target = clampf(engine_target, 0.0, 0.72)
	_loop_vol["engine"] = lerpf(_loop_vol["engine"], engine_target, 1.0 - exp(-5.5 * delta))
	var eng: AudioStreamPlayer = _loops["engine"]
	eng.volume_db = _lin_db(_loop_vol["engine"])
	var rpm_n := clampf((rpm - 900.0) / (8200.0 - 900.0), 0.0, 1.0)
	eng.pitch_scale = lerpf(0.52, 2.55, rpm_n) + 0.02 * throttle

	# ---- tyre scrub / drift squeal (lateral slip + handbrake)
	var tire_target := 0.0
	if racing and kmh > 12.0:
		tire_target = clampf((slip - 0.9) / 4.2, 0.0, 1.0) * 0.55
		if hb and kmh > 18.0:
			tire_target = maxf(tire_target, 0.42)
	tire_target = clampf(tire_target, 0.0, 0.62)
	_loop_vol["tire"] = lerpf(_loop_vol["tire"], tire_target, 1.0 - exp(-7.0 * delta))
	var tire: AudioStreamPlayer = _loops["tire"]
	tire.volume_db = _lin_db(_loop_vol["tire"])
	tire.pitch_scale = lerpf(0.88, 1.28, clampf(kmh / 190.0, 0.0, 1.0))

	# ---- off-track gravel/grass rumble
	var off_target := 0.0
	if racing and offroad and kmh > 4.0:
		off_target = clampf(0.25 + 0.30 * clampf(kmh / 120.0, 0.0, 1.0), 0.0, 0.55)
	_loop_vol["offtrack"] = lerpf(_loop_vol["offtrack"], off_target, 1.0 - exp(-8.0 * delta))
	var offtrack: AudioStreamPlayer = _loops["offtrack"]
	offtrack.volume_db = _lin_db(_loop_vol["offtrack"])
	offtrack.pitch_scale = lerpf(0.85, 1.15, clampf(kmh / 180.0, 0.0, 1.0))

	# ---- wind rush with speed
	var wind_target := 0.0
	if driving and kmh > 8.0:
		wind_target = clampf(pow(kmh / 215.0, 1.5), 0.0, 1.0) * 0.45
		if state == "finished":
			wind_target *= 0.35
	_loop_vol["wind"] = lerpf(_loop_vol["wind"], wind_target, 1.0 - exp(-3.5 * delta))
	var wind: AudioStreamPlayer = _loops["wind"]
	wind.volume_db = _lin_db(_loop_vol["wind"])
	wind.pitch_scale = lerpf(0.9, 1.25, clampf(kmh / 210.0, 0.0, 1.0))

	# ---- outdoor ambience
	var amb_target := 0.34 if state == "menu" else (0.24 if state == "finished" else 0.17)
	_loop_vol["ambient"] = lerpf(_loop_vol["ambient"], amb_target, 1.0 - exp(-2.5 * delta))
	(_loops["ambient"] as AudioStreamPlayer).volume_db = _lin_db(_loop_vol["ambient"])

	# ---- music bed: louder in menu/results, tucked under the engine while racing
	var music_target := 0.52
	if state == "menu":
		music_target = 0.56
	elif state == "countdown":
		music_target = 0.34
	elif state == "racing":
		music_target = 0.26
	elif state == "finished":
		music_target = 0.46
	_loop_vol["music"] = lerpf(_loop_vol["music"], music_target, 1.0 - exp(-2.2 * delta))
	(_loops["music"] as AudioStreamPlayer).volume_db = _lin_db(_loop_vol["music"])
	_last_handbrake = hb


func _lin_db(v: float) -> float:
	if v <= 0.0005:
		return -80.0
	return linear_to_db(v)


# --------------------------------------------------------------------------- debug / tests

func debug_state() -> Dictionary:
	var loops := {}
	for k in _loops.keys():
		var p: AudioStreamPlayer = _loops[k]
		loops[k] = {"playing": p.playing, "vol_db": snappedf(p.volume_db, 0.1), "pitch": snappedf(p.pitch_scale, 0.01)}
	var buses := {}
	for nm in ["Master", BUS_MUSIC, BUS_ENGINE, BUS_TIRES, BUS_AMBIENCE, BUS_SFX]:
		var idx := AudioServer.get_bus_index(nm)
		buses[nm] = {
			"present": idx >= 0,
			"mute": AudioServer.is_bus_mute(idx) if idx >= 0 else false,
			"db": snappedf(AudioServer.get_bus_volume_db(idx), 0.1) if idx >= 0 else 0.0,
			"peak_db": snappedf(AudioServer.get_bus_peak_volume_left_db(idx, 0), 0.1) if idx >= 0 else 0.0,
		}
	return {
		"unlocked": unlocked, "web": is_web, "master": master_volume, "muted": muted,
		"streams": _streams.size(), "sfx_streams": _sfx_streams.size(),
		"loops": loops, "buses": buses,
	}
