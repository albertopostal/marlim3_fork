# Marlim 3 UI (PySide6)

Desktop interface for the Marlim 3 simulator: a reimplementation of the
functional specification `ESPECIFICACAO-FUNCIONAL-0.1.29.md` (VS Code
extension 0.1.29) in Python/Qt. Follows the system's light or dark theme (dark when it has no
preference), or a fixed theme chosen in *Exibir › Tema*; PT-BR/EN.

The interface is its own uv project in this folder (`pyproject.toml`, `uv.lock`), apart from the
engine's at the repository root. Run it from `tools/`, so `marlim3_ui` is importable:

```bash
cd tools
uv run --project marlim3_ui python -m marlim3_ui [a.mr3 b.mr3 ...] [--theme system|dark|light] [--lang pt-BR|en]
uv run --project marlim3_ui python -m marlim3_ui --add-to-batch a.mr3 b.mr3
uv run --project marlim3_ui python -m marlim3_ui --smoke-test   # start, show the window, quit (checks a build)
```

## What the interface uses from the engine repository

Only `resources.py` names paths outside this folder (`tests/test_ui_engine_contract.py` checks it, and
fails when one of them is renamed upstream):

| What | From the repository | Why |
|---|---|---|
| `ENGINE_FILES` | `docs/schemas/branch.{pt,en}.json`, `docs/schemas/leituraAP.pt.json` | the editor's forms and the parametric analysis editor |
| | `_version.py` | the repository's version, written in TPL/PPL headers and shown in About |
| | `tools/marlim3/_output_headers.py`, `tools/marlim3/_conversores/_conversor_marlim3_tplppl.py` | the TPL/PPL converter, loaded from source |
| | `tools/marlim3/translations.json` | models written with English keys |
| `ENGINE_DIRS` | `demos/` | *Arquivo › Demos*, shipped beside the executable |
| `ENGINE_BUILD_ICONS` | `tools/marlim3_desktop/assets/icons` | the executable's icon (build only) |
| `ENGINE_BINARY_DIR` | `tools/marlim3` | an engine built in the repository, offered in *Preferências › Motores* |

The MR2 and FLOWedit imports run in a separately configured Python with the `marlim3` package installed
(`resources/convert_adapter.py`), not in the interface. The CI workflows also run when one of these files
changes. Everything else here (`pyproject.toml`, `uv.lock`, `.gitignore`, tests) belongs to the interface,
so the repository root stays as upstream has it.

| | |
|---|---|
| ![Start page, dark theme](docs/screenshots/dark-start.png) | ![Tramo of a model, dark theme](docs/screenshots/dark-tramo.png) |
| ![Simulação, light theme](docs/screenshots/light-simulation-model.png) | ![Resultados, light theme](docs/screenshots/light-results-model.png) |

*Start page and a model's Tramo (dark); Simulação and Resultados (light). Made off-screen by
`python -m marlim3_ui.devtools.screenshots` (see Tests), with no engine configured.*

## Window

A slim bar on the left switches between pages: **Modelos**, **Simulação**,
**Resultados**, **Parametrização/VFP**, **Biblioteca**, **Ferramentas** and, at the bottom, the **Preferências** dialog.

The **command bar** is one row: Abrir, Salvar, Desfazer, Refazer (icons; the
tooltips name them with the shortcut), two indicators of the open model, each a menu
to change it: **Transiente / Permanente** (`configuracaoInicial.transiente`; Transiente adds
a minimal `tempo` object when the model has none, and says so) and **BlackOil / Tabela /
Composicional** (`modeloFluidoTabelaFlash` and `modeloFluidoComposicional`, both written;
the engine reads the table flag first). A change is one undo step; an injector model picks
its fluid in `CondicaoContPocInjec`, so its fluid indicator is disabled. Then the **path** of the selection in the
current model (`model.mr3 › dutosProducao › 0`; a level selects that node), the
window's **engine ▾**, **▶ Rodar ▾** (the arrow: adicionar ao lote, TPL/PPL,
abrir resultados, motor), Interromper while a run is going, the **status** of the
current model (its **▾**, when a simulation finished or failed: Ver log, Abrir
resultados, Abrir pasta, TPL/PPL, copy the error / results path / command, Rodar
novamente), **⌕**, the command palette, and a folder icon that opens the open model's folder
(where *Saída TPL/PPL* writes its .tpl/.ppl files, beside the .mr3).

The **status bar** holds state only: the model's problem count (a click shows
them), what is running (a spinner and a count; a click opens **Atividade**, the
list of simulations, conversions and long tasks with their progress and a way to
stop each), the cursor's line and column in Texto, and the engine. Notices that
need no action appear as toasts over the window; errors as a banner.

The **command palette** (Ctrl+K, or the ⌕ button) searches the open tabs, recent
files, commands and the current model's JSON paths; Ctrl+Shift+P opens it on
commands (`>`), and `/` or `@` searches paths. Matching is fuzzy and ignores case
and accents.

