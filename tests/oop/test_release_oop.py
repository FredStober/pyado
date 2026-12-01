"""Tests for the OOP wrappers of classic releases."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from datetime import UTC, datetime
from typing import Any
from unittest.mock import MagicMock, patch

from pyado.raw import (
    ReleaseDefinitionExpands,
    ReleaseEnvironmentStatus,
    ReleaseEnvironmentUpdate,
    ReleaseExpands,
    ReleaseQueryOrder,
    ReleaseStartRequest,
    ReleaseStatus,
)
from tests.oop.conftest import _make_project

SENTINEL: Any = object()  # shared sentinel


def _iter(*items: Any) -> MagicMock:
    return MagicMock(side_effect=lambda *_a, **_k: iter(items))


class TestReleases:
    @staticmethod
    def test_list_releases_passes_filters() -> None:
        proj = _make_project()
        with patch(
            "pyado.oop.pipelines.project_pipelines.raw.iter_releases", _iter(SENTINEL)
        ) as mock_iter:
            result = proj.pipelines.list_releases(
                definition_id=2, status=ReleaseStatus.ACTIVE, top=5
            )
        assert result == [SENTINEL]
        assert mock_iter.call_args.kwargs == {
            "definition_id": 2,
            "status": ReleaseStatus.ACTIVE,
            "top": 5,
            "expand": None,
            "created_by": None,
            "min_created_time": None,
            "max_created_time": None,
            "query_order": None,
            "search_text": None,
            "source_branch": None,
        }

    @staticmethod
    def test_list_releases_extended_filters() -> None:
        proj = _make_project()
        start = datetime(2026, 1, 1, tzinfo=UTC)
        with patch(
            "pyado.oop.pipelines.project_pipelines.raw.iter_releases", _iter(SENTINEL)
        ) as mock_iter:
            proj.pipelines.list_releases(
                expand=ReleaseExpands.ENVIRONMENTS,
                created_by="me",
                min_created_time=start,
                query_order=ReleaseQueryOrder.ASCENDING,
                search_text="r",
                source_branch="b",
            )
        kwargs = mock_iter.call_args.kwargs
        assert kwargs["expand"] == ReleaseExpands.ENVIRONMENTS
        assert kwargs["min_created_time"] == start
        assert kwargs["query_order"] == ReleaseQueryOrder.ASCENDING

    @staticmethod
    def test_delete_release_and_definition() -> None:
        proj = _make_project()
        with (
            patch(
                "pyado.oop.pipelines.project_pipelines.raw.delete_release"
            ) as mock_rel,
            patch(
                "pyado.oop.pipelines.project_pipelines.raw.delete_release_definition"
            ) as mock_def,
        ):
            proj.pipelines.delete_release(4)
            proj.pipelines.delete_release_definition(5)
        mock_rel.assert_called_once_with(proj.api_call, 4)
        mock_def.assert_called_once_with(proj.api_call, 5)

    @staticmethod
    def test_get_create_and_update() -> None:
        proj = _make_project()
        start = ReleaseStartRequest(definition_id=1)
        update = ReleaseEnvironmentUpdate(status=ReleaseEnvironmentStatus.IN_PROGRESS)
        with (
            patch(
                "pyado.oop.pipelines.project_pipelines.raw.get_release",
                return_value=SENTINEL,
            ) as mock_get,
            patch(
                "pyado.oop.pipelines.project_pipelines.raw.post_release",
                return_value=SENTINEL,
            ) as mock_post,
            patch(
                "pyado.oop.pipelines.project_pipelines.raw.patch_release_environment",
                return_value=SENTINEL,
            ) as mock_patch,
        ):
            assert proj.pipelines.get_release(1) == SENTINEL
            assert proj.pipelines.create_release(start) == SENTINEL
            assert proj.pipelines.update_release_environment(1, 2, update) == SENTINEL
        mock_get.assert_called_once_with(proj.api_call, 1, expand=None)
        mock_post.assert_called_once_with(proj.api_call, start)
        mock_patch.assert_called_once_with(proj.api_call, 1, 2, update)

    @staticmethod
    def test_release_definitions() -> None:
        proj = _make_project()
        with patch(
            "pyado.oop.pipelines.project_pipelines.raw.iter_release_definitions",
            _iter(SENTINEL),
        ) as mock_iter:
            assert proj.pipelines.list_release_definitions(search_text="x", top=3) == [
                SENTINEL
            ]
        assert mock_iter.call_args.kwargs == {
            "search_text": "x",
            "top": 3,
            "expand": None,
            "query_order": None,
            "path": None,
            "exact_name_match": False,
        }

    @staticmethod
    def test_release_definitions_expand() -> None:
        proj = _make_project()
        with patch(
            "pyado.oop.pipelines.project_pipelines.raw.iter_release_definitions",
            _iter(SENTINEL),
        ) as mock_iter:
            proj.pipelines.list_release_definitions(
                expand=ReleaseDefinitionExpands.ARTIFACTS,
                path="\\f",
                exact_name_match=True,
            )
        assert (
            mock_iter.call_args.kwargs["expand"] == ReleaseDefinitionExpands.ARTIFACTS
        )
        assert mock_iter.call_args.kwargs["exact_name_match"] is True
