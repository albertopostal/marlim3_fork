"""Small helpers over the Portuguese branch model (``.mr3``)."""

from __future__ import annotations

import math
from typing import Any


def is_obj(v: Any) -> bool:
    return isinstance(v, dict)


def finite(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def safe_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and abs(v) <= 2**53 - 1


def is_active(obj: Any) -> bool:
    """A missing ``ativo`` means active (for visualization)."""
    return not isinstance(obj, dict) or obj.get("ativo") is not False


def config(doc: Any) -> dict:
    cfg = doc.get("configuracaoInicial") if isinstance(doc, dict) else None
    return cfg if isinstance(cfg, dict) else {}


def is_injector(doc: Any) -> bool:
    return isinstance(doc, dict) and doc.get("sistema") == "INJETOR"


def service_enabled(doc: Any) -> bool:
    return config(doc).get("linhaGas") is True
