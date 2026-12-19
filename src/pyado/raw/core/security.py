# Copyright (c) 2023, Fred Stober
"""Generic ADO security namespace ACL API wrappers."""

from collections.abc import Iterator
from typing import Any
from uuid import UUID

from pydantic import Field

from pyado.raw._core import (
    _ADO_URL_ADAPTER,
    AdoBaseModel,
    ApiCall,
    _batches,
    check_org_name,
)

__all__ = [
    "AccessControlEntry",
    "AceExtendedInfo",
    "NamespaceAcl",
    "SecurityNamespaceAction",
    "SecurityNamespaceInfo",
    "delete_namespace_acl",
    "get_identities_by_descriptor",
    "get_identities_by_subject_descriptor",
    "get_namespace_acl",
    "get_namespace_acl_info",
    "get_namespace_actions",
    "get_namespace_names",
    "iter_security_namespaces",
    "make_build_token",
    "make_classification_node_token",
    "make_environment_token",
    "make_git_repo_token",
    "parse_classification_node_token",
    "post_namespace_acl",
]

_CLASSIFICATION_NODE_PREFIX = "vstfs:///Classification/Node/"


class AceExtendedInfo(AdoBaseModel):
    """Effective and inherited permission bits (``includeExtendedInfo``)."""

    effective_allow: int | None = None
    effective_deny: int | None = None
    inherited_allow: int | None = None
    inherited_deny: int | None = None


class AccessControlEntry(AdoBaseModel):
    """A single access control entry granting or denying permissions."""

    descriptor: str
    allow: int = 0
    deny: int = 0
    extended_info: AceExtendedInfo | None = None


class NamespaceAcl(AdoBaseModel):
    """The ACL stored at one security token.

    Attributes:
        token: The security token.
        inherit_permissions: Whether the token inherits from its parent.
        aces: The entries set directly at this token.
    """

    token: str
    inherit_permissions: bool = True
    aces: list[AccessControlEntry] = Field(default_factory=list)


class _AclContainer(AdoBaseModel):
    value: list[dict[str, Any]]


def _to_pascal(name: str) -> str:
    """Normalise an ADO action name to PascalCase.

    Action names are already PascalCase in most namespaces (git, build).
    The project namespace uses UPPER_SNAKE_CASE - this function converts
    those to PascalCase so all namespaces share one consistent convention.

    Args:
        name: Action name as returned by the ADO namespace definition API.

    Returns:
        Name normalised to PascalCase for use in Terraform config.

    Examples:
        GenericRead       -> GenericRead   (unchanged)
        ForcePush         -> ForcePush     (unchanged)
        GENERIC_READ      -> GenericRead
        WORK_ITEM_DELETE  -> WorkItemDelete
        DELETE            -> Delete
    """
    if "_" not in name:
        return name
    return "".join(word.capitalize() for word in name.split("_"))


class SecurityNamespaceAction(AdoBaseModel):
    """One permission bit of a security namespace."""

    bit: int
    name: str
    display_name: str | None = None


class SecurityNamespaceInfo(AdoBaseModel):
    """A security namespace and the permission bits it defines."""

    namespace_id: str
    name: str
    display_name: str | None = None
    separator_value: str | None = None
    read_permission: int | None = None
    write_permission: int | None = None
    actions: list[SecurityNamespaceAction] = Field(default_factory=list)


class _NamespaceResults(AdoBaseModel):
    value: list[SecurityNamespaceInfo] = Field(default_factory=list)


def iter_security_namespaces(org_api: ApiCall) -> Iterator[SecurityNamespaceInfo]:
    """Iterate over all security namespaces of the organisation.

    Args:
        org_api: Organisation-scoped ApiCall.

    Yields:
        SecurityNamespaceInfo for each namespace.
    """
    response = org_api.get("_apis", "securitynamespaces", version="7.1")
    yield from _NamespaceResults.model_validate(response or {}).value


