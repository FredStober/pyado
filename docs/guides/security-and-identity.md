# Security and identity

Profile, security namespaces and ACLs, identities and group membership.

## Profile

The user profile endpoint identifies the authenticated user and requires a
dedicated API call (see [Profile API call](raw-layer.md#profile-api-call)):

```python
from pyado.raw import get_session, get_profile_api_call, get_my_profile

profile_api = get_profile_api_call(get_session(pat="<your-pat>"))
me = get_my_profile(profile_api)

print(me.display_name)  # "Jane Smith"
print(me.email_address)  # "jane@example.com"
print(me.id)  # identity UUID string
```

## Security namespaces and ACLs

ADO's security model is built on *security namespaces* (e.g. "Git Repositories",
"Build", "Environment"). Each namespace defines a set of named permission bits and
holds access control lists (ACLs) keyed by a *security token* string.

```{mermaid}
flowchart LR
    NS["Security namespace<br/>(e.g. Git Repositories)"] --> Bits["Permission bits<br/>(get_namespace_actions)"]
    NS --> Tok["Security token"]
    Tok --> ACL["ACL"]
    ACL --> ACE["AceEntry<br/>descriptor, allow, deny"]
    ACE -.->|"storage key<br/>(resolve via identity lookups)"| Id["Identity / group"]
```

:::{important}
**Scope:** These functions require an **org-root** `ApiCall`
(`https://dev.azure.com/{org}`) - not a project-level or `/_apis`-suffixed one.
:::

```python
from pyado.raw.core.security import (
    get_namespace_names,
    get_namespace_actions,
    get_namespace_acl,
    post_namespace_acl,
    delete_namespace_acl,
    get_identities_by_descriptor,
    get_identities_by_subject_descriptor,
    AceEntry,
)

# List all namespace names → GUID mapping (lowercased name → GUID)
names = get_namespace_names(org_root_api)
# {"git repositories": "<guid>", "build": "<guid>", ...}

# Get the permission-bit map for a namespace
actions = get_namespace_actions(org_root_api, namespace_id)
# {"GenericRead": 1, "GenericContribute": 2, "ForcePush": 8, ...}

# Read the ACL for a (namespace, token) pair
aces = get_namespace_acl(org_root_api, namespace_id, token)
for ace in aces:
    print(ace.descriptor, ace.allow, ace.deny)

# Write (replace) the ACL - merge=False overwrites the whole token
post_namespace_acl(
    org_root_api,
    namespace_id,
    token,
    [
        AceEntry(descriptor="<storage-key>", allow=3, deny=0),
    ],
    inherit_permissions=True,
)

# Delete the entire ACL for a token
delete_namespace_acl(org_root_api, namespace_id, token)
```

### Security token formats

Common token patterns for the "Git Repositories" namespace (`repoV2`):

| Scope | Token |
|---|---|
| All repos in project | `repoV2/{project_id}` |
| Single repository | `repoV2/{project_id}/{repo_id}` |

For the "CSS" / area namespace, tokens use classification-node GUIDs:
`vstfs:///Classification/Node/{node_guid}`.

Typed builders produce these strings (none of them call the API):

```python
from pyado.raw import (
    make_build_token,
    make_classification_node_token,
    make_environment_token,
    make_git_repo_token,
    parse_classification_node_token,
)

make_git_repo_token(project_id)  # repoV2/{project}
make_git_repo_token(project_id, repo_id)  # repoV2/{project}/{repo}
make_build_token(project_id, definition_id)  # {project}/{definition}
make_environment_token(project_id, env_id)  # Environments/{project}/{env}
make_classification_node_token(root_id, child_id)  # nested area/iteration node
parse_classification_node_token(token)  # -> ["root", "child"] or None
```

### Identity lookups

ADO's ACL entries use *storage-key descriptors*. To work with human-readable
*subject descriptors* (e.g. `vssgp.Uy0x…`), resolve between the two forms:

```python
# Resolve subject descriptors → storage keys (for POST)
resolved = get_identities_by_subject_descriptor(org_root_api, ["vssgp.Uy0x..."])
# {"vssgp.Uy0x...": "<storage-key>"}

# Resolve storage keys → subject descriptors (for reading back)
resolved = get_identities_by_descriptor(org_root_api, ["<storage-key>"])
# {"<storage-key>": "vssgp.Uy0x..."}
```

## Group membership (VSSPS graph)

ADO group memberships live on the VSSPS host (`vssps.dev.azure.com`). Use
`get_vssps_api_call` to derive the correct `ApiCall`:

```python
from pyado.raw.core.identity import (
    get_vssps_api_call,
    list_graph_memberships,
    put_graph_membership,
    delete_graph_membership,
)
from pyado.raw import get_session

session = get_session(pat="<your-pat>")
vssps_api = get_vssps_api_call(session, org_name="myorg")

# List all members of a group
members = list_graph_memberships(vssps_api, "vssgp.Uy0x...")
for descriptor in members:
    print(descriptor)

# Add a member to a group
put_graph_membership(
    vssps_api, subject_descriptor="aad.abc123", container_descriptor="vssgp.Uy0x..."
)

# Remove a member from a group
delete_graph_membership(
    vssps_api, subject_descriptor="aad.abc123", container_descriptor="vssgp.Uy0x..."
)
```

| Parameter | Value |
|---|---|
| `container_descriptor` | Subject descriptor of the target group (starts with `vssgp.`) |
| `subject_descriptor` | Member descriptor; for AAD users it starts with `aad.` |

## Security, boards, team settings and notifications

These raw functions are exported from `pyado.raw`:

| Area | Symbols |
|---|---|
| Errors | `AzureDevOpsError`, `AzureDevOpsNotFoundError` (and the other `AzureDevOps*Error` subclasses) |
| Security ACLs (org-root `ApiCall`) | `AceEntry`, `get_namespace_names`, `get_namespace_actions`, `get_namespace_acl`, `post_namespace_acl`, `delete_namespace_acl`, `get_identities_by_descriptor`, `get_identities_by_subject_descriptor`, `make_git_repo_token`, `make_build_token`, `make_environment_token`, `make_classification_node_token`, `parse_classification_node_token` |
| Graph memberships (VSSPS `ApiCall`) | `list_graph_memberships`, `iter_graph_memberships` |
| Boards (team-scoped `ApiCall`) | `get_boards`, `get_board_columns`, `put_board_columns`, `get_board_rows`, `put_board_rows`, `get_card_settings`, `put_card_settings` |
| Team settings (team-scoped `ApiCall`) | `get_team_settings`, `patch_team_settings`, `get_team_iterations`, `post_team_iteration`, `delete_team_iteration`, `get_team_field_settings`, `patch_team_field_values` |
| Notifications (org `ApiCall`) | `get_notification_subscription`, `post_notification_subscription`, `patch_notification_subscription`, `delete_notification_subscription` |

Area paths: `get_team_field_values` returns only the assigned paths;
`get_team_field_settings` also returns the default path (`TeamFieldSettings`),
and `patch_team_field_values` takes a `TeamFieldSettings`.
