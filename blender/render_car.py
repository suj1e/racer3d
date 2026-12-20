"""Studio beauty renders of the Racer3D hero car (EEVEE with raytracing).

    /Applications/Blender.app/Contents/MacOS/Blender -b --python blender/render_car.py
"""
import bpy
import os
import sys
from math import radians
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RENDERS = os.path.join(ROOT, "renders")
os.makedirs(RENDERS, exist_ok=True)


def look_at(ob, target):
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def add_area(name, loc, target, power, size, size_y=None, color=(1, 1, 1)):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = power
    ld.color = color
    ld.shape = "RECTANGLE" if size_y else "SQUARE"
    ld.size = size
    if size_y:
        ld.size_y = size_y
    ob = bpy.data.objects.new(name, ld)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    look_at(ob, target)
    return ob


def setup_studio(dark=True):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1440
    scene.render.resolution_y = 810
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = 0.15
    ee = scene.eevee
    ee.taa_render_samples = 96
    try:
        ee.use_raytracing = True
        ee.ray_tracing_method = "SCREEN"
        ee.ray_tracing_options.resolution_scale = "1"
        ee.ray_tracing_options.trace_max_roughness = 0.6
        ee.use_shadows = True
        ee.shadow_ray_count = 2
        ee.shadow_step_count = 8
        ee.use_fast_gi = True
    except Exception as e:
        print("eevee option:", e)

    # world: dark studio gradient
    w = bpy.data.worlds.new("StudioWorld")
    scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.012, 0.013, 0.016, 1.0) if dark else (0.35, 0.37, 0.4, 1.0)
    bg.inputs["Strength"].default_value = 1.0
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # floor: dark satin concrete
    bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0.0))
    floor = bpy.context.object
    floor.name = "StudioFloor"
    m = bpy.data.materials.new("StudioFloorMat")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.028, 0.029, 0.032, 1.0)
    b.inputs["Roughness"].default_value = 0.34
    b.inputs["Metallic"].default_value = 0.0
    try:
        b.inputs["Coat Weight"].default_value = 0.5
        b.inputs["Coat Roughness"].default_value = 0.12
    except Exception:
        pass
    floor.data.materials.append(m)

    # lights
    add_area("Key", (4.2, 4.6, 3.6), (0.2, 0.4, 0.55), 750, 4.0, 2.4, (1.0, 0.95, 0.88))
    add_area("Fill", (-4.8, 3.0, 2.2), (0.0, 0.4, 0.5), 260, 3.0, 2.0, (0.80, 0.86, 1.0))
    add_area("Rim", (-2.2, -5.2, 2.6), (0.0, -0.4, 0.7), 850, 3.6, 0.9, (1.0, 0.97, 0.93))
    add_area("Top", (0.0, 0.2, 4.6), (0.0, 0.2, 0.5), 520, 4.2, 2.6, (0.96, 0.97, 1.0))
    add_area("KickFront", (0.5, 6.0, 0.6), (0.0, 0.0, 0.45), 160, 2.8, 0.8, (1.0, 0.93, 0.85))
    return scene


def render_cam(scene, name, loc, target, lens=58, res=(1440, 810)):
    scene.render.resolution_x, scene.render.resolution_y = res
    cam = bpy.data.objects.get("RenderCam")
    if cam is None:
        cd = bpy.data.cameras.new("RenderCam")
        cam = bpy.data.objects.new("RenderCam", cd)
        scene.collection.objects.link(cam)
    cam.data.lens = lens
    cam.data.sensor_width = 36
    cam.location = Vector(loc)
    look_at(cam, target)
    scene.camera = cam
    scene.render.filepath = os.path.join(RENDERS, name)
    bpy.ops.render.render(write_still=True)
    print("[render_car] wrote", scene.render.filepath)


def main():
    bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "car.blend"))
    scene = setup_studio(dark=True)
    # hide wheels? none. ensure car visible
    render_cam(scene, "car_hero_front.png", (4.35, 5.1, 1.50), (0.05, 0.15, 0.58), lens=62, res=(1600, 900))
    render_cam(scene, "car_hero_rear.png", (-4.3, -5.2, 1.62), (0.0, -0.1, 0.63), lens=62, res=(1600, 900))
    render_cam(scene, "car_side.png", (7.6, 0.05, 1.05), (0.0, 0.0, 0.60), lens=72, res=(1600, 900))
    render_cam(scene, "car_detail_wheel.png", (2.75, 2.6, 0.62), (0.78, 1.30, 0.42), lens=85, res=(1280, 800))
    render_cam(scene, "car_detail_front.png", (1.55, 4.25, 0.82), (0.05, 2.02, 0.50), lens=85, res=(1280, 800))
    render_cam(scene, "car_front.png", (0.0, 6.6, 0.95), (0.0, 0.8, 0.58), lens=78, res=(1440, 810))


if __name__ == "__main__":
    main()
