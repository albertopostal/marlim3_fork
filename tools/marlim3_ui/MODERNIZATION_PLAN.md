# Marlim 3 UI: modernization plan (visual design and architecture)

Scope: `tools/marlim3_ui` at commit `754221e`, about 20,000 lines (`core/` 7,700, `ui/` 12,300).
Paths below are relative to `tools/marlim3_ui/`.

How this was reviewed: the code was read; the app was run off-screen (PySide6 6.12, pyqtgraph 0.14)
on the demo `demos/MultiESP/MultiBCS.mr3`, with every page and view captured in both themes at
1480×900 and at 1280×720; the minimum window size was measured with `minimumSizeHint()`; contrast
was computed from the token values with the WCAG formula; the five UI test files were run
(252 passed, 10 skipped, about 3 minutes).

## Summary

The foundations are better than the screens suggest. `core/` has no Qt imports, colours come from
tokens, edits are revisioned text splices, the run pipeline is careful and the acceptance tests pass.
Three things hold the app back:

1. **The shell.** Five bars are stacked above the content, and several controls appear twice. Content
   is squeezed, and the window cannot be made small enough for a laptop screen.
2. **The design system.** It styles only part of the widgets. Controls have low contrast, and text
   glyphs stand in for icons.
3. **The UI layer.** It grew around a 900-line `MainWindow`, global state, and hand-written chains
   for commands, language and theme.

The plan keeps Qt Widgets, pyqtgraph and every behaviour of the specification (A01–A48). It has
six phases, and the app can ship after each one: safety net → design system → application layer →
shell → pages → core split and distribution. Rough size: about 13 weeks for one developer who knows
the code, about 9 with two.

## 1. Current state

### 1.1 What to keep

| Strength | Where |
|---|---|
| Pure-Python domain layer, no Qt imports | `core/` |
| Theme tokens, dark and light; status always shown as symbol + colour + text | `ui/theme.py` |
| Revisioned document model: text splices keep formatting, undo, external-change detection | `core/jsondoc.py`, `ui/controller.py` |
| Careful run pipeline: pre-checks, staging, backups, WSL, reconciliation of orphaned jobs | `core/jobs.py` |
| Multi-window, tab detach with undo history, session restore, single instance | `ui/main_window.py`, `ui/single_instance.py` |
| Tests named after the acceptance criteria, all green off-screen | `tools/marlim3_ui/tests/test_ui_*.py` |

### 1.2 Visual problems

| # | Problem | Evidence |
|---|---|---|
| V1 | Five bars are stacked above any content: menu, toolbar, document tabs, view switcher, Tramo run bar. | About 260 px of a 900 px window. At 1280×720 the Ambiente chart keeps about 30 px of plot and the Árvore shows 5 rows. |
| V2 | The window cannot be made smaller than 1007×836. | Measured with `minimumSizeHint()`: asking for 1280×720 gives 1280×836. It does not fit a 1366×768 laptop or a 1920×1080 screen at 150 % scaling (1280×720 logical). |
| V3 | Some controls are duplicated or enabled when they do nothing. | Rodar and the status chip appear in the toolbar and again in the Tramo bar, and Salvar appears twice. Simulação adds a single-case Rodar/Interromper pair beside the batch pair. Interromper and Interromper lote are enabled when nothing runs. |
| V4 | Many controls have no style rule, so they get Qt's default Fusion look. | The stylesheet has no rule for `QComboBox` (13 uses), `QCheckBox` (16), `QRadioButton`, `QSpinBox`, `QDoubleSpinBox`, `QSlider`, `QGroupBox` or `QPlainTextEdit`. Combo boxes are lighter than text fields, and unchecked checkboxes are nearly invisible in the dark theme. |
| V5 | Contrast is below WCAG 2.2 AA. | Control edges (`border` on `surface`) are 1.28:1 in dark and 1.38:1 in light, against a minimum of 3:1. `faint` text is 3.26:1 in dark and 3.13:1 in light, and is used for placeholders and idle panel toggles; the minimum for text is 4.5:1 (`ui/theme.py:59-60, 70-71`). |
| V6 | Text glyphs are used as icons. | ▶ ■ ⚠ ✕ ⌃ ⋯ ▥ ↗ ▾ ✓ ℹ and others are typed into labels (`"▶ " + tr("batch.run")`) and translations (`"bar.run": "▶ Rodar"`), then stripped again by `_plain()` (`ui/main_window.py:68`). How they look depends on the system font. Toolbar actions have no icons. |
| V7 | Layout bugs. | Simulação: the empty-batch label wraps one word per line between the footer buttons. Resultados: "Nenhuma variável: linha nã…" is cut off, and the Opções pane is clipped. |
| V8 | Empty and first-run screens are not designed. | Resultados shows a blank 0–1 chart, and for a model that was never run it shows "Pasta inexistente: …". Simulação shows empty tables, blank combo boxes and a plain-text engine warning with no button. The start page is a title and two buttons. |
| V9 | No type scale and no bundled fonts. | Font sizes are ad hoc (`_px(18)`, `_px(26)`). Every panel title is bold uppercase with letter spacing. The look changes with each operating system's font. |
| V10 | Some colours are defined outside the theme. | There are four hard-coded chart palettes (`ui/charts.py`, `ui/edit/views.py`, `ui/edit/xy_full.py`, `ui/overview/xy_view.py`), and inline `setStyleSheet` calls in `StatusChip`, `Banner`, Resultados and XY. |
| V11 | The JSON editor lacks basic features. | No line numbers, folding, current-line highlight, find/replace or go-to-line. There is no Ctrl+F anywhere in the app. |
| V12 | No progress display. | There is no progress bar anywhere. TPL/PPL conversion, profile indexing and case generation report only through status-bar messages that last 6 seconds (`ui/main_window.py:291`). |

### 1.3 Architecture problems

