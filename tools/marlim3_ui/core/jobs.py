"""Simulation runs (spec §7): single case or batch, one or more engines.

Pipeline: plan (pre-checks, no side effects) → user confirms replacement →
start (queued; one slot per case × engine, bounded by the configured
parallelism) → revalidate, stage, back up previous results, launch → outcome.

Protections kept from the full specification:

* the engine is started without a shell, with ``-i -d -o -p`` (+ ``-s INJETOR``);
* the input and its dependencies are hashed at planning time, re-checked
  before staging, and copied to a private job folder; only the copies are
  rewritten; the user's model is never modified;
* schema warnings never block the run; invalid JSON, missing dependencies
  and path collisions do;
* existing results are only moved (to a private backup) after explicit
  confirmation, and only the inventoried files;
* failure evidence in output wins over exit code zero; a confirmed
  cancellation is "cancelled" and partial results are kept;
* non-terminal jobs found at start-up are "unreconciled" and keep their
  destination locked until the user confirms the old process ended.
"""

from __future__ import annotations

import codecs
import datetime as _dt
import hashlib
import json
import logging
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from collections.abc import Callable

from . import jsonpointer as jp
from .i18n import tr
from .jsondoc import match_mode, parse
from .results import (
    DAT_RE, LOG_TAIL_BYTES, MANIFEST_FILE, TERMINAL, failure_evidence, manifest_template, output_base,
)
from .settings import Engine, SettingsError, host_to_wsl, wsl_target

DEPENDENCY_KEYS = frozenset({"pvtsimArq", "SnapShotArq", "arquivoAP", "arquivoPvtsim", "arquivoWax", "arquivo"})
AP_DEFAULT = "leituraAP.json"
RESULT_RE = re.compile(
    r"^(?:.*\.(?:dat|ppl|tpl|snp)|simulacao\.log|resultado\.log|execution_log(?:\.txt)?|stdout\.log|stderr\.log|.*(?:event|evento).*\.log)$",
    re.IGNORECASE,
)
_CONTROL = re.compile(r"[\x00-\x1f]")
STOP_GRACE_SECONDS = 5.0
logger = logging.getLogger(__name__)
IS_WINDOWS = sys.platform.startswith("win")


class RunError(Exception):
    pass


def _now() -> str:
    return _dt.datetime.now(_dt.UTC).isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def path_key(p: Path) -> str:
    s = os.path.normpath(os.path.abspath(p))
    return s.lower() if IS_WINDOWS else s


def overlaps(a: Path, b: Path) -> bool:
    x, y = path_key(a).rstrip(os.sep), path_key(b).rstrip(os.sep)
    return x == y or x.startswith(y + os.sep) or y.startswith(x + os.sep)


def write_json_atomic(path: Path, value: Any) -> None:
    path = Path(os.path.realpath(path))  # through a symbolic link, never replacing it
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(value, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        match_mode(tmp, path)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# ---------------------------------------------------------------- engine check


@dataclass
class EngineCheck:
    ok: bool
    message: str
    version: str | None = None


def _wsl_base(distribution: str | None) -> list[str]:
    return ["wsl.exe"] + (["-d", distribution] if distribution else []) + ["--exec"]


def _parse_help(text: str, exe: str) -> EngineCheck:
    if not all(re.search(rf"(?:^|\s)-{f}(?:[\s,:=]|$)", text, re.MULTILINE) for f in "idop"):
        return EngineCheck(False, tr("run.err.engineArgs"))
    m = re.search(r"(?:vers[aã]o|version)\s*[:=]?\s*([^\r\n]+)", text, re.IGNORECASE)
    return EngineCheck(True, exe, m.group(1).strip() if m else "unknown")


def check_wsl_engine(engine: Engine, timeout: float = 30.0) -> EngineCheck:
    """WSL engines run only from Windows; the Linux binary is never run as a Windows program."""
    if not IS_WINDOWS:
        return EngineCheck(False, tr("run.err.wslHost"))
    try:
        dist, linux_exe = wsl_target(engine.executable, engine.distribution)
    except SettingsError as e:
        return EngineCheck(False, str(e))
    base = _wsl_base(dist)
    try:
        probe = subprocess.run(
            base + ["sh", "-c", 'if [ ! -e "$1" ]; then echo missing; elif [ -d "$1" ]; then echo dir; '
                    'elif [ ! -x "$1" ]; then echo noexec; else echo ok; fi', "sh", linux_exe],
            capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL, **_hidden_kwargs())
    except (OSError, subprocess.SubprocessError) as e:
        return EngineCheck(False, tr("run.err.wslUnavailable", error=e))
    verdict = (probe.stdout or b"").decode("utf-8", "replace").strip()
    if probe.returncode != 0 or verdict not in ("ok", "missing", "dir", "noexec"):
        encoding = "utf-16-le" if b"\x00" in (probe.stderr or b"") else "utf-8"
        err = (probe.stderr or probe.stdout or b"").decode(encoding, "replace")
        return EngineCheck(False, tr("run.err.wslUnavailable", error=err.strip() or probe.returncode))
    if verdict == "missing":
        return EngineCheck(False, tr("run.err.engineMissing", path=linux_exe))
    if verdict == "dir":
        return EngineCheck(False, tr("run.err.engineNotFile"))
    if verdict == "noexec":
        return EngineCheck(False, tr("run.err.engineNoExec", path=linux_exe))
    try:
        proc = subprocess.run(base + [linux_exe, "-h"], capture_output=True, timeout=timeout,
                              stdin=subprocess.DEVNULL, **_hidden_kwargs())
    except (OSError, subprocess.SubprocessError) as e:
        return EngineCheck(False, tr("run.err.process", error=e))
    text = (proc.stdout or b"").decode("utf-8", "replace") + (proc.stderr or b"").decode("utf-8", "replace")
    return _parse_help(text, linux_exe)


def check_engine(engine: Engine | None, timeout: float = 20.0) -> EngineCheck:
    if engine is None or not engine.executable:
        return EngineCheck(False, tr("bar.run.noEngine"))
    if engine.kind == "wsl":
        return check_wsl_engine(engine)
    exe = Path(engine.executable).expanduser()
    if not exe.is_absolute():
        return EngineCheck(False, tr("run.err.engineRelative", path=engine.executable))
    if not exe.exists():
        return EngineCheck(False, tr("run.err.engineMissing", path=exe))
    if not exe.is_file():
        return EngineCheck(False, tr("run.err.engineNotFile"))
    if not IS_WINDOWS and not os.access(exe, os.X_OK):
        return EngineCheck(False, tr("run.err.engineNoExec", path=exe))
    try:
        proc = subprocess.run(
            [str(exe), "-h"], capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL,
            **_hidden_kwargs(),
        )
        text = (proc.stdout or b"").decode("utf-8", "replace") + (proc.stderr or b"").decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError) as e:
        return EngineCheck(False, tr("run.err.process", error=e))
    return _parse_help(text, str(exe))


