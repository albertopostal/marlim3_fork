# flake8: noqa: F821 - it runs inside the app, which gives it the names it does not define (remote.py)
# Run in the app after director.py: one generator per scene, named sc_<scene>, in the order of script.LONG.
import shutil
from pathlib import Path
from PySide6.QtWidgets import (
    QCheckBox, QLineEdit, QListWidget, QMessageBox, QScrollArea, QSlider, QTableView, QTableWidget, QWidget)

# The names that the scenes look for or type, in the language of the film; the texts of the interface come from its own files.
WORDS = {
    "en": dict(
        summary=None,
        subsea="subsea/subsea-shutdown.mr3", simple="simplifiedProduction/simplifiedProduction.mr3", vfp="VFP-parallel/VFP-parallel.mr3",
        pumps="MultiESP/MultiESP.mr3", wells="wells", well="well-1", network="network",
        sea="Sea in summer - illustrative", curve="Hydrate curve - illustrative",
        fluid="/productionFluid/0", pipes="/productionPipe", section="cross", flowline="Flowline", outside="ambienttemp", current="ambientvel", key="roughness",
        table="Time (h)\tBottomhole pressure (bar)\tBottomhole temperature (\u00b0C)",
        pattern=("pattern", "Phase pattern"), subcooling=("hydr", "Hydrate"), erosional=("eros", "Erosional"), wax=("wat", "WAT"),
        flux="Liquid mass flux", density="Liquid density", speed="Liquid superficial velocity",
        separator="separator pressure", folder="separator", light="light", other="portug"),
    "pt": dict(
        summary=[91, 0, 1734, 842],  # the first rows: the engine garbles the accents of the two after them
        subsea="submarino/parada-submarina.mr3", simple="producao-simplificada/producao-simplificada.mr3", vfp="VFP-paralela/VFP-paralela.mr3",
        pumps="MultiBCS/MultiBCS.mr3", wells="pocos", well="poco-1", network="rede",
        sea="Mar no ver\u00e3o - ilustrativo", curve="Curva de hidrato - ilustrativa",
        fluid="/fluidosProducao/0", pipes="/dutosProducao", section="corte", flowline="Flowline", outside="tempexterna", current="velexterna", key="rugosidade",
        table="Tempo (h)\tPress\u00e3o de fundo (bar)\tTemperatura de fundo (\u00b0C)",
        pattern=("arranjo", "rranjo"), subcooling=("hidr", "idrato"), erosional=("eros", "erosional"), wax=("tcd", "TCD"),
        flux="Fluxo m\u00e1ssico de l\u00edquido", density="Massa especifica do liquido", speed="Velocidade superficial do liquido",
        separator="separador pressao", folder="separador", light="claro", other="english"),
}[os.environ["DEMO_LANG"]]
WORDS.update({k: MODELS + WORDS[k] for k in ("subsea", "simple", "vfp", "pumps", "wells")})
SUBSEA, SIMPLE, VFP, WELLS, CURVE = (WORDS[k] for k in ("subsea", "simple", "vfp", "wells", "curve"))
CASES = f"{Path(SIMPLE).parent}/{WORDS['folder']}"  # what the case generator writes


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
            ("temperature", WORDS["sea"], [0, -50, -200, -500, -1000, -2000], [26, 24, 16, 8, 4.5, 4]),
            ("hydrate", CURVE, [2, 6, 10, 14, 18, 21, 23], [14, 22, 36, 60, 110, 190, 300])):
        w.library.show_tab(kind); e = w.library.profiles[kind].editor
        e.new_btn.click(); e.name.setText(name); e.table.set_points(ys, vs); e.save_btn.click()
    w.library.show_tab("temperature"); w.library.profiles["temperature"].editor.new_btn.click()


def frame_line():
    """The drawing of the line large enough, over the ambient chart, and all of it."""
    s = tab().xy.split; s.setSizes([int(sum(s.sizes()) * .74), int(sum(s.sizes()) * .26)]); tab().xy.xy.fit()


def edit_row(name, value):
    v = tab().table.findChild(QTableView); m = v.model()
    row = next(i for i in range(m.rowCount()) if str(m.index(i, 0).data()).lower().startswith(name))
    yield from click(cell(v, row, 1), n=2, after=.5); yield from key("a", ("Control_L",))
    yield from typ(value, .18); yield from wait(.3); yield from key("Return")


class Quiet:
    """Takes the place of QToolTip in the timeline, whose table of changes would cover the picture as the pointer goes by."""
    showText = hideText = staticmethod(lambda *a: None)


def timeline_tips(on):
    from PySide6.QtWidgets import QToolTip
    from marlim3_ui.ui.edit import timeline
    if not on: QToolTip.hideText()
    timeline.QToolTip = QToolTip if on else Quiet


timeline_tips(False)


def dialog():
    """Waits for the window that a command opens over the app: ``d = yield from dialog()``."""
    yield from until(lambda: QApplication.activeModalWidget() is not None, 10); yield from wait(.5); return QApplication.activeModalWidget()


def fill(field, text, gap=.12):
    """Types over what a field has."""
    yield from click(pt(field), n=2, after=.15); yield from key("a", ("Control_L",)); yield from typ(text, gap)


def tab_of(bar, i):
    r = bar.tabRect(i).center(); p = bar.mapToGlobal(r); return p.x() * SCALE, p.y() * SCALE


# ---- a new well

def sc_start():
    for name in (WORDS["well"] + ".mr3", WORDS["well"]):
        p = Path(WELLS) / name; shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
    warp(1100, 1000); yield from wait(.3); cap("Start page", "Recent models, ready-made demos and the engine, one click away"); yield from say("start")
    yield from move(pt(w.start.recent, .3, .3), 1.0); yield from wait(.8); yield from move(pt(w.start.engine_btn), 1.0); yield from said(-.2)
    cap("New model", "A well, a flowline and riser, or a gathering network, from a few numbers"); yield from say("new1")
    yield from click(pt(w.start.new_btn), after=.2); d = yield from dialog(); d.folder.setText(WELLS); mark("form"); zoom(rect(d, 60))
    for i in (1, 2, 0): yield from click(item(d.list, d.list.item(i)), after=1.2)
    cap("New model", "Type in the units you have: they are converted"); yield from say("new2")
    yield from fill(d.fields["staticPressure"].line, "300 bar"); yield from key("Tab"); yield from wait(.9)
    yield from fill(d.fields["tubingDiameter"].line, "5 in"); yield from key("Tab"); yield from said(.3)
    yield from click(pt(d.box.button(d.box.StandardButton.Ok)), after=.4); zoom(None); yield from wait(.4); frame_line(); yield from move(pt(w, .55, .25), .5)


