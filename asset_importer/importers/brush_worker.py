"""Runs in a background Blender: packs brushes of one blend file, or
made from images, into one category file.

A separate process keeps the user's open file untouched and frees the memory of
the packed textures. `bpy.data.temp_data()` is not an alternative: Blender 5.1
drops brush textures when writing from it.

Reads a JSON job from the path after "--" and prints tagged JSON lines: progress, then
one result per brush.
"""

import json
import os
import shutil
import sys
from pathlib import Path

import bpy
import numpy as np

TAG = "@ASSET_IMPORTER@"
SPACE_MARGIN = 200 * 1024 * 1024


def report(name, error=""):
    # ASCII JSON, so it survives any console encoding.
    print("\n" + TAG + json.dumps({"name": name, "error": error}), flush=True)


def progress(factor, text):
    print("\n" + TAG + json.dumps({"progress": factor, "text": text}), flush=True)


def images_of(brush):
    textures = (brush.texture, brush.mask_texture)
    return [t.image for t in textures if t and t.type == "IMAGE"]


def set_preview(brush, file):
    image = bpy.data.images.load(file)
    try:
        pixels = [0.0] * len(image.pixels)
        image.pixels.foreach_get(pixels)
        preview = brush.preview_ensure()
        preview.image_size = image.size[:]
        preview.image_pixels_float.foreach_set(pixels)
    finally:
        bpy.data.images.remove(image)


def set_preview_pixels(brush, pixels):
    """Use the image itself as thumbnail, fitted into a square."""
    height, width = pixels.shape[:2]
    side = max(height, width)
    size = 256
    steps = ((np.arange(size) + 0.5) * side / size).astype(int)
    rows, cols = steps - (side - height) // 2, steps - (side - width) // 2
    inside = ((rows >= 0) & (rows < height))[:, None] & ((cols >= 0) & (cols < width))
    result = pixels[rows.clip(0, height - 1)][:, cols.clip(0, width - 1)].copy()
    result[..., :3] *= result[..., 3:]
    result[~inside] = 0.0
    result[..., 3] = 1.0
    preview = brush.preview_ensure()
    preview.image_size = size, size
    preview.image_pixels_float.foreach_set(result.clip(0, 1).astype(np.float32).ravel())


def read_pixels(image):
    width, height = image.size
    if not width or not height:
        raise ValueError("cannot read image")
    pixels = np.empty(width * height * 4, np.float32)
    if len(image.pixels) != pixels.size:
        raise ValueError("cannot read image")
    image.pixels.foreach_get(pixels)
    return pixels.reshape(height, width, 4)


def bake(name, pixels, background):
    """Flatten transparency and pad to a square."""
    height, width = pixels.shape[:2]
    rows = cols = max(height, width)
    canvas = np.full((rows, cols, 4), background, np.float32)
    y, x = (rows - height) // 2, (cols - width) // 2
    alpha = pixels[..., 3:]
    if pixels[..., :3].max() < 0.01:  # The shape is only in the alpha channel.
        colour = np.ones_like(pixels[..., :3])
    else:
        colour = pixels[..., :3]
    canvas[y : y + height, x : x + width, :3] = colour * alpha + background * (1 - alpha)
    canvas[..., 3] = 1.0
    image = bpy.data.images.new(name, cols, rows, float_buffer=True, is_data=True)
    image.pixels.foreach_set(canvas.ravel())
    image.update()
    return image


def create(item, job):
    """Make a brush from an image."""
    image = bpy.data.images.load(item["image"])
    # Other color spaces would change the heights.
    image.colorspace_settings.name = "Non-Color"
    pixels = read_pixels(image)
    height, width = pixels.shape[:2]
    colour, alpha = pixels[..., :3], pixels[..., 3]
    transparent = alpha.min() < 0.99
    if not transparent and np.ptp(colour) < 0.002:
        raise ValueError("image is blank")
    if transparent and colour.max() < 0.01 and np.ptp(alpha) < 0.002:
        raise ValueError("image is blank")

    brush = bpy.data.brushes.new(item["name"], mode="SCULPT")
    if brush.name != item["name"]:
        raise ValueError("brush name is too long")
    set_preview_pixels(brush, pixels)
    mid = job["mid_grey"]
    square = width == height
    # Padding keeps proportions. Texture scale cannot: Blender 5.1 applies it twice.
    if not square or (transparent and (mid or colour.max() < 0.01)):
        image = bake(item["name"], pixels, 0.5 if mid else 0.0)
    elif image.has_data:
        image.buffers_free()  # Only the file itself is needed from here.

    texture = bpy.data.textures.new(item["name"], "IMAGE")
    texture.image = image
    brush.texture = texture
    slot = brush.texture_slot
    slot.map_mode = "AREA_PLANE"
    # Subtracted by Blender, so this makes mid-grey flat.
    brush.texture_sample_bias = 0.5 if mid else 0.0
    brush.sculpt_brush_type = "DRAW"
    brush.curve_distance_falloff_preset = "CONSTANT"
    if job["preset"] == "STROKE":
        brush.stroke_method = "SPACE"
        brush.spacing = 30
        brush.strength = 0.3
        slot.use_rake = True
    else:
        brush.stroke_method = "ANCHORED"
        brush.strength = 0.5


