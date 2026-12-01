"""Integration test: create, preview, run and delete a YAML build definition."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import contextlib
import time
import uuid

import pytest

from pyado import raw
from pyado.exceptions import AzureDevOpsHttpError
from tests.integration.raw._support import console

_YAML = "trigger: none\nsteps:\n  - script: echo hello\n"
_CANCEL_WAIT_SECONDS = 120


def _wait_completed(build_api_call: raw.ApiCall) -> raw.BuildDetails:
    """Poll a cancelled build until it is completed.

    Returns:
        The final build details.
    """
    deadline = time.monotonic() + _CANCEL_WAIT_SECONDS
    details = raw.get_build_details(build_api_call)
    while details.status != raw.BuildStatus.COMPLETED and time.monotonic() < deadline:
        time.sleep(3)
        details = raw.get_build_details(build_api_call)
    return details


def _delete_branch(repo_api_call: raw.ApiCall, branch: str) -> None:
    """Delete *branch* if it still exists."""
    refs = raw.list_refs(
        repo_api_call,
        raw.GitRefFilter(name_filter=branch.removeprefix("refs/")),
    )
    for ref in refs:
        if ref.name == branch:
            raw.post_repository_refs(
                repo_api_call,
                [
                    raw.GitRefUpdate(
                        name=branch,
                        new_object_id=raw.ZERO_SHA,
                        old_object_id=ref.object_id,
                    )
                ],
            )


def test_build_definition_lifecycle(
    project_api_call: raw.ApiCall,
    git_read: tuple[
        raw.RepositoryInfo | None, raw.ApiCall | None, list[raw.GitCommitRef]
    ],
) -> None:
    """Create a throwaway YAML definition, preview and run it, then clean up.

    The definition is deleted only after its build has finished, because
    deleting a definition under a running build leaves the build
    ``cancelling`` for 16-85 minutes.
    """
    console.print("\n=== BUILD DEFINITION LIFECYCLE ===")
    repo, repo_api_call, commits = git_read
    queues = list(raw.iter_agent_queues(project_api_call))
    if repo is None or repo_api_call is None or not commits or not queues:
        pytest.skip("needs a repository with a commit and an agent queue")

    suffix = uuid.uuid4().hex[:8]
    branch = f"refs/heads/pyado-smoke-def-{suffix}"
    yaml_path = f"/pyado_smoke_def_{suffix}.yml"
    head = commits[0].commit_id
    raw.post_repository_refs(
        repo_api_call,
        [raw.GitRefUpdate(name=branch, new_object_id=head, old_object_id=raw.ZERO_SHA)],
    )
    definition_id: int | None = None
    try:
        raw.post_push(
            repo_api_call,
            raw.GitPushRequest(
                ref_updates=[raw.make_ref_update(branch, head)],
                commits=[
                    raw.GitPushCommit(
                        comment="[pyado-smoke-test] add pipeline yaml",
                        changes=[
                            raw.GitPushChange(
                                change_type=raw.GitChangeType.ADD,
                                item=raw.GitPushChangeItem(path=yaml_path),
                                new_content=raw.GitPushNewContent(content=_YAML),
                            )
                        ],
                    )
                ],
            ),
        )
        definition = raw.post_build_definition(
            project_api_call,
            raw.BuildDefinitionCreateRequest(
                name=f"pyado-smoke-def-{suffix}",
                queue=raw.BuildDefinitionQueue(id=queues[0].id),
                process=raw.BuildDefinitionProcess(yaml_filename=yaml_path),
                repository=raw.BuildDefinitionRepository(
                    id=str(repo.id), name=repo.name, default_branch=branch
                ),
            ),
        )
        definition_id = definition.id
        assert raw.get_build_definition(project_api_call, definition_id).id == (
            definition_id
        )

        preview = raw.post_pipeline_preview(
            project_api_call,
            definition_id,
            raw.PipelineRunRequest(resources=raw.make_run_resources(branch)),
        )
        assert "echo hello" in preview.final_yaml

        build = raw.post_build(
            project_api_call,
            raw.BuildQueueRequest(definition_id=definition_id, source_branch=branch),
        )
        build_api_call = raw.get_build_api_call(project_api_call, build.id)
        raw.patch_build(build_api_call, raw.BuildStatus.CANCELLING)
        assert _wait_completed(build_api_call).status == raw.BuildStatus.COMPLETED

        # A stage of a finished run cannot always be retried; only the call is
        # exercised here, so a refusal by the server is acceptable.
        with contextlib.suppress(AzureDevOpsHttpError):
            raw.patch_build_stage(
                build_api_call, "__default", raw.BuildStageState.CANCEL
            )

        leases = raw.list_build_leases(build_api_call)
        assert leases == list(raw.iter_build_leases(build_api_call))
        raw.delete_build_leases(project_api_call, [lease.lease_id for lease in leases])
        raw.delete_build(build_api_call)
        assert raw.get_build_details(build_api_call).deleted
    finally:
        if definition_id is not None:
            with contextlib.suppress(Exception):
                raw.delete_build_definition(project_api_call, definition_id)
        _delete_branch(repo_api_call, branch)