def sc_newrun():
    frame_line(); mark("created"); cap("New model", "Complete, and ready for a steady-state run"); yield from say("new3"); yield from wait(.4); frame_line(); yield from wait(.6)
    yield from move(accessory("/ipr"), .8); yield from said(-.2); yield from say("new4", .2)
    yield from click(pt(w.command_bar.run_btn, .35, .5), after=.3); yield from until(ended, 60); yield from wait(.4)
    yield from click(pt(w.activity.buttons["results"]), after=.7); yield from click(part("Profiles"), after=1.6); mark("results"); yield from said(.8)


# ---- the model

def before_open():
    while w.documents.all_tabs(): w.commands.action("tab.closeCurrent").trigger()
    w.show_page("models"); warp(1100, 1000)


def sc_open():
    yield from wait(.3); cap("Model", "A subsea well with a pump, gas lift, a flowline, a riser and a long shutdown"); yield from say("open")
    r = w.start.recent; yield from wait(.4)
    it = next(r.item(i) for i in range(r.count()) if Path(SUBSEA).stem in str([r.item(i).data(k) for k in (*range(20), *range(256, 264))]))
    yield from click(item(r, it), 1.0, after=.2)
    if tab() is None or tab().path is None: yield from click(item(r, it), .2, after=.2, n=2)
    yield from wait(.4); frame_line(); mark("opened"); yield from said(.8)


def sc_flow():
    frame_line(); cap("Branch", "Click equipment on the line: the tree, the editor and the help follow")
    yield from say("flow1"); mark("click")
    yield from click(accessory("/master1"), after=1.2); yield from click(accessory("/chokeSup"), after=1.2)
    zoom(union(rect(tab().tree), rect(tab().table), rect(tab().inspector))); yield from click(accessory("/pig"), after=1.2)
    cap("Editing", "Units beside names, help from the schema, and undo for every change"); yield from say("flow2")
    tab().docs.select(WORDS["fluid"]); yield from wait(.6)
    yield from edit_row("api", "28"); yield from wait(1.2)
    yield from key("z", ("Control_L",)); yield from said(); zoom(None); yield from wait(.4)
    cap("Timeline", "Every change over simulated time, and the time the run has reached"); yield from say("time"); line = tab().timeline; timeline_tips(True)
    for share in (.12, .36, .56, .74): yield from move(pt(line, share, .62), .8); yield from wait(.7)
    yield from move(pt(line, .8, 4), .5); timeline_tips(False)
    yield from said(.2)


def sc_equip():
    from marlim3_ui.core.equipment_forms import KINDS
    cap("Add equipment", "A form for each of fourteen kinds"); yield from say("equip1"); tab().docs.select(WORDS["pipes"] + "/1"); yield from wait(.5)
    yield from key("a", ("Control_L", "Shift_L")); d = yield from dialog(); zoom(rect(d, 60)); row = {k.key: i for i, k in enumerate(KINDS)}
    for name in ("ipr", "fonteGasLift", "valvula"): yield from click(item(d.list, d.list.item(row[name])), after=.55)
    yield from said(-.1); cap("Add equipment", "Position, values over time and, for a pump, its curve"); yield from say("equip2", .2)
    yield from click(item(d.list, d.list.item(row["bcs"])), after=.8); mark("pump")
    first = next(iter(d.form.fields.values())); yield from fill(first.line, "1500"); yield from key("Tab"); yield from wait(1.6)
    table = d.form.schedule.table; yield from click(cell(table, 0, 1), n=2, after=.2); yield from key("a", ("Control_L",)); yield from typ("55"); yield from key("Return")
    bar = d.area.verticalScrollBar(); bar.setSingleStep(24)
    while bar.value() < bar.maximum() - 2: yield from wheel(pt(d.area, .97, .8), 1, .05)
    yield from said(-.9); yield from click(pt(d.add_btn), after=.3); zoom(None); mark("added"); frame_line(); yield from said(.2); yield from wait(1.3)
    yield from key("z", ("Control_L",)); yield from wait(.6)


def sc_views():
    cap("Steady state", "A short form: what a steady-state run uses"); yield from say("views1"); yield from wait(1.6)
    yield from click(view("steady"), after=.6); mark("steady"); yield from said()
    cap("Ducts", "The whole line as a table, beside its drawing"); yield from say("views2")
    yield from click(view("ducts"), after=.5); mark("ducts"); yield from said(.3)
    cap("Cross-sections", "Layers drawn to scale, with their heat transfer"); yield from say("views3"); yield from click(view("sections"), after=.8)
    v = shown(QTableView, tab().views.currentWidget()); yield from click(cell(v, 2, 1), after=1.0); yield from click(cell(v, 3, 1), after=1.0); yield from said()
    cap("Fluids", "Every fluid, its options and where it is used"); yield from say("views4"); yield from click(view("fluids"), after=1.6)
    cap("Transients", "Every input that changes over time, one chart per unit"); yield from click(view("transients"), after=.5); mark("transients"); yield from wait(1.7)
    cap("Output", "Profile instants, trend points and variables"); yield from click(view("output"), after=1.0); yield from said()
    cap("Summary", "Lengths, volumes and equipment by position"); yield from say("views5"); yield from click(view("summary"), after=2.4)
    cap("Text", "The JSON itself, with folding, search and help"); yield from click(view("text"), after=.5); mark("text"); yield from said(.5)


def only_subsea():
    """For a scene taken again later: the model of the story as it is saved, and no other tab."""
    for t in w.documents.all_tabs():
        while t.is_dirty_now() and t is tab() and w.commands.action("edit.undo").isEnabled(): w.commands.action("edit.undo").trigger()
    if any(str(t.path) != SUBSEA for t in w.documents.all_tabs()):
        while w.documents.all_tabs(): w.commands.action("tab.closeCurrent").trigger()
    w.open_path(SUBSEA)


