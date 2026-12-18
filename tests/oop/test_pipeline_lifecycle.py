"""Tests for the OOP pipeline lifecycle surface (create, preview, delete, leases)."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from pyado.exceptions import AzureDevOpsSessionError
from pyado.oop import Build
from pyado.oop.pipelines._build import delete_build_with_leases
from pyado.oop.pipelines.agent import AgentQueue
from pyado.oop.pipelines.project_pipelines import ProjectPipelines
from pyado.raw import (
    AgentQueueInfo,
    BuildExpand,
    BuildRetentionLease,
    BuildStageState,
    BuildStatus,
    PipelineDefinitionInfo,
)
from tests.oop.conftest import (
    _api_call,
    _build_details,
    _make_build,
    _make_pipeline,
    _make_project,
    _make_repo,
)

PLAN_ID = uuid4()
LEASES = [
    BuildRetentionLease(lease_id=1, owner_id="a"),
    BuildRetentionLease(lease_id=2, owner_id="b"),
]


def _definition(definition_id: int = 9) -> PipelineDefinitionInfo:
    return PipelineDefinitionInfo.model_validate(
        {
            "id": definition_id,
            "name": "demo",
            "path": "\\",
            "queueStatus": "enabled",
            "revision": 1,
        }
    )


class TestDeleteBuildWithLeases:
    @staticmethod
    def test_without_leases_only_deletes_build() -> None:
        project_call = _api_call()
        build_call = _api_call()
        with (
            patch("pyado.oop.pipelines._build.delete_build") as mock_delete,
            patch("pyado.oop.pipelines._build.delete_build_leases") as mock_leases,
        ):
            result = delete_build_with_leases(
                project_call, build_call, remove_leases=False
            )
        assert result == []
        mock_leases.assert_not_called()
        mock_delete.assert_called_once_with(build_call)

    @staticmethod
    def test_with_leases_removes_them_first() -> None:
        project_call = _api_call()
        build_call = _api_call()
        order: list[str] = []
        with (
            patch(
                "pyado.oop.pipelines._build.get_build_details",
                return_value=MagicMock(status=BuildStatus.COMPLETED),
            ),
            patch(
                "pyado.oop.pipelines._build.iter_build_leases",
                return_value=iter(LEASES),
            ),
            patch(
                "pyado.oop.pipelines._build.delete_build_leases",
                side_effect=lambda *_: order.append("leases"),
            ) as mock_leases,
            patch(
                "pyado.oop.pipelines._build.delete_build",
                side_effect=lambda *_: order.append("build"),
            ),
        ):
            result = delete_build_with_leases(
                project_call, build_call, remove_leases=True
            )
        assert result == LEASES
        assert order == ["leases", "build"]
        mock_leases.assert_called_once_with(project_call, [1, 2])


class TestDeleteRunningBuildKeepsLeases:
    @staticmethod
    def test_running_build_is_refused_before_any_lease_is_removed() -> None:
        project_call = _api_call()
        build_call = _api_call()
        with (
            patch(
                "pyado.oop.pipelines._build.get_build_details",
                return_value=MagicMock(status=BuildStatus.IN_PROGRESS),
            ),
            patch("pyado.oop.pipelines._build.delete_build_leases") as mock_leases,
            patch("pyado.oop.pipelines._build.delete_build") as mock_delete,
            pytest.raises(AzureDevOpsSessionError, match="leases were left"),
        ):
            delete_build_with_leases(project_call, build_call, remove_leases=True)
        mock_leases.assert_not_called()
        mock_delete.assert_not_called()


class TestBuildLifecycle:
    @staticmethod
    def test_retry_stage_patches_and_refreshes() -> None:
        build = _make_build()
        with patch("pyado.oop.pipelines.build.raw.patch_build_stage") as mock_patch:
            build.retry_stage("deploy", force_all_jobs=True)
        mock_patch.assert_called_once_with(
            build.api_call,
            "deploy",
            BuildStageState.RETRY,
            force_retry_all_jobs=True,
        )
        assert build._info is None

    @staticmethod
    def test_cancel_stage() -> None:
        build = _make_build()
        with patch("pyado.oop.pipelines.build.raw.patch_build_stage") as mock_patch:
            build.cancel_stage("deploy")
        mock_patch.assert_called_once_with(
            build.api_call, "deploy", BuildStageState.CANCEL
        )
        assert build._info is None

    @staticmethod
    def test_leases_listing() -> None:
        build = _make_build()
        with patch(
            "pyado.oop.pipelines.build.raw.iter_build_leases",
            side_effect=lambda _: iter(LEASES),
        ):
            assert build.list_leases() == LEASES

    @staticmethod
    def test_delete_leases_defaults_to_all() -> None:
        build = _make_build()
        with (
            patch(
                "pyado.oop.pipelines.build.raw.iter_build_leases",
                side_effect=lambda _: iter(LEASES),
            ),
            patch("pyado.oop.pipelines.build.raw.delete_build_leases") as mock_delete,
        ):
            assert build.delete_leases() == [1, 2]
        mock_delete.assert_called_once_with(build.project.api_call, [1, 2])

    @staticmethod
    def test_delete_leases_explicit_ids() -> None:
        build = _make_build()
        with patch("pyado.oop.pipelines.build.raw.delete_build_leases") as mock_delete:
            assert build.delete_leases([2]) == [2]
        mock_delete.assert_called_once_with(build.project.api_call, [2])

    @staticmethod
    def test_delete_reports_deleted_flag() -> None:
        build = _make_build()
        gone = _build_details().model_copy(update={"deleted": True})
        with (
            patch(
                "pyado.oop.pipelines.build._build.delete_build_with_leases"
            ) as mock_delete,
            patch("pyado.oop.pipelines.build.raw.get_build_details", return_value=gone),
        ):
            build.delete(remove_leases=True)
            assert build.deleted is True
        mock_delete.assert_called_once_with(
            build.project.api_call, build.api_call, remove_leases=True
        )


class TestPipelineLifecycle:
    @staticmethod
    def test_preview_without_branch() -> None:
        pipe = _make_pipeline(7)
        with patch(
            "pyado.oop.pipelines.pipeline.raw.post_pipeline_preview"
        ) as mock_preview:
            mock_preview.return_value = MagicMock(final_yaml="yaml")
            assert pipe.preview() == "yaml"
        request = mock_preview.call_args.args[2]
        assert request.resources is None
        assert mock_preview.call_args.args[1] == 7

    @staticmethod
    def test_preview_with_branch_and_parameters() -> None:
        pipe = _make_pipeline(7)
        with patch(
            "pyado.oop.pipelines.pipeline.raw.post_pipeline_preview"
        ) as mock_preview:
            mock_preview.return_value = MagicMock(final_yaml="yaml")
            pipe.preview(
                branch="dev", template_parameters={"a": "b"}, stages_to_skip=["x"]
            )
        request = mock_preview.call_args.args[2]
        assert request.resources.repositories.self.ref_name == "refs/heads/dev"
        assert request.template_parameters == {"a": "b"}
        assert request.stages_to_skip == ["x"]

    @staticmethod
    @pytest.mark.parametrize("gone", [True, False])
    def test_delete_returns_raw_result(*, gone: bool) -> None:
        pipe = _make_pipeline(7)
        with patch(
            "pyado.oop.pipelines.pipeline.raw.delete_build_definition",
            return_value=gone,
        ) as mock_delete:
            assert pipe.delete() is gone
        mock_delete.assert_called_once_with(pipe.api_call, 7)


class TestCreatePipeline:
    @staticmethod
    def test_uses_given_queue_and_normalises_branch() -> None:
        proj = _make_project()
        pipelines = ProjectPipelines(proj)
        queue = AgentQueue(proj, AgentQueueInfo(id=4, name="q"))
        repo = _make_repo("repo")
        with patch(
            "pyado.oop.pipelines.project_pipelines.raw.post_build_definition",
            return_value=_definition(),
        ) as mock_post:
            pipeline = pipelines.create_pipeline(
                "demo",
                repository=repo,
                yaml_path="ci.yml",
                branch="main",
                folder="\\team",
                queue=queue,
                report_build_status=True,
            )
        request = mock_post.call_args.args[1]
        assert request.queue.id == 4
        assert request.path == "\\team"
        assert request.process.yaml_filename == "ci.yml"
        assert request.repository.default_branch == "refs/heads/main"
        assert request.repository.id == str(repo.id)
        assert request.repository.properties == {"reportBuildStatus": "true"}
        assert (pipeline.id, pipeline.name) == (9, "demo")

    @staticmethod
    def test_falls_back_to_first_queue() -> None:
        proj = _make_project()
        pipelines = ProjectPipelines(proj)
        with (
            patch(
                "pyado.oop.pipelines.project_pipelines.raw.iter_agent_queues",
                return_value=iter([AgentQueueInfo(id=8, name="first")]),
            ),
            patch(
                "pyado.oop.pipelines.project_pipelines.raw.post_build_definition",
                return_value=_definition(),
            ) as mock_post,
        ):
            pipelines.create_pipeline(
                "demo",
                repository=_make_repo(),
                yaml_path="ci.yml",
                branch="refs/heads/dev",
            )
        request = mock_post.call_args.args[1]
        assert request.queue.id == 8
        assert request.path == "\\"
        assert request.repository.default_branch == "refs/heads/dev"
        assert request.repository.properties == {"reportBuildStatus": "false"}

    @staticmethod
    def test_no_queue_available_raises() -> None:
        pipelines = ProjectPipelines(_make_project())
        with (
            patch(
                "pyado.oop.pipelines.project_pipelines.raw.iter_agent_queues",
                return_value=iter([]),
            ),
            pytest.raises(LookupError),
        ):
            pipelines.create_pipeline(
                "demo", repository=_make_repo(), yaml_path="ci.yml", branch="main"
            )


class TestBuildPlanTimelines:
    @staticmethod
    def _build_with_plan() -> Build:
        build = _make_build()
        plan = SimpleNamespace(plan_id=PLAN_ID)
        build._info = build.info.model_copy(update={"orchestration_plan": plan})
        return build

    def test_list_uses_project_id_url(self) -> None:
        build = self._build_with_plan()
        with patch(
            "pyado.oop.pipelines.build.raw.iter_plan_timelines",
            side_effect=lambda _: iter([]),
        ) as mock_iter:
            assert build.list_plan_timelines() == []
        url = mock_iter.call_args.args[0].url.unicode_string()
        assert f"/{build.project.id}/_apis/distributedtask/hubs/build/plans/" in url
        assert url.endswith(str(PLAN_ID))

    def test_add_with_explicit_and_random_id(self) -> None:
        build = self._build_with_plan()
        explicit = uuid4()
        with patch("pyado.oop.pipelines.build.raw.post_plan_timeline") as mock_post:
            assert build.add_plan_timeline(explicit) == explicit
            random_id = build.add_plan_timeline()
        assert mock_post.call_args.args[1] == random_id
        assert random_id != explicit

    @staticmethod
    def test_build_without_plan_raises() -> None:
        build = _make_build()
        build._info = build.info.model_copy(update={"orchestration_plan": None})
        with pytest.raises(LookupError):
            build.list_plan_timelines()


class TestExpandSurvivesRefresh:
    @staticmethod
    def test_get_build_with_expand_refetches_with_the_same_expand() -> None:
        proj = _make_project()
        details = _build_details(7)
        with patch(
            "pyado.oop.pipelines.project_pipelines.raw.get_build_details",
            return_value=details,
        ):
            build = proj.pipelines.get_build_with_expand(7, BuildExpand.VARIABLES)
        build.refresh()
        with patch(
            "pyado.oop.pipelines.build.raw.get_build_details", return_value=details
        ) as mock_get:
            _ = build.info
        assert mock_get.call_args.kwargs["expand"] == BuildExpand.VARIABLES
