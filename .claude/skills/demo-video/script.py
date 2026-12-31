"""What the films say and in which order: the only file to change for another text, another order or another length.

VOICE: id -> what is said. A scene of ``scenes.py`` says a line with ``say(id)`` and waits for it to end.
LONG: the scenes of the long film, in order, with the chapter that starts at each (empty: the one before goes on).
SHORT: the short film, cut from the same takes: each line of VOICE that it says, the words under the picture, and the
pictures: (scene, mark, seconds after the mark, seconds of the take). They are played faster or slower to last as long as
the line. NAMES: how the two files end. SECONDS: how long they are; film.py finds the pauses that give it.
CARDS: the words of the first and the last picture. SOUNDS: how to say a word that is written another way.

This is the English film. With DEMO_LANG=pt, script_pt.py takes the place of these texts; the scenes are the same.
"""
import importlib
import os

VOICE_NAME = "af_heart"
VOICE_LANG = "en-us"
SPEED = 0.95
NAMES = {"long": "10min", "short": "2min"}
SECONDS = {"long": 600.0, "short": 120.0}
SUBTITLES = "eng"
SOUNDS = {"UI": "U I", "3D": "3-D"}

VOICE = {
    "title": "Meet Marlim 3 UI, a desktop interface for the Marlim 3 multiphase flow simulator. "
             "This is a tour of its first version: build a model, run it, read the results, and study what comes next.",
    "start": "The start page keeps your recent models, the ready-made demos and the engine one click away.",
    "new1": "And you never start from a blank file. New model writes a producer well, a flowline with its riser, "
            "or a whole gathering network, from a few numbers.",
    "new2": "They begin with ordinary values. Type yours in the units you have, and they are converted for you.",
    "new3": "The model opens complete, and ready for a steady-state run.",
    "new4": "One click, and the whole well has its results.",

    "open": "Now for something bigger: a subsea well with a pump, gas lift, a flowline, a riser, and a long shutdown.",
    "flow1": "Click any equipment on the drawing, and the tree, the editor and the help go straight to it.",
    "flow2": "Values are edited in place, with their units beside them, and every change can be undone.",
    "time": "The timeline on top shows everything that changes during the simulation: valves, chokes, pumps, "
            "even the launch of a pig.",
    "equip1": "To add equipment, fill in a form. There are fourteen kinds, from a reservoir to a pig.",
    "equip2": "This pump asks for its position, and tells you which duct it falls in. "
              "Then come its values over time, and its curve. Add it, and it is on the drawing.",
    "views1": "The same model has many views. Steady state is a short form, with only what a steady run uses.",
    "views2": "The ducts are a table, beside the drawing of the whole line.",
    "views3": "Cross-sections draws each layer to scale, and works out its heat transfer.",
    "views4": "Fluids shows where each one is used. Transients draws every schedule. "
              "And Output chooses what the engine will record.",
    "views5": "The summary gathers lengths, volumes and equipment. "
              "And the text itself is always there, with search, folding and help.",
    "walls1": "Look closer at a cross-section. This one has thirteen layers, each with its material and its thickness, "
              "and the heat transfer of the whole wall is right beside them.",
    "cells1": "In the tables, one value copied goes into every cell selected, all at once.",
    "cells2": "And a right click brings the temperatures of a profile of the library into the ducts you chose.",
    "out1": "Before a long run, decide what to keep. The profiles can be close together during the shutdown, "
            "and far apart when little happens.",
    "out2": "For the trends, pick the points and the variables, or spread the points evenly along the line.",
    "text1": "In the text, find any word, fold what you do not need, "
             "and rest the pointer on a key to read what it means.",
    "errors1": "Mistakes show up before you run. This duct now points to a cross-section that does not exist, "
               "and the problem is listed at once.",
    "errors2": "One undo, and it is gone.",

    "run1": "Let's make the oil a little lighter, and run. The model has to be saved first. "
            "Tick this box, and from then on it is saved without asking.",
    "run2": "The engine starts straight from the open model, and the results open while it is still working.",
    "run3": "Trends grow as the simulation advances, and the timeline shows how far it has gone.",
    "charts1": "The charts are made for a closer look. Hold control to put variables together, each on its own axis.",
    "charts2": "Turn the wheel to zoom in on the restart, and follow the values under the pointer. "
               "Then copy the picture, or the numbers, straight into your report.",
    "charts3": "And the steady-state summary has the rates, the pressures and the work of the pump, in a single table.",
    "prof": "When it ends, profiles show the whole line at any instant. Drag the slider, and the curve follows.",
    "prof2": "Read the time in seconds, minutes, hours or days: one choice, for all of the results.",
    "pattern1": "The flow pattern is one of the variables. A legend says what each number means, "
                "from bubbles to slugs, and which criterion was used.",
    "meas1": "Do you have field data? Paste it from a spreadsheet. "
             "Each column finds its variable, its unit and its place on the line.",
    "meas2": "The points are drawn over the simulation, and the table under them says how far apart they are, "
             "on average and at worst.",
    "calc1": "Some variables are worked out by the interface. For hydrate subcooling, "
             "choose a hydrate curve from your library, and pick the variable from the list.",
    "calc2": "Above zero, hydrates can form. The flowline cools down during the shutdown, "
             "and when the pressure rises again, part of it crosses that limit.",
    "calc3": "Others come ready too, such as the erosional velocity ratio and the margin to wax. "
             "And you can write your own. Here, the mass flux of the liquid is its density times its superficial velocity.",
    "calc4": "The expression is checked as you type, and the result is drawn like any other variable.",
    "pt": "The same hydrate curve can be drawn over the pressure and temperature of the whole line.",
    "cool1": "So how long can this well stay shut in? Cooldown answers that. Choose the valve that starts the clock. "
             "It stops when the first section enters the hydrate envelope: here, almost five hours later.",
    "cool2": "The map shows the line across, and the time going up: where it is still warm, and where hydrates can form.",
    "cool3": "Ask for a safety margin, and the answer follows.",

    "geo1": "The 3D view builds the line from the ducts of the model, "
            "with its well, its annulus, its flowline and its riser.",
    "geo2": "You choose what is around it: the production unit, the water, the formation. "
            "And the rock comes from the properties in the model, or from your own choice.",
    "kit1": "Now, down to the gas-lift valve. The arrows are the lift gas, going down the annulus. "
            "The valve is open, and the gas bubbles into the tubing.",
    "kit2": "Move past the shutdown, and everything changes. The valve is closed, the pump is off, "
            "and the gas stands still. The list says what each piece of equipment is doing.",
    "pig1": "Later, a pig is launched. Its position is estimated from the recorded velocities, "
            "so you can follow it along the flowline.",
    "pig2": "It climbs the riser, and reaches the receiver on the platform.",

    "cont1": "What if you need to see further? There is no need to run it all again. "
             "Continue from a saved state writes a model that goes on from there, for as long as you ask.",
    "cont2": "The first model stays as it was, and the new run is drawn on the clock of the whole simulation.",

    "vfp1": "For larger studies, type a range, and the whole series is filled in.",
    "vfp2": "The engine runs every combination, and the results come back as a family of curves.",
    "gen1": "The case generator writes many models from one. Choose a property, give it some values, "
            "and each one becomes a case.",
    "batch": "They go straight to the batch. The simulation page runs them all, "
             "and turns the engine's log into a report that is easy to read.",
    "compare": "Then, multiple results puts the cases together: "
               "the same well at three separator pressures, all on one chart.",
    "diff": "Compare models lists what is different between two of them, and under it, what that did to the results.",

    "net1": "Wells rarely work alone. A gathering network also starts from a few numbers, and opens as a diagram: "
            "a card for each branch, and arrows for the way the flow goes.",
    "net2": "Drag from the end of a branch to connect it to another one. "
            "Loops, missing files and ends that do not meet are pointed out as you work.",
    "net3": "After the run, each card has its rates and its pressures, and the line above says if the network converged.",
    "net4": "And a double click opens any branch, as a model of its own.",

    "lib": "The library keeps your temperature, velocity and hydrate profiles, ready for one model or for many.",
    "lib2": "Give one of them to the whole line, to the well only, or to the subsea part only.",
    "tools": "And if your models are in Marlim 2 or in Flow Edit, the converters bring them here.",
    "units1": "Do you think in field units? Choose them once, and every table and chart follows. "
              "The files stay in the units of the engine.",
    "prefs": "Choose the palette of the charts, too: "
             "easy to tell apart, strong for slides, or in the colours of the company.",
    "look1": "Every command is a few keystrokes away. Work in light, dark or high contrast,",
    "look2": "in English or in Portuguese, switched on the spot.",
    "end": "Marlim 3 UI, for Windows and Linux. Made for prototyping and academic work. Thanks for watching.",

    "s-title": "This is Marlim 3 UI: multiphase flow simulation, on your desktop. Here is what it does, in two minutes.",
    "s-new": "Start from a few numbers, in the units you like, and get a complete well, a flowline, or a whole network.",
    "s-open": "Or open a larger model. Click any equipment on the drawing, and edit its values.",
    "s-equip": "Add pumps, valves and sources with a simple form, and see them on the line.",
    "s-views": "The same model can be a form, a table of ducts, a set of schedules, or plain text.",
    "s-errors": "A wrong reference is caught before you run, and one undo takes it back.",
    "s-run": "One click starts the engine, and the results grow while it works.",
    "s-prof": "Drag through time, and watch the whole line change.",
    "s-meas": "Paste your field data over the curves, and see how close the simulation is.",
    "s-calc": "Plot what the engine never wrote, such as hydrate subcooling, or a variable that you write yourself.",
    "s-cool": "Find out how long a shutdown can last before hydrates can form, and where they would come first.",
    "s-geo": "Look around the well, the flowline and the riser in 3D, built from the real geometry of your model.",
    "s-kit": "Step inside: see which valves are open, and where the lift gas goes.",
    "s-pig": "Follow a pig along the flowline, up the riser, and into the receiver.",
    "s-cont": "Need more time? Continue from a saved state, without running it all again.",
    "s-vfp": "Run a whole range of cases at once, and compare the curves.",
    "s-batch": "Generate models from one, run them in a batch, and put them on the same chart.",
    "s-diff": "Compare two models: what changed between them, and what it did to the results.",
    "s-net": "Connect wells and lines into a network, and read the rates and pressures of every branch.",
    "s-look": "And work your way: your units, your colours, light or dark, in English or in Portuguese.",
    "s-end": "That was Marlim 3 UI, for Windows and Linux. Thanks for watching.",
}