def row_with(text, col):
    """The table that has this value in this column, and its row."""
    return next((t, r) for t in tab().findChildren(QTableView) if t.isVisible()
                for r in range(t.model().rowCount()) if str(t.model().index(r, col).data()) == text)


def before_walls(): only_subsea(); tab().show_view("sections")


def sc_walls():
    cap("Cross-sections", "Every layer to scale, with its material, thickness and heat transfer"); yield from say("walls1")
    t, row = row_with("corte3", 2); yield from wait(.6); yield from click(cell(t, row, 2), after=1.6); mark("layers")
    yield from move(pt(tab(), .12, .5), 1.2); yield from wait(1.6); yield from move(cell(t, row, 7), 1.3); yield from said(.8)


def nested(on):
    """The conditions of each duct as columns of the table of ducts, or not."""
    b = button_of("Expand nested objects", tab())
    if b.isChecked() != on: b.click()


def ducts_column(key):
    v = shown(QTableView, tab().views.currentWidget()); m = v.model()
    return v, next(i for i in range(m.columnCount()) if str(m.headerData(i, Qt.Orientation.Horizontal)).lower().startswith(key))


def before_cells():
    only_subsea(); tab().show_view("ducts"); nested(True)

    def there():  # once the columns have their widths
        v, col = ducts_column(WORDS["current"]); v.horizontalScrollBar().setValue(0)
        v.scrollTo(v.model().index(5, col + 1))
    QTimer.singleShot(500, there)


def open_menu(): return [x for x in QApplication.topLevelWidgets() if type(x).__name__ == "QMenu" and x.isVisible()]


def choose(menu, action, **how):
    p = menu.mapToGlobal(menu.actionGeometry(action).center()); yield from click((p.x() * SCALE, p.y() * SCALE), **how)


def sc_cells():
    cap("Tables", "One value copied goes into every cell selected"); yield from say("cells1"); v, speed = ducts_column(WORDS["current"]); zoom([90, 280, 1600, 1290])
    yield from wait(.4); yield from click(cell(v, 5, speed), after=.3); yield from key("c", ("Control_L",)); yield from wait(.5)
    yield from drag(cell(v, 2, speed), cell(v, 5, speed), 1.0); yield from wait(.4); yield from key("v", ("Control_L",)); d = yield from dialog(); mark("ask")
    yield from wait(.5); yield from click(pt(d.button(QMessageBox.StandardButton.Yes)), after=.6); yield from said(.5)
    cap("Tables", "A right click brings the temperatures of a profile of the library"); yield from say("cells2"); v, outside = ducts_column(WORDS["outside"])
    yield from drag(cell(v, 2, outside), cell(v, 5, outside), 1.0); yield from wait(.3); yield from move(cell(v, 4, outside), .4)
    press(1, 3); yield from wait(.05); press(0, 3); yield from until(open_menu, 5); yield from wait(.7); menu = open_menu()[0]
    sub = next(a for a in menu.actions() if a.menu() is not None and WORDS["outside"] in a.text().lower()); yield from choose(menu, sub, after=.7)
    yield from choose(sub.menu(), next(a for a in sub.menu().actions() if a.text() == WORDS["sea"]), after=.5); mark("sea")
    v, outside = ducts_column(WORDS["outside"]); b = v.horizontalScrollBar(); start = b.value()  # the columns are wider now: back to the values pasted
    v.scrollTo(v.model().index(5, outside), QTableView.ScrollHint.PositionAtCenter); aim = b.value(); b.setValue(start)
    for n in range(1, 26): b.setValue(round(start + (aim - start) * n / 25)); yield from wait(.02)
    yield from move(cell(v, 5, outside), .5); yield from said(1.0)


def before_output():
    """The tables of the ducts as they were."""
    only_subsea(); tab().show_view("ducts"); nested(False); tab().show_view("output")


def sc_output():
    from PySide6.QtWidgets import QPushButton
    cap("Output", "The instants of the profiles, and the points and variables of the trends"); yield from say("out1")
    yield from move(pt(tab(), .1, .3), .9); yield from wait(1.2); yield from move(pt(tab(), .2, .42), 1.4); yield from said(.3)
    yield from say("out2"); t, row = row_with(WORDS["flowline"], 1); yield from click(cell(t, row, 1), after=1.5); mark("points")
    yield from click(pt(button_of("Spread points…", tab())), after=2.0); yield from said(.6)
    d = yield from dialog(); yield from click(pt(next(b for b in d.findChildren(QPushButton) if b.text().replace("&", "") in called("Cancel"))), after=.5)


def before_text(): only_subsea(); tab().show_view("text"); tab().docs.select(WORDS["pipes"])


def sc_text():
    from PySide6.QtWidgets import QPlainTextEdit
    cap("Text", "Find, replace, folding and the meaning of each key"); yield from say("text1")
    e = next(x for x in tab().findChildren(QPlainTextEdit) if x.isVisible()); yield from click(pt(e, .4, .4), .7, after=.3)
    yield from key("f", ("Control_L",)); yield from wait(.5); yield from typ(WORDS["key"], .08); yield from key("Return"); yield from wait(1.0)
    yield from key("Return"); yield from wait(1.0); yield from key("Escape"); yield from wait(.3); r = e.cursorRect().center(); p = e.viewport().mapToGlobal(r)
    yield from move((p.x() * SCALE - 45, p.y() * SCALE), .8); yield from said(-.6)
    yield from move((p.x() * SCALE - 30, p.y() * SCALE), .3); yield from wait(3.0)


def sc_errors():
    cap("Problems", "A wrong reference is caught before you run"); yield from say("errors1"); yield from click(view("ducts"), after=.6)
    v = shown(QTableView, tab().views.currentWidget()); m = v.model()
    col = next(i for i in range(m.columnCount()) if WORDS["section"] in str(m.headerData(i, Qt.Orientation.Horizontal)).lower())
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
    tab().show_view("overview"); frame_line(); tab().docs.select(WORDS["fluid"]); warp(790, 1130)


def sc_run():
    cap("Run", "Edit, run, and let it save for you"); yield from say("run1")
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

