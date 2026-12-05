"""Case generator (spec §10): planning, names, sequences, key/value matching, generation.

The preview and the generation share :func:`plan`, so names and combinations
shown are exactly those generated. The base model is never modified or run.
"""

from __future__ import annotations

import copy
import datetime as _dt
import hashlib
import json
import math
import os
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from collections.abc import Callable, Iterator

from . import jsonpointer as jp
from .presentation import CellError, format_cell, parse_cell

MODES = ("combination", "grouped", "mixed")
RELATIONS = ("combination", "grouped")
SEQUENCE_LIMIT = 100_000
PREVIEW_PAGE = 100
MAX_NAME = 200
MANIFEST = "study-manifest.json"
NAME_SYNTAX = "Sintaxe: %n: número sequencial; %k1: chave da coluna 1; %v1: valor da coluna 1; %b: nome base."
DEPENDENCY_KEYS = frozenset({"pvtsimArq", "SnapShotArq", "arquivoAP", "arquivoPvtsim", "arquivoWax", "arquivo"})
_RESERVED_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
_MAX_SAFE = 2**53 - 1

_MODE_ALIASES = {
    "combination": "combination", "combinacao": "combination", "combinação": "combination", "combine": "combination",
    "product": "combination", "cartesian": "combination",
    "grouped": "grouped", "group": "grouped", "agrupado": "grouped", "agrupar": "grouped", "zip": "grouped",
    "mixed": "mixed", "misto": "mixed", "mixto": "mixed",
}
_RELATION_ALIASES = {
    "combination": "combination", "combinar": "combination", "combine": "combination", "combinacao": "combination",
    "combinação": "combination", "grouped": "grouped", "agrupar": "grouped", "group": "grouped", "agrupado": "grouped",
}


class StudyError(ValueError):
    pass


# ---------------------------------------------------------------- data


@dataclass
class Match:
    key: str
    value: Any


@dataclass
class StudyColumn:
    path: str
    values: list[Any]
    relation: str = "combination"
    match: Match | None = None
    targets: list[str] | None = None

    def effective_targets(self) -> list[str]:
        if self.match is not None:
            return list(self.targets or [])
        return [self.path] if self.path else []


@dataclass
class StudyConfig:
    directory: str = ""
    mode: str = "combination"
    nameTemplate: str = ""
    columns: list[StudyColumn] = field(default_factory=list)
    version: int = 1


# ---------------------------------------------------------------- pointers


def normalize_path(path: str) -> str | None:
    """JSON Pointer from a pointer or a legacy ``\\``-separated path; ``None`` if invalid."""
    p = (path or "").strip()
    if not p:
        return ""
    if p.startswith("/"):
        return p
    if "\\" in p:
        parts = [t for t in p.split("\\") if t != ""]
        return jp.join(parts) if parts else None
    return jp.join([p])


def lookup(doc: Any, pointer: str) -> tuple[bool, Any]:
    node = doc
    for token in jp.split(pointer):
        if isinstance(node, dict) and token in node:
            node = node[token]
        elif isinstance(node, list) and jp.array_index(token) is not None and jp.array_index(token) < len(node):
            node = node[jp.array_index(token)]
        else:
            return False, None
    return True, node


def _assign(doc: Any, pointer: str, value: Any) -> None:
    tokens = jp.split(pointer)
    node = doc
    for token in tokens[:-1]:
        node = node[jp.array_index(token)] if isinstance(node, list) else node[token]
    last = tokens[-1]
    if isinstance(node, list):
        node[jp.array_index(last)] = value
    else:
        node[last] = value


