"""MasterCut animation frame renderer (Blender 5.x).

Adds a "MasterCut" tab to the 3D Viewport sidebar (N menu) that renders each
played frame as <Frame>.Main.png / <Frame>.Mask.png (4-digit zero padded) into
OUT_DIR. Every image is cropped to its visible pixels and the trimmed offsets
are stored in the PNG text chunk "CropOffsets" (see anim-frame-offsets.md).

Existing render settings are used as-is; only the engine, the active compositor
Group Output and the view transform are switched, then restored.

Run from the Text Editor, or link it into <config>/scripts/startup/ to register
it on every Blender start.
"""
import os
import struct
import tempfile
import zlib

import bpy
import numpy as np

OUT_DIR = "~/GitProjects/MasterCut/src/UI/Resources/Animation/Idle"
RIM_COLLECTION = "LIU_Rim Light"
VARIANTS = (  # (scene property, subfolder, rim light collection visible)
    ("mastercut_idle", "Idle", False),
    ("mastercut_recording", "Recording", True),
)
META_KEY = "CropOffsets"
MASK_EPS = 1.5 / 255.0  # Mask RGB at or below 1/255 is dither noise, not content
TMP_PATH = os.path.join(tempfile.gettempdir(), "mastercut_render.png")

MODES = (
    ("BOTH_EEVEE", "Main + Mask (EEVEE)", "Render Main and Mask with EEVEE", "Main", "Mask"),
    ("CYCLES_MAIN_EEVEE_MASK", "Main (Cycles) + Mask (EEVEE)", "Render Main with Cycles and Mask with EEVEE", "Main", "Mask"),
    ("CYCLES_MAIN", "Main (Cycles)", "Render Main with Cycles", "Main", None),
    ("EEVEE_MASK", "Mask (EEVEE)", "Render Mask with EEVEE", None, "Mask"),
)
MAIN_ENGINE = {"BOTH_EEVEE": "EEVEE", "CYCLES_MAIN_EEVEE_MASK": "CYCLES", "CYCLES_MAIN": "CYCLES"}


def set_engine(scene, which):
    if which == "CYCLES":
        scene.render.engine = "CYCLES"
        return
    for name in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            scene.render.engine = name
            return
        except TypeError:
            pass
    raise RuntimeError("EEVEE engine not available")


def set_output_node(tree, name):
    node = tree.nodes[name]
    if node.type != "GROUP_OUTPUT":
        raise TypeError(f"{name} is not a Group Output node")
    node.is_active_output = True  # deactivates the other Group Output nodes


def load_pixels(path):
    """Raw (no colour conversion) float RGBA of a rendered PNG, shape (h, w, 4), rows bottom-up."""
    img = bpy.data.images.load(path)
    try:
        img.colorspace_settings.name = "Non-Color"
        img.alpha_mode = "CHANNEL_PACKED"
        w, h = img.size
        buf = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(buf)
    finally:
        bpy.data.images.remove(img)
    return buf.reshape(h, w, 4)


def find_bounds(pixels, kind):
    """(x0, x1, y0, y1) inclusive, rows bottom-up; None when nothing is visible."""
    visible = pixels[..., 3] > 0
    if kind == "Mask":
        visible &= pixels[..., :3].max(axis=2) > MASK_EPS
    rows = np.flatnonzero(visible.any(axis=1))
    if rows.size == 0:
        return None
    cols = np.flatnonzero(visible.any(axis=0))
    return int(cols[0]), int(cols[-1]), int(rows[0]), int(rows[-1])


def add_png_text(path, key, text):
    with open(path, "rb") as f:
        data = f.read()
    body = key.encode("latin-1") + b"\0" + text.encode("latin-1")
    chunk = struct.pack(">I", len(body)) + b"tEXt" + body
    chunk += struct.pack(">I", zlib.crc32(b"tEXt" + body) & 0xFFFFFFFF)
    at = 8 + 25  # PNG signature + IHDR chunk
    with open(path, "wb") as f:
        f.write(data[:at] + chunk + data[at:])


def save_cropped(pixels, kind, frame, path):
    h, w = pixels.shape[:2]
    bounds = find_bounds(pixels, kind)
    if bounds is None:
        crop = np.zeros((1, 1, 4), dtype=np.float32)
        empty = True
        left, right, top, bottom = 0, w - 1, 0, h - 1
    else:
        x0, x1, y0, y1 = bounds
        crop = pixels[y0:y1 + 1, x0:x1 + 1]
        empty = False
        left, right, top, bottom = x0, w - 1 - x1, h - 1 - y1, y0
    ch, cw = crop.shape[:2]
    offsets = {
        "frame": frame,
        "kind": kind,
        "full_width": w,
        "full_height": h,
        "left": left,
        "top": top,
        "right": right,
        "bottom": bottom,
        "width": cw,
        "height": ch,
        "empty": empty,
    }

    img = bpy.data.images.new(f"mastercut_{kind}", cw, ch, alpha=True)
    try:
        img.colorspace_settings.name = "Non-Color"
        img.alpha_mode = "CHANNEL_PACKED"
        img.file_format = "PNG"
        img.pixels.foreach_set(np.ascontiguousarray(crop).ravel())
        img.save(filepath=path)  # bytes are written unchanged
    finally:
        bpy.data.images.remove(img)
    add_png_text(path, META_KEY, repr(offsets))
    return offsets