def field_data():
    """A table as a spreadsheet gives it: the simulated bottomhole pressure and temperature, moved by hand. It is no measurement."""
    file = next(Path(SUBSEA[:-4]).glob("TENDP-*10.dat")); text = file.read_text(encoding="utf-8", errors="replace").splitlines()
    data = [[float(x) for x in line.split(";")[:3]] for line in text if line.strip()[:1].isdigit()]
    out = [WORDS["table"]]
    for n in range(1, 28):
        t, p, c = min(data, key=lambda row: abs(row[0] - n * 1800)); away = ((n * 37) % 11 - 5) / 5
        out.append(f"{t / 3600:.2f}\t{p * .980665 * (1.02 + .012 * away):.1f}\t{c - .4 + .5 * away:.1f}")
    return "\n".join(out)


def sc_measured():
    from marlim3_ui.ui.results_page import TrendsView
    Path(SUBSEA[:-4] + ".measured.json").unlink(missing_ok=True); QApplication.clipboard().setText(field_data())
    cap("Measured data", "Paste a table from a spreadsheet, or open a CSV file  \u00b7  illustrative data"); yield from say("meas1")
    yield from click(part("Trends"), after=.8); v = shown(TrendsView)
    yield from click(pt(v.measured.button), after=.2); d = yield from dialog(); zoom(rect(d, 60)); yield from click(pt(d.text), after=.3)
    yield from key("v", ("Control_L",)); yield from wait(.8); mark("pasted"); yield from move(pt(d.columns, .5, .5), .9); yield from said(.4)
    yield from click(pt(d.ok), after=.4); zoom(None); cap("Measured data", "Drawn over the run, with the errors of each case  \u00b7  illustrative data")
    yield from say("meas2"); yield from wait(.6); mark("drawn"); yield from move(pt(v.measured.table, .5, .4), 1.2); yield from said(.8)


def add(view, it):
    """A click with Control held: another variable beside the ones chosen."""
    code = X11.keysym_to_keycode(XK.string_to_keysym("Control_L"))
    yield from move(item(view, it), .8); xtest.fake_input(X11, X.KeyPress, code); X11.flush(); yield from click(item(view, it), after=.2)
    xtest.fake_input(X11, X.KeyRelease, code); X11.flush(); yield from wait(.5)


def before_charts():
    """Without the measured data, which come later in the story, and with the time in seconds."""
    Path(SUBSEA[:-4] + ".measured.json").unlink(missing_ok=True); only_subsea(); w.show_page("results"); before_profiles()
    if not WORDS["summary"]: button_of("Trends", results()).click(); return
    button_of("Steady-state summary", results()).click()

    def narrow():  # once the table is read: the values next to the names, both inside the zoom
        for v in (v for v in results().findChildren(QTableView) if v.isVisible()):
            for t in v.children():
                if type(t).__name__ == "TableTools": t.fit = False
            v.horizontalHeader().resizeSection(0, round(v.viewport().width() * .42))
        button_of("Trends", results()).click()
    QTimer.singleShot(600, narrow)


def sc_charts():
    from PySide6.QtWidgets import QComboBox
    from marlim3_ui.ui.results_page import TrendsView
    cap("Trends", "Several variables on one chart, each on its own axis"); yield from say("charts1"); t = shown(TrendsView)
    v = t.boxes["production"].variables; place = next(x for x in t.boxes["production"].findChildren(QComboBox) if x.isVisible())
    yield from click(pt(place), after=.4); yield from key("End"); yield from wait(.3); yield from key("Return"); yield from wait(.6)
    if not v.item(0).isSelected(): yield from click(item(v, v.item(0)), after=.3)
    yield from add(v, v.item(1)); yield from add(v, v.item(2)); yield from said(.3)
    cap("Trends", "Zoom with the wheel, follow the values, copy the picture or the data"); yield from say("charts2"); c = t.chart
    yield from wheel(pt(c, .66, .45), -5, .2); mark("zoomed"); tools = next(x for x in c.findChildren(QWidget) if type(x).__name__ == "ChartToolbar" and x.isVisible())
    yield from click(pt(tools.buttons["track"]), after=.3); yield from move(pt(c, .45, .5), .9); yield from move(pt(c, .75, .5), 2.4)
    yield from click(pt(tools.buttons["copy-image"]), after=.8); yield from said(-.4); yield from click(pt(tools.buttons["track"]), after=.2)
    yield from click(pt(tools.buttons["fit"]), after=.8); yield from click(item(v, v.item(0)), after=.3); place.setCurrentIndex(0); yield from wait(.4)
    cap("Steady-state summary", "Every value of the steady state in one table"); yield from say("charts3")
    if WORDS["summary"]: zoom(WORDS["summary"]); yield from wait(.9)
    yield from click(part("Steady-state summary"), after=1.0); yield from move(pt(results(), .5, .4), .9); yield from said(.6)


def before_profiles():
    """The time in seconds, as at first."""
    from marlim3_ui.ui.time_unit import TimeUnitBox
    for box in results().findChildren(TimeUnitBox)[:1]: box.choose("s")


def sc_profiles():
    from marlim3_ui.ui.results_page import ProfilesView
    from marlim3_ui.ui.time_unit import TimeUnitBox
    cap("Profiles", "Drag the instant and the whole line follows"); yield from say("prof"); yield from click(part("Profiles"), after=1.0)
    s = shown(ProfilesView).slider; mark("drag"); yield from drag(handle(s, 0), handle(s, .55), 4.2); yield from said()
    cap("Profiles", "The instants in seconds, minutes, hours or days, in every view"); yield from say("prof2"); box = shown(TimeUnitBox, shown(ProfilesView))
    yield from click(pt(box), after=.6); yield from key("Down"); yield from wait(.4); yield from key("Down"); yield from wait(.5); yield from key("Return")
    yield from wait(.5); mark("hours"); yield from drag(handle(s, .55), handle(s, .75), 1.6); yield from said(.6)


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
    v = box.variables; it = next(v.item(i) for i in range(v.count()) if title.lower() in v.item(i).text().lower())
    v.scrollToItem(it); yield from click(item(v, it), after=.4)



def before_patterns(): only_subsea(); w.show_page("results"); button_of("Profiles", results()).click()