def category(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    return "object"


def deep_equal(a: Any, b: Any) -> bool:
    """JSON equality: lists ordered, objects by keys/values, ``10`` ≠ ``"10"``, ``true`` ≠ ``1``."""
    if category(a) != category(b):
        return False
    if isinstance(a, list):
        return len(a) == len(b) and all(deep_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(deep_equal(a[k], b[k]) for k in a)
    return a == b


def _json_issue(value: Any) -> str | None:
    if isinstance(value, float) and not math.isfinite(value):
        return "número não finito"
    if isinstance(value, int) and not isinstance(value, bool) and abs(value) > _MAX_SAFE:
        return "inteiro fora da faixa segura"
    if isinstance(value, list):
        return next((i for i in map(_json_issue, value) if i), None)
    if isinstance(value, dict):
        return next((i for i in map(_json_issue, value.values()) if i), None)
    return None


# ---------------------------------------------------------------- configuration files


def _pick(obj: dict, keys: list[str]) -> tuple[bool, Any]:
    for k in keys:
        if k in obj:
            return True, obj[k]
    return False, None


def _alias(table: dict, value: Any) -> str | None:
    return table.get(str(value).strip().lower()) if isinstance(value, str) else None


def normalize_config(data: Any) -> StudyConfig:
    """Accept current and older study files (no version/template/relation, ``\\`` paths, PT aliases)."""
    if not isinstance(data, dict):
        raise StudyError("Configuração de estudo inválida: esperado um objeto JSON.")
    if data.get("version") not in (None, 0, 1, "1"):
        raise StudyError(f"Versão de configuração de estudo não suportada: {data.get('version')}.")
    found, directory = _pick(data, ["directory", "diretorio", "diretório", "outputDirectory"])
    if found and not isinstance(directory, str):
        raise StudyError("Diretório inválido na configuração.")
    found_mode, mode_raw = _pick(data, ["mode", "modo", "method", "metodo", "método"])
    mode = _alias(_MODE_ALIASES, mode_raw) if found_mode else "combination"
    if not mode:
        raise StudyError(f"Modo de estudo desconhecido: {mode_raw}.")
    found_t, template = _pick(data, ["nameTemplate", "template", "nomeCasos", "caseName"])
    if found_t and template is not None and not isinstance(template, str):
        raise StudyError("Nome dos casos inválido na configuração.")
    _f, cols = _pick(data, ["columns", "colunas"])
    if not isinstance(cols, list):
        raise StudyError("Configuração de estudo sem lista de colunas.")
    columns = []
    for i, raw in enumerate(cols, 1):
        try:
            columns.append(_normalize_column(raw))
        except StudyError as e:
            raise StudyError(f"Coluna {i}: {e}") from None
    return StudyConfig(directory or "", mode, template if isinstance(template, str) else "", columns)


def _normalize_column(raw: Any) -> StudyColumn:
    if not isinstance(raw, dict):
        raise StudyError("coluna inválida.")
    found_p, path = _pick(raw, ["path", "key", "chave", "caminho", "pointer"])
    if found_p and not isinstance(path, str):
        raise StudyError("caminho inválido.")
    _f, values = _pick(raw, ["values", "valores"])
    if not isinstance(values, list):
        raise StudyError("lista de valores ausente.")
    issue = _json_issue(values)
    if issue:
        raise StudyError(issue)
    found_r, rel = _pick(raw, ["relation", "relacao", "relação"])
    relation = _alias(_RELATION_ALIASES, rel) if found_r else "combination"
    if not relation:
        raise StudyError(f"relação desconhecida: {rel}.")
    col = StudyColumn("", copy.deepcopy(values), relation)
    found_m, m = _pick(raw, ["match", "correspondencia", "correspondência"])
    if found_m and m is not None:
        if not isinstance(m, dict) or not isinstance(m.get("key"), str) or "value" not in m:
            raise StudyError("critério de chave/valor inválido.")
        col.match = Match(m["key"], copy.deepcopy(m["value"]))
    found_t, targets = _pick(raw, ["targets", "alvos"])
    if found_t and targets is not None:
        if not isinstance(targets, list) or any(not isinstance(t, str) for t in targets):
            raise StudyError("lista de alvos inválida.")
        if col.match is None:
            raise StudyError("alvos múltiplos exigem critério de chave/valor.")
        col.targets = []
        for t in targets:
            p = normalize_path(t)
            if not p:
                raise StudyError(f"alvo inválido: {t}")
            if p not in col.targets:
                col.targets.append(p)
    p = normalize_path(path) if found_p and path.strip() else ""
    if p is None:
        raise StudyError(f"caminho inválido: {path}")
    col.path = p or (col.targets[0] if col.targets else "")
    return col


def config_to_json(config: StudyConfig) -> dict:
    """Canonical version-1 JSON: the computed values, never the sequence form fields."""
    cols = []
    for c in config.columns:
        out: dict[str, Any] = {"path": c.path, "values": copy.deepcopy(c.values), "relation": c.relation}
        if c.match is not None:
            out["match"] = {"key": c.match.key, "value": copy.deepcopy(c.match.value)}
            out["targets"] = list(c.targets or [])
        cols.append(out)
    return {"version": 1, "directory": config.directory, "mode": config.mode,
            "nameTemplate": config.nameTemplate, "columns": cols}


def stem(base_name: str) -> str:
    return re.sub(r"\.[^.\\/]*$", "", Path(base_name).name)


def default_directory(base_name: str) -> str:
    return f"estudo_{stem(base_name)}"


def config_file(base_path: Path, directory: str) -> Path:
    """``<base folder>/<last folder of directory>.json`` (``estudos/rodada1`` → ``rodada1.json``)."""
    d = (directory or default_directory(base_path.name)).replace("\\", "/").rstrip("/")
    name = d.split("/")[-1] or default_directory(base_path.name)
    target = base_path.parent / f"{name}.json"
    if os.path.normcase(os.path.abspath(target)) == os.path.normcase(os.path.abspath(base_path)):
        raise StudyError("A configuração do estudo não pode substituir o caso base.")
    return target


def is_study_config(path: Path) -> bool:
    """True when ``path`` holds a study configuration written by this tool (safe to replace)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and isinstance(data.get("columns"), list) and "nameTemplate" in data


def save_config(config: StudyConfig, base_path: Path) -> Path:
    target = Path(os.path.realpath(config_file(Path(base_path), config.directory)))  # links are written through
    if target.exists() and not is_study_config(target):  # a model, a dependency (AP table…): never replaced
        raise StudyError(f"{target} já existe e não é uma configuração de estudo; escolha outro nome de "
                         "diretório para o estudo.")
    tmp = target.with_name(f".{target.name}.tmp")
    tmp.write_text(json.dumps(config_to_json(config), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, target)
    return target


def load_config(path: Path) -> StudyConfig:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise StudyError(f"{path}: {e}") from None
    return normalize_config(data)


def output_directory(base_path: Path, directory: str) -> Path:
    d = Path((directory or default_directory(Path(base_path).name)).strip())
    return d if d.is_absolute() else Path(base_path).parent / d


# ---------------------------------------------------------------- column values (grid cells)


def column_values(cells: list[str], previous: Any = ..., schema: dict | None = None) -> list[Any]:
    """Interpret one grid column: trailing blanks are omitted, an inner blank is an error."""
    texts = list(cells)
    while texts and not texts[-1].strip():
        texts.pop()
    values = []
    for i, t in enumerate(texts, 1):
        if not t.strip() and category(previous) not in ("array", "string"):
            raise StudyError(f"linha {i}: célula vazia não interpretável.")
        try:
            values.append(parse_cell(t, previous, schema))
        except CellError as e:
            raise StudyError(f"linha {i}: {e}") from None
    return values


# ---------------------------------------------------------------- combinations


def build_blocks(config: StudyConfig) -> list[list[int]]:
    if config.mode not in MODES:
        raise StudyError("Modo de estudo desconhecido.")
    if not config.columns:
        raise StudyError("Adicione ao menos uma chave.")
    blocks: list[list[int]] = []
    for i, c in enumerate(config.columns):
        if not c.values:
            raise StudyError(f"Coluna {i + 1}: sem valores.")
        grouped = i > 0 and (config.mode == "grouped" or (config.mode == "mixed" and c.relation == "grouped"))
        if grouped:
            blocks[-1].append(i)
        else:
            blocks.append([i])
    for b in blocks:
        sizes = {len(config.columns[i].values) for i in b}
        if len(sizes) > 1:
            names = ", ".join(str(i + 1) for i in b)
            raise StudyError(f"Colunas agrupadas ({names}) com quantidades diferentes de valores.")
    return blocks


def total(blocks: list[list[int]], config: StudyConfig) -> int:
    n = 1
    for b in blocks:
        n *= len(config.columns[b[0]].values)  # Python int: no float overflow
    return n


def indices_at(blocks: list[list[int]], config: StudyConfig, ordinal: int) -> list[int]:
    """Value index of every column for a 0-based ordinal; the last block varies fastest."""
    out = [0] * len(config.columns)
    rest = ordinal
    for b in reversed(blocks):
        size = len(config.columns[b[0]].values)
        rest, idx = divmod(rest, size)
        for i in b:
            out[i] = idx
    return out


# ---------------------------------------------------------------- names


_TOKEN_RE = re.compile(r"%(?:(n|b|%)|([kv])(\d+))")


def tokenize(template: str) -> list[tuple[str, Any]]:
    out: list[tuple[str, Any]] = []
    pos = 0
    while pos < len(template):
        i = template.find("%", pos)
        if i < 0:
            out.append(("text", template[pos:]))
            break
        if i > pos:
            out.append(("text", template[pos:i]))
        m = _TOKEN_RE.match(template, i)
        if not m:
            raise StudyError(f"Token desconhecido no nome: {template[i:i + 3]!r}.")
        if m.group(1) == "%":
            out.append(("text", "%"))
        elif m.group(1):
            out.append((m.group(1), None))
        else:
            out.append((m.group(2), int(m.group(3))))
        pos = m.end()
    return out


def effective_template(template: str) -> str:
    return template if template.strip() else "%b_%n"


def validate_template(template: str, column_count: int) -> list[tuple[str, Any]]:
    tokens = tokenize(effective_template(template))
    for kind, arg in tokens:
        if kind == "text" and arg is None:
            continue
        if kind == "text":
            if arg != "%" and _RESERVED_CHARS.search(arg):
                raise StudyError(f"Caractere inválido no nome dos casos: {arg!r}.")
        elif kind in ("k", "v") and not 1 <= arg <= column_count:
            raise StudyError(f"Coluna inexistente no nome: %{kind}{arg}.")
    return tokens


def sanitize(text: str) -> str:
    return _RESERVED_CHARS.sub("_", text)


def name_issue(name: str) -> str | None:
    if not name:
        return "nome vazio"
    if len(name) > MAX_NAME:
        return f"nome com mais de {MAX_NAME} caracteres"
    if name[-1] in ". ":
        return "nome termina com ponto ou espaço"
    if name.split(".")[0].upper().rstrip() in _WINDOWS_RESERVED:
        return f"nome reservado do Windows: {name}"
    return None


def key_name(targets: list[str]) -> str:
    names: list[str] = []
    for t in targets:
        tokens = [x for x in jp.split(t) if jp.array_index(x) is None]
        n = tokens[-1] if tokens else ""
        if n and n not in names:
            names.append(n)
    return "-".join(names)


def format_name(tokens: list[tuple[str, Any]], ordinal: int, count: int, base: str,
                keys: list[str], values: list[Any]) -> str:
    width = len(str(count))
    parts = []
    for kind, arg in tokens:
        if kind == "text":
            parts.append(arg)
        elif kind == "n":
            parts.append(str(ordinal + 1).zfill(width))
        elif kind == "b":
            parts.append(sanitize(base))
        elif kind == "k":
            parts.append(sanitize(keys[arg - 1]))
        else:
            parts.append(sanitize(format_cell(values[arg - 1])))
    name = "".join(parts)
    issue = name_issue(name)
    if issue:
        raise StudyError(f"Nome inválido para o caso {ordinal + 1}: {issue}.")
    return name + ".mr3"


class NameRegistry:
    """Incremental, case-insensitive duplicate detection."""

    def __init__(self) -> None:
        self._seen: dict[str, int] = {}

    def add(self, name: str, ordinal: int) -> None:
        k = name.casefold()
        if k in self._seen:
            raise StudyError(
                f"Nome repetido: {name} (casos {self._seen[k] + 1} e {ordinal + 1}). Use %n no nome dos casos.")
        self._seen[k] = ordinal


# ---------------------------------------------------------------- sequences


def parse_number(text: str | float | int | None) -> float | None:
    if text is None:
        return None
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return float(text)
    t = str(text).strip()
    if not t:
        return None
    if re.fullmatch(r"[+-]?\d+,\d+(?:[eE][+-]?\d+)?", t):
        t = t.replace(",", ".")
    if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", t):
        raise StudyError(f"número inválido: {text}")
    return float(t)


def _clean(value: float, scale: float) -> float:
    if value == int(value) and abs(value) <= _MAX_SAFE:
        return float(int(value))
    magnitude = max(abs(scale), abs(value))
    if not magnitude:
        return value
    digits = min(100, max(0, 14 - math.floor(math.log10(magnitude))))
    rounded = round(value, digits)
    tol = 64 * 2.220446049250313e-16 * magnitude
    result = rounded if abs(rounded - value) <= tol else value
    return 0.0 if result == 0 else result


def as_number(v: float) -> int | float:
    return int(v) if v == int(v) and abs(v) <= _MAX_SAFE else v


def solve_sequence(start=None, end=None, count=None, step=None) -> tuple[list[int | float], str, float]:
    """Compute the missing one of start/end/count/step; returns (values, computed field, computed value)."""
    labels = {"start": "Inicial", "end": "Final", "count": "Quantidade", "step": "Passo"}
    given: dict[str, float] = {}
    for name, raw in (("start", start), ("end", end), ("count", count), ("step", step)):
        try:
            v = parse_number(raw)
        except StudyError:
            raise StudyError(f"{labels[name]}: número inválido.") from None
        if v is None:
            continue
        if not math.isfinite(v):
            raise StudyError(f"{labels[name]}: número não finito.")
        if v == int(v) and abs(v) > _MAX_SAFE:
            raise StudyError(f"{labels[name]}: inteiro fora da faixa segura.")
        given[name] = v
    missing = [f for f in ("start", "end", "count", "step") if f not in given]
    if len(missing) != 1:
        raise StudyError("Informe exatamente 3 dos 4 campos (Inicial, Final, Quantidade, Passo).")
    fld = missing[0]
    if "count" in given:
        if given["count"] != int(given["count"]):
            raise StudyError("Quantidade deve ser inteira.")
        if not 1 <= given["count"] <= SEQUENCE_LIMIT:
            raise StudyError(f"Quantidade deve estar entre 1 e {SEQUENCE_LIMIT}.")
    s, e, n, st = given.get("start"), given.get("end"), given.get("count"), given.get("step")
    if fld == "count":
        if st == 0:
            raise StudyError("Passo zero não permite calcular a quantidade.")
        intervals = (e - s) / st
        if not math.isfinite(intervals):
            raise StudyError("Passo pequeno demais para distinguir os valores.")
        r = round(intervals)
        if intervals < 0 and r != 0:
            raise StudyError("Direção incoerente: o sinal do passo não leva do inicial ao final.")
        if abs(intervals - r) > 1e-9 * max(1, abs(intervals)):
            raise StudyError("O passo não alcança exatamente o valor final.")
        if r + 1 > SEQUENCE_LIMIT:
            raise StudyError(f"A sequência teria mais de {SEQUENCE_LIMIT} valores.")
        n = r + 1
        computed = float(n)
    elif fld == "step":
        n = int(n)
        if n == 1:
            if s != e:
                raise StudyError("Com um único valor, Inicial e Final devem ser iguais.")
            st = 0.0
        else:
            st = (e - s) / (n - 1)
        computed = _clean(st, max(abs(s), abs(e)))
    elif fld == "start":
        n = int(n)
        s = _clean(e - (n - 1) * st, max(abs(e), abs((n - 1) * st)))
        computed = s
    else:
        n = int(n)
        e = _clean(s + (n - 1) * st, max(abs(s), abs((n - 1) * st)))
        computed = e
    n = int(n)
    scale = max(abs(s), abs(e))
    values: list[float] = []
    for i in range(n):
        if i == 0:
            v = s
        elif i == n - 1:
            v = e
        else:
            v = _clean(s + i * st, max(scale, abs(i * st)))
        if not math.isfinite(v):
            raise StudyError("A sequência produz números não finitos.")
        if v == int(v) and abs(v) > _MAX_SAFE:
            raise StudyError("A sequência produz inteiros fora da faixa segura.")
        if i > 0 and st != 0 and (v == values[-1] or (v - values[-1]) * st < 0):
            raise StudyError("Passo pequeno demais para distinguir os valores.")
        values.append(v)
    return [as_number(v) for v in values], fld, computed


# ---------------------------------------------------------------- matching


def find_matches(base: Any, key_filter: str, value_json: str | Any) -> list[str]:
    """Pointers in the base whose key contains ``key_filter`` (case-insensitive) and value equals the JSON."""
    flt = (key_filter or "").strip().lower()
    if not flt:
        raise StudyError("Informe parte do nome da chave a pesquisar.")
    if isinstance(value_json, str):
        try:
            value = json.loads(value_json)
        except ValueError:
            raise StudyError("Valor a localizar deve ser JSON válido (texto entre aspas).") from None
    else:
        value = value_json
    out: list[str] = []

    def visit(node: Any, ptr: str) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                p = jp.child(ptr, k)
                if flt in k.lower() and deep_equal(v, value):
                    out.append(p)
                visit(v, p)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                visit(v, jp.child(ptr, i))

    visit(base, "")
    return out


def check_targets(config: StudyConfig, base: Any) -> list[list[str]]:
    """Resolve and validate every column's targets against the base."""
    resolved: list[list[str]] = []
    for i, c in enumerate(config.columns, 1):
        if c.match is not None:
            if not c.targets:
                raise StudyError(f"Coluna {i}: nenhum alvo selecionado para {c.match.key} = {json.dumps(c.match.value)}.")
            for t in c.targets:
                ok, v = lookup(base, t)
                if not ok or not deep_equal(v, c.match.value):
                    raise StudyError(f"Coluna {i}: o alvo {t} não tem mais o valor procurado no caso base.")
        targets = c.effective_targets()
        if not targets:
            raise StudyError(f"Coluna {i}: informe o caminho da chave.")
        for t in targets:
            if t == "":
                raise StudyError(f"Coluna {i}: a raiz não pode ser alterada.")
            ok, current = lookup(base, t)
            if not ok:
                ok_parent, parent = lookup(base, jp.parent(t) or "")
                if not ok_parent or not isinstance(parent, dict):
                    raise StudyError(f"Coluna {i}: caminho inexistente no caso base: {t}.")
                continue
            for v in c.values:
                if category(v) != category(current) and current is not None:
                    raise StudyError(
                        f"Coluna {i}: valor {format_cell(v)!s} incompatível com {t} ({category(current)}).")
        resolved.append(targets)
    flat = [(i, t) for i, ts in enumerate(resolved) for t in ts]
    for a in range(len(flat)):
        for b in range(a + 1, len(flat)):
            (ia, ta), (ib, tb) = flat[a], flat[b]
            if ta == tb or jp.is_ancestor(ta, tb) or jp.is_ancestor(tb, ta):
                if ia == ib and ta == tb:
                    continue
                raise StudyError(f"Alvos sobrepostos entre as colunas {ia + 1} e {ib + 1}: {ta} e {tb}.")
    return resolved


def apply_case(base: Any, targets: list[list[str]], config: StudyConfig, indices: list[int]) -> Any:
    doc = copy.deepcopy(base)
    for col, ts, idx in zip(config.columns, targets, indices):
        for t in ts:
            _assign(doc, t, copy.deepcopy(col.values[idx]))
    return doc


# ---------------------------------------------------------------- plan


@dataclass
class PlannedCase:
    ordinal: int
    name: str
    indices: list[int]
    values: list[Any]


@dataclass
class StudyPlan:
    config: StudyConfig
    base_name: str
    blocks: list[list[int]]
    total: int
    targets: list[list[str]]
    keys: list[str]
    tokens: list[tuple[str, Any]]

    def case(self, ordinal: int) -> PlannedCase:
        idx = indices_at(self.blocks, self.config, ordinal)
        values = [c.values[i] for c, i in zip(self.config.columns, idx)]
        name = format_name(self.tokens, ordinal, self.total, stem(self.base_name), self.keys, values)
        return PlannedCase(ordinal, name, idx, values)

    def page(self, start: int, count: int = PREVIEW_PAGE) -> list[PlannedCase]:
        """Cases of one preview page; names on the page are checked for repetition."""
        reg = NameRegistry()
        out = []
        for o in range(start, min(self.total, start + count)):
            c = self.case(o)
            reg.add(c.name, o)
            out.append(c)
        return out

    def iterate(self) -> Iterator[PlannedCase]:
        for o in range(self.total):
            yield self.case(o)


def plan(config: StudyConfig, base: Any, base_name: str) -> StudyPlan:
    """Single planning function shared by preview and generation."""
    if not isinstance(base, dict):
        raise StudyError("O caso base precisa ser um objeto JSON válido.")
    issue = _json_issue(base)
    if issue:
        raise StudyError(f"Caso base: {issue}.")
    blocks = build_blocks(config)
    targets = check_targets(config, base)
    tokens = validate_template(config.nameTemplate, len(config.columns))
    keys = [key_name(t) for t in targets]
    return StudyPlan(config, base_name, blocks, total(blocks, config), targets, keys, tokens)


# ---------------------------------------------------------------- generation


@dataclass
class GenerationResult:
    state: str  # completed | failed | cancelled
    files: list[str]
    destination: Path
    manifest: Path
    error: str | None = None
    warnings: list[str] = field(default_factory=list)


def _rebase_dependencies(doc: Any, base_dir: Path, dest: Path, warnings: list[str]) -> list[dict]:
    """Make file references relative to the destination; never copy or run them."""
    deps: list[dict] = []

    def visit(node: Any, ptr: str) -> None:
        if isinstance(node, dict):
            for k, v in list(node.items()):
                p = jp.child(ptr, k)
                if k in DEPENDENCY_KEYS and isinstance(v, str) and v.strip():
                    source = Path(v) if Path(v).is_absolute() else (base_dir / v)
                    source = Path(os.path.normpath(source))
                    try:
                        rel = os.path.relpath(source, dest)
                    except ValueError:
                        raise StudyError(
                            f"{p}: não há caminho relativo entre {source} e {dest} (volumes diferentes); "
                            "copie a dependência para o volume do estudo.") from None
                    rel = rel.replace("\\", "/")
                    node[k] = rel
                    deps.append({"pointer": p, "source": str(source), "reference": rel})
                    if not source.exists():
                        msg = f"{p}: dependência inexistente: {source}"
                        if msg not in warnings:  # the same for every case: reported once per study
                            warnings.append(msg)
                else:
                    visit(v, p)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                visit(v, jp.child(ptr, i))

    visit(doc, "")
    return deps


def generate(config: StudyConfig, base: Any, base_text: str, base_path: Path, schema=None,
             cancel: threading.Event | None = None,
             progress: Callable[[int, int, str], None] | None = None) -> GenerationResult:
    """Generate the study incrementally. Cancel keeps generated files; a failure stops publishing."""
    base_path = Path(base_path)
    frozen = copy.deepcopy(base)  # frozen before any asynchronous step
    config = copy.deepcopy(config)
    sp = plan(config, frozen, base_path.name)
    dest = output_directory(base_path, config.directory)
    if os.path.normcase(os.path.abspath(dest)) == os.path.normcase(os.path.abspath(base_path.parent)):
        raise StudyError("O diretório do estudo não pode ser a pasta do caso base.")
    save_config(config, base_path)
    dest.mkdir(parents=True, exist_ok=True)
    manifest_path = dest / MANIFEST
    base_issues = set()
    if schema is not None:
        base_issues = {key for key, _p, _m in schema.violations(frozen)}
    manifest: dict[str, Any] = {
        "version": 1,
        "base": str(base_path),
        "baseHash": hashlib.sha256(base_text.encode("utf-8")).hexdigest(),
        "mode": config.mode,
        "nameTemplate": effective_template(config.nameTemplate),
        "columns": [{"path": c.path, "pointers": t, "values": c.values, "relation": c.relation,
                     **({"match": {"key": c.match.key, "value": c.match.value}} if c.match else {})}
                    for c, t in zip(config.columns, sp.targets)],
        "total": str(sp.total),
        "files": [],
        "warnings": [],
        "dependencies": [],
        "partial": True,
        "cancelled": False,
        "state": "running",
        "error": None,
        "startedAt": _dt.datetime.now(_dt.UTC).isoformat(timespec="seconds"),
    }

    def write_manifest() -> None:
        tmp = manifest_path.with_name(f".{MANIFEST}.tmp")
        tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, manifest_path)

    write_manifest()
    reg = NameRegistry()
    warnings: list[str] = manifest["warnings"]
    state, error = "completed", None
    try:
        for case in sp.iterate():
            if cancel is not None and cancel.is_set():
                state = "cancelled"
                break
            doc = apply_case(frozen, sp.targets, config, case.indices)
            if schema is not None:
                fresh = [(p, m) for key, p, m in schema.violations(doc) if key not in base_issues]
                if fresh:
                    raise StudyError(f"{case.name}: nova violação do schema em {fresh[0][0] or '/'}: {fresh[0][1]}")
            deps = _rebase_dependencies(doc, base_path.parent, dest, warnings)
            if case.ordinal == 0:
                manifest["dependencies"] = deps
            reg.add(case.name, case.ordinal)
            target = dest / case.name
            try:
                with open(target, "x", encoding="utf-8", newline="\n") as fh:
                    json.dump(doc, fh, ensure_ascii=False, indent=2, allow_nan=False)
                    fh.write("\n")
            except FileExistsError:
                raise StudyError(f"O arquivo já existe e não será sobrescrito: {target}") from None
            manifest["files"].append(case.name)
            if progress:
                progress(case.ordinal + 1, sp.total, case.name)
            if (case.ordinal + 1) % 50 == 0:
                write_manifest()
    except (StudyError, OSError, ValueError) as e:
        state, error = "failed", str(e)
    manifest.update(state=state, error=error, cancelled=state == "cancelled", partial=state != "completed",
                    finishedAt=_dt.datetime.now(_dt.UTC).isoformat(timespec="seconds"))
    write_manifest()
    return GenerationResult(state, list(manifest["files"]), dest, manifest_path, error, list(warnings))
