"""Run by scripts/check_gui.sh in a real Blender window: progress and cancelling."""

import importlib
import os
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

import bpy

MODULE = "bl_ext.user_default.asset_importer"
PACK = os.environ["PACK"]
DIST = Path(__file__).resolve().parent.parent / "dist"
out = Path(tempfile.mkdtemp(dir=DIST))
jobs = importlib.import_module(MODULE + ".jobs")
ops = bpy.ops.asset_importer


def workers():
    found = []
    for entry in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            if b"brush_worker.py" in entry.read_bytes():
                found.append(entry)
        except OSError:
            pass
    return found


def leftovers():
    return list(out.rglob("*.tmp*")) + list(Path(tempfile.gettempdir()).glob("asset_importer_*"))


def shot(name):
    window = bpy.context.window_manager.windows[0]
    area = next(a for a in window.screen.areas if a.type == "VIEW_3D")
    area.spaces[0].show_region_ui = True
    region = next(r for r in area.regions if r.type == "UI")
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=1)
        bpy.ops.screen.screenshot(filepath=str(DIST / name))


def select(count):
    state = bpy.context.window_manager.asset_importer
    for item in state.items:
        item.selected = item.category in ("Buttons", "Folds_Wrinkles")[:count]
    return sum(i.selected for i in state.items)


def scenario():
    prefs = bpy.context.preferences.addons[MODULE].preferences
    prefs.library_path, prefs.output_path = PACK, str(out)
    ops.scan()
    shot("gui_1_ready.png")
    yield

    # Cancel while the second file is being built: the first one is kept.
    total = select(2)
    start = time.time()
    ops.import_selected()
    assert time.time() - start < 0.5, "starting must not block"
    assert not ops.import_selected.poll() and not ops.scan.poll()
    seen, ticks = [], 0
    while jobs.current.counts.total() == 0:
        seen.append(jobs.current.factor)
        ticks += 1
        yield
    while jobs.current.factor * total < jobs.current.counts.total() + 2:
        seen.append(jobs.current.factor)
        yield
    assert seen == sorted(seen) and len(set(seen)) > 4, seen
    assert ticks > 5, "interface must keep running"
    shot("gui_2_running.png")
    assert workers()
    start = time.time()
    ops.cancel()
    print(f"cancel took {time.time() - start:.2f}s, {ticks} ticks in the first file")
    assert jobs.current is None and jobs.last.cancelled
    yield
    assert not workers() and not leftovers(), leftovers()
    files = [f.stem for f in out.rglob("*.blend")]
    assert len(files) == 1, files
    shot("gui_3_cancelled.png")
    yield

    # Resume, and open another file meanwhile: the import goes on.
    ops.import_selected()
    while jobs.current.factor < 0.6:
        yield
    bpy.ops.wm.read_homefile()
    yield
    assert jobs.current, "opening a file must not stop the import"
    while jobs.current:
        yield
    print("summary:", jobs.last.summary())
    assert jobs.last.counts.total() == total and not jobs.last.counts["FAILED"]
    assert jobs.last.counts["EXISTS"] and jobs.last.counts["ADDED"]
    assert len(list(out.rglob("*.blend"))) == 2
    shot("gui_4_done.png")
    yield

    # Disabling the add-on mid-import stops the worker.
    bpy.ops.preferences.addon_refresh()
    prefs = bpy.context.preferences.addons[MODULE].preferences
    prefs.library_path = PACK
    ops.scan()
    select(1)
    bpy.context.window_manager.asset_importer.overwrite = True
    ops.import_selected()
    while not workers():
        yield
    bpy.ops.preferences.addon_disable(module=MODULE)
    yield
    assert not workers() and not leftovers()


def finish(ok):
    shutil.rmtree(out, ignore_errors=True)
    (DIST / "gui_result").write_text("OK" if ok else "FAILED")
    print("GUI OK" if ok else "GUI FAILED", flush=True)
    bpy.ops.wm.quit_blender()


# Screenshots need the panel in the tab that is open by default.
panel = importlib.import_module(MODULE + ".ui").ASSETIMPORTER_PT_main
bpy.utils.unregister_class(panel)
panel.bl_category, panel.bl_order = "Item", -1
bpy.utils.register_class(panel)

steps = scenario()
deadline = time.time() + 150


def drive():
    try:
        if time.time() > deadline:
            raise TimeoutError("gui test took too long")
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