| # | Problem | Evidence |
|---|---|---|
| A1 | Very large classes and constructors. | `MainWindow` has 79 methods in 908 lines and handles menus, toolbar, status bar, tabs, detach, session, recent files, drag and drop, theme, language and quitting. Others: `GeneratorPage` 45 methods / 713 lines, `DocumentTab` 45/478, `SimulationPage` 38/539, `PlotView` 38/337. `SettingsPage.__init__` is 178 lines and `GeneratorPage.__init__` 120. |
| A2 | Global mutable state. | `WINDOWS`, `CLOSED` and `QUITTING` (`ui/main_window.py:53-55`), `OPEN_CONTROLLERS` (`ui/launcher.py:26`), the `services()` and task-bridge singletons, and theme and language state held in module globals. Windows are coupled through these globals, and tests can depend on the order they run in. |
| A3 | No command layer. | Menus are rebuilt in code on every language switch (`_build_menus`). The toolbar, tab menu and page buttons each wire the same commands separately. `_update_actions` re-checks everything, behind `hasattr` guards. This blocks a command palette, consistent shortcuts and shortcut hints. |
| A4 | Language and theme changes are passed along by hand. | 23 `retranslate()` and 12 `apply_theme()` methods are called in chains. A widget left out of the chain keeps its old text or colours. |
| A5 | Implicit interfaces and calls back into the window. | `ActiveDocument.__getattr__` forwards any attribute to the current controller, so nothing is type-checked. Pages call back into the window (`self.window_.open_path`, `show_results`, `set_font_size`, `set_language`). |
| A6 | Preferences live in two stores, under string keys. | `settings.json` holds engines and execution options. QSettings holds theme, font, language, recent files, session, pane sizes, the settings draft and the batch list (which is user data). The keys are spread across 7 modules. |
| A7 | Three separate ways to run background work. | `tasks.run` (a thread pool with callbacks), raw threads with `Popen` in jobs and converters, and per-tool cancel events plus a special TPL/PPL lock in `Services`. There is no common task object with progress, cancel and error. |
| A8 | No diagnostics. | No `logging`, and no `sys.excepthook` or `threading.excepthook`. The windowed Windows build replaces stdout and stderr with `StringIO` (`packaging/launch.py:9`), so an error inside an event handler leaves no trace. |
| A9 | Translations are Python dicts. | 708 keys per language, split between `core/i18n.py` and `core/i18n_full.py` and merged at import. Some values contain glyphs. |
| A10 | Quality checks are missing. | CI runs `uv run pytest tools/tests/` without `--group ui`, so the three Qt test files are skipped (`importorskip`). There is no lint, format or type check for the package, and the marlim3-ui bundle is not built in CI. `__version__ = "0.1.0"` is set separately from `_version.py`. |

## 2. Target visual design

**Direction:** a calm, dense engineering workbench. Content comes first; each action has one place;
one component library; WCAG 2.2 AA in both themes; the same look on Windows, Linux and macOS.

**Toolkit:** stay on Qt Widgets and pyqtgraph. Dense editable trees and tables, the 250+ existing
tests and pyqtgraph's speed all favour widgets. The modern look comes from the design system, not
from moving to QML or a web view. Ready-made theme libraries (qdarktheme, qt-material, Fluent-style
widget sets) are not recommended: the app already has tokens, a library would clash with its
stylesheet, and some of these libraries are GPL-licensed.

### 2.1 Tokens v2 (`ui/design/tokens.py`)

- Three layers of tokens: primitives (colour ramps), semantic roles, and component values (control
  height 28/32 px, table row 24/28 px, radius 4/6/8, panel header 32 px, spacing 4/8/12/16/24).
- Split today's `border` into `separator` (decorative lines, which can stay subtle) and
  `control_border` (at least 3:1). Split `faint` into `text_subtle` (at least 4.5:1) and `disabled`.
- Proposed values, checked with the WCAG formula:

  | Token | Dark | Light |
  |---|---|---|
  | `control_border` | `#626b7c` (3.2:1 on surface) | `#858e9e` (3.3:1 on white) |
  | `text_subtle` | `#7c8595` (4.6:1) | `#666e7d` (5.1:1) |
  | `disabled` | `#646c7b` (today's `faint`) | `#8a92a1` (today's `faint`) |

- A test computes the contrast of every text/background and control/background pair in both themes,
  and fails below AA.
- Theme choice: Dark, Light, or **Follow system** (`QStyleHints.colorScheme`, Qt ≥ 6.5).
  `QStyleHints.setColorScheme` (Qt ≥ 6.8) makes native parts such as the Windows 11 title bar follow
  the app's theme.
- Density setting: Comfortable or Compact (rows of 28 or 24 px), in Preferências › Geral.

### 2.2 Typography

- Bundle Inter for the interface and JetBrains Mono for the editor and logs (both SIL OFL 1.1).
  Register them with `QFontDatabase` at start-up and fall back to system fonts. The existing font-size
  preference scales the whole type scale.
- Type scale: caption 11 · body 13 · strong 13/600 · title 15/600 · heading 18/600 · display 24/600.
- Panel titles in sentence case (13/600, muted) instead of bold uppercase with letter spacing.
- Fixed-width (tabular) digits in tables and chart readouts, with
  `QFont.setFeature(QFont.Tag("tnum"), 1)` (Qt ≥ 6.7). Numbers right-aligned, units in the column
  header.

### 2.3 Icons

- One open-licensed line icon set on a 20 px grid, Lucide (ISC) or Tabler (MIT), recoloured by the
  existing pipeline in `ui/icons.py` (extended to handle `currentColor` strokes). The equipment SVGs
  (`resources/icons/_*.svg`) stay. The page icons are redrawn at the same stroke weight.
- Replace every glyph: ▶ run, ■ stop, ⚠ warning, ✕ close, ⌃/⌄ collapse, ⋯ more, ▥ panes,
  ↗ open folder, ▾ menu. Translations hold text only.
- A custom `QIconEngine` renders each SVG at the requested size × the screen's pixel ratio, so icons
  stay sharp at 125–200 % scaling.

### 2.4 Component library (`ui/components/`)

Each component owns its stylesheet fragment, built from tokens. All of them appear in a developer
gallery window (`python -m marlim3_ui.gallery`), which the screenshot tests also use.

| Component | Replaces or adds |
|---|---|
| Button (primary, secondary, ghost, danger; 2 sizes); icon button with tooltip and shortcut | one-off `QPushButton` and `ghost_button` styles |
| Split button | Rodar ▾ |
| Segmented control | view switcher |
| Search field (icon, clear button, Ctrl+F focus) | filter text fields |
| Select, checkbox, radio, switch, number field with unit suffix | unstyled Fusion controls |
| Panel card and header (collapse, actions) | `Panel` and the `PaneSplitter` headers |
| Banner, for blocking or lasting problems only | `Banner`, used today for everything |
| Toast (saved, reloaded, added to batch…) | status-bar messages |
| Empty state (icon, title, hint, main action) | blank charts and tables |
| Status chip with a spinner while running | `StatusChip` with inline stylesheet |
| Activity indicator and popover (tasks with progress and cancel) | nothing today |
| Clickable breadcrumb for JSON paths | "Subir nível" and the path label |

### 2.5 Shell

Before (Tramo, window 900 px tall):

```
menu bar                                                         ~30 px
toolbar   Abrir Salvar Desfazer Refazer | ▶ Rodar ▾ | ○ status    ~40 px
document tabs                                                    ~40 px
view switcher  Tramo Tabela Resumo Texto Seções          ▥ ⋯     ~45 px
Tramo bar  ▶ Rodar  ○ status  Saída TPL/PPL  Salvar  path        ~80 px
content                                                          the rest
```

After:

```
menu bar (native; the global menu bar on macOS)                  ~28 px
command bar  open save undo redo | model › path | engine ▾ | Run ▾ Stop | status ▾ | search   ~40 px
document tabs ……………………………… Tramo Tabela Resumo Texto Seções   panes  more    ~36 px
content                                                          the rest
status bar  problems · tasks · engine · line/column              ~24 px
```

