# The raw layer and `ApiCall`

Most code should use the [object layer](../getting-started/concepts.md). Drop to
`pyado.raw` when you need an endpoint the objects do not wrap, or when you want
direct control over request models. Every guide page ends with a *Raw API*
section for its domain.

## The ApiCall object

:::{note}
All functions in this section and below live in `pyado.raw` and are **not**
re-exported from `pyado`. Import with
`from pyado.raw import ApiCall, ...` or `import pyado.raw`.
:::

`ApiCall` is the single credential and URL object that every raw function
accepts as its first argument. It is an immutable [Pydantic] `BaseModel`, so
bad inputs (wrong URL scheme, missing token) are caught immediately on
construction rather than when the first API call fires.

[Pydantic]: https://docs.pydantic.dev/

```{mermaid}
flowchart LR
    S["get_session(...)<br/>authenticated session"] --> A["ApiCall<br/>session + base URL"]
    A -->|"get_*_api_call / build_call"| C["scoped ApiCall<br/>e.g. .../git/repositories/id"]
    C --> F["raw function"]
    F --> M["Pydantic model"]
```

```python
from pyado.raw import ApiCall, get_session

session = get_session(pat="<your-pat>")

# Project-level - used by the vast majority of functions
api = ApiCall(
    session=session,
    url="https://dev.azure.com/<organisation>/<project>/_apis/",
)

# Organisation-level - needed for iter_projects and cross-project PR listing
org_api = ApiCall(
    session=session,
    url="https://dev.azure.com/<organisation>/_apis/",
)
```

### Scoped API calls

Most `get_*_api_call` helpers derive a scoped `ApiCall` that points at a
specific resource (a repository, a work item, a build, …). Under the hood they
call `build_call()`, which appends path segments and merges query parameters
while keeping the same token.

`ApiCall` is an immutable Pydantic model - `build_call` always returns a *new*
`ApiCall` and never modifies the original.  This makes it safe to derive
multiple scoped calls from a single parent and use them concurrently.

```python
from pyado.raw import (
    get_repository_api_call,
    get_work_item_api_call,
    get_build_api_call,
    get_pull_request_api_call,
)

repo_api = get_repository_api_call(api, repo_id)  # → …/git/repositories/{id}
wi_api = get_work_item_api_call(api, 123)  # → …/wit/workitems/123
build_api = get_build_api_call(api, build_id=1234)  # → …/build/builds/1234
pr_api = get_pull_request_api_call(api, repo_id, pr_id=42)  # → …/git/pullrequests/42
```

You can also call `build_call()` yourself if you need a custom scoped call:

```python
custom = api.build_call("wit", "workitems", 42, version="7.1")
```

### Authentication

Use `get_session` to obtain a session and pass it to `ApiCall`.  Three auth
methods are supported:

::::{tab-set}
:::{tab-item} PAT
```python
from pyado.raw import get_session

session = get_session(pat="<your-pat>")
```
:::
:::{tab-item} Bearer token
```python
from pyado.raw import get_session

# Pre-acquired OAuth bearer token
session = get_session(bearer_token="<token>")
```
:::
:::{tab-item} Azure identity
```python
from azure.identity import DefaultAzureCredential
from pyado.raw import get_session

# Any azure-identity TokenCredential
session = get_session(azure_credentials=DefaultAzureCredential())
```
:::
::::

:::{tip}
**Session reuse.** `ApiCall` holds no HTTP state itself - state lives in the
session keyed on the token string.  Constructing a new `ApiCall` with the
same session reuses the same underlying TCP connection pool, so there is no
penalty for building derived `ApiCall` objects via `build_call` or the
`get_*_api_call` helpers.
:::

[pat]: https://learn.microsoft.com/en-us/azure/devops/organizations/accounts/use-personal-access-tokens-to-authenticate

### Profile API call

The user-profile endpoint lives on a completely different host
(`app.vssps.visualstudio.com`), so it cannot be derived from a project-level
`ApiCall`. Use the dedicated helper:

```python
from pyado.raw import get_session, get_profile_api_call

profile_api = get_profile_api_call(get_session(pat="<your-pat>"))
```