LONG = [
    ("title", "Marlim 3 UI"), ("start", "A well from a few numbers"), ("newrun", ""),
    ("open", "The model"), ("flow", ""), ("equip", ""), ("views", ""), ("walls", ""), ("cells", ""), ("output", ""), ("text", ""), ("errors", ""),
    ("run", "Running it"), ("wait", ""), ("charts", "Results"), ("profiles", ""), ("patterns", ""), ("measured", ""), ("calculated", ""), ("pt", ""), ("cooldown", ""),
    ("geometry", "3D"), ("equipment", ""), ("pig", ""),
    ("goon", "Studies"), ("joined", ""), ("sweep", ""), ("generate", ""), ("batch", ""), ("compare", ""), ("diff", ""),
    ("network", "Networks"), ("branches", ""),
    ("library", "Library, converters and preferences"), ("units", ""), ("prefs", ""), ("look", ""), ("end", ""),
]

SHORT = [
    ("s-title", "Marlim 3 UI", "", [("title", None, 0, 4)]),
    ("s-new", "New model", "A complete well, flowline or network from a few numbers", [("start", "form", 0, 5.5), ("newrun", "created", 0, 1.5)]),
    ("s-open", "Model", "Click equipment on the line and edit it", [("open", "opened", 0, 1.5), ("flow", "click", 0, 6)]),
    ("s-equip", "Add equipment", "A form for each of fourteen kinds", [("equip", "pump", 0, 4), ("equip", "added", 0, 1.9)]),
    ("s-views", "Views", "One model, seen as a form, tables, schedules or text",
     [("views", "steady", 0, 1.6), ("views", "ducts", 0, 1.4), ("views", "transients", 0, 1.6), ("views", "text", 0, 1.4)]),
    ("s-errors", "Problems", "A wrong reference is caught before you run", [("errors", "typed", 0, 5.4)]),
    ("s-run", "Run", "Live results while the engine works", [("run", "running", 0, 1.05), ("quick", None, 0, 3.82)]),
    ("s-prof", "Profiles", "The whole line at any instant", [("profiles", "drag", 0, 4)]),
    ("s-meas", "Measured data", "Field data over the simulation, with the errors  ·  illustrative data",
     [("measured", "pasted", 0, 2.3), ("measured", "drawn", 0, 3.4)]),
    ("s-calc", "Calculated variables", "Hydrate subcooling, or your own expressions",
     [("calculated", "subcooling", 0, 4.4), ("calculated", "typing", 3, 3.5), ("calculated", "own", 0, 2.5)]),
    ("s-cool", "Cooldown", "From the well shut in to the hydrate envelope", [("cooldown", "map", 0, 6)]),
    ("s-geo", "3D", "The line follows the ducts of the model", [("geometry", "orbit", 0, 8)]),
    ("s-kit", "3D", "What each piece of equipment is doing", [("equipment", "open", 0, 3), ("equipment", "closed", 0, 3)]),
    ("s-pig", "3D", "The pig on its way, estimated from the recorded velocities", [("pig", "travel", .5, 5), ("pig", "riser", 0, 5)]),
    ("s-cont", "Continue from a saved state", "A new model goes on where the first one stopped", [("goon", "form", 0, 4.2), ("joined", "chart", -.6, 1.5)]),
    ("s-vfp", "Parametric analysis", "A whole sweep in one run", [("sweep", "typed", 0, 2.6), ("sweep", "curves", 0, 2)]),
    ("s-batch", "Generate, run and compare", "Many models from one, all on one chart",
     [("generate", "typed", 0, 2), ("batch", "ran", 0, 2), ("compare", "chart", -.5, 2)]),
    ("s-diff", "Compare models", "What changed, and what it did to the results", [("diff", "shown", 0, 4.5)]),
    ("s-net", "Networks", "Wells and lines together, with the results of each branch", [("network", "diagram", 0, 2.5), ("branches", "ran", 0, 3.5)]),
    ("s-look", "Your way", "Units, chart palettes, themes, English and Portuguese",
     [("prefs", "palettes", 0, 3), ("look", "light", 0, 2), ("look", "language", 0, 2)]),
    ("s-end", "", "", [("end", None, 0, 4)]),
]

CARDS = {
    "title": ["Marlim 3 UI", "Build, run and inspect multiphase-flow models on the desktop"],
    "end": ["Marlim 3 UI", "Windows and Linux  ·  English and Portuguese  ·  Python and Qt",
            "github.com/albertopostal/marlim3_fork   ›   tools/marlim3_ui",
            "For prototyping and academic purposes only. Not validated for engineering decisions."],
}

WORDED = {}
if os.environ.get("DEMO_LANG") == "pt":
    other = importlib.reload(importlib.import_module("script_pt"))  # again, as the app reads the scenes again at each take
    globals().update({k: v for k, v in vars(other).items() if k.isupper()})
    LONG = [(scene, chapter and other.CHAPTERS[chapter]) for scene, chapter in LONG]


def worded(text):
    """The words of a picture in the language of the film: one that was not translated stops the take."""
    return WORDED[text] if WORDED and text else text