def sc_patterns():
    from marlim3_ui.ui.results_page import ProfilesView
    p = shown(ProfilesView); s = p.slider
    cap("Flow patterns", "The numbers of the pattern, with a legend that draws each one"); yield from say("pattern1")
    yield from pick(p, *WORDS["pattern"]); mark("pattern")
    yield from drag(handle(s, s.value() / max(1, s.maximum())), handle(s, 0), 1.2); yield from move(pt(p.chart, .5, .93), 1.0); yield from wait(1.4)
    yield from drag(handle(s, 0), handle(s, share_of(p, 9000)), 1.8); yield from said(.8)


def before_calculated():
    from PySide6.QtWidgets import QTabBar
    only_subsea(); w.show_page("results"); shown(QTabBar, results()).setCurrentIndex(0); button_of("Profiles", results()).click()


def sc_calculated():
    from marlim3_ui.core import calculated as calc
    from marlim3_ui.ui.calculated import CalculationsDialog, library_folder
    from marlim3_ui.ui.results_page import ProfilesView
    p = shown(ProfilesView); calc.save(library_folder(), []); options = button_of("Options", results())
    cap("Calculated variables", "Hydrate subcooling, from a hydrate curve of the library"); yield from say("calc1")
    yield from click(pt(options), after=.7)
    yield from click(pt(p.calculated.hydrate), after=.5); yield from key("Down"); yield from wait(.3); yield from key("Return"); yield from wait(.5)
    yield from click(pt(options), after=.4); yield from pick(p, *WORDS["subcooling"]); yield from said()
    s = p.slider; now = s.value() / max(1, s.maximum())
    cap("Calculated variables", "Above zero, the line is where hydrates can form"); yield from say("calc2")
    yield from drag(handle(s, now), handle(s, .02), 1.0); mark("subcooling"); yield from drag(handle(s, .02), handle(s, share_of(p, 19990)), 3.0)
    yield from drag(handle(s, share_of(p, 19990)), handle(s, share_of(p, 25500)), 3.6); yield from said(.8)
    cap("Calculated variables", "Erosional velocity ratio, margin to wax, slip velocity ... or your own"); yield from say("calc3")
    yield from pick(p, *WORDS["erosional"]); yield from wait(.9); yield from pick(p, *WORDS["wax"]); yield from wait(.7)
    yield from click(pt(options), after=.5); yield from click(pt(p.calculated.button), after=.2); d = yield from dialog()
    zoom(rect(d, 40)); yield from click(pt(d.add_btn), after=.4); mark("typing")
    yield from typ(WORDS["flux"], .05); yield from click(pt(d.unit), after=.1); yield from typ("kg/m2/s", .08)
    yield from click(pt(d.expression, .3, .3), after=.1)

    def insert(name):
        it = next(d.variables.item(i) for i in range(d.variables.count()) if d.variables.item(i).text().lower().startswith(name.lower()))
        d.variables.scrollToItem(it); yield from wait(.15); yield from click(item(d.variables, it), n=2, after=.35)
    yield from insert(WORDS["density"]); yield from typ(" * ", .1); yield from insert(WORDS["speed"])
    cap("Calculated variables", "Checked as you type, and drawn like any other"); yield from say("calc4"); yield from wait(1.4)
    yield from click(pt(d.box.button(d.box.StandardButton.Save)), after=.4); zoom(None)
    if p.calculated.isVisible(): yield from click(pt(options), after=.4)
    yield from pick(p, *2 * (WORDS["flux"],)); mark("own"); s = p.slider
    yield from drag(handle(s, s.value() / max(1, s.maximum())), handle(s, 0), 1.8); yield from settle(s, 0); yield from said(1.0)


def sc_pt():
    from marlim3_ui.ui.results_pt import PTProfilesView
    cap("pT profiles", "Pressure against temperature, with the hydrate curve"); yield from say("pt"); yield from click(part("pT profiles"), after=.8)
    s = shown(PTProfilesView).slider; mark("curve")
    yield from drag(handle(s, s.value() / max(1, s.maximum())), handle(s, share_of(shown(PTProfilesView), 35400)), 3.4)
    yield from settle(s, share_of(shown(PTProfilesView), 35400)); yield from said(.9)


def before_cooldown():
    from marlim3_ui.ui.results_cooldown import CooldownView
    for v in results().findChildren(CooldownView): v.margin.setValue(0); v.start.setCurrentIndex(0)
    button_of("pT profiles", results()).click()


def sc_cooldown():
    from marlim3_ui.ui.results_cooldown import CooldownView
    cap("Cooldown", "From the well shut in to the first section in the hydrate envelope"); yield from say("cool1")
    yield from click(part("Cooldown"), after=1.6); v = shown(CooldownView)
    yield from click(pt(v.start), after=.7); yield from key("Down"); yield from wait(.5); yield from key("Return"); yield from wait(.9)
    yield from move(pt(v.answer, .1, .5), 1.0); yield from said(); mark("map")
    cap("Cooldown", "Length across, time up: in the envelope or out of it, with liquid or without"); yield from say("cool2")
    yield from move(pt(v.map, .35, .35), .9); yield from move(pt(v.map, .75, .3), 1.8); yield from move(pt(v.map, .6, .7), 1.4); yield from said()
    cap("Cooldown", "A margin to the envelope gives an earlier answer"); yield from say("cool3")
    yield from fill(v.margin, "3"); yield from key("Return"); mark("margin"); yield from said(1.8)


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
    cap("3D", "The line follows the ducts of the model: well, annulus, flowline and riser"); yield from say("geo1")
    yield from click(part("3D"), after=1.4); v = scene3d(); c = v.canvas
    mark("orbit"); yield from drag(pt(c, .42, .55), pt(c, .60, .47), 2.6); yield from drag(pt(c, .60, .45), pt(c, .43, .52), 2.6); yield from said()
    cap("3D", "Production unit, water and formation, shown or hidden"); yield from say("geo2")
    parts = list(v.parts.values()); area = controls(); edge = pt(area, .012, .5); yield from move(edge, .7)  # beside the list, which would turn instead
    area.verticalScrollBar().setSingleStep(24)
    while area.verticalScrollBar().value() < area.verticalScrollBar().maximum() - 2 and time.time() < voice["until"]:
        yield from wheel(edge, 1)
    yield from click(pt(parts[0], 0, .5, dx=10), after=1.0); yield from click(pt(parts[2], 0, .5, dx=10), after=.9)
    yield from click(pt(parts[2], 0, .5, dx=10), after=.5)
    cap("3D", "The rock comes from the model, or from your own choice")
    for turn in ("Down", "Down"):
        yield from click(pt(v.rocks), after=.4); yield from key(turn); yield from wait(.25); yield from key("Return"); yield from wait(1.2)
    yield from said(.2); v.rocks.setCurrentIndex(0); yield from wait(.8)


