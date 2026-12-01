"""Tests for the OOP wrappers of test plans, suites and test cases."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from typing import Any
from unittest.mock import MagicMock, patch

from pyado.raw import (
    TestCaseAddRequest,
    TestPlanCreateRequest,
    TestSuiteCreateRequest,
    TestSuiteRef,
)
from tests.oop.conftest import _make_project

SENTINEL: Any = object()  # shared sentinel


def _iter(*items: Any) -> MagicMock:
    return MagicMock(side_effect=lambda *_a, **_k: iter(items))


class TestTestPlans:
    @staticmethod
    def test_plans_pass_filters_and_project_call() -> None:
        proj = _make_project()
        with patch(
            "pyado.oop.boards.project_boards.raw.iter_test_plans", _iter(SENTINEL)
        ) as mock_iter:
            assert proj.boards.list_test_plans(owner="me", active_only=True) == [
                SENTINEL
            ]
        assert mock_iter.call_args.args[0] is proj.api_call
        assert mock_iter.call_args.kwargs == {"owner": "me", "active_only": True}

    @staticmethod
    def test_get_plan() -> None:
        proj = _make_project()
        with patch(
            "pyado.oop.boards.project_boards.raw.get_test_plan", return_value=SENTINEL
        ) as mock_get:
            assert proj.boards.get_test_plan(3) == SENTINEL
        mock_get.assert_called_once_with(proj.api_call, 3)

    @staticmethod
    def test_suites_and_cases() -> None:
        proj = _make_project()
        with (
            patch(
                "pyado.oop.boards.project_boards.raw.iter_test_suites", _iter(SENTINEL)
            ) as mock_suites,
            patch(
                "pyado.oop.boards.project_boards.raw.iter_test_cases", _iter(SENTINEL)
            ) as mock_cases,
        ):
            assert proj.boards.list_test_suites(3, as_tree=True) == [SENTINEL]
            assert proj.boards.list_test_cases(3, 4) == [SENTINEL]
        assert mock_suites.call_args.args[1] == 3
        assert mock_suites.call_args.kwargs == {"as_tree": True}
        assert mock_cases.call_args.args[1:] == (3, 4)


class TestTestPlanWrites:
    @staticmethod
    def test_create_delete_and_add() -> None:
        proj = _make_project()
        base = "pyado.oop.boards.project_boards.raw."
        plan_req = TestPlanCreateRequest(name="p")
        suite_req = TestSuiteCreateRequest(name="s", parent_suite=TestSuiteRef(id=1))
        cases = [TestCaseAddRequest.for_work_item(2)]
        with (
            patch(base + "post_test_plan", return_value=SENTINEL) as m_plan,
            patch(base + "delete_test_plan") as m_dplan,
            patch(base + "post_test_suite", return_value=SENTINEL) as m_suite,
            patch(base + "delete_test_suite") as m_dsuite,
            patch(base + "post_test_cases", return_value=[SENTINEL]) as m_cases,
        ):
            assert proj.boards.create_test_plan(plan_req) == SENTINEL
            proj.boards.delete_test_plan(3)
            assert proj.boards.create_test_suite(3, suite_req) == SENTINEL
            proj.boards.delete_test_suite(3, 4)
            assert proj.boards.add_test_cases(3, 4, cases) == [SENTINEL]
        m_plan.assert_called_once_with(proj.api_call, plan_req)
        m_dplan.assert_called_once_with(proj.api_call, 3)
        m_suite.assert_called_once_with(proj.api_call, 3, suite_req)
        m_dsuite.assert_called_once_with(proj.api_call, 3, 4)
        m_cases.assert_called_once_with(proj.api_call, 3, 4, cases)