def get_namespace_names(org_api: ApiCall) -> dict[str, str]:
    """Return a case-insensitive name-to-GUID map for all security namespaces.

    Args:
        org_api: Organisation-scoped ApiCall.

    Returns:
        Dict mapping lowercased namespace name to its GUID string.
    """
    response = org_api.get("_apis", "securitynamespaces", version="7.1")
    result = {}
    for ns in (response or {}).get("value", []):
        name = ns.get("name")
        guid = ns.get("namespaceId")
        if name and guid:
            result[name.lower()] = guid
    return result


def get_namespace_actions(
    org_api: ApiCall,
    namespace_id: str,
) -> dict[str, int]:
    """Return a name-to-bit mapping for an ADO security namespace.

    Action names are normalised to UPPER_SNAKE_CASE so that the same
    convention applies regardless of the namespace (git uses PascalCase
    while project uses UPPER_SNAKE already).

    Args:
        org_api: Organisation-scoped ApiCall.
        namespace_id: Security namespace GUID.

    Returns:
        Dict mapping UPPER_SNAKE_CASE action name to its integer bit value.
    """
    response = org_api.get(
        "_apis",
        "securitynamespaces",
        namespace_id,
        version="7.1",
    )
    ns_list = (response or {}).get("value", [])
    if not ns_list:
        return {}
    return {
        _to_pascal(action["name"]): action["bit"]
        for action in ns_list[0].get("actions", [])
    }


def get_identities_by_subject_descriptor(
    org_api: ApiCall,
    subject_descriptors: list[str],
) -> dict[str, str]:
    """Resolve subject descriptors to storage-key format.

    The ``accesscontrollists`` POST API requires the
    ``Microsoft.TeamFoundation.Identity;S-1-9-...`` storage-key format, not
    the human-readable ``aadgp.``/``aad.``/``vssgp.`` subject-descriptor
    format used everywhere else.

    Args:
        org_api: Organisation-scoped ApiCall (used to derive the vssps URL).
        subject_descriptors: List of subject descriptors to resolve.

    Returns:
        Dict mapping each subject descriptor to its storage-key descriptor.
        Unresolvable descriptors are omitted.
    """
    if not subject_descriptors:
        return {}
    vssps = _vssps_api(org_api)
    result: dict[str, str] = {}
    for batch in _batches(subject_descriptors):
        response = vssps.get(
            "_apis",
            "identities",
            parameters={"subjectDescriptors": ",".join(batch)},
            version="7.1",
        )
        for item in (response or {}).get("value") or []:
            if item and item.get("subjectDescriptor") and item.get("descriptor"):
                result[item["subjectDescriptor"]] = item["descriptor"]
    return result


def get_identities_by_descriptor(
    org_api: ApiCall,
    storage_keys: list[str],
) -> dict[str, str]:
    """Resolve storage-key descriptors to subject-descriptor format.

    Converts the ``Microsoft.TeamFoundation.Identity;S-1-9-...`` format
    returned by ``accesscontrollists`` GET back to the ``aadgp.``/``aad.``/
    ``vssgp.`` subject-descriptor format for Terraform state.

    Args:
        org_api: Organisation-scoped ApiCall (used to derive the vssps URL).
        storage_keys: List of storage-key descriptors to resolve.

    Returns:
        Dict mapping each storage-key descriptor to its subject descriptor.
        Unresolvable keys are omitted.
    """
    if not storage_keys:
        return {}
    vssps = _vssps_api(org_api)
    result: dict[str, str] = {}
    for batch in _batches(storage_keys):
        response = vssps.get(
            "_apis",
            "identities",
            parameters={"descriptors": ",".join(batch)},
            version="7.1",
        )
        for item in (response or {}).get("value") or []:
            if item and item.get("descriptor") and item.get("subjectDescriptor"):
                result[item["descriptor"]] = item["subjectDescriptor"]
    return result


