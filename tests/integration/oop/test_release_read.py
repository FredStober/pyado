"""Integration tests: read-only OOP calls for classic releases."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from pyado.oop import Project
from pyado.raw import ReleaseExpands, ReleaseQueryOrder
from tests.integration.raw._support import _read_or_skip


def test_oop_releases_read(proj: Project) -> None:
    """List release definitions and releases with filters."""
    definitions = _read_or_skip(lambda: proj.pipelines.list_release_definitions(top=5))
    assert isinstance(definitions, list)
    releases = _read_or_skip(
        lambda: proj.pipelines.list_releases(
            top=5,
            expand=ReleaseExpands.ENVIRONMENTS,
            query_order=ReleaseQueryOrder.DESCENDING,
        )
    )
    for release in releases[:1]:
        assert proj.pipelines.get_release(release.id).id == release.id
