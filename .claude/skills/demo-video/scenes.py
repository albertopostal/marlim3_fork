# flake8: noqa: F821 - it runs inside the app, which gives it the names it does not define (remote.py)
# Run in the app after director.py: one generator per scene, named sc_<scene>, in the order of script.FIVE.
import shutil
from PySide6.QtWidgets import QCheckBox, QLineEdit, QMessageBox, QScrollArea, QSlider, QTableView, QTableWidget

SUBSEA = MODELS + "subsea/subsea-shutdown.mr3"
CURVE = "Hydrate curve - illustrative"


def tab(): return w.current_tab()
def results(): return w.results
def part(name): return pt(button_of(name, results()))  # Trends, Profiles, 3D ...
def view(name): return pt(tab().view_buttons[name])  # of the model
def shown(cls, root=None): return next(x for x in (root or results().ws).findChildren(cls) if x.isVisible())
def job(): return tab().runs.current_job()
def ended(): return job() is not None and job().state not in ("running", "queued", "starting")


def accessory(pointer):
    """The symbol of an accessory on the drawing of the line."""
    from marlim3_ui.ui.overview.xy_view import AccessoryIcon
    v = tab().xy.xy.plot
    for i in v.scene().items():
        if isinstance(i, AccessoryIcon) and i.accessory.pointer.startswith(pointer):
            p = v.mapToGlobal(v.mapFromScene(i.scenePos())); return p.x() * SCALE, p.y() * SCALE
    raise LookupError(pointer)


def prepare_library():
    """Illustrative profiles: a temperature of the sea and a hydrate curve."""
    w.show_page("library")
    for kind, name, ys, vs in (
            ("temperature", "Sea in summer - illustrative", [0, -50, -200, -500, -1000, -2000], [26, 24, 16, 8, 4.5, 4]),
            ("hydrate", CURVE, [2, 6, 10, 14, 18, 21, 23], [14, 22, 36, 60, 110, 190, 300])):
        w.library.show_tab(kind); e = w.library.profiles[kind].editor
        e.new_btn.click(); e.name.setText(name); e.table.set_points(ys, vs); e.save_btn.click()
    w.library.show_tab("temperature"); w.library.profiles["temperature"].editor.new_btn.click()


def frame_line():
    s = tab().xy.split; s.setSizes([int(sum(s.sizes()) * .74), int(sum(s.sizes()) * .26)]); tab().xy.xy.fit()


def edit_row(name, value):
    v = tab().table.findChild(QTableView); m = v.model()
    row = next(i for i in range(m.rowCount()) if str(m.index(i, 0).data()).lower().startswith(name))
    yield from click(cell(v, row, 1), n=2, after=.5); yield from key("a", ("Control_L",))
    yield from typ(value, .18); yield from wait(.3); yield from key("Return")


# ---- the model

def sc_open():
    warp(1100, 1000); yield from wait(.3)
    cap("Start page", "Recent models, ready-made demos and the engine, one click away"); yield from say("open")
    yield from wait(4.6)
    r = w.start.recent
    it = next(r.item(i) for i in range(r.count()) if "subsea" in str([r.item(i).data(k) for k in (*range(20), *range(256, 264))]))
    yield from click(item(r, it), 1.0, after=.2)
    if tab() is None or tab().path is None: yield from click(item(r, it), .2, after=.2, n=2)
    yield from wait(.4); frame_line(); mark("opened"); yield from wait(1.4)


def sc_flow():
    frame_line(); cap("Flowline", "Click equipment on the line: the tree, the editor and the help follow")
    yield from say("flow1"); mark("click")
    yield from click(accessory("/master1"), after=1.2); yield from click(accessory("/chokeSup"), after=1.2)
    zoom(union(rect(tab().tree), rect(tab().table), rect(tab().inspector))); yield from click(accessory("/pig"), after=1.2)
    cap("Editing", "Units beside names, help from the schema, and undo for every change"); yield from say("flow2")
    tab().docs.select("/productionFluid/0"); yield from wait(.6)
    yield from edit_row("api", "28"); yield from wait(1.2)
    yield from key("z", ("Control_L",)); yield from said(); zoom(None); yield from wait(.8)