def get_namespace_acl_info(
    org_api: ApiCall,
    namespace_id: str,
    token: str,
    *,
    include_extended_info: bool = False,
) -> NamespaceAcl | None:
    """Return the ACL stored at a security token, including inheritance.

    Args:
        org_api: Organisation-scoped ApiCall (https://dev.azure.com/{org}).
        namespace_id: Security namespace GUID.
        token: ADO security token string.
        include_extended_info: Also fetch effective and inherited bits for
            every entry (``AccessControlEntry.extended_info``).

    Returns:
        The ACL with its ``inherit_permissions`` flag, or None if nothing is
        stored at the token.
    """
    response = org_api.get(
        "_apis",
        "accesscontrollists",
        namespace_id,
        parameters={
            "token": token,
            "includeExtendedInfo": "true" if include_extended_info else "false",
        },
        version="7.1",
    )
    if not response:
        return None
    acls = _AclContainer.model_validate(response).value
    if not acls:
        return None
    acl = acls[0]
    return NamespaceAcl(
        token=acl.get("token", token),
        inherit_permissions=acl.get("inheritPermissions", True),
        aces=[
            AccessControlEntry.model_validate(entry)
            for entry in (acl.get("acesDictionary") or {}).values()
        ],
    )


def get_namespace_acl(
    org_api: ApiCall,
    namespace_id: str,
    token: str,
) -> list[AccessControlEntry]:
    """Return all ACEs for a security namespace token.

    Use :func:`get_namespace_acl_info` when the ``inheritPermissions`` flag
    is needed as well.

    Args:
        org_api: Organisation-scoped ApiCall (https://dev.azure.com/{org}).
        namespace_id: Security namespace GUID.
        token: ADO security token string.

    Returns:
        List of AccessControlEntry; empty if the token has no ACL.
    """
    acl = get_namespace_acl_info(org_api, namespace_id, token)
    return [] if acl is None else acl.aces


def post_namespace_acl(
    org_api: ApiCall,
    namespace_id: str,
    token: str,
    aces: list[AccessControlEntry],
    *,
    inherit_permissions: bool = True,
) -> None:
    """Replace all ACEs at a security namespace token (exclusive, merge=false).

    This is **not atomic**: it sends two requests.  If the second one fails
    the ACL has been replaced but ADO's enforcement cache has not been
    invalidated; calling this function again with the same arguments repairs
    that (both steps are idempotent).  Writes via two API paths to ensure both
    correctness and enforcement:

    1. ``accesscontrollists`` (bulk replace) - atomically replaces the entire
       ACL at the token, removing stale ACEs and setting ``inheritPermissions``.
    2. ``accesscontrolentries`` (per-ACE update) - re-writes each ACE through
       the per-entry endpoint, which triggers ADO's enforcement-cache
       invalidation.  The ``accesscontrollists`` endpoint alone does not
       trigger this invalidation, causing permissions to appear as "Not set"
       in the ADO UI and to not be enforced despite being stored correctly.

    Args:
        org_api: Organisation-scoped ApiCall.
        namespace_id: Security namespace GUID.
        token: ADO security token string.
        aces: Complete desired ACE list - any ACE not listed is removed.
        inherit_permissions: Whether child tokens inherit from this token.
    """
    org_api.post(
        "_apis",
        "accesscontrollists",
        namespace_id,
        parameters={"merge": "false"},
        version="7.1",
        json={
            "value": [
                {
                    "token": token,
                    "inheritPermissions": inherit_permissions,
                    "acesDictionary": {
                        ace.descriptor: {
                            "descriptor": ace.descriptor,
                            "allow": ace.allow,
                            "deny": ace.deny,
                        }
                        for ace in aces
                    },
                }
            ],
        },
    )
    if not aces:
        return
    org_api.post(
        "_apis",
        "accesscontrolentries",
        namespace_id,
        version="7.1",
        json={
            "token": token,
            "merge": False,
            "accessControlEntries": [
                {
                    "descriptor": ace.descriptor,
                    "allow": ace.allow,
                    "deny": ace.deny,
                }
                for ace in aces
            ],
        },
    )