def destination(input_file: Path, engine_id: str, engine_count: int, setting: str | None) -> Path:
    """``base`` for one engine, sibling ``base_<id>`` for several (never a subfolder)."""
    base = output_base(input_file, setting)
    return base if engine_count <= 1 else base.with_name(f"{base.name}_{engine_id}")


def _hidden_kwargs() -> dict[str, Any]:
    if IS_WINDOWS:
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}


def _group_kwargs() -> dict[str, Any]:
    if IS_WINDOWS:
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    return {"start_new_session": True}


# ---------------------------------------------------------------- case preparation


@dataclass
class Dependency:
    pointer: str
    value: str
    source: Path
    digest: str
    owner: Path | None = None  # auxiliary JSON that references it (None: the model)
    is_json: bool = False


@dataclass
class PreparedCase:
    input: Path
    text: str
    input_hash: str
    injector: bool
    ap_default: bool
    schema_warnings: list[str]
    dependencies: list[Dependency]


def _pointer_tokens(obj: Any, base: str) -> Any:
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield jp.child(base, k), k, v
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield jp.child(base, i), None, v


def collect_dependencies(value: Any, base_dir: Path) -> tuple[list[Dependency], list[str]]:
    deps: list[Dependency] = []
    errors: list[str] = []
    visited: set[str] = set()

    def visit(node: Any, ptr: str, base: Path, owner: Path | None) -> None:
        for child_ptr, key, child in _pointer_tokens(node, ptr):
            if key in DEPENDENCY_KEYS and isinstance(child, str):
                if not child.strip():
                    continue
                where = f"{owner} {jp.display(child_ptr)}" if owner else jp.display(child_ptr)
                if _CONTROL.search(child):
                    errors.append(tr("run.err.depPath", pointer=where))
                    continue
                source = (base / child).resolve()
                if not source.is_file():
                    errors.append(tr("run.err.depMissing", pointer=where, value=child, path=source))
                    continue
                try:
                    digest = sha256_file(source)
                except OSError as e:
                    errors.append(tr("run.err.depUnreadable", pointer=where, error=e))
                    continue
                dep = Dependency(child_ptr, child, source, digest, owner)
                deps.append(dep)
                if source.suffix.lower() == ".json":
                    try:
                        parsed = parse(source.read_text(encoding="utf-8"))
                    except (OSError, UnicodeDecodeError) as e:
                        errors.append(tr("run.err.depUnreadable", pointer=where, error=e))
                        continue
                    if not parsed.ok:
                        errors.append(tr("run.err.depInvalidJson", path=source, error=parsed.issues[-1].message))
                        continue
                    dep.is_json = True
                    if path_key(source) not in visited:
                        visited.add(path_key(source))
                        visit(parsed.root.to_python(), "", source.parent, source)
            elif isinstance(child, (dict, list)):
                visit(child, child_ptr, base, owner)

    visit(value, "", base_dir, None)
    return deps, errors


