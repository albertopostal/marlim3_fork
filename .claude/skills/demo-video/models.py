"""The models of the films, in the demo home: copies of the repository's demos, prepared for the camera."""
import json
import os
import shutil
from pathlib import Path

DEMOS = Path(os.environ["DEMO_REPO"]) / "demos"
MODELS = Path(os.environ["DEMO_HOME"]) / "Models"
KEPT = {"simplifiedProduction": None, "MultiESP": None, "VFP-parallel": None}

if MODELS.exists():
    for name in (*KEPT, "subsea"):
        shutil.rmtree(MODELS / name, ignore_errors=True)
for name in KEPT:
    shutil.copytree(DEMOS / name, MODELS / name, ignore=shutil.ignore_patterns("reference"))

# one rate only: the film types the series that makes the sweep
vfp = MODELS / "VFP-parallel" / "VFP.json"
data = json.loads(vfp.read_text(encoding="utf-8"))
data["FonteLiquido"][0]["vazLiq"] = data["FonteLiquido"][0]["vazLiq"][:1]
vfp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

# the subsea well: English labels, a profile every 500 s while it is shut in, and every 100 s while the pig travels
source = DEMOS / "extended-shutdown-combined-ESP-CGL-PIG-complete"
subsea = MODELS / "subsea"
subsea.mkdir(parents=True)
for file in source.glob("PVT*"):
    shutil.copy(file, subsea)
model = json.loads((source / f"{source.name}.mr3").read_text(encoding="utf-8"))
for trend, label in zip(model["productionTrend"], ("Bottomhole", "Tubing", "Flowline")):
    trend["label"] = label
for trend, label in zip(model["serviceTrend"], ("Annulus, bottom", "Gas injection")):
    trend["label"] = label
times = sorted(set(model["productionProfile"]["time"]) | set(range(21000, 24001, 100)) | set(range(7000, 26501, 500)) | {7100, 7200})
model["productionProfile"]["time"] = times
model["serviceProfile"]["time"] = [float(t) for t in times]
for output in ("gasInSituDensity", "liquidInSituDensity", "ug", "ul", "hydrostaticPressureGradient", "frictionPressureGradient"):
    model["productionProfile"][output] = True  # for the calculated variables
(subsea / "subsea-shutdown.mr3").write_text(json.dumps(model, indent=2, ensure_ascii=False), encoding="utf-8")
shutil.rmtree(MODELS / "wells", ignore_errors=True)
(MODELS / "wells").mkdir()  # the models that the films create
print("models in", MODELS)