- About 130 px goes back to the content. The items only the Tramo bar has (results path, open
  folder, log, TPL/PPL, copy command, run again) move into the status chip's menu, which already holds
  most of them.
- The activity bar stays; its tooltips show the shortcuts (Ctrl+1…4).
- **Command palette** (Ctrl+Shift+P and Ctrl+K): searches every command, open tabs, recent files
  and JSON paths of the current model ("ir para /dutosProducao/3").

### 2.6 Responsive layout

- Minimum window 1024×640. Each pane's minimum becomes its header height, charts shrink, and rows of
  controls wrap (`FlowLayout` already does this).
- Tramo adapts to the window width:
  - 1600 px and wider: three columns, as today.
  - 1200–1600 px: XY beside the workbench, with Ajuda Contextual in a slide-out drawer.
  - Narrower than 1200 px: the panes become tabs (XY, Ambiente, Árvore, Edição).

  Pane sizes are remembered for each width range.
- Ambiente: the nine series checkboxes become one "Séries ▾" multi-select with chips, so the chart
  gets its height back.

### 2.7 Pages

| Page | Changes |
|---|---|
| Start | Recent files with folder, date and pin; demos as cards, one per folder; an engine card ("Motor 3.10.3" or "Nenhum motor — Configurar"); a highlighted drop zone while files are dragged over the window. |
| Tramo | The command bar replaces the Tramo bar. The XY controls move to a compact chart toolbar (fit, projection, colouring, export) instead of three rows. |
| Tabela / Edição | Breadcrumb path; validation shown on the cell (icon and message); units in the header; compact density. |
| Resumo | Cards for system, regime, fluid and lines. Per line: length, cells, smallest and largest cell (as links), an elevation sparkline and the list of equipment. |
| Texto | Line numbers, current-line highlight, bracket matching, folding, find/replace (Ctrl+F / Ctrl+H) and go to line (Ctrl+G). It stays on `QPlainTextEdit`; QScintilla is avoided because it has no PySide binding and is GPL or commercial. |
| Seções transversais | A legend for the layers; colours from the token palette. |
| Simulação | One run queue: the Lote list with a drop-zone empty state and a toolbar whose buttons are enabled only when they apply; the runs table with status chips and elapsed time; a details drawer; a log viewer with one searchable job picker. The engine warning becomes a banner with a "Configurar motor" button. |
| Resultados | An empty state (import a folder or files, drop zone, recent folders). "Este modelo ainda não tem resultados — Rodar" instead of "Pasta inexistente". Case colour swatches that match the chart lines. A searchable variable tree grouped by line, with units. Options in a drawer. |
| Ferramentas | A landing page with one card per tool. Each tool is laid out as input → options → output → run, with validation and a progress bar. Gerador de casos keeps its grid, under a proper toolbar. |
| Preferências | Icons in the side list and content in cards. The footer holds only Cancelar / Aplicar / OK; import and export JSON move to a "⋯" menu. Engine rows are checked as they are typed, with a "Testar motor" button. |
| Bottom panel | Severity icons and counts in the tab titles; opened from the status-bar items. |

### 2.8 Charts

- One module (`ui/design/charts.py`) styles every pyqtgraph plot from tokens: background, axes,
  tick font, grid, legend, crosshair and readout card.
- One categorical palette per theme replaces the four local palettes. It has 8–10 colours, safe for
  colour-blind users, each at least 3:1 against the chart background. Production and service keep
  their own colours. Above six series, dash patterns and markers also tell lines apart.
- Image export at 2× resolution, with an optional light "print" style for reports.

### 2.9 Feedback, motion and accessibility

- Toasts for short-lived notices; banners for problems that need action. Errors never appear only in
  the status bar.
- Short transitions only where they help the eye follow a change (pane collapse in about 120 ms,
  toast fade), turned off when the user chooses reduced motion.
- A spinner in the status chip while a run is going, and a real progress bar where progress is known
  (TPL/PPL, indexing, case generation).
- Every icon-only button has an accessible name and a tooltip (the code sets an accessible name in 25
  places today). F6 moves between regions; Esc closes drawers and the palette; every focusable
  component shows a focus ring. A high-contrast token set is used when the OS asks for it.

## 3. Target architecture

### 3.1 Layers

```
ui/    widgets only: shell, documents, pages, components, design
         ↓ binds to view-models and renders commands; no business rules
app/   uses Qt but no widgets: AppContext, CommandRegistry, Workspace,
       DocumentSession, RunService, TaskManager, Preferences,
       Notifications, language and theme managers, view-models
         ↓ calls
core/  pure Python (rule unchanged): documents, schema, geometry,
       jobs, results, study, settings, translation catalogues
```

import-linter checks these rules in CI: `core` imports neither `app` nor `ui`; `app` imports no
`QtWidgets`; `ui` uses `core` services only through `app`.

Proposed package layout:

```
marlim3_ui/
  core/              jobs/ and study/ become packages (3.8)
  app/
    context.py         AppContext, the composition root
    commands.py        CommandRegistry, menu specs, AppState
    workspace.py       windows, tabs, detach, session, recent files
    document.py        DocumentSession (today's DocumentController)
    runs.py            RunService (today's RunController)
    tasks.py           TaskManager, TaskHandle
    preferences.py     typed QSettings facade and migrations
    notifications.py   toasts, banners, error reports
    viewmodels/        simulation, results, generator, preferences
  ui/
    design/            tokens, typography, qss/, icons, charts
    components/        see 2.4
    shell/             MainWindow, CommandBar, ActivityBar, StatusBar, StartPage, BottomPanel, CommandPalette
    documents/         DocumentTab and its views
    pages/             simulation, results, tools, preferences
  resources/           icons, fonts, i18n/*.json, schemas in the bundle
```

### 3.2 One composition root, no globals

- `__main__.main()` builds one `AppContext` (preferences, settings store, job service, task manager,
  clipboard, notification hub, window registry, theme and language managers) and hands it to each
  window.
- `WINDOWS`, `CLOSED`, `QUITTING` and `OPEN_CONTROLLERS` become a `WindowRegistry` and a `Workspace`
  on the context. `services()` stays as a deprecated shim until its last caller is migrated, so the
  change lands in small steps.
- A pytest fixture builds a fresh context for each test.

### 3.3 Commands

```python
Command(id="file.save", title="menu.save", icon="save", shortcut=QKeySequence.Save,
        when=lambda s: s.document is not None and s.document.dirty,
        run=lambda ctx: ctx.workspace.current().save())
```

- Menus, the command bar, context menus, the tab menu and the palette are all generated from
  declarative specs (`MENUS = {"file": ["file.open", "file.recent", "-", "file.save", …]}`).
- `when` is evaluated against an `AppState` snapshot, which is recomputed when a state-change signal
  fires instead of being polled.
- A language switch relabels the actions in place, with no menu rebuild. Tooltips show the shortcut.
  A Preferências › Atalhos page can come later, exported with the settings.

### 3.4 Split the large classes

