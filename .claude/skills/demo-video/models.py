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

# the subsea well: English labels, and a profile every 100 s while the pig travels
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
times = sorted(set(model["productionProfile"]["time"]) | set(range(21000, 24001, 100)) | {7100, 7200, 7500, 13000, 16000, 18000})
model["productionProfile"]["time"] = times
model["serviceProfile"]["time"] = [float(t) for t in times]
(subsea / "subsea-shutdown.mr3").write_text(json.dumps(model, indent=2, ensure_ascii=False), encoding="utf-8")
# one well at three separator pressures: a quick batch, and cases to compare
batch = MODELS / "batch"
shutil.rmtree(batch, ignore_errors=True)
batch.mkdir()
model = json.loads((DEMOS / "simplifiedProduction" / "simplifiedProduction.mr3").read_text(encoding="utf-8"))
for pressure in (10, 20, 30):
    model["separator"]["pressure"] = [pressure]
    (batch / f"separator-{pressure}.mr3").write_text(json.dumps(model, indent=2, ensure_ascii=False), encoding="utf-8")
print("models in", MODELS)
