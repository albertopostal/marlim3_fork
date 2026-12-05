"""Single version source and the one-time migration of an earlier application name (plan §3.11)."""

import os
import re
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings  # noqa: E402

from marlim3_ui import __version__  # noqa: E402
from marlim3_ui.app import identity  # noqa: E402

REPO = Path(__file__).resolve().parents[2]


def _ini(path: Path) -> QSettings:
    return QSettings(str(path), QSettings.Format.IniFormat)


def test_version_comes_from_the_repository_version_file():
    text = (REPO / "_version.py").read_text(encoding="utf-8")
    assert __version__ == re.search(r"__version__\s*=\s*['\"]([^'\"]+)", text)[1]


def test_settings_and_folders_of_the_old_name_are_copied_once(tmp_path):
    org = tmp_path / "Marlim3"
    old_config, old_data = org / "cfg" / "Marlim3 UI", org / "data" / "Marlim3 UI"
    for d in (old_config, old_data):
        d.mkdir(parents=True)
    (old_config / "settings.json").write_text('{"engines": []}', encoding="utf-8")
    (old_data / "recent.json").write_text("[]", encoding="utf-8")
    old = _ini(tmp_path / "old.ini")
    old.setValue("ui/theme", "dark")
    old.setValue("meta/version", 1)
    old.sync()
    new = _ini(tmp_path / "new.ini")
    folders = [org / "cfg" / "Marlim 3", org / "data" / "Marlim 3"]

    assert identity.migrate(new, folders, previous=(old,)) == "Marlim3 UI"
    assert new.value("ui/theme") == "dark" and int(new.value("meta/version")) == 1
    assert new.value(identity.MIGRATED_KEY) == "Marlim3 UI"
    assert (folders[0] / "settings.json").read_text(encoding="utf-8") == '{"engines": []}'
    assert (folders[1] / "recent.json").is_file()
    assert (old_config / "settings.json").is_file()  # the old copy stays, for an older version

    old.setValue("ui/theme", "light")
    assert identity.migrate(new, folders, previous=(old,)) is None  # once only
    assert new.value("ui/theme") == "dark"


def test_nothing_to_migrate_on_a_fresh_install(tmp_path):
    new = _ini(tmp_path / "new.ini")
    empty = _ini(tmp_path / "old.ini")
    assert identity.migrate(new, [tmp_path / "Marlim3" / "Marlim 3"], previous=(empty,)) is None
    assert new.allKeys() == []


def test_update_check_compares_versions_and_reads_github_answers():
    from marlim3_ui.app import preferences as pref
    from marlim3_ui.core import updates

    assert pref.UPDATE_CHECK.default is False  # off unless the user turns it on
    assert updates.is_newer("v3.11.0", "3.10.3") and updates.is_newer("3.10.3.1", "3.10.3")
    assert not updates.is_newer("3.10.3", "3.10.3") and not updates.is_newer("3.9", "3.10.3")
    assert not updates.is_newer("nightly", "3.10.3")
    answer = {"tag_name": "v3.11.0", "html_url": "https://example.invalid/r", "draft": False, "prerelease": False}
    assert updates.release_from_json(answer) == updates.Release("3.11.0", "https://example.invalid/r")
    assert updates.release_from_json({**answer, "prerelease": True}) is None
    assert updates.release_from_json({"message": "Not Found"}) is None