def schema_warnings(value: dict, schema) -> list[str]:
    out: list[str] = []
    if schema is not None:
        out.extend(f"{jp.display(i.pointer)}: {i.message}" for i in schema.validate(value))
    cfg = value.get("configuracaoInicial") if isinstance(value.get("configuracaoInicial"), dict) else {}

    def blank(v: Any) -> bool:
        return not isinstance(v, str) or not v.strip()

    if cfg.get("modeloFluidoTabelaFlash") is True and value.get("sistema") != "INJETOR" and blank(cfg.get("pvtsimArq")):
        out.append("/configuracaoInicial/pvtsimArq: required by the PVT table fluid model but not informed.")
    if cfg.get("condicaoInicial") == 2 and blank(cfg.get("SnapShotArq")):
        out.append("/configuracaoInicial/SnapShotArq: required for snapshot initial conditions but not informed.")
    return out


def prepare_case(input_file: Path, schema=None) -> tuple[PreparedCase | None, list[str]]:
    input_file = Path(input_file).resolve()
    try:
        data = input_file.read_bytes()
        text = data.decode("utf-8")
    except (OSError, UnicodeDecodeError) as e:
        return None, [tr("run.err.inputUnreadable", path=input_file, error=e)]
    parsed = parse(text)
    if not parsed.ok or parsed.root.kind != "object":
        msg = parsed.issues[-1].message if parsed.issues else "parse error"
        return None, [tr("run.err.inputInvalid", path=input_file, error=msg)]
    value = parsed.root.to_python()
    warnings = [f"{jp.display(i.pointer)}: {i.message}" for i in parsed.issues]
    warnings += schema_warnings(value, schema)
    cfg = value.get("configuracaoInicial") if isinstance(value.get("configuracaoInicial"), dict) else None
    ap_default = bool(cfg and cfg.get("AP") is True and "arquivoAP" not in cfg)
    working = value
    if ap_default:
        working = dict(value, configuracaoInicial=dict(cfg, arquivoAP=AP_DEFAULT))
    deps, errors = collect_dependencies(working, input_file.parent)
    if errors:
        return None, errors
    return PreparedCase(
        input_file, text, hashlib.sha256(data).hexdigest(), value.get("sistema") == "INJETOR",
        ap_default, warnings, deps,
    ), []


# ---------------------------------------------------------------- reference rewriting


def rewrite_references(text: str, sets: list[tuple[str, str]]) -> str:
    """Rewrite string references (pointer → new value) in a JSON text copy."""
    if not sets:
        return text
    parsed = parse(text)
    if not parsed.ok:
        raise RunError("Cannot rewrite file references: the JSON is invalid.")
    from .jsondoc import TextEdit, apply_edits, dumps, insert_member

    edits = []
    for pointer, new_value in sets:
        node = parsed.root
        tokens = jp.split(pointer)
        for i, token in enumerate(tokens):
            if node.kind == "object":
                matches = [m for m in node.members if m.key == token]
                if len(matches) > 1:
                    raise RunError(f"Ambiguous file reference {pointer}: duplicate key {token!r}.")
                if not matches:
                    if i != len(tokens) - 1:
                        raise RunError(f"File reference {pointer} not found.")
                    edits.append(insert_member(text, node, token, dumps(new_value)))
                    node = None
                    break
                node = matches[0].value
            elif node.kind == "array" and jp.array_index(token) is not None and jp.array_index(token) < len(node.items):
                node = node.items[jp.array_index(token)]
            else:
                raise RunError(f"File reference {pointer} not found.")
        if node is not None:
            if node.kind != "string":
                raise RunError(f"File reference {pointer} is not a string.")
            edits.append(TextEdit(node.start, node.end, dumps(new_value)))
    out = apply_edits(text, edits)
    if not parse(out).ok:
        raise RunError("Rewriting file references produced invalid JSON.")
    return out


# ---------------------------------------------------------------- destination inventory


@dataclass
class Inventory:
    exists: bool
    files: list[tuple[str, int, int]] = field(default_factory=list)  # name, size, mtime_ns
    errors: list[str] = field(default_factory=list)

    @property
    def names(self) -> list[str]:
        return [f[0] for f in self.files]