def render_pass(context, kind, frames, out_dir, step):
    scene = context.scene
    tree = scene.compositing_node_group
    set_output_node(tree, "OutMain" if kind == "Main" else "OutMask")
    scene.view_settings.view_transform = "Raw" if kind == "Mask" else "Filmic"
    written = []
    for frame in frames:
        scene.frame_set(frame)
        if kind == "Mask" and scene.get("MaskOnScene") is not True:
            step()
            continue
        bpy.ops.render.render(write_still=True)  # Render Result has no readable pixels; tmp file is required
        pixels = load_pixels(TMP_PATH)
        path = os.path.join(out_dir, f"{frame:04d}.{kind}.png")
        save_cropped(pixels, kind, frame, path)
        written.append(path)
        step()
    return written


def render_frames(context, mode, frame):
    scene = context.scene
    tree = scene.compositing_node_group
    if tree is None:
        raise RuntimeError("Scene has no compositor node group")
    main_engine = MAIN_ENGINE.get(mode)
    do_main = mode != "EEVEE_MASK"
    do_mask = mode != "CYCLES_MAIN"

    frames = [frame] if frame >= 0 else list(range(scene.frame_start, scene.frame_end + 1, scene.frame_step))
    base_dir = os.path.abspath(os.path.expanduser(OUT_DIR))

    # Selected variants; none selected renders into OUT_DIR with the collection untouched
    variants = [(sub, visible) for prop, sub, visible in VARIANTS if getattr(scene, prop)]
    if not variants:
        variants = [(None, None)]
    rim = bpy.data.collections.get(RIM_COLLECTION)
    if rim is None and variants[0][0] is not None:
        raise RuntimeError(f"Collection '{RIM_COLLECTION}' not found")

    wm = context.window_manager
    total = len(frames) * (do_main + do_mask) * len(variants)
    done = [0]

    def step():
        done[0] += 1
        wm.progress_update(done[0])

    render = scene.render
    if render.image_settings.file_format != "PNG":
        raise RuntimeError("Render output file format must be PNG")
    saved = (
        render.filepath,
        render.use_file_extension,
        scene.render.engine,
        scene.view_settings.view_transform,
        scene.frame_current,
        next((n.name for n in tree.nodes if n.type == "GROUP_OUTPUT" and n.is_active_output), None),
    )
    saved_rim = (rim.hide_viewport, rim.hide_render) if rim else None
    render.filepath = TMP_PATH
    render.use_file_extension = False
    written = []
    wm.progress_begin(0, max(total, 1))
    try:
        for sub, visible in variants:
            out_dir = os.path.join(base_dir, sub) if sub else base_dir
            os.makedirs(out_dir, exist_ok=True)
            if sub:
                rim.hide_viewport = not visible
                rim.hide_render = not visible
            # One pass per kind: engine, output node and transform change once, not per frame
            if do_main:
                set_engine(scene, main_engine)
                written += render_pass(context, "Main", frames, out_dir, step)
            if do_mask:
                set_engine(scene, "EEVEE")
                written += render_pass(context, "Mask", frames, out_dir, step)
    finally:
        wm.progress_end()
        if rim:
            rim.hide_viewport, rim.hide_render = saved_rim
        render.filepath, render.use_file_extension, render.engine, scene.view_settings.view_transform, frame_current, active = saved
        scene.frame_set(frame_current)
        if active:
            set_output_node(tree, active)
    return written


class MASTERCUT_OT_render_frames(bpy.types.Operator):
    bl_idname = "mastercut.render_frames"
    bl_label = "Render MasterCut Frames"
    bl_options = {"REGISTER"}

    mode: bpy.props.EnumProperty(
        name="Mode",
        items=[(m[0], m[1], m[2]) for m in MODES],
        default="BOTH_EEVEE",
    )

    def execute(self, context):
        try:
            written = render_frames(context, self.mode, context.scene.mastercut_frame)
        except Exception as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Wrote {len(written)} files to {os.path.expanduser(OUT_DIR)}")
        return {"FINISHED"}


class MASTERCUT_PT_render(bpy.types.Panel):
    bl_label = "Render Frames"
    bl_idname = "MASTERCUT_PT_render"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "MasterCut"

    def draw(self, context):
        layout = self.layout
        layout.prop(context.scene, "mastercut_frame")
        if context.scene.mastercut_frame < 0:
            layout.label(text="Negative: all played frames")
        box = layout.box()
        box.label(text="Variants")
        for prop, sub, _ in VARIANTS:
            box.prop(context.scene, prop, text=f"Render {sub}")
        for ident, label, *_ in MODES:
            layout.operator(MASTERCUT_OT_render_frames.bl_idname, text=label).mode = ident


CLASSES = (MASTERCUT_OT_render_frames, MASTERCUT_PT_render)


def unregister():
    for cls in reversed(CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass
    for prop in ("mastercut_frame", *(v[0] for v in VARIANTS)):
        if hasattr(bpy.types.Scene, prop):
            delattr(bpy.types.Scene, prop)


def register():
    unregister()  # safe to run repeatedly (Text Editor re-runs, startup)
    bpy.types.Scene.mastercut_frame = bpy.props.IntProperty(
        name="Frame",
        description="Frame to render. Negative renders all played frames",
        default=-1,
    )
    for prop, sub, visible in VARIANTS:
        setattr(bpy.types.Scene, prop, bpy.props.BoolProperty(
            name=f"Render {sub}",
            description=f"Render into Animation/{sub} with {RIM_COLLECTION} {'visible' if visible else 'hidden'}",
            default=False,
        ))
    for cls in CLASSES:
        bpy.utils.register_class(cls)


register()