- Each model opens in its own tab under **Modelos**, on **Tramo**.
  - The **linha do tempo** is a pane along the top of the tab, above every view (it hides
    and comes back like the other panes): one thin line as
    wide as the tab, with every change of the model over simulated time on it (valves, chokes,
    ESPs, sources, the separator, the time step, the pig launch). Each change is its object's
    XY symbol where the change begins, over a bar for the ramp to the next row of its `tempo`
    table; symbols closer than their size (or at the same instant) merge into one with a
    count. Hovering a symbol shows at once the whole schedule of each object in it, the rows
    of that change marked; a click selects the object. The wheel zooms the time axis
    (Shift+wheel pans), dragging pans, a double click or the fit button shows the whole
    simulation; the dashed tick is `tempoFinal`. While the case runs, the line fills up to the
    time the engine has reached (read from its output: the transient loop's step lines, or its
    "% da simulacao alcancado" lines when the model has no screen output), with the time and
    percentage at the right; after the run the mark stays where it stopped, coloured by the
    outcome. Models with Portuguese keys only, as for the XY. The views
  (**Tramo**, **Permanente**, **Tabela**, **Resumo**, **Texto**, **Seções transversais**, **Fluidos**, then
  **▥** and **⋯**) sit in the tab strip beside the tabs, so they take no row of
  their own.
  - **Fluidos**: three panes. **Fluidos** (the main one) has a row per fluid object (each
    production fluid, the complementary fluid, the gas) and a column per key, edited in place;
    a key the object lacks shows its default, greyed, and is added when written; + adds a
    production fluid (a copy with a free id). **Opções de fluido** is a form of the fluid options
    of `configuracaoInicial`, the PVT file (`pvtsimArq`, with a file picker that writes the name
    relative to the model) first; keys absent from the model show the default in italics.
    **Usos dos fluidos** lists where each fluid is used, as the engine reads it (`ipr`, sources,
    `iniFluidoP`, `condicaoPressao`, the service line, complementary shares, dry gas sources),
    flags ids that no fluid has, and a row selects its key. Rules in `core/fluids.py`.
  - **Tramo** (formerly *Visão Geral*): on the left the **XY** (projections, colouring, cell boundaries,
    PNG/SVG) over the **Condições ambientais e paredes** chart (its **Séries ▾**
    menu chooses the curves, shown as removable chips); on the right
    the **Árvore** (JSON tree) and the **Edição** (table) side by side, with
    the **Ajuda Contextual** (card of the selected property and the schema
    property list with descriptions) below them.
  - **Permanente**: Tramo's XY and Ambiente (they move between the two views) beside a short
    form of what a steady-state run uses, in place of Árvore and Edição. **Configurações**:
    service line, XY mode and the line origins (shown when they apply), the annulus–tubing
    coupling steps (`acopColAnulPermForte`) and the production time; empty fields show the
    schema default. **Fluidos**: the fluid model (as in the command bar), the PVT file with a
    picker, the fluid type and the production fluids (API, RGO, gas density, BSW) edited in
    place. **Modelo de escoamento**: *Usar modelo de deslizamento* (`tipoModeloDrift`); on, one
    slip correlation for every flow pattern (`correlacoesPorArranjo`; only the options the three
    patterns share); off, a vertical and a horizontal black-box model and the transition angle
    (inclination from the horizontal, as the XY draws it): *Aplicar* asks with the number of
    production ducts whose `correlacaoMR2` changes. **Condições de contorno**: every pressure,
    temperature and flow rate of the separator, IPRs, gas injection, sources and injector in one
    table (Ativo, Objeto, Grandeza, Valor, Unidade), filtered by Pressões / Temperaturas /
    Vazões; double click edits a value, and *Definir como / Somar / Multiplicar por* applies to the
    selected rows (or to every row shown), after a confirmation with the count. A series is
    edited at its first value, the one a steady-state run reads. Every change is one undo step.
    A transient model shows a note with *Mudar para permanente*. Rules in `core/steady.py`.
  - Tramo follows the window's width: from 1200 px the two columns, with Ajuda
    Contextual always below Árvore and Edição; below 1200 px the two columns become
    tabs, **Gráfico** and **Modelo**. The split between the columns is remembered.
  - **Tabela** shows the same Árvore, Edição and Ajuda Contextual at full
    size (they move between the two views, so expansion and drafts carry over).
  - Every pane resizes and hides from the chevron in its header. A hidden pane gives
    its space to the others and leaves a small round button over the edge of the pane
    that took its place (click to show it again); when every pane of a column is
    hidden, the column goes and the other one takes the width. The
    **▥** button at the top right lists the panes of the current view (every view: Linha do
    tempo; Tramo: XY, Ambiente, Árvore, Edição, Ajuda Contextual; Permanente: XY, Ambiente; Tabela: Árvore, Edição,
    Ajuda Contextual; Texto: Árvore) to show or hide them, plus *Mostrar todos
    os painéis*. Every page with panes has the same button: Resultados (beside
    Tendências · Perfis · Resumo: Linha do tempo, Pastas / casos and the panes of the view),
    Simulação (Lote, Status das execuções, Logs, Detalhes) and the Gerador de casos (Prévia). Árvore and Ajuda Contextual (Ctrl+B / Ctrl+Alt+B) apply to
    every tab; sizes and collapsed panes are remembered.
  - **Texto** has its own Árvore on the left for navigation: a click moves
    the text to that node.
  - **⋯** holds *Ordenar pelo schema*, *Abrir no editor externo*, *Mostrar na
    pasta* and *Copiar caminho*.
- The bottom panel (Ctrl+J, or the ⚠ counter in the status bar) shows the
  **Problemas** of the current model, the **Execuções** (right-click: stop,
  view log, open results / output folder / model) and the **Log** tail of a run.
- With no model open the page shows the recent files with their folder and date
  (pinned files first; the pin at the end of a row, or right-click: abrir, fixar,
  mostrar na pasta, copiar caminho, remover), the demos as cards, and the
  engine with a button to set it up. Files dragged over the window light it up;
  dropped models open as tabs and folders go to Resultados. The window starts in
  **Simulação**.