def sc_views():
    cap("Ducts", "The whole line as a table, beside its drawing"); yield from say("views1")
    yield from click(view("ducts")); yield from said()
    cap("Cross-sections", "Layers drawn to scale, with their heat transfer"); yield from say("views2"); yield from click(view("sections"), after=.8)
    v = shown(QTableView, tab().views.currentWidget())
    yield from click(cell(v, 2, 1), after=1.0); yield from click(cell(v, 3, 1), after=1.0); yield from said()
    cap("Fluids", "Every fluid, its options and where it is used"); yield from say("views3"); yield from click(view("fluids"), after=1.3)
    cap("Transients", "Everything that changes over time, one chart per unit"); yield from click(view("transients"), after=1.6)
    cap("Output", "Choose profile instants, trend points and variables"); yield from click(view("output"), after=1.4)
    cap("Text", "The JSON itself, with folding, search and help"); yield from say("views4"); yield from click(view("text"), after=2)


def sc_errors():
    cap("Problems", "A wrong reference is caught before you run"); yield from say("errors1"); yield from click(view("ducts"), after=.6)
    v = shown(QTableView, tab().views.currentWidget()); m = v.model()
    col = next(i for i in range(m.columnCount()) if "cross" in str(m.headerData(i, Qt.Orientation.Horizontal)).lower())
    yield from click(cell(v, 2, col), n=2, after=.4); yield from key("a", ("Control_L",)); yield from typ("99", .2)
    yield from key("Return"); yield from wait(.6)
    yield from key("j", ("Control_L",)); yield from wait(1); w.bottom.show_problems(); yield from wait(.2); mark("typed")
    zoom([60, 900, 1760, 1312]); yield from move(pt(w.bottom, .3, .45)); yield from said(.8)
    cap("Problems", "Undo, and the error is gone"); yield from say("errors2"); yield from key("z", ("Control_L",))
    yield from wait(1.8); zoom(None); yield from key("j", ("Control_L",)); yield from wait(.8)


# ---- the run

def before_run():
    """A take of the run starts from the model as it was, without results."""
    shutil.rmtree(SUBSEA[:-4], ignore_errors=True)
    tab().show_view("overview"); frame_line(); tab().docs.select("/productionFluid/0"); warp(790, 1130)


def sc_run():
    cap("Run", "Edit, run, and let it save for you from now on  ·  new"); yield from say("run1")
    yield from edit_row("api", "22"); yield from wait(.4)
    yield from click(pt(w.command_bar.run_btn, .35, .5), after=.2)
    yield from until(lambda: isinstance(QApplication.activeModalWidget(), QMessageBox), 10); box = QApplication.activeModalWidget()
    yield from wait(.6); zoom(rect(box, 260)); yield from said(-2.2)
    tick = box.findChild(QCheckBox); yield from click(pt(tick, 0, .5, dx=10), after=.9)
    yield from said(.1); yield from click(pt(box.button(QMessageBox.StandardButton.Save)), after=.5); zoom(None)
    cap("Run", "One click starts the engine, straight from the open model"); yield from say("run2"); mark("running")
    yield from wait(1.2); yield from click(pt(w.activity.buttons["results"]), after=1.0); yield from click(part("Trends"), after=1.0)
    yield from said()


def sc_wait():
    mark("begin"); yield from until(ended, 1500); yield from wait(4)


# ---- the results

def sc_profiles():
    from marlim3_ui.ui.results_page import ProfilesView
    cap("Profiles", "Drag the instant and the whole line follows"); yield from say("prof"); yield from click(part("Profiles"), after=1.0)
    s = shown(ProfilesView).slider; mark("drag"); yield from drag(handle(s, 0), handle(s, .55), 4.2); yield from said()


def share_of(view, t):
    """How far along the slider of ``view`` the instant ``t`` is."""
    case = view.page.results.selected()[0]; times = view.page.store.profiles(case, "production").times
    return next(i for i, x in enumerate(times) if x >= t - 5) / (len(times) - 1)


def settle(slider, share):
    """The last steps of a drag that stopped short of ``share``."""
    aim = round(share * slider.maximum())
    while slider.value() != aim: slider.setValue(slider.value() + (1 if aim > slider.value() else -1)); yield from wait(.12)


