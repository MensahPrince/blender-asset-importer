"""Run by scripts/check_images.sh in a real Blender window: image brushes, by sculpting."""

import importlib
import os
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

import bpy
import numpy as np

MODULE = "bl_ext.user_default.asset_importer"
DIST = Path(__file__).resolve().parent.parent / "dist"
IMAGES = Path(os.environ["IMAGES"])
PACK = os.environ.get("PACK")
jobs = importlib.import_module(MODULE + ".jobs")
ops = bpy.ops.asset_importer
tmp = Path(tempfile.mkdtemp(dir=DIST))


def view():
    window = bpy.context.window_manager.windows[0]
    area = next(a for a in window.screen.areas if a.type == "VIEW_3D")
    region = next(r for r in area.regions if r.type == "WINDOW")
    return bpy.context.temp_override(window=window, area=area, region=region), region


def setup():
    override, _ = view()
    with override:
        bpy.ops.object.select_all(action="SELECT")
        bpy.ops.object.delete()
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=160, y_subdivisions=160, size=6)
        bpy.ops.view3d.view_axis(type="TOP")
        bpy.context.space_data.region_3d.view_perspective = "ORTHO"


def mode(name):
    override, _ = view()
    with override:
        bpy.ops.object.mode_set(mode=name)


class NotReady(Exception):
    """Blender has not finished loading the asset library."""


def heights(file, name, library="Asset Importer"):
    """Activate the brush from the asset library, as the asset shelf does, and stroke."""
    override, region = view()
    with override:
        result = bpy.ops.brush.asset_activate(
            asset_library_type="CUSTOM",
            asset_library_identifier=library,
            relative_asset_identifier=f"{file}/Brush/{name}",
        )
        if result != {"FINISHED"}:
            raise NotReady(f"{name}: {result}")
        brush = bpy.context.tool_settings.sculpt.brush
        assert brush.name == name, (brush.name, name)
        mesh = bpy.context.object.data
        x, y = region.width / 2, region.height / 2
        points = [(x, y), (x + 100, y)] if brush.stroke_method == "ANCHORED" else [(x, y)]
        stroke = [
            {"name": "", "location": (0, 0, 0), "mouse": p, "mouse_event": p,
             "pressure": 1.0, "size": 100, "x_tilt": 0, "y_tilt": 0, "time": i / 10,
             "is_start": i == 0}
            for i, p in enumerate(points)
        ]
        bpy.ops.sculpt.brush_stroke(stroke=stroke, mode="NORMAL")
        bpy.ops.object.mode_set(mode="OBJECT")
        co = np.empty(len(mesh.vertices) * 3, np.float32)
        mesh.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3).copy()
        flat = co.copy()
        flat[:, 2] = 0
        mesh.vertices.foreach_set("co", flat.ravel())
        bpy.ops.object.mode_set(mode="SCULPT")
    return co, brush


def wait_listed(file):
    """Wait until Blender lists the new assets, refreshing once as a user would."""
    with bpy.data.libraries.load(str(next(p for p in tmp.rglob("*.blend") if p.name == file))) as (src, _dst):
        name = src.brushes[0]
    for attempt in range(200):
        try:
            heights(file, name)
            print(f"listed after {attempt} ticks")
            return
        except NotReady as ex:
            print("not ready:", ex)
        except RuntimeError as ex:
            if "No asset found" not in str(ex):
                raise
        if attempt == 60:
            window = bpy.context.window_manager.windows[0]
            for area in window.screen.areas:
                for region in area.regions:
                    with bpy.context.temp_override(window=window, area=area, region=region):
                        if bpy.ops.asset.library_refresh.poll():
                            print("refreshing in", region.type)
                            bpy.ops.asset.library_refresh()
                            break
        for area in bpy.context.window_manager.windows[0].screen.areas:
            area.tag_redraw()
        yield
    raise AssertionError("brush never listed")


checked = []


def run(folder, preset="STAMP", mid=False):
    mode("OBJECT")
    yield
    prefs = bpy.context.preferences.addons[MODULE].preferences
    state = bpy.context.window_manager.asset_importer
    out = tmp / f"out_{preset}_{mid}_{Path(folder).name}"
    libraries = bpy.context.preferences.filepaths.asset_libraries
    for library in [lib for lib in libraries if lib.name == "Asset Importer"]:
        libraries.remove(library)
    state.asset_type = "IMAGE"
    state.preset, state.mid_grey, state.overwrite = preset, mid, False
    prefs.library_path, prefs.output_path = str(folder), str(out)
    ops.scan()
    if not checked:  # Adding a library from sculpt mode is refused.
        checked.append(True)
        mode("SCULPT")
        try:
            ops.import_selected()
        except RuntimeError as ex:
            assert "Object Mode" in str(ex), ex
        else:
            raise AssertionError("must not add a library in sculpt mode")
        mode("OBJECT")
    ops.import_selected()
    while jobs.current:
        yield
    mode("SCULPT")
    yield from wait_listed(next(out.glob("*.blend")).name)
    return out, {f.name for f in out.glob("*.blend")}


