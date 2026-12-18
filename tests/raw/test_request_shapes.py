"""Unit tests that pin the URL, query and body of write calls.

A test that only checks the parsed canned response cannot see a wrong path or
a wrongly shaped body; these tests look at what is handed to ``requests``.
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from typing import Any
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
import requests

from pyado.exceptions import AzureDevOpsRefUpdateError
from pyado.raw import (
    ApiCall,
    BuildQueueRequest,
    GitPushChange,
    GitPushChangeItem,
    GitPushCommit,
    GitPushNewContent,
    GitPushRefUpdate,
    GitPushRequest,
    GitRefUpdate,
    JobFeedPayload,
    JsonPatchAdd,
    JsonPatchRemove,
    PipelineApprovalStatus,
    PipelineApprovalUpdateRequest,
    PullRequestReviewerRequest,
    PullRequestReviewerVoteRequest,
    PullRequestVote,
    VersionDescriptorType,
    WorkItemBatchRequest,
    get_job_api_call,
    get_pull_request_api_call,
    get_repository_api_call,
    get_repository_item_bytes,
    get_work_item_api_call,
    patch_approvals,
    patch_work_item,
    post_build,
    post_job_feed,
    post_push,
    post_repository_refs,
    post_work_item,
    post_work_items_batch,
    put_pull_request_reviewer,
    put_pull_request_reviewer_vote,
)
from tests.conftest import _make_mock_response
from tests.raw.test_build import make_build_details_dict

_SHA_A = "a" * 40
_SHA_B = "b" * 40
_ZERO = "0" * 40


def _url(mock_req: MagicMock) -> str:
    """Return the URL of the last request.

    Returns:
        The URL as a string.
    """
    return str(mock_req.call_args.kwargs["url"])


def _params(mock_req: MagicMock) -> dict[str, Any]:
    """Return the query parameters of the last request.

    Returns:
        The query parameters (empty when there are none).
    """
    return dict(mock_req.call_args.kwargs.get("params") or {})


class TestWorkItemWrites:
    """post_work_item, patch_work_item and post_work_items_batch."""

    @staticmethod
    def test_post_work_item_url_and_body(api_call: ApiCall) -> None:
        """The type goes into the path as ``$Type``; the body is a patch list."""
        response = _make_mock_response({"id": 5, "fields": {}})
        with patch.object(
            requests.Session, "request", return_value=response
        ) as mock_req:
            post_work_item(
                api_call,
                "Bug",
                [JsonPatchAdd(path="/fields/System.Title", value="t")],
            )
        assert mock_req.call_args.args[0] == "POST"
        assert _url(mock_req).endswith("/wit/workitems/%24Bug")
        assert _params(mock_req)["api-version"] == "7.1"
        assert mock_req.call_args.kwargs["json"] == [
            {"op": "add", "path": "/fields/System.Title", "value": "t"}
        ]

    @staticmethod
    def test_patch_work_item_url_and_body(api_call: ApiCall) -> None:
        """The patch goes to the work item URL as a patch list."""
        response = _make_mock_response({"id": 5, "fields": {}})
        with patch.object(
            requests.Session, "request", return_value=response
        ) as mock_req:
            patch_work_item(
                get_work_item_api_call(api_call, 5),
                [JsonPatchRemove(path="/fields/System.Tags")],
            )
        assert mock_req.call_args.args[0] == "PATCH"
        assert _url(mock_req).endswith("/wit/workitems/5")
        assert mock_req.call_args.kwargs["json"] == [
            {"op": "remove", "path": "/fields/System.Tags"}
        ]

    @staticmethod
    def test_post_work_items_batch_url_and_body(api_call: ApiCall) -> None:
        """The ids and fields travel in the body of the batch endpoint."""
        response = _make_mock_response({"value": [{"id": 1, "fields": {}}]})
        with patch.object(
            requests.Session, "request", return_value=response
        ) as mock_req:
            result = post_work_items_batch(
                api_call, WorkItemBatchRequest(ids=[1, 2], fields=["System.Title"])
            )
        assert [w.id for w in result] == [1]
        assert mock_req.call_args.args[0] == "POST"
        assert _url(mock_req).endswith("/wit/workitemsbatch")
        body = mock_req.call_args.kwargs["json"]
        assert body["ids"] == [1, 2]
        assert body["fields"] == ["System.Title"]


class TestGitWrites:
    """post_repository_refs, post_push and get_repository_item_bytes."""

    @staticmethod
    def test_post_repository_refs_url_and_body(api_call: ApiCall) -> None:
        """The updates are a bare list posted to ``refs``."""
        repo = get_repository_api_call(api_call, uuid4())
        response = _make_mock_response(
            {"value": [{"name": "refs/heads/x", "success": True, "updateStatus": ""}]}
        )
        with patch.object(
            requests.Session, "request", return_value=response
        ) as mock_req:
            post_repository_refs(
                repo,
                [
                    GitRefUpdate(
                        name="refs/heads/x", new_object_id=_SHA_A, old_object_id=_ZERO
                    )
                ],
            )
        assert mock_req.call_args.args[0] == "POST"
        assert _url(mock_req).endswith("/refs")
        assert mock_req.call_args.kwargs["json"] == [
            {"name": "refs/heads/x", "newObjectId": _SHA_A, "oldObjectId": _ZERO}
        ]

    @staticmethod
    def test_post_repository_refs_raises_for_a_rejected_update(
        api_call: ApiCall,
    ) -> None:
        """ADO answers 200 and reports the failure in the body."""
        repo = get_repository_api_call(api_call, uuid4())
        response = _make_mock_response(
            {
                "value": [
                    {
                        "name": "refs/heads/x",
                        "success": False,
                        "updateStatus": "staleOldObjectId",
                    }
                ]
            }
        )
        with (
            patch.object(requests.Session, "request", return_value=response),
            pytest.raises(AzureDevOpsRefUpdateError),
        ):
            post_repository_refs(
                repo,
                [
                    GitRefUpdate(
                        name="refs/heads/x", new_object_id=_SHA_A, old_object_id=_ZERO
                    )
                ],
            )

    @staticmethod
    def test_post_push_url_and_body(api_call: ApiCall) -> None:
        """The push body carries ref updates and commits in camelCase."""
        repo = get_repository_api_call(api_call, uuid4())
        response = _make_mock_response({"pushId": 3, "commits": []})
        request = GitPushRequest(
            ref_updates=[GitPushRefUpdate(name="refs/heads/x", old_object_id=_SHA_A)],
            commits=[
                GitPushCommit(
                    comment="msg",
                    changes=[
                        GitPushChange(
                            change_type="add",
                            item=GitPushChangeItem(path="/a.txt"),
                            new_content=GitPushNewContent(content="hi"),
                        )
                    ],
                )
            ],
        )
        with patch.object(
            requests.Session, "request", return_value=response
        ) as mock_req:
            assert post_push(repo, request).push_id == 3
        assert mock_req.call_args.args[0] == "POST"
        assert _url(mock_req).endswith("/pushes")
        body = mock_req.call_args.kwargs["json"]
        assert body["refUpdates"] == [{"name": "refs/heads/x", "oldObjectId": _SHA_A}]
        assert body["commits"][0]["comment"] == "msg"
        assert body["commits"][0]["changes"][0]["item"] == {"path": "/a.txt"}

    @staticmethod
    def test_get_repository_item_bytes_query(api_call: ApiCall) -> None:
        """Path and version descriptor are sent as query parameters."""
        repo = get_repository_api_call(api_call, uuid4())
        response = _make_mock_response()
        response.content = b"data"
        with patch.object(
            requests.Session, "request", return_value=response
        ) as mock_req:
            result = get_repository_item_bytes(
                repo, "/dir/a b.txt", "main", VersionDescriptorType.BRANCH
            )
        assert result == b"data"
        assert _url(mock_req).endswith("/items")
        params = _params(mock_req)
        assert params["path"] == "/dir/a b.txt"
        assert params["versionDescriptor.version"] == "main"
        assert params["versionDescriptor.versionType"] == "branch"


class TestBuildAndPipelineWrites:
    """post_build, post_job_feed and patch_approvals."""

    @staticmethod
    def test_post_build_url_and_body(api_call: ApiCall) -> None:
        """The definition is a nested object and parameters a JSON string."""
        response = _make_mock_response(make_build_details_dict())
        with patch.object(
            requests.Session, "request", return_value=response
        ) as mock_req:
            post_build(
                api_call,
                BuildQueueRequest(
                    definition_id=5,
                    source_branch="refs/heads/main",
                    parameters={"k": "v"},
                ),
            )
        assert mock_req.call_args.args[0] == "POST"
        assert _url(mock_req).endswith("/build/builds")
        body = mock_req.call_args.kwargs["json"]
        assert body["definition"] == {"id": 5}
        assert body["sourceBranch"] == "refs/heads/main"
        assert body["parameters"] == '{"k": "v"}'

    @staticmethod
    def test_post_job_feed_url_and_body(api_call: ApiCall) -> None:
        """The lines go to the ``feed`` of the job record."""
        plan, job = uuid4(), uuid4()
        job_call = get_job_api_call(api_call, "build", plan, plan, job)
        response = _make_mock_response()
        with patch.object(
            requests.Session, "request", return_value=response
        ) as mock_req:
            post_job_feed(job_call, JobFeedPayload(value=["a", "b"], count=2))
        assert mock_req.call_args.args[0] == "POST"
        assert _url(mock_req).endswith(f"/records/{job}/feed")
        assert mock_req.call_args.kwargs["json"] == {"value": ["a", "b"], "count": 2}

    @staticmethod
    def test_patch_approvals_url_and_body(api_call: ApiCall) -> None:
        """The approvals are patched as a list under ``pipelines/approvals``."""
        approval_id = str(uuid4())
        response = _make_mock_response()
        with patch.object(
            requests.Session, "request", return_value=response
        ) as mock_req:
            patch_approvals(
                api_call,
                [
                    PipelineApprovalUpdateRequest(
                        approval_id=approval_id,
                        status=PipelineApprovalStatus.APPROVED,
                        comment="ok",
                    )
                ],
            )
        assert mock_req.call_args.args[0] == "PATCH"
        assert _url(mock_req).endswith("/pipelines/approvals")
        assert _params(mock_req)["api-version"] == "7.1-preview.1"
        assert mock_req.call_args.kwargs["json"] == [
            {"approvalId": approval_id, "status": "approved", "comment": "ok"}
        ]


class TestReviewerWrites:
    """put_pull_request_reviewer and put_pull_request_reviewer_vote."""

    @staticmethod
    def test_put_reviewer_url_and_body(api_call: ApiCall) -> None:
        """The reviewer id is a path segment; flags are in the body."""
        pr_call = get_pull_request_api_call(api_call, uuid4(), 7)
        response = _make_mock_response()
        with patch.object(
            requests.Session, "request", return_value=response
        ) as mock_req:
            put_pull_request_reviewer(
                pr_call, "rev-1", PullRequestReviewerRequest(is_required=True)
            )
        assert mock_req.call_args.args[0] == "PUT"
        assert _url(mock_req).endswith("/pullRequests/7/reviewers/rev-1")
        assert mock_req.call_args.kwargs["json"] == {
            "vote": 0,
            "isRequired": True,
            "isReapprove": False,
        }

    @staticmethod
    def test_put_reviewer_vote_url_and_body(api_call: ApiCall) -> None:
        """The vote goes to the same URL as an integer."""
        pr_call = get_pull_request_api_call(api_call, uuid4(), 7)
        response = _make_mock_response()
        with patch.object(
            requests.Session, "request", return_value=response
        ) as mock_req:
            put_pull_request_reviewer_vote(
                pr_call,
                "rev-1",
                PullRequestReviewerVoteRequest(vote=PullRequestVote.REJECTED),
            )
        assert mock_req.call_args.args[0] == "PUT"
        assert _url(mock_req).endswith("/pullRequests/7/reviewers/rev-1")
        assert mock_req.call_args.kwargs["json"] == {"vote": -10, "isReapprove": False}
