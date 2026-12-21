extends Node3D
## Forest scatter for Racer3D.
##
## Loads the eight tree/shrub prototypes authored in blender/build_trees.py
## (assets/models/trees.glb), overrides their placeholder materials with the
## generated PBR bark / leaf atlas / foliage-core textures, and scatters them
## deterministically around the circuit as chunked MultiMeshes.  Chunking lets
## Godot frustum/distance cull whole groups of trees, and the quality tiers let
## mobile drop the far forest and tree shadows.

const TrackData := preload("res://scripts/track_data.gd")

const TREE_SCENE_PATH := "res://assets/models/trees.glb"
const PROTOS := ["Oak_A", "Oak_B", "Maple", "Birch", "Pine_A", "Pine_B", "Cypress", "Bush"]
const CHUNK_NEAR := 96.0
const CHUNK_FAR := 160.0
const TRACK_CLEAR := 16.5
const FAR_CLEAR := 24.0

# layer ids
const LAYER_NEAR := 0
const LAYER_FAR := 1

var near_chunks: Array = []
var far_chunks: Array = []
var near_count := 0
var far_count := 0
var chunk_count := 0
var tris_total := 0
var rng := RandomNumberGenerator.new()
var center_pts := PackedVector2Array()

var _mat_bark: StandardMaterial3D
var _mat_birch: StandardMaterial3D
var _mat_leaf: StandardMaterial3D
var _mat_core: StandardMaterial3D
var _protos := {}
var _quality := 0


func build(quality_level: int = 0) -> void:
	var t0 := Time.get_ticks_msec()
	_quality = quality_level
	rng.seed = 20261221
	_make_materials()
	_load_prototypes()
	_scatter()
	_apply_chunk_quality()
	print("[trees] built: near=%d far=%d chunks=%d proto_tris=%d textures=%s in %d ms" % [
		near_count, far_count, chunk_count, tris_total, str(_mat_leaf != null), Time.get_ticks_msec() - t0])


# --------------------------------------------------------------------------- materials

func _make_materials() -> void:
	var bark_albedo: Texture2D = load("res://assets/textures/bark_albedo.png")
	var bark_normal: Texture2D = load("res://assets/textures/bark_normal.png")
	var bark_rough: Texture2D = load("res://assets/textures/bark_rough.png")
	var birch_albedo: Texture2D = load("res://assets/textures/bark_birch_albedo.png")
	var birch_normal: Texture2D = load("res://assets/textures/bark_birch_normal.png")
	var leaf_atlas: Texture2D = load("res://assets/textures/leaf_atlas.png")
	var core_tex: Texture2D = load("res://assets/textures/foliage_core.png")

	_mat_bark = StandardMaterial3D.new()
	_mat_bark.resource_name = "TreeBark"
	_mat_bark.albedo_color = Color(1.0, 1.0, 1.0)
	_mat_bark.albedo_texture = bark_albedo
	_mat_bark.roughness = 1.0
	_mat_bark.roughness_texture = bark_rough
	_mat_bark.metallic = 0.0
	_mat_bark.normal_enabled = true
	_mat_bark.normal_texture = bark_normal
	_mat_bark.normal_scale = 1.35
	_mat_bark.vertex_color_use_as_albedo = true
	_mat_bark.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC

	_mat_birch = _mat_bark.duplicate() as StandardMaterial3D
	_mat_birch.resource_name = "TreeBarkBirch"
	_mat_birch.albedo_texture = birch_albedo
	_mat_birch.normal_texture = birch_normal
	_mat_birch.normal_scale = 0.9
	_mat_birch.roughness_texture = null
	_mat_birch.roughness = 0.76

	_mat_leaf = StandardMaterial3D.new()
	_mat_leaf.resource_name = "TreeLeafAtlas"
	_mat_leaf.albedo_color = Color(1.0, 1.0, 1.0)
	_mat_leaf.albedo_texture = leaf_atlas
	_mat_leaf.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
	_mat_leaf.alpha_scissor_threshold = 0.34
	_mat_leaf.cull_mode = BaseMaterial3D.CULL_DISABLED
	_mat_leaf.shading_mode = BaseMaterial3D.SHADING_MODE_PER_PIXEL
	_mat_leaf.roughness = 0.80
	_mat_leaf.metallic_specular = 0.22
	_mat_leaf.vertex_color_use_as_albedo = true
	_mat_leaf.backlight_enabled = true
	_mat_leaf.backlight = Color(0.12, 0.19, 0.055)
	_mat_leaf.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC

	_mat_core = StandardMaterial3D.new()
	_mat_core.resource_name = "TreeLeafCore"
	_mat_core.albedo_color = Color(1.0, 1.0, 1.0)
	_mat_core.albedo_texture = core_tex
	_mat_core.roughness = 0.92
	_mat_core.metallic = 0.0
	_mat_core.vertex_color_use_as_albedo = true
	_mat_core.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC


