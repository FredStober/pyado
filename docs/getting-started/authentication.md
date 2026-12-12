# Authentication

pyado resolves credentials from three sources, checked in order:

| Source | Argument | Environment variable |
|---|---|---|
| Personal access token | `pat="<token>"` | `AZURE_DEVOPS_EXT_PAT` |
| Organisation URL | `org="https://dev.azure.com/myorg"` | `AZURE_DEVOPS_ORG` or `SYSTEM_TEAMFOUNDATIONCOLLECTIONURI` |
| Azure identity | `azure_credentials=DefaultAzureCredential()` | _(any azure-identity flow)_ |

::::{tab-set}
:::{tab-item} Explicit PAT
```python
import pyado

svc = pyado.AzureDevOpsService(
    org="https://dev.azure.com/myorg",
    pat="<personal-access-token>",
)
```
:::
:::{tab-item} Environment variables
```python
import pyado

# Reads AZURE_DEVOPS_ORG or SYSTEM_TEAMFOUNDATIONCOLLECTIONURI,
# plus AZURE_DEVOPS_EXT_PAT or SYSTEM_ACCESSTOKEN
svc = pyado.AzureDevOpsService()
```
:::
:::{tab-item} Azure identity
```python
import pyado
from azure.identity import DefaultAzureCredential

# Any azure-identity TokenCredential, including managed identity
svc = pyado.AzureDevOpsService(
    org="https://dev.azure.com/myorg",
    azure_credentials=DefaultAzureCredential(),
)
```
:::
::::

Then navigate to a project:

```python
proj = svc.org.get_project("MyProject")
```

Every credential ends up on a single `requests.Session`, which the service
shares with all objects it creates:

```{mermaid}
flowchart LR
    PAT["pat / AZURE_DEVOPS_EXT_PAT"] --> S
    BT["bearer_token"] --> S
    AZ["azure_credentials<br/>(token acquired immediately)"] --> S
    S["requests.Session<br/>basic or bearer auth"] --> AC["ApiCall<br/>session + URL"]
    AC --> F["raw functions<br/>and oop objects"]
```

:::{important}
`pat`, `bearer_token` and `azure_credentials` are mutually exclusive;
`org` and `org_url` are mutually exclusive too.
:::

## In Azure Pipelines

The `SYSTEM_TEAMFOUNDATIONCOLLECTIONURI` and `SYSTEM_ACCESSTOKEN` variables that
ADO injects into agent jobs are recognised automatically, so
`pyado.AzureDevOpsService()` works without arguments.

:::{warning}
`System.AccessToken` is only valid for a limited time: the job's
`timeoutInMinutes` plus 15 minutes after the job started (about 75 minutes with
the default timeout). After that every call returns HTTP 401. It is also the
only credential that can send `TaskCompleted` for an agentless step; see
[the agent reference](../AGENT.md), quirks 17-19.
:::

## Connection pooling

The underlying `requests.Session` is LRU-cached per access token, so
constructing multiple service or `ApiCall` objects with the same token shares a
single connection pool.
