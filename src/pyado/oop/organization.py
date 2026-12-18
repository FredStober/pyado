"""OOP wrapper for the Azure DevOps organisation scope."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from collections.abc import Callable, Iterator
from datetime import datetime
from typing import TYPE_CHECKING, cast
from uuid import UUID

from pyado import raw
from pyado.oop.core.process import Process
from pyado.oop.core.search import OrganizationSearch
from pyado.oop.core.security import SecurityNamespace
from pyado.oop.pipelines.agent import AgentPool
from pyado.oop.project import Project
from pyado.oop.repos.pull_request import PullRequest
from pyado.raw import (
    AccessLevel,
    ApiCall,
    ConnectionData,
    DownloadedContent,
    GraphGroup,
    GraphMembership,
    GraphUser,
    HookPublisherInfo,
    HookSubscriptionCreateRequest,
    HookSubscriptionId,
    HookSubscriptionInfo,
    HookSubscriptionUpdateRequest,
    IdentityInfo,
    IdentityMembership,
    NotificationSubscription,
    NotificationSubscriptionCreate,
    NotificationSubscriptionUpdate,
    PersonalAccessToken,
    ProcessCreateRequest,
    ProcessDetail,
    ProcessId,
    PullRequestId,
    UserEntitlement,
    UserEntitlementCreateRequest,
    UserProfile,
)

if TYPE_CHECKING:
    from pyado.oop.service import AzureDevOpsService

__all__ = ["Organization"]


class Organization:
    """The Azure DevOps organisation scope.

    **ADO concept:** an ADO organisation (also called a *collection* in older
    docs) is the top-level tenant at ``https://dev.azure.com/{org}``.
    It owns projects, agent pools (org-scoped), user profiles, and graph
    groups.  All other resources are nested under a project, which is itself
    nested here.

    **Why it exists:** the ADO API distinguishes between org-scoped endpoints
    (pools, profile, connection data, graph groups) and project-scoped
    endpoints (builds, repos, pipelines, …).  ``Organization`` is the natural
    home for org-scoped operations and acts as the factory for
    :class:`~pyado.oop.project.Project` objects so the service cache is
    populated consistently.

    Obtained via :attr:`AzureDevOpsService.org`. Acts as the factory for
    :class:`~pyado.oop.project.Project` objects and caches them through the
    owning service so that repeated calls return the same instance.

    Attributes:
        _service: The AzureDevOpsService that owns this Organisation.
    """

    def __init__(self, service: "AzureDevOpsService") -> None:
        """Construct an Organisation view.

        Args:
            service: The AzureDevOpsService that owns this Organisation.
        """
        self._service = service
        self._search: OrganizationSearch | None = None

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def name(self) -> str:
        """Organisation name (the ``{org}`` slug in ``dev.azure.com/{org}``)."""
        return self._service.oop_api.org_name

    @property
    def api_call(self) -> ApiCall:
        """Organisation-level API call for direct use with pyado.raw functions."""
        return self._service.api_call

    @property
    def root_api_call(self) -> ApiCall:
        """Organisation root call *without* the ``/_apis`` suffix.

        The security and ACL functions of ``pyado.raw`` (``get_namespace_acl``,
        ``get_identities_by_subject_descriptor`` ...) expect this form and add
        ``_apis`` themselves.
        """
        return self._service.oop_api.org_base_api_call

    # ------------------------------------------------------------------
    # Projects
    # ------------------------------------------------------------------

    def get_project(self, name: str, *, lazy: bool = False) -> Project:
        """Return a wrapper for a project by name, fetching details from the API.

        The project is cached in the service - subsequent calls with the same
        name return the same :class:`~pyado.oop.project.Project` instance
        (also across ``lazy`` values: a cached lazy project is not validated
        by a later non-lazy call).

        Args:
            name: Project name (case-sensitive, as it appears in ADO) or
                project UUID string.
            lazy: If true, make no request now: existence is not checked and
                the details load on first access of :attr:`Project.info`.

        Returns:
            Project wrapping the requested project.
        """
        api_call = self._service.oop_api.make_project_api_call(name)
        cache_key = str(api_call.url)

        def factory() -> Project:
            if lazy:
                return Project(self._service, name)
            info = raw.get_project(self._service.api_call, name)
            return Project(self._service, info.name, info)

        return self._service.oop_api.get_or_cache(cache_key, factory)

    def get_pull_request(self, pr_id: PullRequestId) -> PullRequest:
        """Return a pull request by id without knowing its project.

        Pull request ids are unique within an organisation, so one
        ``GET _apis/git/pullrequests/{id}`` finds the project and repository.

        Args:
            pr_id: Numeric pull request id.

        Returns:
            PullRequest wrapping the pull request.

        A missing pull request raises ``AzureDevOpsNotFoundError``.

        Raises:
            ValueError: If the response does not name the pull request's
                project.
        """
        info = raw.get_pull_request_by_id(self._service.api_call, pr_id)
        project_ref = info.repository.project
        if project_ref is None or project_ref.name is None:
            err_msg = f"Pull request {pr_id} does not report its project."
            raise ValueError(err_msg)
        return self.get_project(project_ref.name).repos.wrap_pull_request(info)

    def iter_projects(self) -> Iterator[Project]:
        """Iterate over all projects in the organisation.

        Each yielded project is cached in the service so that repeated access
        returns the same instance.

        Yields:
            Project for each ADO project in the organisation.
        """
        for info in raw.iter_projects(self._service.api_call):
            api_call = self._service.oop_api.make_project_api_call(info.name)
            cache_key = str(api_call.url)
            proj: Project = self._service.oop_api.get_or_cache(
                cache_key,
                cast(
                    "Callable[[], Project]",
                    lambda i=info: Project(self._service, i.name, i),
                ),
            )
            proj.update_info(info)
            yield proj

    # ------------------------------------------------------------------
    # Profile
    # ------------------------------------------------------------------

    def get_connection_data(self) -> ConnectionData:
        """Return connection metadata for this organisation.

        Includes the authenticated user identity, deployment type, and
        instance ID.  Useful to confirm authentication and discover
        organisation-level metadata without querying a specific project.

        Returns:
            ConnectionData for the organisation.
        """
        return raw.get_connection_data(self._service.oop_api.org_base_api_call)

    def get_my_profile(self) -> UserProfile:
        """Return the profile of the currently authenticated user.

        Returns:
            UserProfile for the authenticated user.
        """
        return raw.get_my_profile(self._service.oop_api.profile_api_call)

    def iter_my_personal_access_tokens(self) -> Iterator[PersonalAccessToken]:
        """Iterate over the personal access tokens of the authenticated user.

        Requires a PAT with the *Token Administration* scope.  Resolves the
        caller's subject descriptor via :meth:`get_connection_data`.

        Yields:
            PersonalAccessToken metadata for each token of the caller.

        Raises:
            ValueError: If ADO does not report a subject descriptor for the
                authenticated user.
        """
        descriptor = self.get_connection_data().authenticated_user.subject_descriptor
        if descriptor is None:
            err_msg = "connectionData did not return a subject descriptor."
            raise ValueError(err_msg)
        yield from raw.iter_personal_access_tokens(
            self._service.oop_api.vssps_api_call, descriptor
        )

    def list_my_personal_access_tokens(self) -> list[PersonalAccessToken]:
        """Return the personal access tokens of the authenticated user."""
        return list(self.iter_my_personal_access_tokens())

    def download_url(self, url: str) -> bytes:
        """Download an absolute Azure DevOps URL with the service credentials.

        Intended for inline images and attachments referenced from work item
        descriptions, comments or wiki pages.  Non-Azure DevOps hosts are
        rejected so credentials are never sent to third parties.

        Args:
            url: Absolute ``https`` URL on an Azure DevOps host.

        Returns:
            The response body.
        """
        return raw.get_ado_url_bytes(
            self._service.oop_api.org_base_api_call.session, url
        )

    def download_url_with_type(self, url: str) -> DownloadedContent:
        """Download an Azure DevOps URL and keep the reported media type.

        Same restrictions as :meth:`download_url`.

        Args:
            url: Absolute ``https`` URL on an Azure DevOps host.

        Returns:
            The body and its ``Content-Type`` (``None`` if absent).
        """
        return raw.get_ado_url_content(
            self._service.oop_api.org_base_api_call.session, url
        )

    # ------------------------------------------------------------------
    # Identity / graph
    # ------------------------------------------------------------------

    def get_identities(
        self, descriptors: list[str], *, strict: bool = False
    ) -> dict[str, IdentityInfo]:
        """Return identity info for a list of subject descriptors.

        Args:
            descriptors: List of subject descriptor strings to look up.
            strict: Raise instead of omitting descriptors that cannot be
                resolved.

        Returns:
            Mapping from each requested descriptor to its IdentityInfo.
            Unresolved descriptors are absent unless *strict* is set.
        """
        return raw.get_identities(
            self._service.oop_api.vssps_api_call, descriptors, strict=strict
        )

    def iter_group_members(self, group_descriptor: str) -> Iterator[str]:
        """Iterate over the direct members of a group.

        Args:
            group_descriptor: Subject descriptor of the group.

        Yields:
            Subject descriptor of each member.
        """
        yield from raw.iter_graph_memberships(
            self._service.oop_api.vssps_api_call, group_descriptor
        )

    def list_group_members(self, group_descriptor: str) -> list[str]:
        """Return the direct members of a group as a list."""
        return list(self.iter_group_members(group_descriptor))

    def get_identities_by_ids(
        self,
        identity_ids: list[str],
        *,
        query_membership: IdentityMembership = IdentityMembership.DIRECT,
    ) -> dict[str, IdentityInfo]:
        """Look up identities by id, with their memberships.

        Args:
            identity_ids: Identity GUIDs.
            query_membership: Memberships to include; ``IdentityInfo.members``
                and ``member_of`` list identity descriptors (storage keys).

        Returns:
            Mapping from identity id to IdentityInfo; unknown ids are absent.
        """
        return raw.get_identities_by_ids(
            self._service.oop_api.vssps_api_call,
            identity_ids,
            query_membership=query_membership,
        )

    def query_graph_users(self, query: str) -> list[GraphUser]:
        """Search users by name, mail address or principal name.

        Args:
            query: Text to search for.

        Returns:
            The matching users.
        """
        return raw.query_graph_users(self._service.oop_api.vssps_api_call, query)

    def query_graph_groups(self, query: str) -> list[GraphGroup]:
        """Search groups by name.

        Args:
            query: Text to search for.

        Returns:
            The matching groups.
        """
        return raw.query_graph_groups(self._service.oop_api.vssps_api_call, query)

    def resolve_storage_keys(self, subject_descriptors: list[str]) -> dict[str, str]:
        """Convert subject descriptors (``aad.``, ``vssgp.``) to storage keys.

        Storage keys (``Microsoft.TeamFoundation.Identity;S-1-9-...``) are what
        ACL entries use.

        Args:
            subject_descriptors: Descriptors to convert.

        Returns:
            Subject descriptor -> storage key; unresolvable ones are absent.
        """
        return raw.get_identities_by_subject_descriptor(
            self.root_api_call, subject_descriptors
        )

    def resolve_subject_descriptors(self, storage_keys: list[str]) -> dict[str, str]:
        """Convert ACL storage keys back to subject descriptors.

        Args:
            storage_keys: Storage keys, as found in ACL entries.

        Returns:
            Storage key -> subject descriptor; unresolvable ones are absent.
        """
        return raw.get_identities_by_descriptor(self.root_api_call, storage_keys)

    # ------------------------------------------------------------------
    # Security namespaces
    # ------------------------------------------------------------------

    def iter_security_namespaces(self) -> Iterator[SecurityNamespace]:
        """Iterate over all security namespaces.

        Yields:
            SecurityNamespace for each namespace of the organisation.
        """
        for info in raw.iter_security_namespaces(self.root_api_call):
            yield SecurityNamespace(self, info)

    def list_security_namespaces(self) -> list[SecurityNamespace]:
        """Return all security namespaces as a list."""
        return list(self.iter_security_namespaces())

    def get_security_namespace(self, name_or_id: str) -> SecurityNamespace:
        """Return a security namespace by name (case-insensitive) or GUID.

        Args:
            name_or_id: e.g. ``"Git Repositories"``, ``"Build"`` or a GUID.

        Returns:
            The matching namespace.

        Raises:
            KeyError: If no namespace matches.
        """
        wanted = name_or_id.strip().lower()
        for namespace in self.iter_security_namespaces():
            if wanted in {namespace.id.lower(), namespace.name.strip().lower()}:
                return namespace
        raise KeyError(name_or_id)

    def iter_graph_groups(self) -> Iterator[GraphGroup]:
        """Iterate over all graph groups in the organisation.

        Yields:
            GraphGroup for each group in the organisation.
        """
        yield from raw.iter_graph_groups(self._service.oop_api.vssps_api_call)

    def list_projects(self) -> list[Project]:
        """Return all projects in this organisation as a list."""
        return list(self.iter_projects())

    def list_graph_groups(self) -> list[GraphGroup]:
        """Return all graph groups in this organisation as a list."""
        return list(self.iter_graph_groups())

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    @property
    def search(self) -> OrganizationSearch:
        """Org-wide search (code, work items, wiki, packages)."""
        if self._search is None:
            self._search = OrganizationSearch(self._service)
        return self._search

    # ------------------------------------------------------------------
    # Agent pools
    # ------------------------------------------------------------------

    def iter_agent_pools(self) -> Iterator[AgentPool]:
        """Iterate over all agent pools in the organisation.

        Yields:
            AgentPool for each agent pool.
        """
        for info in raw.iter_agent_pools(self._service.api_call):
            pool_api_call = raw.get_agent_pool_api_call(self._service.api_call, info.id)
            yield AgentPool(self, pool_api_call, info)

    def get_agent_pool(self, name: str) -> AgentPool:
        """Return an agent pool by name.

        Args:
            name: Agent pool name (case-sensitive).

        Returns:
            AgentPool wrapping the requested pool.

        Raises:
            KeyError: If no agent pool with the given name exists.
        """
        for pool in self.iter_agent_pools():
            if pool.name == name:
                return pool
        raise KeyError(name)

    def list_agent_pools(self) -> list[AgentPool]:
        """Return all agent pools in the organisation as a list."""
        return list(self.iter_agent_pools())

    # ------------------------------------------------------------------
    # Notification subscriptions
    # ------------------------------------------------------------------

    def iter_notification_subscriptions(
        self,
    ) -> Iterator[NotificationSubscription]:
        """Iterate over all notification subscriptions in this organisation.

        Yields:
            NotificationSubscription for each subscription.
        """
        yield from raw.iter_notification_subscriptions(self.api_call)

    def list_notification_subscriptions(self) -> list[NotificationSubscription]:
        """Return all notification subscriptions as a list."""
        return list(self.iter_notification_subscriptions())

    def get_notification_subscription(
        self, subscription_id: str
    ) -> NotificationSubscription:
        """Return one notification subscription.

        Args:
            subscription_id: Subscription id.

        Returns:
            The subscription.
        """
        return raw.get_notification_subscription(self.api_call, subscription_id)

    def create_notification_subscription(
        self, subscription: NotificationSubscriptionCreate
    ) -> NotificationSubscription:
        """Create a notification subscription.

        Give the request a ``scope`` of type ``project`` to tie it to a project.

        Args:
            subscription: What to create.

        Returns:
            The created subscription.
        """
        return raw.post_notification_subscription(self.api_call, subscription)

    def update_notification_subscription(
        self, subscription_id: str, update: NotificationSubscriptionUpdate
    ) -> NotificationSubscription:
        """Change a notification subscription (``None`` fields are kept).

        Args:
            subscription_id: Subscription id.
            update: The fields to change.

        Returns:
            The updated subscription.
        """
        return raw.patch_notification_subscription(
            self.api_call, subscription_id, update
        )

    def delete_notification_subscription(self, subscription_id: str) -> None:
        """Delete a notification subscription.

        Args:
            subscription_id: Subscription id.
        """
        raw.delete_notification_subscription(self.api_call, subscription_id)

    # ------------------------------------------------------------------
    # Hook subscriptions
    # ------------------------------------------------------------------

    def iter_hook_subscriptions(self) -> Iterator[HookSubscriptionInfo]:
        """Iterate over all service-hooks subscriptions in this organisation.

        Yields:
            HookSubscriptionInfo for each subscription.
        """
        yield from raw.iter_hook_subscriptions(self.api_call)

    def list_hook_subscriptions(self) -> list[HookSubscriptionInfo]:
        """Return all service-hooks subscriptions as a list."""
        return list(self.iter_hook_subscriptions())

    def get_hook_subscription(
        self, subscription_id: HookSubscriptionId
    ) -> HookSubscriptionInfo:
        """Fetch a single service-hooks subscription by ID.

        Args:
            subscription_id: UUID of the subscription.

        Returns:
            HookSubscriptionInfo for the requested subscription.
        """
        return raw.get_hook_subscription(self.api_call, subscription_id)

    def create_hook_subscription(
        self, request: HookSubscriptionCreateRequest
    ) -> HookSubscriptionInfo:
        """Create a new service-hooks subscription.

        Args:
            request: Create request specifying the publisher, event type,
                consumer, and consumer action.

        Returns:
            HookSubscriptionInfo for the newly created subscription.
        """
        return raw.post_hook_subscription(self.api_call, request)

    def update_hook_subscription(
        self,
        subscription_id: HookSubscriptionId,
        request: HookSubscriptionUpdateRequest,
    ) -> HookSubscriptionInfo:
        """Update an existing service-hooks subscription.

        Args:
            subscription_id: UUID of the subscription to update.
            request: Update request.

        Returns:
            Updated HookSubscriptionInfo.
        """
        return raw.put_hook_subscription(self.api_call, subscription_id, request)

    def delete_hook_subscription(self, subscription_id: HookSubscriptionId) -> None:
        """Delete a service-hooks subscription.

        Args:
            subscription_id: UUID of the subscription to delete.
        """
        raw.delete_hook_subscription(self.api_call, subscription_id)

    def iter_hook_publishers(self) -> Iterator[HookPublisherInfo]:
        """Iterate over all service-hooks publishers in this organisation.

        Yields:
            HookPublisherInfo for each publisher.
        """
        yield from raw.iter_hook_publishers(self.api_call)

    def list_hook_publishers(self) -> list[HookPublisherInfo]:
        """Return all service-hooks publishers as a list."""
        return list(self.iter_hook_publishers())

    # ------------------------------------------------------------------
    # Graph users
    # ------------------------------------------------------------------

    def iter_graph_users(self) -> Iterator[GraphUser]:
        """Iterate over all graph users in this organisation.

        Yields:
            GraphUser for each user in the organisation.
        """
        yield from raw.iter_graph_users(self._service.oop_api.vssps_api_call)

    def list_graph_users(self) -> list[GraphUser]:
        """Return all graph users in this organisation as a list."""
        return list(self.iter_graph_users())

    def get_graph_user(self, descriptor: str) -> GraphUser:
        """Return a single graph user by subject descriptor.

        Args:
            descriptor: Subject descriptor of the user to retrieve.

        Returns:
            GraphUser for the requested descriptor.
        """
        return raw.get_graph_user(self._service.oop_api.vssps_api_call, descriptor)

    # ------------------------------------------------------------------
    # User entitlements
    # ------------------------------------------------------------------

    def iter_user_entitlements(self) -> Iterator[UserEntitlement]:
        """Iterate over all user entitlements in this organisation.

        Yields:
            UserEntitlement for each user in the organisation.
        """
        yield from raw.iter_user_entitlements(self._service.oop_api.vssps_api_call)

    def list_user_entitlements(self) -> list[UserEntitlement]:
        """Return all user entitlements as a list."""
        return list(self.iter_user_entitlements())

    def add_user_entitlement(
        self, request: UserEntitlementCreateRequest
    ) -> UserEntitlement:
        """Add a user to the organisation with an access level.

        Args:
            request: Create request specifying the user and desired
                access level.

        Returns:
            UserEntitlement for the newly added user.
        """
        return raw.post_user_entitlement(self._service.oop_api.vssps_api_call, request)

    def update_user_access_level(
        self, user_id: UUID, access_level: AccessLevel
    ) -> UserEntitlement:
        """Update the access level for an existing user entitlement.

        Args:
            user_id: UUID of the user whose access level should be updated.
            access_level: New access level to apply.

        Returns:
            Updated UserEntitlement.
        """
        return raw.patch_user_entitlement(
            self._service.oop_api.vssps_api_call, user_id, access_level
        )

    # ------------------------------------------------------------------
    # Graph memberships
    # ------------------------------------------------------------------

    def add_graph_membership(
        self, subject_descriptor: str, container_descriptor: str
    ) -> GraphMembership:
        """Add a user (or group) to a group.

        Args:
            subject_descriptor: Descriptor of the member to add.
            container_descriptor: Descriptor of the group to add the
                member to.

        Returns:
            GraphMembership describing the new membership link.
        """
        return raw.put_graph_membership(
            self._service.oop_api.vssps_api_call,
            subject_descriptor,
            container_descriptor,
        )

    def remove_graph_membership(
        self, subject_descriptor: str, container_descriptor: str
    ) -> None:
        """Remove a user (or group) from a group.

        Args:
            subject_descriptor: Descriptor of the member to remove.
            container_descriptor: Descriptor of the group to remove the
                member from.
        """
        raw.delete_graph_membership(
            self._service.oop_api.vssps_api_call,
            subject_descriptor,
            container_descriptor,
        )

    # ------------------------------------------------------------------
    # Work process templates
    # ------------------------------------------------------------------

    def iter_processes(self) -> Iterator[Process]:
        """Iterate over all work process templates in this organisation.

        Yields:
            Process for each process template.
        """
        for info in raw.iter_processes(self._service.api_call):
            yield Process(self, info)

    def list_processes(self) -> list[Process]:
        """Return all work process templates as a list."""
        return list(self.iter_processes())

    def get_process(self, process_id: ProcessId) -> Process:
        """Return a process template by UUID.

        Args:
            process_id: UUID of the process template.

        Returns:
            Process wrapping the requested process.
        """
        info = raw.get_process(self._service.api_call, process_id)
        return Process(self, info)

    def create_process(self, request: ProcessCreateRequest) -> Process:
        """Create a new inherited process template.

        Args:
            request: Create request specifying name and parent process.

        Returns:
            Process wrapping the newly created process.
        """
        info: ProcessDetail = raw.post_process(self._service.api_call, request)
        return Process(self, info)

    # ------------------------------------------------------------------
    # Audit log
    # ------------------------------------------------------------------

    def iter_audit_log(
        self,
        *,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        batch_size: int | None = None,
        skip_aggregation: bool = False,
    ) -> Iterator[raw.AuditLogEntry]:
        """Iterate over the organisation's audit log.

        Needs the "View audit log" permission.

        Args:
            start_time: Start of the download window.
            end_time: End of the download window.
            batch_size: Maximum entries per request.
            skip_aggregation: Keep access-log events as individual entries.

        Yields:
            AuditLogEntry for each entry in the window.
        """
        yield from raw.iter_audit_log(
            self.api_call,
            start_time=start_time,
            end_time=end_time,
            batch_size=batch_size,
            skip_aggregation=skip_aggregation,
        )

    def list_audit_log(
        self,
        *,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        batch_size: int | None = None,
        skip_aggregation: bool = False,
    ) -> list[raw.AuditLogEntry]:
        """Return the audit log entries of a window as a list."""
        return list(
            self.iter_audit_log(
                start_time=start_time,
                end_time=end_time,
                batch_size=batch_size,
                skip_aggregation=skip_aggregation,
            )
        )

    def iter_audit_streams(self) -> Iterator[raw.AuditStreamInfo]:
        """Iterate over the organisation's audit streams.

        Yields:
            AuditStreamInfo for each stream.
        """
        yield from raw.iter_audit_streams(self.api_call)

    def list_audit_streams(self) -> list[raw.AuditStreamInfo]:
        """Return the organisation's audit streams as a list."""
        return list(self.iter_audit_streams())

    def create_audit_stream(
        self,
        request: raw.AuditStreamCreateRequest,
        *,
        days_to_backfill: int = 0,
    ) -> raw.AuditStreamInfo:
        """Create an audit stream (needs "Manage audit streams").

        Args:
            request: Consumer type and inputs.
            days_to_backfill: Days of earlier audit data replayed into the
                stream.

        Returns:
            AuditStreamInfo for the new stream.
        """
        return raw.post_audit_stream(
            self.api_call, request, days_to_backfill=days_to_backfill
        )