func _material_for(src_name: String) -> Material:
	var nm := src_name.to_lower()
	if nm.contains("birch"):
		return _mat_birch
	if nm.contains("bark") or nm.contains("trunk"):
		return _mat_bark
	if nm.contains("core"):
		return _mat_core
	if nm.contains("leaf") or nm.contains("foliage"):
		return _mat_leaf
	return _mat_bark


func _load_prototypes() -> void:
	var packed: PackedScene = load(TREE_SCENE_PATH)
	if packed == null:
		push_error("[trees] failed to load %s" % TREE_SCENE_PATH)
		return
	var inst := packed.instantiate()
	var found := []
	_collect_meshes(inst, found)
	for mi in found:
		var mesh: Mesh = mi.mesh
		if mesh == null:
			continue
		var nm := String(mi.name)
		var names := []
		for i in range(mesh.get_surface_count()):
			var src := mesh.surface_get_material(i)
			var src_name := src.resource_name if src != null else ""
			names.append(src_name)
			mesh.surface_set_material(i, _material_for(src_name))
		_protos[nm] = mesh
		tris_total += _mesh_tris(mesh)
		print("[trees] proto %s: surfaces=%d tris=%d mats=%s" % [nm, mesh.get_surface_count(), _mesh_tris(mesh), str(names)])
	inst.queue_free()
	# tolerate Blender exporting names with suffixes (Oak_A_Mesh etc.)
	if _protos.size() == 0:
		push_error("[trees] no tree meshes found in %s" % TREE_SCENE_PATH)


func _collect_meshes(node: Node, out: Array) -> void:
	if node is MeshInstance3D and not (node is MultiMeshInstance3D):
		out.append(node)
	for c in node.get_children():
		_collect_meshes(c, out)


func _mesh_tris(mesh: Mesh) -> int:
	var n := 0
	for s in range(mesh.get_surface_count()):
		var arr := mesh.surface_get_arrays(s)
		var idx = arr[Mesh.ARRAY_INDEX]
		if idx != null and idx.size() > 0:
			n += idx.size() / 3
		else:
			var verts = arr[Mesh.ARRAY_VERTEX]
			if verts != null:
				n += verts.size() / 3
	return n


func _proto_mesh(proto: String) -> Mesh:
	if _protos.has(proto):
		return _protos[proto]
	# fallback: suffix-tolerant lookup
	for k in _protos.keys():
		if String(k).begins_with(proto):
			return _protos[k]
	return null


# --------------------------------------------------------------------------- placement

func _centreline() -> void:
	center_pts = PackedVector2Array()
	var c: Array = TrackData.CENTERLINE
	var i := 0
	while i + 2 < c.size():
		center_pts.append(Vector2(float(c[i]), float(c[i + 1])))
		i += 6  # every 2nd centreline point (~2 m) is plenty for clearance checks


