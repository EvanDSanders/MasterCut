"""Read an XComposite backing pixmap so an overlapping window cannot enter the clip."""
import os
import sys
import time

from Xlib import X, display, error
from Xlib.ext import composite


def geometry(window_id):
    d = display.Display()
    try:
        if not d.has_extension("Composite"):
            raise RuntimeError("X11 automatic capture requires the Composite extension.")
        w = d.create_resource_object("window", window_id)
        if w.get_attributes().map_state != X.IsViewable:
            raise ValueError("Window is not viewable.")
        g = w.get_geometry()
        return g.width, g.height
    finally:
        d.close()


def capture(spec, sink, stop):
    wid, width, height, fps = spec
    with sink:
        d = display.Display()
        try:
            if sys.byteorder != "little" or d.display.info.image_byte_order != X.LSBFirst:
                raise RuntimeError("This X11 capture backend needs little-endian BGRX pixels.")
            w = d.create_resource_object("window", wid)
            g = w.get_geometry()
            formats = d.display.info.pixmap_formats
            if not any(f.depth == g.depth and f.bits_per_pixel == 32 for f in formats):
                raise RuntimeError("This X11 visual does not provide 32-bit pixel storage.")
            visuals = (v for depth in d.screen().allowed_depths for v in depth.visuals)
            visual_id = w.get_attributes().visual
            visual = next((v for v in visuals if v.visual_id == visual_id), None)
            if not visual or (visual.red_mask, visual.green_mask, visual.blue_mask) != (0xff0000, 0xff00, 0xff):
                raise RuntimeError("Unsupported X11 color masks.")
            errors = []
            def collect(err, request):
                errors.append(err)
                return True
            w.composite_redirect_window(composite.RedirectAutomatic, onerror=collect)
            d.sync()
            if errors:
                raise RuntimeError(f"Cannot redirect this window for isolated capture: {errors[0]}")
            pixmap = w.composite_name_window_pixmap(onerror=collect)
            d.sync()
            if errors:
                raise RuntimeError(f"Cannot acquire window backing pixmap: {errors[0]}")
            deadline = time.monotonic()
            while not stop.is_set():
                g = w.get_geometry()
                if (g.width, g.height) != (width, height) or w.get_attributes().map_state != X.IsViewable:
                    return  # The controller opens a fresh span for restored/resized windows.
                image = pixmap.get_image(g.border_width, g.border_width, width, height, X.ZPixmap, 0xffffffff)
                data = memoryview(image.data)
                if len(data) != width*height*4:
                    raise RuntimeError("Unexpected X11 frame layout.")
                while data and not stop.is_set():
                    data = data[sink.write(data):]
                deadline = max(time.monotonic(), deadline + 1/fps)
                stop.wait(max(0, deadline-time.monotonic()))
        except (error.BadWindow, error.BadDrawable):
            return
        finally:
            d.close()