- `MainWindow` → `Workspace` (in `app/`: tabs, detach, session, recent files, close and quit rules)
  plus shell widgets, each under about 300 lines.
- `DocumentTab` stays the unit that moves between windows. Saving pane sizes moves to a
  `LayoutState`, and views register themselves (id, title, icon, panes), so adding a view does not
  mean editing `DocumentTab`.
- Simulação, Resultados, Gerador de casos and Preferências each get a view-model plus widgets. The
  view-model owns the state and commands and exposes Qt models: `QAbstractListModel` for the batch,
  runs, cases and variables; `QAbstractTableModel` for the generator grid. The widgets only bind and
  draw. Dynamic data shown today in `QListWidget`, `QTableWidget` or `QTreeWidget` moves to models,
  which brings sorting and filtering through proxy models.
- `ActiveDocument` exposes an explicit `DocumentAPI` protocol instead of `__getattr__`, so mypy can
  check it.

### 3.5 Preferences and persistence

- `Preferences`: one module lists every key with its type, default and migration
  (`ui.theme: "dark" | "light" | "system"`, `layout.bottom: bool`, …). No string keys anywhere else.
- User data moves out of QSettings: the batch list to `batch.json` beside the job history, and the
  settings draft to `settings.draft.json`.
- A version number for the preferences, with migrations (needed if the organization or application
  name changes).

### 3.6 Background work

- `TaskManager.submit(fn, title=…, cancellable=…, exclusive=…) -> TaskHandle`. `TaskHandle` is a
  QObject with `progress(int, str)`, `finished(object)`, `failed(Exception)` and `cancel()`. The
  TPL/PPL one-conversion-at-a-time lock becomes `exclusive="tplppl"`.
- `JobService` keeps its supervising threads and publishes through the same notification hub, so the
  Activity popover lists background tasks and runs together.
- Late results whose widget was closed are dropped by connecting with that widget as the context
  object, which replaces the manual `alive()` checks.

### 3.7 Language and theme as events

- Changing the language posts `QEvent.LanguageChange` to the application, and Qt passes it to every
  widget. A `Retranslatable` mixin implements `changeEvent` → `retranslate()`, so nothing depends on
  a hand-written chain.
- `ThemeManager.changed` regenerates the stylesheet. Widgets are styled through object names and
  dynamic properties, never inline `setStyleSheet`. Charts update through the chart module.
- The stylesheet is split into one template per component (`ui/design/qss/*.qss`) with `{token}`
  placeholders, compiled once per theme and font size. A test fails if a widget class used in the app
  has no rule.
- The translation catalogues move to `resources/i18n/pt-BR.json` and `en.json`; `tr()` keeps its
  signature. Tests check that both languages have the same keys, the same `{placeholders}` per key,
  and no glyphs in the values.

### 3.8 Split the large core modules (no behaviour change)

- `core/jobs.py` (1,017 lines) → `jobs/plan.py` (pre-checks, dependencies), `staging.py`,
  `process.py` (Popen, WSL, stop and kill), `history.py` (persistence, reconciliation) and
  `service.py` (queue, parallelism).
- `core/study.py` (852 lines) → `study/config.py`, `planner.py`, `generator.py`, `naming.py`.
- Public names are re-exported from each package's `__init__`, so imports and tests keep working.

### 3.9 Diagnostics

- `logging` set up at start-up: a rotating file in the app data folder (`logs/marlim3-ui.log`,
  5 files of 2 MB), with the level taken from `MARLIM3_UI_LOG`. Qt's own messages are routed into it
  with `qInstallMessageHandler`.
- `sys.excepthook`, `threading.excepthook` and `sys.unraisablehook` log the traceback and show a
  dialog that does not block the app (Copiar detalhes, Abrir pasta de logs).