func _dist_to_track(p: Vector2) -> float:
	var best := 1e12
	for q in center_pts:
		var d := (q - p).length_squared()
		if d < best:
			best = d
	return sqrt(best)


func _in_exclusion(x: float, z: float) -> bool:
	# Blender-authored keep-out boxes converted to Godot (bx = x, by = -z):
	# pit lane / paddock, grandstand foreground and start gantry structures.
	var by := -z
	if x > -66.0 and x < 62.0 and by > -30.0 and by < -7.0:
		return true
	if x > -64.0 and x < 52.0 and by > 6.0 and by < 34.0:
		return true
	if x > 42.0 and x < 60.0 and by > -26.0 and by < 25.0:
		return true
	return false


func _ground_y(x: float, z: float) -> float:
	# Matches blender/build_track.py build_ground(): flat circuit plain, gentle
	# rise far from the centre of the site.
	var dx := x - 20.0
	var dz := z - 45.0
	var rr := sqrt(dx * dx + dz * dz)
	var y := -0.04
	if rr > 170.0:
		var t := minf((rr - 170.0) / 200.0, 1.0)
		y += t * t * 5.0
	return y


func _near_valid(p: Vector2, spacing: float) -> bool:
	if _in_exclusion(p.x, p.y):
		return false
	if _dist_to_track(p) < TRACK_CLEAR:
		return false
	return _far_from_placed(p, spacing)


func _far_from_placed(p: Vector2, spacing: float) -> bool:
	for q in _placed:
		if (q - p).length_squared() < spacing * spacing:
			return false
	return true


var _placed := PackedVector2Array()
var _groups := {}   # "layer|proto|cellx|cellz" -> Array of [Transform3D, Color]


func _scatter() -> void:
	_centreline()
	_placed = PackedVector2Array()
	_groups = {}
	near_count = 0
	far_count = 0

	# 1) trackside belt: rows of trees just outside the barriers along the lap
	var counts := center_pts.size()
	var s_idx := 12
	while s_idx < counts - 6:
		# walk ~7 m at a time along the centreline
		s_idx += 3
		if s_idx >= counts - 4:
			break
		var p: Vector2 = center_pts[s_idx]
		var pn: Vector2 = center_pts[s_idx + 3]
		var dirv := (pn - p)
		if dirv.length() < 0.25:
			continue
		dirv = dirv.normalized()
		var nrm := Vector2(-dirv.y, dirv.x)
		for side in [1.0, -1.0]:
			if rng.randf() < 0.38:
				continue
			var off: float = rng.randf_range(17.0, 33.0)
			var cand: Vector2 = p + nrm * float(side) * off
			if not _near_valid(cand, rng.randf_range(5.8, 7.2)):
				continue
			_place_near(cand, _pick_trackside(), rng.randf_range(0.82, 1.28))
	# 2) infield clumps (same spirit as the original Blender scatter)
	# explicit lists mirror the old (x, y_blender) boxes converted to (x_min, x_max, z_min, z_max)
	var regions := [
		[8.0, 105.0, 33.0, 76.0],
		[60.0, 112.0, 18.0, 34.0],
		[-42.0, 0.0, 30.0, 56.0],
		[20.0, 92.0, 80.0, 88.0],
		[95.0, 150.0, 35.0, 85.0],
	]
	for reg in regions:
		for i in range(16):
			var x := rng.randf_range(reg[0], reg[1])
			var z := rng.randf_range(reg[2], reg[3])
			var cand := Vector2(x, z)
			if not _near_valid(cand, rng.randf_range(5.6, 7.6)):
				continue
			_place_near(cand, _pick_infield(), rng.randf_range(0.80, 1.32))
	# 3) wider site scatter (mixed broadleaf/pine)
	var tries := 0
	while near_count < 165 and tries < 1500:
		tries += 1
		var x := rng.randf_range(-140.0, 200.0)
		var z := rng.randf_range(-115.0, 135.0)
		var cand := Vector2(x, z)
		if not _near_valid(cand, rng.randf_range(6.5, 9.5)):
			continue
		_place_near(cand, _pick_outer(), rng.randf_range(0.82, 1.40))
	# 4) low understory bushes near the track edge
	var placed_bush := 0
	tries = 0
	while placed_bush < 62 and tries < 500:
		tries += 1
		var idx := rng.randi_range(0, counts - 1)
		var p: Vector2 = center_pts[idx]
		var sgn := 1.0 if rng.randf() < 0.5 else -1.0
		var a := rng.randf_range(0.0, TAU)
		var cand := p + Vector2(cos(a), sin(a)) * rng.randf_range(11.5, 21.0)
		if _in_exclusion(cand.x, cand.y) or _dist_to_track(cand) < 11.0:
			continue
		if not _far_from_placed(cand, 3.4):
			continue
		_place_near(cand, "Bush", rng.randf_range(0.75, 1.35))
		placed_bush += 1
	# 5) distant forest belt (hidden on low quality)
	tries = 0
	while far_count < 190 and tries < 1800:
		tries += 1
		var ang := rng.randf_range(0.0, TAU)
		var rad := rng.randf_range(125.0, 265.0)
		var cand := Vector2(30.0 + cos(ang) * rad, 45.0 + sin(ang) * rad * 0.9)
		if _in_exclusion(cand.x, cand.y) or _dist_to_track(cand) < FAR_CLEAR:
			continue
		if not _far_from_placed(cand, 7.5):
			continue
		_place_far(cand, _pick_far(), rng.randf_range(0.95, 1.55))
	_scatter_groups_into_nodes()


