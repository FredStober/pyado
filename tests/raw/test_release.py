"""Tests for pyado.raw.pipelines.release — raw layer."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import json
from datetime import UTC, datetime
from unittest.mock import patch

import pytest
import requests

from pyado.raw import (
    ApiCall,
    ReleaseArtifactMetadata,
    ReleaseDefinitionExpands,
    ReleaseDefinitionQueryOrder,
    ReleaseEnvironmentStatus,
    ReleaseEnvironmentUpdate,
    ReleaseExpands,
    ReleaseQueryOrder,
    ReleaseStartRequest,
    ReleaseStatus,
    delete_release,
    delete_release_definition,
    get_release,
    list_release_definitions,
    list_releases,
    patch_release_environment,
    post_release,
)
from tests.conftest import _make_mock_response

_RELEASE = {
    "id": 7,
    "name": "Release-7",
    "status": "active",
    "releaseDefinition": {"id": 2, "name": "Def"},
    "environments": [{"id": 11, "releaseId": 7, "name": "PROD", "status": "queued"}],
    "unknown": True,
}


def _resp(payload: object, headers: dict[str, str] | None = None) -> object:
    resp = _make_mock_response(payload)
    resp.headers = headers or {}
    return resp


class TestReleases:
    @staticmethod
    def test_list_uses_vsrm_host_and_filters(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session, "request", return_value=_resp({"value": [_RELEASE]})
        ) as req:
            releases = list_releases(
                api_call, definition_id=2, status=ReleaseStatus.ACTIVE, top=10
            )
        assert releases[0].environments[0].name == "PROD"
        kwargs = req.call_args.kwargs
        assert kwargs["url"] == "https://vsrm.dev.azure.com/org/release/releases"
        assert kwargs["params"]["definitionId"] == 2
        assert kwargs["params"]["statusFilter"] == "active"
        assert kwargs["params"]["$top"] == 10

    @staticmethod
    def test_list_follows_continuation(api_call: ApiCall) -> None:
        pages = [
            _resp({"value": [_RELEASE]}, {"x-ms-continuationtoken": "5"}),
            _resp({"value": [{**_RELEASE, "id": 5}]}),
        ]
        with patch.object(requests.Session, "request", side_effect=pages) as req:
            releases = list_releases(api_call)
        assert [r.id for r in releases] == [7, 5]
        assert req.call_args.kwargs["params"]["continuationToken"] == "5"

    @staticmethod
    def test_get_release(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session, "request", return_value=_resp(_RELEASE)
        ) as req:
            assert get_release(api_call, 7).id == 7
        assert req.call_args.kwargs["url"].endswith("/release/releases/7")

    @staticmethod
    def test_post_release_payload(api_call: ApiCall) -> None:
        request = ReleaseStartRequest(
            definition_id=2,
            description="d",
            artifacts=[
                ReleaseArtifactMetadata(alias="drop", instance_reference={"id": "1"})
            ],
        )
        with patch.object(
            requests.Session, "request", return_value=_resp(_RELEASE)
        ) as req:
            assert post_release(api_call, request).name == "Release-7"
        assert req.call_args.args[0] == "POST"
        body = req.call_args.kwargs["json"]
        assert body["definitionId"] == 2
        assert body["artifacts"][0]["instanceReference"] == {"id": "1"}
        assert "variables" not in body

    @staticmethod
    def test_patch_environment(api_call: ApiCall) -> None:
        request = ReleaseEnvironmentUpdate(
            status=ReleaseEnvironmentStatus.IN_PROGRESS,
            scheduled_deployment_time=datetime(2024, 1, 1, tzinfo=UTC),
        )
        with patch.object(
            requests.Session,
            "request",
            return_value=_resp({"id": 11, "releaseId": 7, "name": "PROD"}),
        ) as req:
            env = patch_release_environment(api_call, 7, 11, request)
        assert env.id == 11
        assert req.call_args.args[0] == "PATCH"
        assert req.call_args.kwargs["url"].endswith("/releases/7/environments/11")
        body = json.loads(json.dumps(req.call_args.kwargs["json"]))
        assert body["status"] == "inProgress"
        assert "scheduledDeploymentTime" in body

    @staticmethod
    def test_list_definitions(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session,
            "request",
            return_value=_resp({"value": [{"id": 2, "name": "Def"}]}),
        ) as req:
            defs = list_release_definitions(api_call, search_text="De", top=5)
        assert defs[0].name == "Def"
        assert req.call_args.kwargs["params"]["searchText"] == "De"
        assert req.call_args.kwargs["url"].endswith("/release/definitions")

    @staticmethod
    def test_list_definitions_no_filters(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session, "request", return_value=_resp({"value": []})
        ) as req:
            assert list_release_definitions(api_call) == []
        assert "searchText" not in req.call_args.kwargs["params"]
        assert "$top" not in req.call_args.kwargs["params"]


_LIVE_IDENTITY = {
    "displayName": "Fred Stober",
    "id": "904cf2a3-862a-694e-b9c4-3c56754c42c9",
    "uniqueName": "user@example.com",
    "descriptor": "aad.xyz",
}
# Shape captured from the live API (release of a one-stage definition).
_LIVE_RELEASE = {
    "id": 1,
    "name": "Release-1",
    "status": "active",
    "createdOn": "2026-11-27T16:26:54.133Z",
    "modifiedOn": "2026-11-27T16:26:54.133Z",
    "createdBy": _LIVE_IDENTITY,
    "modifiedBy": _LIVE_IDENTITY,
    "createdFor": _LIVE_IDENTITY,
    "environments": [
        {
            "id": 1,
            "releaseId": 1,
            "name": "Stage 1",
            "status": "succeeded",
            "variableGroups": [],
            "rank": 1,
            "definitionEnvironmentId": 1,
            "createdOn": "2026-11-27T16:26:54.45Z",
            "modifiedOn": "2026-11-27T16:26:55.167Z",
            "owner": _LIVE_IDENTITY,
            "triggerReason": "Manual",
            "timeToDeploy": 0.008116666666666666,
        }
    ],
    "variables": {},
    "artifacts": [],
    "releaseDefinition": {"id": 1, "name": "verify-rd", "path": "\\"},
    "releaseDefinitionRevision": 1,
    "releaseNameFormat": "Release-$(rev:r)",
    "description": "verify-release",
    "reason": "manual",
    "keepForever": False,
    "tags": [],
}
_LIVE_DEFINITION = {
    "source": "restApi",
    "revision": 1,
    "description": None,
    "createdBy": _LIVE_IDENTITY,
    "createdOn": "2026-11-27T16:25:00.883Z",
    "modifiedBy": _LIVE_IDENTITY,
    "modifiedOn": "2026-11-27T16:25:00.883Z",
    "isDeleted": False,
    "isDisabled": False,
    "releaseNameFormat": "",
    "id": 1,
    "name": "verify-rd",
    "path": "\\",
}


class TestLiveShapes:
    @staticmethod
    def test_release_live_shape(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session, "request", return_value=_resp(_LIVE_RELEASE)
        ):
            release = get_release(api_call, 1)
        assert release.created_for is not None
        assert release.release_definition_revision == 1
        assert release.environments[0].time_to_deploy == pytest.approx(0.0081, 1e-2)
        assert release.environments[0].trigger_reason == "Manual"

    @staticmethod
    def test_definition_live_shape(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session,
            "request",
            return_value=_resp({"count": 1, "value": [_LIVE_DEFINITION]}),
        ):
            definition = list_release_definitions(api_call)[0]
        assert definition.source == "restApi"
        assert definition.is_deleted is False
        assert definition.path == "\\"


class TestFilters:
    @staticmethod
    def test_release_filters(api_call: ApiCall) -> None:
        start = datetime(2026, 1, 1, tzinfo=UTC)
        end = datetime(2026, 2, 1, tzinfo=UTC)
        with patch.object(
            requests.Session, "request", return_value=_resp({"value": []})
        ) as req:
            list_releases(
                api_call,
                expand=ReleaseExpands.ENVIRONMENTS,
                created_by="me",
                min_created_time=start,
                max_created_time=end,
                query_order=ReleaseQueryOrder.ASCENDING,
                search_text="rel",
                source_branch="refs/heads/main",
            )
        params = req.call_args.kwargs["params"]
        assert params["$expand"] == "environments"
        assert params["createdBy"] == "me"
        assert params["minCreatedTime"] == start.isoformat()
        assert params["maxCreatedTime"] == end.isoformat()
        assert params["queryOrder"] == "ascending"
        assert params["searchText"] == "rel"
        assert params["sourceBranchFilter"] == "refs/heads/main"

    @staticmethod
    def test_get_release_expand(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session, "request", return_value=_resp(_RELEASE)
        ) as req:
            get_release(api_call, 7, expand=ReleaseExpands.APPROVALS)
        assert req.call_args.kwargs["params"]["$expand"] == "approvals"

    @staticmethod
    def test_definition_filters(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session, "request", return_value=_resp({"value": []})
        ) as req:
            list_release_definitions(
                api_call,
                expand=ReleaseDefinitionExpands.LAST_RELEASE,
                query_order=ReleaseDefinitionQueryOrder.NAME_ASCENDING,
                path="\\folder",
                exact_name_match=True,
            )
        params = req.call_args.kwargs["params"]
        assert params["$expand"] == "lastRelease"
        assert params["queryOrder"] == "nameAscending"
        assert params["path"] == "\\folder"
        assert params["isExactNameMatch"] is True


class TestDelete:
    @staticmethod
    def test_delete_release_and_definition(api_call: ApiCall) -> None:
        with patch.object(requests.Session, "request", return_value=_resp({})) as req:
            delete_release(api_call, 7)
            assert req.call_args.args[0] == "DELETE"
            assert req.call_args.kwargs["url"].endswith("/release/releases/7")
            delete_release_definition(api_call, 2)
            assert req.call_args.kwargs["url"].endswith("/release/definitions/2")