- The window fits 1280×720 (its minimum is 1024×640): stacked panes scroll their
  content instead of growing past the screen.
- Opening a file that is already open focuses its tab, in whichever window.
- Right-click a tab: salvar, rodar, adicionar ao lote, copiar caminho, mostrar na
  pasta, abrir no editor externo, mover para nova janela, fechar / fechar
  outras / fechar à direita. Middle-click closes a tab; dragging a tab off the
  tab bar moves it to a new window with its undo history and drafts.
- Closing a window asks once for every unsaved tab (Salvar todos / Descartar /
  Cancelar).
- Only one Marlim 3 runs per user: launching it again (or opening a `.mr3`
  from the file manager) opens the files as tabs in the running window.
  `--new-instance` opts out.
- The tabs of the last session reopen at start (*Exibir › Reabrir as abas ao
  iniciar*).
- Settings, job history, the batch and the TPL/PPL lock are shared by all windows.

Every menu entry, toolbar button and shortcut comes from one table of commands
(`app/commands.py`): each has an id, a title, an icon and its shortcuts, and
shows the same label, icon and enabled state wherever it appears. Tooltips show
the shortcut. Standard keys follow the platform (⌘ on macOS); the table below
gives the Windows and Linux keys.

| Shortcut | Action |
|---|---|
| Ctrl+K / Ctrl+Shift+P | Ir para… (command palette) / Paleta de comandos |
| Ctrl+O / Ctrl+N / Ctrl+Shift+T | Abrir / Nova janela / Reabrir aba fechada |
| Ctrl+S / Ctrl+Shift+S / Ctrl+Alt+S / Ctrl+Shift+R | Salvar / Salvar como / Salvar todos / Recarregar |
| Ctrl+W / Ctrl+Shift+M | Fechar aba / Mover para nova janela |
| Ctrl+Tab, Ctrl+PgDown / Ctrl+Shift+Tab, Ctrl+PgUp | Próxima / anterior aba |
| Ctrl+1 … Ctrl+6 / Ctrl+, | Modelos, Simulação, Resultados, Parametrização/VFP, Biblioteca, Ferramentas / Preferências |
| F5 / Shift+F5 / Ctrl+Shift+F5 | Rodar / Interromper the current model / Interromper todas |
| Ctrl+Shift+B / Ctrl+Shift+E | Adicionar ao lote / Abrir resultados |
| Ctrl+Z / Ctrl+Y (Ctrl+Shift+Z) / Ctrl+Alt+O | Desfazer / Refazer / Ordenar pelo schema |
| Ctrl+B / Ctrl+Alt+B / Ctrl+J | Árvore / Ajuda Contextual / bottom panel |
| F11 / Ctrl+Q | Full screen / Sair |

Without a shortcut, on purpose: the theme and language choices, *Reabrir as abas
ao iniciar*, *Saída TPL/PPL*, *Abrir no editor externo*, *Mostrar na pasta*,
*Motor de simulação* and the *Ajuda* entries (`WITHOUT_SHORTCUT`; the tests keep
the list exact and reject two commands sharing a key).

**Keyboard and accessibility.** F6 and Shift+F6 move the focus between the window's
regions (side bar, command bar, the model's tree, view and inspector, bottom panel,
status bar); Esc closes the palette, drawers and the find bar; every focusable control
shows a focus ring, and every icon-only button has an accessible name and a tooltip.
A drawer takes the focus when it opens and gives it back when Esc closes it. When the
operating system asks for more contrast, or with *Exibir › Tema › Alto contraste*, a
high-contrast set of the theme is used (text at least 7:1, edges 4.5:1).

## Right-click menus

| Where | Items |
|---|---|
| Every chart (XY, ambient/walls, Tendências, Perfis) | Copiar imagem, Copiar dados (TSV), Salvar imagem (PNG/SVG), Exportar CSV, Redefinir zoom (also double-click and Home), Ajustar eixo Y aos dados visíveis, Modo do mouse (arrastar / zoom por retângulo), Grade, Legenda, Cursor com leitura; Escala log (Y) on Tendências and Perfis; on a curve: Ocultar / Mostrar só esta série, Copiar valores da série. |
| XY | On a duct or equipment: Editar na tabela, Mostrar na Árvore, Ir para o Texto; Ajustar à geometria, Projeção, Coloração and Limites de células. A click on a symbol or duct selects it in Árvore and Edição; a double click opens it in Edição. Fitting (and the view until you zoom or pan) takes in every symbol, also those pushed off a line by their neighbours. Tooltips on symbols and ducts stay until the pointer moves away. |
| Tabela | Copiar célula / linha, Copiar, Colar, Adicionar / Remover linha, Restaurar valor padrão (from the schema), Mostrar ajuda, Ir para o Texto. |
| Texto | The standard editing items, Formatar JSON (undoable), Mostrar nó na Árvore. |
| Seções transversais drawing | Copiar imagem, Salvar imagem. |
| Árvore, document tabs, recent files, Problemas, Execuções | See above. |
| Simulação › Lote | Rodar selecionados, Abrir, Mostrar na pasta, Remover, Limpar lote. |
| Simulação › status table | Interromper, Ver log, Abrir resultados, Abrir pasta de saída, Copiar comando, Recuperar, Remover da lista. |
| Resultados › cases | Mostrar / Ocultar, Mostrar só este caso, Mostrar todos, Abrir modelo, Mostrar na pasta, Saída TPL/PPL, Remover da lista. |
| Gerador de casos | Grid and column headers: Copiar, Colar, Limpar células, Preencher sequência, Duplicar / Remover coluna; preview: Copiar nome do caso, Copiar prévia. |

