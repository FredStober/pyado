"""Integration tests for classic releases."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import pytest

from pyado import raw
from pyado.exceptions import AzureDevOpsNotFoundError
from tests.integration.raw._support import _read_or_skip, _take, console


def test_releases_read(project_api_call: raw.ApiCall) -> None:
    """List release definitions and releases."""
    console.print("\n=== RELEASES (read) ===")
    definitions = _read_or_skip(
        lambda: raw.list_release_definitions(project_api_call, top=5)
    )
    releases = _take(raw.iter_releases(project_api_call, top=5), 5)
    if releases:
        assert raw.get_release(project_api_call, releases[0].id).id == releases[0].id
    assert definitions == list(raw.iter_release_definitions(project_api_call, top=5))
    assert releases == raw.list_releases(project_api_call, top=5)


_MISSING_ID = 99999999


def test_releases_write_unknown_ids(project_api_call: raw.ApiCall) -> None:
    """Call the release write endpoints with unknown IDs; each answers 404.

    The project has no release definitions, so a real release cannot be
    created; the server must still resolve and reject the request.
    """
    console.print("\n=== RELEASES (write, unknown ids) ===")
    with pytest.raises(AzureDevOpsNotFoundError):
        raw.post_release(
            project_api_call, raw.ReleaseStartRequest(definition_id=_MISSING_ID)
        )
    with pytest.raises(AzureDevOpsNotFoundError):
        raw.patch_release_environment(
            project_api_call,
            _MISSING_ID,
            _MISSING_ID,
            raw.ReleaseEnvironmentUpdate(
                status=raw.ReleaseEnvironmentStatus.IN_PROGRESS
            ),
        )
    with pytest.raises(AzureDevOpsNotFoundError):
        raw.delete_release(project_api_call, _MISSING_ID)
    with pytest.raises(AzureDevOpsNotFoundError):
        raw.delete_release_definition(project_api_call, _MISSING_ID)
