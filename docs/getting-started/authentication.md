# Authentication

pyado resolves credentials from three sources, checked in order:

| Source | Argument | Environment variable |
|---|---|---|
| Personal access token | `pat="<token>"` | `AZURE_DEVOPS_EXT_PAT` |
| Organisation URL | `org="https://dev.azure.com/myorg"` | `AZURE_DEVOPS_ORG` or `SYSTEM_TEAMFOUNDATIONCOLLECTIONURI` |
| Azure identity | `azure_credentials=DefaultAzureCredential()` | _(any azure-identity flow)_ |

```python
import pyado

# Explicit credentials
svc = pyado.AzureDevOpsService(
    org="https://dev.azure.com/myorg",
    pat="<personal-access-token>",
)

# From environment variables (AZURE_DEVOPS_ORG or SYSTEM_TEAMFOUNDATIONCOLLECTIONURI,
# plus AZURE_DEVOPS_EXT_PAT or SYSTEM_ACCESSTOKEN)
svc = pyado.AzureDevOpsService()

# Azure identity / managed identity (any azure-identity TokenCredential)
from azure.identity import DefaultAzureCredential

svc = pyado.AzureDevOpsService(
    org="https://dev.azure.com/myorg",
    azure_credentials=DefaultAzureCredential(),
)

# Navigate to a project
proj = svc.org.get_project("MyProject")
```

## In Azure Pipelines

The `SYSTEM_TEAMFOUNDATIONCOLLECTIONURI` and `SYSTEM_ACCESSTOKEN` variables that
ADO injects into agent jobs are recognised automatically, so
`pyado.AzureDevOpsService()` works without arguments.

`System.AccessToken` is only valid for a limited time: the job's
`timeoutInMinutes` plus 15 minutes after the job started (about 75 minutes with
the default timeout). After that every call returns HTTP 401. It is also the
only credential that can send `TaskCompleted` for an agentless step; see
[the agent reference](../AGENT.md), quirks 17-19.

## Connection pooling

The underlying `requests.Session` is LRU-cached per access token, so
constructing multiple service or `ApiCall` objects with the same token shares a
single connection pool.