func _pick_trackside() -> String:
	var r := rng.randf()
	if r < 0.20: return "Oak_B"
	if r < 0.38: return "Maple"
	if r < 0.52: return "Birch"
	if r < 0.66: return "Cypress"
	if r < 0.78: return "Pine_B"
	if r < 0.90: return "Oak_A"
	return "Bush"


func _pick_infield() -> String:
	var r := rng.randf()
	if r < 0.24: return "Oak_A"
	if r < 0.46: return "Oak_B"
	if r < 0.64: return "Maple"
	if r < 0.76: return "Birch"
	if r < 0.86: return "Pine_B"
	if r < 0.94: return "Cypress"
	return "Bush"


func _pick_outer() -> String:
	var r := rng.randf()
	if r < 0.20: return "Oak_A"
	if r < 0.34: return "Oak_B"
	if r < 0.46: return "Maple"
	if r < 0.54: return "Birch"
	if r < 0.72: return "Pine_A"
	if r < 0.88: return "Pine_B"
	if r < 0.96: return "Cypress"
	return "Bush"


func _pick_far() -> String:
	var r := rng.randf()
	if r < 0.26: return "Pine_A"
	if r < 0.48: return "Pine_B"
	if r < 0.68: return "Cypress"
	if r < 0.84: return "Oak_A"
	if r < 0.94: return "Oak_B"
	return "Maple"


func _tint(proto: String) -> Color:
	# subtle per-instance albedo variation (multiplied by material vertex colour)
	var b := rng.randf_range(0.82, 1.10)
	if proto == "Birch":
		return Color(b * rng.randf_range(0.95, 1.02), b * rng.randf_range(0.96, 1.04), b * rng.randf_range(0.88, 0.98), 1.0)
	if proto.begins_with("Pine") or proto == "Cypress":
		return Color(b * rng.randf_range(0.82, 0.94), b * rng.randf_range(0.92, 1.04), b * rng.randf_range(0.88, 1.00), 1.0)
	if proto == "Bush":
		return Color(b * rng.randf_range(0.88, 1.05), b * rng.randf_range(0.95, 1.06), b * rng.randf_range(0.82, 0.98), 1.0)
	# oak / maple: green with slight golden / olive variation
	return Color(b * rng.randf_range(0.88, 1.06), b * rng.randf_range(0.94, 1.08), b * rng.randf_range(0.80, 0.98), 1.0)