def scenario():
    setup()
    state = bpy.context.window_manager.asset_importer
    out, files = yield from run(IMAGES)
    names = {i.name for i in state.items}
    print("found", sorted(names))
    assert not names & {"brick_normal", "rock_color", "thumb"}, names
    assert "dup" in names and len([i for i in state.items if i.name == "dup"]) == 1
    assert next(i for i in state.items if i.name == "dup").path.endswith(".tif")
    low = {i.name for i in state.items if i.low_precision}
    assert {"f_jpg", "f_bmp", "f_tga", "f_webp", "f_png8", "f_psd8", "f_tif8"} <= low, low
    assert not low & {"f_tif16", "f_psd16", "f_png16"}, low
    print("summary", jobs.last.summary())
    assert jobs.last.counts["FAILED"] == 4, jobs.last.counts  # broken, junk, 2 blank
    (file,) = files
    good = sorted(names - {"broken", "junk", "blank", "blank_clear"})
    reference = None
    for name in good:
        co, brush = heights(file, name)
        z = co[:, 2]
        assert z.max() > 0.01 and z.min() > -1e-4, (name, z.max(), z.min())
        if name.startswith("f_"):
            # Every format must sculpt the same shape.
            reference = z if reference is None else reference
            error = np.abs(z - reference).max() / reference.max()
            print(f"{name}: peak {z.max():.4f}, differs {error:.3%}")
            assert error < 0.03, (name, error)
        if name.startswith("wide"):
            # Principal axes, as the stroke rotates the image.
            raised = co[z > 1e-2][:, :2]
            low_axis, high_axis = np.linalg.eigvalsh(np.cov(raised.T))
            ratio = (high_axis / low_axis) ** 0.5
            print(name, "aspect", round(float(ratio), 2))
            assert 2.5 < ratio < 5
        if name.startswith("shape_"):
            share = (z > z.max() / 2).sum() / max((z != 0).sum(), 1)
            print(name, "raised share", round(float(share), 2))
            assert share > 0.5
        yield
    yield

    out, files = yield from run(IMAGES, mid=True)
    print("mid-grey", jobs.last.summary())
    (file,) = files
    for name in ("mid_ramp", "shape_black", "shape_white", "wide", "shape_psd"):
        co, _ = heights(file, name)
        z = co[:, 2]
        print(f"mid {name}: {z.min():.3f} to {z.max():.3f}")
        if name == "mid_ramp":
            assert abs(z.min() + z.max()) < 0.1 * z.max()
        elif name == "wide":
            assert z.max() > 0.1 and z.min() < -0.1
        else:  # No pit around a transparent shape.
            assert z.max() > 0.1 and z.min() > -0.02
    yield

    size = max(f.stat().st_size for f in out.glob("*.blend"))
    print(f"packed size {size / 1e6:.1f} MB")

    out, files = yield from run(IMAGES, preset="STROKE")
    (file,) = files
    co, brush = heights(file, "f_tif16")
    assert brush.stroke_method == "SPACE" and brush.texture_slot.use_rake
    assert co[:, 2].max() > 0.01
    yield

    if PACK:
        # Everything in the pack belongs to its blend file.
        prefs = bpy.context.preferences.addons[MODULE].preferences
        prefs.library_path = PACK
        ops.scan()
        assert len(state.items) == 0, [i.name for i in state.items][:5]

        # And brushes imported from that file sculpt too.
        mode("OBJECT")
        yield
        state.asset_type = "BRUSH"
        prefs.output_path = str(tmp / "pack")
        libraries = bpy.context.preferences.filepaths.asset_libraries
        for library in [lib for lib in libraries if lib.name == "Asset Importer"]:
            libraries.remove(library)
        ops.scan()
        for item in state.items:
            item.selected = item.category == "Buttons"
        ops.import_selected()
        while jobs.current:
            yield
        assert jobs.last.counts["ADDED"] == 10, jobs.last.summary()
        mode("SCULPT")
        yield from wait_listed(next((tmp / "pack").glob("*.blend")).name)
        (file,) = [f.name for f in (tmp / "pack").glob("*.blend")]
        for item in [i for i in state.items if i.selected]:
            co, brush = heights(file, item.name)
            z = co[:, 2]
            print(f"pack {item.name}: {z.min():.3f} to {z.max():.3f}")
            assert np.abs(z).max() > 0.005 and len(np.unique(z.round(4))) > 50
            yield


def finish(ok):
    shutil.rmtree(tmp, ignore_errors=True)
    (DIST / "gui_result").write_text("OK" if ok else "FAILED")
    print("IMAGES OK" if ok else "IMAGES FAILED", flush=True)
    bpy.ops.wm.quit_blender()


steps = scenario()


def drive():
    try:
        next(steps)
        return 0.05
    except StopIteration:
        finish(True)
    except BaseException:
        traceback.print_exc()
        sys.stderr.flush()
        finish(False)
    return None


bpy.app.timers.register(drive, first_interval=2.0, persistent=True)