def inventory(folder: Path) -> Inventory:
    try:
        st = os.lstat(folder)
    except FileNotFoundError:
        return Inventory(False)
    except OSError as e:
        return Inventory(False, errors=[str(e)])
    import stat as _stat

    if _stat.S_ISLNK(st.st_mode):
        return Inventory(True, errors=[tr("run.err.destLink", path=folder)])
    if not _stat.S_ISDIR(st.st_mode):
        return Inventory(True, errors=[tr("run.err.destNotDir", path=folder)])
    inv = Inventory(True)
    names: set[str] = set()
    manifest = folder / MANIFEST_FILE
    if manifest.exists():
        names.add(MANIFEST_FILE)
        try:
            m = json.loads(manifest.read_text(encoding="utf-8"))
            listed = m.get("outputs") if isinstance(m, dict) else None
            for n in listed if isinstance(listed, list) else []:
                parts = re.split(r"[\\/]", n) if isinstance(n, str) else []
                if isinstance(n, str) and n and not os.path.isabs(n) and not any(p in ("..", ".", "") for p in parts):
                    names.add(n.replace("\\", "/"))
        except (OSError, ValueError):
            pass
    try:
        for entry in os.scandir(folder):
            if RESULT_RE.match(entry.name) or DAT_RE.match(entry.name):
                names.add(entry.name)
    except OSError as e:
        inv.errors.append(str(e))
        return inv
    real_root = os.path.realpath(folder)
    for name in sorted(names):
        p = folder / name
        try:
            s = os.lstat(p)
        except FileNotFoundError:
            continue
        except OSError as e:
            inv.errors.append(f"{p}: {e}")
            continue
        if _stat.S_ISLNK(s.st_mode) or not os.path.realpath(p).startswith(real_root.rstrip(os.sep) + os.sep):
            inv.errors.append(tr("run.err.destLink", path=p))
            continue
        if _stat.S_ISREG(s.st_mode):
            inv.files.append((name, s.st_size, s.st_mtime_ns))
    return inv


# ---------------------------------------------------------------- jobs


@dataclass
class Job:
    id: str
    input: str
    output: str
    engine: dict
    state: str = "queued"
    error: str | None = None
    startedAt: str | None = None
    finishedAt: str | None = None
    pid: int | None = None
    exitCode: int | None = None
    signal: str | None = None
    unreconciled: bool = False
    schemaWarnings: list[str] = field(default_factory=list)
    args: list[str] = field(default_factory=list)
    hidden: bool = False  # "Limpar lista": hidden from the status table, history kept
    logDirectory: str | None = None

    def to_json(self) -> dict:
        return asdict(self)

    @classmethod
    def from_json(cls, d: dict) -> Job:
        known = {k: d[k] for k in cls.__dataclass_fields__ if k in d}
        return cls(**known)


@dataclass
class RunPlan:
    case: PreparedCase | None
    engine: Engine | None
    output: Path | None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    existing: Inventory | None = None
    engine_version: str | None = None

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def needs_confirmation(self) -> bool:
        return bool(self.existing and self.existing.files)


class _Tail:
    """Bounded in-memory tail of a process stream (files keep everything)."""

    def __init__(self, limit: int = LOG_TAIL_BYTES):
        self.limit = limit
        self.buf = ""
        self.lock = threading.Lock()

    def add(self, text: str) -> None:
        with self.lock:
            self.buf = (self.buf + text)[-self.limit:]

    def get(self) -> str:
        with self.lock:
            return self.buf


