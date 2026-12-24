"""What the films say and in which order: the only file to change for another text, another order or another length.

VOICE: id -> what is said. A scene of ``scenes.py`` says a line with ``say(id)`` and waits for it to end.
FIVE: the scenes of the long film, in order. ONE: the short film, cut from the same takes: each line of VOICE that it
says, and the pictures under it: (scene, mark, seconds after the mark, seconds of the take). They are played faster or
slower to last as long as the line.
"""

VOICE_NAME = "af_heart"
SPEED = 0.95

VOICE = {
    "title": "Meet Marlim 3 U I: a desktop interface for the Marlim 3 multiphase flow simulator. "
             "In five minutes, we will take a subsea well from its model to its results.",
    "open": "The start page keeps recent models, ready-made demos and the engine one click away. "
            "Let's open a subsea well, with a pump, a gas-lift valve, a flowline and a riser.",
    "flow1": "Click any equipment on the drawing, and the tree, the editor and the help go straight to it.",
    "flow2": "Values are edited in place, with their units beside them, and every change can be undone.",
    "views1": "The same model has many views. The ducts are a table, beside the drawing of the whole line.",
    "views2": "Cross-sections draws each layer to scale, and works out its heat transfer.",
    "views3": "Fluids, transients and output each have a page of their own.",
    "views4": "And the text itself is always there, with search, folding and help.",
    "errors1": "Mistakes show up before you run. This duct now points to a cross-section that does not exist, "
               "and the problem is listed at once.",
    "errors2": "One undo, and it is gone.",
    "run1": "Let's make the oil a little lighter, and run. The model has to be saved first. "
            "New in this version: tick this box, and you will not be asked again.",
    "run2": "The engine starts straight from the open model, and the results open while it is still working.",
    "run3": "Trends grow as the simulation advances, and the timeline shows how far it has gone.",
    "prof": "When it ends, profiles show the whole line at any instant. Drag the slider, and the curve follows.",
    "calc1": "Also new: calculated variables. Hydrate subcooling comes with the interface. "
             "Choose a hydrate curve from your library, and pick the variable from the list.",
    "calc2": "Above zero, hydrates can form. The flowline cools down during the shutdown, and at the restart, "
             "when the pressure rises, part of it crosses that limit.",
    "calc3": "You can write your own variables too. Here, the mixture velocity adds the superficial velocities "
             "of the gas and of the liquid.",
    "calc4": "The expression is checked as you type, and the result is drawn like any other variable.",
    "pt": "The same hydrate curve can be drawn over the pressure and temperature of the whole line.",
    "geo1": "The 3-D view has been rebuilt. The line now follows the ducts of the model, "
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
    "vfp1": "For larger studies, type a range, and the whole series is filled in.",
    "vfp2": "The engine runs every combination, and the results come back as a family of curves.",
    "batch": "The simulation page runs a whole batch of models in one go, "
             "and turns the engine's log into a report that is easy to read.",
    "compare": "Then, multiple results puts the cases together. "
               "Here is the same well at three separator pressures, all on one chart.",
    "lib": "The library keeps your temperature, velocity and hydrate profiles, ready for one model or for many.",
    "tools": "And if your models are in Marlim 2 or in Flow Edit, the converters bring them here.",
    "look1": "And every command is a few keystrokes away. Work in light, dark or high contrast,",
    "look2": "in English or in Portuguese, switched on the spot.",
    "end": "Marlim 3 U I, for Windows and Linux. Made for prototyping and academic work. Thanks for watching.",

    "s-title": "This is Marlim 3 U I: multiphase flow simulation, on your desktop.",
    "s-open": "Open a model, click any equipment, and edit it.",
    "s-errors": "Mistakes are caught before you run.",
    "s-run": "One click starts the engine, and the results grow while it works.",
    "s-prof": "Drag through time, and see the whole line change.",
    "s-calc": "New: plot what the engine never wrote, such as hydrate subcooling, or a variable of your own.",
    "s-geo": "And a new 3-D view, that follows the real geometry of your model.",
    "s-kit": "See which valves are open, and where the lift gas goes.",
    "s-pig": "Follow a pig, all the way to the platform.",
    "s-vfp": "Run a whole range of cases at once.",
    "s-batch": "Run many models in a batch, and compare them on one chart.",
    "s-look": "In light or dark, in English or Portuguese.",
    "s-end": "Marlim 3 U I, for Windows and Linux.",
}

FIVE = ["title", "open", "flow", "views", "errors", "run", "wait", "profiles", "calculated", "pt", "geometry", "equipment",
        "pig", "sweep", "batch", "compare", "library", "look", "end"]

ONE = [
    ("s-title", "Marlim 3 UI", "", [("title", None, 0, 4)]),
    ("s-open", "Model", "Click equipment on the line and edit it", [("open", "opened", 0, 1.5), ("flow", "click", 0, 6)]),
    ("s-errors", "Problems", "A wrong reference is caught before you run", [("errors", "typed", 0, 4)]),
    ("s-run", "Run", "Live results while the engine works", [("run", "running", 0, 1.4), ("quick", None, 0, 3.7)]),
    ("s-prof", "Profiles", "The whole line at any instant", [("profiles", "drag", 0, 4)]),
    ("s-calc", "Calculated variables  ·  new", "Hydrate subcooling, or your own expressions",
     [("calculated", "subcooling", 0, 5), ("calculated", "typing", 0, 8), ("calculated", "mixture", 0, 3)]),
    ("s-geo", "3D  ·  new", "The line follows the ducts of the model", [("geometry", "orbit", 0, 8)]),
    ("s-kit", "3D  ·  new", "What each piece of equipment is doing", [("equipment", "open", 0, 3), ("equipment", "closed", 0, 3)]),
    ("s-pig", "3D  ·  new", "The pig on its way, estimated from the recorded velocities", [("pig", "travel", .5, 5), ("pig", "riser", 0, 5)]),
    ("s-vfp", "Parametric analysis", "A whole sweep in one run", [("sweep", "typed", 0, 2), ("sweep", "curves", 0, 2)]),
    ("s-batch", "Batch and compare", "Many models in one go, all on one chart", [("batch", "ran", 0, 2), ("compare", "chart", -.5, 2.5)]),
    ("s-look", "Your way", "Light, dark or high contrast, in English or Portuguese", [("look", "light", 0, 3), ("look", "portuguese", 0, 2.5)]),
    ("s-end", "", "", [("end", None, 0, 4)]),
]
