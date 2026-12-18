"""Live write checks for classification nodes (nested paths, dates, reclassify).

Creates throwaway ``pyado-it-*`` nodes and one work item, and removes them in
``finally`` blocks.  Measured behaviour is recorded in the docstrings.
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import contextlib
import random
from datetime import date

import pytest

from pyado.exceptions import AzureDevOpsError
from pyado.oop import Iteration, Project


def _dates(node: Iteration) -> tuple[date | None, date | None]:
    return node.start_date, node.finish_date


def test_iteration_nested_path_dates_and_delete(
    proj: Project, rng: random.Random
) -> None:
    """Nested PATCH/DELETE use ``/``; one-sided and clearing date updates work."""
    suffix = rng.randint(10000, 99999)
    parent = proj.boards.create_iteration(f"pyado-it-parent-{suffix}")
    try:
        child = parent.create_child(f"child-{suffix}")
        child.update(start_date=date(2030, 1, 1), finish_date=date(2030, 1, 14))
        assert _dates(child) == (date(2030, 1, 1), date(2030, 1, 14))
        child.update(finish_date=date(2030, 1, 21))  # start is re-sent unchanged
        assert _dates(child) == (date(2030, 1, 1), date(2030, 1, 21))
        try:
            child.update(start_date=None, finish_date=None)
        except AzureDevOpsError as exc:
            pytest.skip(reason=f"ADO refuses clearing dates: {exc}")
        child.refresh()
        assert _dates(child) == (None, None)
        child.update(name=f"renamed-{suffix}")
        assert child.name == f"renamed-{suffix}"
        token = child.security_token
        assert token.count("vstfs:///Classification/Node/") == 3
        child.delete()
    finally:
        with contextlib.suppress(AzureDevOpsError):
            parent.delete()


def test_area_delete_reclassifies_work_items(proj: Project, rng: random.Random) -> None:
    """Deleting an area with work items needs ``reclassify_to``."""
    suffix = rng.randint(10000, 99999)
    old = proj.boards.create_area(f"pyado-it-old-{suffix}")
    target = proj.boards.create_area(f"pyado-it-target-{suffix}")
    item = None
    try:
        item = proj.boards.create_work_item(
            "Task",
            {
                "System.Title": f"pyado-it-reclassify-{suffix}",
                "System.AreaPath": f"{proj.name}\\{old.name}",
            },
        )
        old.delete(reclassify_to=target)
        item.refresh()
        assert item.info.fields["System.AreaPath"].endswith(target.name)
    finally:
        if item is not None:
            with contextlib.suppress(AzureDevOpsError):
                item.delete(destroy=True)
        for node in (old, target):
            with contextlib.suppress(AzureDevOpsError):
                node.delete()
