"""Policy test: the REST api-versions the library sends.

``7.2`` is preview-only (``7.2-preview.N``): a preview can change without notice
and Azure DevOps Server 2022.1 (7.1) rejects it, so a 7.2 version must be a
deliberate edit.  Add the endpoint to ``_PREVIEW_7_2_ALLOWED`` when it is the only
home of a feature (measured to answer 200).
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import pathlib
import re

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[2] / "src" / "pyado"
_VERSION_LITERAL = re.compile(
    r"""(?:version\s*=\s*|_VERSION\s*=\s*|_API_VERSION\s*=\s*)["'](\d+\.\d+[^"']*)["']"""
)
#: 7.2 and later are preview-only; everything older is a deliberate choice of
#: the (often older, preview-only) endpoint and is fine.
_NEWER_THAN_7_1 = re.compile(r"^(7\.[2-9]|[89]\.|\d{2,}\.)")
#: file (relative to ``pyado``) -> versions it may use although they are newer.
_PREVIEW_7_2_ALLOWED = {
    "raw/pipelines/build.py": {"7.2-preview.1"},  # stage timeline
    "raw/test/test_results.py": {"7.2-preview.1"},  # code coverage write
    "raw/pipelines/agent.py": {"7.2-preview.1"},  # pool permissions (measured)
    "raw/boards/work_item.py": {"7.2-preview.4"},  # attachment delete
    # check suite update: from the REST reference only, never called live
    "raw/pipelines/environment.py": {"7.2-preview.1"},
}


def _literals() -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for path in sorted(_SRC.rglob("*.py")):
        relative = path.relative_to(_SRC).as_posix()
        found.extend(
            (relative, match.group(1))
            for match in _VERSION_LITERAL.finditer(path.read_text(encoding="utf-8"))
        )
    return found


@pytest.mark.parametrize(("file", "version"), sorted(set(_literals())))
def test_no_version_newer_than_7_1_unless_allow_listed(file: str, version: str) -> None:
    """A version newer than 7.1 must be listed in ``_PREVIEW_7_2_ALLOWED``."""
    assert not _NEWER_THAN_7_1.match(version) or version in _PREVIEW_7_2_ALLOWED.get(
        file, set()
    )


def test_the_scan_finds_the_versions() -> None:
    """The regular expression still matches the way versions are written."""
    assert len(_literals()) > 100
