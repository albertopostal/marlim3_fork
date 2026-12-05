"""Optional update check against the project's GitHub releases (off by default, plan §3.11).

One HTTPS GET of the latest release, made only when the user turned the check on; nothing is
downloaded or installed, and nothing is sent but the request itself.
"""

from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass

RELEASES_API = "https://api.github.com/repos/petrobras/marlim3/releases/latest"
TIMEOUT_SECONDS = 10


@dataclass(frozen=True)
class Release:
    version: str
    url: str


def parse_version(text: str) -> tuple[int, ...] | None:
    """``"v3.10.3"`` → ``(3, 10, 3)``; None when it does not start with a dotted number."""
    m = re.match(r"^\s*v?(\d+(?:\.\d+)*)", text or "")
    return tuple(int(p) for p in m[1].split(".")) if m else None


def is_newer(candidate: str, current: str) -> bool:
    """True when ``candidate`` is a later version than ``current`` (unreadable versions never are)."""
    a, b = parse_version(candidate), parse_version(current)
    if a is None or b is None:
        return False
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)) > b + (0,) * (width - len(b))


def release_from_json(data: object) -> Release | None:
    """The release described by GitHub's ``releases/latest`` answer, or None."""
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        return None
    tag, url = data.get("tag_name"), data.get("html_url")
    if not isinstance(tag, str) or parse_version(tag) is None:
        return None
    return Release(tag.lstrip("v"), url if isinstance(url, str) else "")


def latest_release(api_url: str = RELEASES_API, timeout: float = TIMEOUT_SECONDS) -> Release | None:
    """The latest published release (raises ``OSError`` or ``ValueError`` when it cannot be read)."""
    request = urllib.request.Request(api_url, headers={"Accept": "application/vnd.github+json",
                                                       "User-Agent": "marlim3-ui-update-check"})
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed https URL
        return release_from_json(json.loads(response.read().decode("utf-8")))