- Ajuda menu: Abrir pasta de logs; Copiar informações de diagnóstico (app and `marlim3` versions,
  Qt/PySide6, OS, engines); Relatar problema (link to the repository's issues).

### 3.10 Quality checks

- A CI job on Linux runs `uv sync --group ui --group dev`, then the five UI test files off-screen.
  Windows runs them nightly.
- ruff (lint and format) for the package; mypy in strict mode on `core/` and `app/`, basic on `ui/`;
  import-linter for the layer rules.
- Visual regression tests: a script renders about 12 screens × 2 themes at fixed sizes with the
  bundled fonts, so the images are the same on every run, and compares them with reference PNGs
  within a small tolerance. Differences are uploaded as CI artifacts.
- CI builds the PyInstaller bundle on Windows and checks that it starts, opens a demo and quits.
- Speed targets, logged and checked: first window in under 2 s, the largest demo opened in under 1 s.

### 3.11 Packaging and identity

- One version source (`_version.py` / `importlib.metadata`) for the About box, the title of
  development builds and the Windows version resource.
- A Windows installer (Inno Setup, or WiX/MSIX): a Start-menu entry, the `.mr3` association made by
  the installer (the in-app offer stays for portable builds) and an uninstaller. The executable and
  the installer are signed, to avoid SmartScreen warnings.
- An optional update check against GitHub releases, off by default.
- One application identity (organization, app name, desktop file id), with a one-time migration of
  existing QSettings.

## 4. Roadmap

After each phase the app can ship: the A01–A48 tests pass and the screenshot differences have been
reviewed. Sizes are rough estimates for one developer who knows the code.

| Phase | Content | Done when | Size |
|---|---|---|---|
| 0. Safety net and quick wins | Qt tests and ruff in CI; reference screenshots of today's UI; logging and the crash dialog; the quick fixes below. | Qt tests run on every PR; an unhandled exception is logged and shown. | 1 week |
| 1. Design system | Tokens v2 with the contrast test; type scale (system fonts, by decision); a style rule for every control class; icon set and glyph removal (in code and translations); chart module and single palette; components; gallery. | No unstyled control class in use; no glyph icons; AA contrast test green. | 2 weeks |
| 2. Application layer | AppContext and composition root; CommandRegistry with generated menus; typed Preferences, user data out of QSettings; TaskManager; language and theme changes as events; translations as JSON. | No module-level mutable state in `ui/` (caches excepted); every command has an id, an icon and a shortcut. | 2 weeks (alongside phase 1 if there are two people) |
| 3. Shell | Command bar, tab strip with the view switcher, status-bar items, Activity popover, toasts, command palette, responsive Tramo, Séries picker, start page, `MainWindow` split. | Tramo content starts at most 150 px from the top of a 900 px window; the window fits 1366×768 and 1280×720; `MainWindow` under 300 lines. | 2 weeks |
| 4. Pages | Redesign and view-model for each page: Simulação, Resultados, Ferramentas / Gerador de casos, Preferências, Resumo, and the Texto editor. | No class in `ui/` above 25 methods; 2–3 engineers go from opening a model to editing, running and reading results without help. | 4 weeks |
| 5. Core split and distribution | `jobs/` and `study/` packages; mypy and import-linter checks; installer, signing, single version source; README screenshots; accessibility audit. | CI builds a signed installer; type and layer checks green. | 2 weeks |

Quick fixes for phase 0 (each under a day):

1. Simulação: give the empty-batch label its own row, so it wraps as a sentence
   (`ui/simulation_page.py:247`).
2. Enable Interromper and Interromper lote only while something runs; disable the single-case Rodar
   while no case is chosen.
3. Add the `control_border` and `text_subtle` tokens and style `QCheckBox`, `QRadioButton`,
   `QComboBox`, `QSpinBox` and `QDoubleSpinBox` with them in `ui/theme.py`.
4. Resultados: make the "Nenhuma variável" hint wrap or shorten with a tooltip; stop the Opções pane
   from being clipped; for a model never run, show "ainda não tem resultados" instead of
   "Pasta inexistente".

## 5. Success measures

| Measure | Today | Target |
|---|---|---|
| Minimum window size | 1007×836 | 1024×640 or smaller |
| Bars above the Tramo content (900 px window) | about 260 px | at most 150 px |
| Lowest contrast of text that is not disabled | 3.1:1 | at least 4.5:1 |
| Lowest contrast of control edges | 1.3:1 | at least 3:1 |
| Control classes without a style rule | 8 | 0 |
| Glyphs used as icons | about 15 kinds | 0 |
| Largest class in `ui/` | 79 methods | at most 25 |
| Qt tests in CI | skipped | every PR |
| Unhandled exceptions | lost in the windowed build | logged and shown |

## 6. Risks

| Risk | How it is contained |
|---|---|
| Regressions in an app built to a specification | Each phase keeps the A01–A48 tests green; refactors land behind unchanged tests; screenshot differences are reviewed in each PR; no feature is removed without a decision. |
| Moving away from the VS Code extension's layout | Layout changes are recorded in the README's "Differences from the VS Code extension" section, as today. |
| Preferences lost when keys or the app identity change | Versioned preferences with migrations, and a test. |
| Font and icon licences | OFL, ISC or MIT only; licence notices bundled. |
| Limits of pyqtgraph | Chart styling and export kept in one module. |
| Scope creep | A page's redesign and its refactor ship in the same series of PRs; nothing is left half-migrated between phases. |

## 7. Decisions needed

1. ~~Default theme~~: **decided, follow the system** with dark as fallback.
2. ~~Icon set~~: **decided, Lucide** (ISC) for actions and states; the in-house domain icons stay.
3. ~~Fonts~~: **decided, keep system fonts**; nothing is bundled.
4. Remove the Tramo bar? Acceptance criterion A22 would then be met by the command bar alone.
5. Is a code-signing certificate available for the Windows installer?
6. Order: design system first (visible sooner) or application layer first? Recommended: phase 0,
   then phases 1 and 2 together.

## 8. Progress

### Phase 0: done

| Item | Where |
|---|---|
| Qt tests and ruff in CI | `.github/workflows/ui.yml`: ruff, then every `tools/marlim3_ui/tests/test_ui_*.py` off-screen on Linux for each pull request that touches the interface; Windows nightly. |
| Reference screenshots | `python -m marlim3_ui.devtools.screenshots`: 14 screens × 2 themes at 1480×900 with a `manifest.json` (versions, font, minimum window size); uploaded by CI as `ui-screenshots`. |
| Logging and crash dialog | `diagnostics.py` (rotating log, `MARLIM3_UI_LOG`, never fatal: the temporary folder when the data folder cannot be written; hooks for the main thread, other threads and background tasks), `ui/errors.py` (*Erro inesperado* dialog, *Ajuda › Abrir pasta de logs* / *Copiar informações de diagnóstico*). |
| Quick fix 1–2 (Simulação) | The batch message has its own row; Rodar needs a case; Interromper and Interromper lote are enabled only while their runs are active. |
| Quick fix 3 (controls) | `control_border`, `text_subtle` and `disabled` tokens, all AA on every background (tested); `ui/style.py` draws checkboxes and radio buttons; combo and spin boxes are styled, with themed chevrons. |
| Quick fix 4 (Resultados) | "Nenhuma selecionada" with an explaining tooltip; Opções shows all its controls at 1480×900 (labels beside fields, long items elided); "ainda não tem resultados" for a model never run. |

Measures after phase 0: lowest text contrast 4.6:1, lowest control-edge contrast 3.1:1, Qt tests in
CI on every PR, unhandled exceptions logged and shown. The minimum window size is phase 3's; the
screenshot manifest now records it on every run.

Left for later phases:

- Import sorting and `ruff format`: ruff's isort would put every name of a wrapped import on its own
  line, and formatting would rewrite most files. Both are worth one dedicated change once phase 1 has
  settled the code. `B905` (`zip()` without `strict=`) and the naming rules (`N`, many Qt method
  names) are not enabled yet.
- At the smallest window height (about 850 px) the Opções pane still scrolls for its last row; the
  options drawer of phase 4 removes the pane.
- ~~Qt's own translations (`qtbase_pt_BR`) are not loaded, so standard dialog buttons are in English
  (phase 2, with the translations).~~ Done in phase 2.
- `QSortFilterProxyModel.invalidateFilter()` (Gerador de casos) is deprecated in PySide6 6.12.

### Phase 1: done

Decisions: Lucide icons, system fonts, follow the system theme (dark fallback).

| Item | Where |
|---|---|
| Tokens v2 | `ui/design/tokens.py` (no Qt): primitive ramps → semantic roles per theme (`border` is now `separator`) → `Metrics` per density. Every text role 4.5:1 and every edge/status role 3:1 on every background, tested. |
| Theme modes and density | *Exibir › Tema* and *Preferências › Geral*: Seguir o sistema (default; re-applied when the OS switches), Escuro, Claro; Confortável (32 px controls, 28 px rows) or Compacta (28/24), both scaling with the font size. `--theme system\|dark\|light`. |
| Type scale | `TYPE_SCALE` (caption, body, strong, title, heading, display) relative to the system font; sentence-case panel titles; tabular digits in tables and trees (`ui/style.py`). |
| Style rule for every control class | New rules for group boxes, plain-text views, sliders, progress bars, scroll areas and chart views; `test_every_control_class_in_use_has_a_style_rule` opens every page, view and dialog and fails on a class the stylesheet never names. |
| Icons | Lucide SVGs in `resources/icons/lucide` behind semantic names (`ui/icons.py`); an `SvgIconEngine` renders at the screen's pixel ratio and reads colours at paint time, so icons follow theme switches. No glyph stands in for an icon in code or translations (`test_ui_icons.py` scans both). |
| Charts | `ui/design/charts.py`: six Okabe–Ito-based colours per theme, each 3:1 on the chart background and ≥ 10 ΔE apart for deuteranopia, protanopia and tritanopia (tested); series 7+ change dash and marker. All four local palettes removed. PNG export at 2×; SVG export drawn by Qt. |
| Components | `ui/components/`: `button` roles and `SplitButton` (Rodar), `SegmentedControl`, `SearchField` (all six filters), `Switch`, `NumberField`, `IconLabel`, `StatusChip` (spins while running), `EmptyState`, `Breadcrumb` (Edição's path), `Toast` (notices such as *Copiar informações de diagnóstico*). |
| Gallery | `python -m marlim3_ui.gallery` (live theme, density and font switches; `--save`); the screenshot script adds `<theme>-gallery.png`. |

Bugs found and fixed on the way: SVG chart export failed on every chart (pyqtgraph 0.14's SVG
exporter cannot read the path data current Qt writes); the PNG export scaled the axis text but not
the lines; the run chip read "{count} em execução" because a translation key was defined twice
(now tested: the full tables never redefine a base key).

Measures after phase 1: control classes without a style rule 0; glyphs used as icons 0; lowest text
contrast 4.6:1 and control edges 3.1:1 in both themes.

Left for later phases:

- Toasts, the command bar and the status-bar items are in the component library; the shell that
  places them (and the Activity popover) is phase 3.
- `Switch`, `SegmentedControl` and `NumberField` are ready but not yet used by a page: Preferências
  and Resultados adopt them in their phase-4 redesign, where their layouts change anyway.
- An icon placed beside text on a push button sits about 2 px closer than Qt's toolbar spacing.

### Phase 2: done

| Item | Where |
|---|---|
| Translations as JSON | `resources/i18n/pt-BR.json` and `en.json` (sorted keys); `core/i18n.py` is a loader and `tr()` kept its signature. Tests: same keys and `{placeholders}` in both languages, no glyphs. Qt's own strings (`qtbase_*`) now follow the language, so standard dialog buttons read *Salvar* / *Cancelar*. |
| Typed preferences | `app/preferences.py`: every key with its type, default and allowed values (`Key`), and the per-name families (`Family`: pane sizes, table columns, chart units); values come back typed from the ini file, and a hand-edited bad value falls back to the default. A version number with migrations: version 1 moves the batch to `batch.json` and the settings draft to `settings.draft.json` beside the job history. A test fails if a key is spelled anywhere else. |
| AppContext | `app/context.py`: the composition root, attached to the `QApplication`; it holds the services, the `TaskManager`, the `Workspace` and the theme state. `__main__` builds it; tests install a fresh one per test; tools such as the gallery get a default one on first use. |
| Workspace | `app/workspace.py`: the windows, the recently closed tabs and the open documents (were `WINDOWS`, `CLOSED`, `QUITTING`, `OPEN_CONTROLLERS`). |
| TaskManager | `app/tasks.py`: `submit(fn, title, cancellable, exclusive, owner)` → `TaskHandle` (`progress`, `finished`, `failed`, `cancel`). An owner's destruction drops late results; `exclusive=` and named locks replace the per-tool cancel events and the TPL/PPL lock; an unhandled failure reaches the error dialog. |
| Language and theme as events | `ui/live.py`: Qt's `LanguageChange` and a `THEME_CHANGE` event go to every window and down to each widget, parents first; widgets mix in `Retranslatable` / `Themed` and update only themselves. The hand-written chains through the window, tabs and pages are gone (tested), and an OS scheme change uses the same path. |
| Commands | `app/commands.py`: 52 commands, each with an id, a translated title, an icon and its shortcuts, plus `AppState` predicates for enabled and checked. `ui/command_actions.py` makes one `QAction` per command; the menu bar, toolbar, tab menu and window shortcuts are generated from `MENUS`, `TOOLBAR` and `TAB_MENU`. Menus relabel in place on a language change; tooltips show the shortcut. |
| No module state | `test_ui_app_state.py`: no `global` statement in `ui/` or `app/`, and no module-level container that is changed at run time, except two listed caches (tree icons, XY renderers). The theme state moved to `context().theme`. |

The "done when" criteria:

- *No module-level mutable state in `ui/` (caches excepted)*: met and tested, `app/` included.
- *Every command has an id, an icon and a shortcut*: every command has an id and an icon. Shortcuts:
  29 of the 42 window commands have one. Seven are new (reload, move tab to window, sort, stop, stop
  all, add to batch, open results), and F11 now works beside the platform's full-screen key. **13 have none, on
  purpose**: the three theme and two language choices, *Reabrir as abas ao iniciar*, *Saída TPL/PPL*,
  *Abrir no editor externo*, *Mostrar na pasta*, *Motor de simulação* and the three *Ajuda* entries.
  These are choices from a list, settings, or rare actions, and keys spent on them would be hard to
  remember and would collide with the editor's own. They are listed in `WITHOUT_SHORTCUT`, which the
  tests keep exact. The 10 tab-menu commands act on the tab that was right-clicked and have no
  shortcut; their window twins do.

Differences from the plan as written:

- A command's `run` names a method of the window (`"save"`, `"set_theme"` with `args`) instead of a
  lambda on the context: the actions still live in `MainWindow` until the phase-3 split, and the
  names keep `app/commands.py` free of widget code.
- `AppState` is recomputed by the window's existing update calls (document, run and tab changes),
  not by a separate signal hub; the Activity popover of phase 3 is the natural place for that hub.
- Theme changes travel as an event, not as a `ThemeManager.changed` signal, so every widget is
  reached the same way as for the language. The stylesheet split into `qss/*.qss` templates (3.7)
  is not done: the single generated stylesheet works, and the split pays off with the phase-3 shell.
- `ui/services.py` remains as a deprecated re-export of `app/services.py`; no module of the
  application imports it any more (some tests still do). `services()` remains as a shortcut for
  `context().services`.

Left for later phases:

- Session, recent files, detach and the close and quit rules are still in `MainWindow`
  (1,043 lines); the phase-3 split moves them to the `Workspace`.
- `DocumentSession`, `RunService`, notifications and view-models (3.1) are phases 3 and 4.
- The import-linter rules of 3.1 are phase 5; for now `test_ui_app_state.py` checks that `app/`
  imports no `QtWidgets`.
- A Preferências › Atalhos page could edit the shortcuts; command ids are stable for that.


### Phase 3: done

| Item | Where |
|---|---|
| Command bar | `ui/shell/command_bar.py`: one row with the file commands (icons, tooltips with shortcuts), the breadcrumb of the selected JSON path (each level selects that node), the window's engine, **Rodar ▾** (`run_menu.py`), Interromper, the status chip with its results menu, and the palette button. The Tramo bar and the old top bar are gone. |
| View switcher in the tab strip | `DocumentTab.view_bar` sits in the tab widget's corner (`DocumentTabWidget`), follows the current tab and moves with a detached tab. |
| Status bar | `ui/shell/status_bar.py`: problems, Activity, line and column (Texto only), engine. State only: notices are toasts, errors banners. |
| Activity popover | `ui/shell/activity.py`: a spinner and count while anything runs; the popover lists simulations (stop), lock-holding operations such as TPL/PPL, conversions and case generation (cancel, last progress message), and titled background tasks (progress bar, cancel when cancellable). |
| Command palette | `ui/shell/palette.py` and `app/palette.py` (ranking, tested without widgets): Ctrl+K for tabs, recent files, enabled commands and the current model's JSON paths; Ctrl+Shift+P for commands (`>`); `/` or `@` for paths. Fuzzy, case- and accent-insensitive. |
| Responsive Tramo | `ui/overview/responsive.py`: three columns from 1600 px; 1200–1599 px Ajuda Contextual in a drawer (rail on the right edge, ▥ menu, Ctrl+Alt+B; Esc closes); below 1200 px the columns are tabs (Gráfico / Modelo). `PaneSplitter.detach/attach` keep the toggles and menus working while the pane is in the drawer. The XY/workbench split is remembered per width class. |
| Small screens | Panes in a vertical `PaneSplitter` scroll their body instead of adding their minimums up: the window's minimum height went from 779 to 526 px. Minimum window 1024×640. |
| Séries picker | `ui/components/multi_select.py`: Ambiente's nine checkboxes are one **Séries ▾** menu (stays open while ticking; ambient, then walls) with removable chips. |
| Start page | `ui/shell/start_page.py`: recent files with folder, date and pin (pins stay when a file leaves the recent list); one card per demo folder (six, then *Todos os demos…*); the engine card; `drop_overlay.py` lights the window up while files are dragged over it. |
| `MainWindow` split | `main_window.py` assembles the window (255 lines). Behaviour: `ui/shell/tab_host.py` (tabs, panels, detach), `command_targets.py` (what the commands run, `state()`), `window_rules.py` (session, closing and quitting, drops, app-wide messages), `activity_bar.py`, `file_menus.py`. Recent and pinned files, the session's paths and `find_tab` moved to `app/workspace.py` (`recentChanged` refreshes every start page). |

The "done when" criteria, measured with the demo model at `/dutosProducao/0` (`test_ui_layout.py`):

- *Tramo content starts at most 150 px from the top of a 900 px window*: **116 px** (was 257).
- *The window fits 1366×768 and 1280×720*: met; both sizes are kept exactly, and the minimum is
  1024×640. At 1024 px some fixed-width controls are tight (the Resultados folder buttons elide
  their labels, the XY plot is small in Tramo's Gráfico tab); every page is usable but not roomy.
- *`MainWindow` under 300 lines*: **255 lines**, tested together with every `ui/shell` module
  (each under 300). Honestly: much of the window's behaviour moved into three mixins
  (`TabHost`, `CommandTargets`, `WindowRules`) rather than into separate objects, so the class
  still has many methods through inheritance. The phase-4 view-models and a `DocumentSession`
  are what will make those genuinely independent.

Differences from the plan as written:

- The narrow layout makes the two Tramo **columns** tabs (Gráfico / Modelo), not every pane; the
  panes inside each column still collapse from their headers. One tab per pane would hide the
  link between the XY plot and Ambiente, which share the measured-length axis.
- At 1200–1599 px the drawer starts closed (it covers Edição when open); opening it there is not
  saved as the Ajuda Contextual preference, so a wide window keeps its own choice.
- The window's default size (1480×900) is in the medium class, so a first run shows Ajuda
  Contextual as the drawer rail, not as a third column.
- The Activity popover reads the job service, the task locks and titled tasks directly; there is
  no separate notification hub yet.
- Toasts existed from phase 1; phase 3 routed the status-bar notices (tab notices, chart export
  messages) to them. Progress messages still flash in the status bar as well as in Activity.

Left for later phases:

- Views and pages keep their logic in widgets (phase 4: view-models, `DocumentSession`,
  `RunService`).
- The stylesheet is still one generated string in `ui/theme.py`; the `qss/*.qss` split (3.7) did
  not become necessary.
- The palette lists commands, tabs, files and paths, but not settings or Preferências sections.

### Phase 4: done, with gaps listed below

| Item | Where |
|---|---|
| View-models | `app/viewmodels/`: `simulation.py` (batch, runs, logs; what each button may do), `generator.py` (columns, matching, preview, configurations), `preferences.py` (engine ids, defaults, the hint for an executable as typed, engines found in the engine folder). They use Qt signals but no widgets and are tested with fake services in `test_ui_viewmodels.py`. |
| Simulação | `ui/simulation_page.py` with `ui/simulation/{batch,runs,logs}.py`: Lote with its path field on its own row; runs with state chips, elapsed time, a details drawer (closed at first) and ⋯ for recover and clear; the engine warning is a banner with *Configurar motor*. |
| Ferramentas and Gerador de casos | `tools_page.py`: a landing page with one card per tool and *Todas as ferramentas* to go back; the converters as input → options → output → run, checked as typed, with a busy bar. `ui/generator/`: Entrada / Opções / Saída, a toolbar (Modo, Chaves, Linhas; add, duplicate, remove, sequence), the value grid, a column inspector, a preview and a run row with progress. |
| Preferências | `settings_page.py`: icons in the side list, cards, engine cards checked as typed with *Testar motor*; footer ⋯ (export, import JSON), Cancelar, Aplicar, OK. |
| Resultados | `results_parts.py`: an empty state (import, drop zone, recent folders); case swatches in the chart colours; Opções in a drawer over the chart. |
| Texto | `core/text_tools.py` (bracket pairs outside strings, fold ranges, search; no Qt) and `ui/edit/code_editor.py`: gutter with line numbers and fold markers, current line, bracket match, find/replace bar (Ctrl+F, Ctrl+H, F3/Shift+F3, Esc; replace all is one undo step), go to line (Ctrl+G). Still `QPlainTextEdit`. Tested in `test_ui_text_editor.py`. |
| Resumo | Cards for the model and for each line: length, cells, smallest and largest cell (links), an elevation sparkline. |
| Seções transversais | A legend of the layers (label, material, thickness) drawn with the section. |
| Tramo XY | One compact toolbar: Produção, Serviço, Projeção, Cor; ⋯ for mirrored service, cell boundaries and equal scale; fit and export as icon buttons (the ambient chart's export too). |
| Tabela / Edição | In lists of objects the header shows the unit (`angulo (rad)`); a value the schema rejects shows a warning icon and the schema's message in its tooltip (validated once per document revision). |
| Class size | `test_ui_app_state.py::test_no_ui_class_has_more_than_25_methods`. |

The "done when" criteria:

- *No class in `ui/` above 25 methods*: **met** (largest now 25; it was 79 before phase 3 and 48
  at the start of this phase). Honestly, not every split made the code more independent:
  `CommandTargets` became three mixins (`FileTargets`, `RunTargets`, `AppTargets`) that
  `MainWindow` still inherits together; `DocumentController`'s seven "apply drafts, then edit"
  operations are generated by one factory (`_command`) and do not count as `def`s; `PlotView`
  keeps two thin delegates (`set_crosshair`, `set_axis_unit`). The real moves were
  `document_parts.py` (view bar, layout memory, banner messages, file actions),
  `plot_menu.py` (crosshair, axis units, the chart menu), `FileWatch`, `ColumnWidths` and the
  pure XY functions (`project`, `color_stats`, `segment_color`).
- *2–3 engineers go from opening a model to editing, running and reading results without help*:
  **not measured**. It needs a session with real users and an engine; nothing here can stand in
  for it.

Differences from the plan as written:

- Resultados keeps one variable pane per line (Produção, Serviço) with a filter and the units in
  the names, not a single tree grouped by line.
- ~~Resumo has no list of equipment per line yet.~~ Fixed after phase 5: each line card lists
  its equipment by position, each a link to its input.
- ~~Tabela shows units in the header only for lists of objects.~~ Fixed after phase 5: in a single
  object (key/value rows) the key shows the unit, `angulo (rad)`; copying keeps the bare key.
- Problems show as icon and tooltip, not as an inline message under the cell.
- In the default window the XY toolbar takes two rows in Tramo's left column (it took three).
- There is no `DocumentSession` or `RunService` yet: Simulação, Gerador and Preferências have
  view-models; Resultados, Tramo and the document views keep their logic in widgets.

Known gaps:

- ~~The full XY toolbar's labels are set once; switching language live does not relabel them.~~
  Fixed after phase 5.

### Phase 5: done, except signing, which needs a certificate

| Item | Where |
|---|---|
| `jobs/` and `study/` packages | `core/jobs/` (`common`, `process`, `plan`, `staging`, `history`, `service`) and `core/study/` (`config`, `naming`, `planner`, `generator`); each `__init__` re-exports the old names, so callers did not change. |
| mypy | `core/` and `app/` pass `mypy --strict` (they had 149 and 143 errors in the default mode). PySide6 short enum names were rewritten to their qualified form (`Qt.ItemDataRole.UserRole`), which the stubs declare. `ui/`, the gallery and the dev tools: default mode, keyword Qt properties exempted, and a ratchet (`devtools/mypy_ratchet.py`) on the 352 remaining errors (1,272 at the start). Configuration in `pyproject.toml`. |
| import-linter | Three contracts in `pyproject.toml`: `core` imports no Qt, `app` or `ui`; `app` imports no `ui` or pyqtgraph; layers `ui` > `app` > `core`. That `app` imports no `QtWidgets` stays a test (`test_ui_app_state.py`): import-linter cannot name a module inside an external package. |
| CI | *Types and layers* job in `ui.yml`; `ui-installer.yml` for the Windows build, now a portable zip (the installer step was dropped after phase 5; the `.iss` stays for a manual build). |
| Single version source | `__version__` reads `_version.py` (the product version, 3.10.3), no longer a separate `0.1.0`: About box (marked *versão de desenvolvimento* from source), diagnostics, the Windows version resource written by the spec, the installer. |
| Identity and migration | `app/identity.py`: organization *Marlim3*, application *Marlim 3* (was *Marlim3 UI*), desktop file `marlim3-ui`, version. On the first start under the new name, QSettings, `settings.json` and the data folder are copied once (`test_ui_identity.py`). |
| Installer | `packaging/marlim3-ui.iss` (Inno Setup 6): Start menu, optional desktop icon, `.mr3` association (same ProgID as the in-app offer), uninstaller; per-user by default. |
| Signing | In `ui-installer.yml`, with `signtool`: executable, uninstaller and installer, when the secrets `WINDOWS_CERT_PFX` and `WINDOWS_CERT_PASSWORD` exist; otherwise an unsigned installer and a warning. |
| Update check | *Ajuda › Procurar atualizações ao iniciar*, off by default; `core/updates.py` (one request to the GitHub releases API, version comparison), a notice when newer. |
| `--smoke-test` | Starts, shows the window, quits with 0; CI runs it on the bundle. |
| Accessibility | `test_ui_accessibility.py`: no visible icon-only button without a name and tooltip on any page or model view (it found the search fields' clear and search-icon buttons, now named); F6 / Shift+F6 regions (`ui/shell/regions.py`, registered commands); Esc closes the palette; focus-ring rules. High-contrast token sets (`design/tokens.py`, AAA text) chosen when the OS asks (`QStyleHints.accessibility().contrastPreference()`, Qt 6.10+), followed live. |
| README screenshots | `docs/screenshots/` (English interface, both themes), from the screenshot tool (`--lang en`, `--results`). |

The "done when" criteria:

- *Type and layer checks green*: **met**, as described above: strict on `core`/`app`, a ratchet,
  not zero, on `ui`. Run locally (mypy 2.4.1, import-linter 2.17); the CI job has not run yet
  because it runs on pull requests to `main`.
- *CI builds a signed installer*: **not met yet**. The workflow builds, smoke-starts, packages
  and signs, but the signing steps run only with a code-signing certificate in the repository
  secrets, which this work cannot provide. Neither the Windows workflow nor the Inno Setup
  script has been run here (no Windows machine). What was checked: the spec builds a Linux bundle
  with the version resource, and that bundle passes `--smoke-test`.

Known gaps (updated after the phase):

- The ratchet allows 193 mypy errors in `ui/` (352 at the end of the phase). The typed host
  (`ui/shell/host.py`) now covers `CommandTargets`, `TabHost` and `WindowRules`; `Panel` declares
  what `PaneSplitter` sets on it; the item models take `QPersistentModelIndex` as Qt's do. Most
  of what is left is `X | None` that the code knows is set (`layout()`, `currentWidget()`).
- High contrast follows the OS preference, or *Exibir › Tema › Alto contraste*. It has been tested
  by simulating the preference, not on a real high-contrast desktop.
- The accessibility test covers buttons, regions, Esc on the palette and on a drawer (which now
  takes the focus when it opens and gives it back), and focus-ring rules; it does not check
  reading order with a screen reader.

Fixed after the phase:

- The full XY toolbar relabels on a language change (`FullXYView.retranslate`).
- `_ChartTab.style()` (Resultados) hid `QWidget.style()`; renamed `curve_style()`. Found by mypy.
- The new application name moves the settings files. The old ones are kept; a user who goes back
  to an older version sees their settings as they were before the migration.

### After phase 5: new features

| Feature | Where |
|---|---|
| Timeline (*linha do tempo*) | `core/timeline.py` (tracks and changes from every active `tempo` schedule; the run's simulated time from the engine's `Tempo=` lines), `ui/edit/timeline.py` (`TimelineBar` in a `TimelinePanel`: one line in a pane at the top of each model tab and Resultados tab, above every view; symbols, ramps, instant tooltips, zoom and pan, run progress). Tests: `test_ui_timeline.py`. A first version had one row per object in a pane of the XY column; it became a single line on request, then a pane of its own (hidden and shown like the others, listed by ▥). `widgets.PanesButton` is the ▥ menu of every page with panes (Modelos, Resultados, Simulação, Gerador de casos). |

Limits of the timeline: progress comes from the engine's standard output (kept in memory while
the run goes, read back from the run's `stdout.log` otherwise). It is measured against the open
model's `tempoFinal`, which may have been edited since the run started.