class JobService:
    """Owns job history, destination locks and the running processes."""

    def __init__(self, storage: Path, on_change: Callable[[Job], None] | None = None,
                 on_output: Callable[[Job, str, str], None] | None = None):
        self.storage = Path(storage)
        self.on_change = on_change or (lambda job: None)
        self.on_output = on_output or (lambda job, channel, text: None)
        self.jobs: dict[str, Job] = {}
        self.parallelism = 1
        self._queue: list[tuple[str, RunPlan]] = []
        self._active: set[str] = set()
        self._wsl: dict[str, tuple[list[str], str, str]] = {}  # job id -> (wsl base, control, token)
        self._procs: dict[str, subprocess.Popen] = {}
        self._cancel: set[str] = set()
        self._tails: dict[str, dict[str, _Tail]] = {}
        self._lock = threading.RLock()
        self._stoppers: list[threading.Thread] = []  # threads stopping processes (joined on exit)
        self._load_history()

    # ---- history

    def _job_dir(self, job_id: str) -> Path:
        return self.storage / "jobs" / job_id

    def _persist(self, job: Job) -> None:
        write_json_atomic(self._job_dir(job.id) / "job.json", job.to_json())

    def _load_history(self) -> None:
        root = self.storage / "jobs"
        if not root.is_dir():
            return
        for d in sorted(root.iterdir()):
            f = d / "job.json"
            try:
                job = Job.from_json(json.loads(f.read_text(encoding="utf-8")))
            except (OSError, ValueError, TypeError):
                continue
            if job.state not in TERMINAL and not job.unreconciled:
                job.unreconciled = True
                try:
                    self._persist(job)
                except OSError:
                    pass
            self.jobs[job.id] = job

    def latest_for(self, input_file: Path, engine_id: str | None) -> Job | None:
        key = path_key(Path(input_file))
        found = [j for j in self._snapshot() if path_key(Path(j.input)) == key
                 and (engine_id is None or j.engine.get("id") == engine_id)]
        return max(found, key=lambda j: (j.startedAt or "", j.id)) if found else None

    def unreconciled(self) -> list[Job]:
        return [j for j in self._snapshot() if j.unreconciled]

    def _await_exit(self, job: Job, proc: subprocess.Popen) -> None:
        """A process that outlived a failed run: when it ends, the job fails and its destination is freed."""
        proc.wait()
        with self._lock:
            if self._procs.get(job.id) is proc:
                del self._procs[job.id]
        if job.state not in TERMINAL:
            self._update(job, state="failed", unreconciled=False, finishedAt=_now())
        self._schedule()

    def recover(self, job_id: str) -> None:
        """User confirmed the old process ended: release the destination.

        Does not kill anything and does not touch results.
        """
        with self._lock:
            job = self.jobs[job_id]
            job.unreconciled = False
            job.state = "failed" if job.state not in TERMINAL else job.state
            job.error = job.error or tr("status.unreconciled")
            self._persist(job)
        logger.info("job %s: recovered by the user (%s)", job_id, job.state)
        self.on_change(job)

    def clear_finished(self) -> int:
        """Hide terminal jobs from the list; active and unreconciled jobs stay. Nothing is deleted."""
        n = 0
        with self._lock:
            for job in self.jobs.values():
                if job.state in TERMINAL and not job.unreconciled and not job.hidden:
                    job.hidden = True
                    n += 1
                    try:
                        self._persist(job)
                    except OSError:
                        pass
        return n

    def hide(self, job_id: str) -> bool:
        """Hide one finished job from the list (history kept). Active and unreconciled jobs stay."""
        with self._lock:
            job = self.jobs.get(job_id)
            if job is None or job.state not in TERMINAL or job.unreconciled or job.hidden:
                return False
            job.hidden = True
            try:
                self._persist(job)
            except OSError:
                pass
        return True

    def visible(self) -> list[Job]:
        return sorted((j for j in self._snapshot() if not j.hidden),
                      key=lambda j: (j.startedAt or "", j.id), reverse=True)

    def active_for(self, input_file: Path, engine_id: str | None = None) -> list[Job]:
        key = path_key(Path(input_file))
        return [j for j in self._snapshot() if j.state not in TERMINAL and path_key(Path(j.input)) == key
                and (engine_id is None or j.engine.get("id") == engine_id)]

    def active_inputs(self) -> set[str]:
        """``path_key`` of every input that has a job still queued or running."""
        return {path_key(Path(j.input)) for j in self._snapshot() if j.state not in TERMINAL}

    def tail(self, job_id: str, channel: str) -> str:
        t = self._tails.get(job_id, {}).get(channel)
        return t.get() if t else ""

    def snapshot(self) -> list[Job]:
        """The jobs, copied under the lock; safe to call from the GUI thread."""
        return self._snapshot()

    def _snapshot(self) -> list[Job]:
        """The jobs, copied under the lock (worker threads add and update them)."""
        with self._lock:
            return list(self.jobs.values())

    def _busy(self, output: Path) -> Job | None:
        with self._lock:  # plan() runs in a worker thread while start() adds jobs on the GUI thread
            jobs = list(self.jobs.values())
        for j in jobs:
            if (j.state not in TERMINAL or j.unreconciled) and overlaps(Path(j.output), output):
                return j
        return None

    # ---- plan

    def plan(self, input_file: Path, engine: Engine | None, output_setting: str, schema=None,
             engine_count: int = 1, check: EngineCheck | None = None) -> RunPlan:
        input_file = Path(input_file).resolve()
        check = check or check_engine(engine)
        output = (destination(input_file, engine.id, engine_count, output_setting) if engine
                  else output_base(input_file, output_setting))
        plan = RunPlan(None, engine, output, engine_version=check.version)
        if not check.ok:
            plan.errors.append(check.message)
        case, errors = prepare_case(input_file, schema)
        plan.errors.extend(errors)
        plan.case = case
        if case:
            plan.warnings = list(case.schema_warnings)
        busy = self._busy(output)
        if busy:
            plan.errors.append(tr("run.err.destBusy", path=output))
        # Collisions: output vs input, dependencies, engine, private storage.
        others: list[Path] = [input_file]
        if case:
            others += [d.source for d in case.dependencies]
        if engine and engine.executable and engine.kind == "native":
            others.append(Path(engine.executable))
        for other in others:
            if overlaps(output, other):
                plan.errors.append(tr("run.err.collision", output=output, other=other))
        if overlaps(output, self.storage):
            plan.errors.append(tr("run.err.collision", output=output, other=self.storage))
        inv = inventory(output)
        plan.errors.extend(inv.errors)
        plan.existing = inv
        return plan

    # ---- start

    def start(self, plan: RunPlan, replace_confirmed: bool) -> Job:
        if not plan.ok or plan.case is None or plan.engine is None or plan.output is None:
            raise RunError("; ".join(plan.errors) or "Invalid plan")
        if plan.needs_confirmation and not replace_confirmed:
            raise RunError("Replacement of existing results was not confirmed.")
        case, engine, output = plan.case, plan.engine, plan.output
        with self._lock:
            if self._busy(output):
                raise RunError(tr("run.err.destBusy", path=output))
            job = Job(
                id=_dt.datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8],
                input=str(case.input), output=str(output),
                engine={"id": engine.id, "name": engine.name, "kind": engine.kind, "executable": engine.executable,
                        "distribution": engine.distribution, "version": plan.engine_version},
                state="queued", startedAt=_now(), schemaWarnings=list(case.schema_warnings),
                logDirectory=str(output),
            )
            self.jobs[job.id] = job
            self._tails[job.id] = {"stdout": _Tail(), "stderr": _Tail()}
            self._persist(job)
            self._queue.append((job.id, plan))
        logger.info("job %s queued: %s with %s -> %s", job.id, job.input, engine.name, job.output)
        self.on_change(job)
        self._schedule()
        return job

    def _schedule(self) -> None:
        """Start queued jobs while fewer than ``parallelism`` case × engine slots are busy."""
        started: list[tuple[Job, RunPlan]] = []
        with self._lock:
            while self._queue and len(self._active) < max(1, int(self.parallelism)):
                job_id, plan = self._queue.pop(0)
                job = self.jobs[job_id]
                if job.state != "queued":
                    continue
                self._active.add(job_id)
                job.state = "preparing"
                self._persist(job)
                started.append((job, plan))
        for job, plan in started:
            self.on_change(job)
            threading.Thread(target=self._supervise, args=(job, plan), name=f"job-{job.id}", daemon=True).start()

    def _supervise(self, job: Job, plan: RunPlan) -> None:
        try:
            self._run(job, plan)
        finally:
            with self._lock:
                # The slot is freed whenever the supervisor ends. A process whose stop was not confirmed
                # keeps only its destination locked (unreconciled), never the queue.
                self._active.discard(job.id)
            self._schedule()

    def stop(self, job_id: str) -> None:
        with self._lock:
            job = self.jobs.get(job_id)
            if job is None or job.state in TERMINAL:
                return
            self._cancel.add(job_id)
            queued = job.state == "queued"
            if queued:
                self._queue = [(i, p) for i, p in self._queue if i != job_id]
                job.state, job.finishedAt = "cancelled", _now()
            else:
                job.state = "stopping"
            proc = self._procs.get(job_id)
            self._persist(job)
        logger.info("job %s: stop requested (%s)", job_id, job.state)
        self.on_change(job)
        if proc is not None:
            t = threading.Thread(target=self._terminate_job, args=(job_id, proc), daemon=True)
            with self._lock:
                self._stoppers.append(t)
            t.start()

    def stop_all(self, wait: float | None = None) -> None:
        """Stop every running job; with ``wait`` (seconds), block until their processes are stopped.

        On exit the interpreter kills daemon threads: waiting here lets the
        SIGTERM / taskkill / WSL --stop (and the SIGKILL after the grace) be sent.
        """
        with self._lock:
            running = [j.id for j in self.jobs.values() if j.state not in TERMINAL]
        for job_id in running:
            self.stop(job_id)
        if wait is None:
            return
        deadline = time.monotonic() + wait
        with self._lock:
            stoppers = list(self._stoppers)
        for t in stoppers:
            t.join(max(0.0, deadline - time.monotonic()))

    def _terminate_job(self, job_id: str, proc: subprocess.Popen) -> None:
        wsl = self._wsl.get(job_id)
        if wsl is None:
            self._terminate(proc)
            return
        base, control, token = wsl
        try:  # the wrapper signals only the recorded Linux process group
            subprocess.run(base + ["bash", self.wsl_wrapper(base), "--stop", control, token],
                           capture_output=True, timeout=30, stdin=subprocess.DEVNULL, **_hidden_kwargs())
        except (OSError, subprocess.SubprocessError):
            pass
        try:
            proc.wait(timeout=STOP_GRACE_SECONDS)
        except subprocess.TimeoutExpired:
            self._terminate(proc)  # the Windows-side wsl.exe tree only

    @staticmethod
    def wsl_wrapper(base: list[str]) -> str:
        from ..resources import RESOURCES

        dist = base[base.index("-d") + 1] if "-d" in base else None
        return host_to_wsl(str(RESOURCES / "run-wsl.sh"), dist)

    @staticmethod
    def _terminate(proc: subprocess.Popen) -> None:
        """Stop only this job's process group / tree; never by process name."""
        if proc.poll() is not None:
            return
        try:
            if IS_WINDOWS:
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T"], capture_output=True, **_hidden_kwargs())
            else:
                os.killpg(proc.pid, signal.SIGTERM)
        except (OSError, subprocess.SubprocessError):
            pass
        try:
            proc.wait(timeout=STOP_GRACE_SECONDS)
            return
        except subprocess.TimeoutExpired:
            pass
        try:
            if IS_WINDOWS:
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, **_hidden_kwargs())
            else:
                os.killpg(proc.pid, signal.SIGKILL)
        except (OSError, subprocess.SubprocessError):
            pass

    # ---- worker

    def _update(self, job: Job, **changes: Any) -> None:
        if "state" in changes and changes["state"] != job.state:
            details = ", ".join(f"{k}={changes[k]}" for k in ("pid", "exitCode", "signal", "error") if changes.get(k))
            logger.info("job %s: %s -> %s%s", job.id, job.state, changes["state"], f" ({details})" if details else "")
        with self._lock:
            for k, v in changes.items():
                setattr(job, k, v)
            self._persist(job)
        self.on_change(job)

    def _revalidate(self, plan: RunPlan) -> None:
        case = plan.case
        if sha256_file(case.input) != case.input_hash:
            raise RunError(tr("run.err.changed", path=case.input))
        for d in case.dependencies:
            if sha256_file(d.source) != d.digest:
                raise RunError(tr("run.err.changed", path=d.source))
        now = inventory(plan.output)
        if now.errors:
            raise RunError(now.errors[0])
        if now.files != (plan.existing.files if plan.existing else []):
            raise RunError(tr("run.err.changed", path=plan.output))

    def _stage(self, job: Job, case: PreparedCase) -> tuple[Path, Path, list[dict]]:
        jdir = self._job_dir(job.id)
        input_dir, deps_dir = jdir / "input", jdir / "dependencies"
        input_dir.mkdir(parents=True, exist_ok=True)
        deps_dir.mkdir(parents=True, exist_ok=True)
        names: dict[str, str] = {}
        for d in case.dependencies:
            names.setdefault(path_key(d.source), f"{len(names) + 1}-{d.source.name}")
        for d in case.dependencies:
            name = names[path_key(d.source)]
            target = deps_dir / name
            if target.exists():
                continue
            data = d.source.read_bytes()
            if hashlib.sha256(data).hexdigest() != d.digest:
                raise RunError(tr("run.err.changed", path=d.source))
            if d.is_json:
                children = [(c.pointer, names[path_key(c.source)]) for c in case.dependencies
                            if c.owner is not None and path_key(c.owner) == path_key(d.source)]
                if children:
                    data = rewrite_references(data.decode("utf-8"), children).encode("utf-8")
            target.write_bytes(data)
        data = case.input.read_bytes()
        if hashlib.sha256(data).hexdigest() != case.input_hash:
            raise RunError(tr("run.err.changed", path=case.input))
        sets = [(d.pointer, names[path_key(d.source)]) for d in case.dependencies if d.owner is None]
        text = rewrite_references(data.decode("utf-8"), sets) if sets else None
        staged = input_dir / case.input.name
        staged.write_bytes(text.encode("utf-8") if text is not None else data)
        rewrites = [{"pointer": d.pointer, "owner": str(d.owner) if d.owner else None,
                     "source": str(d.source), "staged": names[path_key(d.source)]} for d in case.dependencies]
        return staged, deps_dir, rewrites

    def _backup(self, job: Job, output: Path, names: list[str]) -> None:
        backup = self._job_dir(job.id) / "previous-results"
        moved: list[tuple[Path, Path]] = []
        try:
            for name in names:
                src, dst = output / name, backup / name
                dst.parent.mkdir(parents=True, exist_ok=True)
                os.replace(src, dst)
                moved.append((src, dst))
        except OSError as e:
            failed = []
            for src, dst in reversed(moved):
                try:
                    if src.exists():
                        raise FileExistsError(src)
                    os.replace(dst, src)
                except OSError:
                    failed.append(str(src))
            msg = tr("run.err.backup", error=e)
            if failed:
                msg += " " + tr("run.err.rollback", count=len(failed), path=backup)
            raise RunError(msg) from None

    def _pump(self, job: Job, stream, channel: str, sink) -> None:
        tail = self._tails[job.id][channel]
        # Incremental: a character split between two reads is decoded whole (no "Simula��o").
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        for raw in iter(lambda: stream.read1(65536) if hasattr(stream, "read1") else stream.read(65536), b""):
            sink.write(raw)
            sink.flush()
            text = decoder.decode(raw)
            if text:
                tail.add(text)
                self.on_output(job, channel, text)
        rest = decoder.decode(b"", final=True)
        if rest:
            tail.add(rest)
            self.on_output(job, channel, rest)

    def _run(self, job: Job, plan: RunPlan) -> None:
        case, engine, output = plan.case, plan.engine, plan.output
        texts: list[str] = []
        backed_up = False
        try:
            self._revalidate(plan)
            staged, deps_dir, rewrites = self._stage(job, case)
            # Last point where a cancel needs no clean-up. After the backup, a
            # cancel is applied to the process right after it is spawned.
            with self._lock:
                if job.id in self._cancel:
                    raise _Cancelled()
            output.mkdir(parents=True, exist_ok=True)
            if plan.existing and plan.existing.files:
                self._backup(job, output, plan.existing.names)
                backed_up = True
            if engine.kind == "wsl":
                dist, linux_exe = wsl_target(engine.executable, engine.distribution)
                conv = lambda p: host_to_wsl(str(p), dist)  # noqa: E731
                engine_args = [linux_exe, "-i", conv(staged), "-d", conv(output) + "/",
                               "-o", conv(output / "simulacao.log"), "-p", conv(deps_dir) + "/"]
            else:
                engine_args = [engine.executable, "-i", str(staged), "-d", str(output) + os.sep,
                               "-o", str(output / "simulacao.log"), "-p", str(deps_dir) + os.sep]
            if case.injector:
                engine_args += ["-s", "INJETOR"]
            args = engine_args
            if engine.kind == "wsl":
                base = _wsl_base(dist)
                token = uuid.uuid4().hex
                control = self._job_dir(job.id) / "wsl-control"
                self._wsl[job.id] = (base, conv(control), token)
                args = base + ["bash", self.wsl_wrapper(base), "--run", conv(output), conv(control), token] + engine_args
            job.args = args
            manifest = manifest_template({
                "version": plan.engine_version, "jobId": job.id, "input": str(case.input),
                "inputHash": case.input_hash, "engine": job.engine, "args": args, "cwd": str(output),
                "dependencies": [{"pointer": d.pointer, "source": str(d.source), "digest": d.digest}
                                 for d in case.dependencies],
                "pathRewrites": rewrites, "schemaWarnings": case.schema_warnings,
                "startedAt": job.startedAt, "state": "running",
            })
            write_json_atomic(output / MANIFEST_FILE, manifest)
            with open(output / "stdout.log", "wb") as out_f, open(output / "stderr.log", "wb") as err_f:
                try:
                    proc = subprocess.Popen(
                        args, cwd=str(output), stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, **_group_kwargs(),
                    )
                except OSError as e:
                    raise RunError(tr("run.err.process", error=e)) from None
                with self._lock:
                    self._procs[job.id] = proc
                    cancelled_early = job.id in self._cancel
                self._update(job, state="stopping" if cancelled_early else "running", pid=proc.pid, args=args)
                if cancelled_early:
                    threading.Thread(target=self._terminate_job, args=(job.id, proc), daemon=True).start()
                pumps = [
                    threading.Thread(target=self._pump, args=(job, proc.stdout, "stdout", out_f), daemon=True),
                    threading.Thread(target=self._pump, args=(job, proc.stderr, "stderr", err_f), daemon=True),
                ]
                for t in pumps:
                    t.start()
                code = proc.wait()
                for t in pumps:
                    t.join(timeout=10)
            with self._lock:
                self._procs.pop(job.id, None)
                cancelled = job.id in self._cancel
            sig = None
            if not IS_WINDOWS and code < 0:
                try:
                    sig = signal.Signals(-code).name
                except ValueError:
                    sig = str(-code)
            texts = [self.tail(job.id, "stdout"), self.tail(job.id, "stderr")]
            log = output / "simulacao.log"
            if log.is_file():
                from .results import read_tail
                texts.append(read_tail(log))
            if cancelled:
                state, error = "cancelled", None
            elif sig:
                state, error = "failed", tr("run.err.signal", signal=sig)
            elif code != 0:
                state, error = "failed", tr("run.err.exit", code=code)
            elif any(failure_evidence(t) for t in texts):
                state, error = "failed", tr("run.err.evidence")
            else:
                state, error = "completed", None
            finished = _now()
            manifest.update(state=state, exitCode=code if code >= 0 else None, signal=sig, error=error,
                            finishedAt=finished, outputs=inventory(output).names)
            write_json_atomic(output / MANIFEST_FILE, manifest)
            self._update(job, state=state, error=error, exitCode=code if code >= 0 else None,
                         signal=sig, finishedAt=finished)
        except _Cancelled:
            self._update(job, state="cancelled", finishedAt=_now())
        except Exception as e:  # noqa: BLE001 - any failure must end the job, never leave it "running"
            if not isinstance(e, (RunError, OSError)):
                logger.exception("job %s: unexpected error", job.id)
            with self._lock:
                proc = self._procs.pop(job.id, None)
            if proc is not None and proc.poll() is None:
                # The process outlived its supervisor: stop it before releasing the destination.
                self._terminate_job(job.id, proc)
                if proc.poll() is None:
                    with self._lock:
                        self._procs[job.id] = proc  # a later Parar can still reach it
                    self._update(job, state="stopping", unreconciled=True, error=tr("run.err.stopUnconfirmed"))
                    threading.Thread(target=self._await_exit, args=(job, proc), daemon=True).start()
                    return
            error = str(e) if isinstance(e, (RunError, OSError)) else f"{type(e).__name__}: {e}"
            if backed_up and job.pid is None:
                error += f" ({self._job_dir(job.id) / 'previous-results'})"
            self._update(job, state="failed", error=error, finishedAt=_now())


class _Cancelled(Exception):
    pass
