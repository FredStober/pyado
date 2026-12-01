"""Azure DevOps Test Plans API wrappers (plans, suites and test cases)."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from collections.abc import Iterator
from datetime import datetime
from enum import StrEnum
from typing import Any, TypeAlias

from pydantic import Field

from pyado.raw._core import AdoBaseModel, ApiCall

__all__ = [
    "TestCaseAddRequest",
    "TestCaseInfo",
    "TestCaseWorkItem",
    "TestConfigurationRef",
    "TestPlanCreateRequest",
    "TestPlanId",
    "TestPlanInfo",
    "TestPointAssignment",
    "TestSuiteCreateRequest",
    "TestSuiteId",
    "TestSuiteInfo",
    "TestSuiteRef",
    "TestSuiteType",
    "delete_test_case",
    "delete_test_plan",
    "delete_test_suite",
    "get_test_plan",
    "iter_test_cases",
    "iter_test_plans",
    "iter_test_suites",
    "list_test_cases",
    "list_test_plans",
    "list_test_suites",
    "post_test_cases",
    "post_test_plan",
    "post_test_suite",
]

#: Numeric identifier of a test plan.
TestPlanId: TypeAlias = int
#: Numeric identifier of a test suite.
TestSuiteId: TypeAlias = int

_VERSION = "7.1"
_CONTINUATION_HEADER = "x-ms-continuationtoken"


class TestSuiteType(StrEnum):
    """Type of a test suite."""

    __test__ = False

    STATIC = "staticTestSuite"
    DYNAMIC = "dynamicTestSuite"
    REQUIREMENT = "requirementTestSuite"


class TestSuiteRef(AdoBaseModel, extra="ignore"):
    """Lightweight reference to a test suite (id and name)."""

    __test__ = False

    id: TestSuiteId
    name: str | None = None


class _TestPlanNode(AdoBaseModel, extra="ignore"):
    """Area or iteration reference embedded in a plan."""

    id: str | None = None
    name: str | None = None
    path: str | None = None


class _TestPlanIdentity(AdoBaseModel, extra="ignore"):
    """Identity reference embedded in test plan responses."""

    id: str | None = None
    display_name: str | None = None
    unique_name: str | None = None


class TestPlanInfo(AdoBaseModel, extra="ignore"):
    """A test plan as returned by the Test Plan API."""

    __test__ = False

    id: TestPlanId
    name: str
    area: _TestPlanNode | None = None
    area_path: str | None = None
    iteration: str | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None
    state: str | None = None
    description: str | None = None
    revision: int | None = None
    owner: _TestPlanIdentity | None = None
    root_suite: TestSuiteRef | None = None


class TestSuiteInfo(AdoBaseModel, extra="ignore"):
    """A test suite as returned by the Test Plan API."""

    __test__ = False

    id: TestSuiteId
    name: str
    suite_type: str | None = None
    revision: int | None = None
    has_children: bool = False
    parent_suite: TestSuiteRef | None = None
    plan: TestSuiteRef | None = None
    children: list["TestSuiteInfo"] = Field(default_factory=list)
    last_updated_date: datetime | None = None


class TestCaseWorkItem(AdoBaseModel, extra="ignore"):
    """Work item backing a test case."""

    __test__ = False

    id: int
    name: str | None = None
    work_item_fields: list[dict[str, Any]] = Field(default_factory=list)


class TestConfigurationRef(AdoBaseModel, extra="ignore"):
    """Reference to a test configuration."""

    __test__ = False

    id: int
    name: str | None = None


class TestPointAssignment(AdoBaseModel, extra="ignore"):
    """Assignment of a test case to a configuration and tester."""

    __test__ = False

    id: int | None = None
    configuration: TestConfigurationRef | None = None
    tester: _TestPlanIdentity | None = None


class TestCaseInfo(AdoBaseModel, extra="ignore"):
    """A test case within a suite."""

    __test__ = False

    work_item: TestCaseWorkItem
    point_assignments: list[TestPointAssignment] = Field(default_factory=list)


class TestPlanCreateRequest(AdoBaseModel):
    """Request body to create a test plan."""

    __test__ = False

    name: str
    area_path: str | None = None
    iteration: str | None = None
    description: str | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None


class TestSuiteCreateRequest(AdoBaseModel):
    """Request body to create a test suite below ``parent_suite``."""

    __test__ = False

    suite_type: TestSuiteType = TestSuiteType.STATIC
    name: str
    parent_suite: TestSuiteRef
    requirement_id: int | None = None
    query_string: str | None = None


class _TestCaseRef(AdoBaseModel):
    """Work item reference inside a test case add request."""

    id: int


class _TestPointAssignmentRequest(AdoBaseModel):
    """Configuration and tester used for the points of a new test case."""

    configuration_id: int
    tester: _TestPlanIdentity | None = None


class TestCaseAddRequest(AdoBaseModel):
    """Request item to add an existing Test Case work item to a suite."""

    __test__ = False

    work_item: _TestCaseRef
    point_assignments: list[_TestPointAssignmentRequest] | None = None

    @classmethod
    def for_work_item(cls, work_item_id: int) -> "TestCaseAddRequest":
        """Build a request for the Test Case work item with the given id.

        Args:
            work_item_id: Id of the Test Case work item.

        Returns:
            TestCaseAddRequest using the suite's default configuration.
        """
        return cls(work_item=_TestCaseRef(id=work_item_id))


class _Page(AdoBaseModel):
    """Internal: ``value`` envelope of a list response."""

    value: list[dict[str, Any]] = Field(default_factory=list)


def _iter_pages(
    call: ApiCall,
    *path: str | int,
    parameters: dict[str, int | str | bool],
) -> Iterator[dict[str, Any]]:
    """Yield raw items of a list endpoint, following continuation tokens.

    Yields:
        Each JSON item of every page.
    """
    continuation: str | None = None
    while True:
        page_params = dict(parameters)
        if continuation:
            page_params["continuationToken"] = continuation
        body, headers = call.get(
            *path, parameters=page_params, version=_VERSION, with_headers=True
        )
        yield from _Page.model_validate(body).value
        continuation = headers.get(_CONTINUATION_HEADER)
        if not continuation:
            return


def iter_test_plans(
    project_api_call: ApiCall,
    *,
    owner: str | None = None,
    active_only: bool = False,
) -> Iterator[TestPlanInfo]:
    """Iterate over the test plans of a project.

    Args:
        project_api_call: Project-level ADO API call.
        owner: Only return plans of this owner (identity id or name).
        active_only: Only return active plans.

    Yields:
        TestPlanInfo for each plan.
    """
    parameters: dict[str, int | str | bool] = {}
    if owner is not None:
        parameters["owner"] = owner
    if active_only:
        parameters["filterActivePlans"] = True
    for item in _iter_pages(
        project_api_call, "testplan", "plans", parameters=parameters
    ):
        yield TestPlanInfo.model_validate(item)


def list_test_plans(
    project_api_call: ApiCall,
    *,
    owner: str | None = None,
    active_only: bool = False,
) -> list[TestPlanInfo]:
    """Return all test plans of a project as a list."""
    return list(iter_test_plans(project_api_call, owner=owner, active_only=active_only))


def get_test_plan(project_api_call: ApiCall, plan_id: TestPlanId) -> TestPlanInfo:
    """Return a single test plan.

    Args:
        project_api_call: Project-level ADO API call.
        plan_id: Numeric test plan id.

    Returns:
        TestPlanInfo for the plan.
    """
    result = project_api_call.get("testplan", "plans", plan_id, version=_VERSION)
    return TestPlanInfo.model_validate(result)


def iter_test_suites(
    project_api_call: ApiCall,
    plan_id: TestPlanId,
    *,
    as_tree: bool = False,
) -> Iterator[TestSuiteInfo]:
    """Iterate over the test suites of a test plan.

    Args:
        project_api_call: Project-level ADO API call.
        plan_id: Numeric test plan id.
        as_tree: Return the suites as a tree (nested ``children``).

    Yields:
        TestSuiteInfo for each suite.
    """
    parameters: dict[str, int | str | bool] = {}
    if as_tree:
        parameters["asTreeView"] = True
    for item in _iter_pages(
        project_api_call, "testplan", "plans", plan_id, "suites", parameters=parameters
    ):
        yield TestSuiteInfo.model_validate(item)


def list_test_suites(
    project_api_call: ApiCall,
    plan_id: TestPlanId,
    *,
    as_tree: bool = False,
) -> list[TestSuiteInfo]:
    """Return all test suites of a test plan as a list."""
    return list(iter_test_suites(project_api_call, plan_id, as_tree=as_tree))


def iter_test_cases(
    project_api_call: ApiCall,
    plan_id: TestPlanId,
    suite_id: TestSuiteId,
) -> Iterator[TestCaseInfo]:
    """Iterate over the test cases of a test suite.

    Args:
        project_api_call: Project-level ADO API call.
        plan_id: Numeric test plan id.
        suite_id: Numeric test suite id.

    Yields:
        TestCaseInfo for each test case.
    """
    for item in _iter_pages(
        project_api_call,
        "testplan",
        "plans",
        plan_id,
        "suites",
        suite_id,
        "testcase",
        parameters={},
    ):
        yield TestCaseInfo.model_validate(item)


def list_test_cases(
    project_api_call: ApiCall,
    plan_id: TestPlanId,
    suite_id: TestSuiteId,
) -> list[TestCaseInfo]:
    """Return all test cases of a test suite as a list."""
    return list(iter_test_cases(project_api_call, plan_id, suite_id))


def post_test_plan(
    project_api_call: ApiCall, request: TestPlanCreateRequest
) -> TestPlanInfo:
    """Create a test plan (needs a Basic + Test Plans access level).

    Note:
        **Not covered by the live test suite.**  Calling this needs the Azure
        DevOps *Test Plans* licence (the "Basic + Test Plans" access level, or
        the "Manage test plans" permission).  The test organisation has no such
        licence (the PAT gets HTTP 403 on ``POST testplan/plans``), so this
        function is only unit-tested against mocked responses, and its
        request/response models follow the Microsoft documentation, not live
        data.

    Args:
        project_api_call: Project-level ADO API call.
        request: Plan name, paths and dates.

    Returns:
        TestPlanInfo for the new plan including its root suite.
    """
    result = project_api_call.post(
        "testplan",
        "plans",
        json=request.model_dump(mode="json", by_alias=True, exclude_none=True),
        version=_VERSION,
    )
    return TestPlanInfo.model_validate(result)


def delete_test_plan(project_api_call: ApiCall, plan_id: TestPlanId) -> None:
    """Delete a test plan together with its suites.

    Note:
        **Not covered by the live test suite.**  Calling this needs the Azure
        DevOps *Test Plans* licence (the "Basic + Test Plans" access level, or
        the "Manage test plans" permission).  The test organisation has no such
        licence (the PAT gets HTTP 403 on ``POST testplan/plans``), so this
        function is only unit-tested against mocked responses, and its
        request/response models follow the Microsoft documentation, not live
        data.

    Args:
        project_api_call: Project-level ADO API call.
        plan_id: Numeric test plan id.
    """
    project_api_call.delete("testplan", "plans", plan_id, version=_VERSION)


def post_test_suite(
    project_api_call: ApiCall,
    plan_id: TestPlanId,
    request: TestSuiteCreateRequest,
) -> TestSuiteInfo:
    """Create a test suite in a plan.

    Note:
        **Not covered by the live test suite.**  Calling this needs the Azure
        DevOps *Test Plans* licence (the "Basic + Test Plans" access level, or
        the "Manage test plans" permission).  The test organisation has no such
        licence (the PAT gets HTTP 403 on ``POST testplan/plans``), so this
        function is only unit-tested against mocked responses, and its
        request/response models follow the Microsoft documentation, not live
        data.

    Args:
        project_api_call: Project-level ADO API call.
        plan_id: Numeric test plan id.
        request: Suite type, name and parent suite.

    Returns:
        TestSuiteInfo for the new suite.
    """
    result = project_api_call.post(
        "testplan",
        "Plans",
        plan_id,
        "suites",
        json=request.model_dump(mode="json", by_alias=True, exclude_none=True),
        version=_VERSION,
    )
    return TestSuiteInfo.model_validate(result)


def delete_test_suite(
    project_api_call: ApiCall, plan_id: TestPlanId, suite_id: TestSuiteId
) -> None:
    """Delete a test suite (its child suites go with it).

    Note:
        **Not covered by the live test suite.**  Calling this needs the Azure
        DevOps *Test Plans* licence (the "Basic + Test Plans" access level, or
        the "Manage test plans" permission).  The test organisation has no such
        licence (the PAT gets HTTP 403 on ``POST testplan/plans``), so this
        function is only unit-tested against mocked responses, and its
        request/response models follow the Microsoft documentation, not live
        data.

    Args:
        project_api_call: Project-level ADO API call.
        plan_id: Numeric test plan id.
        suite_id: Numeric test suite id.
    """
    project_api_call.delete(
        "testplan", "Plans", plan_id, "suites", suite_id, version=_VERSION
    )


def post_test_cases(
    project_api_call: ApiCall,
    plan_id: TestPlanId,
    suite_id: TestSuiteId,
    requests: list[TestCaseAddRequest],
) -> list[TestCaseInfo]:
    """Add existing Test Case work items to a static suite.

    Note:
        **Not covered by the live test suite.**  Calling this needs the Azure
        DevOps *Test Plans* licence (the "Basic + Test Plans" access level, or
        the "Manage test plans" permission).  The test organisation has no such
        licence (the PAT gets HTTP 403 on ``POST testplan/plans``), so this
        function is only unit-tested against mocked responses, and its
        request/response models follow the Microsoft documentation, not live
        data.

    Args:
        project_api_call: Project-level ADO API call.
        plan_id: Numeric test plan id.
        suite_id: Numeric test suite id.
        requests: One item per Test Case work item to add.

    Returns:
        TestCaseInfo for every added test case.
    """
    result = project_api_call.post(
        "testplan",
        "Plans",
        plan_id,
        "suites",
        suite_id,
        "testcase",
        json=[
            item.model_dump(mode="json", by_alias=True, exclude_none=True)
            for item in requests
        ],
        version=_VERSION,
    )
    return [
        TestCaseInfo.model_validate(item) for item in _Page.model_validate(result).value
    ]


def delete_test_case(project_api_call: ApiCall, work_item_id: int) -> None:
    """Delete a Test Case work item permanently.

    The work item API refuses to delete test work items, so this uses the
    Test Management endpoint.

    Note:
        **Not covered by the live test suite.**  Calling this needs the Azure
        DevOps *Test Plans* licence (the "Basic + Test Plans" access level, or
        the "Manage test plans" permission).  The test organisation has no such
        licence (the PAT gets HTTP 403 on ``POST testplan/plans``), so this
        function is only unit-tested against mocked responses, and its
        request/response models follow the Microsoft documentation, not live
        data.

    Args:
        project_api_call: Project-level ADO API call.
        work_item_id: Id of the Test Case work item.
    """
    project_api_call.delete("test", "testcases", work_item_id, version=_VERSION)
