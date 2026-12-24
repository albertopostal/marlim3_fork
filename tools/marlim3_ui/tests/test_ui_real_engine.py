"""Demo models run by the real engine, started as the interface does, and read back by its reader: the results are
those of ``reference/``.

Skipped unless ``MARLIM3_TEST_ENGINE`` is the path of an engine built from this repository::

    MARLIM3_TEST_ENGINE=../../build/Marlim3 uv run pytest tests/test_ui_real_engine.py
"""

from __future__ import annotations

import csv
import json
import os
import shutil
import time
from pathlib import Path

import pytest

from marlim3_ui.core import dat, jobs, results
from marlim3_ui.core.settings import Engine
from marlim3_ui.resources import repo_demos_dir, ui_demos_dir

ENGINE = os.environ.get("MARLIM3_TEST_ENGINE", "")
pytestmark = pytest.mark.skipif(not ENGINE, reason="MARLIM3_TEST_ENGINE is not set")

# quick ones, steady state: production; one with the friction of a smooth pipe; injection with a service line
DEMOS = ("simplifiedProduction/producaoSimplificado", "smoothPipeFriction/atritoTuboLiso",
         "injec-Liq-ResidenceTime/injec-Liq-TempoResidencia")
LIMIT = 300  # seconds
QUANTITIES = ("Pressao", "Temperatura")


def _engine() -> Engine:
    return Engine("built", "built", str(Path(ENGINE).resolve()), default=True)


def _reference(path: Path, quantity: str) -> list[float]:
    with open(path, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    name = next(k for k in rows[0] if k.startswith(quantity))
    return [float(r[name]) for r in rows]


def test_the_engine_answers():
    check = jobs.check_engine(_engine())
    assert check.ok and check.version, check.message


@pytest.mark.parametrize("demo", DEMOS)
def test_a_demo_gives_the_reference_results(demo, tmp_path):
    folder, name = demo.split("/")
    case = tmp_path / "case"
    case.mkdir()
    for f in (repo_demos_dir() / folder).iterdir():
        if f.is_file():
            shutil.copy2(f, case)
    service = jobs.JobService(tmp_path / "storage")
    plan = service.plan(case / f"{name}.mr3", _engine(), "")
    assert plan.ok, plan.errors
    job = service.start(plan, replace_confirmed=False)
    end = time.monotonic() + LIMIT
    while service.jobs[job.id].state not in results.TERMINAL:
        assert time.monotonic() < end, "the run did not end"
        time.sleep(0.1)
    job = service.jobs[job.id]
    assert job.state == "completed", job.error

    compared = 0
    for file, table in (("PERFISP-0.dat", "productionProfile.csv"), ("PERFISG-0.dat", "serviceProfile.csv")):
        reference = repo_demos_dir() / folder / "reference" / table
        if not reference.is_file():
            continue
        found = dat.read(Path(job.output) / file)
        for quantity in QUANTITIES:
            column = found.column_index(lambda c, q=quantity: c.startswith(q))
            values = [row[column] for row in found.rows]
            assert values == pytest.approx(_reference(reference, quantity), rel=1e-5), (file, quantity)
            compared += len(values)
    assert compared


def test_the_demo_network_runs(tmp_path):
    """The interface's own demo of a network: every branch solved, joined at one pressure, with the wells' liquid in
    the line; its positions on the diagram do not bother the engine."""
    from marlim3_ui.core import network

    case = tmp_path / "case"
    shutil.copytree(ui_demos_dir() / "gatheringNetwork", case)
    path = case / "rede-coleta.mr3"
    model = json.loads(path.read_text(encoding="utf-8"))
    ((pointer, places),) = network.move(model, network.read(model), {0: (0.0, 3.0)})
    model[pointer.strip("/")] = places
    path.write_text(json.dumps(model), encoding="utf-8")
    service = jobs.JobService(tmp_path / "storage")
    plan = service.plan(path, _engine(), "")
    assert plan.ok, plan.errors
    job = service.start(plan, replace_confirmed=False)
    end = time.monotonic() + LIMIT
    while service.jobs[job.id].state not in results.TERMINAL:
        assert time.monotonic() < end, "the run did not end"
        time.sleep(0.1)
    job = service.jobs[job.id]
    assert job.state == "completed", job.error
    run = network.read_run(Path(job.output), path)
    assert run is not None and not run.dropped and not run.unsolved and not run.stale
    one, two, line = (run.branches[f] for f in ("poco-1.mr3", "poco-2.mr3", "tieback.mr3"))
    assert one.oil + two.oil == pytest.approx(line.oil, rel=0.01)
    assert one.outlet_pressure == pytest.approx(line.inlet_pressure, rel=0.01)
    assert two.outlet_pressure == pytest.approx(line.inlet_pressure, rel=0.01)
