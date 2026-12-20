"""Environment renders of Racer3D Raceway (EEVEE, physical sky + sun).

    /Applications/Blender.app/Contents/MacOS/Blender -b --python blender/render_track.py
"""
import bpy
import os
from math import radians
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RENDERS = os.path.join(ROOT, "renders")
os.makedirs(RENDERS, exist_ok=True)


def look_at(ob, target):
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def setup_world():
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = -0.15
    ee = scene.eevee
    ee.taa_render_samples = 48
    try:
        ee.use_raytracing = True
        ee.ray_tracing_method = "SCREEN"
        ee.ray_tracing_options.resolution_scale = "2"
        ee.ray_tracing_options.trace_max_roughness = 0.5
        ee.use_shadows = True
        ee.shadow_ray_count = 2
        ee.shadow_step_count = 8
        ee.use_fast_gi = True
        ee.fast_gi_distance = 8.0
    except Exception as e:
        print("eevee option:", e)

    w = bpy.data.worlds.new("SkyWorld")
    scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = -0.06
    mr.inputs["From Max"].default_value = 0.65
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    e = ramp.color_ramp.elements
    e[0].position = 0.0
    e[0].color = (0.62, 0.72, 0.82, 1.0)
    e[1].position = 1.0
    e[1].color = (0.10, 0.27, 0.62, 1.0)
    mid = ramp.color_ramp.elements.new(0.22)
    mid.color = (0.36, 0.55, 0.80, 1.0)
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    # Generated Z is in 0..1 for background directions (0.5 = horizon)
    mr.inputs["From Min"].default_value = 0.47
    mr.inputs["From Max"].default_value = 0.90
    nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.15
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # sun lamp
    ld = bpy.data.lights.new("Sun", "SUN")
    ld.energy = 4.6
    ld.color = (1.0, 0.94, 0.84)
    ld.angle = radians(1.6)
    sun = bpy.data.objects.new("Sun", ld)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (radians(90.0 - 30.0), 0.0, radians(-150.0))
    return scene


def render_cam(scene, name, loc, target, lens=35, res=(1600, 900)):
    scene.render.resolution_x, scene.render.resolution_y = res
    cam = bpy.data.objects.get("TrackCam")
    if cam is None:
        cd = bpy.data.cameras.new("TrackCam")
        cam = bpy.data.objects.new("TrackCam", cd)
        scene.collection.objects.link(cam)
    cam.data.lens = lens
    cam.data.sensor_width = 36
    cam.data.clip_end = 2500.0
    cam.location = Vector(loc)
    look_at(cam, target)
    scene.camera = cam
    scene.render.filepath = os.path.join(RENDERS, name)
    bpy.ops.render.render(write_still=True)
    print("[render_track] wrote", scene.render.filepath)


def main():
    bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "track.blend"))
    scene = setup_world()
    render_cam(scene, "track_aerial_start.png", (-92.0, 86.0, 58.0), (8.0, -22.0, 0.0), lens=34, res=(1600, 900))
    render_cam(scene, "track_trackside_start.png", (-58.0, 16.5, 4.4), (8.0, -6.0, 2.2), lens=30, res=(1600, 900))
    render_cam(scene, "track_turn1.png", (168.0, 26.0, 9.0), (108.0, -44.0, 0.0), lens=38, res=(1600, 900))
    render_cam(scene, "track_chicane.png", (66.0, -46.0, 11.0), (2.0, -86.0, 0.0), lens=34, res=(1600, 900))
    render_cam(scene, "track_overview.png", (40.0, 235.0, 150.0), (25.0, -45.0, 0.0), lens=42, res=(1600, 900))
    render_cam(scene, "track_pitlane.png", (-38.0, -11.2, 1.9), (24.0, -15.5, 2.6), lens=28, res=(1600, 900))


if __name__ == "__main__":
    main()