def before_equipment():
    v = scene3d(); controls().verticalScrollBar().setValue(0); v.fittings.scrollToTop(); bar3d().setValue(0); v.go("overview")
    for name in list(v.parts)[:1]: v.parts[name].setChecked(True)


def sc_equipment():
    before_equipment(); v = scene3d(); s = bar3d()
    lift = next(v.fittings.item(i) for i in range(v.fittings.count()) if v.fittings.item(i).text().split()[0] in called("GLV"))
    cap("3D", "Lift gas in the annulus, and what each piece of equipment is doing"); yield from say("kit1")
    yield from click(item(v.fittings, lift), after=1.0); mark("open"); zoom(union(rect(v.canvas), rect(v.fittings))); yield from said(.6)
    cap("3D", "After the shutdown: valve closed, pump off, no gas"); yield from say("kit2")
    yield from drag(handle(s, s.value() / max(1, s.maximum())), handle(s, share_at(9000)), 2.4)
    yield from settle(s, share_at(9000)); mark("closed"); yield from wait(1.6)
    yield from move(item(v.fittings, v.fittings.item(1)), .8); yield from said(.5); zoom(None); yield from wait(.6)


def before_pig():
    bar3d().setValue(round(share_at(9000) * bar3d().maximum())); scene3d().time.play(False)


def sc_pig():
    v = scene3d(); s = bar3d(); trip = v.found.trips[0]; times = v.found.profiles.times
    when = lambda length: next(t for t in times if trip.at(t)[1] >= length)  # the hand follows it, as playing is too quick for it
    cap("3D", "The pig on its way, estimated from the recorded velocities"); yield from say("pig1")
    yield from click(pt(v.view_buttons["line"]), after=.4)
    yield from drag(handle(s, s.value() / max(1, s.maximum())), handle(s, share_at(21000)), 1.4)
    yield from settle(s, share_at(21000)); mark("travel")
    yield from drag(handle(s, share_at(21000)), handle(s, share_at(when(5440))), 6.0); yield from wait(.2)
    yield from click(pt(v.view_buttons["riser"]), after=.6); yield from say("pig2"); mark("riser")
    yield from drag(handle(s, s.value() / s.maximum()), handle(s, share_at(when(6949))), 4.6); yield from settle(s, share_at(when(6949)))
    yield from said(.3); yield from click(pt(v.view_buttons["overview"]), after=2.0)


# ---- the rest

def before_sweep():
    from PySide6.QtWidgets import QTabBar
    w.show_page("results"); shown(QTabBar, results()).setCurrentIndex(0); w.show_page("models")
    w.open_path(VFP); shutil.rmtree(VFP[:-4], ignore_errors=True)


def sc_sweep():
    cap("Parametrization / VFP", "Type a series such as 1000:6000:1000 to fill a sweep"); yield from say("vfp1")
    w.show_page("generator"); w.generator.show_tab("vfp"); yield from wait(1.0)
    t = next(x for x in w.generator.findChildren(QTableWidget) if x.isVisible())
    yield from click(cell(t, 0, 0), n=2, after=.3); yield from key("a", ("Control_L",)); yield from typ("1000:6000:1000", .09); yield from wait(.3)
    yield from key("Return"); mark("typed"); yield from said(.4); yield from key("s", ("Control_L",)); yield from wait(.6)
    cap("Parametric analysis", "Run every combination, then plot the family of curves"); yield from say("vfp2")
    yield from click(pt(w.command_bar.run_btn, .35, .5), after=.8); yield from until(ended, 60); yield from wait(.4)
    yield from click(pt(w.activity.buttons["results"]), after=.6); yield from click(part("Parametric analysis"), after=.8); mark("curves"); yield from wait(2.2)


def before_goon():
    only_subsea()
    for p in Path(SUBSEA).parent.glob(Path(SUBSEA).stem + "-*"): shutil.rmtree(p) if p.is_dir() else p.unlink()
    w.show_page("models"); tab().show_view("overview")


def sc_goon():
    cap("Continue from a saved state", "A new model goes on where the first one stopped"); yield from say("cont1"); yield from wait(2.6)
    p = pt(w.menuBar(), 0, .5); yield from click(menu_at("Model"), after=.5)
    menu = next(x for x in QApplication.topLevelWidgets() if type(x).__name__ == "QMenu" and x.isVisible()); act = w.commands.action("model.continue")
    r = menu.actionGeometry(act).center(); g = menu.mapToGlobal(r); yield from click((g.x() * SCALE, g.y() * SCALE), after=.2)
    d = yield from dialog(); mark("form"); zoom(rect(d, 260)); yield from fill(d.duration.line, "2 h"); yield from key("Tab"); yield from said(.3)
    yield from click(pt(d.ok), after=.4); zoom(None); yield from wait(1.0)


def menu_at(title):
    bar = w.menuBar(); act = next(a for a in bar.actions() if a.text().replace("&", "") in called(title)); g = bar.mapToGlobal(bar.actionGeometry(act).center())
    return g.x() * SCALE, g.y() * SCALE


def several(folder):
    """Multiple results, with every case of ``folder``."""
    from PySide6.QtWidgets import QTabBar
    yield from click(tab_of(shown(QTabBar, results()), 1), after=.6); edit = many().folder_edit
    yield from click(pt(edit), after=.2); yield from key("a", ("Control_L",)); yield from typ(folder, .025); yield from key("Return"); yield from wait(.9)


def before_joined():
    Path(SUBSEA[:-4] + ".measured.json").unlink(missing_ok=True)
    w.commands.action("model.run").trigger()