def pick(p, words, title):
    """Finds a variable of the production line by its name and draws it alone."""
    box = p.boxes["production"]; f = next(x for x in box.findChildren(QLineEdit) if x.isVisible())
    yield from click(pt(f, .5, .5), after=.2); yield from key("a", ("Control_L",)); yield from typ(words, .08); yield from wait(.3)
    v = box.variables; it = next(v.item(i) for i in range(v.count()) if title in v.item(i).text())
    v.scrollToItem(it); yield from click(item(v, it), after=.4)



def sc_calculated():
    from marlim3_ui.core import calculated as calc
    from marlim3_ui.ui.calculated import CalculationsDialog, library_folder
    from marlim3_ui.ui.results_page import ProfilesView
    p = shown(ProfilesView); calc.save(library_folder(), []); options = button_of("Options", results())
    cap("Calculated variables  ·  new", "Hydrate subcooling, from a hydrate curve of the library"); yield from say("calc1")
    yield from click(pt(options), after=.7)
    yield from click(pt(p.calculated.hydrate), after=.5); yield from key("Down"); yield from wait(.3); yield from key("Return"); yield from wait(.5)
    yield from click(pt(options), after=.4); yield from pick(p, "hydr", "Hydrate"); yield from said()
    s = p.slider; now = s.value() / max(1, s.maximum())
    cap("Calculated variables  ·  new", "Above zero, the line is where hydrates can form"); yield from say("calc2")
    yield from drag(handle(s, now), handle(s, .02), 1.0); mark("subcooling"); yield from drag(handle(s, .02), handle(s, share_of(p, 19990)), 3.0)
    yield from drag(handle(s, share_of(p, 19990)), handle(s, share_of(p, 35400)), 3.6); yield from said(.8)
    cap("Calculated variables  ·  new", "Write your own over the variables of the results"); yield from say("calc3")
    yield from click(pt(options), after=.5); yield from click(pt(p.calculated.button), after=.2)
    yield from until(lambda: isinstance(QApplication.activeModalWidget(), CalculationsDialog), 10); d = QApplication.activeModalWidget()
    yield from wait(.5); zoom(rect(d, 40)); yield from click(pt(d.add_btn), after=.4); mark("typing")
    yield from typ("Mixture velocity", .055); yield from click(pt(d.unit), after=.1); yield from typ("m/s", .1)
    yield from click(pt(d.expression, .3, .3), after=.1)

    def insert(name):
        it = next(d.variables.item(i) for i in range(d.variables.count()) if d.variables.item(i).text().startswith(name))
        yield from click(item(d.variables, it), n=2, after=.35)
    yield from insert("Gas superficial velocity"); yield from typ(" + ", .1); yield from insert("Liquid superficial velocity")
    cap("Calculated variables  ·  new", "Checked as you type, and drawn like any other"); yield from say("calc4"); yield from wait(1.4)
    yield from click(pt(d.box.button(d.box.StandardButton.Save)), after=.4); zoom(None)
    if button_of("Options", results()).isVisible() and p.calculated.isVisible(): yield from click(pt(options), after=.4)
    yield from pick(p, "mixt", "Mixture"); mark("mixture"); s = p.slider
    yield from drag(handle(s, s.value() / max(1, s.maximum())), handle(s, .02), 1.8); yield from said(1.2)


def sc_pt():
    from marlim3_ui.ui.results_pt import PTProfilesView
    cap("pT profiles", "Pressure against temperature, with the hydrate curve"); yield from say("pt"); yield from click(part("pT profiles"), after=.8)
    s = shown(PTProfilesView).slider; mark("curve")
    yield from drag(handle(s, s.value() / max(1, s.maximum())), handle(s, share_of(shown(PTProfilesView), 35400)), 3.4)
    yield from settle(s, share_of(shown(PTProfilesView), 35400)); yield from said(.9)


# ---- 3D

def scene3d():
    from marlim3_ui.ui.results_3d import FlowSceneView
    return shown(FlowSceneView)


def bar3d():
    return shown(QSlider, scene3d().time)


def share_at(t):
    times = scene3d().found.profiles.times
    return next(i for i, x in enumerate(times) if x >= t - 5) / (len(times) - 1)


def controls(): return next(a for a in scene3d().split.findChildren(QScrollArea) if a.isVisible())