func _make_xform(p: Vector2, scale: float, sink: float) -> Transform3D:
	var yaw := rng.randf_range(0.0, TAU)
	var sx := scale * rng.randf_range(0.90, 1.10)
	var sy := scale * rng.randf_range(0.90, 1.14)
	var sz := scale * rng.randf_range(0.90, 1.10)
	var basis := Basis(Vector3.UP, yaw) * Basis.from_scale(Vector3(sx, sy, sz))
	var gy := _ground_y(p.x, p.y) - sink
	return Transform3D(basis, Vector3(p.x, gy, p.y))


func _add_instance(layer: int, proto: String, p: Vector2, scale: float, sink: float) -> void:
	var mesh := _proto_mesh(proto)
	if mesh == null:
		return
	var xf := _make_xform(p, scale, sink)
	var col := _tint(proto)
	var cs := CHUNK_NEAR if layer == LAYER_NEAR else CHUNK_FAR
	var cell := Vector2i(int(floor((p.x + 300.0) / cs)), int(floor((p.y + 300.0) / cs)))
	var key := "%d|%s|%d|%d" % [layer, proto, cell.x, cell.y]
	if not _groups.has(key):
		_groups[key] = []
	_groups[key].append([xf, col])
	_placed.append(p)


func _place_near(p: Vector2, proto: String, scale: float) -> void:
	_add_instance(LAYER_NEAR, proto, p, scale, 0.28)
	near_count += 1


func _place_far(p: Vector2, proto: String, scale: float) -> void:
	_add_instance(LAYER_FAR, proto, p, scale, 0.55)
	far_count += 1


# --------------------------------------------------------------------------- MultiMesh build

func _scatter_groups_into_nodes() -> void:
	for key in _groups.keys():
		var parts: PackedStringArray = String(key).split("|")
		var layer := int(parts[0])
		var proto := parts[1]
		var mesh := _proto_mesh(proto)
		var arr: Array = _groups[key]
		if mesh == null or arr.is_empty():
			continue
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.use_colors = true
		mm.mesh = mesh
		mm.instance_count = arr.size()
		for i in range(arr.size()):
			mm.set_instance_transform(i, arr[i][0])
			mm.set_instance_color(i, arr[i][1])
		var mmi := MultiMeshInstance3D.new()
		mmi.name = "%s_%s_%s_%s" % ["Near" if layer == LAYER_NEAR else "Far", proto, parts[2], parts[3]]
		mmi.multimesh = mm
		mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if layer == LAYER_NEAR else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mmi.extra_cull_margin = 8.0
		add_child(mmi)
		chunk_count += 1
		if layer == LAYER_NEAR:
			near_chunks.append(mmi)
		else:
			far_chunks.append(mmi)


func _apply_chunk_quality() -> void:
	# 0 = high, 1 = medium, 2 = low
	var near_range := 520.0
	var far_visible := true
	var near_shadow := true
	if _quality == 1:
		near_range = 300.0
		far_visible = true
		near_shadow = true
	elif _quality >= 2:
		near_range = 165.0
		far_visible = false
		near_shadow = false
	for c in near_chunks:
		var mmi := c as MultiMeshInstance3D
		mmi.visibility_range_end = near_range
		mmi.visibility_range_end_margin = 30.0
		mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if near_shadow else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for c in far_chunks:
		var mmi := c as MultiMeshInstance3D
		mmi.visible = far_visible
		mmi.visibility_range_end = 760.0 if _quality == 0 else 460.0
		mmi.visibility_range_end_margin = 60.0
		mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF


func set_quality(level: int) -> void:
	_quality = level
	_apply_chunk_quality()


func stats() -> Dictionary:
	return {
		"near": near_count, "far": far_count, "chunks": chunk_count,
		"protos": _protos.size(), "proto_tris": tris_total,
	}