## Pages and views

| Page or view | What it does |
|---|---|
| Tramo | XY with a compact toolbar (Produção, Serviço, Projeção, Cor; ⋯ for mirrored service, cell boundaries and equal scale; fit and export as icons; the same choices in the chart's right-click menu) over the ambient/wall chart, beside Árvore, Edição and Ajuda Contextual. |
| Permanente | Tramo's XY and Ambiente beside Configurações, Fluidos, Modelo de escoamento (drift correlation for every pattern, or vertical/horizontal black-box models by inclination) and Condições de contorno (pressures, temperatures and flow rates in one table, edited one by one or several at once). |
| Árvore | JSON tree with context menu: add object/key from the schema, activate, copy/cut/paste between files, go to object or to the Text. |
| Tabela · Resumo · Texto · Seções | Edição at full size (paging, copy/paste blocks; the unit shows beside the name, `angulo (rad)`, in the header of a list of objects and beside each key of a single object; a value the schema rejects has a warning icon and the message in its tooltip). Resumo: cards for the model and for each line (length, cells, smallest and largest cell as links, the equipment by position, each a link to its input, an elevation sparkline). Texto: JSON editor with line numbers, folding, bracket matching, current-line highlight, find/replace (Ctrl+F, Ctrl+H, F3; replace all is one undo step), go to line (Ctrl+G), schema hover and 350 ms consolidation. Seções: a click draws the section with a legend of its layers (label, material, thickness); the table button opens it in Tabela; U/TEC. |
| Ajuda Contextual | Path, unit, default and description of the selected property (`-` when the schema has none); schema property list (property, type, unit, default, description; required and options in the tooltip). |
| Problemas (bottom panel) | Syntax, schema and geometry problems of the current model; a click goes to the Text. |
| Simulação | One screen: the **Lote** (path field, files, folder, drag and drop; the count hides while the batch is empty) beside the **runs** (state chips, elapsed time, a details drawer, ⋯ for recover and clear) over the **Logs** of the selected run (1 s tail, filter, autoscroll); each is a pane that hides to a small button, listed by ▥. Without an engine a banner offers *Configurar motor*. Rules in `app/viewmodels/simulation.py`. |
| Resultados | Two tabs: **Caso atual**, the case of the model open in Modelos (its last run's folder, else where it will be written), with Pastas / casos hidden whenever the page opens; **Múltiplos resultados**, which takes folders and files to compare cases. Both have the same panes (Linha do tempo, Pastas / casos, Gráfico, Dados hidden at first, Produção, Serviço, Opções) and a header with Tendências · Perfis · Resumo, **Atualizar** and **Atualizar automaticamente** (on by default: while the page is shown, the result files are compared every few seconds and read again when they change, so a transient run's results appear as it writes them) and ▥. Tendências keeps different variables per position: the list edits the position chosen above it, *Todas as posições* holds variables drawn at every position, and every position with variables is drawn. Perfis: one time slider, marked on the timeline; *Escala fixa (simulação inteira)*, on by default, holds each Y axis at the run's minimum and maximum. Steady-state cases (a summary, no trend files) open on **Resumo permanente**: one Dados pane with the file's header and every value in it (the table's columns, then the *nome = valor unidade* lines: Variável, Valor, Unidade) and CSV, under the timeline; no chart or chart options there. A folder of hundreds of files opens in a fraction of a second (only each file's header is read to list positions). |
| Gerador de casos | A page of its own (after Resultados), in two tabs. **Gerador de casos**: Entrada, Opções and Saída sections, a toolbar (Modo, Chaves, Linhas; add, duplicate, remove, sequence), the value grid, a column inspector, a preview and a run row with progress; rules in `app/viewmodels/generator.py`. **AP / VFP** (steady state only: the tab says so, and a banner warns while the open model is transient, with a button that switches it to Permanente): the parametric analysis file (`leituraAP.json`, schema `docs/schemas/leituraAP.pt.json`) in three panes: **Seções** (Geral and every sweep section, checked when present, *VFP* marking the ones VFP tables need), **Edição** (the general settings as a form, or the section as a table: one row per instance, its index column naming the model item it picks among the active ones, one column per sweep written `10, 20, 30` or `10:30:10`), with **Tabela** below it (every sweep of the file as a column, its values down the rows, edited in place; a header click opens its section), and **Verificação** (the number of cases, the problems: schema, VFP rules, grouped lengths, indexes and regime of the open model, and the file as it will be written). The bar opens the open model's file (`arquivoAP` in its folder, loaded on its own when nothing is being edited), a new one or another, saves, undoes and redoes, and *Usar no modelo* sets `AP` and `arquivoAP` (relative) in the model in one undo step; rules in `core/ap_input.py`. |
| Biblioteca | Profiles kept as JSON files in a library folder (*Pasta da biblioteca*, by default `Documentos/Marlim3/Biblioteca`; *Alterar pasta…* and the folder icon), one tab per kind: **Temperatura** (ambient temperature, °C, in `temperatura/`) and **Velocidade** (ambient current speed, m/s, in `velocidade/`). **Perfil** (left): the saved profiles (a click opens one), a name, the table Y (m) × value (Ctrl+V or *Colar* takes two columns from a spreadsheet; the rows keep their order), Novo / Salvar / Excluir. **Gráfico** (right): the profile and, for the open model, the values each line would get. The Y of the ducts comes from the geometry: with XY (`modoXY`) the model's own coordinates, otherwise from the angles with the surface at 0, as the XY chart draws it; *Referência de Y* switches. Outside the table the end values hold (the status says when ducts leave its range). **Aplicar ao modelo atual** writes `tempExterna` / `velExterna` in `condicoesIniciais` of every active production and service duct: both ends and every profile point inside the duct, merged with the duct's `compInter`, the other series re-interpolated onto the merged positions, after a confirmation, as one undo step. **Aplicar a vários modelos…** does the same on chosen files (open ones as an unsaved edit, the others written in place) and lists the result per file. **Aplicar como condição inicial** (Temperatura only) writes `temp` (used when `condicaoInicial` is 0). Rules in `core/library.py`. |
| Ferramentas | A landing page with one card per tool (*Todas as ferramentas* goes back). The converters (Marlim2 → Marlim3, FLOWedit → Marlim3, through the configured Python and `marlim3` package) are laid out as input → options → output → run, checked as you type, with a busy bar; TPL/PPL single and multiple keep their own form. |
| Preferências (dialog) | Sections with icons (Geral, Motores, Execução, Python e conversores, Marlim2 legado), content in cards. Motores: up to 10 engine cards, native/WSL, the executable checked as it is typed and a *Testar motor* button; the name is suggested from the executable's version (`Marlim3-v3.10.3-linux-x64` → `3.10.3`). Footer: ⋯ (export, import JSON), Cancelar, Aplicar, OK. Rules in `app/viewmodels/preferences.py`. *Simulação › Configurar motor…* opens it on Motores. |

## Tables

Every table and multi-column list (Edição, Árvore, Ajuda Contextual, Seções
transversais, Problemas, Execuções, Simulação status, Resultados data and
summary, Gerador de casos) shares the same behaviour (`ui/table_tools.py`):

* **Header titles wrap** over up to three lines, breaking at spaces, then at
  camelCase / `_` boundaries (`condicoes|Iniciais`), inside a word only when
  needed; a longer title ends with "…" and shows whole on hover.
* **Right-click on the header**: show or hide each column (*Mostrar todas as
  colunas* brings them back; the last visible column cannot be hidden),
  *Ajustar colunas à largura* (columns share the visible width, each keeping
  its longest title word whole when there is room; with too many columns the
  table scrolls again), *Ajustar colunas ao conteúdo*, *Quebrar linha no
  cabeçalho*. On the Gerador de casos the column items (sequence, duplicate,
  remove) come first.
* **Copy for spreadsheets**: read-only tables copy the selected cells with
  Ctrl+C as TSV (cells with tabs, line breaks or quotes are quoted like Excel
  does); the header menu also has *Copiar seleção com cabeçalhos* and *Copiar
  tabela inteira*. Edição and Gerador de casos keep their own Ctrl+C / Ctrl+V,
  which paste cell blocks copied from Excel/LibreOffice.
* Choices are remembered per table (hidden columns by position, or by title
  for tables whose columns depend on the data; in the Edição per path, so
  hiding a column of `dutosProducao` applies to every duct but not to
  `dutosServico`). Fit to width is on by default, except for the Resultados
  data table, whose many columns keep their widths and scroll.

## Layout

| Package | Role |
|---|---|
| `app/` | Qt but no widgets: `AppContext` (`context.py`, the composition root attached to the `QApplication`: services, tasks, workspace, theme state), `TaskManager` (`tasks.py`: background work with progress, cancel, owners and exclusive locks), `Workspace` (windows, recently closed tabs, open documents, recent and pinned files, the session's paths, the tab that shows a file), typed `Preferences` with migrations (`preferences.py`), commands (`commands.py`), services (`services.py`: settings, jobs, batch). |
| `core/` | Pure Python, no Qt: strict JSON parser with spans, revisioned `Document`, editing/structure/clipboard, schema help and initial values, geometry/thermal/ambient/equipment, DAT reader and results service, jobs (queue, staging, WSL), study planner/generator, converters, TPL/PPL, settings. |
| `ui/` | Widgets: main window (activity bar, toolbar, menus), document tabs (`document_tab.py`, `document_tabs.py`), Ajuda Contextual (`inspector.py`), collapsible panes (`PaneSplitter` in `widgets.py`), bottom panel (`bottom_panel.py`), `PlotView` with the common chart menu (`plotting.py`), `ActiveDocument` (the current tab for window-wide pages), single instance, themed icons, launcher, one module per page; `command_actions.py` turns the commands into actions, `live.py` sends language and theme changes as events (widgets mix in `Retranslatable` / `Themed`). No module keeps mutable state: shared state lives on `context()`. |
| `ui/shell/` | The window's frame and behaviour: `command_bar.py` (with `run_menu.py`), `status_bar.py` and `activity.py` (Atividade), `palette.py` (ranking in `app/palette.py`), `start_page.py`, `drop_overlay.py`, `activity_bar.py`, `file_menus.py`, and three mixins of `MainWindow`: `TabHost` (tabs, panels, detach), `CommandTargets` (what the commands run) and `WindowRules` (session, closing and quitting, drops, app-wide messages). `main_window.py` only assembles them (under 300 lines, tested). |
| `ui/overview/responsive.py` | Tramo by window width (two columns or column tabs); the drawer Resultados' Opções use. |
| `ui/design/` | The design system, no Qt: `tokens.py` (colour primitives, semantic roles per theme, type scale, density metrics) and `charts.py` (the categorical chart palette per theme, series styles, export scale). `ui/theme.py` turns them into the palette and stylesheet. |
| `ui/components/` | Reusable widgets built only from the tokens: buttons and `SplitButton`, `SegmentedControl`, `SearchField`, `Switch`, `NumberField`, `IconLabel`, `StatusChip`, `EmptyState`, `Breadcrumb`, `MultiSelect` (menu and chips), `Toast` (and `Panel`, `Banner` from `widgets.py`). `python -m marlim3_ui.gallery` shows them all. |
| `resources/` | Equipment SVGs, interface icons (`icons/ui`, recoloured from the theme; `icons/lucide`, the Lucide set under the ISC licence), app icon, WSL launcher (`run-wsl.sh`), converter adapter (`convert_adapter.py`). Schemas come from `docs/schemas`. |
| `diagnostics.py` | Pure Python: logging set-up, hooks for unhandled exceptions, diagnostic information. `ui/errors.py` shows the errors and `ui/style.py` (a Fusion proxy style) draws checkboxes and radio buttons from the theme. |
| `devtools/` | Developer tools, not bundled: the reference screenshot script. |
| `gallery.py` | Developer tool: every token, type role, icon and component in one window (`--theme`, `--density`, `--save file.png`). |

Edits are text splices over the original file, so formatting, key order and
number spelling of untouched content survive a save. Every write declares the
revision it was based on.

## Running simulations

Engines are configured in **Preferências › Motores**. A run:

1. asks to save unsaved inputs open in any window (refusing cancels);
2. checks each engine once (`-h` must list `-i -d -o -p`), the JSON, the
   dependencies (recursively through auxiliary JSON) and path collisions;
   schema warnings are recorded but never block;
3. asks once before replacing existing results (moved to a private backup);
4. queues one job per case × engine; at most *parallelism* run at a time;
   several engines write to sibling folders `<base>_<engine id>`;
5. stages the model and dependencies in a private folder (references are
   rewritten only in the copies) and starts the engine without a shell;
6. derives the outcome: failure evidence (`FALHA`, `FATAL`, …) beats exit
   code 0, a confirmed stop is "cancelled", partial results are kept.

Jobs still running when the application closed come back as *não
reconciliado* and keep their folder locked until you confirm the old process
ended. WSL engines (Windows only) run through `run-wsl.sh`, which records the
process group so a stop signals only that group.

## Logs and unexpected errors

The interface logs to `marlim3-ui.log` in the `logs` folder of its data folder
(Windows `%APPDATA%\Marlim3\Marlim3 UI\logs`, Linux
`~/.local/share/Marlim3/Marlim3 UI/logs`, macOS
`~/Library/Application Support/Marlim3/Marlim3 UI/logs`): the start-up line
with the versions, jobs (queued, state changes, stops), files that could not be
opened or saved, Qt's own warnings and every unhandled exception with its
traceback. The file rotates at 2 MB and keeps four older copies. The level is
`INFO`; set `MARLIM3_UI_LOG=DEBUG` (or `WARNING`…) before starting for more or
less detail. Logging never stops the interface: when that folder cannot be
written, the log goes to `marlim3-ui-logs` in the temporary folder (`%TEMP%` on
Windows), and failing that to the console only. *Copiar informações de
diagnóstico* shows which file is in use.

An unhandled exception, on any thread or in background work, opens the
*Erro inesperado* dialog: the summary, the traceback, **Copiar detalhes**
(diagnostic information and tracebacks, ready for a bug report) and **Abrir
pasta de logs**. Errors that arrive while it is open are added to it.
*Ajuda › Abrir pasta de logs* and *Ajuda › Copiar informações de diagnóstico*
(versions, platform, screen, engines, log file) are always available.

## Tests

From this folder (`tools/marlim3_ui`), with the configuration in its `pyproject.toml`:

```bash
uv sync --group dev
QT_QPA_PLATFORM=offscreen uv run pytest            # tests/ (about half an hour); or name files: tests/test_ui_core.py
uvx ruff@0.17.6 check                              # lint
# Types and layers:
PYTHONPATH=.. uv run --with mypy==2.4.1 mypy --strict -p marlim3_ui.core -p marlim3_ui.app
PYTHONPATH=.. uv run --with mypy==2.4.1 python -m marlim3_ui.devtools.mypy_ratchet
PYTHONPATH=.. uv run --with import-linter==2.17 lint-imports
```

Test names cite the acceptance IDs (A01…A48) of the specification. On Linux
without a display, Qt also needs `libegl1`, `libgl1`, `libxkbcommon0`,
`libfontconfig1` and `libdbus-1-3`. `test_ui_theme.py` checks the WCAG AA
contrast of the theme tokens in both themes; `test_ui_charts.py` checks the
chart palette for contrast and for the three common colour-vision
deficiencies; `test_ui_icons.py` fails on a text glyph used as an icon;
`test_ui_shell.py` fails on a control class without a stylesheet rule;
`test_ui_app_state.py` fails on a `global` statement or mutable module state in
`ui/` or `app/`, and on a class in `ui/` with more than 25 methods;
`test_ui_viewmodels.py` tests the page view-models without widgets;
`test_ui_text_editor.py` tests brackets, folding and find/replace of Texto; `test_ui_live.py` fails on a hand-written retranslate or
apply_theme chain; `test_ui_preferences.py` fails on a preference key spelled
outside `app/preferences.py`; `test_ui_layout.py` checks where Tramo content
starts at 900 px, that the window fits 1366×768 and 1280×720, the width classes,
and that `main_window.py` and every `ui/shell` module stay under 300 lines;
`test_ui_accessibility.py` fails on a visible icon-only button without an accessible
name and a tooltip (on every page and view of a model), checks that F6 / Shift+F6
move the focus through the regions (activity bar, command bar, tree, view, inspector,
bottom panel, status bar), that Esc closes the palette and that every focusable
control class has a focus ring; `test_ui_identity.py` checks the single version
source, the one-time migration of the settings of the earlier name, and the update
check.

`core/` and `app/` pass `mypy --strict`. `ui/`, the gallery and the dev tools are
checked in the default mode, without the keyword-property errors PySide6's stubs
cause, and with a ratchet (`devtools/mypy_ratchet.py`): CI fails when their
remaining errors (193, from 1,272 at the start) grow.
import-linter checks the layers: `core` imports no Qt, `app` and `ui`; `app`
imports no `ui` (and, a test, no `QtWidgets`); `ui` > `app` > `core`.

The *Desktop UI* workflow (`.github/workflows/ui.yml`) runs ruff, the type and
layer checks and all the UI tests off-screen on Linux for every pull request that touches the
interface, and on Windows every night. It also uploads reference screenshots
(artifact `ui-screenshots`) so a change to the interface can be reviewed by
eye. To take them locally:

```bash
QT_QPA_PLATFORM=offscreen PYTHONPATH=.. uv run python -m marlim3_ui.devtools.screenshots shots/   # from tools/marlim3_ui
```

That writes `<theme>-<screen>.png` for about 14 screens in both themes, plus
`<theme>-gallery.png` (the whole component gallery), at
1480×900 (`--size`, `--themes`, `--only`, `--scale 2` for HiDPI images,
`--model`), and `manifest.json` with the versions, the font and the window's
minimum size. Settings are isolated in a temporary folder.

## Windows build

One-folder PyInstaller bundle (`Marlim3-UI\Marlim3-UI.exe`), built natively on
Windows (PyInstaller does not cross-compile):

```bat
cd tools\marlim3_ui
uv sync --group build
uv run --group build pyinstaller packaging/marlim3-ui.spec --noconfirm
```

To ship an engine with the interface, put its executable in
`dist\Marlim3-UI\engine\` (or build with `MARLIM3_ENGINE=<path to the
executable>` and the spec copies it there). At first start, when no engine is
configured, the app adds it as the default engine, named from its version;
engines already configured are never touched. Without it, set the engine in
*Preferências › Motores*. Schemas, icons
(equipment and interface), the WSL launcher and the converters' adapter are
bundled. The spec also collects the data file of `rfc3987_syntax` (imported by
`jsonschema`); without it the bundle stops at start-up. The same spec builds a
Linux bundle, handy as a quick check before building on Windows
(`Marlim3-UI --smoke-test` starts it, shows the window and quits with code 0).

**Version and identity.** The interface has its own version, `version` in this
folder's `pyproject.toml` (26.1.0 first; raise it for each release), released
under `ui-v<version>` tags: the About box (which says *versão de desenvolvimento*
when run from source), the diagnostics, the update check (the newest `ui-v*`
release; the engine's `v*` releases are skipped), the archive names and the
Windows version resource read it. The About box and the diagnostics also show the
repository's version (`_version.py`), which the TPL/PPL converter writes.
The application is *Marlim 3* (organization *Marlim3*, desktop file
`marlim3-ui`, `app/identity.py`); on the first start under this name the settings,
`settings.json` and the data folder of the earlier name *Marlim3 UI* are copied once
(the old copies stay, for an older version still installed).

**Portable version.** The *Desktop UI portable* workflow
(`.github/workflows/ui-installer.yml`; on `ui-v*` tags, weekly, by hand, and on
pushes and pull requests that touch `packaging/`, this folder's `pyproject.toml`,
`uv.lock` or `resources.py`, the engine files listed above, or the workflow) builds the
bundle, smoke-starts it and uploads it as a zip (artifact
`Marlim3-UI-windows-portable`, file `Marlim3-UI-<version>-windows-portable.zip`).
Unzip anywhere and run `Marlim3-UI\Marlim3-UI.exe`; nothing is installed, and the
`.mr3` association is offered from inside the app. Settings still go to the user
profile, not beside the executable. The executable is signed when the repository
has the secrets `WINDOWS_CERT_PFX` (a base64 `.pfx`) and `WINDOWS_CERT_PASSWORD`;
without them it is unsigned (SmartScreen asks once: *More info › Run anyway*) and
the run says so in a warning.

`packaging/marlim3-ui.iss` (Inno Setup 6) can still wrap the bundle into an
installer by hand (`iscc /DAppVersion=3.10.3 tools\marlim3_ui\packaging\marlim3-ui.iss`);
CI no longer builds it.

**Update check.** *Ajuda › Procurar atualizações ao iniciar* is off by default.
When on, each start makes one request to the GitHub releases API of
`petrobras/marlim3`; a newer version shows a notice with its link. Nothing is
downloaded or installed.

## Differences from the VS Code extension

Host-specific items are adapted, not copied:

* Workspace trust and `hidePanelOnFocus` are VS Code concepts. The setting is
  kept in the settings JSON for exchange with the extension but has no effect.
* The `.mr3` association is offered once at first start (*Preferências › Geral › Associar
  arquivos .mr3* applies it later); `.json` is never touched.
* The TPL/PPL converter runs in-process (it is bundled) instead of through a
  Python child process; staging in `.conversion-<id>`, confirmation before
  publishing and the single-conversion lock are the same.
* A file is open in one tab at a time, in any window: opening it again focuses
  that tab. External saves reload clean tabs and ask when there are unsaved edits.
* Navigation is reorganised for a desktop app (spec §2.1 was the extension's
  tab layout); every behaviour is kept. See *Where each acceptance criterion
  lives* below.
* Changed on request from the spec's wording: a click on a cross section
  draws it (the row's table button opens Tabela, spec §5.4 said the click
  opens it); a double click on the Tramo XY selects the object in the
  Edição beside it (*Editar na tabela* in its menu opens Tabela); the
  selected-property card shows `-` instead of *Não informado*.
* The profile indexer indexes every instant of every PERFIS file (the
  extension took only the first instant per file).

## Where each acceptance criterion lives

| Criteria | Where to check them in this interface |
|---|---|
| A01 | Open a `.mr3`: a tab opens on Tramo with the Árvore and the Edição; nothing is fetched. |
| A02 | First start, *Preferências › Geral › Associar arquivos .mr3*. |
| A03–A07 | Tabela (cell drafts, save without leaving the cell, lists shown as `20,30`) and Texto. |
| A05 | Invalid JSON: the tab banner (Ir para o Texto, ⋯) and Texto; other views suspended. |
| A08, A12 | Ajuda Contextual (help for the selected property, always visible below the Edição). |
| A09, A10, A17–A20 | Tramo XY: clicking a symbol reveals it in the Árvore beside it (expanded if collapsed). |
| A11 | Every pane collapses from its header; also from the ▥ button; Árvore / Ajuda Contextual with Ctrl+B, Ctrl+Alt+B; drafts are applied first. |
| A13 | Tabela › Subir nível. |
| A14–A16 | Árvore right-click (add from the schema, activate, copy/paste between files). |
| A21 | Seções transversais. |
| A22 | Toolbar **Rodar** (engine chosen with ▾, default engine otherwise) and the Tramo bar. |
| A23–A28 | Simulação (Lote, status of the runs, Logs), the bottom panel's Execuções, the tab banner for recovery. |
| A29–A32 | Resultados (cases on the left, charts in the centre, controls on the right). |
| A33–A35 | *Modelo › Marlim3 → TPL/PPL*, Resultados, Ferramentas › Marlim3 → TPL/PPL. |
| A36–A45 | Ferramentas › Gerador de casos. |
| A46 | Preferências › Importar configurações. |
| A47 | Preferências › Motores (WSL). |
| A48 | The PyInstaller bundle (Windows build above). |

## Demos, engines folder and result replacement

- **Arquivo › Demos** lists the `.mr3` models in `demos/` beside the executable
  (the repository's `demos/` when running from source; `MARLIM3_DEMOS_DIR`
  overrides it), one submenu per demo folder. The packaging spec copies each
  demo folder's files (not their result sub-folders) into `dist/Marlim3-UI/demos`.
- **Preferências › Motores › Incluir motores da pasta engine** adds every
  `Marlim3*` executable of `engine/` beside the executable that is not listed
  yet, named from its version.
- Replacing existing results no longer asks by default (the old files still go
  to a private backup). **Preferências › Execução › Confirmar antes de
  substituir resultados existentes** brings the question back (`confirmReplace`
  in the settings JSON).
- The XY legend sits in the top-left corner.


## Id references, font size

- Keys that hold another item's id (`indiFluidoPro`, `indFluidoPro`,
  `indFluido` → `fluidosProducao`; `idMaterial` → `material`; `idCorte`,
  `indSecTrans` → `secaoTransversal`; `idFormacao` → formation properties) show
  the item's label beside the id in Edição and the Árvore (`3 · Cimento`; fluids
  without `rotulo` show `API · RGO`). Editing offers the existing items; the id
  alone is stored and copied. An id that matches no item shows a warning icon;
  right-click › *Ir para …* selects the referenced item. The table lives in
  `core/references.py` until the schema carries the link (`x-ref`).
- **Preferências › Geral › Tamanho da fonte**: a list whose first item is the
  default, *Padrão (N pt)* (the system font, at least 9.5 pt, plus 2 points),
  then 8–24 pt. It applies at once to every window; chart tick labels keep
  their size.
- **Theme and density** (*Exibir › Tema*, or *Preferências › Geral*): *Seguir o
  sistema* (the default) follows the operating system's light or dark setting
  and switches with it; *Escuro* and *Claro* fix the theme. *Compacta* shows
  more rows in tables and trees (28 px controls and 24 px rows instead of 32
  and 28). Interface text uses the system font; numbers in tables use tabular
  digits so columns line up.
- Engine rows left empty (no name, no executable) are removed when Preferências
  closes, on *Aplicar* and at start-up (so the bundled engine is still added).

## Axis units on charts

Right-click an axis (or use the chart menu › **Unidades dos eixos**) to show it
in another unit of the same quantity: length (m, km, ft…), pressure (kgf/cm2,
bar, psi, kPa…), temperature (C, F, K), time (s, min, h, d), flows, density,
viscosity, gradients, power. Only the tick labels change; the data, copies,
CSV and the readout keep the file's units. Each chart (XY, Ambiente,
Tendências, Perfis, and the stacked Serviço chart) remembers its own choice per
source unit; *Unidades do arquivo* goes back. An axis always shows the unit checked
in that menu (no automatic prefix: m stays m; choose km for kilometres). Conversions live in `core/units.py`; units of the
model inputs are not converted (a later phase).
