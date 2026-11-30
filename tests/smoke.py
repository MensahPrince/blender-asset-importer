"""Run by scripts/check.sh inside Blender, against an isolated profile."""

import os
import resource
import shutil
import tempfile
import time
from pathlib import Path

import bpy

MODULE = "bl_ext.user_default.asset_importer"
state = bpy.context.window_manager.asset_importer
prefs = bpy.context.preferences.addons[MODULE].preferences
ops = bpy.ops.asset_importer


def make_pack(root):
    for sub in ("Icons", "Textures/Alphas/Wood"):
        (root / sub).mkdir(parents=True)
    brushes = set()
    for name in ("Bark_01", "Bark_02", "Draw"):
        brush = bpy.data.brushes.new(name, mode="SCULPT")
        brush.strength = 0.25
        brushes.add(brush)
        if name == "Draw":
            continue
        image = bpy.data.images.new(name, 8, 8)
        # Asymmetric icon, red on the bottom row, to catch flipped previews.
        image.pixels = [1, 0, 0, 1] * 8 + [0, 0, 1, 1] * 56
        for path in (f"Icons/{name}.png", f"Textures/Alphas/Wood/{name.lower()}_height.png"):
            image.filepath_raw, image.file_format = str(root / path), "PNG"
            image.save()
        texture = bpy.data.textures.new(name, "IMAGE")
        texture.image = image
        brush.texture = texture
    bpy.data.libraries.write(str(root / "pack.blend"), brushes, path_remap="RELATIVE_ALL")
    bpy.data.batch_remove([*brushes, *bpy.data.textures, *bpy.data.images])


def inspect(file):
    with bpy.data.libraries.load(str(file), assets_only=True, link=True) as (src, dst):
        dst.brushes = list(src.brushes)
    infos = {}
    for brush in dst.brushes:
        assert brush.asset_data and brush.use_paint_sculpt
        image = brush.texture.image
        assert image.packed_file and image.packed_file.size, brush.name
        size = tuple(brush.preview.image_size)
        pixel = tuple(round(v) for v in brush.preview.image_pixels_float[:4])
        catalog = str(brush.asset_data.catalog_id)
        infos[brush.name] = catalog, size, pixel, round(brush.strength, 3)
    # Decode one texture to prove the packed data is usable.
    assert image.size[0] and len(image.pixels) and image.has_data
    for library in list(bpy.data.libraries):
        bpy.data.libraries.remove(library)
    return infos


def bind():
    global state, prefs
    state = bpy.context.window_manager.asset_importer
    prefs = bpy.context.preferences.addons[MODULE].preferences


def import_():
    start = time.time()
    ops.import_selected()
    print(f"import took {time.time() - start:.1f}s")


def check(out):
    files = sorted(out.rglob("*.blend"))
    assert not list(out.rglob("*.tmp*"))
    ids = {
        line.split(":")[0]
        for line in (out / "blender_assets.cats.txt").read_text().splitlines()
        if line.count(":") == 2
    }
    infos = {}
    for file in files:
        infos |= inspect(file)
    assert all(info[0] in ids for info in infos.values())
    size = sum(f.stat().st_size for f in files)
    print(f"{len(infos)} brushes in {len(files)} files, {size / 1e6:.1f} MB")
    return files, infos


def snapshot():
    return {b.name for b in bpy.data.brushes}, len(bpy.data.images)


libraries = bpy.context.preferences.filepaths.asset_libraries
user_library = next(lib for lib in libraries if lib.name == "User Library")
try:
    ops.scan()
except RuntimeError as ex:
    assert "valid source folder" in str(ex)
else:
    raise AssertionError("scan without a folder must fail")
assert not ops.import_selected.poll()

