"""SecurityNamespace - read and write ACLs of one ADO security namespace."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from typing import TYPE_CHECKING

from pyado import raw
from pyado.raw import (
    AccessControlEntry,
    NamespaceAcl,
    SecurityNamespaceInfo,
)

if TYPE_CHECKING:
    from pyado.oop.organization import Organization

__all__ = ["SecurityNamespace"]


class SecurityNamespace:
    """A security namespace (``Git Repositories``, ``Build``, ``CSS`` ...).

    Obtained from :meth:`Organization.get_security_namespace` or
    :meth:`Organization.iter_security_namespaces`.  The ACL methods work on a
    *token*; the OOP objects expose theirs as ``security_token``
    (:attr:`Repository.security_token`, :attr:`Pipeline.security_token`,
    :attr:`Environment.security_token`, :attr:`Area.security_token`,
    :attr:`Iteration.security_token`).

    Attributes:
        _org: The owning Organization.
        _info: Namespace data from the API.
    """

    def __init__(self, org: "Organization", info: SecurityNamespaceInfo) -> None:
        """Construct a SecurityNamespace wrapper.

        Args:
            org: The Organization this namespace was read from.
            info: Namespace data returned by the API.
        """
        self._org = org
        self._info = info

    @property
    def info(self) -> SecurityNamespaceInfo:
        """Namespace data as returned by the API."""
        return self._info

    @property
    def id(self) -> str:
        """Namespace GUID."""
        return self._info.namespace_id

    @property
    def name(self) -> str:
        """Namespace name."""
        return self._info.name

    @property
    def actions(self) -> dict[str, int]:
        """Permission name -> bit value."""
        return {action.name: action.bit for action in self._info.actions}

    @property
    def org(self) -> "Organization":
        """Organisation this namespace belongs to."""
        return self._org

    def get_acl(
        self, token: str, *, include_extended_info: bool = False
    ) -> NamespaceAcl | None:
        """Return the ACL stored at *token*, including ``inheritPermissions``.

        Args:
            token: Security token (see the ``security_token`` properties).
            include_extended_info: Also fetch effective and inherited bits.

        Returns:
            The ACL, or None if nothing is stored at the token.
        """
        return raw.get_namespace_acl_info(
            self._org.root_api_call,
            self.id,
            token,
            include_extended_info=include_extended_info,
        )

    def set_acl(
        self,
        token: str,
        aces: list[AccessControlEntry],
        *,
        inherit_permissions: bool = True,
    ) -> None:
        """Replace all ACEs at *token* (see :func:`~pyado.raw.post_namespace_acl`).

        Not atomic: two requests are sent; repeating the call repairs a partial
        failure.

        Args:
            token: Security token.
            aces: The complete desired entry list.
            inherit_permissions: Whether the token inherits from its parent.
        """
        raw.post_namespace_acl(
            self._org.root_api_call,
            self.id,
            token,
            aces,
            inherit_permissions=inherit_permissions,
        )

    def delete_acl(self, token: str) -> None:
        """Delete the ACL stored at *token*.

        Args:
            token: Security token.
        """
        raw.delete_namespace_acl(self._org.root_api_call, self.id, token)
