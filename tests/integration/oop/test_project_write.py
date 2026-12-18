"""Integration tests for Project OOP class (write)."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import contextlib
import uuid

import pytest

from pyado.exceptions import AzureDevOpsError
from pyado.oop import Project, VariableGroup
from pyado.raw import (
    PolicyConfigurationRequest,
    PolicyTypeIdRef,
    VariableInfo,
)
from tests.integration.raw._support import _take, console


def test_write_project_extras(proj: Project) -> None:
    """Exercise project write extras.

    Covers create_iteration, create_area, and create_variable_group with
    cleanup.
    """
    console.print("\n=== Project (write extras) ===")

    teams = _take(proj.boards.iter_teams(), 1)
    new_iter = proj.boards.create_iteration(f"pyado-it-iter-{uuid.uuid4().hex[:6]}")
    try:
        # Iteration.add_to_team and Team.add_iteration - use the newly created
        # iteration (it has a UUID identifier; the root node does not).
        if new_iter.info.identifier and teams:
            iter_uuid = uuid.UUID(new_iter.info.identifier)
            try:
                new_iter.add_to_team(teams[0])
                teams[0].add_iteration(iter_uuid)
                proj.boards.add_team_iteration(teams[0].name, iter_uuid)
            finally:
                with contextlib.suppress(AzureDevOpsError):
                    teams[0].remove_iteration(iter_uuid)
    finally:
        new_iter.delete()

    new_area = proj.boards.create_area(f"pyado-it-area-{uuid.uuid4().hex[:6]}")
    try:
        new_area.update(new_area.name)
    finally:
        new_area.delete()

    new_vg: VariableGroup = proj.pipelines.library.create_variable_group(
        f"pyado-it-vg-{uuid.uuid4().hex[:6]}",
        {"_smoke": VariableInfo(value="value")},
        description="pyado integration test - safe to delete",
    )
    with contextlib.suppress(AzureDevOpsError):
        new_vg.delete()


def test_write_policy(proj: Project) -> None:
    """Exercise policy write lifecycle.

    Covers ProjectSettings.create_policy_configuration(), update(), and
    delete().
    """
    console.print("\n=== Project Settings (write) ===")
    configs = proj.settings.list_policy_configurations()
    if not configs:
        pytest.skip(reason="no configs")

    template = configs[0]
    request = PolicyConfigurationRequest(
        is_enabled=False,
        is_blocking=False,
        type=PolicyTypeIdRef(id=template.type.id),
        settings=template.info.settings,
    )
    new_pc = proj.settings.create_policy_configuration(request)
    new_pc.update(request)
    new_pc.delete()
