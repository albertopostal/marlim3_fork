"""Demo models run by the real engine, started as the interface does, and read back by its reader: the results are
those of ``reference/``.

Skipped unless ``MARLIM3_TEST_ENGINE`` is the path of an engine built from this repository::

    MARLIM3_TEST_ENGINE=../../build/Marlim3 uv run pytest tests/test_ui_real_engine.py
"""

from __future__ import annotations

import csv
import os
import shutil
import time
from pathlib import Path

import pytest

from marlim3_ui.core import dat, jobs, results
from marlim3_ui.core.settings import Engine
from marlim3_ui.resources import repo_demos_dir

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
