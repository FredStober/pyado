"""OOP wrapper for Azure DevOps team resources."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from collections.abc import Iterator
from typing import TYPE_CHECKING

from pyado import raw
from pyado.oop.overview.dashboard import Dashboard
from pyado.raw import (
    ApiCall,
    BoardColumn,
    BoardInfo,
    BoardRow,
    CardSettings,
    DashboardId,
    SprintIterationId,
    SprintIterationInfo,
    SprintIterationTimeframe,
    TeamFieldSettings,
    TeamFieldValue,
    TeamMember,
    TeamSettings,
    TeamSettingsPatch,
)
from pyado.raw.boards.team import TeamInfo

if TYPE_CHECKING:
    from pyado.oop.organization import Organization
    from pyado.oop.project import Project
    from pyado.oop.service import AzureDevOpsService

__all__ = ["Team"]


class Team:
    """An Azure DevOps team within a project.

    Wraps a single ADO team and exposes its properties.  Instances are
    obtained from :meth:`Project.iter_teams` or :meth:`Project.get_team`.

    The :attr:`api_call` property returns a team-level call suitable for
    raw functions such as :func:`~pyado.raw.get_team_field_values` and
    :func:`~pyado.raw.post_team_iteration`.

    Attributes:
        _project: The Project this team belongs to.
        _info: TeamInfo data returned by the API.
    """

    def __init__(
        self,
        project: "Project",
        info: TeamInfo,
        service: "AzureDevOpsService",
    ) -> None:
        """Construct a Team wrapper.

        Args:
            project: The Project this team belongs to.
            info: TeamInfo returned by the ADO teams endpoint.
            service: The owning AzureDevOpsService (for API call construction).
        """
        self._project = project
        self._id = info.id
        self._name = info.name
        self._info: TeamInfo | None = info
        self._service = service

    @property
    def info(self) -> TeamInfo:
        """Full team data as returned by the API."""
        if self._info is None:
            self._info = raw.get_team(
                self._project.org.api_call, self._project.name, self._id
            )
        return self._info

    @property
    def id(self) -> str:
        """Team UUID string."""
        return self._id

    @property
    def name(self) -> str:
        """Team name."""
        return self._name

    @property
    def api_call(self) -> ApiCall:
        """Team-level API call for use with raw teamsettings functions.

        ADO team-scoped endpoints use the URL form
        ``{org}/{project}/{team}/_apis/...``, so the team name must sit
        *before* ``/_apis``, not after it.
        """
        return self._service.oop_api.make_team_api_call(self._project.name, self._name)

    @property
    def project(self) -> "Project":
        """Project this team belongs to - zero-cost."""
        return self._project

    @property
    def org(self) -> "Organization":
        """Organisation this team belongs to - zero-cost."""
        return self._project.org

    # ------------------------------------------------------------------
    # Refresh
    # ------------------------------------------------------------------

    def refresh(self) -> None:
        """Discard cached team info.

        The next access to :attr:`info` re-fetches from the API.
        """
        self._info = None

    # ------------------------------------------------------------------
    # Sprint iterations
    # ------------------------------------------------------------------

    def iter_sprint_iterations(
        self,
        *,
        timeframe_filter: SprintIterationTimeframe | None = None,
    ) -> Iterator[SprintIterationInfo]:
        """Iterate over sprint iterations for this team.

        Args:
            timeframe_filter: When provided, restricts results to a specific
                timeframe.  ADO only supports
                ``SprintIterationTimeframe.CURRENT``.

        Yields:
            SprintIterationInfo for each sprint iteration.
        """
        yield from raw.iter_sprint_iterations(
            self.api_call, timeframe_filter=timeframe_filter
        )

    def list_field_values(self) -> list[TeamFieldValue]:
        """Return the area-path field configuration for this team.

        Returns:
            List of TeamFieldValue entries describing the team's allowed
            area paths.
        """
        return raw.get_team_field_values(self.api_call)

    def get_field_settings(self) -> TeamFieldSettings:
        """Return the team's default area path and all assigned area paths.

        Returns:
            TeamFieldSettings with ``default_value`` and ``values``.
        """
        return raw.get_team_field_settings(self.api_call)

    def set_field_settings(self, settings: TeamFieldSettings) -> TeamFieldSettings:
        """Replace the team's default area path and assigned area paths.

        Args:
            settings: Desired area-path configuration.

        Returns:
            The configuration as stored by ADO.
        """
        return raw.patch_team_field_values(self.api_call, settings)

    def add_iteration(self, iteration_id: SprintIterationId) -> None:
        """Assign an existing iteration node to this team.

        Args:
            iteration_id: UUID of the iteration classification node to assign.
        """
        raw.post_team_iteration(self.api_call, iteration_id)

    def remove_iteration(self, iteration_id: SprintIterationId) -> None:
        """Remove an iteration from this team's sprint backlog.

        Args:
            iteration_id: UUID of the iteration classification node to remove.
        """
        raw.delete_team_iteration(self.api_call, iteration_id)

    # ------------------------------------------------------------------
    # Settings and boards
    # ------------------------------------------------------------------

    def get_settings(self) -> TeamSettings:
        """Return the team settings (bugs behaviour, working days, ...).

        Returns:
            The current :class:`~pyado.raw.TeamSettings`.
        """
        return raw.get_team_settings(self.api_call)

    def update_settings(self, patch: TeamSettingsPatch) -> TeamSettings:
        """Change team settings; fields left as ``None`` are not touched.

        Args:
            patch: The fields to change.

        Returns:
            The settings as stored by ADO.
        """
        return raw.patch_team_settings(self.api_call, patch)

    def list_boards(self) -> list[BoardInfo]:
        """Return the boards (one per backlog level) of this team."""
        return raw.get_boards(self.api_call)

    def get_board_columns(self, board: str) -> list[BoardColumn]:
        """Return the columns of a board.

        Args:
            board: Board id or name (e.g. ``"Stories"``).

        Returns:
            The board's columns.
        """
        return raw.get_board_columns(self.api_call, board)

    def set_board_columns(
        self, board: str, columns: list[BoardColumn]
    ) -> list[BoardColumn]:
        """Replace all columns of a board.

        Args:
            board: Board id or name.
            columns: The complete column list; keep the ``id`` of existing ones.

        Returns:
            The columns as stored by ADO.
        """
        return raw.put_board_columns(self.api_call, board, columns)

    def get_board_rows(self, board: str) -> list[BoardRow]:
        """Return the swimlanes of a board.

        Args:
            board: Board id or name.

        Returns:
            The board's swimlanes.
        """
        return raw.get_board_rows(self.api_call, board)

    def set_board_rows(self, board: str, rows: list[BoardRow]) -> list[BoardRow]:
        """Replace all swimlanes of a board.

        Args:
            board: Board id or name.
            rows: The complete swimlane list.

        Returns:
            The swimlanes as stored by ADO.
        """
        return raw.put_board_rows(self.api_call, board, rows)

    def get_card_settings(self, board: str) -> CardSettings:
        """Return the card layout of a board.

        Args:
            board: Board id or name.

        Returns:
            The board's card settings.
        """
        return raw.get_card_settings(self.api_call, board)

    def set_card_settings(self, board: str, settings: CardSettings) -> CardSettings:
        """Replace the card layout of a board.

        Args:
            board: Board id or name.
            settings: The new card settings.

        Returns:
            The card settings as stored by ADO.
        """
        return raw.put_card_settings(self.api_call, board, settings)

    # ------------------------------------------------------------------
    # Members
    # ------------------------------------------------------------------

    def iter_members(self) -> Iterator[TeamMember]:
        """Iterate over all members of this team.

        Yields:
            :class:`~pyado.raw.TeamMember` for each team member.
        """
        yield from raw.iter_team_members(
            self._project.org.api_call, self._project.name, self._id
        )

    def list_sprint_iterations(
        self,
        *,
        timeframe_filter: SprintIterationTimeframe | None = None,
    ) -> list[SprintIterationInfo]:
        """Return all sprint iterations for this team as a list."""
        return list(self.iter_sprint_iterations(timeframe_filter=timeframe_filter))

    def list_members(self) -> list[TeamMember]:
        """Return all members of this team as a list."""
        return list(self.iter_members())

    # ------------------------------------------------------------------
    # Dashboards
    # ------------------------------------------------------------------

    def iter_dashboards(self) -> Iterator[Dashboard]:
        """Iterate over all dashboards for this team.

        Yields:
            Dashboard for each dashboard belonging to this team.
        """
        for info in raw.iter_dashboards(self.api_call):
            yield Dashboard(self, info, detailed=False)

    def list_dashboards(self) -> list[Dashboard]:
        """Return all dashboards for this team as a list."""
        return list(self.iter_dashboards())

    def get_dashboard(self, dashboard_id: DashboardId) -> Dashboard:
        """Return a specific dashboard by ID.

        Args:
            dashboard_id: UUID of the dashboard.

        Returns:
            Dashboard wrapping the requested dashboard.
        """
        api = raw.get_dashboard_api_call(self.api_call, dashboard_id)
        info = raw.get_dashboard(api)
        return Dashboard(self, info)
