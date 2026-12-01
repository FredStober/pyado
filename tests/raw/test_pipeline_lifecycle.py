"""Tests for the pipeline lifecycle raw functions (definitions, leases, stages)."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from unittest.mock import patch

import pytest
import requests

from pyado.exceptions import AzureDevOpsBadRequestError
from pyado.raw import (
    ApiCall,
    BuildDefinitionCreateRequest,
    BuildDefinitionProcess,
    BuildDefinitionQueue,
    BuildDefinitionRepository,
    BuildRetentionLease,
    BuildStageState,
    PipelineRunRequest,
    delete_build,
    delete_build_definition,
    delete_build_leases,
    get_build_api_call,
    get_build_definition,
    iter_build_leases,
    list_build_leases,
    make_run_resources,
    patch_build_stage,
    post_build_definition,
    post_pipeline_preview,
)
from tests.conftest import _make_mock_response

DEFINITION = {
    "id": 9,
    "name": "demo",
    "path": "\\",
    "queueStatus": "enabled",
    "revision": 1,
}


def _error_response(status: int) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response._content = b'{"message": "gone"}'
    return response


class TestBuildDefinition:
    @staticmethod
    def test_get(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session, "request", return_value=_make_mock_response(DEFINITION)
        ) as mock_req:
            result = get_build_definition(api_call, 9)
        assert result.id == 9
        assert mock_req.call_args.args[0] == "GET"
        assert mock_req.call_args.kwargs["url"].endswith("build/definitions/9")

    @staticmethod
    def test_post_sends_yaml_definition(api_call: ApiCall) -> None:
        request = BuildDefinitionCreateRequest(
            name="demo",
            queue=BuildDefinitionQueue(id=3),
            process=BuildDefinitionProcess(yaml_filename="ci.yml"),
            repository=BuildDefinitionRepository(
                id="r1",
                name="repo",
                default_branch="refs/heads/main",
                properties={"reportBuildStatus": "true"},
            ),
        )
        with patch.object(
            requests.Session, "request", return_value=_make_mock_response(DEFINITION)
        ) as mock_req:
            result = post_build_definition(api_call, request)
        assert result.name == "demo"
        body = mock_req.call_args.kwargs["json"]
        assert body["process"] == {"type": 2, "yamlFilename": "ci.yml"}
        assert body["queue"] == {"id": 3}
        assert body["type"] == "build"
        assert body["triggers"] == []
        assert body["repository"]["defaultBranch"] == "refs/heads/main"
        assert body["repository"]["type"] == "TfsGit"

    @staticmethod
    def test_delete_returns_true(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session, "request", return_value=_make_mock_response()
        ) as mock_req:
            assert delete_build_definition(api_call, 9) is True
        assert mock_req.call_args.args[0] == "DELETE"

    @staticmethod
    def test_delete_treats_404_as_gone(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session, "request", return_value=_error_response(404)
        ):
            assert delete_build_definition(api_call, 9) is False

    @staticmethod
    def test_delete_propagates_other_errors(api_call: ApiCall) -> None:
        with (
            patch.object(
                requests.Session, "request", return_value=_error_response(400)
            ),
            pytest.raises(AzureDevOpsBadRequestError),
        ):
            delete_build_definition(api_call, 9)


class TestLeases:
    @staticmethod
    def test_iter_and_list(api_call: ApiCall) -> None:
        data = {
            "value": [
                {"leaseId": 1, "ownerId": "Pipeline:9"},
                {"leaseId": 2, "ownerId": "Branch:r:refs/heads/b", "runId": 5},
            ]
        }
        build_call = get_build_api_call(api_call, 5)
        with patch.object(
            requests.Session, "request", return_value=_make_mock_response(data)
        ) as mock_req:
            leases = list_build_leases(build_call)
            assert mock_req.call_args.kwargs["url"].endswith("builds/5/leases")
            first = next(iter_build_leases(build_call))
        assert [lease.lease_id for lease in leases] == [1, 2]
        assert isinstance(first, BuildRetentionLease)
        assert leases[1].run_id == 5

    @staticmethod
    def test_delete_joins_ids(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session, "request", return_value=_make_mock_response()
        ) as mock_req:
            delete_build_leases(api_call, [1, 2])
        assert mock_req.call_args.kwargs["params"]["ids"] == "1,2"
        assert mock_req.call_args.kwargs["url"].endswith("build/retention/leases")

    @staticmethod
    def test_delete_without_ids_sends_nothing(api_call: ApiCall) -> None:
        with patch.object(requests.Session, "request") as mock_req:
            delete_build_leases(api_call, [])
        mock_req.assert_not_called()


class TestDeleteBuild:
    @staticmethod
    def test_sends_delete_to_build_url(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session, "request", return_value=_make_mock_response()
        ) as mock_req:
            delete_build(get_build_api_call(api_call, 5))
        assert mock_req.call_args.args[0] == "DELETE"
        assert mock_req.call_args.kwargs["url"].endswith("build/builds/5")


class TestPatchBuildStage:
    @staticmethod
    def test_retry_sends_force_flag(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session, "request", return_value=_make_mock_response()
        ) as mock_req:
            patch_build_stage(
                get_build_api_call(api_call, 5),
                "deploy",
                BuildStageState.RETRY,
                force_retry_all_jobs=True,
            )
        assert mock_req.call_args.args[0] == "PATCH"
        assert mock_req.call_args.kwargs["url"].endswith("builds/5/stages/deploy")
        assert mock_req.call_args.kwargs["json"] == {
            "state": "retry",
            "forceRetryAllJobs": True,
        }

    @staticmethod
    def test_cancel_omits_force_flag(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session, "request", return_value=_make_mock_response()
        ) as mock_req:
            patch_build_stage(
                get_build_api_call(api_call, 5), "deploy", BuildStageState.CANCEL
            )
        assert mock_req.call_args.kwargs["json"] == {"state": "cancel"}


class TestPreview:
    @staticmethod
    def test_make_run_resources_normalises_branch() -> None:
        assert make_run_resources("main").model_dump(by_alias=True)["repositories"] == {
            "self": {"refName": "refs/heads/main"}
        }
        full = make_run_resources("refs/tags/v1")
        assert full.repositories is not None
        assert full.repositories.self is not None
        assert full.repositories.self.ref_name == "refs/tags/v1"

    @staticmethod
    def test_preview_sets_flag_and_returns_yaml(api_call: ApiCall) -> None:
        request = PipelineRunRequest(resources=make_run_resources("dev"))
        with patch.object(
            requests.Session,
            "request",
            return_value=_make_mock_response({"finalYaml": "steps: []"}),
        ) as mock_req:
            result = post_pipeline_preview(api_call, 4, request)
        assert result.final_yaml == "steps: []"
        body = mock_req.call_args.kwargs["json"]
        assert body["previewRun"] is True
        assert body["resources"] == {
            "repositories": {"self": {"refName": "refs/heads/dev"}}
        }
        assert request.preview_run is None

    @staticmethod
    def test_preview_without_request(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session,
            "request",
            return_value=_make_mock_response({"finalYaml": "x"}),
        ) as mock_req:
            post_pipeline_preview(api_call, 4)
        assert mock_req.call_args.kwargs["json"] == {"previewRun": True}
