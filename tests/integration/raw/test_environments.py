"""Integration tests for pipeline environment endpoints."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import uuid

from pyado import raw
from tests.integration.raw._support import console


def test_environments_read(project_api_call: raw.ApiCall) -> None:
    """List environments, checks, and deployments."""
    console.print("\n=== ENVIRONMENTS (read) ===")

    envs = list(raw.iter_environments(project_api_call))
    assert envs == raw.list_environments(project_api_call)
    if envs:
        env = envs[0]
        env_api_call = raw.get_environment_api_call(project_api_call, env.id)
        raw.get_environment(project_api_call, env.id)
        checks = list(raw.iter_environment_checks(project_api_call, env.id))
        assert checks == raw.list_environment_checks(project_api_call, env.id)
        if env_api_call:
            deployments = list(raw.iter_environment_deployments(env_api_call))
            assert deployments == raw.list_environment_deployments(env_api_call)
            for record in deployments[:5]:
                # measured: the nested definition fills the name; the build is the owner
                assert record.definition_name
                assert record.build_id is not None
                assert record.stage_name
                assert record.job_name


def test_environment_lifecycle(project_api_call: raw.ApiCall) -> None:
    """Create a throwaway environment, read it back and delete it."""
    console.print("\n=== ENVIRONMENTS (write) ===")
    env = raw.post_environment(
        project_api_call,
        raw.EnvironmentRequest(
            name=f"pyado-smoke-{uuid.uuid4().hex[:8]}",
            description="Created by the raw integration tests.",
        ),
    )
    try:
        assert raw.get_environment(project_api_call, env.id).name == env.name
    finally:
        raw.delete_environment(project_api_call, env.id)
    assert env.id not in {e.id for e in raw.list_environments(project_api_call)}
