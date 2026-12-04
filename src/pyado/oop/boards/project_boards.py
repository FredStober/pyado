"""ProjectBoards - the Boards section object for a project."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from collections.abc import Iterator
from datetime import date
from typing import TYPE_CHECKING, Any
from uuid import UUID

from pyado import raw
from pyado.oop.boards import _work_item
from pyado.oop.boards.area import Area
from pyado.oop.boards.iteration import Iteration
from pyado.oop.boards.team import Team
from pyado.oop.boards.work_item import WorkItem
from pyado.oop.boards.work_item_type import WorkItemType
from pyado.raw import (
    ClassificationNodeAttributes,
    ClassificationNodeRequest,
    ClassificationNodeUrlType,
    EmailRecipients,
    SprintIterationId,
    SprintIterationInfo,
    SprintIterationTimeframe,
    TeamFieldSettings,
    TeamFieldValue,
    TeamId,
    TestCaseAddRequest,
    TestCaseInfo,
    TestPlanCreateRequest,
    TestPlanId,
    TestPlanInfo,
    TestSuiteCreateRequest,
    TestSuiteId,
    TestSuiteInfo,
    TextFormat,
    WorkItemBatchRequest,
    WorkItemExpand,
    WorkItemField,
    WorkItemFieldName,
    WorkItemId,
    WorkItemMailMessage,
    WorkItemMailRequest,
    WorkItemQuery,
    WorkItemQueryExpand,
    WorkItemRelation,
    WorkItemTypeCategoryInfo,
)

if TYPE_CHECKING:
    from pyado.oop.project import Project


class ProjectBoards:
    """The Boards section of a project.

    Accessed via ``project.boards``.  Exposes all work-item, iteration, area,
    team, and query operations that belong to the ADO Boards section.

    Attributes:
        _project: The owning Project.
    """

    def __init__(self, project: "Project") -> None:
        """Construct a ProjectBoards section.

        Args:
            project: The Project this section belongs to.
        """
        self._project = project

    # ------------------------------------------------------------------
    # Work items
    # ------------------------------------------------------------------

    def get_work_item(self, work_item_id: WorkItemId) -> WorkItem:
        """Return a wrapper for a specific work item.

        Args:
            work_item_id: Numeric ID of the work item.

        Returns:
            WorkItem wrapping the requested work item.
        """
        wi_api_call = raw.get_work_item_api_call(self._project.api_call, work_item_id)
        expand = WorkItemExpand.RELATIONS
        info = raw.get_work_item(wi_api_call, expand=expand)
        return WorkItem(self._project, wi_api_call, info, expand)

    def iter_work_items(self, query: str) -> Iterator[WorkItem]:
        """Iterate over work items matching a WIQL query.

        Args:
            query: WIQL query string.  The ``SELECT`` list determines which
                fields are returned; use ``SELECT [System.Id]`` as a minimum.

        Yields:
            WorkItem for each work item returned by the query.
        """
        refs = raw.post_wiql(self._project.api_call, query)
        ids = [ref.id for ref in refs]
        for info in _work_item.iter_work_item_details(self._project.api_call, ids):
            wi_api_call = raw.get_work_item_api_call(self._project.api_call, info.id)
            yield WorkItem(self._project, wi_api_call, info, WorkItemExpand.RELATIONS)

    def create_work_item(
        self,
        ticket_type: str,
        fields: dict[WorkItemField, Any],
        relations: list[WorkItemRelation] | None = None,
        *,
        multiline_fields_format: dict[WorkItemField, TextFormat] | None = None,
    ) -> WorkItem:
        """Create a new work item in the project.

        Args:
            ticket_type: ADO work item type name (e.g. ``"Task"``,
                ``"Bug"``, ``"User Story"``).
            fields: Mapping of field reference names to values.
                ``"System.WorkItemType"`` must not appear in *fields*; it is
                set automatically from *ticket_type*.
            relations: Optional list of work item relations to add.
            multiline_fields_format: Optional per-field format override
                (``"html"`` or ``"markdown"``).

        Returns:
            WorkItem wrapping the newly created work item.

        Raises:
            ValueError: If *fields* contains ``"System.WorkItemType"``.
        """
        if "System.WorkItemType" in fields:
            err_msg = (
                '"System.WorkItemType" must not appear in fields; '
                "pass the type as the ticket_type argument instead."
            )
            raise ValueError(err_msg)
        all_fields: dict[WorkItemField, Any] = {
            "System.WorkItemType": ticket_type,
            **fields,
        }
        created = _work_item.create_work_item(
            self._project.api_call,
            all_fields,
            relations,
            multiline_fields_format=multiline_fields_format,
        )
        wi_api_call = raw.get_work_item_api_call(self._project.api_call, created.id)
        expand = WorkItemExpand.RELATIONS
        info = raw.get_work_item(wi_api_call, expand=expand)
        return WorkItem(self._project, wi_api_call, info, expand)

    def iter_work_items_by_ids(
        self,
        ids: list[WorkItemId],
        *,
        expand: WorkItemExpand | None = WorkItemExpand.RELATIONS,
    ) -> Iterator[WorkItem]:
        """Iterate over multiple work items by ID using a single API call.

        Prefer this over repeated :meth:`get_work_item` calls when you
        already have a list of IDs.

        Args:
            ids: List of numeric work item IDs to fetch.
            expand: Expand mode controlling which extra data ADO includes
                (default: ``WorkItemExpand.RELATIONS``).  Pass ``None`` to
                fetch fields only.

        Yields:
            WorkItem for each ID, in the same order as *ids*.
        """
        for info in raw.post_work_items_batch(
            self._project.api_call, WorkItemBatchRequest(ids=ids, expand=expand)
        ):
            wi_api_call = raw.get_work_item_api_call(self._project.api_call, info.id)
            yield WorkItem(self._project, wi_api_call, info, expand)

    def list_work_items_by_ids(
        self,
        ids: list[WorkItemId],
        *,
        expand: WorkItemExpand | None = WorkItemExpand.RELATIONS,
    ) -> list[WorkItem]:
        """Fetch multiple work items by ID in a single API call.

        Prefer this over repeated :meth:`get_work_item` calls when you
        already have a list of IDs (e.g. from
        :meth:`~pyado.oop.pipelines.build.Build.iter_work_item_ids`).

        Args:
            ids: List of numeric work item IDs to fetch.
            expand: Expand mode controlling which extra data ADO includes
                (default: ``WorkItemExpand.RELATIONS``).  Pass ``None`` to
                fetch fields only.

        Returns:
            List of WorkItem objects, in the same order as *ids*.
        """
        return list(self.iter_work_items_by_ids(ids, expand=expand))

    def list_work_items(self, query: str) -> list[WorkItem]:
        """Return all work items matching a WIQL query as a list."""
        return list(self.iter_work_items(query))

    def iter_work_items_by_query_id(self, query_id: str) -> Iterator[WorkItem]:
        """Iterate over the work items returned by a saved query.

        Only flat queries are supported (see :func:`pyado.raw.get_wiql_by_id`).

        Args:
            query_id: GUID of the saved query (from :meth:`get_query_tree`).

        Yields:
            WorkItem for each result, in query order.
        """
        refs = raw.get_wiql_by_id(self._project.api_call, query_id)
        yield from self.iter_work_items_by_ids([ref.id for ref in refs])

    def list_work_items_by_query_id(self, query_id: str) -> list[WorkItem]:
        """Return the work items returned by a saved query as a list."""
        return list(self.iter_work_items_by_query_id(query_id))

    def send_mail(
        self,
        subject: str,
        note: str,
        recipients: list[UUID],
        *,
        work_item_ids: list[WorkItemId] | None = None,
        wiql: str | None = None,
        fields: list[str] | None = None,
        cc: list[UUID] | None = None,
    ) -> None:
        """Mail a list of work items through the ADO work item mail service.

        The mail is sent by the authenticated user from a fixed ADO template
        ("... sent you a work item with a note") and lists the selected work
        items in a table below the note.  It cannot be used as a free-form
        mailer.

        Args:
            subject: Mail subject line.
            note: Note shown above the table.  Plain text: newlines are kept
                and URLs are auto-linked, but HTML and markdown are shown
                literally.
            recipients: Identity IDs of the users to mail.  Plaintext e-mail
                addresses are not supported by ADO (HTTP 500).
            work_item_ids: IDs of the work items to list.
            wiql: WIQL query selecting the work items to list; the mail then
                reads "shared a work item query".
            fields: Reference names of the table columns (ID and Title come
                first).  Avoid HTML fields such as ``System.Description``,
                which are flattened to text.
            cc: Identity IDs of carbon-copy recipients.

        Raises:
            ValueError: If neither ``work_item_ids`` nor ``wiql`` is given.
        """
        if not work_item_ids and not wiql:
            msg = "send_mail requires work_item_ids or wiql"
            raise ValueError(msg)
        raw.post_send_mail(
            self._project.api_call,
            WorkItemMailRequest(
                message=WorkItemMailMessage(
                    subject=subject,
                    body=note,
                    to=EmailRecipients(tf_ids=recipients),
                    cc=EmailRecipients(tf_ids=cc or []),
                ),
                ids=work_item_ids or [],
                wiql=wiql or "",
                fields=fields or [WorkItemFieldName.ID, WorkItemFieldName.TITLE],
                project_id=self._project.name,
            ),
        )

    # ------------------------------------------------------------------
    # WIT queries
    # ------------------------------------------------------------------

    def get_query_tree(
        self,
        *,
        depth: int = 2,
        expand: WorkItemQueryExpand = WorkItemQueryExpand.ALL,
    ) -> list[WorkItemQuery]:
        """Return the root-level query folders for the project.

        ADO exposes two root folders - "My Queries" and "Shared Queries".
        Use :meth:`get_query_folder` with a folder's ``id`` to drill into
        a specific folder.

        Args:
            depth: Number of folder levels to expand below the root folders
                (default: 2).
            expand: Which fields to include in the response.

        Returns:
            List of WorkItemQuery objects, one per root folder.
        """
        return raw.get_query_tree(self._project.api_call, depth=depth, expand=expand)

    def get_query_folder(
        self,
        folder_id: str,
        *,
        depth: int = 1,
        expand: WorkItemQueryExpand = WorkItemQueryExpand.ALL,
    ) -> WorkItemQuery:
        """Return a specific query folder by ID.

        Args:
            folder_id: UUID of the query folder.
            depth: Number of folder levels to expand (default: 1).
            expand: Which fields to include in the response.

        Returns:
            WorkItemQuery representing the requested folder.
        """
        return raw.get_query_folder(
            self._project.api_call, folder_id, depth=depth, expand=expand
        )

    # ------------------------------------------------------------------
    # Iterations
    # ------------------------------------------------------------------

    def get_iteration_node(
        self,
        path: str | None = None,
        *,
        depth: int = 1,
    ) -> Iteration:
        """Return the iteration classification node tree for the project.

        Args:
            path: Path within the iteration tree (e.g. ``"Sprint 1"``), or
                ``None`` for the root.
            depth: Number of child levels to fetch below the node (default: 1).

        Returns:
            Iteration wrapping the requested node, with children populated to
            *depth* levels.
        """
        info = raw.get_classification_node(
            self._project.api_call,
            path,
            node_type=ClassificationNodeUrlType.ITERATIONS,
            depth=depth,
        )
        return Iteration(self._project, info)

    def create_iteration(
        self,
        name: str,
        parent_path: str | None = None,
        *,
        start_date: date | None = None,
        finish_date: date | None = None,
    ) -> Iteration:
        """Create a new iteration node under a parent path.

        Args:
            name: Name of the new iteration node.
            parent_path: Path of the parent node within the iteration tree, or
                ``None`` to create at the root.
            start_date: Optional start date for the iteration.
            finish_date: Optional end date for the iteration.

        Returns:
            Iteration wrapping the newly created iteration node.
        """
        attrs = None
        if start_date or finish_date:
            attrs = ClassificationNodeAttributes.model_validate(
                {
                    "startDate": start_date.isoformat() + "T00:00:00Z"
                    if start_date
                    else None,
                    "finishDate": finish_date.isoformat() + "T00:00:00Z"
                    if finish_date
                    else None,
                }
            )
        node = raw.post_classification_node(
            self._project.api_call,
            ClassificationNodeRequest(name=name, attributes=attrs),
            parent_path,
            node_type=ClassificationNodeUrlType.ITERATIONS,
        )
        return Iteration(self._project, node)

    def iter_team_sprint_iterations(
        self,
        team_name: str,
        *,
        timeframe_filter: SprintIterationTimeframe | None = None,
    ) -> Iterator[SprintIterationInfo]:
        """Iterate over sprint iterations for a team.

        Args:
            team_name: Name of the team within this project.
            timeframe_filter: When provided, restricts results to a specific
                timeframe.  ADO only supports
                ``SprintIterationTimeframe.CURRENT``.

        Yields:
            SprintIterationInfo for each sprint iteration.
        """
        yield from raw.iter_sprint_iterations(
            self._project._service.oop_api.make_team_api_call(  # ruff: ignore[private-member-access]
                self._project.name, team_name
            ),
            timeframe_filter=timeframe_filter,
        )

    def list_team_sprint_iterations(
        self,
        team_name: str,
        *,
        timeframe_filter: SprintIterationTimeframe | None = None,
    ) -> list[SprintIterationInfo]:
        """Return sprint iterations for a team as a list."""
        return list(
            self.iter_team_sprint_iterations(
                team_name, timeframe_filter=timeframe_filter
            )
        )

    def add_team_iteration(
        self,
        team_name: str,
        iteration_id: SprintIterationId,
    ) -> None:
        """Assign an existing iteration node to a team.

        Args:
            team_name: Name of the team within this project.
            iteration_id: UUID of the iteration classification node to assign.
        """
        raw.post_team_iteration(
            self._project._service.oop_api.make_team_api_call(  # ruff: ignore[private-member-access]
                self._project.name, team_name
            ),
            iteration_id,
        )

    # ------------------------------------------------------------------
    # Areas
    # ------------------------------------------------------------------

    def get_area_node(
        self,
        path: str | None = None,
        *,
        depth: int = 1,
    ) -> Area:
        """Return the area classification node tree for the project.

        Args:
            path: Path within the area tree (e.g. ``"Team A"``), or ``None``
                for the root.
            depth: Number of child levels to fetch below the node (default: 1).

        Returns:
            Area wrapping the requested node, with children populated to
            *depth* levels.
        """
        info = raw.get_classification_node(
            self._project.api_call,
            path,
            node_type=ClassificationNodeUrlType.AREAS,
            depth=depth,
        )
        return Area(self._project, info)

    def create_area(
        self,
        name: str,
        parent_path: str | None = None,
    ) -> Area:
        """Create a new area node under a parent path.

        Args:
            name: Name of the new area node.
            parent_path: Path of the parent node within the area tree, or
                ``None`` to create at the root.

        Returns:
            Area wrapping the newly created area node.
        """
        node = raw.post_classification_node(
            self._project.api_call,
            ClassificationNodeRequest(name=name),
            parent_path,
            node_type=ClassificationNodeUrlType.AREAS,
        )
        return Area(self._project, node)

    def list_team_field_values(self, team_name: str) -> list[TeamFieldValue]:
        """Return the area-path field configuration for a team.

        Args:
            team_name: Name of the team within this project.

        Returns:
            List of TeamFieldValue entries describing the team's allowed
            area paths.
        """
        return raw.get_team_field_values(
            self._project._service.oop_api.make_team_api_call(  # ruff: ignore[private-member-access]
                self._project.name, team_name
            )
        )

    def get_team_field_settings(self, team_name: str) -> TeamFieldSettings:
        """Return the default area path and assigned area paths for a team.

        Args:
            team_name: Name of the team within this project.

        Returns:
            TeamFieldSettings with ``default_value`` and ``values``.
        """
        return raw.get_team_field_settings(
            self._project._service.oop_api.make_team_api_call(  # ruff: ignore[private-member-access]
                self._project.name, team_name
            )
        )

    # ------------------------------------------------------------------
    # Teams
    # ------------------------------------------------------------------

    def iter_teams(self) -> Iterator[Team]:
        """Iterate over all teams in this project.

        Yields:
            Team for each team in the project.
        """
        for info in raw.iter_teams(self._project.org.api_call, self._project.name):
            yield Team(
                self._project,
                info,
                self._project._service,  # ruff: ignore[private-member-access]
            )

    def get_team(self, name: str) -> Team:
        """Return a specific team by name.

        Args:
            name: Team name (case-sensitive).

        Returns:
            Team wrapping the requested team.
        """
        info = raw.get_team(self._project.org.api_call, self._project.name, name)
        return Team(self._project, info, self._project._service)  # ruff: ignore[private-member-access]

    def get_team_by_id(self, team_id: TeamId) -> Team:
        """Return a specific team by ID.

        Args:
            team_id: Team ID.

        Returns:
            Team wrapping the requested team.
        """
        info = raw.get_team(self._project.org.api_call, self._project.name, team_id)
        return Team(self._project, info, self._project._service)  # ruff: ignore[private-member-access]

    def list_teams(self) -> list[Team]:
        """Return all teams in the project as a list."""
        return list(self.iter_teams())

    # ------------------------------------------------------------------
    # Work item types
    # ------------------------------------------------------------------

    def iter_work_item_types(self) -> Iterator[WorkItemType]:
        """Iterate over all work item type definitions in this project.

        Yields:
            WorkItemType for each work item type definition.
        """
        for info in raw.iter_work_item_types(self._project.api_call):
            yield WorkItemType(self._project, info)

    def list_work_item_types(self) -> list[WorkItemType]:
        """Return all work item type definitions in this project as a list."""
        return list(self.iter_work_item_types())

    def get_work_item_type(self, name: str) -> WorkItemType:
        """Return a specific work item type by display name.

        Args:
            name: Work item type display name (e.g. ``"Bug"``).

        Returns:
            WorkItemType wrapping the requested work item type.

        Raises:
            KeyError: If no work item type with the given name exists.
        """
        for wit in self.iter_work_item_types():
            if wit.name == name:
                return wit
        raise KeyError(name)

    def iter_work_item_type_categories(self) -> Iterator[WorkItemTypeCategoryInfo]:
        """Iterate over work item type category definitions in this project.

        Yields:
            WorkItemTypeCategoryInfo for each category.
        """
        yield from raw.iter_work_item_type_categories(self._project.api_call)

    def list_work_item_type_categories(self) -> list[WorkItemTypeCategoryInfo]:
        """Return all work item type category definitions as a list."""
        return list(self.iter_work_item_type_categories())

    # ------------------------------------------------------------------
    # Test plans
    # ------------------------------------------------------------------

    def iter_test_plans(
        self, *, owner: str | None = None, active_only: bool = False
    ) -> Iterator[TestPlanInfo]:
        """Iterate over the test plans of the project.

        Args:
            owner: Only plans of this owner.
            active_only: Only active plans.

        Yields:
            TestPlanInfo for each plan.
        """
        yield from raw.iter_test_plans(
            self._project.api_call, owner=owner, active_only=active_only
        )

    def list_test_plans(
        self, *, owner: str | None = None, active_only: bool = False
    ) -> list[TestPlanInfo]:
        """Return the test plans of the project as a list."""
        return list(self.iter_test_plans(owner=owner, active_only=active_only))

    def get_test_plan(self, plan_id: TestPlanId) -> TestPlanInfo:
        """Return one test plan.

        Args:
            plan_id: Numeric plan id.

        Returns:
            TestPlanInfo of the plan.
        """
        return raw.get_test_plan(self._project.api_call, plan_id)

    def iter_test_suites(
        self, plan_id: TestPlanId, *, as_tree: bool = False
    ) -> Iterator[TestSuiteInfo]:
        """Iterate over the test suites of a plan.

        Args:
            plan_id: Numeric plan id.
            as_tree: Return the suites nested through ``children``.

        Yields:
            TestSuiteInfo for each suite.
        """
        yield from raw.iter_test_suites(
            self._project.api_call, plan_id, as_tree=as_tree
        )

    def list_test_suites(
        self, plan_id: TestPlanId, *, as_tree: bool = False
    ) -> list[TestSuiteInfo]:
        """Return the test suites of a plan as a list."""
        return list(self.iter_test_suites(plan_id, as_tree=as_tree))

    def iter_test_cases(
        self, plan_id: TestPlanId, suite_id: TestSuiteId
    ) -> Iterator[TestCaseInfo]:
        """Iterate over the test cases of a suite.

        Args:
            plan_id: Numeric plan id.
            suite_id: Numeric suite id.

        Yields:
            TestCaseInfo for each test case.
        """
        yield from raw.iter_test_cases(self._project.api_call, plan_id, suite_id)

    def list_test_cases(
        self, plan_id: TestPlanId, suite_id: TestSuiteId
    ) -> list[TestCaseInfo]:
        """Return the test cases of a suite as a list."""
        return list(self.iter_test_cases(plan_id, suite_id))

    def create_test_plan(self, request: TestPlanCreateRequest) -> TestPlanInfo:
        """Create a test plan (needs the Test Plans access level).

        Note:
            **Not covered by the live test suite.**  Needs the Azure DevOps
            *Test Plans* licence, which the test organisation does not have;
            see :func:`pyado.raw.post_test_plan`.

        Args:
            request: Plan name, paths and dates.

        Returns:
            TestPlanInfo of the new plan including its root suite.
        """
        return raw.post_test_plan(self._project.api_call, request)

    def delete_test_plan(self, plan_id: TestPlanId) -> None:
        """Delete a test plan together with its suites.

        Note:
            **Not covered by the live test suite.**  Needs the Azure DevOps
            *Test Plans* licence, which the test organisation does not have;
            see :func:`pyado.raw.delete_test_plan`.

        Args:
            plan_id: Numeric plan id.
        """
        raw.delete_test_plan(self._project.api_call, plan_id)

    def create_test_suite(
        self, plan_id: TestPlanId, request: TestSuiteCreateRequest
    ) -> TestSuiteInfo:
        """Create a test suite in a plan.

        Note:
            **Not covered by the live test suite.**  Needs the Azure DevOps
            *Test Plans* licence, which the test organisation does not have;
            see :func:`pyado.raw.post_test_suite`.

        Args:
            plan_id: Numeric plan id.
            request: Suite type, name and parent suite.

        Returns:
            TestSuiteInfo of the new suite.
        """
        return raw.post_test_suite(self._project.api_call, plan_id, request)

    def delete_test_suite(self, plan_id: TestPlanId, suite_id: TestSuiteId) -> None:
        """Delete a test suite.

        Note:
            **Not covered by the live test suite.**  Needs the Azure DevOps
            *Test Plans* licence, which the test organisation does not have;
            see :func:`pyado.raw.delete_test_suite`.

        Args:
            plan_id: Numeric plan id.
            suite_id: Numeric suite id.
        """
        raw.delete_test_suite(self._project.api_call, plan_id, suite_id)

    def add_test_cases(
        self,
        plan_id: TestPlanId,
        suite_id: TestSuiteId,
        requests: list[TestCaseAddRequest],
    ) -> list[TestCaseInfo]:
        """Add existing Test Case work items to a static suite.

        Note:
            **Not covered by the live test suite.**  Needs the Azure DevOps
            *Test Plans* licence, which the test organisation does not have;
            see :func:`pyado.raw.post_test_cases`.

        Args:
            plan_id: Numeric plan id.
            suite_id: Numeric suite id.
            requests: One item per Test Case work item.

        Returns:
            TestCaseInfo for every added test case.
        """
        return raw.post_test_cases(self._project.api_call, plan_id, suite_id, requests)