def delete_namespace_acl(
    org_api: ApiCall,
    namespace_id: str,
    token: str,
) -> None:
    """Delete the entire ACL entry at a security namespace token.

    Args:
        org_api: Organisation-scoped ApiCall.
        namespace_id: Security namespace GUID.
        token: ADO security token string.
    """
    org_api.delete(
        "_apis",
        "accesscontrollists",
        namespace_id,
        parameters={"tokens": token, "recurse": "false"},
        version="7.1",
    )


def _vssps_api(org_api: ApiCall) -> ApiCall:
    """Derive a vssps-scoped ApiCall from an org-scoped ApiCall.

    Args:
        org_api: ApiCall with URL ``https://dev.azure.com/{org}``.

    Returns:
        ApiCall targeting ``https://vssps.dev.azure.com/{org}``.
    """
    url = org_api.url.unicode_string().rstrip("/")
    org_name = url.split("/")[-1]
    return ApiCall(
        session=org_api.session,
        url=_ADO_URL_ADAPTER.validate_python(
            f"https://vssps.dev.azure.com/{check_org_name(org_name)}"
        ),
    )


def _join_token(*parts: str | int | UUID | None) -> str:
    """Join leading non-empty parts with ``/``, stopping at the first None.

    Returns:
        The joined token string.
    """
    kept: list[str] = []
    for part in parts:
        if part is None:
            break
        kept.append(str(part))
    return "/".join(kept)


def make_git_repo_token(
    project_id: str | UUID,
    repo_id: str | UUID | None = None,
) -> str:
    """Build a "Git Repositories" namespace security token.

    Args:
        project_id: Project GUID.
        repo_id: Repository GUID; omit for the project-wide token.

    Returns:
        ``repoV2/{project_id}`` or ``repoV2/{project_id}/{repo_id}``.
    """
    return _join_token("repoV2", project_id, repo_id)


def make_build_token(
    project_id: str | UUID,
    definition_id: str | int | None = None,
) -> str:
    """Build a "Build" namespace security token.

    Args:
        project_id: Project GUID.
        definition_id: Build definition ID; omit for the project-wide token.

    Returns:
        ``{project_id}`` or ``{project_id}/{definition_id}``.
    """
    return _join_token(project_id, definition_id)


def make_environment_token(
    project_id: str | UUID,
    environment_id: str | int | None = None,
) -> str:
    """Build an "Environment" namespace security token.

    Args:
        project_id: Project GUID.
        environment_id: Environment ID; omit for the project-wide token.

    Returns:
        ``Environments/{project_id}`` or
        ``Environments/{project_id}/{environment_id}``.
    """
    return _join_token("Environments", project_id, environment_id)


def make_classification_node_token(*node_ids: str | UUID) -> str:
    """Build a "CSS" (area) or "Iteration" namespace security token.

    Args:
        *node_ids: Node GUIDs from the root down to the target node.

    Returns:
        Each GUID prefixed with ``vstfs:///Classification/Node/`` and the
        results joined with ``:``.

    Raises:
        ValueError: If no node ID is given.
    """
    if not node_ids:
        message = "At least one classification node ID is required"
        raise ValueError(message)
    return ":".join(f"{_CLASSIFICATION_NODE_PREFIX}{node}" for node in node_ids)


def parse_classification_node_token(token: str) -> list[str] | None:
    """Split a classification-node token back into its node GUIDs.

    Args:
        token: Security token as returned by ADO.

    Returns:
        The node IDs from root to target, or None if the token is not a
        classification-node token.
    """
    if not token.startswith(_CLASSIFICATION_NODE_PREFIX):
        return None
    parts = token.split(f":{_CLASSIFICATION_NODE_PREFIX}")
    parts[0] = parts[0][len(_CLASSIFICATION_NODE_PREFIX) :]
    return parts
