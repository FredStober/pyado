"""Integration tests for variable group write endpoints (throwaway group)."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import contextlib
import uuid
from collections.abc import Generator

import pytest

from pyado import raw
from pyado.exceptions import AzureDevOpsError
from tests.integration.raw._support import console


@contextlib.contextmanager
def _scratch_group(
    org_api_call: raw.ApiCall,
    project_api_call: raw.ApiCall,
    project: raw.ProjectInfo,
) -> Generator[raw.VariableGroupInfo]:
    """Create a throwaway variable group and delete it on exit.

    Yields:
        The new group.
    """
    name = f"pyado-it-{uuid.uuid4().hex[:6]}"
    new_vg = raw.post_variable_group(
        project_api_call,
        raw.VariableGroupCreateRequest(
            name=name,
            variables={"_test": raw.VariableInfo(value="smoke")},
            variable_group_project_references=[
                raw.VariableGroupProjectReference.model_validate(
                    {
                        "projectReference": {
                            "id": str(project.id),
                            "name": project.name,
                        },
                        "name": name,
                        "description": "",
                    }
                )
            ],
        ),
    )
    try:
        yield new_vg
    finally:
        with contextlib.suppress(AzureDevOpsError):
            raw.delete_variable_group(org_api_call, new_vg.id, [str(project.id)])


def _project(projects: list[raw.ProjectInfo], project_name: str) -> raw.ProjectInfo:
    project = next((p for p in projects if p.name == project_name), None)
    if project is None:
        pytest.skip(reason=f"project {project_name!r} not listed")
    return project


def test_variable_group_write(
    org_api_call: raw.ApiCall,
    project_api_call: raw.ApiCall,
    projects: list[raw.ProjectInfo],
    project_name: str,
) -> None:
    """Add and change a variable on a group created by the test."""
    console.print("\n=== VARIABLE GROUP (write) ===")
    project = _project(projects, project_name)
    with _scratch_group(org_api_call, project_api_call, project) as var_group:
        vg_api_call = raw.get_variable_group_api_call(project_api_call, var_group.id)
        variables = dict(var_group.variables)
        variables["added"] = raw.VariableInfo(value="smoke_test")
        result = raw.put_variable_group(
            vg_api_call,
            raw.VariableGroupUpdateRequest(
                name=var_group.name,
                variables=variables,
                variable_group_project_references=var_group.variable_group_refs,
            ),
        )
        assert "added" in result.variables
        del variables["added"]
        restored = raw.put_variable_group(
            vg_api_call,
            raw.VariableGroupUpdateRequest(
                name=var_group.name,
                variables=variables,
                variable_group_project_references=var_group.variable_group_refs,
            ),
        )
        assert "added" not in restored.variables


def test_variable_group_create_delete(
    org_api_call: raw.ApiCall,
    project_api_call: raw.ApiCall,
    projects: list[raw.ProjectInfo],
    project_name: str,
) -> None:
    """Create a variable group and delete it again (cleanup is in the helper)."""
    console.print("\n=== VARIABLE GROUP (create/delete) ===")
    project = _project(projects, project_name)
    with _scratch_group(org_api_call, project_api_call, project) as new_vg:
        assert new_vg.name.startswith("pyado-it-")
