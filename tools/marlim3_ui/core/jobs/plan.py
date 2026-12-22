"""Planning a run (no side effects): the case, its dependencies, schema warnings, the destination."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath
from typing import Any, TYPE_CHECKING

from .. import jsonpointer as jp
from .. import translation
from ..i18n import tr
from ..jsondoc import Issue, parse
from ..results import output_base
from ..settings import Engine
from .common import path_key, sha256_file
from .staging import Inventory
from ..model import as_dict

if TYPE_CHECKING:
    from ..schema import SchemaIndex

DEPENDENCY_KEYS = frozenset({"pvtsimArq", "SnapShotArq", "arquivoAP", "arquivoPvtsim", "arquivoWax", "arquivo"})
MESH_KEYS = frozenset({"elemento", "no", "poly"})  # files of a "malha" object (solver.cpp reads them from -p)
AP_DEFAULT = "leituraAP.json"
FILES = "files"  # the ``source`` of an issue about a file the model names
_CONTROL = re.compile(r"[\x00-\x1f]")


def destination(input_file: Path, engine_id: str, engine_count: int, setting: str | None) -> Path:
    """``base`` for one engine, sibling ``base_<id>`` for several (never a subfolder)."""
    base = output_base(input_file, setting)
    return base if engine_count <= 1 else base.with_name(f"{base.name}_{engine_id}")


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


def model_files(value: Any, base_dir: Path, shown: Callable[[str], str] = jp.display,
                hashed: bool = True) -> tuple[list[Dependency], list[Issue]]:
    """The files ``value`` names, looked for as the engine does (from the model's folder), and what is wrong
    with them, each at the pointer of ``value`` that leads to the file. ``hashed=False`` only looks: no digest."""
    deps: list[Dependency] = []
    issues: list[Issue] = []
    visited: set[str] = set()

    def visit(node: Any, ptr: str, base: Path, owner: Path | None, origin: str) -> None:
        in_mesh = jp.split(ptr)[-1:] == ["malha"]
        for child_ptr, key, child in _pointer_tokens(node, ptr):
            if (key in DEPENDENCY_KEYS or (in_mesh and key in MESH_KEYS)) and isinstance(child, str):
                if child.strip():
                    check(child, child_ptr, base, owner, origin or child_ptr)
            elif isinstance(child, (dict, list)):
                visit(child, child_ptr, base, owner, origin)

    def check(name: str, ptr: str, base: Path, owner: Path | None, origin: str) -> None:
        where = f"{owner} {jp.display(ptr)}" if owner else shown(ptr)

        def wrong(key: str, **params: Any) -> None:
            issues.append(Issue(origin, tr(key, **params), "error", FILES))

        if _CONTROL.search(name):
            return wrong("run.err.depPath", pointer=where)
        if Path(name).is_absolute() or PureWindowsPath(name).is_absolute():
            # the engine reads <model folder> + value: an absolute path cannot be found
            return wrong("run.err.depAbsolute", pointer=where, value=name)
        source = (base / name).resolve()
        if not source.is_file():
            return wrong("run.err.depMissing", pointer=where, value=name, path=source)
        try:
            digest = sha256_file(source) if hashed else ""
            dep = Dependency(ptr, name, source, digest, owner)
            deps.append(dep)
            if source.suffix.lower() != ".json":
                return None
            parsed = parse(source.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError) as e:
            return wrong("run.err.depUnreadable", pointer=where, error=e)
        if not parsed.ok:
            return wrong("run.err.depInvalidJson", path=source, error=parsed.issues[-1].message)
        dep.is_json = True
        if path_key(source) not in visited:
            visited.add(path_key(source))
            visit(parsed.root.to_python() if parsed.root else None, "", source.parent, source, origin)
        return None

    visit(value, "", base_dir, None, "")
    return deps, issues


def collect_dependencies(value: Any, base_dir: Path) -> tuple[list[Dependency], list[str]]:
    """``model_files`` with the messages alone."""
    deps, issues = model_files(value, base_dir)
    return deps, [i.message for i in issues]


def _with_ap_file(model: dict[str, Any]) -> dict[str, Any]:
    """``model`` (Portuguese keys) as the engine reads it: an AP with no file named reads ``leituraAP.json``."""
    cfg = model.get("configuracaoInicial")
    if isinstance(cfg, dict) and cfg.get("AP") is True and "arquivoAP" not in cfg:
        return dict(model, configuracaoInicial=dict(cfg, arquivoAP=AP_DEFAULT))
    return model


def file_issues(model: Any, folder: Path) -> list[Issue]:
    """What is wrong with the files a ``model`` (Portuguese keys) kept in ``folder`` names: with any of these,
    a run does not start."""
    return model_files(_with_ap_file(model), folder, hashed=False)[1] if isinstance(model, dict) else []


def schema_warnings(value: dict[str, Any], schema: SchemaIndex | None) -> list[str]:
    out: list[str] = []
    if schema is not None:
        out.extend(f"{jp.display(i.pointer)}: {i.message}" for i in schema.validate(value))
    cfg = as_dict(value.get("configuracaoInicial"))

    def blank(v: Any) -> bool:
        return not isinstance(v, str) or not v.strip()

    if cfg.get("modeloFluidoTabelaFlash") is True and value.get("sistema") != "INJETOR" and blank(cfg.get("pvtsimArq")):
        out.append("/configuracaoInicial/pvtsimArq: required by the PVT table fluid model but not informed.")
    if cfg.get("condicaoInicial") == 2 and blank(cfg.get("SnapShotArq")):
        out.append("/configuracaoInicial/SnapShotArq: required for snapshot initial conditions but not informed.")
    return out


def prepare_case(input_file: Path, schema: SchemaIndex | None = None,
                 data: bytes | None = None) -> tuple[PreparedCase | None, list[str]]:
    """The case at ``input_file`` ready to run, or what keeps it from running. ``data`` stands for the file's
    content (a model with changes not saved yet, only checked)."""
    from ..schema import detect_language

    input_file = Path(input_file).resolve()
    try:
        data = input_file.read_bytes() if data is None else data
        text = data.decode("utf-8")
    except (OSError, UnicodeDecodeError) as e:
        return None, [tr("run.err.inputUnreadable", path=input_file, error=e)]
    if text.startswith("\ufeff"):  # the engine's reader refuses it ("Valor indevido ou inesperado")
        return None, [tr("run.err.bom", path=input_file)]
    parsed = parse(text)
    root = parsed.root
    if not parsed.ok or root is None or root.kind != "object":
        msg = parsed.issues[-1].message if parsed.issues else "parse error"
        return None, [tr("run.err.inputInvalid", path=input_file, error=msg)]
    value = root.to_python()
    warnings = [f"{jp.display(i.pointer)}: {i.message}" for i in parsed.issues]
    warnings += schema_warnings(value, schema)
    english = detect_language(value) == "en"  # read with Portuguese keys, as the engine does
    model = translation.to_pt(value) if english else value
    working = _with_ap_file(model)
    deps, issues = model_files(
        working, input_file.parent, lambda p: jp.display(translation.doc_pointer(value, p) if english else p))
    if issues:
        return None, [i.message for i in issues]
    return PreparedCase(
        input_file, text, hashlib.sha256(data).hexdigest(), model.get("sistema") == "INJETOR",
        working is not model, warnings, deps,
    ), []


@dataclass
class RunPlan:
    case: PreparedCase | None
    engine: Engine | None
    output: Path | None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    existing: Inventory | None = None
    engine_version: str | None = None
    input: Path | None = None  # the model, also when ``case`` could not be prepared

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def needs_confirmation(self) -> bool:
        return bool(self.existing and self.existing.files)