def sc_geometry():
    cap("3D  ·  new", "The line follows the ducts of the model: well, annulus, flowline and riser"); yield from say("geo1")
    yield from click(part("3D"), after=1.4); v = scene3d(); c = v.canvas
    mark("orbit"); yield from drag(pt(c, .42, .55), pt(c, .60, .47), 2.6); yield from drag(pt(c, .60, .45), pt(c, .43, .52), 2.6); yield from said()
    cap("3D  ·  new", "Production unit, water and formation, shown or hidden"); yield from say("geo2")
    parts = list(v.parts.values()); area = controls(); edge = pt(area, .012, .5); yield from move(edge, .7)  # beside the list, which would turn instead
    area.verticalScrollBar().setSingleStep(24)
    while area.verticalScrollBar().value() < area.verticalScrollBar().maximum() - 2 and time.time() < voice["until"]:
        yield from wheel(edge, 1)
    yield from click(pt(parts[0], 0, .5, dx=10), after=1.0); yield from click(pt(parts[2], 0, .5, dx=10), after=.9)
    yield from click(pt(parts[2], 0, .5, dx=10), after=.5)
    cap("3D  ·  new", "The rock comes from the model, or from your own choice")
    for turn in ("Down", "Down"):
        yield from click(pt(v.rocks), after=.4); yield from key(turn); yield from wait(.25); yield from key("Return"); yield from wait(1.2)
    yield from said(.2); v.rocks.setCurrentIndex(0); yield from wait(.8)


def before_equipment():
    v = scene3d(); controls().verticalScrollBar().setValue(0); v.fittings.scrollToTop(); bar3d().setValue(0); v.go("overview")
    for name in list(v.parts)[:1]: v.parts[name].setChecked(True)


def sc_equipment():
    before_equipment(); v = scene3d(); s = bar3d()
    lift = next(v.fittings.item(i) for i in range(v.fittings.count()) if v.fittings.item(i).text().startswith("GLV"))
    cap("3D  ·  new", "Lift gas in the annulus, and what each piece of equipment is doing"); yield from say("kit1")
    yield from click(item(v.fittings, lift), after=1.0); mark("open"); zoom(union(rect(v.canvas), rect(v.fittings))); yield from said(.6)
    cap("3D  ·  new", "After the shutdown: valve closed, pump off, no gas"); yield from say("kit2")
    yield from drag(handle(s, s.value() / max(1, s.maximum())), handle(s, share_at(9000)), 2.4)
    yield from settle(s, share_at(9000)); mark("closed"); yield from wait(1.6)
    yield from move(item(v.fittings, v.fittings.item(1)), .8); yield from said(.5); zoom(None); yield from wait(.6)


def before_pig():
    bar3d().setValue(round(share_at(9000) * bar3d().maximum())); scene3d().time.play(False)


def sc_pig():
    v = scene3d(); s = bar3d(); trip = v.found.trips[0]; times = v.found.profiles.times
    when = lambda length: next(t for t in times if trip.at(t)[1] >= length)  # the hand follows it, as playing is too quick for it
    cap("3D  ·  new", "The pig on its way, estimated from the recorded velocities"); yield from say("pig1")
    yield from click(pt(v.view_buttons["line"]), after=.4)
    yield from drag(handle(s, s.value() / max(1, s.maximum())), handle(s, share_at(21000)), 1.4)
    yield from settle(s, share_at(21000)); mark("travel")
    yield from drag(handle(s, share_at(21000)), handle(s, share_at(when(5440))), 6.0); yield from wait(.2)
    yield from click(pt(v.view_buttons["riser"]), after=.6); yield from say("pig2"); mark("riser")
    yield from drag(handle(s, s.value() / s.maximum()), handle(s, share_at(when(6949))), 4.6); yield from settle(s, share_at(when(6949)))
    yield from said(.3); yield from click(pt(v.view_buttons["overview"]), after=2.0)


# ---- the rest

def before_sweep():
    w.open_path(MODELS + "VFP-parallel/VFP-parallel.mr3"); shutil.rmtree(MODELS + "VFP-parallel/VFP-parallel", ignore_errors=True)