def prepare(item, job):
    """Pack and mark one brush. Returns the number of textures it must keep."""
    if "image" in item:
        create(item, job)
    brush = bpy.data.brushes.get(item["name"])
    if brush is None:
        raise ValueError("brush not found in file")
    images = images_of(brush)
    for image in images:
        if image is None:
            raise ValueError("texture has no image")
        if image.packed_file is None:
            path = bpy.path.abspath(image.filepath)
            if image.source == "FILE" and not os.path.isfile(path):
                raise ValueError(f"missing texture {path}")
            image.pack()
            if image.packed_file is None:
                raise ValueError(f"could not pack {image.name}")
    brush.asset_mark()
    brush.asset_data.catalog_id = job["catalog"]
    if item["preview"]:
        set_preview(brush, item["preview"])
    return len(images)


def verify(file, expected):
    """Raise unless every brush in the file is complete and self-contained."""
    bpy.ops.wm.read_homefile(use_factory_startup=True, use_empty=True)
    with bpy.data.libraries.load(str(file), link=True, assets_only=True) as (src, dst):
        dst.brushes = list(src.brushes)
    found = {brush.name: brush for brush in dst.brushes if brush}
    if found.keys() != expected.keys():
        raise ValueError("verification failed: brushes missing from the packed file")
    for name, count in expected.items():
        images = images_of(found[name])
        if len(images) != count or any(
            i is None or not i.packed_file or not i.packed_file.size for i in images
        ):
            raise ValueError(f"verification failed: {name} lost its texture")


def build(job):
    target = Path(job["target"])
    target.parent.mkdir(parents=True, exist_ok=True)
    if job["blend"]:
        bpy.ops.wm.open_mainfile(
            filepath=job["blend"], load_ui=False, use_scripts=False
        )
    else:
        bpy.ops.wm.read_homefile(use_factory_startup=True, use_empty=True)
        # Blender only accepts area plane mapping while in sculpt mode.
        bpy.ops.mesh.primitive_plane_add()
        bpy.ops.object.mode_set(mode="SCULPT")

    wanted = {item["name"] for item in job["items"]}
    keep = [name for name in job["existing"] if name not in wanted]
    # Free the names of the brushes that are carried over from the old file.
    bpy.data.batch_remove([b for b in bpy.data.brushes if not job["blend"] or b.name not in wanted])

    pending = {}
    for image in bpy.data.images:
        if image.users and image.source == "FILE" and not image.packed_file:
            pending[bpy.path.abspath(image.filepath)] = None
    used = {
        bpy.path.abspath(i.filepath)
        for b in bpy.data.brushes
        for i in images_of(b)
        if i
    }
    needed = sum(os.path.getsize(p) for p in pending if p in used and os.path.isfile(p))
    files = {item["image"] for item in job["items"] if "image" in item}
    needed += sum(os.path.getsize(p) for p in files if os.path.isfile(p))
    needed += SPACE_MARGIN + (target.stat().st_size if target.exists() else 0)
    free = shutil.disk_usage(target.parent).free
    if needed > free:
        raise ValueError(
            f"not enough disk space: needs about {needed / 1e9:.1f} GB, "
            f"{free / 1e9:.1f} GB free"
        )

    expected, errors = {}, {}
    for i, item in enumerate(job["items"]):
        progress(0.1 + 0.4 * i / len(job["items"]), "packing textures")
        try:
            expected[item["name"]] = prepare(item, job)
        except Exception as ex:  # Keep going after one bad brush.
            errors[item["name"]] = str(ex) or type(ex).__name__
    # A failed replacement must not remove the version already in the library.
    keep += [name for name in errors if name in job["existing"]]
    bpy.data.batch_remove([b for b in bpy.data.brushes if b.name in errors])
    done = list(expected)

    if done:
        if keep:
            with bpy.data.libraries.load(str(target)) as (_src, dst):
                dst.brushes = list(keep)
            for name, brush in zip(keep, dst.brushes):
                if brush is None or brush.name != name:
                    raise ValueError(f"could not carry over {name}")
                expected[name] = len(images_of(brush))
        brushes = {bpy.data.brushes[name] for name in expected}
        temp = Path(job["temp"])
        progress(0.5, "writing file")
        bpy.data.libraries.write(str(temp), brushes, fake_user=True, compress=True)
        progress(0.8, "checking file")
        verify(temp, expected)
        # Release the file before moving it, which Windows requires.
        bpy.ops.wm.read_homefile(use_factory_startup=True, use_empty=True)
        os.replace(temp, target)
    return done, errors


def main():
    with open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8") as file:
        job = json.load(file)
    try:
        done, errors = build(job)
    except Exception as ex:  # Nothing was moved into the asset folder.
        for item in job["items"]:
            report(item["name"], str(ex) or type(ex).__name__)
        return
    for name in done:
        report(name)
    for name, error in errors.items():
        report(name, error)


main()
