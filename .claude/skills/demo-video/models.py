"""The models of the films, in the demo home: copies of the repository's demos, prepared for the camera.

Each language has its own: the repository has every demo with Portuguese and with English keys, and the engine writes its
outputs in the language of the keys. The names of folders and files are in WORDS of ``scenes.py`` too."""
import json
import os
import shutil
from pathlib import Path

LANG = os.environ["DEMO_LANG"]
DEMOS = Path(os.environ["DEMO_REPO"]) / "demos"
MODELS = Path(os.environ["DEMO_MODELS"])
SOURCE = DEMOS / "extended-shutdown-combined-ESP-CGL-PIG-complete"
# demo folder -> (the model in it, the folder and the file here)
KEPT = {
    "en": {"simplifiedProduction": ("simplifiedProduction", "simplifiedProduction"), "MultiESP": ("MultiESP", "MultiESP"),
           "VFP-parallel": ("VFP-parallel", "VFP-parallel")},
    "pt": {"simplifiedProduction": ("producaoSimplificado", "producao-simplificada"), "MultiESP": ("MultiBCS", "MultiBCS"),
           "VFP-parallel": ("VFP-paralela", "VFP-paralela")},
}[LANG]
SUBSEA, WELLS = {"en": ("subsea/subsea-shutdown.mr3", "wells"), "pt": ("submarino/parada-submarina.mr3", "pocos")}[LANG]
KEYS = {  # production trend, service trend, their label, the profiles and their times, the extra outputs
    "en": ("productionTrend", "serviceTrend", "label", "productionProfile", "serviceProfile", "time",
           ("gasInSituDensity", "liquidInSituDensity", "ug", "ul", "hydrostaticPressureGradient", "frictionPressureGradient")),
    "pt": ("tendP", "tendS", "rotulo", "perfilProducao", "perfilServico", "tempo", ("rhog", "rhol", "ug", "ul", "hidro", "fric")),
}[LANG]
LABELS = {"en": (("Bottomhole", "Tubing", "Flowline"), ("Annulus, bottom", "Gas injection")),
          "pt": (("Fundo do poço", "Coluna", "Flowline"), ("Fundo do anular", "Injeção de gás"))}[LANG]

for name, (_model, folder) in KEPT.items():
    shutil.rmtree(MODELS / folder, ignore_errors=True)
    others = [p.name for p in (DEMOS / name).glob("*.mr3") if p.stem != _model]  # the same model in the other language
    shutil.copytree(DEMOS / name, MODELS / folder, ignore=shutil.ignore_patterns("reference", *others))
    (MODELS / folder / f"{_model}.mr3").rename(MODELS / folder / f"{folder}.mr3")

# one rate only: the film types the series that makes the sweep
vfp = MODELS / KEPT["VFP-parallel"][1] / "VFP.json"
data = json.loads(vfp.read_text(encoding="utf-8"))
data["FonteLiquido"][0]["vazLiq"] = data["FonteLiquido"][0]["vazLiq"][:1]
vfp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

# the subsea well: clear labels, a profile every 500 s while it is shut in, and every 100 s while the pig travels
to = MODELS / SUBSEA
shutil.rmtree(to.parent, ignore_errors=True)
to.parent.mkdir(parents=True)
for file in SOURCE.glob("PVT*"):
    shutil.copy(file, to.parent)
files = {json.loads(p.read_text(encoding="utf-8")).get("language", "pt"): p for p in SOURCE.glob("*.mr3")}
model = json.loads(files[LANG].read_text(encoding="utf-8"))
trends, service, label, profile, service_profile, time, extra = KEYS
for list_, names in ((trends, LABELS[0]), (service, LABELS[1])):
    for trend, name in zip(model[list_], names):
        trend[label] = name
times = sorted(set(model[profile][time]) | set(range(21000, 24001, 100)) | set(range(7000, 26501, 500)) | {7100, 7200})
model[profile][time] = times
model[service_profile][time] = [float(t) for t in times]
for output in extra:
    model[profile][output] = True  # for the calculated variables
to.write_text(json.dumps(model, indent=2, ensure_ascii=False), encoding="utf-8")
shutil.rmtree(MODELS / WELLS, ignore_errors=True)
(MODELS / WELLS).mkdir()  # the models that the films create
print("models in", MODELS)
