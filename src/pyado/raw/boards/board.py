"""Azure DevOps Work API - board configuration (columns, swimlanes, card settings)."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from enum import StrEnum
from typing import Any

from pydantic import Field

from pyado.raw._core import AdoBaseModel, ApiCall

__all__ = [
    "BoardColumn",
    "BoardColumnType",
    "BoardInfo",
    "BoardRow",
    "CardField",
    "CardSettings",
    "get_board_columns",
    "get_board_rows",
    "get_boards",
    "get_card_settings",
    "put_board_columns",
    "put_board_rows",
    "put_card_settings",
]

_VERSION = "7.1"


class BoardColumnType(StrEnum):
    """Role of a board column."""

    INCOMING = "incoming"
    IN_PROGRESS = "inProgress"
    OUTGOING = "outgoing"


class BoardInfo(AdoBaseModel):
    """A board as listed for a team."""

    id: str
    name: str
    url: str | None = None


class BoardColumn(AdoBaseModel):
    """A board column.

    Attributes:
        id: Column GUID; omit it to create a new column.
        name: Column name.
        item_limit: Work-in-progress limit (``0`` means no limit).
        state_mappings: Work item type name -> state shown in this column.
        is_split: Whether the column is split into doing/done.
        description: Optional column description.
        column_type: Incoming, in-progress or outgoing.
    """

    id: str | None = None
    name: str
    item_limit: int | None = None
    state_mappings: dict[str, str] = Field(default_factory=dict)
    is_split: bool | None = None
    description: str | None = None
    column_type: BoardColumnType


class BoardRow(AdoBaseModel):
    """A board swimlane (the default lane has a null name and colour)."""

    id: str | None = None
    name: str | None = None
    color: str | None = None


class CardField(AdoBaseModel):
    """A field shown on a card."""

    field_identifier: str
    display_format: str | None = None
    show_empty_fields: bool | None = None


class CardSettings(AdoBaseModel):
    """Card layout: work item type name -> fields shown on its cards."""

    cards: dict[str, list[CardField]] = Field(default_factory=dict)


class _BoardResults(AdoBaseModel):
    """Envelope for the list of boards."""

    value: list[BoardInfo] = Field(default_factory=list)


class _ColumnResults(AdoBaseModel):
    """Envelope for the list of columns."""

    value: list[BoardColumn] = Field(default_factory=list)


class _RowResults(AdoBaseModel):
    """Envelope for the list of rows."""

    value: list[BoardRow] = Field(default_factory=list)


def _dump(models: list[Any] | Any) -> Any:
    """Serialise one model or a list of models for a request body.

    Returns:
        JSON-compatible body without ``None`` fields.
    """
    if isinstance(models, list):
        return [_dump(model) for model in models]
    return models.model_dump(mode="json", by_alias=True, exclude_none=True)


def get_boards(team_api: ApiCall) -> list[BoardInfo]:
    """Return all boards visible to the team.

    Args:
        team_api: ApiCall whose URL is ``{org}/{project_id}/{team_id}/_apis``.

    Returns:
        List of boards.
    """
    response = team_api.get("work", "boards", version=_VERSION)
    return _BoardResults.model_validate(response).value


def get_board_columns(team_api: ApiCall, board_id: str) -> list[BoardColumn]:
    """Return the column definitions for a board.

    Args:
        team_api: ApiCall whose URL is ``{org}/{project_id}/{team_id}/_apis``.
        board_id: ADO board GUID or name.

    Returns:
        List of columns.
    """
    response = team_api.get("work", "boards", board_id, "columns", version=_VERSION)
    return _ColumnResults.model_validate(response).value


def put_board_columns(
    team_api: ApiCall,
    board_id: str,
    columns: list[BoardColumn],
) -> list[BoardColumn]:
    """Replace all column definitions on a board.

    Args:
        team_api: ApiCall whose URL is ``{org}/{project_id}/{team_id}/_apis``.
        board_id: ADO board GUID or name.
        columns: Complete list of columns to set (existing ones keep their id).

    Returns:
        Updated list of columns.
    """
    response = team_api.put(
        "work",
        "boards",
        board_id,
        "columns",
        json=_dump(columns),
        version=_VERSION,
    )
    return _ColumnResults.model_validate(response).value


def get_board_rows(team_api: ApiCall, board_id: str) -> list[BoardRow]:
    """Return the swimlane (row) definitions for a board.

    Args:
        team_api: ApiCall whose URL is ``{org}/{project_id}/{team_id}/_apis``.
        board_id: ADO board GUID or name.

    Returns:
        List of swimlanes.
    """
    response = team_api.get("work", "boards", board_id, "rows", version=_VERSION)
    return _RowResults.model_validate(response).value


def put_board_rows(
    team_api: ApiCall,
    board_id: str,
    rows: list[BoardRow],
) -> list[BoardRow]:
    """Replace all swimlane (row) definitions on a board.

    Args:
        team_api: ApiCall whose URL is ``{org}/{project_id}/{team_id}/_apis``.
        board_id: ADO board GUID or name.
        rows: Complete list of swimlanes to set.

    Returns:
        Updated list of swimlanes.
    """
    response = team_api.put(
        "work",
        "boards",
        board_id,
        "rows",
        json=_dump(rows),
        version=_VERSION,
    )
    return _RowResults.model_validate(response).value


def get_card_settings(team_api: ApiCall, board_id: str) -> CardSettings:
    """Return the card settings for a board.

    Args:
        team_api: ApiCall whose URL is ``{org}/{project_id}/{team_id}/_apis``.
        board_id: ADO board GUID or name.

    Returns:
        The card settings.
    """
    response = team_api.get(
        "work", "boards", board_id, "cardsettings", version=_VERSION
    )
    return CardSettings.model_validate(response)


def put_card_settings(
    team_api: ApiCall,
    board_id: str,
    settings: CardSettings,
) -> CardSettings:
    """Replace card settings on a board.

    Args:
        team_api: ApiCall whose URL is ``{org}/{project_id}/{team_id}/_apis``.
        board_id: ADO board GUID or name.
        settings: Card settings to set.

    Returns:
        Updated card settings.
    """
    response = team_api.put(
        "work",
        "boards",
        board_id,
        "cardsettings",
        json=_dump(settings),
        version=_VERSION,
    )
    return CardSettings.model_validate(response)
