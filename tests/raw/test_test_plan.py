"""Tests for pyado.raw.boards.test_plan — raw layer."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from unittest.mock import patch

import requests

from pyado.raw import (
    ApiCall,
    TestCaseAddRequest,
    TestCaseInfo,
    TestPlanCreateRequest,
    TestPlanInfo,
    TestSuiteCreateRequest,
    TestSuiteInfo,
    TestSuiteRef,
    TestSuiteType,
    delete_test_case,
    delete_test_plan,
    delete_test_suite,
    get_test_plan,
    iter_test_cases,
    list_test_cases,
    list_test_plans,
    list_test_suites,
    post_test_cases,
    post_test_plan,
    post_test_suite,
)
from tests.conftest import _make_mock_response

_PLAN = {"id": 3, "name": "Plan", "rootSuite": {"id": 4, "name": "Root"}, "x": 1}


class TestTestPlans:
    @staticmethod
    def test_list_plans_filters(api_call: ApiCall) -> None:
        resp = _make_mock_response({"value": [_PLAN], "count": 1})
        resp.headers = {}
        with patch.object(requests.Session, "request", return_value=resp) as req:
            plans = list_test_plans(api_call, owner="me", active_only=True)
        assert isinstance(plans[0], TestPlanInfo)
        assert plans[0].root_suite is not None
        assert plans[0].root_suite.id == 4
        params = req.call_args.kwargs["params"]
        assert params["owner"] == "me"
        assert params["filterActivePlans"] is True
        assert req.call_args.kwargs["url"].endswith("/testplan/plans")

    @staticmethod
    def test_list_plans_follows_continuation(api_call: ApiCall) -> None:
        first = _make_mock_response({"value": [_PLAN]})
        first.headers = {"x-ms-continuationtoken": "tok"}
        second = _make_mock_response({"value": [{**_PLAN, "id": 5}]})
        second.headers = {}
        with patch.object(
            requests.Session, "request", side_effect=[first, second]
        ) as req:
            plans = list_test_plans(api_call)
        assert [p.id for p in plans] == [3, 5]
        assert req.call_args.kwargs["params"]["continuationToken"] == "tok"

    @staticmethod
    def test_get_plan(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session, "request", return_value=_make_mock_response(_PLAN)
        ):
            assert get_test_plan(api_call, 3).name == "Plan"

    @staticmethod
    def test_suites_as_tree(api_call: ApiCall) -> None:
        payload = {
            "value": [
                {
                    "id": 4,
                    "name": "Root",
                    "children": [{"id": 6, "name": "Child"}],
                }
            ]
        }
        resp = _make_mock_response(payload)
        resp.headers = {}
        with patch.object(requests.Session, "request", return_value=resp) as req:
            suites = list_test_suites(api_call, 3, as_tree=True)
        assert isinstance(suites[0], TestSuiteInfo)
        assert suites[0].children[0].id == 6
        assert req.call_args.kwargs["params"]["asTreeView"] is True

    @staticmethod
    def test_test_cases(api_call: ApiCall) -> None:
        payload = {
            "value": [
                {
                    "workItem": {"id": 9, "name": "TC", "workItemFields": []},
                    "pointAssignments": [{"id": 1, "configuration": {"id": 2}}],
                }
            ]
        }
        resp = _make_mock_response(payload)
        resp.headers = {}
        with patch.object(requests.Session, "request", return_value=resp) as req:
            cases = list_test_cases(api_call, 3, 4)
            assert list(iter_test_cases(api_call, 3, 4)) == cases
        assert isinstance(cases[0], TestCaseInfo)
        assert cases[0].point_assignments[0].configuration is not None
        assert req.call_args.kwargs["url"].endswith("/plans/3/suites/4/testcase")

    @staticmethod
    def test_suites_flat(api_call: ApiCall) -> None:
        resp = _make_mock_response({"value": []})
        resp.headers = {}
        with patch.object(requests.Session, "request", return_value=resp) as req:
            assert list_test_suites(api_call, 3) == []
        assert "asTreeView" not in req.call_args.kwargs["params"]


class TestWrites:
    @staticmethod
    def test_post_plan(api_call: ApiCall) -> None:
        resp = _make_mock_response(_PLAN)
        with patch.object(requests.Session, "request", return_value=resp) as req:
            plan = post_test_plan(
                api_call,
                TestPlanCreateRequest(name="Plan", area_path="P\\A", iteration="P"),
            )
        assert plan.id == 3
        assert req.call_args.args[0] == "POST"
        assert req.call_args.kwargs["json"] == {
            "name": "Plan",
            "areaPath": "P\\A",
            "iteration": "P",
        }

    @staticmethod
    def test_post_suite_and_deletes(api_call: ApiCall) -> None:
        resp = _make_mock_response(
            {"id": 6, "name": "S", "suiteType": "staticTestSuite"}
        )
        with patch.object(requests.Session, "request", return_value=resp) as req:
            suite = post_test_suite(
                api_call,
                3,
                TestSuiteCreateRequest(name="S", parent_suite=TestSuiteRef(id=4)),
            )
            assert suite.suite_type == "staticTestSuite"
            assert req.call_args.kwargs["json"] == {
                "suiteType": TestSuiteType.STATIC.value,
                "name": "S",
                "parentSuite": {"id": 4},
            }
            assert req.call_args.kwargs["url"].endswith("/Plans/3/suites")
            delete_test_suite(api_call, 3, 6)
            assert req.call_args.kwargs["url"].endswith("/Plans/3/suites/6")
            delete_test_plan(api_call, 3)
            assert req.call_args.kwargs["url"].endswith("/testplan/plans/3")
            delete_test_case(api_call, 9)
            assert req.call_args.kwargs["url"].endswith("/test/testcases/9")
            assert req.call_args.args[0] == "DELETE"

    @staticmethod
    def test_post_cases(api_call: ApiCall) -> None:
        resp = _make_mock_response(
            {"value": [{"workItem": {"id": 9, "name": "TC"}, "pointAssignments": []}]}
        )
        with patch.object(requests.Session, "request", return_value=resp) as req:
            cases = post_test_cases(
                api_call, 3, 6, [TestCaseAddRequest.for_work_item(9)]
            )
        assert cases[0].work_item.id == 9
        assert req.call_args.kwargs["json"] == [{"workItem": {"id": 9}}]
        assert req.call_args.kwargs["url"].endswith("/Plans/3/suites/6/testcase")
