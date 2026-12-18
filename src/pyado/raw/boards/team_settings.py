"""Azure DevOps Work API - team settings, iterations, and field values."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from enum import StrEnum

from pydantic import Field

from pyado.raw._core import AdoBaseModel, ApiCall
from pyado.raw.boards.work_item import (
    SprintIterationInfo,
    TeamFieldSettings,
    iter_sprint_iterations,
)

__all__ = [
    "BugsBehavior",
    "TeamIterationRef",
    "TeamSettings",
    "TeamSettingsPatch",
    "WorkingDay",
    "get_team_iterations",
    "get_team_settings",
    "patch_team_field_values",
    "patch_team_settings",
]

_VERSION = "7.1"


class BugsBehavior(StrEnum):
    """Where bugs appear on the team's backlogs."""

    OFF = "off"
    AS_REQUIREMENTS = "asRequirements"
    AS_TASKS = "asTasks"


class WorkingDay(StrEnum):
    """Day of the week."""

    MONDAY = "monday"
    TUESDAY = "tuesday"
    WEDNESDAY = "wednesday"
    THURSDAY = "thursday"
    FRIDAY = "friday"
    SATURDAY = "saturday"
    SUNDAY = "sunday"


class TeamIterationRef(AdoBaseModel):
    """Reference to an iteration node, as used in team settings."""

    id: str
    name: str | None = None
    path: str | None = None
    url: str | None = None


class TeamSettings(AdoBaseModel):
    """Team settings of the Work API.

    Attributes:
        backlog_iteration: Root iteration of the team's backlog.
        bugs_behavior: Where bugs are shown.
        working_days: Days counted as working days.
        backlog_visibilities: Backlog level (category reference name) ->
            whether it is shown.
        default_iteration: Iteration new work items get when the macro does
            not apply.
        default_iteration_macro: e.g. ``@currentIteration``.
        url: Resource URL.
    """

    backlog_iteration: TeamIterationRef | None = None
    bugs_behavior: BugsBehavior | None = None
    working_days: list[WorkingDay] = Field(default_factory=list)
    backlog_visibilities: dict[str, bool] = Field(default_factory=dict)
    default_iteration: TeamIterationRef | None = None
    default_iteration_macro: str | None = None
    url: str | None = None


class TeamSettingsPatch(AdoBaseModel):
    """Partial update of team settings; unassigned fields are not sent.

    A field assigned ``None`` explicitly is sent as ``null`` (clears it).

    Attributes:
        backlog_iteration: GUID of the new backlog root iteration.
        bugs_behavior: Where bugs are shown.
        working_days: Days counted as working days.
        backlog_visibilities: Backlog level -> shown.
        default_iteration: Iteration GUID or path.
        default_iteration_macro: e.g. ``@currentIteration``.
    """

    backlog_iteration: str | None = None
    bugs_behavior: BugsBehavior | None = None
    working_days: list[WorkingDay] | None = None
    backlog_visibilities: dict[str, bool] | None = None
    default_iteration: str | None = None
    default_iteration_macro: str | None = None


def get_team_settings(team_api: ApiCall) -> TeamSettings:
    """Return the team settings for the given team.

    Args:
        team_api: ApiCall whose URL is ``{org}/{project_id}/{team_id}/_apis``.

    Returns:
        The team settings.
    """
    response = team_api.get("work", "teamsettings", version=_VERSION)
    return TeamSettings.model_validate(response)


def patch_team_settings(team_api: ApiCall, patch: TeamSettingsPatch) -> TeamSettings:
    """Update team settings via PATCH.

    Args:
        team_api: ApiCall whose URL is ``{org}/{project_id}/{team_id}/_apis``.
        patch: Fields to change; unassigned fields are left alone.

    Returns:
        Updated team settings.
    """
    response = team_api.patch(
        "work",
        "teamsettings",
        json=patch.model_dump(mode="json", by_alias=True, exclude_unset=True),
        version=_VERSION,
    )
    return TeamSettings.model_validate(response)


def get_team_iterations(team_api: ApiCall) -> list[SprintIterationInfo]:
    """Return the list of iterations the team subscribes to.

    Same endpoint as :func:`~pyado.raw.iter_sprint_iterations`, without the
    timeframe filter.

    Args:
        team_api: ApiCall whose URL is ``{org}/{project_id}/{team_id}/_apis``.

    Returns:
        The subscribed iterations.
    """
    return list(iter_sprint_iterations(team_api))


def patch_team_field_values(
    team_api: ApiCall,
    settings: TeamFieldSettings,
) -> TeamFieldSettings:
    """Update team field values (area-path assignments) via PATCH.

    Args:
        team_api: ApiCall whose URL is ``{org}/{project_id}/{team_id}/_apis``.
        settings: Default area path and the full list of assigned paths.

    Returns:
        Updated TeamFieldSettings from the ADO Work API.
    """
    result = team_api.patch(
        "work",
        "teamsettings",
        "teamfieldvalues",
        json=settings.model_dump(by_alias=True, mode="json"),
        version=_VERSION,
    )
    return TeamFieldSettings.model_validate(result)
