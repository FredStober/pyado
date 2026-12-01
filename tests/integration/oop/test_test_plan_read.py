"""Integration tests: read-only OOP calls for test plans."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from pyado.oop import Project
from tests.integration.raw._support import _read_or_skip


def test_oop_test_plans_read(proj: Project) -> None:
    """List test plans, then suites and cases of the first plan."""
    plans = _read_or_skip(proj.boards.list_test_plans)
    for plan in plans[:1]:
        assert proj.boards.get_test_plan(plan.id).id == plan.id
        suites = proj.boards.list_test_suites(plan.id)
        proj.boards.list_test_suites(plan.id, as_tree=True)
        for suite in suites[:2]:
            proj.boards.list_test_cases(plan.id, suite.id)
