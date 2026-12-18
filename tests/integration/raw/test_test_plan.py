"""Integration tests for test plans and project test runs (read only)."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from typing import Any
from unittest.mock import MagicMock, patch

import pytest
import requests

from pyado import raw
from tests.integration.raw._support import _read_or_skip, console


def _response(payload: dict[str, Any] | None = None) -> MagicMock:
    """Return a canned HTTP response, because the project has no test plan access."""
    resp = MagicMock(spec=requests.Response)
    resp.raise_for_status.return_value = None
    resp.url = "https://dev.azure.com/org/"
    resp.headers = {"Content-Type": "application/json"}
    resp.content = b"" if payload is None else b"{}"
    if payload is None:
        resp.json.side_effect = ValueError("empty")
    else:
        resp.json.return_value = payload
    return resp


def test_test_plans_read(project_api_call: raw.ApiCall) -> None:
    """List plans, suites and test cases."""
    console.print("\n=== TEST PLANS (read) ===")
    plans = _read_or_skip(lambda: raw.list_test_plans(project_api_call))
    if not plans:
        pytest.skip(reason="no plans")
    plan = raw.get_test_plan(project_api_call, plans[0].id)
    assert plan.id == plans[0].id
    suites = raw.list_test_suites(project_api_call, plan.id)
    raw.list_test_suites(project_api_call, plan.id, as_tree=True)
    for suite in suites[:3]:
        raw.list_test_cases(project_api_call, plan.id, suite.id)


def test_project_test_runs_read(project_api_call: raw.ApiCall) -> None:
    """List test runs of the project."""
    runs = _read_or_skip(lambda: raw.list_project_test_runs(project_api_call, top=5))
    assert len(runs) <= 5
    assert len(list(raw.iter_project_test_runs(project_api_call, top=5))) <= 5


def test_test_plans_mocked_lifecycle(project_api_call: raw.ApiCall) -> None:
    """Create and delete plan, suite and case against canned responses.

    The live project has no Test Plans access (the delete endpoints answer
    HTTP 401), so only these endpoints are mocked at the HTTP layer.
    """
    plan = {"id": 3, "name": "Plan", "rootSuite": {"id": 4, "name": "Root"}}
    suite = {"id": 6, "name": "Suite", "suiteType": "staticTestSuite"}
    case = {"workItem": {"id": 9, "name": "Case"}, "pointAssignments": []}
    responses = [
        _response(plan),  # post_test_plan
        _response({"value": [plan]}),  # iter_test_plans
        _response({"value": [{**plan, "rootSuite": suite}]}),  # iter_test_suites
        _response(suite),  # post_test_suite
        _response({"value": [case]}),  # post_test_cases
        _response({"value": [case]}),  # iter_test_cases
        _response(),  # delete_test_case
        _response(),  # delete_test_suite
        _response(),  # delete_test_plan
    ]
    with patch.object(requests.Session, "request", side_effect=responses):
        created = raw.post_test_plan(
            project_api_call, raw.TestPlanCreateRequest(name="pyado-it")
        )
        assert [p.id for p in raw.iter_test_plans(project_api_call)] == [3]
        assert created.root_suite is not None
        assert list(raw.iter_test_suites(project_api_call, created.id, as_tree=True))
        new_suite = raw.post_test_suite(
            project_api_call,
            created.id,
            raw.TestSuiteCreateRequest(
                name="Suite", parent_suite=raw.TestSuiteRef(id=created.root_suite.id)
            ),
        )
        added = raw.post_test_cases(
            project_api_call,
            created.id,
            new_suite.id,
            [raw.TestCaseAddRequest.for_work_item(9)],
        )
        cases = list(raw.iter_test_cases(project_api_call, created.id, new_suite.id))
        assert [c.work_item.id for c in cases] == [c.work_item.id for c in added]
        raw.delete_test_case(project_api_call, 9)
        raw.delete_test_suite(project_api_call, created.id, new_suite.id)
        raw.delete_test_plan(project_api_call, created.id)
