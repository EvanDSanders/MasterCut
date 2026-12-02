# Animation frame crop offsets

Specification for reading the animation PNGs written by `tools/render_animation_frames.py`
into `src/UI/Resources/Animation/`.

## Files

| File | Content |
| --- | --- |
| `<Frame>.Main.png` | Composited render (compositor output `OutMain`, Filmic). RGBA. |
| `<Frame>.Mask.png` | Mask render (compositor output `OutMask`, Raw view transform). RGBA. |

`<Frame>` is the Blender frame number zero-padded to 4 digits (`0086`).
A Mask file exists only for frames where the scene property `MaskOnScene` is `True`.
A Main file exists for every rendered frame.

## Cropping

Every image is **cropped**: fully empty rows and columns on each side were removed.
The PNG's own size is therefore the *cropped* size, not the frame size.
To place it, you must use the offsets below. Do not assume the image fills the frame.

- Main: a pixel is content when alpha > 0.
- Mask: a pixel is content when alpha > 0 and any of R, G, B is above 1/255 (lower values are dither noise).

## Metadata

Each PNG has a `tEXt` chunk with keyword `CropOffsets`. The value is the `repr()` of a Python dict.
Parse it with `ast.literal_eval`, never `eval`.

```python
{'frame': 86, 'kind': 'Main', 'full_width': 600, 'full_height': 600,
 'left': 93, 'top': 0, 'right': 70, 'bottom': 16,
 'width': 437, 'height': 584, 'empty': False}
```

| Key | Type | Meaning |
| --- | --- | --- |
| `frame` | int | Blender frame number. |
| `kind` | str | `'Main'` or `'Mask'`. |
| `full_width`, `full_height` | int | Size of the uncropped render. Identical for every frame of a given run. |
| `left`, `top`, `right`, `bottom` | int | Pixels trimmed from each side. All >= 0. |
| `width`, `height` | int | Size of this PNG (`full_width - left - right`, `full_height - top - bottom`). |
| `empty` | bool | `True` when the frame had no content. |

Coordinates use image convention: origin top-left, x right, y down.

## Placing a frame

The cropped image's top-left corner sits at `(left, top)` inside the full frame:

```
full_x = left + x_in_png
full_y = top  + y_in_png
```

To rebuild the full frame, paste the PNG at `(left, top)` on a transparent
`full_width` x `full_height` canvas (Main) or a black opaque canvas (Mask).

Main and Mask of the same frame have **different** offsets. Always use each file's own
dict. To combine them, convert both to full-frame coordinates first.

## Empty frames

When `empty` is `True` the PNG is a single transparent 1x1 pixel and the offsets are
`left=0, top=0, right=full_width-1, bottom=full_height-1`. Treat it as "draw nothing".

## Reading

Pillow:

```python
import ast
from PIL import Image

im = Image.open(path)
meta = ast.literal_eval(im.text["CropOffsets"])
pos = (meta["left"], meta["top"])
```

Qt / PySide6:

```python
import ast
from PySide6.QtGui import QImage

img = QImage(path)
meta = ast.literal_eval(img.text("CropOffsets"))
pos = (meta["left"], meta["top"])
```

## Rules for consumers

- Missing `CropOffsets`, or a PNG whose size differs from `width` x `height`: treat the file as invalid, do not guess.
- Do not rescale the cropped image unless you scale the offsets and `full_*` by the same factor.
- Do not rename or re-encode the files without preserving the `tEXt` chunk.
