"""Integration tests for environment creation and permanent work item deletion."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import uuid

import pytest

from pyado.exceptions import AzureDevOpsNotFoundError
from pyado.oop import Project
from pyado.raw import WorkItemTypeName


def test_create_and_delete_environment(proj: Project) -> None:
    """Create an environment, find it, then delete it."""
    name = f"pyado-it-env-{uuid.uuid4().hex[:8]}"
    env = proj.pipelines.create_environment(name, description="pyado smoke test")
    try:
        assert env.name == name
        assert env.description == "pyado smoke test"
        assert proj.pipelines.get_environment_by_id(env.id).name == name
    finally:
        env.delete()
    assert all(e.id != env.id for e in proj.pipelines.iter_environments())


def test_create_and_destroy_work_item(proj: Project) -> None:
    """Destroy an item permanently: it is gone and not in the Recycle Bin."""
    wi = proj.boards.create_work_item(
        WorkItemTypeName.TASK,
        {"System.Title": f"pyado-it-destroy {uuid.uuid4().hex[:6]}"},
    )
    assert wi is not None
    work_item_id = wi.id
    wi.delete(destroy=True)
    with pytest.raises(AzureDevOpsNotFoundError):
        list(proj.boards.iter_work_items_by_ids([work_item_id]))
    bin_ids = [
        item["id"]
        for item in proj.api_call.get("wit", "recycleBin", version="7.1")["value"]
    ]
    assert work_item_id not in bin_ids