with tempfile.TemporaryDirectory() as tmp:
    root, out, default = Path(tmp) / "pack", Path(tmp) / "out", Path(tmp) / "default"
    make_pack(root)
    prefs.library_path = str(root)
    good = ((8, 8), (1, 0, 0, 1), 0.25)

    # No asset folder set: goes to Blender's default one.
    user_library.path = str(default)
    default.mkdir()
    foreign = default.parent / "foreign"  # The user's own file, kept as is.
    foreign.write_text("mine")
    shutil.copy(foreign, default / "Wood.blend")
    count = len(libraries)
    ops.scan()
    assert [i.name for i in state.items] == ["Bark_01", "Bark_02"]  # No "Draw".
    before = snapshot()
    import_()
    assert snapshot() == before
    assert (default / "Wood.blend").read_text() == "mine"
    (default / "Wood.blend").unlink()
    files, infos = check(default)
    assert [f.name for f in files] == ["pack - pack - Wood.brushes.blend"]
    assert not [p for p in default.iterdir() if p.is_dir()]  # No subfolders.
    assert {i[1:] for i in infos.values()} == {good} and len(infos) == 2
    assert len(libraries) == count

    # Asset folder set: used instead, and registered once. Import one brush, then
    # merge the second into the same file.
    prefs.output_path = str(out)
    state.items[1].selected = False
    import_()
    assert set(check(out)[1]) == {"Bark_01"}
    assert len(libraries) == count + 1
    ops.select(value=True)
    import_()
    files, infos = check(out)
    assert set(infos) == {"Bark_01", "Bark_02"}, infos
    assert {i[1:] for i in infos.values()} == {good}, infos
    assert len(libraries) == count + 1

    # Nothing new: file untouched. Replacing one keeps the other.
    stamp = files[0].stat().st_mtime_ns
    ops.import_selected()
    assert files[0].stat().st_mtime_ns == stamp
    state.overwrite = True
    state.items[1].selected = False
    ops.import_selected()
    assert files[0].stat().st_mtime_ns > stamp
    assert set(check(out)[1]) == {"Bark_01", "Bark_02"}

    # A failing replacement (missing texture) must not remove the old version.
    ops.select(value=True)
    (root / "Textures/Alphas/Wood/bark_02_height.png").unlink()
    ops.import_selected()
    assert set(check(out)[1]) == {"Bark_01", "Bark_02"}

    # Even when the asset folder is the pack folder, next to icons and alphas.
    shutil.copy(files[0], root)
    ops.scan()
    assert len(state.items) == 2, [i.path for i in state.items]

    # Our own output is never picked up as a source.
    prefs.library_path = tmp
    ops.scan()
    assert len(state.items) == 2, [i.path for i in state.items]

    # Source deleted: the library is complete, and importing again fails cleanly.
    shutil.rmtree(root)
    assert {i[1:] for i in check(out)[1].values()} == {good}
    ops.import_selected()
    assert {i[1:] for i in check(out)[1].values()} == {good}

with tempfile.TemporaryDirectory() as tmp:
    # Importing while the pack itself is the open file.
    root, out = Path(tmp) / "pack", Path(tmp) / "out"
    make_pack(root)
    bpy.ops.wm.open_mainfile(filepath=str(root / "pack.blend"))
    bind()
    prefs.library_path, prefs.output_path = str(root), str(out)
    ops.scan()
    import_()
    assert len(check(out)[1]) == 2
    bpy.ops.wm.read_homefile()
    bind()
    state.overwrite = False

if os.environ.get("PACK"):
    # In dist/ rather than /tmp, which may be held in memory.
    dist = Path(__file__).resolve().parent.parent / "dist"
    with tempfile.TemporaryDirectory(dir=dist) as tmp:
        prefs.library_path, prefs.output_path = os.environ["PACK"], tmp
        ops.scan()
        expected = {i.name for i in state.items}
        import_()
        _, infos = check(Path(tmp))
        assert set(infos) == expected, expected - set(infos)
        print("preview sizes", {i[1] for i in infos.values()})
        peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        print(f"peak worker memory {peak / 1024:.0f} MB")

bpy.ops.preferences.addon_disable(module=MODULE)
assert not hasattr(bpy.types.WindowManager, "asset_importer")
assert bpy.ops.preferences.addon_enable(module=MODULE) == {"FINISHED"}
print("SMOKE OK")
