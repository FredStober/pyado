# Policies and project settings

Branch and repository policies, and project-level settings.

A policy configuration pairs a policy type with one or more scopes and the
type-specific settings. `is_enabled` and `is_blocking` control whether it is
active and whether it blocks completion.

```mermaid
flowchart LR
    Model["Typed policy model<br/>(e.g. MinimumReviewersPolicy)"] -->|to_request| Req[PolicyConfigurationRequest]
    Req -->|create_policy_configuration| Cfg[Policy configuration]
    Cfg -->|from_info| Model
    Scope["scope: PolicyScope / RepoPolicyScope"] --> Model
```

## Project settings

```python
# Policy configurations
configs = proj.settings.list_policy_configurations()
for cfg in proj.settings.iter_policy_configurations():
    print(cfg.is_enabled, cfg.is_blocking, cfg.info.type.display_name)

cfg = proj.settings.get_policy_configuration(config_id)
cfg.update(updated_request)
cfg.delete()

new_cfg = proj.settings.create_policy_configuration(request)

# Policy types
for pt in proj.settings.iter_policy_types():
    print(pt.id, pt.display_name)
pt = proj.settings.get_policy_type(type_id)

# Process info - WITs, behaviors, fields for the project's process template
process = proj.settings.get_process_info()
print(process.name, process.customization_type)
for wit in process.work_item_types:
    print(wit.name, [s.name for s in wit.states])
for behavior in process.behaviors:
    print(behavior.name)
for field in process.project_fields:
    print(field.name, field.field_type)
```

## Raw API

The functions below are the lower-level `pyado.raw` layer, for anything the objects above do not cover.

### Branch and repository policies

#### Listing and fetching policies

```python
from pyado.raw import list_policy_configurations, list_policy_types

configs = list_policy_configurations(project_api_call)
for cfg in configs:
    print(cfg.type.display_name, cfg.id, cfg.is_enabled)

types = list_policy_types(project_api_call)
for pt in types:
    print(pt.id, pt.display_name)
```

#### Typed policy models

`pyado` provides one Pydantic model per built-in ADO policy type.  Each model
carries its `POLICY_TYPE_ID`, accepts named fields instead of a raw `dict`,
and produces a ready-to-submit `PolicyConfigurationRequest` via `to_request()`.
The same models support round-trip parsing from an existing policy via
`from_info()` (from a `PolicyConfigurationInfo`) or `from_request()` (from a
`PolicyConfigurationRequest`).

Scopes are passed explicitly as a `scope` list:

`PolicyScope`
: Branch-level scope (`repository_id` + `ref_name` + `match_kind`).  Build with
  `PolicyScope(...)` or the helpers `PolicyScope.for_default_branch(repo_id)` and
  `PolicyScope.for_prefix(repo_id, "refs/heads/release")`.

`RepoPolicyScope`
: Repository-level scope (`repository_id` only).  Pass `repository_id=None` to
  target every repository in the project.

**Branch-scoped models** - target a specific branch (or prefix):

| Class | Policy name |
| --- | --- |
| `MinimumReviewersPolicy` | Minimum number of reviewers |
| `CommentRequirementsPolicy` | Comment requirements |
| `WorkItemLinkingPolicy` | Work item linking |
| `MergeStrategyPolicy` | Require a merge strategy |
| `BuildPolicy` | Build (pipeline status check) |
| `RequiredReviewersPolicy` | Required reviewers |
| `StatusPolicy` | Status (external status check) |

**Repository-scoped models** - target an entire repository:

| Class | Policy name |
| --- | --- |
| `GitRepositoryPolicy` | Git repository settings |
| `ReservedNamesPolicy` | Reserved names restriction |
| `PathLengthPolicy` | Path length restriction |
| `FileSizeRestrictionPolicy` | File size restriction |
| `FileNamePolicy` | File name restriction |
| `CommitAuthorEmailPolicy` | Commit author email validation |
| `SearchBranchesPolicy` | Search branches |

All models accept `is_enabled: bool = True` and `is_blocking: bool = True`.

##### Example - create a minimum-reviewers policy

```python
import pyado
from uuid import UUID

repo_id = UUID("2d0a1d19-a496-4858-9c63-b7851549e7eb")
scope = pyado.PolicyScope.for_default_branch(repo_id)

policy = pyado.MinimumReviewersPolicy(
    scope=[scope],
    minimum_approver_count=2,
    creator_vote_counts=False,
    allow_downvotes=False,
    reset_on_source_push=True,
    require_vote_on_last_iteration=False,
    reset_rejections_on_source_push=False,
    block_last_pusher_vote=False,
)
new_config = proj.settings.create_policy_configuration(policy.to_request())
print(new_config.id)
```

##### Example - require squash merge on all release branches

```python
import pyado
from pyado.raw import PolicyScopeMatchKind

scope = pyado.PolicyScope(
    repository_id=UUID("..."),
    ref_name="refs/heads/release",
    match_kind=PolicyScopeMatchKind.PREFIX,
)
policy = pyado.MergeStrategyPolicy(scope=[scope], allow_squash=True)
proj.settings.create_policy_configuration(policy.to_request())
```

##### Example - project-wide file size limit

```python
import pyado

scope = pyado.RepoPolicyScope(repository_id=None)  # all repositories
policy = pyado.FileSizeRestrictionPolicy(
    scope=[scope],
    maximum_git_blob_size_in_bytes=10 * 1024 * 1024,
    use_uncompressed_size=False,
)
proj.settings.create_policy_configuration(policy.to_request())
```

##### Example - read back an existing policy

```python
import pyado

cfg = proj.settings.get_policy_configuration(config_id)
policy = pyado.MinimumReviewersPolicy.from_info(cfg.info)
print(policy.minimum_approver_count, policy.reset_on_source_push)
```

### Policy configuration - raw API

:::{tip}
The typed policy model helpers (see [Branch and repository policies](#branch-and-repository-policies))
are the recommended way to create policies. The raw functions below are useful
when you need to manage policies programmatically without a typed model, or to
read/update/delete an existing policy by its numeric ID.
:::

```python
from pyado.raw.repos.policy import (
    get_policy_configuration_api_call,
    get_policy_configuration,
    post_policy_configuration,
    put_policy_configuration,
    delete_policy_configuration,
    PolicyConfigurationRequest,
    PolicyTypeIdRef,
    PolicyScope,
    PolicyScopeMatchKind,
)

# Derive a policy-scoped ApiCall (appends …/policy/configurations/{id})
policy_api = get_policy_configuration_api_call(project_api, 42)

# Read a single policy configuration
info = get_policy_configuration(policy_api)
print(info.id, info.is_enabled, info.is_blocking, info.settings)

# Create a new policy configuration
info = post_policy_configuration(
    project_api,
    PolicyConfigurationRequest(
        is_enabled=True,
        is_blocking=True,
        type=PolicyTypeIdRef(id="<policy-type-uuid>"),
        settings={
            "scope": [
                {
                    "repositoryId": "<repo-guid>",
                    "refName": "refs/heads/main",
                    "matchKind": "Exact",
                }
            ],
            # ... policy-type-specific settings
        },
    ),
)
print(info.id)

# Replace an existing policy configuration (full PUT)
policy_api = get_policy_configuration_api_call(project_api, info.id)
updated = put_policy_configuration(policy_api, request)

# Delete a policy configuration
delete_policy_configuration(policy_api)
```
