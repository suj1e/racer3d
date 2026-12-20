extends SceneTree
# Headless integration test: lets the Rust autopilot drive a full race and
# checks that lap counting / timing / finish signals come from the native code.

var native
var finished := false
var laps := []
var wall_hits := 0
var off_events := 0
var frames := 0
var max_frames := 120 * 150  # 150 s of simulated time at 120 Hz

func _initialize():
    print("[test_race] godot ", Engine.get_version_info()["string"])
    if "--gd" in OS.get_cmdline_user_args():
        print("[test] backend = GDScript fallback (race_native_gd.gd)")
        native = load("res://scripts/race_native_gd.gd").new()
    else:
        native = ClassDB.instantiate("RaceNative")
    root.add_child(native)
    native.lap_completed.connect(_on_lap)
    native.race_finished.connect(_on_finish)
    native.wall_hit.connect(_on_wall)
    native.off_track_changed.connect(_on_off)
    _run()

func _run():
    # Let the node's _ready() run first (it resets to the grid and locks controls),
    # then configure the test: autopilot on, grid lock released.
    await process_frame
    native.set_telemetry_logging(true)
    native.reset_race(3)
    native.set_autopilot(true)
    native.set_controls_locked(false)
    while not finished and frames < max_frames:
        await physics_frame
        frames += 1
    _report()
    if finished and _ok():
        quit(0)
    else:
        quit(1)

func _on_wall(_s):
    wall_hits += 1

func _on_off(_o):
    off_events += 1

func _on_lap(lap, lap_time, best):
    laps.append([lap, lap_time, best])
    print("[test_race] signal lap_completed lap=%d time=%.3f best=%.3f" % [lap, lap_time, best])

func _on_finish(total, best):
    print("[test_race] signal race_finished total=%.3f best=%.3f" % [total, best])
    finished = true

func _ok() -> bool:
    return finished and laps.size() == 3 and native.get_wall_hits() == 0 and native.get_lap() == 3

func _report():
    print("[test_race] RESULT ok=%s finished=%s laps=%d wall_hits=%d offroad_events=%d physics_steps=%d total=%.3f best=%.3f" % [
        str(_ok()), str(finished), native.get_lap(), wall_hits, off_events, native.get_physics_steps(),
        native.get_total_time(), native.get_best_lap()])
    var lt = native.get_lap_times()
    var parts = []
    for t in lt: parts.append("%.3f" % t)
    print("[test_race] lap_times=[", ", ".join(parts), "] helper=", native.get_helper_version())