def sc_joined():
    from marlim3_ui.ui.results_page import TrendsView
    cap("Continue from a saved state", "The new run, on the clock of the whole simulation"); yield from say("cont2")
    yield from click(pt(w.activity.buttons["results"]), after=.6); yield from several(str(Path(SUBSEA).parent))
    yield from click(part("Trends"), after=.8); mark("chart"); yield from move(pt(shown(TrendsView).chart, .5, .5), 1.0); yield from said(1.0)


def before_generate():
    shutil.rmtree(CASES, ignore_errors=True); w.svc.clear_batch()
    w.open_path(SIMPLE); w.show_page("models")


    page = generator_page(); page.directory.clear(); page.template.clear(); page.grid.clear_cells(); page.inspector.path.edit.clear()


def generator_page():
    return next(x for x in w.generator.findChildren(QWidget) if type(x).__name__ == "GeneratorPage")


def sc_generate():
    cap("Case generator", "Many models from one: a property, its values, and a case for each"); yield from say("gen1")
    yield from click(pt(w.activity.buttons["generator"]), after=.5); yield from click(tab_of(w.generator.tabs.tabBar(), 0), after=.5)
    page = generator_page(); field = page.inspector.path
    yield from click(pt(field.edit), after=.2); yield from typ(WORDS["separator"], .06); yield from wait(.5); mark("property")
    v = field.list; m = v.model()
    yield from click(cell(v, next(i for i in range(m.rowCount()) if m.index(i, 0).data().endswith(("pressure/0", "pressao/0"))), 0, .2), after=.6)
    yield from click(cell(page.grid, 0, 0), n=2, after=.2); yield from typ("10:30:10", .09); yield from key("Return"); mark("typed"); yield from wait(.7)
    yield from fill(page.directory, WORDS["folder"], .05); yield from fill(page.template, WORDS["folder"] + "-%v1", .05); yield from said(.2)
    yield from click(pt(page.run_row.generate_btn), after=1.6)


def sc_batch():
    page = w.simulation; panel = page.batch_panel; jobs = w.svc.jobs.jobs; before = len(jobs)
    cap("Simulation", "Batch runs, their status and the engine log as a readable report"); yield from say("batch")
    yield from click(pt(w.activity.buttons["simulation"]), after=1.6); yield from click(pt(panel.run_batch_btn), after=.6)
    mark("ran"); yield from until(lambda: len(jobs) >= before + 3 and all(j.state == "completed" for j in list(jobs.values())[-3:]), 40)
    yield from wait(.6); yield from click(cell(page.table, 0, 0), after=1.0); yield from move(pt(page.log_view, .5, .5)); yield from said(.8)


def many():
    """The workspace of Multiple results."""
    return next(x for x in results().findChildren(QWidget) if type(x).__name__ == "ResultsWorkspace" and not x.folder_edit.isHidden())


def before_compare():
    """Takes out of the list the cases that the continued run left there."""
    for c in list(many().results.cases): many()._remove(c)
    w.show_page("simulation")


def sc_compare():
    from marlim3_ui.ui.results_page import ProfilesView
    cap("Multiple results", "Several cases on the same chart"); yield from say("compare")
    if WORDS["summary"]: zoom([20, 0, 1663, 842])  # as in sc_charts: the summary shows until the profiles are chosen
    yield from click(pt(w.activity.buttons["results"]), after=.5); yield from several(CASES)
    yield from click(part("Profiles"), after=.8); zoom(None); v = shown(ProfilesView, many()).boxes["production"].variables
    yield from click(item(v, v.item(0), .2), after=.5); mark("chart"); yield from said(.2); yield from wait(1.6)


def before_diff():
    while w.documents.all_tabs(): w.commands.action("tab.closeCurrent").trigger()
    for f in sorted(Path(CASES).rglob("*30.mr3"))[:1] + sorted(Path(CASES).rglob("*10.mr3"))[:1]: w.open_path(f)
    w.show_page("models")


def sc_diff():
    cap("Compare models", "What is different, and what that did to the results"); yield from say("diff")
    yield from click(menu_at("Model"), after=.5); menu = next(x for x in QApplication.topLevelWidgets() if type(x).__name__ == "QMenu" and x.isVisible())
    g = menu.mapToGlobal(menu.actionGeometry(w.commands.action("model.compare")).center()); yield from click((g.x() * SCALE, g.y() * SCALE), after=.9)
    d = next(x for x in QApplication.topLevelWidgets() if type(x).__name__ == "CompareModels" and x.isVisible()); mark("shown"); zoom(rect(d, 40))
    yield from move(cell(d.changes_table, 0, 2), .9); yield from wait(1.2); yield from move(cell(d.results_table, 1, 5), 1.0); yield from said(1.6)
    zoom(None); d.close(); yield from wait(.6)


# ---- networks

def before_network():
    while w.documents.all_tabs(): w.commands.action("tab.closeCurrent").trigger()
    shutil.rmtree(f"{WELLS}/{WORDS['network']}", ignore_errors=True); w.show_page("models")


def sc_network():
    cap("Networks", "Equal wells and the line to the platform, from a few numbers"); yield from say("net1"); yield from wait(1.4)
    yield from key("n", ("Control_L",)); d = yield from dialog(); d.folder.setText(WELLS)
    yield from click(item(d.list, d.list.item(2)), after=1.0); yield from fill(d.fields["wells"].line, "3"); yield from key("Tab"); yield from wait(.7)
    yield from click(pt(d.box.button(d.box.StandardButton.Ok)), after=1.0); mark("diagram"); yield from said(.5)
    cap("Networks", "Drag from the end of a branch to connect it"); yield from say("net2")
    n = tab().network; g = n.diagram; yield from wait(.6)

    def at(point):
        p = g.viewport().mapToGlobal(g.mapFromScene(point)); return p.x() * SCALE, p.y() * SCALE
    link = next(x for x in g.scene_.items() if type(x).__name__ == "LinkItem"); a, b = link.ends
    yield from click(at(link.path().pointAtPercent(.4)), after=.7); yield from key("Delete"); yield from wait(1.6); mark("unlinked")
    branch = {x.card.index: x for x in g.scene_.items() if type(x).__name__ == "BranchItem"}
    yield from drag(at(branch[a].outlet), at(branch[b].pos() + QPoint(60, 30)), 1.6); mark("linked"); yield from said(.6)