def sc_sweep():
    cap("Parametrization / VFP", "Type a series such as 1000:6000:1000 to fill a sweep"); yield from say("vfp1")
    w.show_page("generator"); w.generator.show_tab("vfp"); yield from wait(1.0)
    t = next(x for x in w.generator.findChildren(QTableWidget) if x.isVisible())
    yield from click(cell(t, 0, 0), n=2, after=.3); yield from key("a", ("Control_L",)); yield from typ("1000:6000:1000", .09); yield from wait(.3)
    yield from key("Return"); mark("typed"); yield from said(.4); yield from key("s", ("Control_L",)); yield from wait(.6)
    cap("Parametric analysis", "Run every combination, then plot the family of curves"); yield from say("vfp2")
    yield from click(pt(w.command_bar.run_btn, .35, .5), after=.8); yield from until(ended, 60); yield from wait(.4)
    yield from click(pt(w.activity.buttons["results"]), after=.6); yield from click(part("Parametric analysis"), after=.8); mark("curves"); yield from wait(2.2)


def before_batch():
    shutil.rmtree(MODELS + "batch/results", ignore_errors=True)
    for name in (10, 20, 30): shutil.rmtree(MODELS + f"batch/separator-{name}", ignore_errors=True)
    w.show_page("simulation"); w.simulation.batch_panel.vm.add([MODELS + "batch"])


def sc_batch():
    page = w.simulation; panel = page.batch_panel; jobs = w.svc.jobs.jobs; before = len(jobs)
    cap("Simulation", "Batch runs, their status and the engine log as a readable report"); yield from say("batch"); yield from wait(1.0)
    yield from click(pt(panel.run_batch_btn), after=.6)
    mark("ran"); yield from until(lambda: len(jobs) >= before + 3 and all(j.state == "completed" for j in list(jobs.values())[-3:]), 40)
    yield from wait(.6); yield from click(cell(page.table, 0, 0), after=1.0); yield from move(pt(page.log_view, .5, .5)); yield from said(1.4)


def sc_compare():
    from PySide6.QtWidgets import QTabBar
    from marlim3_ui.ui.results_page import ProfilesView
    cap("Multiple results", "Several cases on the same chart"); yield from say("compare")
    yield from click(pt(w.activity.buttons["results"]), after=.6); bar = shown(QTabBar, results())
    r = bar.tabRect(1).center(); p = bar.mapToGlobal(r); yield from click((p.x() * SCALE, p.y() * SCALE), after=.7)
    edit = shown(QLineEdit); yield from click(pt(edit), after=.2); yield from typ(MODELS + "batch", .035); yield from key("Return"); yield from wait(.9)
    yield from click(part("Profiles"), after=1.0); mark("chart"); yield from said(.2); yield from wait(1.6)


def sc_library():
    cap("Library", "Ambient and hydrate profiles, for one model or many"); yield from say("lib"); yield from click(pt(w.activity.buttons["library"]), after=.8)
    saved = w.library.profiles["temperature"].editor.saved; yield from click(item(saved, saved.item(0)), after=1.6)
    bar = w.library.tabs.tabBar(); p = bar.mapToGlobal(bar.tabRect(2).center()); yield from click((p.x() * SCALE, p.y() * SCALE), after=.7)
    saved = w.library.profiles["hydrate"].editor.saved; yield from click(item(saved, saved.item(0)), after=1.0); yield from said()
    cap("Tools", "Converters from Marlim 2 and FLOWedit, and to TPL/PPL"); yield from say("tools")
    yield from click(pt(w.activity.buttons["tools"]), after=1.0); yield from said(.7)


def sc_look():
    cap("Command palette", "Every action is a few keystrokes away"); yield from say("look1")
    yield from key("p", ("Control_L", "Shift_L")); yield from wait(.7); yield from typ("light", .12); yield from wait(.6); yield from key("Return"); yield from wait(.5)
    mark("light"); cap("Your way", "Light, dark or high contrast"); yield from click(pt(w.activity.buttons["models"]), after=1.6); yield from said()
    cap("Your way", "English or Portuguese, switched live"); yield from say("look2"); yield from key("p", ("Control_L", "Shift_L"))
    yield from wait(.5); yield from typ("portug", .1); yield from wait(.5); yield from key("Return"); yield from wait(.4); mark("portuguese"); yield from wait(2.4)
