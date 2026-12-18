"""Shared helpers for classification node (area / iteration) operations."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from typing import TYPE_CHECKING

from pyado import raw
from pyado.raw import ClassificationNodeUrlType

if TYPE_CHECKING:
    from pyado.oop.project import Project

__all__: list[str] = []

# ADO sometimes includes the tree-root type segment ("Area" or "Iteration")
# as the second path component for nodes created at the root of the tree.
# The raw API expects a path relative to the type root, so this segment must
# be skipped when present.
_TYPE_SEGMENTS: frozenset[str] = frozenset({"Area", "Iteration"})


def _relative_path(full_path: str | None) -> str | None:
    r"""Strip the leading project-name prefix from a classification node path.

    ADO returns paths like ``"\\\\ProjectName\\\\Team A"`` or, for nodes
    created at the type root, ``"\\\\ProjectName\\\\Area\\\\Team A"``.
    The raw API expects only the relative portion, e.g. ``"Team A"``; nested
    nodes are joined with ``/``, the URL separator.

    Args:
        full_path: Full path string from the API response, or None.

    Returns:
        Relative path with ``/`` separators (``"Release/Sprint 1"``), or None for
        a root node.
    """
    if not full_path:
        return None
    parts = full_path.lstrip("\\").split("\\")
    # parts[0] is the project name.  parts[1] may be the tree-type root
    # segment ("Area" or "Iteration") that ADO includes in the full path for
    # nodes created at the tree root.  Skip it when present so the returned
    # path matches what the raw API URL expects.
    start = 2 if len(parts) > 1 and parts[1] in _TYPE_SEGMENTS else 1
    relative = "/".join(parts[start:])
    return relative or None


def _security_token(
    project: "Project",
    node_type: ClassificationNodeUrlType,
    relative_path: str | None,
    identifier: str | None,
) -> str:
    """Build the security token of a classification node.

    The token chains the GUID of every node from the tree root down to the
    node itself, so one request per ancestor is needed.

    Args:
        project: The project the node belongs to.
        node_type: Areas or iterations tree.
        relative_path: Path of the node relative to the tree root, or None for
            the root.
        identifier: GUID of the node itself.

    Returns:
        The token for the ``CSS`` (areas) or ``Iteration`` namespace.

    Raises:
        ValueError: If ADO did not report a GUID for the node or an ancestor.
    """
    guids: list[str | None] = [
        raw.get_classification_node(
            project.api_call, None, node_type=node_type
        ).identifier
    ]
    if relative_path:
        parts = relative_path.replace("\\", "/").split("/")
        guids.extend(
            raw.get_classification_node(
                project.api_call, "/".join(parts[:end]), node_type=node_type
            ).identifier
            for end in range(1, len(parts))
        )
        guids.append(identifier)
    known = [guid for guid in guids if guid]
    if len(known) != len(guids):
        message = f"ADO reported no GUID for a node on the path {relative_path!r}"
        raise ValueError(message)
    return raw.make_classification_node_token(*known)
