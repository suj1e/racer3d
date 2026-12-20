"""Render crisp typography to transparent RGBA PNGs using Blender + EEVEE.

Used by gen_textures.py for tyre sidewall lettering and other decal strips.
Run inside Blender (see gen_textures.py).
"""
import bpy
import os

FONT_DIN_COND = "/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf"
FONT_DIN_ALT = "/System/Library/Fonts/Supplemental/DIN Alternate Bold.ttf"
FONT_AVENIR_COND = "/System/Library/Fonts/Avenir Next Condensed.ttc"
FONT_AVENIR = "/System/Library/Fonts/Avenir Next.ttc"
FONT_MENLO = "/System/Library/Fonts/Menlo.ttc"


def render_text_line(text, out_path, width_px, height_px, font_path=FONT_DIN_COND,
                     text_height=0.62, align="CENTER", spacing=1.0, weight_offset=(0.0, 0.0),
                     shear=0.0):
    """Render one line of text, white with alpha, filling a width_px x height_px canvas.

    text_height is the font size as a fraction of the canvas height.
    """
    scene = bpy.context.scene
    # fresh scene for each render keeps material, fonts and camera isolated
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = width_px
    scene.render.resolution_y = height_px
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    try:
        scene.eevee.taa_render_samples = 16
    except Exception:
        pass

    aspect = width_px / height_px
    cam_data = bpy.data.cameras.new("TexCam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = aspect
    cam = bpy.data.objects.new("TexCam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = (0.0, 0.0, 5.0)
    cam.rotation_euler = (0.0, 0.0, 0.0)
    scene.camera = cam

    font = bpy.data.fonts.load(font_path)
    curve = bpy.data.curves.new("TextCurve", type="FONT")
    curve.body = text
    curve.font = font
    curve.align_x = align
    curve.align_y = "CENTER"
    curve.size = text_height * 1.32
    curve.space_character = spacing
    curve.shear = shear
    curve.resolution_u = 8
    obj = bpy.data.objects.new("TextObj", curve)
    scene.collection.objects.link(obj)
    obj.location = (weight_offset[0], weight_offset[1], 0.0)

    mat = bpy.data.materials.new("TextMat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    curve.materials.append(mat)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    scene.render.filepath = out_path
    bpy.ops.render.render(write_still=True)
    return out_path


if __name__ == "__main__":
    import sys
    out = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "/tmp/text_test.png"
    render_text_line("RACER3D SPORT   265/35 R19   94Y", out, 1600, 180)
    print("wrote", out)