def sc_branches():
    n = tab().network; g = n.diagram; cap("Networks", "Rates and pressures of each branch, and whether the network converged"); yield from say("net3")
    yield from click(pt(w.command_bar.run_btn, .35, .5), after=.4)
    box = QApplication.activeModalWidget()
    if box is not None: yield from click(pt(box.button(QMessageBox.StandardButton.Save)), after=.4)
    yield from until(ended, 90); yield from wait(.5); mark("ran"); yield from move(pt(n.status, .15, .5), .9); yield from said(.3)
    cap("Networks", "Each branch is a model of its own"); yield from say("net4")
    one = next(x for x in g.scene_.items() if type(x).__name__ == "BranchItem" and x.card.index == 0)
    p = g.viewport().mapToGlobal(g.mapFromScene(one.pos() + QPoint(120, 60))); yield from click((p.x() * SCALE, p.y() * SCALE), n=2, after=.8)
    frame_line(); yield from said(1.0)


# ---- the rest

def before_library():
    """The subsea well open: the chart of the library shows what its ducts would take."""
    only_subsea(); w.show_page("models")


def sc_library():
    cap("Library", "Ambient and hydrate profiles, for one model or many"); yield from say("lib"); yield from click(pt(w.activity.buttons["library"]), after=.8)
    saved = w.library.profiles["temperature"].editor.saved; yield from click(item(saved, saved.item(0)), after=1.6)
    bar = w.library.tabs.tabBar(); p = bar.mapToGlobal(bar.tabRect(2).center()); yield from click((p.x() * SCALE, p.y() * SCALE), after=.7)
    saved = w.library.profiles["hydrate"].editor.saved; yield from click(item(saved, saved.item(0)), after=1.0); yield from said()
    cap("Library", "For the whole line, the well only or the subsea part only"); yield from say("lib2")
    yield from click(tab_of(bar, 0), after=.5); e = next(b for b in w.library.findChildren(QWidget) if hasattr(b, "portion") and b.isVisible())
    for _ in range(2): yield from click(pt(e.portion), after=.4); yield from key("Down"); yield from wait(.3); yield from key("Return"); yield from wait(1.1)
    mark("portion"); yield from said(.5)
    cap("Tools", "Converters from Marlim 2 and FLOWedit, and to TPL/PPL"); yield from say("tools")
    yield from click(pt(w.activity.buttons["tools"]), after=1.0); yield from said(.7)


def before_units():
    from PySide6.QtWidgets import QLineEdit, QTabBar
    from marlim3_ui.ui.results_page import ProfilesView
    only_subsea(); tab().show_view("ducts"); w.show_page("results"); shown(QTabBar, results()).setCurrentIndex(0); button_of("Profiles", results()).click()
    for field in results().findChildren(QLineEdit): field.clear()  # what an earlier scene looked for
    shown(ProfilesView).boxes["production"].variables.setCurrentRow(0)


def preferences():
    """The window of the preferences, and the list of its sections."""
    d = next(x for x in QApplication.topLevelWidgets() if type(x).__name__ == "PreferencesDialog" and x.isVisible())
    return d, next(x for x in d.findChildren(QListWidget) if x.isVisible() and x.count() > 5)


def sc_units():
    from PySide6.QtWidgets import QComboBox, QPushButton
    cap("Units", "SI, field units or your own choice for each quantity"); yield from say("units1")
    yield from click(pt(w.activity.buttons["settings"]), after=.6); d, names = preferences(); zoom(rect(d, 60))
    yield from click(item(names, names.item(2)), after=.7); box = next(x for x in d.findChildren(QComboBox) if x.isVisible())
    yield from click(pt(box), after=.5); yield from key("Down"); yield from wait(.25); yield from key("Down"); yield from wait(.4); yield from key("Return"); yield from wait(.9)
    yield from click(pt(next(b for b in d.findChildren(QPushButton) if b.isVisible() and b.text().replace("&", "") in called("OK"))), after=.3); zoom(None)
    mark("changed"); yield from wait(1.6); yield from click(pt(w.activity.buttons["models"]), after=1.0); yield from said(1.4)


def before_prefs():
    """Back to the units of the engine, as in the other scenes."""
    from PySide6.QtWidgets import QComboBox, QPushButton
    w.show_page("settings"); d, names = preferences(); names.setCurrentRow(2); box = next(x for x in d.findChildren(QComboBox) if x.isVisible())
    box.setCurrentIndex(0); box.activated.emit(0); next(b for b in d.findChildren(QPushButton) if b.isVisible() and b.text().replace("&", "") in called("OK")).click()


def sc_prefs():
    from marlim3_ui.ui.chart_prefs import ChartsCard
    cap("Preferences", "Palettes for the charts: Marlim 3, Petrobras, vivid, muted, greyscale or your own"); yield from say("prefs")
    yield from click(pt(w.activity.buttons["settings"]), after=.6); d, names = preferences(); zoom(rect(d, 60))
    yield from click(item(names, names.item(1)), after=.8); c = d.findChildren(ChartsCard)[0]; mark("palettes")
    for name in ("vivid", "gray", "petrobras"): yield from click(pt(c.choices[name], 0, .5, dx=60), after=1.1)
    yield from said(.5); yield from click(pt(c.choices["marlim"], 0, .5, dx=60), after=.4); zoom(None); d.close(); yield from wait(.6)


def sc_look():
    cap("Command palette", "Every action is a few keystrokes away"); yield from say("look1")
    yield from key("p", ("Control_L", "Shift_L")); yield from wait(.7); yield from typ(WORDS["light"], .12); yield from wait(.6); yield from key("Return"); yield from wait(.5)
    mark("light"); cap("Your way", "Light, dark or high contrast"); yield from click(pt(w.activity.buttons["models"]), after=1.6); yield from said()
    cap("Your way", "English or Portuguese, switched live"); yield from say("look2"); yield from key("p", ("Control_L", "Shift_L"))
    yield from wait(.5); yield from typ(WORDS["other"], .1); yield from wait(.5); yield from key("Return"); yield from wait(.4); mark("language"); yield from wait(2.4)
